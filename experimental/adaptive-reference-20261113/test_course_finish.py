"""Byte-for-byte checks on the course preview and video delivery paths."""
import base64
import io
import hashlib
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from course_final_store import PrivateDecoder
import unittest

import numpy as np
from PIL import Image

from course_lookup import finish_neutral_video
from reference_color_app.adjustments import normalize
from spatial_render import finish_spatial
from spatial_workbench import _course_preview_png, png


class CourseFinish(unittest.TestCase):
    def test_every_pair_every_slider_tick(self):
        levels=np.arange(256,dtype=np.uint8)
        rgb=np.broadcast_to(levels[None,:,None],(256,256,3))
        graded=np.broadcast_to(levels[:,None,None],(256,256,3))
        for s in [i/100 for i in range(101)]+[.55555555,.001222,.9999999]:
            got=finish_neutral_video(rgb,graded,s,None)
            np.testing.assert_array_equal(got,finish_spatial(rgb,graded,s))
            self.assertFalse(np.shares_memory(rgb,got) or np.shares_memory(graded,got))

    def test_fractional_overrides_and_disabled_manual(self):
        rng=np.random.default_rng(153)
        x,y=rng.integers(0,256,size=(2,134,218,3),dtype=np.uint8)
        for adj in ({"basic":{"temperature":-9}},{"curves":{"rgb":[[0,0],[.4,.43],[1,1]]}},
                    {"hsl":{"blue":[8,10,-4]}},{"basic":{"enabled":False,"brightness":9}},normalize()):
            for s in [0,.73,1]:
                a=finish_neutral_video(x,y,s,adj)
                np.testing.assert_array_equal(a,finish_spatial(x,y,s,adj))

    def test_rejects_bad_inputs(self):
        x=np.zeros((1,5,3),np.uint8)
        for y,s in [(x[:,:2],.77),(x,-1),(x,True),(x,np.nan),(x.astype(float),.8)]:
            with self.assertRaises(ValueError):
                finish_neutral_video(x,y,s,None)

    @unittest.skipUnless(os.name=="nt", "Windows teaching copy")
    def test_only_private_decoder_is_pinned_and_released(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td).resolve()/"copy.bin"
            g=f.with_name("external.bin")
            f.write_bytes(b"example")
            g.write_bytes(b"other")
            with g.open("rb+"):
                d=PrivateDecoder(f)
                try:
                    with patch("course_final_store._shared_read",side_effect=PermissionError):
                        self.assertEqual(d(f),hashlib.sha256(b"example").hexdigest())
                        self.assertIsNone(d.stream)
                    self.assertEqual(d(f),hashlib.sha256(b"example").hexdigest())
                    self.assertIsNotNone(d.stream)
                    with patch("course_final_store._shared_read",side_effect=AssertionError):
                        self.assertEqual(d(f),hashlib.sha256(b"example").hexdigest())
                    with self.assertRaises(PermissionError):
                        with f.open("rb+"):
                            pass
                    self.assertEqual(f.read_bytes(),b"example")
                    self.assertEqual(d(g),hashlib.sha256(b"other").hexdigest())
                    g.write_bytes(b"updated")
                    self.assertEqual(d(g),hashlib.sha256(b"updated").hexdigest())
                finally:
                    d.close()
            f.write_bytes(b"new")
            try:
                self.assertEqual(d(f),hashlib.sha256(b"new").hexdigest())
            finally:
                d.close()

    def test_identical_decoded_previews(self):
        def rgb(data):
            self.assertTrue(data.startswith("data:image/png;base64,"))
            with Image.open(io.BytesIO(base64.b64decode(data.split(",")[1]))) as im:
                return np.asarray(im.convert("RGB"))
        rng=np.random.default_rng(9)
        for h,w in [(7,9),(540,960),(960,1440),(1280,1920)]:
            image=rng.integers(0,256,(h,w,3),dtype=np.uint8)
            np.testing.assert_array_equal(rgb(_course_preview_png(image)),rgb(png(image)))


if __name__=="__main__":
    unittest.main()
