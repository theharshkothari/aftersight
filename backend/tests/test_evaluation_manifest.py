import argparse
import json
from pathlib import Path
import tempfile
import unittest
from scripts.evaluate_live import load_manifest, matches, run


class RealEvaluationManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/"clip.mp4").write_bytes(b"placeholder for manifest-validation tests only")
        self.path=self.root/"manifest.json"
        self.data={"recordings":[{"file":"clip.mp4","camera":"A","authorized":True,
                                  "cloud_allowed":False}],"queries":[{"id":"q1","query":"red bag",
                                  "expected":{"camera":"A","start_ms":1000,"end_ms":2000}}]}

    def tearDown(self):
        self.temp.cleanup()

    def manifest(self):
        self.path.write_text(json.dumps(self.data))
        return self.path

    def test_cloud_permission_not_implied_by_local_permission(self):
        with self.assertRaisesRegex(ValueError,"cloud verification"):
            load_manifest(self.manifest(),True)
        records,queries,_=load_manifest(self.manifest(),False)
        self.assertEqual(records[0]["camera"],"A")
        self.assertEqual(queries[0]["id"],"q1")

    def test_no_processing_without_explicit_local_authorization(self):
        self.data["recordings"][0]["authorized"]=False
        with self.assertRaisesRegex(ValueError,"authorized"):
            load_manifest(self.manifest(),False)

    def test_ground_truth_requires_camera_and_timestamp(self):
        self.assertTrue(matches({"camera":"A","timestamp_ms":1500},self.data["queries"][0]["expected"]))
        self.assertFalse(matches({"camera":"B","timestamp_ms":1500},self.data["queries"][0]["expected"]))
        self.assertFalse(matches({"camera":"A","timestamp_ms":2500},self.data["queries"][0]["expected"]))
        self.assertFalse(matches({"camera":"A","timestamp_ms":1500},None))

    def test_color_engine_refuses_cloud_mode(self):
        args=argparse.Namespace(allow_cloud=True,prompt_key=False,engine='color')
        with self.assertRaisesRegex(ValueError,'color baseline is local-only'):
            run(args)

    def test_local_only_refuses_untranslated_query(self):
        self.data["queries"][0]["language"]="gu-IN"
        with self.assertRaisesRegex(ValueError,"English"):
            load_manifest(self.manifest(),False)
