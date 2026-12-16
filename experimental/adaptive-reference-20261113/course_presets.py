"""Course-only source grading and a local, port-independent basic preset library."""
import json
from functools import lru_cache

import numpy as np

from aligned_spatial import PreparedAligned
from course_final_store import FinalCourseStore, _seal
from course_tone.guard import protect
from learned_store import identity_cube
from reference_color_app.adjustments import normalize
from reference_color_app.contracts import Mapping
from reference_color_app.storage import _id, _json
from spatial_render import finish_spatial


@lru_cache(maxsize=1)
def identity_layers():
    layers = np.stack([identity_cube()] * 2)
    layers.flags.writeable = False
    return layers


class PresetStore(FinalCourseStore):
    def source_mapping(self, target_id, time_seconds):
        source = self.get_media(target_id)
        _, meta = self.decode(source, time_seconds)
        diagnostics = dict(course=dict(route="manual", strategy="manual", location=None),
                           mapping_scope="Source pixels with global adjustments only",
                           reference_monochrome=False,
                           inputs=dict(target=dict(metadata=meta, sha256=source["sha256"])))
        record = dict(id=_id(), target_id=target_id, reference_id=None,
                      analysis_time=time_seconds, diagnostics=diagnostics,
                      cache_key=source["sha256"])
        record["course_sha256"] = _seal(record)
        _json(self._record("mappings", record["id"]), record)
        return record

    def _source_only(self, mapping_id, target=None):
        record = self.get_mapping_record(mapping_id)
        if record["reference_id"] is not None:
            return None
        source = target or self.get_media(record["target_id"])
        if source["id"] != record["target_id"] or source["sha256"] != record["cache_key"]:
            raise ValueError("原片已更改，请重新导入。")
        return record

    def get_mapping(self, mapping_id):
        record = self._source_only(mapping_id)
        if record:
            return Mapping(identity_layers(), record["diagnostics"])
        return super().get_mapping(mapping_id)

    def get_prepared(self, mapping_id):
        record = self._source_only(mapping_id)
        if record:
            diag = record["diagnostics"]
            return PreparedAligned(self.engine, None, diag, Mapping(identity_layers(), diag))
        return super().get_prepared(mapping_id)

    def supports_fixed_cube(self, record):
        return record["reference_id"] is None or super().supports_fixed_cube(record)

    def render(self, mapping_id, rgb, strength, adjustments=None, preview=False, verified_target=None):
        if self._source_only(mapping_id, verified_target):
            result = finish_spatial(rgb, rgb, 0., adjustments)
        else:
            result = super().render(mapping_id, rgb, strength, adjustments, preview, verified_target)
        return result if preview else protect(rgb, result)

    def library(self, request):
        with self.lock:
            path = self.root / "basic-presets.json"
            data = json.loads(path.read_text(encoding="utf8")) if path.exists() else dict(items=[], stars=[])
            action = request["action"]
            if action == "read":
                return data
            key = request.get("key")
            items, stars = data["items"], data["stars"]
            if action == "add":
                name = request.get("name")
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 16 or len(items) >= 24:
                    raise ValueError("名称限 1–16 字，最多保存 24 个个人预设。")
                if any(x["name"] == name.strip() for x in items):
                    raise ValueError("已有同名预设，请换一个名称。")
                basic = normalize({"basic": request.get("basic")})["basic"]
                basic.pop("enabled")
                items.append(dict(key=_id(), name=name.strip(), values=basic))
            elif action == "star" and key in [str(i) for i in range(24)] + [x["key"] for x in items]:
                if key in stars:
                    stars.remove(key)
                else:
                    stars.append(key)
            elif action == "remove" and key in [x["key"] for x in items]:
                data["items"] = [x for x in items if x["key"] != key]
                if key in stars:
                    stars.remove(key)
            else:
                raise ValueError("预设已变更，请刷新页面。")
            _json(path, data)
            return data
