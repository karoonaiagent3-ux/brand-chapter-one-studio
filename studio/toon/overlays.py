"""On-screen layers for the toon Shorts: header, subtitle bar, chips, signboards, name tags, props."""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..design import FONTS
from .chars import INK, FEET_Y, SPRITE_W, draw_char
from .backgrounds import W, H

ORANGE = (240, 106, 40)


@lru_cache(maxsize=32)
def F(name: str, size: int):
    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


_M = ImageDraw.Draw(Image.new("RGB", (4, 4)))


def text_w(txt: str, f) -> float:
    return _M.textlength(txt, font=f)


def tinted(sprite: Image.Image, tint) -> Image.Image:
    if tuple(tint) == (1, 1, 1):
        return sprite
    r, g, b, a = sprite.split()
    r = r.point(lambda v: int(v * tint[0])); g = g.point(lambda v: int(v * tint[1])); b = b.point(lambda v: int(v * tint[2]))
    return Image.merge("RGBA", (r, g, b, a))


def place(fr, spec, pose, x, y_feet, scale, tint, shadow=True):
    sp = draw_char(spec, pose)
    sp = tinted(sp.resize((int(sp.width * scale), int(sp.height * scale)), Image.BILINEAR), tint)
    if shadow:
        sw = 170 * scale
        sh = Image.new("RGBA", (int(sw * 2 + 60), int(44 * scale + 60)), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([30, 30, 30 + sw * 2, 30 + 44 * scale], fill=(0, 0, 0, 110))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        fr.alpha_composite(sh, (int(x - sw - 30), int(y_feet - 22 * scale - 30)))
    fr.alpha_composite(sp, (int(x - sp.width / 2), int(y_feet - FEET_Y * scale)))


def peek(fr, spec, pose, x, k, tint, size=(330, 420)):
    """Upper body rising from the bottom edge (k: 0 hidden .. 1 fully up)."""
    if k <= 0:
        return
    sp = tinted(draw_char(spec, pose).crop((0, 0, SPRITE_W, 560)).resize(size), tint)
    fr.alpha_composite(sp, (int(x - size[0] / 2), int(H - size[1] * k - 330)))


def header(fr, label):
    g = Image.new("RGBA", (W, 220), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    for y in range(220):
        gd.line([(0, y), (W, y)], fill=(0, 0, 0, int(150 * (1 - y / 220))))
    fr.alpha_composite(g)
    d = ImageDraw.Draw(fr)
    d.rectangle([60, 104, 72, 140], fill=ORANGE)
    d.text((88, 122), label, font=F("Kanit-SemiBold", 30), fill=(245, 240, 230), anchor="lm")


def sub_bar(fr, lines, y_mid=1600):
    f = F("IBMPlexSansThai-Medium", 52)
    lh = 76
    y0 = y_mid - (len(lines) - 1) * lh / 2
    widest = max(text_w(l, f) for l in lines)
    lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([W / 2 - widest / 2 - 40, y0 - 46, W / 2 + widest / 2 + 40, y0 + (len(lines) - 1) * lh + 50],
                         radius=14, fill=(12, 12, 14, 190))
    for i, l in enumerate(lines):
        ld.text((W / 2, y0 + i * lh), l, font=f, fill=(255, 255, 255, 255), anchor="mm")
    fr.alpha_composite(lay)


def chip(fr, text, k, y=228):
    if k <= 0:
        return
    f = F("Kanit-SemiBold", 40)
    lines = text.split("|")
    w_ = max(text_w(l, f) for l in lines) + 56
    h_ = 62 * len(lines) + 12
    lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    x0, yy = W / 2 - w_ / 2, y + (1 - k) * 20
    ld.rounded_rectangle([x0, yy, x0 + w_, yy + h_], radius=16, fill=ORANGE + (int(235 * k),))
    for i, l in enumerate(lines):
        ld.text((W / 2, yy + 38 + i * 62), l, font=f, fill=(255, 255, 255, int(255 * k)), anchor="mm")
    fr.alpha_composite(lay)


def tag(fr, text, x, y, k):
    if k <= 0:
        return
    f = F("Kanit-SemiBold", 34)
    lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    w_ = text_w(text, f) + 36
    ld.rounded_rectangle([x - w_ / 2, y - 30, x + w_ / 2, y + 30], radius=30, fill=(16, 16, 18, int(210 * k)))
    ld.polygon([(x - 12, y + 28), (x + 12, y + 28), (x, y + 44)], fill=(16, 16, 18, int(210 * k)))
    ld.text((x, y), text, font=f, fill=(255, 255, 255, int(255 * k)), anchor="mm")
    fr.alpha_composite(lay)


COLORS = {"warm": (255, 180, 90), "cool": (150, 200, 255), "white": (240, 232, 214), "orange": ORANGE}


def board(fr, cx, cy, text, k, new=None, k_strike=0.0, k_new=0.0, sub=None, scale=1.0, color="warm"):
    if k <= 0:
        return
    fs = F("Kanit-Bold", 64)
    w_ = int(max(460, text_w(text, fs) + 90, text_w(new or "", fs) + 90))
    h_ = 250 if (new or sub) else 140
    sg = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d = ImageDraw.Draw(sg)
    d.rounded_rectangle([6, 6, w_ - 6, h_ - 6], radius=18, fill=(84, 58, 38, 255), outline=INK, width=7)
    for i in range(h_ // 50):
        d.line([(16, 50 + i * 50), (w_ - 16, 54 + i * 50)], fill=(70, 48, 32), width=3)
    d.text((w_ / 2, 70), text, font=fs, fill=(230, 220, 196), anchor="mm")
    if k_strike > 0:
        tw = text_w(text, fs)
        d.line([(w_ / 2 - tw / 2 - 10, 72), (w_ / 2 - tw / 2 - 10 + (tw + 20) * k_strike, 68)], fill=(230, 60, 50), width=9)
    if new and k_new > 0:
        d.text((w_ / 2, 180), new, font=fs, fill=COLORS.get(color, COLORS["warm"]) + (int(255 * k_new),), anchor="mm")
    if sub:
        d.text((w_ / 2, 180), sub, font=F("Kanit-SemiBold", 40), fill=(240, 200, 150, 255), anchor="mm")
    sc = (0.6 + 0.4 * k) * scale
    sg = sg.resize((int(w_ * sc), int(h_ * sc)), Image.BILINEAR)
    fr.alpha_composite(sg, (int(cx - sg.width / 2), int(cy - sg.height / 2)))


def hook(fr, lines, k, y=330):
    if k <= 0:
        return
    f = F("Kanit-Bold", 84)
    d = ImageDraw.Draw(fr)
    for i, txt in enumerate(lines):
        yy = y + i * 108 + (1 - k) * 30
        col = (255, 255, 255) if i % 2 == 0 else (255, 150, 70)
        d.text((W / 2 + 4, yy + 5), txt, font=f, fill=(0, 0, 0, int(150 * k)), anchor="mm")
        d.text((W / 2, yy), txt, font=f, fill=col + (int(255 * k),), anchor="mm")


def shoe(fr, x, y, s=1.0, spikes=True, col=(70, 50, 36)):
    lay = Image.new("RGBA", (int(200 * s) + 4, int(110 * s) + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    S = lambda v: v * s
    pts = [(S(10), S(70)), (S(30), S(20)), (S(90), S(10)), (S(110), S(40)), (S(185), S(60)), (S(190), S(82)), (S(10), S(84))]
    d.polygon(pts, fill=col + (255,))
    d.line(pts + [pts[0]], fill=INK, width=max(2, int(S(6))))
    d.rectangle([S(10), S(80), S(190), S(92)], fill=(30, 26, 22, 255))
    if spikes:
        for i in range(5):
            xx = S(30 + i * 34)
            d.polygon([(xx, S(92)), (xx + S(10), S(92)), (xx + S(5), S(106))], fill=(180, 180, 186, 255))
    fr.alpha_composite(lay, (int(x - lay.width / 2), int(y - lay.height / 2)))


def ball(fr, x, y, r=34):
    d = ImageDraw.Draw(fr)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(250, 250, 246), outline=INK, width=5)
    d.regular_polygon((x, y, r * 0.38), 5, fill=INK)


def box(fr, x, y, s=1.0, col=(200, 160, 100), label=None):
    d = ImageDraw.Draw(fr)
    w_, h_ = 150 * s, 110 * s
    d.rectangle([x - w_ / 2, y - h_ / 2, x + w_ / 2, y + h_ / 2], fill=col, outline=INK, width=5)
    d.line([(x - w_ / 2, y - h_ / 2 + 22 * s), (x + w_ / 2, y - h_ / 2 + 22 * s)], fill=INK, width=4)
    if label:
        d.text((x, y + 10 * s), label, font=F("Kanit-Bold", int(34 * s)), fill=INK, anchor="mm")


def coin(fr, x, y, s=1.0):
    d = ImageDraw.Draw(fr)
    r = 40 * s
    d.ellipse([x - r, y - r, x + r, y + r], fill=(236, 190, 70), outline=INK, width=5)
    d.ellipse([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6], outline=(180, 130, 40), width=4)


def paper(fr, x, y, s=1.0, label=None):
    d = ImageDraw.Draw(fr)
    w_, h_ = 120 * s, 160 * s
    d.polygon([(x - w_ / 2, y - h_ / 2), (x + w_ / 2 - 26 * s, y - h_ / 2), (x + w_ / 2, y - h_ / 2 + 26 * s),
               (x + w_ / 2, y + h_ / 2), (x - w_ / 2, y + h_ / 2)], fill=(246, 240, 226), outline=INK)
    for i in range(4):
        d.line([(x - w_ / 2 + 16 * s, y - h_ / 2 + (50 + i * 26) * s), (x + w_ / 2 - 16 * s, y - h_ / 2 + (50 + i * 26) * s)],
               fill=(150, 140, 130), width=3)
    if label:
        d.text((x, y - h_ / 2 + 28 * s), label, font=F("Kanit-Bold", int(26 * s)), fill=INK, anchor="mm")


def lightbulb(fr, x, y, s=1.0):
    d = ImageDraw.Draw(fr)
    r = 46 * s
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 230, 120), outline=INK, width=5)
    d.rectangle([x - 20 * s, y + r - 6, x + 20 * s, y + r + 26 * s], fill=(160, 160, 166), outline=INK, width=4)


PROPS = {"shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=False),
         "spike_shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=True),
         "white_shoe": lambda fr, x, y, s: shoe(fr, x, y, s, spikes=False, col=(236, 232, 224)),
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
            d.text((qx, qy - 20 * math.sin(t * 3 + i)), text, font=F("Kanit-Bold", int(110 * kq) + 1),
                   fill=(255, 210, 120), anchor="mm")


def portrait(fr, spec, x, y, caption=None):
    sp = draw_char(spec, dict(mood="calm")).crop((60, 40, 380, 400)).convert("LA").convert("RGBA").resize((240, 270))
    d = ImageDraw.Draw(fr)
    d.rectangle([x - 150, y - 165, x + 150, y + 165], fill=(70, 48, 30), outline=INK, width=8)
    d.rectangle([x - 128, y - 143, x + 128, y + 143], fill=(200, 190, 170))
    fr.alpha_composite(sp, (int(x - 120), int(y - 135)))
    if caption:
        d.text((x, y + 210), caption, font=F("Kanit-SemiBold", 34), fill=(230, 220, 200), anchor="mm")


def crack(fr, x, y0, seed=4):
    import random
    d = ImageDraw.Draw(fr)
    pts, y, r_ = [(x, y0)], y0, random.Random(seed)
    while y < H:
        y += 60
        pts.append((x + r_.randint(-26, 26), y))
    d.line(pts, fill=(30, 24, 20), width=16)
