"""Run a real, ground-truth video retrieval + optional live Sarvam evaluation.

No synthetic model or mocked provider is used. It refuses cloud use if any
input isn't explicitly cleared for it. Reports stay local.
"""
from __future__ import annotations
import argparse
import getpass
import hashlib
from io import BytesIO
from PIL import Image
import numpy as np
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from aftersight.api import make_app
from aftersight.config import Settings
from aftersight.sarvam import LANGUAGES, SPOKEN


def load_manifest(path: Path, cloud: bool):
    data=json.loads(path.read_text(encoding="utf-8"))
    records=data.get("recordings")
    queries=data.get("queries")
    if not isinstance(records,list) or not records or not isinstance(queries,list) or not queries:
        raise ValueError("Manifest requires nonempty recordings and queries lists.")
    labels=set()
    for rec in records:
        if rec.get("authorized") is not True:
            raise ValueError("Every recording must be explicitly authorized for local processing.")
        if cloud and rec.get("cloud_allowed") is not True:
            raise ValueError("Every recording must explicitly permit selected-frame cloud verification.")
        label=rec.get("camera")
        if not isinstance(label,str) or not label.strip() or label in labels:
            raise ValueError("Camera labels must be nonempty and unique for a ground-truth test.")
        labels.add(label)
        file=(path.parent/rec["file"]).resolve()
        if not file.is_file():
            raise ValueError(f"Missing recording for camera {label}.")
        rec["path"]=file
    seen=set()
    for query in queries:
        if not query.get("id") or query["id"] in seen or not str(query.get("query","")).strip():
            raise ValueError("Query IDs must be unique and query text nonempty.")
        seen.add(query["id"])
        lang=query.get("language","en-IN")
        if lang not in LANGUAGES:
            raise ValueError("Unsupported language code.")
        if not cloud and lang!="en-IN":
            raise ValueError("Local-only mode accepts English queries (translation requires Sarvam).")
        if "expected" not in query:
            raise ValueError("Each query requires expected ground truth, or null for an absent event.")
        target=query["expected"]
        if target is not None:
            if target.get("camera") not in labels:
                raise ValueError("Ground-truth camera must identify a manifest recording.")
            if not isinstance(target.get("start_ms"),int) or not isinstance(target.get("end_ms"),int):
                raise ValueError("Expected timestamps must be integer milliseconds.")
            if not 0<=target["start_ms"]<=target["end_ms"]:
                raise ValueError("Invalid expected time range.")
        filters=query.get("filters",{})
        if not isinstance(filters,dict) or not set(filters).issubset({"camera","start_ms","end_ms","min_score"}):
            raise ValueError("Only documented camera, time, and similarity filters are allowed.")
    for sample in data.get("voice_samples",[]):
        if not cloud or sample.get("authorized") is not True or sample.get("cloud_allowed") is not True:
            raise ValueError("Voice samples require explicit local and cloud authorization.")
        if sample.get("language","unknown") not in (*LANGUAGES,"unknown"):
            raise ValueError("Unsupported voice language.")
        audio=(path.parent/sample["file"]).resolve()
        if not audio.is_file():
            raise ValueError("Missing voice sample.")
        sample["path"]=audio
    return records,queries,data.get("voice_samples",[])


def checked(response):
    if not response.is_success:
        raise RuntimeError(f"API HTTP {response.status_code}: {response.text[:300]}")
    return response


def matches(hit, expected):
    return (expected is not None and hit["camera"]==expected["camera"]
            and expected["start_ms"]<=hit["timestamp_ms"]<=expected["end_ms"])


def run(args):
    cloud=args.allow_cloud
    if args.prompt_key:
        if not cloud:
            raise ValueError("--prompt-key requires --allow-cloud.")
        if not sys.stdin.isatty():
            raise ValueError("Interactive key prompt requires a local terminal.")
        os.environ["SARVAM_API_KEY"]=getpass.getpass("Sarvam API key (not displayed): ").strip()
    if args.engine in {"color","foreground"} and cloud:
        raise ValueError("The color baseline is local-only; foreground is also local-only. Cloud verification requires the semantic engine.")
    missing=[x for x in ("torch","transformers") if importlib.util.find_spec(x) is None]
    if args.engine == "siglip2" and missing:
        raise RuntimeError("Semantic dependencies missing: "+", ".join(missing)+
                           ". Install requirements-semantic.txt. No fallback will be used.")
    key=os.environ.get("SARVAM_API_KEY","")
    if cloud and not key:
        raise RuntimeError("SARVAM_API_KEY is missing. Use --prompt-key in your local terminal.")
    recordings,queries,voice=load_manifest(args.manifest.resolve(),cloud)
    if args.limit:
        queries=queries[:args.limit]
    report={"status":"running","engine":args.engine,"cloud_mode":cloud,
            "model":args.model if args.engine == "siglip2" else ("foreground-color-v1" if args.engine=="foreground" else "color-baseline-v1"),
            "recordings":[],"queries":[],"voice_samples":[],"speech_checks":[],
            "note":("Foreground change and color coverage, not object or action recognition. " if args.engine=="foreground" else "Color-only pixel-histogram ranking, not object or action recognition. " if args.engine=="color" else "") +
                   "Scores are not calibrated confidence. Negative queries need human review."}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True,exist_ok=True)
    def save():
        temp=args.output.with_suffix(args.output.suffix+".tmp")
        temp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        temp.replace(args.output)

    with tempfile.TemporaryDirectory(prefix="aftersight-live-eval-") as directory:
        settings=Settings(root=Path(directory),engine=args.engine,model=args.model,
                          interval=args.interval,sarvam_key=key)
        with TestClient(make_app(settings)) as client:
            try:
                durations={}
                for rec in recordings:
                    with rec["path"].open("rb") as source_file:
                        source_hash=hashlib.file_digest(source_file,"sha256").hexdigest()
                    if rec.get("sha256") and source_hash != rec["sha256"]:
                        raise ValueError(f"Source file hash does not match manifest for {rec['camera']}.")
                    t=perf_counter()
                    with rec["path"].open("rb") as file:
                        uploaded=checked(client.post("/api/recordings",
                            files={"file":(rec["path"].name,file)},
                            data={"camera":rec["camera"],"authorized":"true"})).json()
                    elapsed=perf_counter()-t
                    durations[rec["camera"]]=uploaded["duration_ms"]
                    report["recordings"].append({"camera":rec["camera"],"duration_ms":uploaded["duration_ms"],
                        "sample_count":uploaded["sample_count"],"index_seconds":round(elapsed,3),
                        "source":rec.get("source"),"sha256":source_hash,
                        "frames_per_second":round(uploaded["sample_count"]/max(elapsed,.001),3)})
                    print(f"Indexed {rec['camera']}: {uploaded['sample_count']} frames in {elapsed:.1f}s",flush=True)
                    save()
                for query in queries:
                    expected=query["expected"]
                    if expected is not None and expected["end_ms"]>durations[expected["camera"]]:
                        raise ValueError(f"Ground truth for {query['id']} extends past actual footage.")
                    lang=query.get("language","en-IN")
                    t=perf_counter()
                    result=checked(client.post("/api/search",json={
                        "query":query["query"],"language":lang,"top_k":args.top_k,
                        "cloud_query_consent":cloud,**query.get("filters",{})})).json()
                    elapsed=perf_counter()-t
                    hits=result.get("hits",[])
                    rank=next((i+1 for i,h in enumerate(hits) if matches(h,expected)),None)
                    item={"id":query["id"],"language":lang,"query":query["query"],"expected":expected,"filters":query.get("filters",{}),
                          "latency_seconds":round(elapsed,3),"candidate_count":len(hits),
                          "matching_rank":rank,"scanned_frames":result.get("scanned_frames"),
                          "integrations":result.get("integrations",[]),
                          "candidates":[{k:h[k] for k in ("camera","timestamp_ms","similarity","id")} for h in hits]}
                    report["queries"].append(item); save()
                    # Decode each top candidate clip as a real video file (no cloud transfer).
                    if hits:
                        clip=checked(client.get(hits[0]["clip_url"]))
                        item["evidence_clip_bytes"]=len(clip.content)
                        if not clip.content:
                            raise RuntimeError("Evidence clip is empty.")
                        clip_file=Path(directory)/"evaluation-evidence.mp4"
                        clip_file.write_bytes(clip.content)
                        checked_clip=subprocess.run(["ffprobe","-v","error","-select_streams","v:0",
                            "-show_entries","stream=codec_type:format=duration","-of","json",str(clip_file)],
                            capture_output=True,text=True,timeout=20,check=True)
                        media=json.loads(checked_clip.stdout)
                        if not media.get("streams"):
                            raise RuntimeError("Evidence clip has no readable video stream.")
                        actual_ms=round(float(media["format"]["duration"])*1000)
                        expected_ms=hits[0]["clip_end_ms"]-hits[0]["clip_start_ms"]
                        item["evidence_clip_duration_ms"]=actual_ms
                        item["evidence_clip_duration_error_ms"]=abs(actual_ms-expected_ms)
                        # Compare the displayed preview to the frame at its expected
                        # offset within the resulting evidence clip. JPEG/re-encoding
                        # introduce minor pixel differences; this is not a biometric check.
                        offset=(hits[0]["timestamp_ms"]-hits[0]["clip_start_ms"])/1000
                        snapshot=subprocess.run(["ffmpeg","-v","error","-ss",f"{offset:.3f}",
                            "-i",str(clip_file),"-frames:v","1","-f","image2pipe",
                            "-vcodec","png","pipe:1"],capture_output=True,timeout=20,check=True)
                        preview=checked(client.get(hits[0]["preview_url"]))
                        with Image.open(BytesIO(preview.content)) as a, Image.open(BytesIO(snapshot.stdout)) as b:
                            a=np.asarray(a.convert("RGB").resize((160,90)),dtype=np.float32)
                            b=np.asarray(b.convert("RGB").resize((160,90)),dtype=np.float32)
                            item["evidence_preview_rgb_mae"]=round(float(np.abs(a-b).mean()),3)
                        if args.evidence_dir:
                            prefix=f"query-{len(report['queries']):02d}"
                            (args.evidence_dir/(prefix+".mp4")).write_bytes(clip.content)
                            (args.evidence_dir/(prefix+".jpg")).write_bytes(preview.content)
                            item["saved_evidence"]={"clip":prefix+".mp4","preview":prefix+".jpg"}
                        clip_file.unlink(missing_ok=True)
                    if cloud and hits:
                        t=perf_counter()
                        v=checked(client.post("/api/verify",json={
                            "query":query["query"],"language":lang,
                            "frame_ids":[h["id"] for h in hits[:args.verify_top]],"cloud_consent":True})).json()
                        item["verification_seconds"]=round(perf_counter()-t,3)
                        item["verification"]=v["results"]
                        item["verification_needs_human_review"]=True
                        item["model_supports_negative_query"]=expected is None and any(
                            x["status"]=="model_supported" for x in v["results"])
                        if args.check_speech and lang in SPOKEN and not any(x["language"]==lang for x in report["speech_checks"]):
                            description=v["results"][0]["description"]
                            t=perf_counter()
                            audio=checked(client.post("/api/speak",json={
                                "text":description[:2500],"language":lang,"cloud_consent":True}))
                            report["speech_checks"].append({"language":lang,
                                "wav_header_valid":audio.content.startswith(b"RIFF") and audio.content[8:12]==b"WAVE",
                                "bytes":len(audio.content),"latency_seconds":round(perf_counter()-t,3),
                                "needs_human_listening":True})
                    print(f"{query['id']}: rank={rank}, {len(hits)} candidates, {elapsed:.2f}s",flush=True)
                    save()
                for sample in voice:
                    with sample["path"].open("rb") as audio:
                        t=perf_counter()
                        r=checked(client.post("/api/transcribe",files={"file":(sample["path"].name,audio)},
                            data={"language":sample.get("language","unknown"),"cloud_consent":"true"})).json()
                    target=sample.get("expected_contains")
                    report["voice_samples"].append({"language":sample.get("language","unknown"),
                        "detected_language":r.get("language_code"),"transcript":r["transcript"],
                        "expected_text_present":None if target is None else target.casefold() in r["transcript"].casefold(),
                        "latency_seconds":round(perf_counter()-t,3)})
                    save()
                positive=[q for q in report["queries"] if q["expected"] is not None]
                negatives=[q for q in report["queries"] if q["expected"] is None]
                report["summary"]={"positive_queries":len(positive),
                    "recall_at_1":None if not positive else sum(q["matching_rank"]==1 for q in positive)/len(positive),
                    f"recall_at_{args.top_k}":None if not positive else sum(q["matching_rank"] is not None for q in positive)/len(positive),
                    "negative_queries":len(negatives),
                    "negative_queries_with_any_candidate":sum(q["candidate_count"]>0 for q in negatives),
                    "negative_queries_with_model_support":sum(q.get("model_supports_negative_query",False) for q in negatives) if cloud else None,
                    "human_review_required":True}
                report["status"]="completed"
                save()
            except Exception as exc:
                report["status"]="failed"
                report["error_type"]=type(exc).__name__
                save()
                raise
    print("Report written:",args.output)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path("evaluation-report.json"))
    parser.add_argument("--evidence-dir",type=Path,help="Optionally preserve top-result JPEGs and silent or original-audio evidence clips privately; retain source attribution.")
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--allow-cloud",action="store_true",help="Explicitly authorize live Sarvam processing of cleared data.")
    modes.add_argument("--local-only",action="store_true",help="Use the selected local engine; no Sarvam requests.")
    parser.add_argument("--prompt-key",action="store_true",help="Enter key securely in your terminal.")
    parser.add_argument("--engine",choices=("siglip2","color","foreground"),default="siglip2",help="Explicitly select limited color baseline or real semantic model (default).")
    parser.add_argument("--model",default="google/siglip2-base-patch16-224")
    parser.add_argument("--interval",type=float,default=1.0)
    parser.add_argument("--top-k",type=int,default=5,choices=range(1,21))
    parser.add_argument("--verify-top",type=int,default=1,choices=range(1,4))
    parser.add_argument("--limit",type=int,default=0,help="Optional query limit for a small smoke test.")
    parser.add_argument("--check-speech",action="store_true",help="Generate one Bulbul output per supported language encountered.")
    args=parser.parse_args()
    if args.limit<0: parser.error("--limit may not be negative")
    try:
        run(args)
    except Exception as exc:
        # Error text from the application is sanitized; never print credentials.
        print(f"Evaluation stopped: {exc}",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
