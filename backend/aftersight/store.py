"""Persistent recording catalog and exact local cosine retrieval."""
from __future__ import annotations
from pathlib import Path
import sqlite3
from contextlib import contextmanager, closing
import numpy as np
from .embeddings import normalized


SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings (
    id TEXT PRIMARY KEY, camera TEXT NOT NULL, filename TEXT NOT NULL,
    media TEXT NOT NULL, duration_ms INTEGER NOT NULL, width INTEGER NOT NULL,
    height INTEGER NOT NULL, model_id TEXT NOT NULL, created_at TEXT NOT NULL,
    sample_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS frames (
    id TEXT PRIMARY KEY, recording_id TEXT NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
    timestamp_ms INTEGER NOT NULL, image TEXT NOT NULL, vector BLOB NOT NULL,
    dim INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_frames_recording_time ON frames(recording_id,timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_recordings_model_camera ON recordings(model_id,camera);
"""


class Store:
    def __init__(self, db: Path):
        self.db = db
        db.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.db, timeout=15)) as c:
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys=ON")
            with c:
                yield c

    def insert(self, rec: dict, frames: list[dict], vectors: np.ndarray):
        vectors = normalized(vectors)
        if len(frames) != len(vectors):
            raise ValueError("Sample and embedding counts differ.")
        with self.connect() as c:
            c.execute("""INSERT INTO recordings VALUES
                       (:id,:camera,:filename,:media,:duration_ms,:width,:height,
                        :model_id,:created_at,:sample_count)""", rec)
            c.executemany("""INSERT INTO frames VALUES
                (:id,:recording_id,:timestamp_ms,:image,:vector,:dim)""",
                [dict(f, vector=v.tobytes(), dim=len(v)) for f,v in zip(frames,vectors)])

    def recordings(self):
        with self.connect() as c:
            return [dict(x) for x in c.execute(
                "SELECT * FROM recordings ORDER BY created_at DESC, id")]

    def get_recording(self, rec_id):
        with self.connect() as c:
            row = c.execute("SELECT * FROM recordings WHERE id=?", (rec_id,)).fetchone()
            return dict(row) if row else None

    def get_frame(self, frame_id):
        with self.connect() as c:
            row = c.execute("""SELECT f.id,f.recording_id,f.timestamp_ms,f.image,
                r.camera,r.duration_ms,r.media FROM frames f
                JOIN recordings r ON r.id=f.recording_id WHERE f.id=?""",(frame_id,)).fetchone()
            return dict(row) if row else None

    def search(self, query_vec, model_id, top_k=5, camera=None, recording_id=None,
               start_ms=None, end_ms=None, min_score=None, separation_ms=2000):
        if not 1 <= top_k <= 20:
            raise ValueError("top_k must be between 1 and 20")
        q = normalized(query_vec)[0]
        sql = """SELECT f.*,r.camera,r.duration_ms,r.filename FROM frames f
            JOIN recordings r ON r.id=f.recording_id WHERE r.model_id=? AND f.dim=?"""
        args = [model_id,len(q)]
        for col,val,op in [("r.camera",camera,"="),("r.id",recording_id,"="),
                           ("f.timestamp_ms",start_ms,">="),("f.timestamp_ms",end_ms,"<=")]:
            if val is not None:
                sql += f" AND {col}{op}?"
                args.append(val)
        with self.connect() as c:
            rows = c.execute(sql,args).fetchall()
        if not rows:
            return [], 0
        vecs = np.stack([np.frombuffer(r["vector"],dtype="<f4") for r in rows])
        scores = vecs @ q
        order = np.argsort(-scores,kind="stable")
        hits = []
        for i in order:
            r = rows[int(i)]
            score = float(np.clip(scores[i],-1,1))
            if min_score is not None and score < min_score:
                continue
            if any(x["recording_id"] == r["recording_id"] and
                   abs(x["timestamp_ms"]-r["timestamp_ms"]) < separation_ms for x in hits):
                continue
            hit = {k:r[k] for k in ("id","recording_id","camera","filename","timestamp_ms","duration_ms")}
            hit["similarity"] = round(score,6)
            hits.append(hit)
            if len(hits) == top_k:
                break
        return hits, len(rows)

    def delete(self, rec_id):
        with self.connect() as c:
            return c.execute("DELETE FROM recordings WHERE id=?", (rec_id,)).rowcount > 0

    def nearby(self, recording_id, timestamp_ms, window_ms=3000, count=3):
        with self.connect() as c:
            rows = c.execute("""SELECT id,timestamp_ms,image FROM frames
                WHERE recording_id=? AND timestamp_ms BETWEEN ? AND ?
                ORDER BY abs(timestamp_ms-?) LIMIT ?""",
                (recording_id,max(0,timestamp_ms-window_ms),timestamp_ms+window_ms,
                 timestamp_ms,count)).fetchall()
        return sorted([dict(r) for r in rows],key=lambda r:r["timestamp_ms"])
