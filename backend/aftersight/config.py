from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Settings:
    root: Path
    engine: str = "siglip2"
    model: str = "google/siglip2-base-patch16-224"
    interval: float = 1.5
    max_duration: int = 600
    max_upload_bytes: int = 250 * 1024 * 1024
    max_pixels: int = 3840 * 2160
    sarvam_key: str = ""
    max_uploads: int = 50

    @classmethod
    def from_env(cls):
        return cls(
            root=Path(os.environ.get("AFTERSIGHT_DATA", "./data")).resolve(),
            engine=os.environ.get("AFTERSIGHT_ENGINE", "siglip2"),
            model=os.environ.get("AFTERSIGHT_MODEL", "google/siglip2-base-patch16-224"),
            interval=float(os.environ.get("AFTERSIGHT_INTERVAL", "1.5")),
            sarvam_key=os.environ.get("SARVAM_API_KEY", ""),
        )

    def __post_init__(self):
        if not 0.5 <= self.interval <= 10:
            raise ValueError("AFTERSIGHT_INTERVAL must be between 0.5 and 10 seconds")
        if self.engine not in {"siglip2", "color", "foreground"}:
            raise ValueError("AFTERSIGHT_ENGINE must be siglip2, color, or foreground")
        if self.max_duration <= 0 or self.max_upload_bytes <= 0:
            raise ValueError("Invalid media limits")
