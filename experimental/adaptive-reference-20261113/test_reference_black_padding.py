"""Regression coverage for the explicit reference black padding action."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from spatial_workbench import assets, make_spatial_workbench
from test_spatial_store import FakeEngine


class ReferencePaddingTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.server = make_spatial_workbench(self.root / "state", engine=FakeEngine(), enhanced=True)
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.content = np.full((48, 64, 3), (120, 140, 180), dtype=np.uint8)

    def add(self, frame, name, mode=None):
        source = self.root / name
        Image.fromarray(frame, mode=mode).save(source)
        return self.server.store.add_media(source)

    def padding(self, top, bottom):
        return np.pad(self.content, ((top, bottom), (0, 0), (0, 0)))

    def action(self, identifier):
        request = Request(
            self.origin + "/api/reference-black-padding",
            json.dumps({"reference_id": identifier}).encode(),
            {"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=5) as response:
            return json.load(response)

    def test_explicit_action_retains_original_and_is_reversible(self):
        padded = self.padding(8, 8)
        reference = self.add(padded, "reference.png")
        full_before, _ = self.server.store.decode(reference)
        np.testing.assert_array_equal(full_before, padded)
        result = self.action(reference["id"])
        cropped = result["media"]
        self.assertNotEqual(cropped["id"], reference["id"])
        self.assertEqual(result["rows_per_edge"], 8)
        self.assertEqual((cropped["metadata"]["width"], cropped["metadata"]["height"]), (64, 48))
        stored_crop = self.server.store.get_media(cropped["id"])
        np.testing.assert_array_equal(self.server.store.decode(stored_crop)[0], self.content)
        self.assertEqual(self.server.store.get_media(reference["id"])["sha256"], reference["sha256"])
        self.assertEqual(self.action(cropped["id"])["media"]["id"], reference["id"])

    def test_noop_for_ambiguous_or_unsupported_pixels(self):
        near_black = self.padding(8, 8)
        near_black[:8] = 1
        near_black[-8:] = 1
        alpha = np.dstack((self.padding(8, 8), np.full((64, 64), 255, np.uint8)))
        alpha[0, 0, 3] = 0
        controls = (
            ("original", self.content), ("all-black", np.zeros_like(self.content)),
            ("one-side", self.padding(8, 0)), ("asymmetric", self.padding(8, 9)),
            ("oversize", self.padding(25, 25)), ("near-black", near_black), ("alpha", alpha),
        )
        for name, frame in controls:
            with self.subTest(name=name):
                reference = self.add(frame, name + ".png")
                self.assertEqual(self.action(reference["id"])["media"]["id"], reference["id"])
        self.assertEqual(len(list((self.server.store.root / "media").glob("*.json"))), len(controls))

    def test_candidate_assets_and_invalid_request(self):
        self.assertNotIn(b"reference-black-padding", assets(False)["/"][0])
        self.assertTrue(b'id="reference-black-padding"' in assets(True)["/"][0])
        self.assertIn(b"/api/reference-black-padding", assets(True)["/app.js"][0])
        with self.assertRaises(HTTPError) as error:
            self.action("../reference")
        error.exception.close()
        self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
