from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from reference_color_app import media
from spatial_workbench import make_spatial_workbench
from test_spatial_store import FakeEngine


class DisplayP3VideoTests(unittest.TestCase):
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
