"""Video Editor & Motion Designer: assemble narration, motion graphics, captions, music.

python -m studio.render content/<ID> [--placeholder-voice] [--format long_16x9]

Outputs (in content/<ID>/renders/):
  <ID>-long-v<N>.mp4     final 16:9 master (H.264/AAC, -14 LUFS)
  <ID>-long-v<N>.srt     Thai captions (also burned in)
  <ID>-long-v<N>.json    render manifest: timings, scenes, on-screen text, captions
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .design import C, caption_sprite, paste_alpha, text_size
from .scenes import make_scene
from .media import run, duration
from .music import make_bed, make_score
from .tts import voice_segments, SR
from .ticket import Ticket, ROOT

LEAD_IN = 0.35
DEFAULT_PAUSE = 0.32
XFADE = 0.30


def chunk_caption(text: str, limit: int = 34) -> list[str]:
    words, out, cur = text.split(" "), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cur and len(trial) > limit:
            out.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        out.append(cur)
    return out


def srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"


def build_timeline(segments, voiced):
    t = LEAD_IN
    timeline, captions, scenes = [], [], []
    for seg, v in zip(segments, voiced):
        start, dur = t, v["seconds"]
        timeline.append({"id": seg["id"], "start": round(start, 3), "end": round(start + dur, 3),
                         "wav": v["wav"]})
        chunks = chunk_caption(seg["narration"])
        total = sum(len(c) for c in chunks)
        ct = start
        for c in chunks:
            cd = dur * len(c) / total
            captions.append({"start": round(ct, 3), "end": round(ct + cd, 3), "text": c, "segment": seg["id"]})
            ct += cd
        if seg.get("scene"):
            scenes.append({"spec": seg["scene"], "start": start, "segment": seg["id"]})
        t = start + dur + seg.get("pause_after", DEFAULT_PAUSE)
    total = t + 0.6
    for i, s in enumerate(scenes):
        s["end"] = scenes[i + 1]["start"] if i + 1 < len(scenes) else total
    if scenes:
        scenes[0]["start"] = 0.0
    return timeline, captions, scenes, total


def narration_track(timeline, total, out: Path):
    inputs, filters = [], []
    for i, seg in enumerate(timeline):
        inputs += ["-i", seg["wav"]]
        ms = int(seg["start"] * 1000)
        filters.append(f"[{i}:a]adelay={ms}|{ms},apad[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(len(timeline)))
    fc = ";".join(filters) + f";{mix}amix=inputs={len(timeline)}:normalize=0,atrim=0:{total:.3f}[out]"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[out]", "-ar", str(SR), "-ac", "1", str(out)])


def mix_audio(narr: Path, bed: Path, out: Path, sfx: Path | None = None):
    """Music ducks hard under the voice and comes up between lines; sound effects sit on top;
    then two-pass loudness normalise to -14 LUFS / -1.5 dBTP. The ducked music is also written
    on its own (music_ducked.wav) so QC can check the voice stays well above it."""
    pre = out.with_name("premix.wav")
    ducked = out.with_name("music_ducked.wav")
    fc = ("[1:a]volume=-4dB,aformat=channel_layouts=stereo[m];"
          "[0:a]aformat=channel_layouts=stereo,asplit=3[v][sc][sc2];"
          "[m][sc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=300:makeup=1[md];"
          "[md]asplit=2[md1][md2];[sc2]anullsink;")
    if sfx:
        fc += "[2:a]volume=-8dB,aformat=channel_layouts=stereo[fx];[v][md1][fx]amix=inputs=3:normalize=0[o]"
    else:
        fc += "[v][md1]amix=inputs=2:normalize=0[o]"
    run(["ffmpeg", "-y", "-i", str(narr), "-i", str(bed), *(["-i", str(sfx)] if sfx else []), "-filter_complex", fc,
         "-map", "[o]", "-ar", str(SR), str(pre), "-map", "[md2]", "-ar", str(SR), str(ducked)])
    p1 = subprocess.run(["ffmpeg", "-i", str(pre), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                         "-f", "null", "-"], capture_output=True, text=True).stderr
    js = json.loads(p1[p1.rindex("{"):p1.rindex("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    run(["ffmpeg", "-y", "-i", str(pre), "-af", ln, "-ar", str(SR), "-c:a", "pcm_s16le", str(out)])
    pre.unlink(missing_ok=True)


def _ssim(copy: Path, master: Path) -> float:
    """SSIM of the copy against the master, at the copy's own size."""
    import re as _re
    from .media import probe
    st = next(x for x in probe(copy)["streams"] if x["codec_type"] == "video")
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(copy), "-i", str(master), "-lavfi",
                          f"[1:v]scale={st['width']}:{st['height']}:flags=lanczos[m];[0:v][m]ssim", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = _re.search(r"All:([\d.]+)", log)
    return float(m.group(1)) if m else 0.0


def upload_copy(src: Path, dst: Path, seconds: float, spec: dict, work: Path) -> dict:
    """A copy small enough for Make's free plan (5 MB per file). Flat paper-and-ink graphics
    keep full 1080p at this size; clips with moving photos need more bits than 5 MB allows at
    1080p, so if 1080p falls below the quality floor the copy is made at 720p instead (QC
    measures SSIM against the master at the copy's size)."""
    best = None
    for height in (1080, 720):
        # the 720p fallback also gives the voice-and-music track 64 kbps AAC, for more picture bits
        akb = spec["audio_kbps"] if height == 1080 else min(64, spec["audio_kbps"])
        kb = (spec["max_bytes"] * 8 * 0.97 / seconds / 1000) - akb - 4
        vf = [] if height == 1080 else ["-vf", f"scale=-2:{height}:flags=lanczos"]
        for _ in range(4):
            vk = max(40, int(kb))
            log = str(work / "x264pass")
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), *vf, "-c:v", "libx264", "-preset", "veryslow", "-tune", "animation", "-b:v", f"{vk}k",
                 "-pass", "1", "-passlogfile", log, "-an", "-f", "null", "-"])
            run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), *vf, "-c:v", "libx264", "-preset", "veryslow", "-tune", "animation", "-b:v", f"{vk}k",
                 "-pass", "2", "-passlogfile", log, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{akb}k",
                 "-movflags", "+faststart", "-map_metadata", "0", str(dst)])
            if dst.stat().st_size <= spec["max_bytes"]:
                break
            kb *= 0.88
        for f in work.glob("x264pass*"):
            f.unlink()
        q = _ssim(dst, src)
        best = {"video_kbps": vk, "bytes": dst.stat().st_size, "height": height, "ssim": round(q, 4)}
        if q >= spec.get("min_ssim", 0):
            break
    return best


def render_video(scenes, captions, total, W, H, fps, label, out: Path, preview_every: float = 0):
    objs = [make_scene(s["spec"], W, H, label) for s in scenes]
    cap_cache = {}
    nframes = int(total * fps)
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                             "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)],
                            stdin=subprocess.PIPE)
    si, ci = 0, 0
    for f in range(nframes):
        t = f / fps
        while si + 1 < len(scenes) and t >= scenes[si + 1]["start"]:
            si += 1
        sc = scenes[si]
        lt = t - sc["start"]
        img = objs[si].draw(lt, sc["end"] - sc["start"])
        if si > 0 and lt < XFADE:
            prev = scenes[si - 1]
            pimg = objs[si - 1].draw(t - prev["start"], prev["end"] - prev["start"])
            img = Image.blend(pimg, img, lt / XFADE)
        # progress rule along the top: the chapter being "drawn"
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, int(W * t / total), 5], fill=C["orange"])
        # captions (burned in for muted mobile viewing; SRT also delivered)
        while ci < len(captions) and t >= captions[ci]["end"]:
            ci += 1
        if ci < len(captions) and captions[ci]["start"] <= t < captions[ci]["end"]:
            key = captions[ci]["text"]
            if key not in cap_cache:
                cap_cache[key] = caption_sprite(key, W, H)
            cs = cap_cache[key]
            # 9:16: bottom edge at 80% of the height, above Facebook's description and buttons
            paste_alpha(img, cs, ((W - cs.width) // 2, int(H * (0.80 if H > W else 0.955)) - cs.height))
        proc.stdin.write(img.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg video encode failed")


def add_upload_copy(t: Ticket, cdir: Path, fmt: dict):
    """Same picture and sound as the approved master, re-encoded small; QC'd here."""
    from .qc import check_upload_copy
    rv = t.data["versions"]["render"]
    stem = f"{t.id}-long-v{rv}"
    rdir = cdir / "renders"
    mp4, mpath = rdir / f"{stem}.mp4", rdir / f"{stem}.json"
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    uc = fmt["upload_copy"]
    upath = rdir / f"{stem}-{uc['stem_suffix']}.mp4"
    work = cdir / "work"
    work.mkdir(exist_ok=True)
    manifest["upload_copy"] = {"key": uc["key"], "video": str(upath.relative_to(ROOT)),
                               **upload_copy(mp4, upath, duration(mp4), uc, work)}
    manifest["files"][uc["key"]] = manifest["upload_copy"]["video"]
    issues = []
    check = check_upload_copy(manifest, mp4, fmt, issues)
    if issues:
        raise SystemExit(f"ไฟล์ส่ง YouTube ไม่ผ่าน: {issues}")
    mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    qpath = rdir / f"{stem}-qc.json"
    if qpath.exists():
        q = json.loads(qpath.read_text(encoding="utf-8"))
        q["youtube_upload_copy"] = check
        qpath.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")
    t.stage("edit")["outputs"][uc["key"]] = manifest["upload_copy"]["video"]
    t.log("editor", "upload_copy", f"ไฟล์ส่ง YouTube ผ่าน Make {check['bytes'] / 1e6:.2f} MB SSIM {check['ssim_vs_master']}")
    t.save()
    print(json.dumps(check, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content_dir")
    ap.add_argument("--placeholder-voice", action="store_true",
                    help="local preview without network TTS; QC will HOLD such renders")
    ap.add_argument("--format", default="long_16x9")
    ap.add_argument("--upload-copy-only", action="store_true",
                    help="make the small Make/YouTube copy of the CURRENT render version from its master (no new version)")
    ap.add_argument("--max-seconds", type=float, default=0, help="debug: render only the first N seconds")
    a = ap.parse_args()

    cdir = Path(a.content_dir).resolve()
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    fmt = cfg["formats"][a.format]
    script = json.loads((cdir / "script.json").read_text(encoding="utf-8"))
    # photo scenes: attach the downloaded Commons image and its credit (studio.images)
    cred_path = cdir / "images" / "credits.json"
    credits = json.loads(cred_path.read_text(encoding="utf-8")) if cred_path.exists() else {}
    for seg in script["segments"]:
        sc = seg.get("scene")
        if sc and sc.get("type") == "photo":
            img = cdir / "images" / f"{seg['id']}.jpg"
            if img.exists() and seg["id"] in credits:
                from .images import credit_line
                sc["_img"], sc["_credit"] = str(img), credit_line(credits[seg["id"]])
    t = Ticket.load(cdir.name, cdir.parent)
    W, H, fps = fmt["width"], fmt["height"], fmt["fps"]
    if a.upload_copy_only:
        return add_upload_copy(t, cdir, fmt)

    preview = a.placeholder_voice
    if not preview:
        rv_ok = t.latest_verdict("script_review")
        if not rv_ok or rv_ok["verdict"] != "PASS" or rv_ok["script_version"] != script["script_version"] \
                or script["script_version"] != t.data["versions"]["script"]:
            raise SystemExit(f"บท v{script['script_version']} ยังไม่ผ่าน Fact-check ก่อนผลิต: หยุดเรนเดอร์")
        t.start("voice")
    lang = script.get("language", "th")
    vcfg = dict(cfg.get("voices", {}).get(lang, cfg["voice"]), lang=lang)
    voiced = voice_segments(script["segments"], vcfg, cdir / "work" / "voice", a.placeholder_voice)
    if not preview:
        t.complete("voice", {"engine": "placeholder-silence" if a.placeholder_voice else vcfg["voice"],
                         "segments": len(voiced), "seconds": round(sum(v["seconds"] for v in voiced), 2)},
               note="เสียงจำลอง (ไม่มีเสียงพูด) สำหรับพรีวิวในเครื่องเท่านั้น" if a.placeholder_voice else None)

    timeline, captions, scenes, total = build_timeline(script["segments"], voiced)
    if a.max_seconds:
        total = min(total, a.max_seconds)
        captions = [c for c in captions if c["start"] < total]
        scenes = [s for s in scenes if s["start"] < total]
        scenes[-1]["end"] = total

    rdir = cdir / ("preview" if preview else "renders")
    rdir.mkdir(exist_ok=True)
    if preview:
        rv, stem = 0, f"{t.id}-preview"
    else:
        t.start("edit")
        rv = t.bump_version("render")
        stem = f"{t.id}-long-v{rv}"
    work = cdir / "work"
    narr = work / "narration.wav"
    narration_track([x for x in timeline if x["start"] < total], total, narr)
    cues = [{"t": sc["start"], "type": sc["spec"]["type"], "items": len(sc["spec"].get("items", []))} for sc in scenes]
    bed, sfx = make_score(total + 1, cues, work / "music_bed.wav", work / "sfx.wav")
    audio = work / "final_audio.wav"
    mix_audio(narr, bed, audio, sfx)
    silent = work / "video_silent.mp4"
    label = f"BRAND CHAPTER ONE  ·  {script.get('episode_label', t.id)}"
    render_video(scenes, captions, total, W, H, fps, label, silent)
    mp4 = rdir / f"{stem}.mp4"
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
         "-metadata", f"comment={t.id} render v{rv} script v{script['script_version']}", str(mp4)])
    up = None
    if fmt.get("upload_copy"):
        uc = fmt["upload_copy"]
        upath = rdir / f"{stem}-{uc['stem_suffix']}.mp4"
        up = {"key": uc["key"], "video": str(upath.relative_to(ROOT)), **upload_copy(mp4, upath, duration(mp4), uc, work)}
    # same picture story reframed for 9:16 (Facebook): its own layouts, the same audio track
    variants = {}
    for vname, vf in cfg["formats"].items():
        if vf.get("enabled") and vf.get("render_with") == a.format:
            vstem = f"{t.id}-{vf['stem']}-v{rv}" if not preview else f"{t.id}-preview-{vf['stem']}"
            vmp4 = rdir / f"{vstem}.mp4"
            if vf.get("style") == "toon":
                # cartoon Short: its own shot list (toon.json), its own cut of the narration and music
                from .toon.render import render_short
                toon = render_short(cdir, script, voiced, vf, vmp4, work, label)
                if toon["warnings"]:
                    t.log("editor", "toon_shotlist", "ใช้ฉากอัตโนมัติแทน toon.json: " + "; ".join(toon["warnings"])[:400])
                variants[vname] = {"format": vname, "style": "toon", "width": vf["width"], "height": vf["height"],
                                   "fps": vf["fps"], "platforms": vf.get("platforms", []),
                                   "video": str(vmp4.relative_to(ROOT)), "seconds": round(duration(vmp4), 2), "toon": toon}
                continue
            vsilent = work / f"video_silent_{vname}.mp4"
            render_video(scenes, captions, total, vf["width"], vf["height"], vf["fps"], label, vsilent)
            run(["ffmpeg", "-y", "-i", str(vsilent), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
                 "-metadata", f"comment={t.id} render v{rv} {vname} script v{script['script_version']}", str(vmp4)])
            vsilent.unlink(missing_ok=True)
            variants[vname] = {"format": vname, "width": vf["width"], "height": vf["height"], "fps": vf["fps"],
                               "platforms": vf.get("platforms", []), "video": str(vmp4.relative_to(ROOT)),
                               "seconds": round(duration(vmp4), 2)}
    srt = rdir / f"{stem}.srt"
    srt.write_text("\n".join(f"{i + 1}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n"
                             for i, c in enumerate(captions)), encoding="utf-8")
    manifest = {
        "content_id": t.id, "render_version": rv, "script_version": script["script_version"],
        "format": a.format, "width": W, "height": H, "fps": fps, "seconds": round(duration(mp4), 2),
        "placeholder_voice": a.placeholder_voice,
        "segments": [{k: v for k, v in x.items() if k != "wav"} for x in timeline],
        "scenes": [{"start": round(s["start"], 2), "end": round(s["end"], 2), "segment": s["segment"],
                    "type": s["spec"]["type"],
                    "onscreen": [v for k, v in s["spec"].items() if k not in ("type", "view", "tubes", "highlight", "from_year", "search", "file") and not k.startswith("_") and isinstance(v, (str, int))]
                    + [str(v) for i in s["spec"].get("items", []) for v in (i.get("year"), i.get("label"))]}
                   for s in scenes],
        "captions": captions,
        "files": {"video": str(mp4.relative_to(ROOT)), "srt": str(srt.relative_to(ROOT)),
                  **{f"video_{v.split('_')[0]}": x["video"] for v, x in variants.items()},
                  **({up["key"]: up["video"]} if up else {})},
        "upload_copy": up,
        "variants": variants,
        "music": {"source": "studio.music (generated in-house)", "license": "owned by channel"},
        "fonts": ["Kanit (OFL-1.1)", "IBM Plex Sans Thai (OFL-1.1)", "IBM Plex Mono (OFL-1.1)"],
    }
    (rdir / f"{stem}.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if not preview:
      t.complete("edit", {"render_version": rv, "video": manifest["files"]["video"], "srt": manifest["files"]["srt"],
                        "seconds": manifest["seconds"],
                        **{k: v for k, v in manifest["files"].items() if k.startswith("video_")}})
    print(json.dumps({"video": str(mp4), "variants": {k: v["video"] for k, v in variants.items()}, "seconds": manifest["seconds"], "render_version": rv}, ensure_ascii=False))


if __name__ == "__main__":
    main()
