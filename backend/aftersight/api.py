from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import Settings
from .embeddings import build_embedder, ModelUnavailable, UnsupportedQuery
from .media import MediaError
from .sarvam import SarvamClient, SarvamUnavailable, LANGUAGES, SPOKEN
from .service import VideoService


class SearchRequest(BaseModel):
    query: str = Field(min_length=1,max_length=1000)
    language: str = "en-IN"
    top_k: int = Field(default=5,ge=1,le=20)
    camera: str | None = Field(default=None,max_length=80)
    recording_id: str | None = Field(default=None,max_length=64)
    start_ms: int | None = Field(default=None,ge=0)
    end_ms: int | None = Field(default=None,ge=0)
    min_score: float | None = Field(default=None,ge=-1,le=1)
    cloud_query_consent: bool = False

    @model_validator(mode="after")
    def validate_input(self):
        if self.language not in LANGUAGES:
            raise ValueError("Unsupported language.")
        if self.start_ms is not None and self.end_ms is not None and self.start_ms>self.end_ms:
            raise ValueError("start_ms must be <= end_ms.")
        return self


class VerifyRequest(BaseModel):
    query: str = Field(min_length=1,max_length=1000)
    frame_ids: list[str] = Field(min_length=1,max_length=3)
    language: str = "en-IN"
    cloud_consent: bool = False


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1,max_length=2500)
    language: str
    cloud_consent: bool = False


def make_app(settings=None, embedder=None, sarvam=None):
    settings = settings or Settings.from_env()
    embedder = embedder or build_embedder(settings.engine,settings.model)
    sarvam = sarvam or SarvamClient(settings.sarvam_key)
    service = VideoService(settings,embedder)
    app = FastAPI(title="AfterSight",version="0.1.0",
                  description="Local recorded-video candidate retrieval. Candidates are not verified events.")
    app.state.service = service
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","[::1]","testserver"])

    @app.middleware("http")
    async def local_boundary(request: Request, call_next):
        # This build is intended for local use. Reject disallowed cross-origin
        # requests, including form POSTs from unrelated browser tabs.
        if request.method not in {"GET","HEAD","OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse({"detail":"Cross-origin writes are not allowed."},status_code=403)
        if request.method == "POST":
            raw = request.headers.get("content-length")
            if raw:
                try:
                    size = int(raw)
                except ValueError:
                    return JSONResponse({"detail":"Invalid Content-Length."},status_code=400)
                limit = (settings.max_upload_bytes + 1024*1024 if request.url.path == "/api/recordings"
                         else 9*1024*1024 if request.url.path == "/api/transcribe" else 1024*1024)
                if size < 0 or size > limit:
                    return JSONResponse({"detail":"Request exceeds configured size limit."},status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(MediaError)
    @app.exception_handler(UnsupportedQuery)
    async def bad_input(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=422)

    @app.exception_handler(ModelUnavailable)
    @app.exception_handler(SarvamUnavailable)
    async def unavailable(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=503)

    @app.exception_handler(ValueError)
    async def invalid_value(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=422)

    def public_recording(rec):
        return {k:v for k,v in rec.items() if k!="media"}

    def hit_record(hit):
        duration = hit["duration_ms"]
        start = max(0,hit["timestamp_ms"]-2000)
        end = min(duration,hit["timestamp_ms"]+3000)
        if end<=start:
            start=max(0,end-100)
        return dict(hit,clip_start_ms=start,clip_end_ms=end,
            preview_url=f"/api/frames/{hit['id']}",
            clip_url=f"/api/recordings/{hit['recording_id']}/clip?start_ms={start}&end_ms={end}",
            status="candidate")

    @app.get("/api/health")
    def health():
        return {"status":"ok","model":embedder.id,"engine":settings.engine,
            "sarvam_configured":sarvam.available,"sample_interval_seconds":settings.interval,
            "language_targets":LANGUAGES,"speech_output_languages":sorted(SPOKEN),
            "note":"Candidate retrieval only. Real model availability and accuracy must be tested."}

    @app.get("/api/recordings")
    def recordings():
        return [public_recording(r) for r in service.store.recordings()]

    @app.post("/api/recordings",status_code=201)
    def ingest(file:Annotated[UploadFile,File()],
               camera:Annotated[str,Form()]="Camera 01",
               authorized:Annotated[bool,Form()]=False):
        if not authorized:
            raise HTTPException(403,"Confirm permission to process this recording.")
        try:
            return public_recording(service.ingest(file.file,file.filename or "",camera))
        finally:
            file.file.close()

    @app.get("/api/frames/{frame_id}")
    def frame(frame_id:str):
        record=service.store.get_frame(frame_id)
        if not record:
            raise HTTPException(404,"Frame not found.")
        path=service.safe_path(record["image"])
        if not path.is_file():
            raise HTTPException(404,"Frame data unavailable.")
        return FileResponse(path,media_type="image/jpeg")

    @app.get("/api/recordings/{recording_id}/clip")
    def clip(recording_id:str,start_ms:Annotated[int,Query(ge=0)],end_ms:Annotated[int,Query(ge=1)]):
        try:
            path=service.clip(recording_id,start_ms,end_ms)
        except FileNotFoundError:
            raise HTTPException(404,"Recording not found.")
        return FileResponse(path,media_type="video/mp4")

    @app.delete("/api/recordings/{recording_id}")
    def delete(recording_id:str):
        if not service.delete(recording_id):
            raise HTTPException(404,"Recording not found.")
        return {"deleted":True}

    @app.post("/api/search")
    def search(req:SearchRequest):
        query=req.query.strip()
        model_query=query
        products=[]
        if req.language!="en-IN":
            if not req.cloud_query_consent:
                raise HTTPException(403,"Authorize sending query text to Sarvam to translate it.")
            model_query=sarvam.translate(model_query,req.language,"en-IN")
            products.append("Sarvam Translate")
        if req.cloud_query_consent and settings.engine=="siglip2":
            probability=sarvam.route(model_query)
            products.append("Sarvam Prism")
            if probability < .5:
                return {"status":"unsupported_query","hits":[],"message":
                    "Query was not classified as an observable footage search.",
                    "integrations":products}
            model_query=sarvam.search_phrase(model_query)
            products.extend(["Sarvam 105B","Token Factory"])
        filters=req.model_dump(include={"top_k","camera","recording_id","start_ms","end_ms","min_score"})
        hits,scanned=service.search(model_query,**filters)
        return {"status":"candidates" if hits else "no_candidates",
                "query":query,"retrieval_query":model_query,"model":embedder.id,
                "scanned_frames":scanned,"hits":[hit_record(h) for h in hits],
                "integrations":products,
                "message":"Ranked candidates, not confirmed matches. No retrieved candidate is not proof an event did not occur."}

    @app.post("/api/verify")
    def verify(req:VerifyRequest):
        if not req.cloud_consent:
            raise HTTPException(403,"Authorize selected frames to be sent to Sarvam for verification.")
        if req.language not in LANGUAGES:
            raise ValueError("Unsupported language.")
        frames=[service.store.get_frame(fid) for fid in dict.fromkeys(req.frame_ids)]
        if any(f is None for f in frames):
            raise HTTPException(404,"A selected frame no longer exists.")
        query=sarvam.translate(req.query,req.language,"en-IN")
        results=[]
        for f in frames:
            near=service.store.nearby(f["recording_id"],f["timestamp_ms"])
            paths=[service.safe_path(n["image"]) for n in near]
            decision=sarvam.verify(query,paths)
            text=decision["description"]
            if req.language!="en-IN":
                text=sarvam.translate(text,"en-IN",req.language)
            start=max(0,f["timestamp_ms"]-2000)
            end=min(f["duration_ms"],f["timestamp_ms"]+3000)
            results.append(dict(decision,description=text,frame_id=f["id"],camera=f["camera"],
                recording_id=f["recording_id"],timestamp_ms=f["timestamp_ms"],
                reviewed_timestamps_ms=[n["timestamp_ms"] for n in near],
                clip_url=f"/api/recordings/{f['recording_id']}/clip?start_ms={start}&end_ms={end}"))
        return {"results":results,"warning":"Decision scores are uncalibrated for this application. Review original clips; uncertainty is not evidence of absence."}

    @app.post("/api/transcribe")
    def transcribe(file:Annotated[UploadFile,File()],
                   language:Annotated[str,Form()]="unknown",
                   cloud_consent:Annotated[bool,Form()]=False):
        if not cloud_consent:
            raise HTTPException(403,"Authorize sending the microphone recording to Sarvam.")
        try:
            audio=file.file.read(8*1024*1024+1)
            if not audio or len(audio)>8*1024*1024:
                raise ValueError("Audio must be nonempty and at most 8 MB.")
            return sarvam.transcribe(audio,file.filename or "voice.webm",
                                     file.content_type or "application/octet-stream",language)
        finally:
            file.file.close()

    @app.post("/api/speak")
    def speak(req:SpeakRequest):
        if not req.cloud_consent:
            raise HTTPException(403,"Authorize sending response text to Sarvam.")
        return Response(sarvam.speak(req.text,req.language),media_type="audio/wav")

    static=Path(__file__).parent/"static"
    if static.is_dir():
        app.mount("/",StaticFiles(directory=static,html=True),name="ui")
    return app


# Uvicorn uses a factory so imports in tests don't create a data directory.
