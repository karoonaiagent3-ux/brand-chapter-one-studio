"""On-screen layers for the toon Shorts in Style B · Ink Blueprint.

Header: orange label line (IBM Plex Sans Thai Medium 34, letter-spaced, uppercase) + ink headline
(Kanit Bold 84, max 2 lines) in the top 20%, logo top-right. Subtitles sit in a #121212 bar at 82%
near the bottom. Signboards are white with a 7 px ink outline; tags and dimension marks are thin
blueprint annotations; one dashed orange focus circle may point at the detail that matters.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from ..design import FONTS, ROOT
from .chars import INK, WHITE, GRID, FEET_Y, SPRITE_W, draw_char
from .backgrounds import W, H, PAPER, FLOOR_Y

ORANGE = (255, 81, 0, 255)
MUTED = (138, 132, 122, 255)
SUB_FILL = (18, 18, 18, 209)  # brand.json subtitles: #121212 at 0.82
LABEL_X, LABEL_Y = 80, 150
HEAD_SIZE, HEAD_LH, HEAD_W = 84, 98, 800


@lru_cache(maxsize=32)
def F(name: str, size: int):
    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


_M = ImageDraw.Draw(Image.new("RGB", (4, 4)))


def text_w(txt: str, f) -> float:
    return _M.textlength(txt, font=f)


def _a(col, k):
    return col[:3] + (int(col[3] * max(0.0, min(1.0, k))),)


def spaced(d, xy, text, f, fill, spacing=3, anchor="ls"):
    """Letter-spaced text (PIL has no tracking). anchor: ls (left) or ms (centre) on the baseline."""
    widths = [text_w(ch, f) for ch in text]
    total = sum(widths) + spacing * max(0, len(text) - 1)
    x, y = xy
    if anchor[0] == "m":
        x -= total / 2
    for ch, cw in zip(text, widths):
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += cw + spacing
    return total


def spaced_w(text, f, spacing=3):
    return sum(text_w(ch, f) for ch in text) + spacing * max(0, len(text) - 1)


def wrap(text: str, f, width: float, max_lines=2) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        nxt = (cur + " " + w_).strip()
        if cur and text_w(nxt, f) > width:
            lines.append(cur)
            cur = w_
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines[:max_lines]


# ------------------------------------------------------------------ characters
def place(fr, spec, pose, x, y_feet, scale, tint=None, shadow=False):
    sp = draw_char(spec, pose)
    sp = sp.resize((max(1, int(sp.width * scale)), max(1, int(sp.height * scale))), Image.BILINEAR)
    fr.alpha_composite(sp, (int(x - sp.width / 2), int(y_feet - FEET_Y * scale)))


def peek(fr, spec, pose, x, k, tint=None, size=(330, 420)):
    """Upper body rising from behind the subtitle area (k: 0 hidden .. 1 fully up)."""
    if k <= 0:
        return
    sp = draw_char(spec, pose).crop((0, 0, SPRITE_W, 560)).resize(size)
    fr.alpha_composite(sp, (int(x - size[0] / 2), int(FLOOR_Y + 40 - size[1] * k)))


# ------------------------------------------------------------------ header
@lru_cache(maxsize=1)
def _logo() -> Image.Image:
    lg = Image.open(ROOT / "brand" / "logo.png").convert("RGBA")
    return lg.resize((130, int(130 * lg.height / lg.width)), Image.LANCZOS)


def logo(fr):
    fr.alpha_composite(_logo(), (W - 60 - 130, 56))


def label_lines(fr, text, k):
    """Orange label line(s); returns the y where the headline starts."""
    if not text or k <= 0:
        return LABEL_Y + 30
    d = ImageDraw.Draw(fr)
    lines = [l.strip().upper() for l in text.split("|")]
    size = 34
    while size > 24 and max(spaced_w(l, F("IBMPlexSansThai-Medium", size)) for l in lines) > W - LABEL_X - 220:
        size -= 2
    f = F("IBMPlexSansThai-Medium", size)
    y = LABEL_Y
    for i, l in enumerate(lines):
        spaced(d, (LABEL_X + (1 - k) * -20, y + i * (size + 12)), l, f, _a(ORANGE, k))
    return y + (len(lines) - 1) * (size + 12) + 30


def headline(fr, text_or_lines, k, y_top):
    if not text_or_lines or k <= 0:
        return
    f = F("Kanit-Bold", HEAD_SIZE)
    lines = text_or_lines if isinstance(text_or_lines, list) else wrap(text_or_lines, f, HEAD_W)
    d = ImageDraw.Draw(fr)
    for i, l in enumerate(lines[:2]):
        d.text((LABEL_X, y_top + HEAD_SIZE * 0.92 + i * HEAD_LH + (1 - k) * 18), l, font=f, fill=_a(INK, k), anchor="ls")


def header(fr, label, k_label=1.0, title=None, k_title=1.0):
    logo(fr)
    y = label_lines(fr, label, k_label)
    headline(fr, title, k_title, y)


# ------------------------------------------------------------------ subtitles
def sub_bar(fr, lines, y_mid=1740):
    f = F("IBMPlexSansThai-Medium", 50)
    lh = 72
    y0 = y_mid - (len(lines) - 1) * lh / 2
    widest = max(text_w(l, f) for l in lines)
    lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([W / 2 - widest / 2 - 38, y0 - 46, W / 2 + widest / 2 + 38, y0 + (len(lines) - 1) * lh + 48],
                         radius=12, fill=SUB_FILL)
    for i, l in enumerate(lines):
        ld.text((W / 2, y0 + i * lh), l, font=f, fill=WHITE, anchor="mm")
    fr.alpha_composite(lay)


# ------------------------------------------------------------------ blueprint marks
def crosshair(d, x, y, k=1.0, size=28):
    h = size / 2
    d.line([(x - h, y), (x + h, y)], fill=_a(INK, k), width=3)
    d.line([(x, y - h), (x, y + h)], fill=_a(INK, k), width=3)


CROSS_SPOTS = [(96, 560), (984, 620), (120, 1240), (980, 1330), (420, 900), (700, 1080), (260, 1420), (900, 920),
               (560, 600), (140, 880)]


def auto_crosshairs(fr, seed: int, n: int = 3):
    r = random.Random(seed)
    d = ImageDraw.Draw(fr)
    for x, y in r.sample(CROSS_SPOTS, n):
        crosshair(d, x, y)


def dim(fr, x0, x1, y, text, k):
    """Dimension line with end ticks and an uppercase label under it."""
    if k <= 0:
        return
    d = ImageDraw.Draw(fr)
    xm = (x0 + x1) / 2
    hx = (x1 - x0) / 2 * k
    d.line([(xm - hx, y), (xm + hx, y)], fill=INK, width=3)
    for xx in (xm - hx, xm + hx):
        d.line([(xx, y - 16), (xx, y + 16)], fill=INK, width=3)
    if text:
        spaced(d, (xm, y + 46), text.upper(), F("IBMPlexSansThai-Medium", 26), _a(INK, k), spacing=1, anchor="ms")


def focus(fr, x, y, r, k):
    """Dashed orange focus circle (3 px, dash 14 / gap 12), drawn on clockwise."""
    if k <= 0:
        return
    d = ImageDraw.Draw(fr)
    circ = 2 * math.pi * r
    step = 360 * 26 / circ
    dash = 360 * 14 / circ
    a = -90.0
    while a < -90 + 360 * k:
        d.arc([x - r, y - r, x + r, y + r], a, min(a + dash, -90 + 360 * k), fill=ORANGE, width=3)
        a += step


def tag(fr, text, x, y, k):
    """Blueprint name label: uppercase text over a short rule, with a leader line down to (x, y)."""
    if k <= 0:
        return
    d = ImageDraw.Draw(fr)
    f = F("IBMPlexSansThai-Medium", 30)
    t = text.upper()
    tw = spaced_w(t, f, 2)
    ty = y - 64
    lab = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lab)
    ld.rounded_rectangle([x - tw / 2 - 14, ty - 34, x + tw / 2 + 14, ty + 12], radius=6, fill=PAPER)
    spaced(ld, (x, ty), t, f, INK, spacing=2, anchor="ms")
    ld.line([(x - tw / 2 - 8, ty + 12), (x + tw / 2 + 8, ty + 12)], fill=INK, width=3)
    ld.line([(x, ty + 12), (x, y - 6)], fill=INK, width=3)
    ld.ellipse([x - 6, y - 12, x + 6, y], fill=INK)
    lab.putalpha(lab.getchannel("A").point(lambda v: int(v * k)))
    fr.alpha_composite(lab)


# ------------------------------------------------------------------ signboards
def board(fr, cx, cy, text, k, new=None, k_strike=0.0, k_new=0.0, sub=None, scale=1.0, color=None):
    if k <= 0:
        return
    fs = F("Kanit-Bold", 64)
    w_ = int(max(420, text_w(text, fs) + 90, text_w(new or "", fs) + 90, text_w(sub or "", F("IBMPlexSansThai-Medium", 34)) + 70))
    h_ = 250 if (new or sub) else 140
    S2 = 2
    sg = Image.new("RGBA", (w_ * S2, h_ * S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(sg)
    d.rounded_rectangle([5 * S2, 5 * S2, (w_ - 5) * S2, (h_ - 5) * S2], radius=14 * S2, fill=WHITE, outline=INK, width=7 * S2)
    fs2 = F("Kanit-Bold", 64 * S2)
    d.text((w_ / 2 * S2, 72 * S2), text, font=fs2, fill=INK, anchor="mm")
    if new or sub:
        d.line([(30 * S2, 136 * S2), ((w_ - 30) * S2, 136 * S2)], fill=GRID, width=3 * S2)
    if k_strike > 0:
        tw = text_w(text, fs)
        x0 = w_ / 2 - tw / 2 - 12
        d.line([(x0 * S2, 76 * S2), ((x0 + (tw + 24) * k_strike) * S2, 70 * S2)], fill=ORANGE, width=8 * S2)
    if new and k_new > 0:
        d.text((w_ / 2 * S2, 192 * S2), new, font=fs2, fill=_a(INK, k_new), anchor="mm")
    if sub:
        d.text((w_ / 2 * S2, 192 * S2), sub, font=F("IBMPlexSansThai-Medium", 34 * S2), fill=MUTED, anchor="mm")
    sc = (0.7 + 0.3 * k) * scale
    sg = sg.resize((int(w_ * sc), int(h_ * sc)), Image.LANCZOS)
    if k < 1:
        sg.putalpha(sg.getchannel("A").point(lambda v: int(v * k)))
    fr.alpha_composite(sg, (int(cx - sg.width / 2), int(cy - sg.height / 2)))


# ------------------------------------------------------------------ props (line art)
def _prop_canvas(w, h):
    im = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _paste(fr, im, x, y):
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
    fr.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))


def shoe(fr, x, y, s=1.0, spikes=True, fill=WHITE):
    w, h = int(210 * s) + 8, int(124 * s) + 8
    im, d = _prop_canvas(w, h)
    k = 2 * s
    o = 8
    pts = [(o + 10 * k, o + 72 * k), (o + 28 * k, o + 18 * k), (o + 92 * k, o + 8 * k), (o + 112 * k, o + 40 * k),
           (o + 186 * k, o + 60 * k), (o + 192 * k, o + 84 * k), (o + 10 * k, o + 86 * k)]
    d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=INK, width=max(4, int(6 * k)), joint="curve")
    d.rectangle([o + 10 * k, o + 84 * k, o + 192 * k, o + 96 * k], fill=INK)
    for i in range(3):
        d.ellipse([o + (52 + i * 16) * k, o + (30 + i * 6) * k, o + (60 + i * 16) * k, o + (38 + i * 6) * k], fill=INK)
    if spikes:
        for i in range(5):
            xx = o + (30 + i * 34) * k
            d.polygon([(xx, o + 96 * k), (xx + 10 * k, o + 96 * k), (xx + 5 * k, o + 110 * k)], fill=INK)
    _paste(fr, im, x, y)


def ball(fr, x, y, r=34):
    d = ImageDraw.Draw(fr)
    d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE, outline=INK, width=5)
    d.regular_polygon((x, y, r * 0.38), 5, fill=INK)


def box(fr, x, y, s=1.0, label=None):
    d = ImageDraw.Draw(fr)
    w_, h_ = 150 * s, 110 * s
    d.rectangle([x - w_ / 2, y - h_ / 2, x + w_ / 2, y + h_ / 2], fill=GRID, outline=INK, width=6)
    d.line([(x - w_ / 2, y - h_ / 2 + 22 * s), (x + w_ / 2, y - h_ / 2 + 22 * s)], fill=INK, width=4)
    if label:
        d.text((x, y + 10 * s), label, font=F("Kanit-Bold", int(34 * s)), fill=INK, anchor="mm")


def coin(fr, x, y, s=1.0):
    d = ImageDraw.Draw(fr)
    r = 40 * s
    d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE, outline=INK, width=6)
    d.ellipse([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6], outline=INK, width=3)


def paper(fr, x, y, s=1.0, label=None):
    d = ImageDraw.Draw(fr)
    w_, h_ = 120 * s, 160 * s
    pts = [(x - w_ / 2, y - h_ / 2), (x + w_ / 2 - 26 * s, y - h_ / 2), (x + w_ / 2, y - h_ / 2 + 26 * s),
           (x + w_ / 2, y + h_ / 2), (x - w_ / 2, y + h_ / 2)]
    d.polygon(pts, fill=WHITE)
    d.line(pts + [pts[0]], fill=INK, width=6, joint="curve")
    for i in range(4):
        yy = y - h_ / 2 + (50 + i * 26) * s
        d.line([(x - w_ / 2 + 16 * s, yy), (x + w_ / 2 - 16 * s, yy)], fill=GRID, width=4)
    if label:
        d.text((x, y - h_ / 2 + 28 * s), label, font=F("Kanit-Bold", int(26 * s)), fill=INK, anchor="mm")


def lightbulb(fr, x, y, s=1.0):
    d = ImageDraw.Draw(fr)
    r = 46 * s
    d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE, outline=INK, width=6)
    d.rectangle([x - 20 * s, y + r - 6, x + 20 * s, y + r + 26 * s], fill=GRID, outline=INK, width=5)
    for a in range(-60, 61, 40):  # rays
        ra = math.radians(a - 90)
        d.line([(x + math.cos(ra) * (r + 14), y + math.sin(ra) * (r + 14)),
                (x + math.cos(ra) * (r + 34), y + math.sin(ra) * (r + 34))], fill=INK, width=4)


PROPS = {"shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=False),
         "spike_shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=True),
         "white_shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=False),
         "ball": lambda fr, x, y, s: ball(fr, x, y, 34 * s),
         "box": lambda fr, x, y, s: box(fr, x, y, s),
         "coin": lambda fr, x, y, s: coin(fr, x, y, s),
         "paper": lambda fr, x, y, s: paper(fr, x, y, s),
         "lightbulb": lambda fr, x, y, s: lightbulb(fr, x, y, s)}


def marks(fr, text, points, t, t0):
    d = ImageDraw.Draw(fr)
    for i, (qx, qy) in enumerate(points):
        kq = ease((t - t0 - 0.5 * i) / 0.3)
        if kq > 0:
            d.text((qx, qy - 16 * math.sin(t * 3 + i)), text, font=F("Kanit-Bold", int(110 * kq) + 1),
                   fill=INK, anchor="mm")


def portrait(fr, spec, x, y, caption=None):
    sp = draw_char(spec, dict(mood="calm")).crop((150, 200, 490, 560)).resize((228, 242), Image.LANCZOS)
    d = ImageDraw.Draw(fr)
    d.rounded_rectangle([x - 150, y - 165, x + 150, y + 165], radius=8, fill=WHITE, outline=INK, width=7)
    d.rectangle([x - 124, y - 139, x + 124, y + 139], fill=GRID, outline=INK, width=3)
    fr.alpha_composite(sp, (int(x - 114), int(y - 103)))
    if caption:
        spaced(d, (x, y + 222), caption.upper(), F("IBMPlexSansThai-Medium", 30), INK, spacing=2, anchor="ms")


def crack(fr, x, y0, seed=4):
    """A split in the floor: from y0 down to just above the subtitle area."""
    d = ImageDraw.Draw(fr)
    pts, y, r_ = [(x, y0)], y0, random.Random(seed)
    while y < max(y0 + 60, FLOOR_Y + 140):
        y += 60
        pts.append((x + r_.randint(-26, 26), y))
    d.line(pts, fill=INK, width=9, joint="curve")
