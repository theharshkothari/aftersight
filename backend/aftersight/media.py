"""Bounded FFmpeg ingestion and timestamped frame extraction."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math
import statistics
import re
import subprocess
import tempfile
import os

from .config import Settings


class MediaError(ValueError):
    pass


@dataclass(frozen=True)
class MediaInfo:
    duration_ms: int
    width: int
    height: int


@dataclass(frozen=True)
class Sample:
    timestamp_ms: int
    path: Path


# Local file inputs only. Never accept URLs/playlist inputs from callers.
INPUT_FLAGS = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm"]
SAMPLE_PATTERN = re.compile(r"\bn:\s*(\d+)\s+pts:.*?\bpts_time:([+-]?[\d.]+(?:[eE][+-]?\d+)?)")


def run(args: list[str], timeout: int = 150) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as exc:
        raise MediaError("FFmpeg and ffprobe must be installed.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Media processing timed out.") from exc
    if p.returncode != 0:
        # Don't leak internal file paths or raw command output to clients.
        raise MediaError("Media is invalid, unsupported, or could not be decoded.")
    return p


def _duration_from_packets(path: Path, settings: Settings) -> float:
    """Bounded scan for MediaRecorder/live-style WebM without duration metadata."""
    p = run(["ffprobe", "-v", "error", *INPUT_FLAGS, "-select_streams", "v:0",
             "-read_intervals", f"%+{settings.max_duration + 2}",
             "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0",
             str(path)], 45)
    packets = []
    for line in p.stdout.splitlines():
        fields = line.split(",")
        try:
            ts = float(fields[0])
            length = float(fields[1]) if len(fields) > 1 and fields[1] != "N/A" else None
        except (ValueError, IndexError):
            continue
        if math.isfinite(ts):
            packets.append((ts, length if length is not None and math.isfinite(length) and length > 0 else None))
    if not packets:
        raise MediaError("No timed video packets could be read.")
    stamps = sorted(set(ts for ts, _ in packets))
    deltas = [b-a for a,b in zip(stamps,stamps[1:]) if b>a]
    fallback = statistics.median(deltas) if deltas else None
    if fallback is None and all(length is None for _,length in packets):
        raise MediaError("Video duration cannot be established.")
    return max(ts+(length or fallback or 0) for ts,length in packets)-stamps[0]


def probe(path: Path, settings: Settings) -> MediaInfo:
    p = run(["ffprobe", "-v", "error", *INPUT_FLAGS, "-select_streams", "v:0",
             "-show_entries", "stream=width,height,duration:format=duration",
             "-of", "json", str(path)], 35)
    try:
        data = json.loads(p.stdout)
        stream = data["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
        metadata_durations = [stream.get("duration"), data.get("format", {}).get("duration")]
    except (ValueError, TypeError, IndexError, KeyError) as exc:
        raise MediaError("A readable video stream is required.") from exc
    if width <= 0 or height <= 0 or width * height > settings.max_pixels:
        raise MediaError("Unsupported frame resolution.")
    duration = None
    for value in metadata_durations:
        try:
            candidate = float(value)
            if math.isfinite(candidate) and candidate > 0:
                duration = candidate
                break
        except (TypeError, ValueError):
            pass
    if duration is None:
        duration = _duration_from_packets(path, settings)
    if not math.isfinite(duration) or duration <= 0 or duration > settings.max_duration:
        raise MediaError(f"Video must be between 0 and {settings.max_duration} seconds.")
    return MediaInfo(round(duration * 1000), width, height)


def extract(path: Path, directory: Path, info: MediaInfo, settings: Settings) -> list[Sample]:
    directory.mkdir(parents=True, exist_ok=False)
    # Use actual decoded frame PTS (rather than guessing frame timestamps
    # from filenames). PTS is relative to the first displayed video frame.
    # select keeps the first frame and samples at least interval seconds apart.
    interval = settings.interval
    video_filter = (
        "setpts=PTS-STARTPTS,"
        f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{interval:.6f})',"
        "scale='min(640,iw)':-2,showinfo"
    )
    limit = math.ceil(info.duration_ms / (interval * 1000)) + 2
    p = run(["ffmpeg", "-hide_banner", "-loglevel", "info", "-nostdin", "-y",
             "-threads", "2", *INPUT_FLAGS, "-i", str(path), "-map", "0:v:0",
             "-an", "-sn", "-dn", "-filter_threads", "2", "-vf", video_filter,
             "-fps_mode", "vfr", "-frames:v", str(limit), "-q:v", "3",
             "-start_number", "0", str(directory / "%06d.jpg")])
    timestamps: dict[int, int] = {}
    for match in SAMPLE_PATTERN.finditer(p.stderr):
        n, seconds = int(match.group(1)), float(match.group(2))
        if not math.isfinite(seconds):
            raise MediaError("Invalid video timestamp.")
        timestamps[n] = round(seconds * 1000)
    images = sorted(directory.glob("*.jpg"))
    if not images or len(timestamps) != len(images):
        raise MediaError("Unable to verify timestamps for all sampled frames.")
    samples = []
    last = -1
    for index, image in enumerate(images):
        ts = timestamps.get(index, -1)
        if ts < 0 or ts <= last or ts > info.duration_ms + 100:
            raise MediaError("Invalid or nonmonotonic sample timestamps.")
        last = ts
        samples.append(Sample(ts, image))
    return samples


def render_clip(path: Path, destination: Path, start_ms: int, end_ms: int) -> Path:
    if start_ms < 0 or end_ms <= start_ms or end_ms - start_ms > 30_000:
        raise MediaError("Clip must be a valid interval of at most 30 seconds.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0:
        return destination
    fd, name = tempfile.mkstemp(suffix=".mp4", dir=destination.parent)
    os.close(fd)
    temp = Path(name)
    try:
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
             "-threads", "2", *INPUT_FLAGS, "-ss", f"{start_ms/1000:.3f}",
             "-i", str(path), "-t", f"{(end_ms-start_ms)/1000:.3f}",
             "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn",
             "-vf", "scale='min(1280,iw)':-2", "-c:v", "libx264",
             "-threads", "2", "-preset", "ultrafast", "-crf", "23",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
             str(temp)], 90)
        if temp.stat().st_size == 0:
            raise MediaError("Empty evidence clip.")
        os.replace(temp, destination)
        return destination
    finally:
        temp.unlink(missing_ok=True)
