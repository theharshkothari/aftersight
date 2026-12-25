"""Unit tests for fixed-camera foreground retrieval; not semantic detection."""
from pathlib import Path
import tempfile
import unittest
import numpy as np
from PIL import Image
from aftersight.embeddings import ForegroundColor, UnsupportedQuery
from aftersight.config import Settings
from aftersight.service import VideoService


class ForegroundTests(unittest.TestCase):
    def test_static_scene_is_suppressed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            images=[]
            for i in range(5):
                a=np.full((90,160,3),128,np.uint8)
                a[10:30,10:30]=255 # stationary white patch
                if i==3:
                    a[45:65,75:105]=255 # new white foreground
                path=root/f"{i}.png"
                Image.fromarray(a).save(path); images.append(path)
            e=ForegroundColor(); vectors=e.images(images)
            score=vectors@e.text("white")
            self.assertEqual(int(np.argmax(score)),3)
            self.assertGreater(score[3],.002)
            self.assertTrue(all(score[i]==0 for i in (0,1,2,4)))
            self.assertGreater((vectors@e.text("change"))[3],.002)
    def test_static_and_single_frame_have_no_change(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"static.png"
            Image.new("RGB",(160,90),"white").save(p)
            e=ForegroundColor()
            for paths in ([p],[p,p,p]):
                v=e.images(paths)
                self.assertTrue(np.all(v@e.text("white")==0))
                self.assertTrue(np.all(v@e.text("change")==0))
    def test_no_object_query_claim(self):
        with self.assertRaises(UnsupportedQuery):
            ForegroundColor().text("white car entering parking lot")
    def test_foreground_default_filter(self):
        with tempfile.TemporaryDirectory() as td:
            settings=Settings(root=Path(td),engine="foreground")
            svc=VideoService(settings,ForegroundColor())
            self.assertEqual(svc.search("white"),([],0))
