"""Prepare explicitly tagged Display P3 SDR video for the sRGB workbench."""
import hashlib
import json
from pathlib import Path
import re

from reference_color_app import media, pipeline
from spatial_store import SpatialStore


COLOR_FILTER = 'zscale=primaries=bt709:transfer=iec61966-2-1:matrix=gbr:range=full'


def display_p3_filter(metadata):
    # The probe uses matrix/primaries/transfer after the full/limited flag.
    # Only the two supported matrices have a verified conversion path.
    if metadata.get('kind') == 'video' and re.search(
        r'\((?:pc|tv), (?:gbr|bt709)/smpte432/iec61966-2-1(?=[,)\s]|$)',
        metadata.get('video_stream', ''),
    ):
        # Keep the source precision through conversion. The final RGB8
        # decoder then uses the same precision boundary as ordinary inputs.
        depth = max(metadata.get('component_bit_depths') or (0,))
        if depth in (8, 10):
            planar_format = 'gbrp10le' if depth == 10 else 'gbrp'
            return f'{COLOR_FILTER},format={planar_format}'
    return None


def consistent_rgb8_filter(metadata):
    if (metadata.get('kind') == 'video'
            and max(metadata.get('component_bit_depths') or (0,)) == 10
            and re.search(r'\(pc, gbr/(?:bt709|smpte432)/iec61966-2-1(?=[,)\s]|$)',
                          metadata.get('video_stream', ''))):
        return f'{COLOR_FILTER},format=gbrp'
    return display_p3_filter(metadata)


class CourseVideoColorStore(SpatialStore):
    """Use the same sRGB work area for supported videos and reference photos."""

    video_color_filter = staticmethod(display_p3_filter)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.display_p3_video_tag = pipeline.file_sha256(Path(__file__))

    def _identity(self, target, reference, time_seconds):
        identity, key = super()._identity(target, reference, time_seconds)
        metadata = identity['decoder']['target']
        selected = self.video_color_filter(metadata)
        if selected is None:
            return identity, key
        identity['display_p3_video'] = self.display_p3_video_tag
        if selected != display_p3_filter(metadata):
            identity['consistent_video_colors'] = True
        return identity, hashlib.sha256(
            json.dumps(identity, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()

    def decode(self, record, time_seconds=0., *, reference=False):
        if record['kind'] != 'video':
            return super().decode(record, time_seconds, reference=reference)
        rgb, metadata = media.decode_frame(
            record['path'], time_seconds, prepare_video_filter=self.video_color_filter,
        )
        selected = self.video_color_filter(metadata)
        if selected is not None:
            legacy = display_p3_filter(metadata)
            metadata['spatial_color_preparation'] = {
                'source_profile': 'Display P3' if legacy is not None else 'sRGB',
                'policy': ('SDR ten-bit RGB to sRGB with shared RGB8 quantization'
                           if selected != legacy else 'SDR Display P3 video to sRGB before RGB8 quantization'),
            }
        return rgb, metadata


class ConsistentVideoColorStore(CourseVideoColorStore):
    video_color_filter = staticmethod(consistent_rgb8_filter)
