from pathlib import Path
import io
import json
import subprocess
import tempfile
import unittest

from aftersight.config import Settings
from aftersight.embeddings import ColorBaseline
from aftersight.media import MediaError, probe
from aftersight.service import VideoService


class BrowserRecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A non-seekable, generated WebM with no duration metadata, as can
        # happen with a browser MediaRecorder. This is not real camera footage.
        result=subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
            "color=c=blue:s=320x180:r=15:d=4","-an","-c:v","libvpx","-threads","2",
            "-deadline","realtime","-f","webm","-live","1","pipe:1"],
            check=True,capture_output=True)
        cls.video=result.stdout

    def test_webm_without_duration_can_index_and_play(self):
        with tempfile.TemporaryDirectory() as root:
            settings=Settings(root=Path(root),engine="color",interval=1)
            service=VideoService(settings,ColorBaseline())
            rec=service.ingest(io.BytesIO(self.video),"webcam.webm","Camera A")
            self.assertTrue(3900<=rec["duration_ms"]<=4100)
            self.assertEqual(rec["sample_count"],4)
            hits,_=service.search("blue",camera="Camera A",min_score=.5,top_k=1)
            self.assertEqual(len(hits),1)
            self.assertEqual(hits[0]["camera"],"Camera A")
            clip=service.clip(rec["id"],1000,3000)
            self.assertTrue(clip.stat().st_size>0)
            f=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration",
                              "-of","json",str(clip)],check=True,capture_output=True)
            self.assertAlmostEqual(float(json.loads(f.stdout)["format"]["duration"]),2.0,delta=.2)

    def test_missing_duration_cannot_bypass_maximum(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"webcam.webm"
            path.write_bytes(self.video)
            with self.assertRaises(MediaError):
                probe(path,Settings(root=Path(root),engine="color",max_duration=2))
