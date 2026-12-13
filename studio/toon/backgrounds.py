"""Moody painted backgrounds for the toon Shorts, all drawn in code (rights-clean).

Each background is built once per render at 1.12x the frame so the camera can push in slowly.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
BW, BH = int(W * 1.12), int(H * 1.12)

# colour grade applied to the characters in each place, so they sit in the light of the scene
TINT = {"study": (1.0, 0.9, 0.78), "workshop": (1.0, 0.97, 0.9), "street_night": (0.84, 0.87, 0.98),
        "split_night": (0.93, 0.91, 0.95), "town": (1.0, 0.98, 0.94), "track": (1.0, 0.98, 0.95),
        "field": (0.95, 0.97, 1.0), "memorial": (0.8, 0.78, 0.8), "office": (0.97, 0.97, 1.0),
        "factory": (0.95, 0.93, 0.9), "city": (1.0, 0.98, 0.95), "shop": (1.0, 0.96, 0.9)}
NAMES = tuple(TINT)


def painterly(img, strokes=9000, seed=1, blur=1.2):
    r = random.Random(seed)
    base = img.convert("RGB")
    arr = np.asarray(base)
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    w, h = base.size
    for _ in range(strokes):
        x, y = r.randrange(w), r.randrange(h)
        col = tuple(int(max(0, min(255, v + r.randint(-14, 14)))) for v in arr[y, x].astype(int))
        L = r.randint(14, 46)
        a = r.uniform(-0.5, 0.5) + (math.pi / 2 if r.random() < 0.5 else 0)
        d.line([(x, y), (x + L * math.cos(a), y + L * math.sin(a))], fill=col + (r.randint(60, 140),), width=r.randint(4, 11))
    out = Image.alpha_composite(base.convert("RGBA"), lay).convert("RGB").filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(out).astype(np.float32)
    a += np.random.default_rng(seed).normal(0, 5, a.shape[:2])[..., None]
    yy, xx = np.mgrid[0:h, 0:w]
    v = ((xx - w / 2) / (w / 1.5)) ** 2 + ((yy - h / 2) / (h / 1.6)) ** 2
    a *= np.clip(1.05 - 0.75 * v, 0.25, 1.0)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def glow(img, center, radius, color, strength=0.9):
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w]
    g = np.clip(1 - np.sqrt((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / radius, 0, 1) ** 2 * strength
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    a = a + g[..., None] * (np.array(color, np.float32)[None, None] - a * 0.35)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def grad(top, bot, size=(BW, BH)):
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    a = np.array(top)[None, None] * (1 - t) + np.array(bot)[None, None] * t
    return Image.fromarray(np.repeat(a, w, axis=1).astype(np.uint8))


def _grade(im, mul):
    return Image.fromarray(np.clip(np.asarray(im).astype(np.float32) * np.array(mul), 0, 255).astype(np.uint8))


def bg_study():
    rng = random.Random(7)
    im = grad((58, 40, 30), (30, 22, 18))
    d = ImageDraw.Draw(im)
    fy = int(BH * 0.70)
    for i in range(6):
        x0 = 40 + i * 200
        d.rectangle([x0, 160, x0 + 170, fy - 260], outline=(84, 60, 44), width=8)
        d.rectangle([x0 + 16, 176, x0 + 154, fy - 276], outline=(40, 28, 22), width=4)
    d.rectangle([0, fy - 230, BW, fy - 200], fill=(70, 50, 38))
    for i in range(7):
        x0 = 20 + i * 180
        d.rectangle([x0, fy - 190, x0 + 150, fy - 20], outline=(66, 48, 36), width=6)
    d.rectangle([BW - 380, 360, BW - 40, fy], fill=(42, 28, 22))
    for k in range(5):
        y = 400 + k * 170
        d.rectangle([BW - 370, y + 140, BW - 50, y + 156], fill=(66, 46, 34))
        x = BW - 360
        while x < BW - 70:
            bw_, hh = rng.randint(18, 38), rng.randint(90, 136)
            d.rectangle([x, y + 140 - hh, x + bw_, y + 140],
                        fill=rng.choice([(110, 40, 34), (60, 70, 52), (130, 100, 60), (52, 50, 70), (150, 130, 100)]))
            x += bw_ + 3
    d.rectangle([0, fy, BW, BH], fill=(48, 32, 24))
    for i in range(14):
        y = fy + 20 + i * (i + 4) * 4
        d.line([(0, y), (BW, y)], fill=(36, 24, 18), width=3)
    d.ellipse([120, fy + 160, BW - 120, fy + 520], fill=(96, 40, 34))
    d.ellipse([170, fy + 190, BW - 170, fy + 490], outline=(150, 110, 70), width=6)
    d.rectangle([90, fy - 300, 330, fy - 280], fill=(70, 44, 30))
    d.rectangle([110, fy - 280, 128, fy + 40], fill=(60, 38, 26))
    d.rectangle([292, fy - 280, 310, fy + 40], fill=(60, 38, 26))
    d.rectangle([200, fy - 470, 214, fy - 300], fill=(180, 150, 90))
    d.polygon([(130, fy - 470), (284, fy - 470), (250, fy - 600), (164, fy - 600)], fill=(236, 218, 170))
    return painterly(glow(im, (207, fy - 470), 760, (255, 214, 150), 0.85), seed=11)


def bg_workshop():
    rng = random.Random(8)
    im = grad((120, 112, 96), (70, 64, 54))
    d = ImageDraw.Draw(im)
    fy = int(BH * 0.69)
    for y in range(fy - 360, fy, 46):
        off = 0 if (y // 46) % 2 else 60
        for x in range(-60 + off, BW, 120):
            d.rectangle([x, y, x + 112, y + 40], fill=(112 + rng.randint(-10, 10), 92, 76))
    wx, wy = BW // 2 - 190, 330
    d.rectangle([wx, wy, wx + 380, wy + 460], fill=(205, 214, 206))
    d.rectangle([wx, wy, wx + 380, wy + 460], outline=(70, 56, 42), width=18)
    d.line([(wx + 190, wy), (wx + 190, wy + 460)], fill=(70, 56, 42), width=12)
    d.line([(wx, wy + 230), (wx + 380, wy + 230)], fill=(70, 56, 42), width=12)
    d.line([(40, 260), (BW - 40, 300)], fill=(60, 50, 40), width=4)
    for i, x in enumerate([90, 230, BW - 330, BW - 190]):
        y0 = 260 + (x - 40) * 40 // (BW - 80)
        d.polygon([(x, y0), (x + 110, y0 + 4), (x + 104, y0 + 190), (x + 6, y0 + 180)],
                  fill=[(200, 196, 180), (150, 160, 170), (180, 170, 150), (210, 205, 190)][i])
    d.rectangle([0, fy, BW, BH], fill=(84, 74, 62))
    for i in range(10):
        y = fy + 30 + i * (i + 5) * 5
        d.line([(0, y), (BW, y)], fill=(70, 60, 50), width=3)
    d.ellipse([40, fy - 160, 330, fy - 90], fill=(120, 110, 100))
    d.rectangle([60, fy - 125, 310, fy + 40], fill=(110, 98, 86))
    d.ellipse([60, fy + 10, 310, fy + 70], fill=(96, 86, 76))
    bx = BW - 640
    d.rectangle([bx, fy - 140, BW - 60, fy - 110], fill=(96, 66, 42))
    d.rectangle([bx + 20, fy - 110, bx + 50, fy + 120], fill=(80, 54, 34))
    d.rectangle([BW - 120, fy - 110, BW - 90, fy + 120], fill=(80, 54, 34))
    for i in range(4):
        sx = bx + 60 + i * 130
        d.rounded_rectangle([sx, fy - 196, sx + 100, fy - 142], radius=22, fill=(60 + i * 8, 44, 32))
    im = glow(im, (BW // 2, wy + 240), 900, (255, 244, 214), 0.7)
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).polygon([(wx, wy), (wx + 380, wy), (wx + 700, BH), (wx - 200, BH)], fill=60)
    im = Image.composite(Image.new("RGB", im.size, (255, 240, 210)), im, sh.filter(ImageFilter.GaussianBlur(60)))
    return painterly(im, seed=22)


def _night_street(warm_split=False):
    im = glow(grad((24, 30, 48), (14, 16, 26)), (BW * 0.5, 300), 520, (150, 170, 210), 0.5)
    d = ImageDraw.Draw(im)
    gy = int(BH * 0.70)
    d.ellipse([BW * 0.5 - 50, 250, BW * 0.5 + 50, 350], fill=(214, 220, 232))
    for side in (-1, 1):
        for k in range(2):
            x0 = (0 if side < 0 else BW - 420) + side * k * -40
            top = 520 + k * 120
            d.rectangle([x0, top + 160, x0 + 420, gy], fill=(46, 44, 56) if not k else (36, 34, 46))
            d.polygon([(x0 - 20, top + 170), (x0 + 210, top), (x0 + 440, top + 170)], fill=(30, 26, 34))
            for i in range(4):
                d.line([(x0 + 40 + i * 110, top + 170), (x0 + 40 + i * 110, gy)], fill=(26, 22, 28), width=10)
            d.line([(x0, top + 360), (x0 + 420, top + 360)], fill=(26, 22, 28), width=10)
            for i in range(2):
                wx = x0 + 90 + i * 170
                lit = (230, 180, 110) if (i + k + (side > 0)) % 2 == 0 else (60, 64, 80)
                d.rectangle([wx, top + 230, wx + 70, top + 320], fill=lit)
    d.polygon([(0, gy), (BW, gy), (BW, BH), (0, BH)], fill=(30, 30, 40))
    for i in range(12):
        y = gy + 20 + i * (i + 4) * 5
        d.line([(0, y), (BW, y)], fill=(40, 40, 52), width=3)
    pts, y, r_ = [(BW / 2, gy)], gy, random.Random(5)
    while y < BH:
        y += 70
        pts.append((BW / 2 + r_.randint(-30, 30), y))
    d.line(pts, fill=(10, 8, 12), width=14)
    lx = BW / 2
    d.rectangle([lx - 8, gy - 620, lx + 8, gy], fill=(18, 18, 22))
    d.rectangle([lx - 34, gy - 680, lx + 34, gy - 620], fill=(230, 200, 130))
    im = glow(im, (lx, gy - 640), 620, (255, 200, 120), 0.55)
    if warm_split:
        a = np.asarray(im).astype(np.float32)
        a[:, : BW // 2] *= np.array([1.18, 0.95, 0.8])
        a[:, BW // 2:] *= np.array([0.85, 1.0, 1.2])
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return painterly(im, seed=33 + warm_split)


def _houses(d, side, top0, gy, palette):
    for k in range(3):
        w_ = 300 - k * 40
        x0 = (0 + k * 230) if side < 0 else (BW - w_ - k * 230)
        top = top0 + k * 90
        d.rectangle([x0, top + 150, x0 + w_, gy], fill=palette[k % len(palette)])
        d.polygon([(x0 - 18, top + 160), (x0 + w_ / 2, top), (x0 + w_ + 18, top + 160)], fill=(150, 64, 48))
        for i in range(2):
            xx = x0 + 20 + i * (w_ - 40)
            d.line([(xx, top + 160), (xx, gy)], fill=(70, 46, 34), width=9)
        for yy in (top + 300, top + 470):
            d.line([(x0, yy), (x0 + w_, yy)], fill=(70, 46, 34), width=9)
        d.line([(x0 + 20, top + 300), (x0 + w_ / 2, top + 170)], fill=(70, 46, 34), width=7)
        for i in range(2):
            wx = x0 + 40 + i * (w_ / 2)
            d.rectangle([wx, top + 200, wx + 56, top + 270], fill=(120, 150, 170))
            d.rectangle([wx, top + 360, wx + 56, top + 430], fill=(120, 150, 170))


def bg_town():
    im = grad((150, 186, 214), (236, 214, 180))
    d = ImageDraw.Draw(im)
    gy = int(BH * 0.69)
    d.rectangle([BW / 2 - 50, 340, BW / 2 + 50, gy], fill=(196, 180, 160))
    d.polygon([(BW / 2 - 60, 340), (BW / 2, 160), (BW / 2 + 60, 340)], fill=(120, 70, 56))
    d.rectangle([BW / 2 - 300, 620, BW / 2 + 300, gy], fill=(206, 190, 166))
    _houses(d, -1, 330, gy, [(230, 214, 186), (214, 190, 160), (236, 222, 200)])
    _houses(d, 1, 330, gy, [(226, 206, 176), (238, 224, 198), (210, 188, 158)])
    d.rectangle([0, gy, BW, BH], fill=(150, 136, 118))
    for row in range(26):
        y = gy + 8 + row * (row + 6) * 2
        for x in range(-60 + (row % 2) * 30, BW, 60):
            d.ellipse([x, y, x + 52, y + 10 + row], outline=(124, 110, 96), width=2)
    return painterly(glow(im, (BW * 0.8, 160), 900, (255, 236, 196), 0.6), seed=44)


def _stands(d, y0, y1):
    r = random.Random(9)
    d.rectangle([0, y0, BW, y1], fill=(64, 60, 70))
    for row in range(int((y1 - y0) / 26)):
        y = y0 + 12 + row * 26
        for x in range(r.randint(0, 20), BW, 24):
            d.ellipse([x, y, x + 14, y + 14],
                      fill=r.choice([(200, 70, 60), (230, 220, 200), (70, 90, 150), (220, 180, 80), (120, 110, 120)]))
        d.line([(0, y + 20), (BW, y + 20)], fill=(48, 44, 52), width=4)


def bg_track():
    im = grad((160, 190, 220), (214, 220, 220))
    d = ImageDraw.Draw(im)
    _stands(d, 300, 900)
    d.rectangle([0, 860, BW, 900], fill=(90, 84, 90))
    d.rectangle([0, 900, BW, 1300], fill=(98, 150, 80))
    for i in range(6):
        d.rectangle([0, 900 + i * 70, BW, 935 + i * 70], fill=(88, 140, 72))
    d.rectangle([0, 1300, BW, BH], fill=(178, 92, 66))
    for i in range(7):
        y = 1310 + i * (60 + i * 18)
        d.line([(0, y), (BW, y)], fill=(236, 226, 214), width=5)
    return painterly(glow(im, (BW * 0.2, 120), 800, (255, 240, 210), 0.5), seed=55)


def bg_field():
    im = grad((60, 70, 96), (110, 120, 130))
    d = ImageDraw.Draw(im)
    _stands(d, 260, 860)
    d.rectangle([0, 820, BW, 870], fill=(70, 66, 74))
    d.rectangle([0, 870, BW, BH], fill=(70, 128, 62))
    for i in range(12):
        y0 = 870 + i * (40 + i * 14)
        if i % 2:
            d.rectangle([0, y0, BW, y0 + 40 + i * 14], fill=(62, 118, 56))
    d.line([(0, 1000), (BW, 1000)], fill=(230, 236, 226), width=6)
    d.ellipse([BW / 2 - 360, 1150, BW / 2 + 360, 1500], outline=(230, 236, 226), width=6)
    d.line([(BW / 2, 1000), (BW / 2, BH)], fill=(230, 236, 226), width=6)
    for x in (120, BW - 120):
        d.rectangle([x - 6, 80, x + 6, 300], fill=(40, 40, 44))
        d.rectangle([x - 50, 60, x + 50, 100], fill=(250, 246, 220))
        im = glow(im, (x, 80), 520, (255, 250, 220), 0.5)
        d = ImageDraw.Draw(im)
    return painterly(im, seed=66)


def bg_office():
    im = grad((70, 80, 96), (40, 44, 54))
    d = ImageDraw.Draw(im)
    fy = int(BH * 0.70)
    # big window with a city at dusk
    d.rectangle([120, 260, BW - 120, fy - 220], fill=(110, 130, 170))
    r = random.Random(12)
    x = 130
    while x < BW - 130:
        w_, h_ = r.randint(60, 140), r.randint(200, 700)
        d.rectangle([x, fy - 220 - h_, x + w_, fy - 220], fill=(50, 58, 80))
        for yy in range(fy - 200 - h_, fy - 240, 40):
            for xx in range(x + 10, x + w_ - 14, 26):
                if r.random() < 0.4:
                    d.rectangle([xx, yy, xx + 12, yy + 18], fill=(240, 210, 140))
        x += w_ + r.randint(6, 20)
    for xx in range(120, BW - 100, (BW - 240) // 3):
        d.line([(xx, 260), (xx, fy - 220)], fill=(36, 40, 50), width=14)
    d.rectangle([120, 260, BW - 120, fy - 220], outline=(36, 40, 50), width=18)
    d.rectangle([0, fy - 220, BW, fy], fill=(84, 80, 86))
    d.rectangle([0, fy, BW, BH], fill=(66, 60, 64))
    d.rectangle([BW - 520, fy - 60, BW - 40, fy - 30], fill=(110, 80, 56))
    d.rectangle([BW - 500, fy - 30, BW - 470, fy + 160], fill=(90, 64, 44))
    d.rectangle([BW - 90, fy - 30, BW - 60, fy + 160], fill=(90, 64, 44))
    d.rectangle([BW - 380, fy - 200, BW - 200, fy - 70], fill=(30, 32, 40))
    return painterly(glow(im, (BW / 2, 500), 900, (255, 210, 160), 0.4), seed=77)


def bg_factory():
    im = grad((80, 76, 72), (40, 38, 36))
    d = ImageDraw.Draw(im)
    fy = int(BH * 0.70)
    for i in range(5):  # tall windows
        x0 = 60 + i * 230
        d.rectangle([x0, 220, x0 + 170, 820], fill=(170, 176, 170))
        for yy in range(220, 820, 75):
            d.line([(x0, yy), (x0 + 170, yy)], fill=(60, 56, 52), width=6)
        d.line([(x0 + 85, 220), (x0 + 85, 820)], fill=(60, 56, 52), width=6)
    d.rectangle([0, 160, BW, 190], fill=(50, 46, 44))
    for x in range(0, BW, 140):
        d.line([(x, 160), (x + 140, 230)], fill=(50, 46, 44), width=8)
    d.rectangle([0, fy, BW, BH], fill=(70, 66, 62))
    # machines
    for i, x0 in enumerate((60, 620)):
        d.rounded_rectangle([x0, fy - 360, x0 + 420, fy + 20], radius=20, fill=(86, 100, 96), outline=(30, 30, 30), width=6)
        d.ellipse([x0 + 40, fy - 300, x0 + 200, fy - 140], fill=(60, 70, 66), outline=(30, 30, 30), width=6)
        d.rectangle([x0 + 240, fy - 300, x0 + 380, fy - 220], fill=(200, 160, 80))
        d.rectangle([x0 + 150, fy - 520, x0 + 190, fy - 360], fill=(70, 70, 70))
    d.rectangle([0, fy + 80, BW, fy + 140], fill=(40, 40, 40))
    return painterly(glow(im, (BW / 2, 400), 900, (255, 240, 210), 0.5), seed=88)


def bg_city():
    im = grad((140, 180, 220), (240, 220, 190))
    d = ImageDraw.Draw(im)
    gy = int(BH * 0.70)
    r = random.Random(14)
    for layer, col in ((0, (150, 170, 196)), (1, (110, 124, 150))):
        x = -20
        while x < BW:
            w_, h_ = r.randint(90, 200), r.randint(300, 900) - layer * 150
            d.rectangle([x, gy - h_, x + w_, gy], fill=col)
            for yy in range(gy - h_ + 20, gy - 40, 46):
                for xx in range(x + 14, x + w_ - 20, 32):
                    d.rectangle([xx, yy, xx + 16, yy + 24], fill=(200, 214, 230) if layer == 0 else (170, 186, 206))
            x += w_ + r.randint(10, 40)
    d.rectangle([0, gy, BW, BH], fill=(120, 120, 126))
    d.rectangle([0, gy + 160, BW, gy + 190], fill=(230, 220, 160))
    return painterly(glow(im, (BW * 0.75, 200), 800, (255, 236, 200), 0.6), seed=99)


def bg_shop():
    im = grad((110, 84, 60), (60, 44, 34))
    d = ImageDraw.Draw(im)
    fy = int(BH * 0.70)
    r = random.Random(15)
    for k in range(5):
        y = 300 + k * 170
        d.rectangle([60, y + 140, BW - 60, y + 156], fill=(140, 104, 70))
        x = 80
        while x < BW - 100:
            w_, h_ = r.randint(40, 90), r.randint(60, 130)
            d.rounded_rectangle([x, y + 140 - h_, x + w_, y + 140], radius=8,
                                fill=r.choice([(200, 80, 60), (80, 140, 180), (230, 200, 120), (120, 160, 90), (220, 220, 210)]))
            x += w_ + 10
    d.rectangle([0, fy - 120, BW, fy], fill=(120, 86, 58))
    d.rectangle([0, fy, BW, BH], fill=(84, 62, 46))
    return painterly(glow(im, (BW / 2, 300), 900, (255, 220, 170), 0.5), seed=111)


BUILDERS = {"study": bg_study, "workshop": bg_workshop, "street_night": lambda: _night_street(False),
            "split_night": lambda: _night_street(True), "town": bg_town, "track": bg_track, "field": bg_field,
            "memorial": lambda: _grade(bg_study(), (0.55, 0.55, 0.62)), "office": bg_office, "factory": bg_factory,
            "city": bg_city, "shop": bg_shop}


@lru_cache(maxsize=None)
def background(name: str) -> Image.Image:
    return BUILDERS[name]()


def bg_frame(name: str, lt: float, dur: float) -> Image.Image:
    """Slow push-in: 1.00x -> 1.07x over the shot."""
    im = background(name)
    z = 1.0 + 0.07 * (lt / max(dur, 0.1))
    cw, ch = W / z, H / z
    x0, y0 = (BW - cw) / 2, (BH - ch) / 2
    return im.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((W, H), Image.BILINEAR).convert("RGBA")
