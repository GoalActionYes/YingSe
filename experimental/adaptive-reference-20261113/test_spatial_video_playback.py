"""Local playback serves the completed video and retains the download route."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from spatial_workbench import assets, make_spatial_workbench
from test_spatial_store import FakeEngine


class VideoPlaybackTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.server = make_spatial_workbench(Path(root.name), engine=FakeEngine(), enhanced=True)
        worker = Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.identifier = "7" * 32
        self.route = f"/api/jobs/{self.identifier}/play"
        manager = self.server.manager
        media_path = Path(root.name) / "photo.png"
        Image.new("RGB", (12, 12)).save(media_path)
        media = self.server.store.add_media(media_path)
        directory = self.server.store.root / "jobs" / self.identifier
        directory.mkdir()
        (directory / "result.mp4").write_bytes(b"0123456789")
        manager.jobs[self.identifier] = {
            "id": self.identifier, "kind": "mp4", "status": "done", "media_id": media["id"],
        }

    def read(self, route, headers=None):
        with urlopen(Request(self.url + route, headers=headers or {}), timeout=5) as response:
            return response.status, response.headers, response.read()

    def test_playback_and_attachment_are_separate(self):
        status, headers, data = self.read(self.route)
        self.assertEqual(status, 200)
        self.assertEqual(data, b"0123456789")
        self.assertEqual(headers.get_content_type(), "video/mp4")
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        self.assertIsNone(headers["Content-Disposition"])
        status, headers, data = self.read(f"/api/jobs/{self.identifier}/result")
        self.assertEqual(status, 200)
        self.assertEqual(data, b"0123456789")
        self.assertIn("attachment", headers["Content-Disposition"])

    def test_seek_returns_sized_partial_video(self):
        for header, expected, content_range in (
            ("bytes=2-4", b"234", "bytes 2-4/10"),
            ("bytes=8-", b"89", "bytes 8-9/10"),
            ("bytes=-2", b"89", "bytes 8-9/10"),
        ):
            with self.subTest(header=header):
                status, headers, data = self.read(self.route, {"Range": header})
                self.assertEqual((status, data, headers["Content-Range"]), (206, expected, content_range))
        with self.assertRaises(HTTPError) as response:
            self.read(self.route, {"Range": "bytes=10-"})
        response.exception.close()
        self.assertEqual(response.exception.code, 416)
        self.assertEqual(response.exception.headers["Content-Range"], "bytes */10")

    def test_image_has_no_video_and_player_is_scoped(self):
        self.server.manager.jobs[self.identifier]["kind"] = "png"
        with self.assertRaises(HTTPError) as response:
            self.read(self.route)
        response.exception.close()
        self.assertEqual(response.exception.code, 404)
        self.assertNotIn(b'export-video-playback', assets(False)['/'][0])
        self.assertTrue(b'export-video-playback' in assets(True)['/'][0])


if __name__ == "__main__":
    unittest.main()
