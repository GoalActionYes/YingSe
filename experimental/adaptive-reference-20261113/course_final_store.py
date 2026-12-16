"""Isolated course workspace. Preserve the original spatial engine as default."""
from collections import OrderedDict
import copy
import hashlib
import json
import os
from pathlib import Path
import threading

import numpy as np

from reference_color_app import pipeline
from reference_color_app.contracts import Mapping
from reference_color_app.lut import _strength
from reference_color_app.storage import _json
from aligned_spatial import PreparedAligned
from spatial_render import finish_spatial, validate_rgb
from spatial_video_color import ConsistentVideoColorStore
import course_locator
from course_lookup import VideoLookup
import course_tone
from course_tone.guard import palette, reconcile, spatial_grade


def _shared_read(path):
    """Windows handle allowing readers, denying write/delete until the course server closes."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    create = dll.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL.
    handle = create(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_BINARY | os.O_RDONLY)
    except OSError:
        dll.CloseHandle(wintypes.HANDLE(handle))
        raise
    return os.fdopen(fd, "rb")


class PrivateDecoder:
    """Reuse SHA only for the Windows teaching copy while the very same file is pinned."""
    def __init__(self, binary):
        self.binary = Path(binary)
        self.lock = threading.Lock()
        self.stream = None

    def _release(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    def close(self):
        with self.lock:
            self._release()

    def __call__(self, filename):
        if os.name != "nt" or Path(filename).resolve() != self.binary:
            return pipeline.file_sha256(filename)
        with self.lock:
            try:
                state = self.binary.stat()
                if self.stream is not None:
                    held = os.fstat(self.stream.fileno())
                    if (os.path.samestat(held, state) and self.size == state.st_size
                            and self.mtime == state.st_mtime_ns):
                        return self.sha
                    self._release()
                self.stream = _shared_read(self.binary)
                held = os.fstat(self.stream.fileno())
                if not held.st_ino or not os.path.samestat(held, self.binary.stat()):
                    self._release()
                else:
                    self.size, self.mtime = held.st_size, held.st_mtime_ns
                    self.sha = hashlib.file_digest(self.stream, "sha256").hexdigest()
                    return self.sha
            except (OSError, ImportError, ValueError):
                self._release()
            return pipeline.file_sha256(filename)


class PreparedTone(PreparedAligned):
    """An image-independent response for this clip, never a same-frame certificate."""
    def __init__(self, engine, key):
        super().__init__(engine, None, dict(reference_monochrome=False, estimated_curve=True), None)
        self.key = key

    def apply(self, rgb, strength=1., chunk_rows=128):
        validate_rgb(rgb)
        strength = float(_strength(strength))
        if strength == 0:
            return rgb.copy()
        graded = course_tone.apply(rgb, self.key)
        return graded if strength == 1 else finish_spatial(rgb, graded, strength)


def _route(diagnostics, strategy):
    if diagnostics["exact_identity"]:
        return "identity"
    if diagnostics.get("reference_monochrome"):
        return "monochrome"
    if diagnostics["certified_aligned"]["accepted"]:
        return "aligned"
    return strategy


def _seal(record):
    fields = ["id", "target_id", "reference_id", "analysis_time", "cache_key", "diagnostics"]
    payload = {name: record[name] for name in fields}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


class FinalCourseStore(ConsistentVideoColorStore):
    """Keep trained grids and approved whole-frame maps on separate rendering paths."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        files = [Path(__file__), Path(course_locator.__file__)]
        files += sorted(Path(course_tone.__file__).parent.glob("*.py"))
        tag = self.engine_tag + course_tone.CHECKSUM + "".join(pipeline.file_sha256(f) for f in files)
        self.engine_tag = hashlib.sha256(tag.encode()).hexdigest()
        self.tone_lock = threading.RLock()
        self.tone_cache = OrderedDict()
        self.tone_model = None
        self.video_lookup = VideoLookup()
        base = Path(__file__).resolve().parents[2]
        if base.name == "app" and base.parent.name == "运行依赖":
            # Never hold the shared development tools or user input open.
            self.decoder_checksum = PrivateDecoder(
                base / ".deps/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe")

    def _key(self, reference):
        with self.tone_lock:
            token = reference["sha256"]
            if token not in self.tone_cache:
                if self.tone_model is None:
                    self.tone_model = course_tone.model()
                ref = self._reference_inputs(reference)[0]
                if min(ref.shape[:2]) < 2:
                    raise ValueError("参考画面有效范围太小，请换一张图片或改用 13 号分区。")
                self.tone_cache[token] = reconcile(course_tone.prepare(self.tone_model, ref), ref)
                while len(self.tone_cache) > 12:
                    self.tone_cache.popitem(last=False)
            self.tone_cache.move_to_end(token)
            return self.tone_cache[token]

    def analyze(self, target_id, reference_id, time_seconds=0., *, strategy="spatial", auto_frame=False):
        if strategy not in ("tone", "spatial") or type(auto_frame) is not bool:
            raise ValueError("调色方式或定位选项不正确。")
        location = None
        if auto_frame:
            target, reference = self.get_media(target_id), self.get_media(reference_id)
            location = course_locator.locate(self, target, reference, time_seconds)
            time_seconds = location["seconds"]
        # Source decoding, ICC/alpha, identity, alignment and 13-model cache are authoritative.
        record = super().analyze(target_id, reference_id, time_seconds)
        diagnostics = record["diagnostics"]
        route = _route(diagnostics, strategy)
        course = dict(strategy=strategy, route=route, location=location)
        if route == "tone":
            key = self._key(self.get_media(reference_id))
            diagnostics.update(mapping_scope="Estimated fixed sRGB reference curve; no same-frame certificate",
                               curve_sha256=course_tone.CHECKSUM, estimated_response=copy.deepcopy(key))
            course["method"] = key["method"]
            if key.get("shared_palette"):
                course["shared_palette"] = True
        elif route == "spatial":
            # An ordinary spatial request must not depend on curve weights.
            reference = self.get_media(reference_id)
            ref = self._reference_inputs(reference)[0]
            if palette(ref) is not None:
                try:
                    key = self._key(reference)
                except (OSError, ValueError):
                    # The optional curve weights may be missing or invalid.
                    # A previously usable spatial model still works on its own.
                    course["palette_unavailable"] = True
                    key = {}
                if key.get("shared_palette"):
                    diagnostics["palette_key"] = copy.deepcopy(key)
                    course["shared_palette"] = True
        diagnostics["course"] = course
        record["course_sha256"] = _seal(record)
        _json(self._record("mappings", record["id"]), record)
        return copy.deepcopy(record)

    def get_mapping_record(self, mapping_id):
        record = super().get_mapping_record(mapping_id)
        if record.get("course_sha256") != _seal(record):
            raise ValueError("课程工程已变化，请重新分析。")
        return record

    @staticmethod
    def _tone(record):
        return record["diagnostics"].get("course", {}).get("route") == "tone"

    def _verified_key(self, record, target=None):
        self._validated_grid(record["id"], target)
        key = self._key(self.get_media(record["reference_id"]))
        if key != record["diagnostics"]["estimated_response"]:
            raise ValueError("参考曲线已变化，请重新分析。")
        return key

    def get_prepared(self, mapping_id):
        record = self.get_mapping_record(mapping_id)
        if not self._tone(record):
            return super().get_prepared(mapping_id)
        return PreparedTone(self.engine, self._verified_key(record))

    def get_mapping(self, mapping_id):
        record = self.get_mapping_record(mapping_id)
        if not self._tone(record):
            return super().get_mapping(mapping_id)
        rgb = course_tone.continuous_grid(self._verified_key(record))
        return Mapping(np.stack([rgb, rgb]), record["diagnostics"])

    def supports_fixed_cube(self, record):
        return self._tone(record) or super().supports_fixed_cube(record)

    def render(self, mapping_id, rgb, strength, adjustments=None, preview=False, verified_target=None):
        record = self.get_mapping_record(mapping_id)
        if not self._tone(record):
            key = record["diagnostics"].get("palette_key")
            if key and strength != 0:
                local = super().render(mapping_id, rgb, 1., None, preview, verified_target)
                return finish_spatial(rgb, spatial_grade(rgb, local, key), strength, adjustments)
            return super().render(mapping_id, rgb, strength, adjustments, preview, verified_target)
        strength = float(_strength(strength))
        key = self._verified_key(record, verified_target)
        cache_id = (mapping_id, rgb.shape, hashlib.sha256(rgb.tobytes()).hexdigest()) if preview else None
        with self.preview_lock:
            graded = self.preview_cache.get(cache_id)
        if strength == 0:
            graded = rgb
        if graded is None:
            graded = course_tone.apply(rgb, key)
            if preview:
                with self.preview_lock:
                    self.preview_cache[cache_id] = graded
                    while len(self.preview_cache) > 2:
                        self.preview_cache.popitem(last=False)
        return finish_spatial(rgb, graded, strength, adjustments)
