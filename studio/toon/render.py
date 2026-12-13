"""Cartoon Short (9:16): the whole story, told by Chap and an original toon cast.

Called by studio.render for the format whose "style" is "toon" (config/studio.json), or on its own:

  python -m studio.toon content/<ID> --stills            # one frame per segment -> preview/<ID>-toon-stills.jpg
  python -m studio.toon content/<ID> --placeholder-voice # silent local preview video
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import subprocess
from pathlib import Path

from ..media import run, duration
from ..tts import SR
from . import shotlist
from .backgrounds import W, H

FPS = 30


def load_spec(cdir: Path, script: dict) -> tuple[dict, str, list[str]]:
    """(spec, source, warnings). A broken toon.json falls back to the automatic shot list, with warnings."""
    p = cdir / "toon.json"
    if not p.exists():
        return shotlist.auto(script), "auto", []
    try:
        spec = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return shotlist.auto(script), "auto", [f"toon.json is not valid JSON: {e}"]
    errs = shotlist.validate(spec, script)
    if errs:
        return shotlist.auto(script), "auto", [f"toon.json: {e}" for e in errs]
    return spec, "toon.json", []


def two_line_captions(segments, seg_times, lang):
    from ..render import chunk_caption
    caps = []
    for seg in segments:
        a, b = seg_times[seg["id"]]
        lines = chunk_caption(seg["narration"], 34)
        pairs = [lines[i:i + 2] for i in range(0, len(lines), 2)]
        tot = sum(len(" ".join(p)) for p in pairs)
        t = a
        for p in pairs:
            d = (b - a) * len(" ".join(p)) / tot
            caps.append({"start": round(t, 3), "end": round(t + d, 3), "lines": p, "text": " ".join(p), "segment": seg["id"]})
            t += d
    # hold each caption over the short gap to the next one so the bar does not flicker
    for i in range(len(caps) - 1):
        if caps[i + 1]["start"] - caps[i]["end"] < 0.6:
            caps[i]["end"] = caps[i + 1]["start"]
    if caps:
        caps[-1]["end"] += 0.2
    return caps


def fit_voice(voiced: dict, keep: list[dict], spec: dict, max_seconds: float, max_speedup: float, work: Path):
    """Speed the narration up (atempo, pitch kept) only as much as needed to fit the platform limit."""
    from .engine import Timeline
    durs = {s["id"]: voiced[s["id"]]["seconds"] for s in keep}
    total = Timeline(spec, durs).total
    factor = 1.0
    if total > max_seconds:
        speech = sum(durs.values())
        factor = min(max_speedup, speech / max(1.0, speech - (total - max_seconds)))
    if factor <= 1.001:
        return {k: dict(v) for k, v in voiced.items()}, 1.0
    out_dir = work / "toon_voice"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for s in keep:
        v = voiced[s["id"]]
        dst = out_dir / f"{Path(v['wav']).stem}-x{factor:.3f}.wav"
        if not dst.exists():
            run(["ffmpeg", "-y", "-i", v["wav"], "-af", f"atempo={factor:.4f}", "-ar", str(SR), str(dst)])
        out[s["id"]] = {"id": s["id"], "wav": str(dst), "seconds": duration(dst)}
    return out, round(factor, 3)


_R = None


def _render_part(args):
    i, n0, n1, path = args
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", path],
                         stdin=subprocess.PIPE)
    for f in range(n0, n1):
        p.stdin.write(_R.frame(f / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on part {i}")
    return path


def render_frames(renderer, total: float, out: Path, work: Path, workers: int | None = None):
    global _R
    _R = renderer
    n = int(total * FPS)
    workers = workers or max(1, min(4, os.cpu_count() or 1))
    q = (n + workers - 1) // workers
    parts = [(i, i * q, min(n, (i + 1) * q), str(work / f"toon_part{i}.mp4")) for i in range(workers) if i * q < n]
    # backgrounds are built once here and shared with the workers by fork
    from .backgrounds import background
    for _, _, sh in renderer.tl.shots:
        background(sh["bg"])
    if workers == 1:
        files = [_render_part(p) for p in parts]
    else:
        with mp.get_context("fork").Pool(len(parts)) as pool:
            files = pool.map(_render_part, parts)
    lst = work / "toon_parts.txt"
    lst.write_text("".join(f"file '{f}'\n" for f in files))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    for f in files:
        Path(f).unlink(missing_ok=True)


def render_short(cdir: Path, script: dict, voiced_list: list[dict], fmt: dict, out_mp4: Path, work: Path,
                 label: str, stills: Path | None = None) -> dict:
    from ..render import narration_track, mix_audio
    from ..music import make_score
    from .engine import Renderer
    work.mkdir(parents=True, exist_ok=True)
    spec, source, warnings = load_spec(cdir, script)
    keep, dropped = shotlist.kept_segments(script, spec)
    tcfg = fmt.get("toon", {})
    voiced = {v["id"]: v for v in voiced_list}
    voiced, speed = fit_voice(voiced, keep, spec, float(tcfg.get("fit_seconds", 178)), float(tcfg.get("max_speedup", 1.15)), work)
    durs = {s["id"]: voiced[s["id"]]["seconds"] for s in keep}
    r = Renderer(spec, durs, [], label)
    caps = two_line_captions(keep, r.tl.seg, script.get("language", "en"))
    r.captions = caps
    total = r.tl.total
    info = {"style": "toon", "shotlist": source, "warnings": warnings, "dropped_segments": dropped,
            "voice_speedup": speed, "seconds_planned": round(total, 2),
            "shots": [{"bg": sh["bg"], "start": round(a, 2), "end": round(b, 2), "segments": sh["segments"]}
                      for a, b, sh in r.tl.shots],
            "segments": [{"id": sid, "start": round(a, 3), "end": round(b, 3)} for sid, (a, b) in r.tl.seg.items()],
            "captions": [{k: c[k] for k in ("start", "end", "text", "segment")} for c in caps]}
    if stills:
        from PIL import Image
        ims = [r.frame((a + b) / 2).resize((270, 480)) for a, b in r.tl.seg.values()]
        cols = 7
        sheet = Image.new("RGB", (270 * cols, 480 * ((len(ims) + cols - 1) // cols)), (255, 255, 255))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * 270, (i // cols) * 480))
        sheet.save(stills, quality=88)
        info["stills"] = str(stills)
        return info
    silent = work / "toon_silent.mp4"
    render_frames(r, total, silent, work, int(tcfg.get("workers", 0)) or None)
    timeline = [{"id": sid, "start": a, "end": b, "wav": voiced[sid]["wav"]} for sid, (a, b) in r.tl.seg.items()]
    narr = work / "toon_narration.wav"
    narration_track(timeline, total, narr)
    cues = []
    for s in keep:
        sc = s.get("scene") or {}
        if sc.get("type") in ("chapter", "cold_open"):
            cues.append({"t": r.tl.seg[s["id"]][0], "type": sc["type"], "items": 0})
    bed, _sfx = make_score(total + 1, cues, work / "toon_music.wav", work / "toon_sfx.wav")
    audio = work / "toon_audio.wav"
    mix_audio(narr, bed, audio)
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", str(out_mp4)])
    silent.unlink(missing_ok=True)
    info["seconds"] = round(duration(out_mp4), 2)
    return info


def main():
    from ..ticket import ROOT
    from ..tts import voice_segments
    ap = argparse.ArgumentParser()
    ap.add_argument("content_dir")
    ap.add_argument("--stills", action="store_true", help="contact sheet only (fast): one frame per segment")
    ap.add_argument("--placeholder-voice", action="store_true", help="silent voice sized like speech (no network)")
    ap.add_argument("--check", action="store_true", help="validate toon.json and exit")
    ap.add_argument("--write-auto", action="store_true", help="write the automatic shot list to toon.json as a starting point")
    a = ap.parse_args()
    cdir = Path(a.content_dir).resolve()
    script = json.loads((cdir / "script.json").read_text(encoding="utf-8"))
    if a.write_auto:
        (cdir / "toon.json").write_text(json.dumps(shotlist.auto(script), ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"wrote {cdir / 'toon.json'}")
        return
    if a.check:
        p = cdir / "toon.json"
        errs = shotlist.validate(json.loads(p.read_text(encoding="utf-8")), script) if p.exists() else ["no toon.json (auto shot list will be used)"]
        print("\n".join(errs) or "toon.json OK")
        raise SystemExit(1 if errs else 0)
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    fmt = next(f for f in cfg["formats"].values() if f.get("style") == "toon")
    lang = script.get("language", "th")
    vcfg = dict(cfg.get("voices", {}).get(lang, cfg["voice"]), lang=lang)
    keep, _ = shotlist.kept_segments(script, json.loads((cdir / "toon.json").read_text()) if (cdir / "toon.json").exists() else None)
    voiced = voice_segments(keep, vcfg, cdir / "work" / "voice", a.placeholder_voice)
    out_dir = cdir / "preview"
    out_dir.mkdir(exist_ok=True)
    label = f"BRAND CHAPTER ONE  ·  {script.get('episode_label', cdir.name)}"
    info = render_short(cdir, script, voiced, fmt, out_dir / f"{cdir.name}-toon-preview.mp4", cdir / "work", label,
                        stills=out_dir / f"{cdir.name}-toon-stills.jpg" if a.stills else None)
    print(json.dumps({k: v for k, v in info.items() if k != "captions"}, ensure_ascii=False, indent=1))
