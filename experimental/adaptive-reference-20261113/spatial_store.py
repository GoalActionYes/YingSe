"""Spatial-grid persistence, separate from all stable/global workspaces."""
import copy
import hashlib
import json
import math
import io
import os
from collections import OrderedDict
from pathlib import Path
import threading
import zipfile
import zlib
import numpy as np
from PIL import Image,ImageOps,ImageCms
import torch
from reference_color_app import media,pipeline
from reference_color_app.storage import Store,VERSION,_id,_json
from reference_color_app.contracts import Mapping
from reference_color_app.adjustments import normalize
from reference_color_app.lut import _strength
from learned_store import identity_cube
from spatial_render import PreparedSpatial,CHECKPOINT_SHA,finish_spatial,monochrome_basis
from triplet_color import to_srgb
from aligned_spatial import PreparedAligned
from reference_color_app.aligned_reference import fit_aligned,make_mapping


DISPLAY_P3_PROFILE = Path(__file__).with_name('DisplayP3-v4.icc')
LINEAR_BT709 = 'linear BT.709 RGB'
PNG_CICP_SPACES = {
    b'\x01\x0d\x00\x01': 'sRGB',
    b'\x0c\x0d\x00\x01': 'Display P3',
    b'\x01\x08\x00\x01': LINEAR_BT709,
}


def png_cicp_space(path):
    """Read the color tag before PNG palette and image data, skipping other chunks."""
    tag = None
    with open(path, 'rb') as source:
        source.seek(8)  # Existing image validation has checked the signature.
        while len(header := source.read(8)) == 8:
            size = int.from_bytes(header[:4], 'big')
            kind = header[4:]
            if kind in (b'PLTE', b'IDAT', b'IEND'):
                break
            if kind != b'cICP':
                source.seek(size + 4, os.SEEK_CUR)
                continue
            if tag is not None or size != 4:
                return None
            tag, crc = source.read(4), source.read(4)
            if len(tag) != 4 or len(crc) != 4 or zlib.crc32(kind + tag) != int.from_bytes(crc, 'big'):
                return None
    return PNG_CICP_SPACES.get(tag)



SRGB_CHROMATICITY = (.3127, .3290, .6400, .3300, .3000, .6000, .1500, .0600)


def _linear_to_srgb_byte(value):
    linear = value / 255
    encoded = 12.92 * linear if linear <= .0031308 else 1.055 * linear ** (1 / 2.4) - .055
    return round(255 * encoded)


LINEAR_RGB_TO_SRGB_LUT = [_linear_to_srgb_byte(value) for value in range(256)] * 3


def reference_alpha(image):
    if 'A' in image.getbands():
        return image.getchannel('A')
    return image.convert('RGBA').getchannel('A') if 'transparency' in image.info else None


def opaque_content_bounds(alpha):
    bounds = alpha.getbbox()
    if bounds is None or bounds == (0, 0, *alpha.size):
        return None
    return bounds if alpha.crop(bounds).getextrema() == (255, 255) else None


def visible_reference_samples(rgb, alpha):
    # Model conditioning uses only a histogram of the 256x256 reference.
    # Sample colors in proportion to coverage rather than inventing a matte.
    # Premultiplied resizing prevents hidden RGB from bleeding at edges.
    image = Image.fromarray(rgb)
    image.putalpha(alpha)
    if max(image.size) > 256:
        image.thumbnail((256, 256), Image.Resampling.BOX)
    pixels = np.asarray(image).reshape(-1, 4)
    cumulative = np.cumsum(pixels[:, 3], dtype=np.int64)
    if cumulative[-1] == 0:
        index = np.argmax(np.asarray(alpha))
        return np.broadcast_to(rgb.reshape(-1, 3)[index], (256, 256, 3)).copy()
    size = 256 * 256
    ranks = ((2 * np.arange(size, dtype=np.int64) + 1) * cumulative[-1]) // (2 * size)
    indices = np.searchsorted(cumulative, ranks, side='right')
    return pixels[indices, :3].reshape(256, 256, 3)


class SpatialStore(Store):
    def __init__(self,root,engine,identity_tag=None,*,monochrome_reference=False):
        super().__init__(root);self.engine=engine;self.render_lock=threading.RLock();self.preview_lock=threading.RLock();self.preview_cache=OrderedDict()
        self.identity_lock=threading.RLock();self.probe_cache=OrderedDict()
        self.monochrome_reference = monochrome_reference
        names=['spatial_render.py','frame_transfer.py','spatial_store.py','triplet_color.py','training_checks.py','aligned_spatial.py',DISPLAY_P3_PROFILE.name]
        self.engine_tag=identity_tag or hashlib.sha256((getattr(engine,'checkpoint_sha',CHECKPOINT_SHA)+''.join(pipeline.file_sha256(Path(__file__).with_name(n)) for n in names)).encode()).hexdigest()

        if self.monochrome_reference:
            self.engine_tag = hashlib.sha256((self.engine_tag + ':monochrome-reference-v1').encode()).hexdigest()

    def _reference_is_monochrome(self, diagnostics):
        if not self.monochrome_reference:
            return False
        selected = diagnostics.get('reference_monochrome')
        if type(selected) is not bool:
            raise ValueError('黑白参考缓存损坏，请重新分析')
        return selected

    def _identity(self,target,reference,time_seconds):
        # Callers supply freshly SHA-verified owned media. Reuse only the
        # metadata probe, keyed by those bytes and the current decoder/code.
        fingerprint=pipeline.algorithm_fingerprint()
        checksum = getattr(self, "decoder_checksum", pipeline.file_sha256)
        decoder_sha=checksum(media.ffmpeg_path()) if target['kind']=='video' else None
        decoder={}
        for name,record in [('target',target),('reference',reference)]:
            key=(str(Path(record['path']).resolve()),record['sha256'],record['kind'],decoder_sha if record['kind']=='video' else None,fingerprint)
            with self.identity_lock:
                metadata=self.probe_cache.get(key)
                if metadata is not None:self.probe_cache.move_to_end(key)
            if metadata is None:
                metadata=media.probe_media(record['path']);metadata.pop('metadata_text',None)
                with self.identity_lock:
                    self.probe_cache[key]=copy.deepcopy(metadata)
                    while len(self.probe_cache)>32:self.probe_cache.popitem(last=False)
            decoder[name]=copy.deepcopy(metadata)
        if decoder_sha is not None:decoder['ffmpeg_sha256']=decoder_sha
        identity=dict(version=VERSION,target=target['sha256'],reference=reference['sha256'],time_seconds=time_seconds,
            codefingerprint=fingerprint,decoder=decoder,spatial_engine=self.engine_tag)
        return identity,hashlib.sha256(json.dumps(identity,sort_keys=True,allow_nan=False).encode()).hexdigest()

    def decode(self,record,time_seconds=0.,*,reference=False):
        if record['kind']=='video':return media.decode_frame(record['path'],time_seconds)
        rgb, metadata, _ = self._decode_still(record, reference=reference)
        return rgb, metadata

    def _decode_still(self, record, *, reference):
        media.decode_image(record['path'])  # Preserve the app's precision checks.
        with Image.open(record['path']) as image:
            oriented=ImageOps.exif_transpose(image)
            cicp = png_cicp_space(record['path']) if image.format == 'PNG' else None
            profile_bytes = oriented.info.get('icc_profile') if cicp is None else None
            alpha = reference_alpha(oriented) if reference and image.format in ('PNG', 'WEBP') else None
            bounds = opaque_content_bounds(alpha) if alpha is not None else None
            # Native gray and CMYK profiles must be applied to the original channels.
            cmyk_profile = None
            if profile_bytes and oriented.mode in ('L', 'LA', 'CMYK'):
                profile = ImageCms.ImageCmsProfile(io.BytesIO(profile_bytes))
                space = profile.profile.xcolor_space.strip()
                if oriented.mode in ('L', 'LA') and space == 'GRAY':
                    oriented = ImageCms.profileToProfile(
                        oriented.getchannel('L'), profile, ImageCms.createProfile('sRGB'),
                        outputMode='RGB', renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                    )
                elif oriented.mode == 'CMYK' and space == 'CMYK':
                    try:
                        oriented = ImageCms.profileToProfile(
                            oriented, profile, ImageCms.createProfile('sRGB'),
                            outputMode='RGB', renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                        )
                    except ImageCms.PyCMSError as exc:
                        raise ValueError('Cannot honor embedded ICC profile') from exc
                    cmyk_profile = ImageCms.getProfileDescription(profile).strip()
            normalized=oriented.convert('RGB')
            if cicp == 'Display P3':
                normalized.info['icc_profile'] = DISPLAY_P3_PROFILE.read_bytes()
            elif cicp in ('sRGB', LINEAR_BT709):
                normalized.info.pop('icc_profile', None)
            png_linear = (
                image.format == 'PNG' and cicp is None and not profile_bytes
                and 'srgb' not in oriented.info and oriented.info.get('gamma') == 1.0
                and oriented.info.get('chromaticity', SRGB_CHROMATICITY) == SRGB_CHROMATICITY
            )
            if png_linear or cicp == LINEAR_BT709:
                normalized = normalized.point(LINEAR_RGB_TO_SRGB_LUT)
            prepared,info=to_srgb(normalized)
            if cicp is not None:
                info.update(policy='PNG cICP to sRGB', source_profile=cicp)
            elif png_linear:
                info.update(policy='PNG linear RGB to sRGB', source_profile='linear sRGB (gAMA)')
            if cmyk_profile is not None:
                info.update(original_mode='CMYK', source_profile=cmyk_profile)
        metadata = dict(record['metadata'], spatial_color_preparation=info)
        if bounds is not None:
            metadata['reference_content_bounds'] = list(bounds)
        return np.array(prepared), metadata, alpha

    def _reference_inputs(self, record):
        rgb, metadata, alpha = self._decode_still(record, reference=True)
        bounds = metadata.get('reference_content_bounds')
        if bounds is not None:
            left, top, right, bottom = bounds
            return rgb[top:bottom, left:right], rgb, metadata, None
        if alpha is not None:
            low, high = alpha.getextrema()
            if low == 0 and high > 0:
                metadata['reference_alpha_weighted'] = True
                return visible_reference_samples(rgb, alpha), rgb, metadata, np.asarray(alpha)
        return rgb, None, metadata, None

    def decode_reference(self, record):
        reference, original, metadata, _ = self._reference_inputs(record)
        return reference, original, metadata

    def analyze(self,target_id,reference_id,time_seconds=0.):
        if isinstance(time_seconds,(bool,str)) or not math.isfinite(float(time_seconds)) or float(time_seconds)<0:raise ValueError('无效分析时间')
        time_seconds=float(time_seconds)
        with self.lock:
            target,reference=self.get_media(target_id),self.get_media(reference_id)
            if reference['kind']!='image':raise ValueError('参考素材必须是图片')
            identity,key=self._identity(target,reference,time_seconds);cache_hit=False
            try:
                cached = self._load(key,identity)
                self._reference_is_monochrome(cached.diagnostics)
                self._grid(key);cache_hit=True
            except (ValueError,OSError,KeyError,EOFError,zipfile.BadZipFile,zlib.error):
                rgb,meta=self.decode(target,time_seconds);ref,original_ref,rmeta,reference_alpha=self._reference_inputs(reference)
                exact_identity = (reference_alpha is None and np.array_equal(rgb, ref)) or (
                    original_ref is not None and np.array_equal(rgb, original_ref)
                )
                with self.render_lock:prepared=self.engine.prepare(rgb,ref)
                grid=prepared.grid.detach().cpu().numpy().astype(np.float32)
                cube=identity_cube();layers=np.stack([cube,cube])
                aligned=dict(accepted=False,reason='Not enabled for this profile')
                if getattr(self.engine,'profile',None)=='multiref-v1' and not exact_identity:
                    if reference_alpha is None:
                        aligned=fit_aligned(rgb,ref)
                    else:
                        aligned=fit_aligned(rgb,original_ref,reference_alpha=reference_alpha)
                    if aligned['accepted']:layers=make_mapping(aligned).layers
                diagnostics=dict(engine='spatial',exact_identity=exact_identity,model_identity=self.engine_tag,
                    certified_aligned=aligned,
                    grid_sha256=hashlib.sha256(grid.tobytes()).hexdigest(),grid_shape=list(grid.shape),
                    mapping_scope='Spatial bilateral grid; identity LUT is a project transport placeholder, never an export',
                    strength_policy='Linear original/graded blend; manual controls applied afterwards',
                    research_scope='Noncommercial academic prototype',analysis=prepared.diagnostics,
                    inputs=dict(target=dict(metadata=meta,sha256=target['sha256']),reference=dict(metadata=rmeta,sha256=reference['sha256'])))
                if self.monochrome_reference:
                    diagnostics['reference_monochrome'] = (
                        np.array_equal(ref[..., 0], ref[..., 1]) and np.array_equal(ref[..., 0], ref[..., 2])
                    )
                if aligned['accepted']:diagnostics['mapping_scope']='Certified same-frame affine LUT; independent product policy, not recovered native logic'
                temp=self.root/'cache'/('.'+_id()+'.npz')
                try:
                    np.savez_compressed(temp,layers=layers,grid=grid);os.replace(temp,self.root/'cache'/(key+'.npz'))
                finally:temp.unlink(missing_ok=True)
                _json(self.root/'cache'/(key+'.json'),dict(version=VERSION,identity=identity,layer_sha256=pipeline.layer_sha256(layers),diagnostics=diagnostics))
            mapping=self._load(key,identity);identifier=_id()
            record=dict(id=identifier,target_id=target_id,reference_id=reference_id,analysis_time=time_seconds,
                codefingerprint=identity['codefingerprint'],cache_key=key,identity=identity,diagnostics=mapping.diagnostics,cache_hit=cache_hit)
            _json(self._record('mappings',identifier),record);return copy.deepcopy(record)

    def _grid(self,key):
        meta=json.loads((self.root/'cache'/(key+'.json')).read_text(encoding='utf-8'))
        with np.load(self.root/'cache'/(key+'.npz'),allow_pickle=False) as archive:grid=archive['grid'].copy()
        if grid.shape!=(1,13,8,16,16) or grid.dtype!=np.float32 or not np.isfinite(grid).all() or hashlib.sha256(grid.tobytes()).hexdigest()!=meta['diagnostics']['grid_sha256']:
            raise ValueError('局部调色缓存损坏，请重新分析')
        return grid

    def _validated_grid(self,mapping_id,verified_target=None):
        record=self.get_mapping_record(mapping_id)
        target=verified_target if verified_target is not None else self.get_media(record['target_id'])
        if target['id']!=record['target_id']:raise ValueError('Preview source does not match mapping')
        reference=self.get_media(record['reference_id']);identity,key=self._identity(target,reference,record['analysis_time'])
        if identity!=record['identity'] or key!=record['cache_key']:raise ValueError('调色模型或素材已更新，请重新分析')
        cached = self._load(key,identity)
        if self._reference_is_monochrome(cached.diagnostics) != self._reference_is_monochrome(record['diagnostics']):
            raise ValueError('黑白参考映射与缓存不一致，请重新分析')
        return self._grid(key),record

    def get_prepared(self,mapping_id):
        grid,record=self._validated_grid(mapping_id)
        diagnostics = record['diagnostics']['analysis']
        if self.monochrome_reference:
            diagnostics = dict(diagnostics, reference_monochrome=self._reference_is_monochrome(record['diagnostics']))
        if record['diagnostics'].get('certified_aligned',{}).get('accepted'):
            mapping=self._load(record['cache_key'],record['identity'])
            return PreparedAligned(self.engine,torch.from_numpy(grid).to(self.engine.device),diagnostics,mapping)
        return PreparedSpatial(self.engine,torch.from_numpy(grid).to(self.engine.device),diagnostics)

    def render(self,mapping_id,rgb,strength,adjustments=None,preview=False,verified_target=None):
        strength=float(_strength(strength));settings=normalize(adjustments)
        grid,record=self._validated_grid(mapping_id,verified_target)
        key=(mapping_id,rgb.shape,hashlib.sha256(rgb.tobytes()).hexdigest())
        graded=None
        if strength==0 or record['diagnostics']['exact_identity']:graded=rgb
        elif preview:
            with self.preview_lock:
                if key in self.preview_cache:
                    graded=self.preview_cache.pop(key);self.preview_cache[key]=graded
        if graded is None:
            with self.render_lock:
                if record['diagnostics'].get('certified_aligned',{}).get('accepted'):
                    mapping=self._load(record['cache_key'],record['identity'])
                    prepared=PreparedAligned(self.engine,grid,record['diagnostics']['analysis'],mapping)
                else:prepared=PreparedSpatial(self.engine,torch.from_numpy(grid).to(self.engine.device),record['diagnostics']['analysis'])
                graded=prepared.apply(rgb,1)
            if self._reference_is_monochrome(record['diagnostics']):
                graded = monochrome_basis(graded)
            if preview:
                with self.preview_lock:
                    self.preview_cache[key]=graded
                    while len(self.preview_cache)>2:self.preview_cache.popitem(last=False)
        return finish_spatial(rgb,graded,strength,settings)

    def supports_fixed_cube(self, record):
        diagnostics = record['diagnostics']
        return (
            diagnostics.get('certified_aligned', {}).get('accepted') is True
            and not self._reference_is_monochrome(diagnostics)
        )

    def save_project(self,mapping_id,strength,output_settings=None):
        if output_settings and output_settings.get('kind') == 'cube':
            if not self.supports_fixed_cube(self.get_mapping_record(mapping_id)):
                raise ValueError('当前参考需要随画面位置调色或启用了纯黑白处理，请选择图片或视频。')
        self.get_prepared(mapping_id)
        return super().save_project(mapping_id,strength,output_settings)
