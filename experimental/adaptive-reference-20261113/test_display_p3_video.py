from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np
from PIL import Image

from reference_color_app import media
from spatial_workbench import make_spatial_workbench
from test_spatial_store import FakeEngine


class DisplayP3VideoTests(unittest.TestCase):
    def test_consistent_video_colors_share_rgb8_and_isolate_cache_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            default = make_spatial_workbench(root / "default", engine=FakeEngine(), enhanced=True)
            self.addCleanup(default.server_close)
            trial = make_spatial_workbench(root / "trial", engine=FakeEngine(), enhanced=True,
                                           consistent_video_colors=True)
            self.addCleanup(trial.server_close)
            self.assertNotEqual(default.build_tag, trial.build_tag)
            targets = {}
            for profile, rgb10 in (("bt709", (702, 425, 289)), ("smpte432", (663, 438, 314))):
                path = root / f"{profile}.mkv"
                pixels = np.full((16, 16, 3), rgb10, dtype="<u2")
                planar = pixels[:, :, [1, 2, 0]].transpose(2, 0, 1).tobytes()
                subprocess.run([
                    str(media.ffmpeg_path()), "-v", "error", "-nostdin",
                    "-f", "rawvideo", "-pix_fmt", "gbrp10le", "-s", "16x16", "-r", "25", "-i", "pipe:0",
                    "-vf", f"setparams=colorspace=gbr:range=full:color_primaries={profile}:color_trc=iec61966-2-1",
                    "-frames:v", "1", "-c:v", "ffv1", str(path),
                ], input=planar, check=True, timeout=15)
                targets[profile] = path

            photo = root / "reference.png"
            Image.new("RGB", (16, 16), (90, 60, 100)).save(photo)
            for profile, path in targets.items():
                record = trial.store.add_media(path)
                decoded, info = trial.store.decode(record)
                np.testing.assert_array_equal(decoded, np.full((16, 16, 3), (175, 106, 72), dtype=np.uint8))
                self.assertEqual(trial.store.video_color_filter(info).split(",")[-1], "format=gbrp")
                self.assertNotEqual(trial.store.video_color_filter(info), default.store.video_color_filter(info))
                original_target = default.store.add_media(path)
                original_ref = default.store.add_media(photo)
                trial_ref = trial.store.add_media(photo)
                old_identity, before = default.store._identity(original_target, original_ref, 0)
                new_identity, after = trial.store._identity(record, trial_ref, 0)
                self.assertNotEqual(before, after)
                self.assertNotIn("consistent_video_colors", old_identity)
                self.assertIn("consistent_video_colors", new_identity)

            for metadata in (
                {"kind": "image"},
                {"kind": "video", "component_bit_depths": [8],
                 "video_stream": "bgr0(pc, gbr/smpte432/iec61966-2-1)"},
                {"kind": "video", "component_bit_depths": [10],
                 "video_stream": "gbrp10le(pc, gbr/smpte432/bt709)"},
            ):
                self.assertEqual(trial.store.video_color_filter(metadata), default.store.video_color_filter(metadata))

    def test_explicit_display_p3_is_normalized_before_analysis_and_frame_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plain = make_spatial_workbench(root / "legacy", engine=FakeEngine())
            course = make_spatial_workbench(root / "course", engine=FakeEngine(), enhanced=True)
            try:
                for transfer in ("iec61966-2-1", "bt709"):
                    with self.subTest(transfer=transfer):
                        path = root / f"{transfer}.mkv"
                        # In-gamut P3 RGB (166, 109, 78) converts to approximately
                        # (175, 106, 72) in the app's sRGB working space.
                        source = np.full((32, 32, 3), (166, 109, 78), dtype=np.uint8)
                        subprocess.run([
                            str(media.ffmpeg_path()), "-hide_banner", "-loglevel", "error", "-nostdin",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "32x32", "-r", "25", "-i", "pipe:0",
                            "-vf", f"format=bgr0,setparams=colorspace=gbr:range=full:"
                                   f"color_primaries=smpte432:color_trc={transfer}",
                            "-frames:v", "1", "-c:v", "ffv1", str(path),
                        ], input=source.tobytes(), check=True, timeout=15)
                        record = course.store.add_media(path)
                        old_record = plain.store.add_media(path)
                        before, original_meta = plain.store.decode(old_record)
                        after, prepared_meta = course.store.decode(record)
                        self.assertIn(f"smpte432/{transfer}", original_meta["video_stream"])
                        np.testing.assert_array_equal(before, source)
                        if transfer == "iec61966-2-1":
                            np.testing.assert_allclose(after[0, 0], (175, 106, 72), atol=2, rtol=0)
                            self.assertEqual(prepared_meta["spatial_color_preparation"]["source_profile"], "Display P3")
                        else:
                            np.testing.assert_array_equal(after, before)
                            self.assertNotIn("spatial_color_preparation", prepared_meta)
                            self.assertEqual(prepared_meta["video_stream"], original_meta["video_stream"])
            finally:
                plain.server_close()
                course.server_close()


if __name__ == "__main__":
    unittest.main()
