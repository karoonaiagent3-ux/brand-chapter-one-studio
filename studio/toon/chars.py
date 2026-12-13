"""Toon characters in Style B · Ink Blueprint (bco/brand/illustration-style.md).

7 px ink outlines, white fills, #E4DFD3 second fill, ink hair and pants, no shading.
Chap (the host) is the only large orange shape. Supporting cast: small heads (r 62), dot eyes,
white shirts / grey vests / ink jackets, never a likeness of a real person.
Drawn at 2x and downsampled; sprites are SPRITE_W x SPRITE_H with the feet on FEET_Y.
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

INK = (18, 18, 18, 255)
WHITE = (255, 255, 255, 255)
GRID = (228, 223, 211, 255)
ORANGE = (255, 81, 0, 255)
BLUSH = (255, 81, 0, 90)  # orange at 35%
PAL = {"ink": INK, "white": WHITE, "grid": GRID, "paper": (246, 243, 236, 255)}
SW = 7  # outline width

SPRITE_W, SPRITE_H = 640, 920
CX = SPRITE_W // 2
FEET_Y = 860

PRESETS = {
    "chap": dict(kind="chap"),
    "man_vest": dict(shirt="white", vest=True, hairstyle="cap"),
    "man_suit": dict(shirt="white", jacket="ink", tie=True, hairstyle="side", mustache=True),
    "woman_apron": dict(shirt="grid", dress=True, apron=True, hairstyle="bun"),
    "woman_dress": dict(shirt="ink", dress=True, hairstyle="bun"),
    "runner": dict(shirt="white", bib=True, hairstyle="side"),
    "runner_bun": dict(shirt="white", bib=True, hairstyle="bun"),
    "player_light": dict(shirt="white", stripe="ink", hairstyle="side"),
    "player_dark": dict(shirt="ink", stripe="grid", hairstyle="curl"),
    "boss_navy": dict(shirt="white", jacket="ink", tie=True, glasses=True, hairstyle="slick"),
    "boss_gray": dict(shirt="white", jacket="grid", tie=True, hairstyle="side"),
    "worker": dict(shirt="grid", apron=True, hairstyle="cap"),
    "towny": dict(shirt="grid", hairstyle="side"),
    "old_man": dict(shirt="white", jacket="ink", glasses=True, hairstyle="slick", hair="white", mustache=True),
}
HAIRSTYLES = ("cap", "side", "slick", "bun", "curl", "bald")
COLOR_KEYS = ("shirt", "jacket", "stripe", "hair")
FLAG_KEYS = ("vest", "apron", "tie", "bib", "dress", "glasses", "mustache", "beard")


def _nearest(v) -> str:
    """Older toon.json files may give RGB lists: map them onto the style's palette."""
    if isinstance(v, str):
        return v if v in PAL else "white"
    r, g, b = v[:3]
    best = min(PAL, key=lambda k: sum((a - c) ** 2 for a, c in zip(PAL[k][:3], (r, g, b))))
    return "white" if best == "paper" else best


def build_cast(cast_cfg: dict) -> dict:
    out = {"chap": dict(PRESETS["chap"], label="Chap")}
    for key, spec in (cast_cfg or {}).items():
        if key == "chap":
            continue
        base = dict(PRESETS.get(spec.get("preset", "towny"), PRESETS["towny"]))
        for k, v in spec.items():
            if k == "preset":
                continue
            if k == "body":
                base["shirt"] = _nearest(v)
            elif k in COLOR_KEYS and v is not None:
                base[k] = _nearest(v)
            elif k in ("body2", "w", "bottom", "hood", "bun", "stripe_rgb"):
                if k == "bun" and v:
                    base["hairstyle"] = "bun"
                continue
            else:
                base[k] = v
        if base.get("hairstyle") not in HAIRSTYLES:
            base["hairstyle"] = "side"
        out[key] = base
    return out


# ------------------------------------------------------------------ geometry
def geo(c: dict) -> dict:
    if c.get("kind") == "chap":
        return dict(head=(0, 260), r=112, sh_dx=74, sh_y=422, l1=104, l2=96, lw=38, hand=22,
                    hip_y=650, hip_dx=34, leg_w=40, foot=(66, 34))
    return dict(head=(0, 330), r=62, sh_dx=76, sh_y=440, l1=104, l2=98, lw=30, hand=18,
                hip_y=650, hip_dx=30, leg_w=32, foot=(58, 30))


def hand_pos(c: dict, pose: dict, side: int) -> tuple[float, float]:
    g = geo(c)
    bob = pose.get("bob", 0)
    a1, a2 = pose.get("ra" if side > 0 else "la", (12, 6))
    sx, sy = CX + side * g["sh_dx"], g["sh_y"] + bob
    ex = sx + side * math.sin(math.radians(a1)) * g["l1"]
    ey = sy + math.cos(math.radians(a1)) * g["l1"]
    return (ex + side * math.sin(math.radians(a1 + a2)) * g["l2"], ey + math.cos(math.radians(a1 + a2)) * g["l2"])


# ------------------------------------------------------------------ drawing helpers (2x canvas)
S = 2


def _p(x, y):
    return (x * S, y * S)


def _stroke_path(d, pts, fill_col, width):
    """A limb: ink outline under the fill colour, round caps and joins."""
    P = [_p(*q) for q in pts]
    for col, w in ((INK, width + 2 * SW), (fill_col, width)):
        d.line(P, fill=col, width=int(w * S), joint="curve")
        r = w * S / 2
        for (x, y) in P:
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)


def _circle(d, x, y, r, fill, outline=INK, w=SW):
    d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=fill, outline=outline,
              width=int(w * S) if outline else 0)


def _poly(d, pts, fill, w=SW):
    P = [_p(*q) for q in pts]
    d.polygon(P, fill=fill)
    if w:
        d.line(P + [P[0]], fill=INK, width=int(w * S), joint="curve")
        for (x, y) in P:
            d.ellipse([x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2], fill=INK)


def _rrect(d, box, r, fill, w=SW):
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S, fill=fill, outline=INK if w else None,
                        width=int(w * S) if w else 0)


def _line(d, pts, w, col=INK):
    P = [_p(*q) for q in pts]
    d.line(P, fill=col, width=int(w * S), joint="curve")
    for (x, y) in (P[0], P[-1]):
        d.ellipse([x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2], fill=col)


def _bezier(p0, p1, p2, n=12):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in (i / n for i in range(n + 1))]


def _key(c: dict) -> tuple:
    return tuple(sorted((k, v) for k, v in c.items() if k != "label"))


def draw_char(c: dict, pose: dict) -> Image.Image:
    key = (_key(c), tuple(sorted((k, (round(v, 1) if isinstance(v, float) else v) if not isinstance(v, tuple)
                                   else tuple(round(x, 1) for x in v)) for k, v in pose.items())))
    return _draw(key)


@lru_cache(maxsize=160)
def _draw(key) -> Image.Image:
    c, pose = dict(key[0]), dict(key[1])
    im = Image.new("RGBA", (SPRITE_W * S, SPRITE_H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    g = geo(c)
    chap = c.get("kind") == "chap"
    bob = pose.get("bob", 0)
    face = pose.get("face", 0)
    mood = pose.get("mood", "calm")
    ph = pose.get("walk")
    # ---- legs + shoes
    for side in (-1, 1):
        hx = CX + side * g["hip_dx"]
        ang = (0 if ph is None else 20 * math.sin(ph) * side) + pose.get("stance", 3) * side
        L = FEET_Y - 22 - g["hip_y"]
        fx = hx + math.sin(math.radians(ang)) * L
        fy = g["hip_y"] + math.cos(math.radians(ang)) * L
        _stroke_path(d, [(hx, g["hip_y"] + bob * 0.3), (fx, fy)], INK, g["leg_w"])
        fw, fh = g["foot"]
        dirx = (1 if face > 0 else -1) if face else side
        x0 = fx - fw / 2 + dirx * 14
        _rrect(d, (x0, fy - 4, x0 + fw, fy - 4 + fh), 17, WHITE)
    sh_y = g["sh_y"] + bob
    # ---- body
    if chap:
        top = 372 + bob
        body = [(CX - 92, top + 68)] + _bezier((CX - 92, top + 68), (CX - 96, top + 8), (CX - 40, top)) + \
               _bezier((CX + 40, top), (CX + 96, top + 8), (CX + 92, top + 68)) + \
               [(CX + 98, 620)] + _bezier((CX + 98, 620), (CX + 98, 664), (CX + 54, 664)) + \
               _bezier((CX - 54, 664), (CX - 98, 664), (CX - 98, 620))
        _poly(d, body, ORANGE)
        _rrect(d, (CX - 52, 552 + bob * 0.5, CX + 52, 604 + bob * 0.5), 20, ORANGE, w=5)
        _line(d, [(CX - 18, top + 18), (CX - 22, top + 88)], 5)
        _line(d, [(CX + 18, top + 18), (CX + 22, top + 88)], 5)
        sleeve = ORANGE
    else:
        top = 408 + bob
        bottom = 760 if c.get("dress") else 664
        flare = 22 if c.get("dress") else 4
        shirt = PAL[c.get("shirt", "white")]
        torso = [(CX - 82 - flare, bottom), (CX - 80, top + 42)] + _bezier((CX - 80, top + 42), (CX - 76, top + 2), (CX - 30, top)) + \
                _bezier((CX + 30, top), (CX + 76, top + 2), (CX + 80, top + 42)) + [(CX + 82 + flare, bottom)]
        _poly(d, torso, shirt)
        if c.get("jacket"):
            _poly(d, [(CX - 82 - flare, bottom), (CX - 80, top + 42), (CX - 46, top + 4), (CX, top + 120),
                      (CX + 46, top + 4), (CX + 80, top + 42), (CX + 82 + flare, bottom)], PAL[c["jacket"]])
        if c.get("vest"):
            _poly(d, [(CX - 64, bottom), (CX - 62, top + 14), (CX, top + 96), (CX + 62, top + 14), (CX + 64, bottom)], GRID, w=5)
        if c.get("tie"):
            _poly(d, [(CX - 10, top + 20), (CX + 10, top + 20), (CX + 13, top + 108), (CX, top + 124), (CX - 13, top + 108)],
                  INK if c.get("jacket") != "ink" else WHITE, w=4)
        if c.get("stripe"):
            d.rectangle([(CX - 80) * S, (top + 120) * S, (CX + 80) * S, (top + 150) * S], fill=PAL[c["stripe"]])
            _line(d, [(CX - 80, top + 120), (CX + 80, top + 120)], 4)
            _line(d, [(CX - 80, top + 150), (CX + 80, top + 150)], 4)
        if c.get("bib"):
            _rrect(d, (CX - 38, top + 92, CX + 38, top + 150), 6, GRID, w=5)
        if c.get("apron"):
            _rrect(d, (CX - 56, top + 100, CX + 56, bottom - 10), 8, WHITE, w=5)
            _line(d, [(CX - 56, top + 104), (CX - 70, top + 60)], 4)
            _line(d, [(CX + 56, top + 104), (CX + 70, top + 60)], 4)
        _rrect(d, (CX - 18, top - 34, CX + 18, top + 6), 0, WHITE)  # neck
        if c.get("jacket"):
            sleeve = PAL[c["jacket"]]
        else:
            sleeve = PAL[c.get("shirt", "white")]
    # ---- arms (+ mitten hands)
    for side, key_ in ((-1, "la"), (1, "ra")):
        a1, a2 = pose.get(key_, (12, 6))
        sx, sy = CX + side * g["sh_dx"], sh_y
        ex = sx + side * math.sin(math.radians(a1)) * g["l1"]
        ey = sy + math.cos(math.radians(a1)) * g["l1"]
        hx = ex + side * math.sin(math.radians(a1 + a2)) * g["l2"]
        hy = ey + math.cos(math.radians(a1 + a2)) * g["l2"]
        _stroke_path(d, [(sx, sy), (ex, ey), (hx, hy)], sleeve, g["lw"])
        if pose.get("point") == side:  # one finger out along the forearm
            ang = math.atan2(hy - ey, hx - ex)
            fx, fy = hx + math.cos(ang) * g["hand"] * 1.9, hy + math.sin(ang) * g["hand"] * 1.9
            _stroke_path(d, [(hx, hy), (fx, fy)], WHITE, g["hand"] * 0.6)
        _circle(d, hx, hy, g["hand"], WHITE)
    # ---- head
    hx0, hy0 = g["head"]
    hx, hy, r = CX + hx0, hy0 + bob, g["r"]
    _circle(d, hx, hy, r, WHITE)
    fx = face * (22 if chap else 14)
    blink = pose.get("blink")
    m = pose.get("mouth", 0)
    if chap:
        ey = hy + 6
        for side in (-1, 1):
            ex = hx + fx + side * 40
            if blink:
                _line(d, [(ex - 12, ey + 4), (ex + 12, ey + 4)], 6)
            else:
                _circle(d, ex + 3 * face, ey + 3, 12 if mood == "shock" else 10, INK, outline=None)
            d.ellipse([(ex - 30) * S, (ey - 31) * S, (ex + 30) * S, (ey + 29) * S], outline=INK, width=SW * S)
        _line(d, _bezier((hx + fx - 10, ey - 2), (hx + fx, ey - 10), (hx + fx + 10, ey - 2), 6), 6)
        for side in (-1, 1):  # brows
            ex = hx + fx + side * 41
            by = ey - 44
            if mood == "angry":
                _line(d, [(ex + 21 * side, by - 8), (ex - 21 * side, by + 6)], 7)
            elif mood == "sad":
                _line(d, [(ex + 21 * side, by + 6), (ex - 21 * side, by - 8)], 7)
            elif mood == "shock":
                _line(d, [(ex - 20, by - 12), (ex + 20, by - 12)], 7)
            else:
                _line(d, [(ex + 21 * side, by + 2), (ex - 21 * side, by - 4)], 7)
        for side in (-1, 1):
            bx = hx + fx + side * 76
            d.ellipse([(bx - 16) * S, (hy + 40) * S, (bx + 16) * S, (hy + 58) * S], fill=BLUSH)
        mx, my = hx + fx * 1.1, hy + 62
        if m == "o":
            _circle(d, mx, my + 4, 12, INK, outline=None)
        elif m:
            d.chord([(mx - 24) * S, (my - 14) * S, (mx + 24) * S, (my + 22) * S], 0, 180, fill=INK)
        elif mood in ("angry", "sad"):
            _line(d, _bezier((mx - 18, my + 10), (mx, my - 4), (mx + 18, my + 10), 8), 6)
        else:
            d.chord([(mx - 22) * S, (my - 10) * S, (mx + 22) * S, (my + 14) * S], 0, 180, fill=INK)
        # hair: clustered curls + one curled tuft (mirrored with the face)
        sgn = -1 if face < 0 else 1
        curls = [(-96, -50, 34), (-70, -90, 38), (-30, -112, 40), (14, -116, 40), (56, -100, 38), (90, -64, 34),
                 (106, -28, 24), (-108, -18, 24)]
        for cx_, cy_, cr in curls:
            _circle(d, hx + sgn * cx_, hy + cy_, cr + SW / 2, INK, outline=None)
        _poly(d, [(hx - sgn * 60, hy - 68), (hx + sgn * 70, hy - 68), (hx + sgn * 70, hy - 92), (hx - sgn * 60, hy - 92)], INK, w=0)
        _line(d, _bezier((hx + sgn * 10, hy - 148), (hx + sgn * 22, hy - 200), (hx + sgn * 52, hy - 206), 10), 12)
    else:
        ey = hy + 14
        for side in (-1, 1):
            ex = hx + fx + side * 20
            if blink:
                _line(d, [(ex - 7, ey), (ex + 7, ey)], 5)
            else:
                _circle(d, ex, ey, 8 if mood == "shock" else 6, INK, outline=None)
            by = ey - 20
            if mood == "angry":
                _line(d, [(ex + 11 * side, by - 6), (ex - 11 * side, by + 4)], 5)
            elif mood == "sad":
                _line(d, [(ex + 11 * side, by + 4), (ex - 11 * side, by - 6)], 5)
            elif mood == "shock":
                _line(d, [(ex - 10, by - 8), (ex + 10, by - 8)], 5)
        if c.get("glasses"):
            for side in (-1, 1):
                ex = hx + fx + side * 20
                d.ellipse([(ex - 15) * S, (ey - 15) * S, (ex + 15) * S, (ey + 15) * S], outline=INK, width=5 * S)
        mx, my = hx + fx, hy + 38
        hair = PAL[c.get("hair", "ink")]
        if c.get("beard"):
            d.chord([(hx + fx - 48) * S, (hy + 10) * S, (hx + fx + 48) * S, (hy + r + 6) * S], 0, 180, fill=hair,
                    outline=INK, width=4 * S)
        if c.get("mustache"):
            _poly(d, [(mx - 22, my - 6), (mx, my - 14), (mx + 22, my - 6), (mx, my)], hair, w=3 if hair == WHITE else 0)
            if m:
                _circle(d, mx, my + 10, 6, INK, outline=None)
        elif m:
            _circle(d, mx, my + 2, 7 if m == "o" else 6, INK, outline=None)
        elif mood in ("angry", "sad"):
            _line(d, _bezier((mx - 11, my + 6), (mx, my - 2), (mx + 11, my + 6), 6), 5)
        else:
            _line(d, _bezier((mx - 11, my), (mx, my + 6), (mx + 11, my), 6), 5)
        style = c.get("hairstyle", "side")
        sgn = -1 if face < 0 else 1
        hw = 3 if hair == WHITE else SW
        if style == "cap":
            _poly(d, [(hx - 66, hy - 12)] + _bezier((hx - 66, hy - 12), (hx - 60, hy - 76), (hx, hy - 78)) +
                  _bezier((hx, hy - 78), (hx + 62, hy - 76), (hx + 66, hy - 12)), INK)
            _poly(d, [(hx + sgn * -10, hy - 20)] + _bezier((hx + sgn * -10, hy - 20), (hx + sgn * 50, hy - 30), (hx + sgn * 92, hy - 10)) +
                  [(hx + sgn * 60, hy + 2), (hx + sgn * -10, hy - 6)], INK)
        elif style in ("side", "bun", "slick"):
            if style == "bun":
                _circle(d, hx - sgn * 8, hy - 76, 30, hair, w=hw)
            pts = [(hx - 64, hy + 2)] + _bezier((hx - 64, hy + 2), (hx - 70, hy - 68), (hx - 6, hy - 70)) + \
                  _bezier((hx - 6, hy - 70), (hx + 60, hy - 72), (hx + 64, hy + 2))
            if style == "slick":
                pts += _bezier((hx + 64, hy + 2), (hx + 30, hy - 38), (hx - 20, hy - 34))
            else:
                pts += _bezier((hx + 64, hy + 2), (hx + 40, hy - 36), (hx - 20, hy - 30)) + \
                       _bezier((hx - 20, hy - 30), (hx - 50, hy - 26), (hx - 64, hy + 2))
            if sgn < 0:
                pts = [(2 * hx - x, y) for x, y in pts]
            _poly(d, pts, hair, w=hw)
        elif style == "curl":
            for cx_, cy_, cr in [(-50, -30, 22), (-34, -56, 24), (-6, -66, 26), (24, -62, 24), (48, -40, 22)]:
                _circle(d, hx + sgn * cx_, hy + cy_, cr + SW / 2, INK, outline=None)
    return im.resize((SPRITE_W, SPRITE_H), Image.LANCZOS)


# ----------------------------------------------------------------- poses
def pose_arms(name: str, t: float, lt: float) -> dict:
    """Arm (and sometimes leg/mood) settings for a named pose. lt = seconds since the pose began."""
    g, g5 = math.sin(t * 3), math.sin(t * 5)
    hammer = max(0.0, math.sin(t * 9))
    return {
        "idle": dict(la=(12, 6), ra=(12, 6)),
        "talk": dict(la=(16, 10), ra=(120 + 15 * g, 40)),
        "talk_left": dict(la=(120 + 15 * g, 40), ra=(16, 10)),
        "wave": dict(la=(16, 10), ra=(150 + 10 * g5, 25)),
        "cheer": dict(la=(150 + 10 * g5, 25), ra=(150 - 10 * g5, 25)),
        "point_right": dict(la=(16, 8), ra=(100, -12), point=1),
        "point_left": dict(la=(100, -12), ra=(16, 8), point=-1),
        "shrug": dict(la=(70, -40), ra=(70, -40)),
        "hold_up": dict(la=(16, 6), ra=(150, 20)),
        "hold_up_left": dict(la=(150, 20), ra=(16, 6)),
        "offer": dict(la=(16, 8), ra=(80, 0)),
        "offer_left": dict(la=(80, 0), ra=(16, 8)),
        "hammer": dict(la=(28, 40), ra=(50 + 30 * hammer, 70)),
        "work": dict(la=(40 + 10 * g5, 50), ra=(40 - 10 * g5, 50)),
        "hands_up": dict(la=(150, 30), ra=(150, 30), mood="shock", mouth="o"),
        "arms_out": dict(la=(60, 70), ra=(60, 70)),
        "think": dict(la=(12, 6), ra=(150, 125)),
        "run": dict(la=(40 + 30 * math.sin(lt * 16), 70), ra=(40 - 30 * math.sin(lt * 16), 70), walk=lt * 16),
        "walk": dict(la=(16 + 15 * math.sin(lt * 9), 8), ra=(16 - 15 * math.sin(lt * 9), 8), walk=lt * 9),
        "kick": dict(la=(40, 20), ra=(40, 20), walk=1.4 if (lt % 2.4) < 0.4 else None),
    }.get(name, dict(la=(12, 6), ra=(12, 6)))


POSES = ("idle", "talk", "talk_left", "wave", "cheer", "point_right", "point_left", "shrug", "hold_up", "hold_up_left",
         "offer", "offer_left", "hammer", "work", "hands_up", "arms_out", "think", "run", "walk", "kick")
MOODS = ("calm", "angry", "sad", "shock")
