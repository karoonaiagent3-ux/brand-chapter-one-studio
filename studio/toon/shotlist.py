"""toon.json: the per-episode shot list for the cartoon Short (format in studio/toon/README.md).

load() validates a hand-written toon.json; auto() writes a plain one from script.json when an
episode has none, so the pipeline never stops for lack of a shot list.
"""
from __future__ import annotations

import re

from .backgrounds import NAMES as BG_NAMES
from .chars import PRESETS, HAIRSTYLES, POSES, MOODS
from .overlays import PROPS

OVERLAYS = ("chip", "board", "tag", "prop", "ball", "marks", "portrait", "crack", "crowd", "hook", "focus", "dim")
REF = re.compile(r"^(shot|end|[A-Za-z0-9_]+?)(\.end)?(?:([+-])([\d.]+)(%?))?$")
PROMO = ("brand chapter one", "subscribe")


class ShotlistError(ValueError):
    pass


def kept_segments(script: dict, spec: dict | None) -> tuple[list[dict], list[str]]:
    """Segments the Short narrates. The Short tells the whole story in one place: no outro,
    no 'today on the channel' or 'subscribe' lines."""
    if spec and "drop" in spec:
        drop = set(spec["drop"])
    else:
        drop = {s["id"] for s in script["segments"]
                if (s.get("scene") or {}).get("type") == "outro" or any(p in s["narration"].lower() for p in PROMO)}
    keep = [s for s in script["segments"] if s["id"] not in drop]
    return keep, sorted(drop)


def check_ref(ref, seg_ids: set, where: str, errs: list):
    if isinstance(ref, (int, float)):
        return
    m = REF.match(str(ref))
    if not m or (m.group(1) not in ("shot", "end") and m.group(1) not in seg_ids):
        errs.append(f"{where}: time '{ref}' is not shot/end/<segment id>[.end][+-N or N%]")


def validate(spec: dict, script: dict) -> list[str]:
    errs: list[str] = []
    keep, _ = kept_segments(script, spec)
    ids = [s["id"] for s in keep]
    all_ids = {s["id"] for s in script["segments"]}
    for d in spec.get("drop", []):
        if d not in all_ids:
            errs.append(f"drop: unknown segment {d}")
    cast = spec.get("cast", {})
    for k, c in cast.items():
        if c.get("preset", "towny") not in PRESETS:
            errs.append(f"cast.{k}: unknown preset {c.get('preset')} (use one of {', '.join(PRESETS)})")
        if c.get("hairstyle") and c["hairstyle"] not in HAIRSTYLES:
            errs.append(f"cast.{k}: unknown hairstyle {c['hairstyle']}")
    who_ok = set(cast) | {"chap"}
    seen = []
    for i, sh in enumerate(spec.get("shots", [])):
        w = f"shots[{i}]"
        if sh.get("bg") not in BG_NAMES:
            errs.append(f"{w}: unknown bg {sh.get('bg')} (use one of {', '.join(BG_NAMES)})")
        segs = sh.get("segments") or []
        if not segs:
            errs.append(f"{w}: no segments")
        seen += segs
        sids = set(segs)
        for j, a in enumerate(sh.get("actors", [])):
            aw = f"{w}.actors[{j}]"
            if a.get("who") not in who_ok:
                errs.append(f"{aw}: '{a.get('who')}' is not in cast")
            for key in ("from", "until"):
                if key in a:
                    check_ref(a[key], sids, f"{aw}.{key}", errs)
            for m in a.get("moves", []):
                check_ref(m.get("at", "shot"), sids, f"{aw}.moves", errs)
            for tr in a.get("track", []):
                check_ref(tr.get("at", "shot"), sids, f"{aw}.track", errs)
                if tr.get("pose") and tr["pose"] not in POSES:
                    errs.append(f"{aw}.track: unknown pose {tr['pose']} (use one of {', '.join(POSES)})")
                if tr.get("mood") and tr["mood"] not in MOODS:
                    errs.append(f"{aw}.track: unknown mood {tr['mood']}")
                if tr.get("hold") and tr["hold"] not in PROPS:
                    errs.append(f"{aw}.track: unknown prop {tr['hold']}")
        for j, o in enumerate(sh.get("overlays", [])):
            ow = f"{w}.overlays[{j}]"
            if o.get("type") not in OVERLAYS:
                errs.append(f"{ow}: unknown type {o.get('type')} (use one of {', '.join(OVERLAYS)})")
                continue
            for key in ("at", "until", "strike", "reveal"):
                if key in o:
                    check_ref(o[key], sids, f"{ow}.{key}", errs)
            if o["type"] in ("portrait", "crowd") and o.get("who") not in who_ok:
                errs.append(f"{ow}: '{o.get('who')}' is not in cast")
            if o["type"] == "prop" and o.get("kind") not in PROPS:
                errs.append(f"{ow}: unknown prop {o.get('kind')}")
            if o["type"] in ("chip", "board", "tag") and not o.get("text"):
                errs.append(f"{ow}: needs text")
            if o["type"] == "focus" and not all(k in o for k in ("x", "y")):
                errs.append(f"{ow}: focus needs x and y")
            if o["type"] == "dim" and not all(k in o for k in ("x0", "x1", "y")):
                errs.append(f"{ow}: dim needs x0, x1 and y")
        if "title" in sh and not isinstance(sh["title"], (str, list)):
            errs.append(f"{w}: title must be text or a list of up to 2 lines")
        n_focus = sum(1 for o in sh.get("overlays", []) if o.get("type") == "focus")
        if n_focus > 1:
            errs.append(f"{w}: Style B allows one focus circle per shot (found {n_focus})")
    if seen != ids:
        missing = [s for s in ids if s not in seen]
        extra = [s for s in seen if s not in ids]
        errs.append(f"shots must cover the kept segments once, in script order (missing {missing}, extra {extra})")
    return errs


# ------------------------------------------------------------------ automatic shot list
KEYWORDS = [  # first match wins; looked up in the narration and the scene tag
    ("field", r"football|soccer|world cup|match|stadium|goal"),
    ("track", r"olympic|runner|race|sprint|athlet|track"),
    ("memorial", r"\bdied\b|death|funeral|passed away|never made peace"),
    ("split_night", r"rival|split|fell out|separate ways|lawsuit|feud"),
    ("street_night", r"\bwar\b|night|crisis|bankrupt|fire"),
    ("factory", r"factory|mill|plant|machine|production|manufactur"),
    ("workshop", r"workshop|laundry|garage|kitchen|carpent|craft|made by hand"),
    ("office", r"office|company|board|bank|shares|ceo|investor|merger|registered"),
    ("shop", r"shop|store|sold|sell|market|customer"),
    ("city", r"city|london|new york|tokyo|paris|headquarters|today"),
    ("town", r"town|village|street|born|home"),
]


def _bg_for(seg) -> str:
    text = (seg["narration"] + " " + str((seg.get("scene") or {}).get("tag", ""))).lower()
    for bg, rx in KEYWORDS:
        if re.search(rx, text):
            return bg
    return "study"


def _chip_for(sc: dict) -> str | None:
    t = sc.get("type")
    if t == "year":
        return f"{sc.get('year')} · {sc.get('tag', '')}".strip(" ·")
    if t == "fact":
        return " · ".join(str(x) for x in (sc.get("label"), sc.get("headline")) if x)
    if t == "stat":
        return " · ".join(str(x) for x in (sc.get("value"), sc.get("label")) if x)
    if t == "chapter":
        return str(sc.get("title", "")) or None
    if t == "timeline":
        return str(sc.get("title", "")) or None
    if t == "quote":
        return None
    return sc.get("tag")


def auto(script: dict) -> dict:
    keep, drop = kept_segments(script, None)
    shots, cur = [], None
    for seg in keep:
        bg = _bg_for(seg)
        is_chapter = (seg.get("scene") or {}).get("type") == "chapter"
        if cur is None or (bg != cur["bg"] and len(cur["segments"]) >= 2) or is_chapter or len(cur["segments"]) >= 4:
            cur = {"bg": bg, "segments": [], "actors": [{"who": "chap", "x": 540, "scale": 1.0, "track": []}], "overlays": []}
            shots.append(cur)
        i = len(cur["segments"])
        cur["segments"].append(seg["id"])
        pose = ["talk", "point_right", "shrug", "talk_left"][i % 4] if "?" not in seg["narration"] else "shrug"
        cur["actors"][0]["track"].append({"at": seg["id"], "pose": pose, "mood": "shock" if "?" in seg["narration"] else "calm"})
        sc = seg.get("scene") or {}
        if sc.get("type") == "cold_open" and sc.get("text"):
            cur["overlays"].append({"type": "hook", "lines": [str(sc["text"])], "at": seg["id"]})
        txt = _chip_for(sc)
        if txt:
            cur["overlays"].append({"type": "chip", "text": txt.upper()[:42], "at": seg["id"]})
    return {"version": 1, "auto": True, "drop": drop, "cast": {}, "shots": shots}
