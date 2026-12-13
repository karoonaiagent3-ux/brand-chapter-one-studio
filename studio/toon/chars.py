"""Toon characters: round white heads, single-line limbs, flat pill bodies.

Every character is drawn in code at 2x and downsampled, so it is owned by the channel.
Chap (the host) is fixed; everybody else is a preset plus overrides from toon.json "cast".
"""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

INK = (24, 22, 26, 255)
SKIN = (250, 249, 246, 255)
SPRITE_W, SPRITE_H = 440, 920
FEET_Y = 860  # sprite y of the feet line

PRESETS = {
    # the host: original design, brand-orange hoodie, round glasses, curly hair with a cowlick
    "chap": dict(body=(232, 116, 44), body2=(205, 92, 30), hair=(120, 72, 40), hairstyle="curl", glasses=True,
                 w=176, bottom=640, hood=True),
    "man_vest": dict(body=(92, 104, 64), body2=(70, 80, 48), hair=(86, 60, 42), hairstyle="side", w=164, bottom=650, apron=True),
    "man_suit": dict(body=(104, 46, 40), body2=(78, 32, 28), hair=(34, 32, 36), hairstyle="slick", w=170, bottom=655, tie=True),
    "woman_apron": dict(body=(92, 112, 140), body2=(70, 88, 112), hair=(70, 52, 40), hairstyle="slick", w=190, bottom=700,
                        apron=True, bun=True),
    "woman_dress": dict(body=(150, 60, 70), body2=(120, 44, 52), hair=(60, 40, 30), hairstyle="slick", w=184, bottom=720, bun=True),
    "runner": dict(body=(236, 236, 230), body2=(200, 200, 196), hair=(30, 28, 30), hairstyle="side", w=150, bottom=600, bib=True),
    "runner_bun": dict(body=(236, 236, 230), body2=(200, 200, 196), hair=(150, 104, 60), hairstyle="slick", w=150, bottom=600,
                       bib=True, bun=True),
    "player_light": dict(body=(240, 240, 236), body2=(200, 200, 196), hair=(110, 80, 50), hairstyle="side", w=160, bottom=610,
                         stripe=(30, 30, 34)),
    "player_dark": dict(body=(40, 40, 46), body2=(30, 30, 34), hair=(60, 44, 32), hairstyle="curl", w=160, bottom=610,
                        stripe=(220, 60, 50)),
    "boss_navy": dict(body=(40, 52, 82), body2=(30, 40, 66), hair=(90, 90, 96), hairstyle="slick", glasses=True, w=170,
                      bottom=650, tie=True),
    "boss_gray": dict(body=(70, 72, 78), body2=(50, 52, 58), hair=(60, 46, 36), hairstyle="side", w=170, bottom=650, tie=True),
    "worker": dict(body=(70, 96, 130), body2=(50, 72, 104), hair=(70, 60, 50), hairstyle="side", w=166, bottom=650, apron=True),
    "towny": dict(body=(120, 100, 80), body2=(90, 74, 60), hair=(70, 60, 50), hairstyle="side", w=160, bottom=640),
    "old_man": dict(body=(84, 84, 92), body2=(60, 60, 68), hair=(200, 200, 204), hairstyle="slick", glasses=True, w=176,
                    bottom=660, tie=True),
}
HAIRSTYLES = ("curl", "side", "slick", "bald")
EXTRAS = ("glasses", "hood", "apron", "tie", "bib", "bun", "stripe", "mustache", "beard")


def build_cast(cast_cfg: dict) -> dict:
    """{"adi": {"preset": "man_vest", "label": "Adi", "body": [r,g,b], ...}} -> resolved specs."""
    out = {"chap": dict(PRESETS["chap"], label="Chap")}
    for key, spec in (cast_cfg or {}).items():
        if key == "chap":
            continue
        base = dict(PRESETS[spec.get("preset", "towny")])
        for k, v in spec.items():
            if k == "preset":
                continue
            base[k] = tuple(v) if isinstance(v, list) else v
        out[key] = base
    return out


def tline(d, p, q, w, col=INK):
    d.line([p, q], fill=col, width=int(w))
    r = w / 2
    for (x, y) in (p, q):
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)


def _hair_poly(cx, cy, r, style, face):
    pts = []
    if style == "curl":
        n = 26
        for i in range(n + 1):
            a = math.radians(195 + i * (150 / n))
            rr = r + 12 + (10 if i % 2 else 0)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        pts += [(cx + r * 0.95, cy - 18), (cx + 60, cy - 52), (cx + 38, cy - 38), (cx + 14, cy - 66),
                (cx - 10, cy - 44), (cx - 36, cy - 70), (cx - 58, cy - 46), (cx - r * 0.97, cy - 10)]
    elif style == "side":
        for i in range(23):
            a = math.radians(190 + i * (160 / 22))
            pts.append((cx + (r + 9) * math.cos(a), cy + (r + 9) * math.sin(a)))
        pts += [(cx + r * 0.98, cy - 4), (cx + 70, cy - 40), (cx + 20, cy - 58), (cx - 40, cy - 72),
                (cx - 82, cy - 60), (cx - r * 0.99, cy + 4)]
    else:  # slick
        for i in range(23):
            a = math.radians(188 + i * (164 / 22))
            pts.append((cx + (r + 7) * math.cos(a), cy + (r + 7) * math.sin(a)))
        pts += [(cx + r * 0.99, cy + 2), (cx + 80, cy - 46), (cx + 30, cy - 62), (cx - 30, cy - 66),
                (cx - 80, cy - 52), (cx - r * 0.99, cy + 6)]
    if face < 0:
        pts = [(2 * cx - x, y) for (x, y) in pts]
    return pts


def _key(c: dict) -> tuple:
    return tuple(sorted((k, v) for k, v in c.items() if k != "label"))


def draw_char(c: dict, pose: dict) -> Image.Image:
    """pose: mouth (0/1/'o'), blink, la/ra=(a1,a2) degrees, walk phase or None, face -1..1, mood, bob, stance."""
    key = (_key(c), tuple(sorted((k, (round(v, 1) if isinstance(v, float) else v) if not isinstance(v, tuple)
                                   else tuple(round(x, 1) for x in v)) for k, v in pose.items())))
    return _draw(key)


@lru_cache(maxsize=192)
def _draw(key) -> Image.Image:
    c, pose = dict(key[0]), dict(key[1])
    S = 2
    im = Image.new("RGBA", (SPRITE_W * S, SPRITE_H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = lambda v: v * S
    cx = 220
    bob = pose.get("bob", 0)
    face = pose.get("face", 0)
    lw = 9
    hip_y = c["bottom"] - 30 + bob * 0.3
    ph = pose.get("walk")
    for side in (-1, 1):
        hx = cx + side * 34
        ang = (0 if ph is None else 22 * math.sin(ph) * side) + pose.get("stance", 4) * side
        L = FEET_Y - hip_y
        fx = hx + math.sin(math.radians(ang)) * L
        fy = hip_y + math.cos(math.radians(ang)) * L
        tline(d, (s(hx), s(hip_y)), (s(fx), s(fy)), s(lw))
        fd = face if face else side
        tline(d, (s(fx), s(fy)), (s(fx + 22 * (1 if fd > 0 else -1)), s(fy + 2)), s(lw + 3))
    top = 318 + bob
    bw = c["w"]
    d.rounded_rectangle([s(cx - bw / 2), s(top), s(cx + bw / 2), s(c["bottom"])], radius=s(bw / 2.2),
                        fill=tuple(c["body"]) + (255,), outline=INK, width=s(7))
    if c.get("hood"):
        d.rounded_rectangle([s(cx - 50), s(top + 175), s(cx + 50), s(top + 230)], radius=s(16),
                            fill=tuple(c["body2"]) + (255,), outline=INK, width=s(4))
        tline(d, (s(cx - 18), s(top + 12)), (s(cx - 22), s(top + 80)), s(4))
        tline(d, (s(cx + 18), s(top + 12)), (s(cx + 22), s(top + 80)), s(4))
    if c.get("apron"):
        d.rounded_rectangle([s(cx - 56), s(top + 70), s(cx + 56), s(c["bottom"] - 14)], radius=s(24),
                            fill=(196, 178, 140, 255), outline=INK, width=s(4))
        tline(d, (s(cx - 40), s(top + 72)), (s(cx - 52), s(top + 12)), s(4))
        tline(d, (s(cx + 40), s(top + 72)), (s(cx + 52), s(top + 12)), s(4))
    if c.get("tie"):
        d.polygon([s(cx - 26), s(top + 6), s(cx), s(top + 60), s(cx + 26), s(top + 6)], fill=(236, 232, 224, 255))
        d.polygon([s(cx - 9), s(top + 20), s(cx + 9), s(top + 20), s(cx + 12), s(top + 120), s(cx), s(top + 138),
                   s(cx - 12), s(top + 120)], fill=(30, 30, 38, 255))
    if c.get("bib"):
        d.rectangle([s(cx - 40), s(top + 90), s(cx + 40), s(top + 150)], fill=(250, 250, 245, 255), outline=INK, width=s(4))
    if c.get("stripe"):
        d.rectangle([s(cx - bw / 2 + 26), s(top + 120), s(cx + bw / 2 - 26), s(top + 150)], fill=tuple(c["stripe"]) + (255,))
    for side, key_ in ((-1, "la"), (1, "ra")):
        a1, a2 = pose.get(key_, (12, 6))
        sh = (s(cx + side * (bw / 2 - 16)), s(top + 46))
        ax = math.radians(a1)
        e = (sh[0] + side * math.sin(ax) * s(118), sh[1] + math.cos(ax) * s(118))
        bx = math.radians(a1 + a2)
        h = (e[0] + side * math.sin(bx) * s(108), e[1] + math.cos(bx) * s(108))
        tline(d, sh, e, s(lw)); tline(d, e, h, s(lw))
    hcx, hcy, r = cx, 190 + bob, 118
    d.ellipse([s(hcx - r), s(hcy - r), s(hcx + r), s(hcy + r)], fill=SKIN, outline=INK, width=s(8))
    fx = face * 26
    mood = pose.get("mood", "calm")
    ey = hcy + 6
    for side in (-1, 1):
        ex = hcx + fx + side * 40
        if pose.get("blink"):
            tline(d, (s(ex - 12), s(ey)), (s(ex + 12), s(ey)), s(5))
        else:
            ry = 20 if mood == "shock" else 17
            d.ellipse([s(ex - 10), s(ey - ry), s(ex + 10), s(ey + ry)], fill=INK)
            d.ellipse([s(ex - 4 + 3 * face), s(ey - ry + 6), s(ex + 2 + 3 * face), s(ey - ry + 12)], fill=SKIN)
        by = ey - 34
        if mood == "angry":
            tline(d, (s(ex - 18 * side), s(by + 8)), (s(ex + 16 * side), s(by - 8)), s(6))
        elif mood == "sad":
            tline(d, (s(ex - 18 * side), s(by - 6)), (s(ex + 16 * side), s(by + 6)), s(5))
        elif mood == "shock":
            tline(d, (s(ex - 16), s(by - 10)), (s(ex + 16), s(by - 12)), s(5))
        else:
            tline(d, (s(ex - 15), s(by - 2)), (s(ex + 15), s(by - 4)), s(5))
    if c.get("glasses"):
        for side in (-1, 1):
            ex = hcx + fx + side * 40
            d.ellipse([s(ex - 30), s(ey - 30), s(ex + 30), s(ey + 30)], outline=INK, width=s(5))
        tline(d, (s(hcx + fx - 10), s(ey - 4)), (s(hcx + fx + 10), s(ey - 4)), s(4))
    for side in (-1, 1):
        ex = hcx + fx + side * 64
        d.ellipse([s(ex - 14), s(ey + 34), s(ex + 14), s(ey + 46)], fill=(245, 170, 150, 120))
    my, mx = hcy + 64, hcx + fx * 1.2
    if c.get("beard"):
        d.chord([s(hcx + fx - 80), s(hcy + 10), s(hcx + fx + 80), s(hcy + r + 4)], 0, 180, fill=tuple(c["hair"]) + (255,),
                outline=INK, width=s(5))
    if c.get("mustache"):
        d.ellipse([s(mx - 34), s(my - 22), s(mx), s(my - 8)], fill=tuple(c["hair"]) + (255,), outline=INK, width=s(3))
        d.ellipse([s(mx), s(my - 22), s(mx + 34), s(my - 8)], fill=tuple(c["hair"]) + (255,), outline=INK, width=s(3))
    m = pose.get("mouth", 0)
    if m == "o":
        d.ellipse([s(mx - 11), s(my - 13), s(mx + 11), s(my + 13)], fill=INK)
    elif m:
        d.chord([s(mx - 20), s(my - 14), s(mx + 20), s(my + 18)], 0, 180, fill=INK)
        d.chord([s(mx - 10), s(my + 4), s(mx + 10), s(my + 17)], 0, 180, fill=(220, 90, 90, 255))
    elif mood in ("angry", "sad"):
        d.arc([s(mx - 16), s(my - 2), s(mx + 16), s(my + 18)], 200, 340, fill=INK, width=s(5))
    else:
        d.arc([s(mx - 18), s(my - 16), s(mx + 18), s(my + 8)], 20, 160, fill=INK, width=s(5))
    style = c.get("hairstyle", "side")
    if style != "bald":
        hp = _hair_poly(hcx, hcy, r, style, -1 if face < 0 else 1)
        hair = tuple(c["hair"]) + (255,)
        d.polygon([(s(x), s(y)) for x, y in hp], fill=hair, outline=INK, width=s(7))
        if style == "curl":
            fd_ = -1 if face < 0 else 1
            pts = [(s(hcx + fd_ * (8 + 34 * u + 10 * math.sin(u * 3))), s(hcy - r - 10 - 48 * math.sin(u * 2.2)))
                   for u in (i / 12 for i in range(13))]
            d.line(pts, fill=INK, width=s(13), joint="curve")
            d.line(pts, fill=hair, width=s(6), joint="curve")
        if c.get("bun"):
            bx = hcx - 10 * (1 if face >= 0 else -1)
            d.ellipse([s(bx - 44), s(hcy - r - 62), s(bx + 44), s(hcy - r + 20)], fill=hair, outline=INK, width=s(7))
            d.polygon([(s(x), s(y)) for x, y in hp], fill=hair)
            d.arc([s(hcx - r - 7), s(hcy - r - 7), s(hcx + r + 7), s(hcy + r + 7)], 188, 352, fill=INK, width=s(7))
        if style == "slick":
            d.arc([s(hcx - 70), s(hcy - r - 6), s(hcx + 90), s(hcy - 20)], 200, 300, fill=(80, 80, 86, 255), width=s(4))
    return im.resize((SPRITE_W, SPRITE_H), Image.LANCZOS)


def hand_pos(c: dict, pose: dict, side: int) -> tuple[float, float]:
    """Sprite coordinates of the left (-1) or right (+1) hand."""
    bob = pose.get("bob", 0)
    top = 318 + bob
    a1, a2 = pose.get("ra" if side > 0 else "la", (12, 6))
    sx, sy = 220 + side * (c["w"] / 2 - 16), top + 46
    ex = sx + side * math.sin(math.radians(a1)) * 118
    ey = sy + math.cos(math.radians(a1)) * 118
    return (ex + side * math.sin(math.radians(a1 + a2)) * 108, ey + math.cos(math.radians(a1 + a2)) * 108)


# ----------------------------------------------------------------- poses
def pose_arms(name: str, t: float, lt: float) -> dict:
    """Arm (and sometimes leg/mood) settings for a named pose. lt = seconds since the pose began."""
    g, g5 = math.sin(t * 3), math.sin(t * 5)
    hammer = max(0.0, math.sin(t * 9))
    return {
        "idle": dict(la=(14, 6), ra=(14, 6)),
        "talk": dict(la=(20, 10), ra=(130 + 15 * g, 40)),
        "talk_left": dict(la=(130 + 15 * g, 40), ra=(20, 10)),
        "wave": dict(la=(20, 10), ra=(150 + 10 * g5, 30)),
        "cheer": dict(la=(150 + 10 * g5, 30), ra=(150 - 10 * g5, 30)),
        "point_right": dict(la=(18, 8), ra=(95, 0)),
        "point_left": dict(la=(95, 0), ra=(18, 8)),
        "shrug": dict(la=(80, -30), ra=(80, -30)),
        "hold_up": dict(la=(20, 6), ra=(150, 20)),
        "hold_up_left": dict(la=(150, 20), ra=(20, 6)),
        "offer": dict(la=(18, 8), ra=(80, 0)),
        "offer_left": dict(la=(80, 0), ra=(18, 8)),
        "hammer": dict(la=(28, 30), ra=(50 + 30 * hammer, 70)),
        "work": dict(la=(40 + 10 * g5, 50), ra=(40 - 10 * g5, 50)),
        "hands_up": dict(la=(150, 30), ra=(150, 30), mood="shock", mouth="o"),
        "arms_out": dict(la=(60, 70), ra=(60, 70)),
        "think": dict(la=(14, 6), ra=(150, 120)),
        "run": dict(la=(40 + 30 * math.sin(lt * 16), 70), ra=(40 - 30 * math.sin(lt * 16), 70), walk=lt * 16),
        "walk": dict(la=(18 + 15 * math.sin(lt * 9), 8), ra=(18 - 15 * math.sin(lt * 9), 8), walk=lt * 9),
        "kick": dict(la=(40, 20), ra=(40, 20), walk=1.4 if (lt % 2.4) < 0.4 else None),
    }.get(name, dict(la=(14, 6), ra=(14, 6)))


POSES = ("idle", "talk", "talk_left", "wave", "cheer", "point_right", "point_left", "shrug", "hold_up", "hold_up_left",
         "offer", "offer_left", "hammer", "work", "hands_up", "arms_out", "think", "run", "walk", "kick")
MOODS = ("calm", "angry", "sad", "shock")
