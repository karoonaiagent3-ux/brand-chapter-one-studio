"""Voice: Thai male narration with Edge TTS (th-TH-NiwatNeural), free, no key.

Each script segment is voiced separately so timing per segment is exact and a
re-run only re-voices segments whose text changed (cache by content hash).
Pronunciation fixes live in brand/pronunciation.json and are applied to the
text sent to TTS only; on-screen captions keep the original spelling.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from pathlib import Path

from .media import run, duration

ROOT = Path(__file__).resolve().parent.parent
PRON = json.loads((ROOT / "brand" / "pronunciation.json").read_text(encoding="utf-8"))
_pe = ROOT / "brand" / "pronunciation_en.json"
PRON_EN = json.loads(_pe.read_text(encoding="utf-8")) if _pe.exists() else {}   # English voice: spellings that read better
SR = 48000


def spoken(text: str, lang: str = "th") -> str:
    """The Thai voice needs Thai spellings of English names; any other voice reads the script
    as written (a non-Thai voice skips Thai letters, which silently drops the names)."""
    if lang != "th":
        out = text
        for k in sorted(PRON_EN, key=len, reverse=True):
            out = re.sub(r"\b" + re.escape(k) + r"\b", PRON_EN[k], out)
        return out
    out = text
    for k in sorted(PRON, key=len, reverse=True):
        out = re.sub(re.escape(k), PRON[k], out)
    return out


async def _edge(text, voice, rate, pitch, mp3: Path):
    import edge_tts
    proxy = os.environ.get("EDGE_TTS_PROXY")
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, proxy=proxy)
    await comm.save(str(mp3))


def voice_segments(segments: list[dict], voice_cfg: dict, workdir: Path, placeholder: bool = False) -> list[dict]:
    """Returns [{id, wav, seconds, placeholder}] and writes cached wavs in workdir."""
    workdir.mkdir(parents=True, exist_ok=True)
    out = []
    for seg in segments:
        text = spoken(seg["narration"], voice_cfg.get("lang", "th"))
        key = hashlib.sha1(json.dumps([text, voice_cfg["voice"], voice_cfg["rate"], voice_cfg["pitch"],
                                       placeholder]).encode()).hexdigest()[:12]
        wav = workdir / f"{seg['id']}-{key}.wav"
        if not wav.exists():
            if placeholder:
                # Local preview only: silence sized like Thai speech (~14 chars/sec). QC will HOLD this.
                secs = max(1.5, len(seg["narration"]) / 14.0)
                run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", f"{secs:.2f}", str(wav)])
            else:
                mp3 = wav.with_suffix(".mp3")
                for attempt in range(7):
                    try:
                        asyncio.run(_edge(text, voice_cfg["voice"], voice_cfg["rate"], voice_cfg["pitch"], mp3))
                        if mp3.exists() and mp3.stat().st_size > 1000:
                            break
                    except Exception as e:  # network hiccups: retry with backoff
                        if attempt == 6:
                            raise RuntimeError(f"Edge TTS failed on {seg['id']}: {e}")
                    import time; time.sleep(min(60, 4 * 2 ** attempt))  # 4,8,16,32,60,60 s: Edge sometimes drops a run for a minute
                # trim leading/trailing silence the service adds, then resample
                run(["ffmpeg", "-y", "-i", str(mp3), "-af",
                     "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                     "silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                     "-ar", str(SR), "-ac", "1", str(wav)])
                mp3.unlink(missing_ok=True)
        out.append({"id": seg["id"], "wav": str(wav), "seconds": duration(wav), "placeholder": placeholder})
    return out
