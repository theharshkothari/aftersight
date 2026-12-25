"""Source-independent media ingestion; API never accepts local file paths."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import threading
import uuid

from .config import Settings
from .embeddings import Embedder
from .media import MediaError, probe, extract, render_clip
from .store import Store


class VideoService:
    def __init__(self, settings: Settings, embedder: Embedder):
        self.settings = settings
        self.root = settings.root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.store = Store(self.root / "index.sqlite3")
        self.embedder = embedder
        self.lock = threading.Lock()

    def safe_path(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise MediaError("Invalid storage reference.")
        return path

    # For a future camera source, a captured segment uses this same interface.
    def ingest(self, stream, filename, camera):
        name = filename.replace("\\","/").split("/")[-1]
        if not name or len(name) > 200:
            raise MediaError("Invalid recording filename.")
        ext = Path(name).suffix.lower()
        if ext not in {".mp4", ".mov", ".webm", ".mkv"}:
            raise MediaError("Use an MP4, MOV, WebM or MKV recording.")
        camera = camera.strip()
        if not camera or len(camera) > 80:
            raise MediaError("Camera label must be 1–80 characters.")
        if not self.lock.acquire(blocking=False):
            raise MediaError("Another recording is indexing. Try again shortly.")
        rec_id = uuid.uuid4().hex
        folder = self.root / "recordings" / rec_id
        try:
            if len(self.store.recordings()) >= self.settings.max_uploads:
                raise MediaError("Local recording limit reached.")
            folder.mkdir(parents=True, exist_ok=False)
            local_media = folder / ("original" + ext)
            total = 0
            with local_media.open("wb") as target:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self.settings.max_upload_bytes:
                        raise MediaError("Recording exceeds upload limit.")
                    target.write(chunk)
            if total == 0:
                raise MediaError("Recording is empty.")
            info = probe(local_media,self.settings)
            samples = extract(local_media, folder / "frames", info, self.settings)
            vectors = self.embedder.images([s.path for s in samples])
            rec = dict(id=rec_id,camera=camera,filename=name,
                       media=str(local_media.relative_to(self.root)),duration_ms=info.duration_ms,
                       width=info.width,height=info.height,model_id=self.embedder.id,
                       created_at=datetime.now(timezone.utc).isoformat(),
                       sample_count=len(samples))
            frames = [dict(id=uuid.uuid4().hex,recording_id=rec_id,timestamp_ms=s.timestamp_ms,
                           image=str(s.path.relative_to(self.root))) for s in samples]
            self.store.insert(rec,frames,vectors)
            return rec
        except Exception:
            shutil.rmtree(folder,ignore_errors=True)
            raise
        finally:
            self.lock.release()

    def search(self, query, **filters):
        query = query.strip()
        if not query or len(query) > 1000:
            raise ValueError("Query must contain 1–1000 characters.")
        if self.settings.engine=="foreground" and filters.get("min_score") is None:
            filters["min_score"]=.002
        return self.store.search(self.embedder.text(query), self.embedder.id, **filters)

    def clip(self, recording_id, start_ms, end_ms):
        rec = self.store.get_recording(recording_id)
        if rec is None:
            raise FileNotFoundError("Recording not found.")
        if start_ms < 0 or end_ms <= start_ms or end_ms > rec["duration_ms"]:
            raise MediaError("Requested clip is outside the recording.")
        destination = self.root / "recordings" / recording_id / "clips" / f"{start_ms}-{end_ms}.mp4"
        return render_clip(self.safe_path(rec["media"]),destination,start_ms,end_ms)

    def delete(self, rec_id):
        if not self.store.get_recording(rec_id):
            return False
        if self.store.delete(rec_id):
            shutil.rmtree(self.root/"recordings"/rec_id,ignore_errors=True)
            return True
        return False
