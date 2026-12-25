"""Real local image features, with an explicitly limited offline color baseline."""
from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Protocol
import re

import numpy as np
from PIL import Image


class ModelUnavailable(RuntimeError):
    pass


class UnsupportedQuery(ValueError):
    pass


class Embedder(Protocol):
    id: str
    def images(self, paths: list[Path]) -> np.ndarray: ...
    def text(self, query: str) -> np.ndarray: ...


def normalized(values) -> np.ndarray:
    a = np.asarray(values, dtype=np.float32)
    if a.ndim == 1:
        a = a[None, :]
    if a.ndim != 2 or not a.size or not np.isfinite(a).all():
        raise ModelUnavailable("Embedding model returned invalid vectors.")
    norm = np.linalg.norm(a, axis=1, keepdims=True)
    if np.any(norm <= 1e-12) or not np.isfinite(norm).all():
        raise ModelUnavailable("Embedding model returned zero vectors.")
    return (a / norm).astype("<f4", copy=False)


class Siglip2:
    """Pretrained, local-only image/text embedding inference."""
    def __init__(self, checkpoint: str):
        self.id = "siglip2:" + checkpoint
        self.checkpoint = checkpoint
        self._processor = None
        self._model = None
        self._torch = None
        self._lock = RLock()

    def _load(self):
        if self._model is not None:
            return
        try:
            import torch
            from transformers import AutoModel, AutoProcessor
            self._torch = torch
            self._processor = AutoProcessor.from_pretrained(
                self.checkpoint, trust_remote_code=False)
            self._model = AutoModel.from_pretrained(
                self.checkpoint, trust_remote_code=False).to("cpu").eval()
        except Exception as exc:
            self._model = None
            raise ModelUnavailable(
                "SigLIP 2 is not available. Install the semantic dependencies "
                "and download the model once on a machine with Internet access."
            ) from exc

    @staticmethod
    def _tensor(value):
        # HF versions may expose the projected pooled features directly or
        # as part of a model output. Do not silently fall back to hidden tokens.
        if hasattr(value, "pooler_output"):
            value = value.pooler_output
        if not hasattr(value, "detach"):
            raise ModelUnavailable("Unexpected embedding model output.")
        return value.detach().float().cpu().numpy()

    def images(self, paths: list[Path]) -> np.ndarray:
        batches = []
        with self._lock:
            self._load()
            for start in range(0, len(paths), 8):
                frames = []
                for path in paths[start:start+8]:
                    with Image.open(path) as image:
                        frames.append(image.convert("RGB"))
                with self._torch.inference_mode():
                    inputs = self._processor(images=frames, return_tensors="pt")
                    vectors = self._model.get_image_features(**inputs)
                batches.append(normalized(self._tensor(vectors)))
        return np.vstack(batches)

    def text(self, query: str) -> np.ndarray:
        with self._lock:
            self._load()
            with self._torch.inference_mode():
                inputs = self._processor(text=[query], padding="max_length",
                    max_length=64, truncation=True, return_tensors="pt")
                vectors = self._model.get_text_features(**inputs)
            return normalized(self._tensor(vectors))[0]


def color_masks(hsv: np.ndarray):
    h, s, v = hsv.transpose(2,0,1)
    chroma = (s >= 65) & (v >= 55)
    masks = [
        chroma & ((h < 10) | (h >= 248)),
        chroma & (h >= 10) & (h < 25),
        chroma & (h >= 25) & (h < 45),
        chroma & (h >= 45) & (h < 108),
        chroma & (h >= 108) & (h < 145),
        chroma & (h >= 145) & (h < 181),
        chroma & (h >= 181) & (h < 218),
        chroma & (h >= 218) & (h < 248),
        (s < 65) & (v >= 200),
        (s < 65) & (v >= 55) & (v < 200),
        v < 55,
    ]
    return masks


class ColorBaseline:
    """Actual pixel classification, not a fake semantic model.

    For engineering tests without downloaded AI weights. Accepts a single
    named color only. It cannot identify objects, people, actions or intent.
    """
    id = "color-baseline-v1"
    names = ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink",
             "white", "gray", "black")

    def images(self, paths: list[Path]) -> np.ndarray:
        out = []
        for path in paths:
            with Image.open(path) as original:
                hsv = np.asarray(original.convert("RGB").resize((160, 90)).convert("HSV"))
            masks = color_masks(hsv)
            out.append([float(mask.mean()) for mask in masks])
        return normalized(out)

    def text(self, query: str) -> np.ndarray:
        q = re.sub(r"^[\s]+|[\s?!.,]+$", "", query.lower()).strip()
        if q == "grey":
            q = "gray"
        if q not in self.names:
            raise UnsupportedQuery("Color baseline only accepts one color, such as 'red'. "
                "Switch to SigLIP 2 for natural-language object or scene queries.")
        vector = np.zeros(len(self.names), dtype=np.float32)
        vector[self.names.index(q)] = 1.0
        return vector



class ForegroundColor:
    """Fixed-camera foreground color ranker, not an object detector.

    A recording's median image is a background estimate. Color coverage is
    measured only on visibly changed pixels. The final anchor dimension
    preserves approximately area-based ranking and makes empty frames valid.
    This does NOT estimate object identity, direction or continuous motion.
    """
    id = "foreground-color-v1"
    names = (*ColorBaseline.names, "change")
    min_score = .002

    def images(self, paths: list[Path]) -> np.ndarray:
        frames=[]
        for path in paths:
            with Image.open(path) as image:
                frames.append(np.asarray(image.convert("RGB").resize((160,90))))
        if not frames:
            raise ModelUnavailable("No video frames available.")
        images=np.stack(frames)
        # Limit the median sample set for bounded memory on long recordings.
        reference=np.linspace(0,len(images)-1,min(len(images),121),dtype=int)
        background=np.median(images[reference],axis=0).astype(np.int16)
        out=[]
        for frame in images:
            changed=np.max(np.abs(frame.astype(np.int16)-background),axis=-1)>=32
            # Large camera shifts or scene cuts are ambiguous rather than
            # meaningful local foreground. Do not advertise them as events.
            if changed.mean() > .4:
                changed[:]=False
            hsv=np.asarray(Image.fromarray(frame).convert("HSV"))
            values=[float((mask & changed).mean()) for mask in color_masks(hsv)]
            out.append([*values,float(changed.mean()),1.0])
        return normalized(out)

    def text(self, query: str) -> np.ndarray:
        q=re.sub(r"^[\s]+|[\s?!.,]+$", "", query.lower()).strip()
        if q=="grey": q="gray"
        if q not in self.names:
            raise UnsupportedQuery("Foreground mode only accepts a color or 'change'. "
                "It cannot identify objects or actions; use SigLIP 2 for semantic searches.")
        vector=np.zeros(len(self.names)+1,dtype=np.float32)
        vector[self.names.index(q)]=1.0
        return vector


def build_embedder(engine: str, checkpoint: str) -> Embedder:
    if engine == "color": return ColorBaseline()
    if engine == "foreground": return ForegroundColor()
    return Siglip2(checkpoint)
