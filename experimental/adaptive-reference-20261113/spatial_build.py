"""Snapshot identity used by the owned launcher and the running UI service."""
import hashlib
from pathlib import Path


def build_tag(enhanced=False, *, monochrome_reference=False, consistent_video_colors=False, course_final=False):
    base=Path(__file__).parent;root=base.parents[1];digest=hashlib.sha256()
    files=[base/name for name in ['spatial_build.py','spatial_workbench.py','spatial_store.py','spatial_jobs.py','spatial_render.py','triplet_color.py','training_checks.py','DisplayP3-v4.icc']]
    files.extend([base/'aligned_spatial.py',base/'frame_transfer.py'])
    files += [root/'reference_color_app'/name for name in ['aligned_reference.py','lut.py','adjustments.py','jobs.py','server.py','web/index.html','web/app.js','web/styles.css','web/adjustments.js','web/history.js']]
    if enhanced:
        files.append(root/'reference_color_app/media.py')
        files.extend([base/'spatial_video_playback.py',base/'spatial_video_color.py',base/'editing_movie.py',base/'reference_black_padding.py',base/'reference_black_padding.js',base/'spatial_live_strength.js'])
        files.extend([base/'temporal_grid.py',base/'spatial_strength_preview.js',base/'spatial_manual_worker.js',base/'spatial_manual_preview.js']);digest.update(b'multiref-temporal-v1')
    if monochrome_reference:
        digest.update(b'monochrome-reference-v1')
    if consistent_video_colors:
        digest.update(b'consistent-video-colors-v1')
    if course_final:
        digest.update(b'course-final-v1')
        files.extend(base/n for n in ['course_examples.py', 'course_presets.py', 'course_final_store.py', 'course_locator.py', 'course_lookup.py',
                                     'course_assets.py', 'course_controls.js', 'course_controls.css', 'course_preflight.py'])
        files.extend(sorted((base/'course_tone').glob('*.py')))
    for path in files:digest.update(path.name.encode()+b'\0'+path.read_bytes())
    return digest.hexdigest()
