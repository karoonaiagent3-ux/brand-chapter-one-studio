"""Small ffmpeg/ffprobe helpers."""
from __future__ import annotations

import json
import subprocess


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def probe(path) -> dict:
    out = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]).stdout
    return json.loads(out)


def duration(path) -> float:
    return float(probe(path)["format"]["duration"])
