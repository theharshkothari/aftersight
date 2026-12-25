from __future__ import annotations
import base64
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave

import httpx
from fastapi.testclient import TestClient
from aftersight.api import make_app
from aftersight.config import Settings
from aftersight.embeddings import ColorBaseline, normalized, ModelUnavailable
from aftersight.sarvam import SarvamClient, LANGUAGES, SPOKEN
from aftersight.service import VideoService


def create_video(path, first, second):
    # Original, deterministic synthetic fixtures; no personal footage.
    args=["ffmpeg","-v","error","-y","-f","lavfi","-i",
          f"color=c={first}:s=320x180:r=10:d=3",
          "-f","lavfi","-i",f"color=c={second}:s=320x180:r=10:d=3",
          "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]",
          "-map","[v]","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",str(path)]
    subprocess.run(args,check=True,capture_output=True)


class VideoEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name)
        cls.settings=Settings(root=cls.root/"data",engine="color",interval=1.0)
        cls.app=make_app(cls.settings)
        cls.client=TestClient(cls.app)
        for name,colors in {"entrance":("red","blue"),
                            "reception":("green","yellow"),
                            "corridor":("black","white")}.items():
            video=cls.root/(name+".mp4")
            create_video(video,*colors)
            with video.open("rb") as f:
                response=cls.client.post("/api/recordings",files={"file":(video.name,f,"video/mp4")},
                                         data={"camera":name,"authorized":"true"})
            if response.status_code!=201:
                raise AssertionError(response.text)
            setattr(cls,name,response.json())

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.temp.cleanup()

    def search(self,color,**kwargs):
        r=self.client.post("/api/search",json={"query":color,"min_score":.55,"top_k":1,**kwargs})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def test_01_ten_known_outcome_queries(self):
        # Expected camera and half of recording, determined before indexing.
        cases=[
            ("red","entrance",0,2999,{}),
            ("blue","entrance",3000,5999,{}),
            ("green","reception",0,2999,{}),
            ("yellow","reception",3000,5999,{}),
            ("black","corridor",0,2999,{}),
            ("white","corridor",3000,5999,{}),
            ("red","entrance",0,2999,{"camera":"entrance"}),
            ("blue","entrance",3100,5999,{"start_ms":3100}),
            ("yellow","reception",3000,5500,{"end_ms":5500}),
            ("white","corridor",3500,5999,{"recording_id":self.corridor["id"],"start_ms":3500}),
        ]
        for q,c,lo,hi,filters in cases:
            with self.subTest(query=q,filters=filters):
                result=self.search(q,**filters)
                self.assertEqual(result["status"],"candidates")
                hit=result["hits"][0]
                self.assertEqual(hit["camera"],c)
                self.assertTrue(lo<=hit["timestamp_ms"]<=hi,hit)
                self.assertEqual(hit["status"],"candidate")
                self.assertGreaterEqual(hit["similarity"],.55)
        print("\nOffline baseline: 10/10 predetermined camera/time cases passed.")

    def test_02_actual_frame_pts_and_persistence(self):
        app2=make_app(self.settings)
        result=TestClient(app2).get("/api/recordings")
        self.assertEqual(len(result.json()),3)
        svc=app2.state.service
        with svc.store.connect() as db:
            frames=db.execute("SELECT timestamp_ms FROM frames WHERE recording_id=? ORDER BY timestamp_ms",
                              (self.entrance["id"],)).fetchall()
        self.assertEqual([x[0] for x in frames],[0,1000,2000,3000,4000,5000])

    def test_03_negative_search_and_coverage(self):
        for q,params in [("purple",{}),("red",{"camera":"reception"}),
                         ("red",{"start_ms":9000})]:
            r=self.search(q,**params)
            self.assertEqual(r["hits"],[])
            self.assertEqual(r["status"],"no_candidates")
            self.assertIn("not proof",r["message"])

    def test_04_camera_and_time_filters(self):
        r=self.search("blue",camera="entrance",start_ms=3500,end_ms=5000)
        self.assertTrue(r["hits"])
        self.assertTrue(3500<=r["hits"][0]["timestamp_ms"]<=5000)

    def test_05_real_jpeg_and_playable_clip(self):
        h=self.search("red")["hits"][0]
        image=self.client.get(h["preview_url"])
        self.assertEqual(image.status_code,200)
        self.assertTrue(image.content.startswith(b"\xff\xd8"))
        clip=self.client.get(h["clip_url"])
        self.assertEqual(clip.status_code,200)
        self.assertIn("video/mp4",clip.headers["content-type"])
        target=self.root/"result.mp4"
        target.write_bytes(clip.content)
        proc=subprocess.run(["ffprobe","-v","error","-of","json","-show_format",
                             "-show_streams",str(target)],capture_output=True,check=True)
        d=json.loads(proc.stdout)
        self.assertGreater(float(d["format"]["duration"]),0)
        self.assertTrue(any(s["codec_type"]=="video" for s in d["streams"]))

    def test_06_invalid_and_unconsented_upload(self):
        n=len(self.client.get("/api/recordings").json())
        for content,filename,auth,expected in [(b"bad","a.mp4",True,422),
            (b"","a.mp4",True,422),(b"abc","a.m3u8",True,422),(b"abc","a.mp4",False,403)]:
            r=self.client.post("/api/recordings",files={"file":(filename,content)},
                               data={"authorized":str(auth).lower()})
            self.assertEqual(r.status_code,expected,r.text)
        self.assertEqual(len(self.client.get("/api/recordings").json()),n)
        self.assertEqual(len(list((self.settings.root/"recordings").iterdir())),n)

    def test_07_model_mode_cannot_fake_object_recognition(self):
        r=self.client.post("/api/search",json={"query":"Find the blue backpack that was taken"})
        self.assertEqual(r.status_code,422)
        self.assertIn("one color",r.json()["detail"])

    def test_08_verify_and_translation_require_consent(self):
        h=self.search("red")["hits"][0]
        r=self.client.post("/api/verify",json={"query":"red","frame_ids":[h["id"]]})
        self.assertEqual(r.status_code,403)
        r=self.client.post("/api/search",json={"query":"લાલ","language":"gu-IN"})
        self.assertEqual(r.status_code,403)
        r=self.client.post("/api/verify",json={"query":"red","frame_ids":[h["id"]],
                                              "cloud_consent":True})
        self.assertEqual(r.status_code,503)

    def test_09_query_validation_path_safety_and_cross_origin(self):
        for data in [{"query":"red","top_k":100},{"query":"red","start_ms":3000,"end_ms":1000}]:
            self.assertEqual(self.client.post("/api/search",json=data).status_code,422)
        self.assertEqual(self.client.get("/api/frames/not-found").status_code,404)
        self.assertEqual(self.client.get(f"/api/recordings/{self.entrance['id']}/clip?start_ms=0&end_ms=99999").status_code,422)
        self.assertEqual(self.client.post("/api/search",json={"query":"red"},
                         headers={"Origin":"https://example.com"}).status_code,403)

    def test_10_health_language_counts(self):
        result=self.client.get("/api/health").json()
        self.assertEqual(len(result["language_targets"]),23)
        self.assertEqual(len(result["speech_output_languages"]),11)
        self.assertEqual(result["model"],"color-baseline-v1")
        self.assertFalse(result["sarvam_configured"])

    def test_11_incompatible_embedding_models_fail_closed(self):
        from aftersight.store import Store
        svc=self.app.state.service
        hits,count=svc.store.search([1,0,0],"unrelated-model")
        self.assertEqual((hits,count),([],0))

    def test_12_invalid_vectors_rejected(self):
        for vector in ([0,0],[float("nan"),1]):
            with self.assertRaises(ModelUnavailable):
                normalized(vector)

    def test_13_upload_size_limit_and_cleanup(self):
        settings=Settings(root=self.root/"tiny",engine="color",max_upload_bytes=8)
        svc=VideoService(settings,ColorBaseline())
        with self.assertRaises(ValueError):
            svc.ingest(io.BytesIO(b"1234567890"),"a.mp4","cam")
        self.assertEqual(svc.store.recordings(),[])
        self.assertEqual(list((settings.root/"recordings").iterdir()),[])

    def test_18_local_ui_assets_served(self):
        for path,pattern in [("/",b"AfterSight"),("/app.js",b"recordMedia"),
                             ("/styles.css",b".layout"),("/mark.svg",b"<svg")]:
            result=self.client.get(path)
            self.assertEqual(result.status_code,200)
            self.assertIn(pattern,result.content)

    def test_19_mocked_end_to_end_sarvam_flow(self):
        calls=[]
        def handler(req):
            calls.append(req.url.path)
            data=json.loads(req.content)
            if req.url.path=="/translate":
                return httpx.Response(200,json={"translated_text":"red" if data["target_language_code"]=="en-IN" else "લાલ રંગ દેખાય છે"})
            if req.url.path=="/v2/systemone":
                key="visual" if data["model"]=="sarvam-prism" else "evidence"
                if data["model"]=="clef":
                    self.assertTrue(1<=len(data["images"])<=3)
                return httpx.Response(200,json={"answers":{key:{"noul":.95}}})
            if req.url.path=="/v2/chat/completions":
                return httpx.Response(200,json={"choices":[{"message":{"content":"red" if data["model"]=="sarvam-105b" else "Red color visible"}}]})
            raise AssertionError(req.url.path)
        sarvam=SarvamClient("mock-key",transport=httpx.MockTransport(handler))
        # Deliberately inject the color baseline to exercise the semantic-mode
        # HTTP wiring without downloading weights. This is not a model test.
        settings=Settings(root=self.settings.root,engine="siglip2",interval=1.0)
        client=TestClient(make_app(settings,embedder=ColorBaseline(),sarvam=sarvam))
        r=client.post("/api/search",json={"query":"લાલ","language":"gu-IN","cloud_query_consent":True,"min_score":.55})
        self.assertEqual(r.status_code,200,r.text)
        hit=r.json()["hits"][0]
        self.assertEqual(hit["camera"],"entrance")
        self.assertEqual(hit["status"],"candidate")
        before=len(calls)
        denied=client.post("/api/verify",json={"query":"લાલ","frame_ids":[hit["id"]],"language":"gu-IN"})
        self.assertEqual(denied.status_code,403)
        self.assertEqual(len(calls),before)
        verified=client.post("/api/verify",json={"query":"લાલ","frame_ids":[hit["id"]],"language":"gu-IN","cloud_consent":True})
        self.assertEqual(verified.status_code,200,verified.text)
        match=verified.json()["results"][0]
        self.assertEqual(match["status"],"model_supported")
        self.assertEqual(match["description"],"લાલ રંગ દેખાય છે")
        self.assertEqual(match["timestamp_ms"],hit["timestamp_ms"])
        self.assertEqual(calls.count("/v2/systemone"),2)
        self.assertEqual(calls.count("/v2/chat/completions"),2)
        client.close()

    def test_14_deletion_removes_index_and_files(self):
        path=self.root/"extra.mp4"
        create_video(path,"red","green")
        with path.open("rb") as f:
            r=self.client.post("/api/recordings",files={"file":("extra.mp4",f,"video/mp4")},
                               data={"authorized":"true","camera":"extra"})
        self.assertEqual(r.status_code,201,r.text)
        rec=r.json()
        hit=self.search("red",camera="extra")["hits"][0]
        self.assertEqual(self.client.delete("/api/recordings/"+rec["id"]).status_code,200)
        self.assertEqual(self.client.get(hit["preview_url"]).status_code,404)
        self.assertFalse((self.settings.root/"recordings"/rec["id"]).exists())


class SarvamContractTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        def handler(req):
            self.calls.append((req.url.path,req.headers.get("api-subscription-key")))
            self.assertEqual(req.headers.get("api-subscription-key"),"test-key")
            path=req.url.path
            if path=="/speech-to-text":
                self.assertIn(b"saaras:v4",req.content)
                return httpx.Response(200,json={"transcript":"લાલ","language_code":"gu-IN"})
            data=json.loads(req.content)
            if path=="/translate":
                self.assertEqual(data["model"],"sarvam-translate:v1")
                return httpx.Response(200,json={"translated_text":"red"})
            if path=="/v2/systemone":
                if data["model"]=="sarvam-prism":
                    return httpx.Response(200,json={"answers":{"visual":{"noul":.91}}})
                self.assertEqual(data["model"],"clef")
                self.assertTrue(data["images"][0].startswith("data:image/jpeg;base64,"))
                return httpx.Response(200,json={"answers":{"evidence":{"noul":.92}}})
            if path=="/v2/chat/completions":
                if data["model"]=="gemma4":
                    self.assertEqual(data["messages"][0]["content"][1]["type"],"image_url")
                    answer="Red object visible in the image."
                else:
                    self.assertEqual(data["model"],"sarvam-105b")
                    answer="red bag"
                return httpx.Response(200,json={"choices":[{"message":{"content":answer}}]})
            if path=="/text-to-speech":
                self.assertEqual(data["model"],"bulbul:v3")
                buffer=io.BytesIO()
                with wave.open(buffer,"wb") as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b"\x00\x00"*100)
                return httpx.Response(200,json={"audios":[base64.b64encode(buffer.getvalue()).decode()]})
            raise AssertionError(path)
        self.client=SarvamClient("test-key",transport=httpx.MockTransport(handler))

    def test_15_six_products_request_contracts(self):
        self.assertEqual(self.client.translate("લાલ","gu-IN","en-IN"),"red")
        self.assertEqual(self.client.transcribe(b"fake-audio","query.wav","audio/wav","gu-IN")["language_code"],"gu-IN")
        self.assertGreater(self.client.route("red bag"),.8)
        self.assertEqual(self.client.search_phrase("red bag?"),"red bag")
        with tempfile.TemporaryDirectory() as d:
            from PIL import Image
            f=Path(d)/"frame.jpg"
            Image.new("RGB",(32,32),"red").save(f)
            self.assertEqual(self.client.verify("red",[f])["status"],"model_supported")
        self.assertTrue(self.client.speak("લાલ","gu-IN").startswith(b"RIFF"))
        self.assertEqual(len(self.calls),7)
        # These are transport-contract mock calls, not live API calls.

    def test_16_tts_language_guard(self):
        with self.assertRaises(ValueError):
            self.client.speak("test","ur-IN")
        self.assertEqual(self.calls,[])

    def test_17_invalid_api_response_fails_closed(self):
        from aftersight.sarvam import SarvamUnavailable
        c=SarvamClient("test-key",httpx.MockTransport(lambda req:httpx.Response(200,json={"answers":{"visual":{"noul":2}}})))
        with self.assertRaises(SarvamUnavailable):
            c.route("test")


if __name__=="__main__":
    unittest.main(verbosity=2)
