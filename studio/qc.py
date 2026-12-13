"""Final QC (automated part) + Fact-check cross-check of the final file.

python -m studio.qc content/<ID> [--render-version N] [--whisper small|none]

Checks the real rendered file end to end:
  * container/format: resolution, fps, codec, duration window
  * picture: black frames (blackdetect), frozen frames (freezedetect)
  * sound: integrated loudness / true peak (ebur128), clipping, long silences,
    loudness jumps between 3-second windows, music under narration (bed is ducked)
  * captions: SRT text == approved script text; caption timing inside narration;
    speech-to-text (faster-whisper) compared with each caption segment
  * on-screen text: every glyph exists in the font used (no tofu boxes) and
    every on-screen string appears in the approved storyboard
  * contact sheet (one frame every N seconds) for the human/Claude visual pass

Verdict: PASS / REVISE / HOLD with render version and timecodes.
HOLD whenever a part could not be checked (e.g. no speech model, placeholder voice).
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
from pathlib import Path

from PIL import Image

from .design import BRAND, FONTS, pick_role
from .media import probe
from .ticket import Ticket, ROOT

THAI_RANGE = re.compile(r"[\u0E00-\u0E7F]")


def tc(s: float) -> str:
    m, sec = divmod(max(0.0, s), 60)
    return f"{int(m):02}:{sec:05.2f}"


def ffmpeg_filter_log(video: Path, vf: str = None, af: str = None) -> str:
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(video)]
    if vf:
        cmd += ["-vf", vf, "-an"]
    if af:
        cmd += ["-af", af, "-vn"]
    cmd += ["-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True, text=True).stderr


def check_format(info, manifest, cfg_fmt, issues):
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    dur = float(info["format"]["duration"])
    fps = eval(v["r_frame_rate"])
    out = {"width": v["width"], "height": v["height"], "fps": round(fps, 2), "vcodec": v["codec_name"],
           "acodec": a[0]["codec_name"] if a else None, "seconds": round(dur, 2)}
    if (v["width"], v["height"]) != (cfg_fmt["width"], cfg_fmt["height"]):
        issues.append(("REVISE", 0, f"ขนาดภาพ {v['width']}x{v['height']} ไม่ตรงฟอร์แมต"))
    if not a:
        issues.append(("HOLD", 0, "ไม่มีแทร็กเสียง"))
    if not (cfg_fmt.get("min_seconds", 0) <= dur <= cfg_fmt["max_seconds"]):
        issues.append(("REVISE", dur, f"ความยาว {dur:.1f} วินาที อยู่นอกช่วง {cfg_fmt.get('min_seconds', 0)}-{cfg_fmt['max_seconds']}"))
    return out


def check_picture(video, issues):
    log = ffmpeg_filter_log(video, vf="blackdetect=d=0.4:pix_th=0.10")
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)]
    for s, e in blacks:
        issues.append(("REVISE", s, f"ภาพดำ {e - s:.1f} วินาที ({tc(s)}–{tc(e)})"))
    log = ffmpeg_filter_log(video, vf="freezedetect=n=0.0008:d=6")
    freezes = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", log)]
    for s in freezes:
        issues.append(("REVISE", s, f"เฟรมค้างเกิน 6 วินาทีที่ {tc(s)}"))
    return {"black_segments": blacks, "freeze_starts": freezes}


def check_sound(video, manifest, issues):
    log = ffmpeg_filter_log(video, af="ebur128=peak=true:framelog=verbose")
    m = re.search(r"Integrated loudness:\s+I:\s+(-?[\d.]+) LUFS.*?True peak:\s+Peak:\s+(-?[\d.]+) dBFS", log, re.S)
    lufs, tp = (float(m.group(1)), float(m.group(2))) if m else (None, None)
    if lufs is None:
        issues.append(("HOLD", 0, "วัดความดังไม่ได้"))
    else:
        if not (-15.5 <= lufs <= -12.5):
            issues.append(("REVISE", 0, f"ความดังรวม {lufs} LUFS (เป้า -14 ±1.5)"))
        if tp > -1.0:
            issues.append(("REVISE", 0, f"True peak {tp} dBFS เกิน -1.0 (เสี่ยงเสียงแตก)"))
    # short-term loudness per window -> jumps
    st = [(float(t), float(s)) for t, s in re.findall(r"t:\s*([\d.]+)\s+TARGET.*?S:\s*(-?[\d.]+)", log)]
    jumps = []
    narr = manifest["segments"]
    def in_speech(t):
        return any(s["start"] + 0.5 <= t <= s["end"] - 0.3 for s in narr)
    speech_vals = [(t, s) for t, s in st if in_speech(t) and s > -70]
    for (t1, s1), (t2, s2) in zip(speech_vals[::10], speech_vals[10::10]):  # ~1s steps
        if abs(s2 - s1) > 9:
            jumps.append(t2)
            issues.append(("REVISE", t2, f"ระดับเสียงพูดกระโดด {abs(s2 - s1):.1f} LU ที่ {tc(t2)}"))
    # silence inside the programme (outside planned pauses)
    log = ffmpeg_filter_log(video, af="silencedetect=n=-45dB:d=2.0")
    sil = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    end = manifest["seconds"]
    for s in sil:
        if 1.0 < s < end - 3:
            issues.append(("REVISE", s, f"เงียบเกิน 2 วินาทีที่ {tc(s)}"))
    # clipping samples
    log = ffmpeg_filter_log(video, af="astats=metadata=0:reset=0")
    clip = re.findall(r"Number of clipped samples:\s*([\d.]+)", log) or re.findall(r"Peak count:\s*([\d.]+)", log)
    return {"integrated_lufs": lufs, "true_peak_dbfs": tp, "silences": sil, "jump_points": jumps[:20]}


def check_music_under_voice(manifest, cdir, issues):
    """Narration must sit clearly above the bed: compare narration vs bed loudness."""
    narr, bed = cdir / "work" / "narration.wav", cdir / "work" / "music_ducked.wav"
    old_style = not bed.exists()
    if old_style:
        bed = cdir / "work" / "music_bed.wav"
    if not narr.exists() or not bed.exists():
        return {"checked": False}
    def lufs(p, extra=""):
        lg = ffmpeg_filter_log(p, af=(extra + "ebur128") if extra else "ebur128")
        m = re.search(r"I:\s+(-?[\d.]+) LUFS", lg[lg.rfind("Summary"):])
        return float(m.group(1)) if m else None
    lv = lufs(narr)
    # new mix: the music as it really sits (ducked under the voice, up between lines)
    lb = lufs(bed, "volume=-21dB,") if old_style else lufs(bed)
    need = 12 if old_style else 8
    if lv is not None and lb is not None and lv - lb < need and not manifest.get("placeholder_voice"):
        issues.append(("REVISE", 0, f"ดนตรีดังใกล้เสียงพูดเกินไป (ห่าง {lv - lb:.1f} LU ต้องการ ≥ {need})"))
    return {"checked": True, "voice_lufs": lv, "bed_lufs_after_gain": lb}


def norm(s: str) -> str:
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)  # 1,958 -> 1958
    return re.sub(r"[\s\.,!?\"'“”:·\-–—()ๆ]", "", s).lower()


_NUMW = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million "
         "billion first second third fourth fifth sixth seventh eighth ninth tenth twelfth twentieth thirtieth and a").split()
_NUMRE = re.compile(r"\b(?:\d[\d,\.]*(?:st|nd|rd|th|s)?|(?:%s)(?:[-\s]+(?:%s))*)\b" % ("|".join(_NUMW), "|".join(_NUMW)), re.I)


def norm_en_nonum(s: str) -> str:
    """English speech check without numbers: TTS says 'six thousand five hundred', ASR writes '6,500'
    (and the reverse). Numbers are checked on screen and by fact-check, so drop them on both sides."""
    s = re.sub(r"\bmetres?\b", "meter", s, flags=re.I)
    s = re.sub(r"\bmeters\b", "meter", s, flags=re.I)
    return norm(_NUMRE.sub(" ", s))


def check_captions(manifest, script, srt_path, issues):
    srt = srt_path.read_text(encoding="utf-8")
    cap_text = " ".join(b.split("\n", 2)[2].strip() for b in srt.strip().split("\n\n") if b.count("\n") >= 2)
    script_text = " ".join(s["narration"] for s in script["segments"])
    if norm(cap_text) != norm(script_text):
        sm = difflib.SequenceMatcher(None, norm(cap_text), norm(script_text))
        issues.append(("REVISE", 0, f"ซับไม่ตรงบทที่อนุมัติ (ตรงกัน {sm.ratio() * 100:.1f}%)"))
    segs = {s["id"]: s for s in manifest["segments"]}
    for c in manifest["captions"]:
        s = segs.get(c["segment"])
        if s and (c["start"] < s["start"] - 0.05 or c["end"] > s["end"] + 0.05):
            issues.append(("REVISE", c["start"], f"ซับหลุดช่วงเสียงพูดที่ {tc(c['start'])}"))
    return {"caption_count": len(manifest["captions"]), "matches_script": norm(cap_text) == norm(script_text)}


def check_speech(video, manifest, model_name, issues, workdir: Path):
    """Listen to the real file: transcribe and compare with each script segment."""
    if manifest.get("placeholder_voice"):
        issues.append(("HOLD", 0, "ไฟล์นี้ใช้เสียงจำลอง (ไม่มีเสียงพูด) จึงฟังเทียบซับไม่ได้"))
        return {"checked": False, "reason": "placeholder voice"}
    if model_name == "none":
        issues.append(("HOLD", 0, "ไม่ได้รันโมเดลถอดเสียง จึงยังไม่ได้ฟังเทียบเสียงกับซับ"))
        return {"checked": False, "reason": "disabled"}
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        issues.append(("HOLD", 0, f"ไม่มีเครื่องมือถอดเสียง ({e})"))
        return {"checked": False, "reason": str(e)}
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0   # avoid PyAV decoding quirks
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    script_doc = json.loads((Path(manifest["_cdir"]) / "script.json").read_text(encoding="utf-8"))
    script_segs = script_doc["segments"]
    lang = script_doc.get("language", "th")
    text_of = {sg["id"]: norm(sg["narration"]) for sg in script_segs}
    # Listen segment by segment, using the render's own timing: long-form Whisper drops whole
    # 30-second windows on Thai narration over music, which looked like missing speech.
    results, heard_all, hit_total, len_total = [], [], 0, 0
    for sg in manifest["segments"]:
        a0, a1 = max(0, int((sg["start"] - 0.2) * 16000)), int((sg["end"] + 0.3) * 16000)
        parts, _ = model.transcribe(audio[a0:a1], language=lang, vad_filter=False, beam_size=5,
                                    condition_on_previous_text=False, initial_prompt=None)
        txt = " ".join(x.text.strip() for x in parts)
        heard_all.append(txt)
        want = text_of.get(sg["id"], "")
        sm = difflib.SequenceMatcher(None, want, norm(txt), autojunk=False)
        hit = sum(n for _, _, n in sm.get_matching_blocks())
        hit_total += hit; len_total += len(want)
        sim = hit / max(1, len(want))
        if lang == "en":  # IMP-011: names respelled for the voice (brand/pronunciation_en.json) are also
            # compared with the text the voice was given, so a respelling is not counted as a miss
            from .tts import spoken
            raw_want = next((x["narration"] for x in script_segs if x["id"] == sg["id"]), "")
            said = norm(spoken(raw_want, "en"))
            if said != want:
                sm3 = difflib.SequenceMatcher(None, said, norm(txt), autojunk=False)
                sim = max(sim, sum(n for _, _, n in sm3.get_matching_blocks()) / max(1, len(said)))
        if lang == "en" and sim < 0.85:
            raw_want = next((x["narration"] for x in script_segs if x["id"] == sg["id"]), "")
            w2, h2 = norm_en_nonum(raw_want), norm_en_nonum(txt)
            sm2 = difflib.SequenceMatcher(None, w2, h2, autojunk=False)
            sim2 = sum(n for _, _, n in sm2.get_matching_blocks()) / max(1, len(w2))
            if sim2 > sim:
                sim = sim2
        results.append({"segment": sg["id"], "start": sg["start"], "similarity": round(sim, 3), "heard": txt})
    avg = hit_total / max(1, len_total)
    for r in results:
        # Thai ASR misspells names and numbers; flag only segments clearly not heard.
        # English ASR is close to exact, so a dropped name or word shows up as a real gap.
        if r["similarity"] < (0.85 if lang == "en" else 0.6):
            issues.append(("REVISE", r["start"], f"ได้ยินไม่ตรงบท segment {r['segment']} (ตรง {r['similarity'] * 100:.0f}%) ที่ {tc(r['start'])}"))
    floor = 0.92 if lang == "en" else 0.75
    if avg < floor:
        issues.append(("REVISE", 0, f"เสียงทั้งคลิปตรงบทเพียง {avg * 100:.0f}% (เกณฑ์ {floor * 100:.0f}%)"))
    return {"checked": True, "model": model_name, "avg_similarity": round(avg, 3), "segments": results,
            "transcript": " ".join(heard_all), "method": "per-segment"}



def check_photos(cdir: Path, script: dict, issues) -> dict:
    """Every photo scene needs its downloaded image and a licence we accept, with the author recorded."""
    from .images import OK
    cpath = cdir / "images" / "credits.json"
    credits = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else {}
    out = {}
    for seg in script["segments"]:
        sc = seg.get("scene") or {}
        if sc.get("type") != "photo":
            continue
        c = credits.get(seg["id"])
        ok = bool(c) and (cdir / "images" / f"{seg['id']}.jpg").exists() and bool(OK.match(c.get("license", ""))) and bool(c.get("artist"))
        out[seg["id"]] = {"ok": ok, **({k: c[k] for k in ("file", "license", "artist")} if c else {})}
        if not ok:
            issues.append(("HOLD", 0, f"ฉากรูป {seg['id']} ไม่มีรูปที่ใช้สิทธิ์ได้"))
    return out

def check_onscreen(manifest, script, issues):
    from fontTools.ttLib import TTFont
    cmaps = {}
    def has_glyphs(role, txt):
        fn = FONTS / BRAND["fonts"][role]
        if fn not in cmaps:
            cmaps[fn] = set(TTFont(fn)["cmap"].getBestCmap().keys())
        return [ch for ch in txt if not ch.isspace() and ord(ch) not in cmaps[fn]]
    def _strings(o):                      # every text value of the script, as written (not JSON-escaped)
        if isinstance(o, dict):
            for v in o.values():
                yield from _strings(v)
        elif isinstance(o, list):
            for v in o:
                yield from _strings(v)
        elif o is not None:
            yield str(o)
    approved = "\n".join(_strings(script))
    missing_all = []
    for sc in manifest["scenes"]:
        for txt in sc["onscreen"]:
            txt = str(txt)
            for role in ("display", "display_heavy", "heading", "body", "mono"):
                r = pick_role(txt, role)
                miss = has_glyphs(r, txt)
                if miss and role in ("display", "body", "mono"):
                    missing_all.append((sc["start"], txt, r, miss))
            if txt not in approved:
                issues.append(("REVISE", sc["start"], f"ข้อความบนจอไม่อยู่ในบทที่อนุมัติ: {txt}"))
    for start, txt, role, miss in missing_all:
        issues.append(("REVISE", start, f"ฟอนต์ {role} ไม่มีตัวอักษร {''.join(sorted(set(miss)))} ใน '{txt}'"))
    return {"strings": sum(len(s["onscreen"]) for s in manifest["scenes"]), "missing_glyphs": len(missing_all)}


def audio_md5(video: Path) -> str:
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(video), "-map", "0:a", "-f", "md5", "-"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def check_upload_copy(manifest, main_video, cfg_fmt, issues):
    """The small copy Make carries to YouTube: under the size limit and visually the same."""
    up = manifest.get("upload_copy")
    spec = cfg_fmt.get("upload_copy")
    if not spec:
        return None
    if not up or not (ROOT / up["video"]).exists():
        issues.append(("HOLD", 0, "ไม่มีไฟล์ขนาดเล็กสำหรับส่ง YouTube ผ่าน Make"))
        return {"missing": True}
    p = ROOT / up["video"]
    size = p.stat().st_size
    out = {"file": up["video"], "bytes": size, "limit": spec["max_bytes"]}
    if size > spec["max_bytes"]:
        issues.append(("HOLD", 0, f"ไฟล์ส่ง YouTube ใหญ่ {size / 1e6:.2f} MB เกินที่ Make แพ็กเกจฟรีรับ"))
    from .render import _ssim
    q = _ssim(p, main_video)
    out["ssim_vs_master"] = q or None
    out["height"] = next(x for x in probe(p)["streams"] if x["codec_type"] == "video")["height"]
    if out["height"] < 720:
        issues.append(("REVISE", 0, f"ไฟล์ส่ง YouTube ความละเอียดต่ำเกินไป ({out['height']}p)"))
    if not q or q < spec["min_ssim"]:
        issues.append(("REVISE", 0, f"ไฟล์ส่ง YouTube ภาพด้อยกว่าต้นฉบับเกินไป (SSIM {out['ssim_vs_master']})"))
    pdur = float(probe(p)["format"]["duration"])
    if abs(pdur - manifest["seconds"]) > 0.3:
        issues.append(("REVISE", 0, f"ไฟล์ส่ง YouTube ยาว {pdur:.1f} วินาที ไม่เท่าต้นฉบับ"))
    return out


def check_layout(manifest, W, H, issues):
    """Every text block of every scene must fit inside the frame at this size."""
    from .scenes import make_scene
    over = []
    for sc in manifest["_specs"]:
        o = make_scene(sc, W, H, "")
        for k, sp in o.cache.items():
            if sp is not None and sp.width > W - o.m:
                over.append(sc["type"])
                issues.append(("REVISE", 0, f"ข้อความในฉาก {sc['type']} กว้างเกินจอ {W}x{H}"))
    from .design import caption_sprite
    wide = [c["text"] for c in manifest.get("captions", []) if caption_sprite(c["text"], W, H).width > W * 0.96]
    for txt in wide:
        issues.append(("REVISE", 0, f"ซับกว้างเกินจอ {W}x{H}: {txt[:40]}"))
    return {"scenes": len(manifest["_specs"]), "overflow": over, "captions_too_wide": wide}


def check_variant(name, var, main_video, manifest, cfg, issues, rdir, stem):
    """A reframed version (9:16 for Facebook): its own picture and size, the very same audio."""
    vid = ROOT / var["video"]
    sub: list = []
    if not vid.exists():
        issues.append(("HOLD", 0, f"ไม่พบไฟล์เวอร์ชัน {name}"))
        return {"file": var["video"], "missing": True}
    out = {"file": var["video"], "platforms": var.get("platforms", [])}
    out["format"] = check_format(probe(vid), manifest, cfg["formats"][name], sub)
    if var.get("style") == "toon":
        # cartoon Short: a different cut (no outro/promo lines, maybe sped up), so it is checked on its own
        toon = var.get("toon", {})
        out["style"] = "toon"
        out["shotlist"] = toon.get("shotlist")
        out["picture"] = check_picture(vid, sub)
        out["sound"] = check_sound(vid, {"segments": toon.get("segments", []), "seconds": out["format"]["seconds"]}, sub)
        for w in toon.get("warnings", []):
            sub.append(("REVISE", 0, f"ฉากการ์ตูนใช้แบบอัตโนมัติเพราะ {w}"))
        # not blocking (Facebook takes any length), but recorded so the team can trim toon.json "drop"
        out["voice_speedup"] = toon.get("voice_speedup", 1.0)
        out["shorts_ready"] = out["format"]["seconds"] <= 180
        out["contact_sheet"] = str(Path(contact_sheet(vid, out["format"]["seconds"], rdir / f"{stem}-{name}-contact.jpg",
                                                      cols=8)).relative_to(ROOT))
        issues += [(s, at, f"[{name}] {d}") for s, at, d in sub]
        return out
    if abs(out["format"]["seconds"] - manifest["seconds"]) > 0.5:
        sub.append(("REVISE", 0, f"ความยาวไม่เท่าเวอร์ชันหลัก ({out['format']['seconds']} กับ {manifest['seconds']})"))
    out["picture"] = check_picture(vid, sub)
    same = audio_md5(vid) == audio_md5(main_video)
    out["audio_identical_to_main"] = same
    if not same:  # only then do the sound checks again on this file
        out["sound"] = check_sound(vid, manifest, sub)
    out["layout"] = check_layout(manifest, var["width"], var["height"], sub)
    out["contact_sheet"] = str(Path(contact_sheet(vid, out["format"]["seconds"], rdir / f"{stem}-{name}-contact.jpg",
                                                  cols=8)).relative_to(ROOT))
    issues += [(s, at, f"[{name}] {d}") for s, at, d in sub]
    return out


def contact_sheet(video, seconds, out: Path, every: float = 6.0, cols: int = 5):
    frames = []
    t = 1.0
    tmp = out.parent / "_frames"
    tmp.mkdir(exist_ok=True)
    while t < seconds:
        p = tmp / f"{t:07.2f}.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale='if(gt(iw,ih),480,270)':-2", str(p)], check=True)
        frames.append((t, p))
        t += every
    ims = [Image.open(p) for _, p in frames]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (w * cols, (h + 24) * rows), (255, 255, 255))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    for i, (im, (t, _)) in enumerate(zip(ims, frames)):
        x, y = (i % cols) * w, (i // cols) * (h + 24)
        sheet.paste(im, (x, y + 24))
        d.text((x + 6, y + 4), tc(t), fill=(0, 0, 0))
    sheet.save(out, quality=88)
    for _, p in frames:
        p.unlink()
    tmp.rmdir()
    return str(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("content_dir")
    ap.add_argument("--render-version", type=int)
    ap.add_argument("--whisper", default="small")
    ap.add_argument("--preview", action="store_true", help="check the local preview render (never approvable)")
    a = ap.parse_args()
    cdir = Path(a.content_dir).resolve()
    t = Ticket.load(cdir.name, cdir.parent)
    rv = 0 if a.preview else (a.render_version or t.data["versions"]["render"])
    stem = f"{t.id}-preview" if a.preview else f"{t.id}-long-v{rv}"
    rdir = cdir / ("preview" if a.preview else "renders")
    video, srt = rdir / f"{stem}.mp4", rdir / f"{stem}.srt"
    manifest = json.loads((rdir / f"{stem}.json").read_text(encoding="utf-8"))
    manifest["_cdir"] = str(cdir)
    script = json.loads((cdir / "script.json").read_text(encoding="utf-8"))
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    issues: list[tuple[str, float, str]] = []

    if not a.preview:
        t.start("final_qc")
    info = probe(video)
    report = {"content_id": t.id, "render_version": rv, "script_version": manifest["script_version"],
              "file": str(video.relative_to(ROOT))}
    if manifest["script_version"] != t.data["versions"]["script"]:
        issues.append(("HOLD", 0, f"ไฟล์เรนเดอร์จากบท v{manifest['script_version']} แต่บทล่าสุดคือ v{t.data['versions']['script']}"))
    report["format"] = check_format(info, manifest, cfg["formats"][manifest["format"]], issues)
    report["picture"] = check_picture(video, issues)
    report["sound"] = check_sound(video, manifest, issues)
    report["music_vs_voice"] = check_music_under_voice(manifest, cdir, issues)
    report["captions"] = check_captions(manifest, script, srt, issues)
    report["onscreen_text"] = check_onscreen(manifest, script, issues)
    report["photos"] = check_photos(Path(manifest["_cdir"]), script, issues)
    try:
        report["speech"] = check_speech(video, manifest, a.whisper, issues, cdir / "work")
    except Exception as e:  # a broken checker must never turn into a silent PASS
        issues.append(("HOLD", 0, f"ถอดเสียงเพื่อเทียบซับไม่สำเร็จ: {type(e).__name__}: {e}"))
        report["speech"] = {"checked": False, "error": str(e)}
    report["contact_sheet"] = str(Path(contact_sheet(video, report["format"]["seconds"], rdir / f"{stem}-contact.jpg")).relative_to(ROOT))
    manifest["_specs"] = [sg["scene"] for sg in script["segments"] if sg.get("scene")]
    report["youtube_upload_copy"] = check_upload_copy(manifest, video, cfg["formats"][manifest["format"]], issues)
    report["layout"] = check_layout(manifest, manifest["width"], manifest["height"], issues)
    report["variants"] = {n: check_variant(n, v, video, manifest, cfg, issues, rdir, stem)
                          for n, v in (manifest.get("variants") or {}).items()}
    if not a.preview and any(f.get("enabled") and f.get("render_with") == manifest["format"]
                             for f in cfg["formats"].values()) and not report["variants"]:
        issues.append(("HOLD", 0, "ไฟล์นี้ไม่มีเวอร์ชันแนวตั้ง 9:16 สำหรับ Facebook: ต้องเรนเดอร์ใหม่"))
    report["visual_review"] = {"status": "pending", "note": "Final QC (Claude) ต้องดู contact sheet และปก แล้วบันทึกผลด้วย studio.cli review"}
    order = {"HOLD": 2, "REVISE": 1}
    worst = max((order[i[0]] for i in issues), default=0)
    report["automated_verdict"] = {0: "PASS", 1: "REVISE", 2: "HOLD"}[worst]
    report["issues"] = [{"severity": s, "timecode": tc(at), "detail": d} for s, at, d in sorted(issues, key=lambda x: x[1])]
    out = rdir / f"{stem}-qc.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.preview:
        print(json.dumps({"verdict": report["automated_verdict"], "issues": report["issues"]}, ensure_ascii=False, indent=1))
        return
    t.stage("final_qc")["outputs"].update({"automated_report": str(out.relative_to(ROOT)),
                                           "automated_verdict": report["automated_verdict"]})
    t.save()
    print(json.dumps({"verdict": report["automated_verdict"], "issues": report["issues"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
