"""Paper-and-grid backgrounds for the toon Shorts in Style B · Ink Blueprint.

Paper #F6F3EC with a #E4DFD3 grid on 54 px cells, one ink floor line at FLOOR_Y and a few
line-art objects (7 px ink outlines, white or grid fills, ink accents). No shading, gradients,
textures or tints. Each place is drawn once at 2x, downsampled and cached; the camera is still.
"""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw

W, H = 1080, 1920
PAPER = (246, 243, 236, 255)
GRIDC = (228, 223, 211, 255)
INK = (18, 18, 18, 255)
WHITE = (255, 255, 255, 255)
ORANGE = (255, 81, 0, 255)
CELL = 54
FLOOR_Y = 1500
SW = 7
S = 2  # supersampling

NAMES = ("study", "workshop", "street_night", "split_night", "town", "track", "field", "memorial", "office",
         "factory", "city", "shop")
# kept for older shot lists that pass "tint": Style B never tints characters
TINT = {n: (1.0, 1.0, 1.0) for n in NAMES}


class Pen:
    """Small drawing helper working in frame pixels on a 2x canvas."""

    def __init__(self, d: ImageDraw.ImageDraw):
        self.d = d

    def _P(self, pts):
        return [(x * S, y * S) for x, y in pts]

    def line(self, pts, w=SW, col=INK, caps=True):
        P = self._P(pts)
        self.d.line(P, fill=col, width=int(w * S), joint="curve")
        if caps:
            for x, y in (P[0], P[-1]):
                r = w * S / 2
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=col)

    def rect(self, box, fill=WHITE, w=SW, r=0):
        x0, y0, x1, y1 = box
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=r * S, fill=fill,
                                 outline=INK if w else None, width=int(w * S) if w else 0)

    def poly(self, pts, fill=WHITE, w=SW):
        P = self._P(pts)
        self.d.polygon(P, fill=fill)
        if w:
            self.line(pts + [pts[0]], w)

    def circle(self, x, y, r, fill=WHITE, w=SW):
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=fill,
                       outline=INK if w else None, width=int(w * S) if w else 0)

    def dashed(self, a, b, w=3, dash=14, gap=12, col=INK):
        (x0, y0), (x1, y1) = a, b
        L = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
        n, t = max(L, 1), 0.0
        while t < L:
            t2 = min(L, t + dash)
            self.line([(x0 + (x1 - x0) * t / n, y0 + (y1 - y0) * t / n), (x0 + (x1 - x0) * t2 / n, y0 + (y1 - y0) * t2 / n)],
                      w, col)
            t = t2 + gap


def paper() -> Image.Image:
    im = Image.new("RGBA", (W * S, H * S), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, W + 1, CELL):
        d.line([(x * S, 0), (x * S, H * S)], fill=GRIDC, width=2 * S)
    for y in range(0, H + 1, CELL):
        d.line([(0, y * S), (W * S, y * S)], fill=GRIDC, width=2 * S)
    return im


def _window(p: Pen, x, y, w, h, night=False):
    p.rect((x, y, x + w, y + h), INK if night else WHITE, r=8)
    if not night:
        p.line([(x + w / 2, y), (x + w / 2, y + h)], caps=False)
        p.line([(x, y + h / 2), (x + w, y + h / 2)], caps=False)


def _house(p: Pen, x, w, h, roof=110, night=False, door=True, fill=WHITE):
    y = FLOOR_Y - h
    p.poly([(x, FLOOR_Y), (x, y), (x + w / 2, y - roof), (x + w, y), (x + w, FLOOR_Y)], fill)
    p.line([(x - 14, y + 6), (x + w / 2, y - roof - 8), (x + w + 14, y + 6)])
    ww = min(70, w * 0.26)
    for i in range(2):
        _window(p, x + w * (0.22 + 0.56 * i) - ww / 2, y + 50, ww, ww * 1.1, night)
    if door:
        p.rect((x + w / 2 - 34, FLOOR_Y - 120, x + w / 2 + 34, FLOOR_Y), GRIDC, r=6)


def _table(p: Pen, x0, x1, top):
    p.rect((x0, top, x1, top + 40), WHITE, r=6)
    p.rect((x0 + 30, top + 40, x1 - 30, top + 70), GRIDC)
    for xx in (x0 + 50, x1 - 80):
        p.rect((xx, top + 70, xx + 30, FLOOR_Y), WHITE)


def bg_workshop(p: Pen):
    p.line([(-20, 470), (400, 500), (1100, 480)], 4)
    for i, (cx, fill) in enumerate(((300, WHITE), (450, GRIDC), (600, WHITE))):
        p.poly([(cx - 55, 498), (cx + 55, 500), (cx + 50, 640), (cx, 628), (cx - 52, 640)], fill)
        p.rect((cx - 7, 482, cx + 7, 518), ORANGE if i == 1 else INK, w=0, r=3)
    _window(p, 740, 560, 250, 260)
    _table(p, 620, 1050, 1140)
    p.poly([(860, 1140), (870, 1090), (905, 1080), (960, 1112), (1000, 1124), (1000, 1140)], WHITE, 5)  # shoe last
    p.poly([(60, 1500), (40, 1330), (210, 1330), (190, 1500)], WHITE)  # bucket
    p.line([(40, 1330), (210, 1330)])


def bg_study(p: Pen):
    p.rect((60, 560, 400, 1500), WHITE)  # bookshelf
    for i in range(4):
        y = 560 + (i + 1) * 188
        p.line([(60, y), (400, y)], caps=False)
        x = 84
        for j in range(6):
            bw = 34 + (j * 7) % 18
            bh = 120 + (j * 23 + i * 11) % 50
            p.rect((x, y - bh, x + bw, y), (WHITE, GRIDC, INK)[(i + j) % 3], w=5)
            x += bw + 8
    _window(p, 640, 520, 300, 320)
    _table(p, 600, 1040, 1180)
    p.line([(880, 1180), (880, 1060), (960, 1010)], 6)  # desk lamp
    p.poly([(930, 990), (1010, 1000), (990, 1060), (940, 1040)], WHITE, 6)


def _night(p: Pen, split=False):
    if not split:  # moon: circle minus a paper circle
        p.circle(880, 560, 62, WHITE)
        p.circle(910, 540, 58, PAPER, w=0)
        p.d.arc([(910 - 58) * S, (540 - 58) * S, (910 + 58) * S, (540 + 58) * S], 95, 265, fill=INK, width=SW * S)
    _house(p, 40, 300, 420, night=True)
    _house(p, 740, 300, 380, night=True)
    if split:
        p.dashed((540, 470), (540, FLOOR_Y), w=4)
    else:
        p.line([(540, FLOOR_Y), (540, 900)], 10)  # street lamp
        p.poly([(500, 900), (580, 900), (560, 840), (520, 840)], WHITE, 6)
        p.line([(510, 840), (570, 840)], 6)


def bg_town(p: Pen):
    _house(p, 20, 250, 360)
    _house(p, 820, 240, 400)
    p.rect((440, 760, 640, FLOOR_Y), WHITE)  # church tower
    p.poly([(430, 760), (540, 560), (650, 760)], GRIDC)
    p.line([(540, 560), (540, 500)], 6)
    p.line([(515, 525), (565, 525)], 6)
    p.circle(540, 880, 50, WHITE)
    p.line([(540, 880), (540, 848)], 5)
    p.line([(540, 880), (562, 880)], 5)
    p.rect((505, 1380, 575, FLOOR_Y), GRIDC, r=30)


def bg_track(p: Pen):
    for i in range(4):  # stands
        y = 900 + i * 90
        p.rect((-20, y, 1100, y + 90), (WHITE, GRIDC)[i % 2], w=4)
    for x in range(120, 1080, 220):
        p.line([(x, 900), (x, 1260)], 4, caps=False)
    p.line([(-20, 1360), (1100, 1360)], 5)  # rail
    for x in range(40, 1080, 120):
        p.line([(x, 1360), (x, FLOOR_Y)], 5, caps=False)
    for i, y in enumerate((1560, 1640)):
        p.line([(0, y), (W, y)], 3, GRIDC[:3] + (255,) if i else (200, 194, 182, 255), caps=False)


def bg_field(p: Pen):
    p.rect((-20, 1000, 1100, 1180), GRIDC)  # stadium wall
    p.line([(-20, 1090), (1100, 1090)], 4, caps=False)
    gx0, gx1, gy = 230, 850, 1080
    p.rect((gx0, gy, gx1, FLOOR_Y), None)
    for x in range(gx0 + 52, gx1, 52):
        p.line([(x, gy), (x, FLOOR_Y)], 2, caps=False)
    for y in range(gy + 52, FLOOR_Y, 52):
        p.line([(gx0, y), (gx1, y)], 2, caps=False)
    p.rect((gx0 - 12, gy - 12, gx1 + 12, gy + 12), WHITE, 5)
    p.rect((gx0 - 12, gy, gx0 + 12, FLOOR_Y), WHITE, 5)
    p.rect((gx1 - 12, gy, gx1 + 12, FLOOR_Y), WHITE, 5)
    p.line([(1000, FLOOR_Y), (1000, 1300)], 6)  # corner flag
    p.poly([(1000, 1300), (1060, 1322), (1000, 1344)], ORANGE, 5)


def bg_memorial(p: Pen):
    p.line([(-20, 520), (1100, 520)], 5, caps=False)  # picture rail
    p.rect((-20, 1240, 1100, 1270), WHITE, 5)  # dado rail
    p.rect((380, 1300, 700, 1500), WHITE)  # low cabinet
    p.line([(540, 1300), (540, 1500)], caps=False)
    p.poly([(500, 1300), (490, 1220), (590, 1220), (580, 1300)], GRIDC, 6)  # vase
    for dx in (-30, 0, 30):
        p.line([(540 + dx * 0.4, 1220), (540 + dx, 1150)], 5)


def bg_office(p: Pen):
    for i in range(3):
        _window(p, 90 + i * 320, 520, 260, 360)
    _table(p, 140, 940, 1200)
    p.rect((660, 1080, 860, 1200), WHITE, r=10)  # monitor
    p.rect((90, 1300, 170, FLOOR_Y), GRIDC, r=8)  # plant
    for dx in (-40, 0, 40):
        p.line([(130, 1300), (130 + dx, 1200)], 6)


def bg_factory(p: Pen):
    y = 900
    pts = [(0, FLOOR_Y), (0, y)]
    for i in range(5):
        x = i * 216
        pts += [(x + 216, y - 160), (x + 216, y)]
    pts += [(1080, FLOOR_Y)]
    p.poly(pts, WHITE)
    p.rect((820, 520, 900, 760), GRIDC)  # chimney
    for i in range(4):
        _window(p, 80 + i * 250, 1060, 160, 160)
    p.rect((440, 1290, 640, FLOOR_Y), GRIDC)


def bg_city(p: Pen):
    for x, w, h, f in ((20, 200, 760, WHITE), (230, 160, 560, GRIDC), (400, 260, 880, WHITE), (670, 170, 620, GRIDC),
                       (850, 220, 820, WHITE)):
        p.rect((x, FLOOR_Y - h, x + w, FLOOR_Y), f)
        for yy in range(FLOOR_Y - h + 50, FLOOR_Y - 120, 110):
            for xx in range(int(x + 30), int(x + w - 50), 70):
                p.rect((xx, yy, xx + 34, yy + 50), INK if (xx + yy) % 3 == 0 else WHITE, w=4)


def bg_shop(p: Pen):
    p.rect((60, 640, 1020, FLOOR_Y), WHITE)
    for i in range(8):  # awning
        x = 40 + i * 125
        p.poly([(x, 600), (x + 125, 600), (x + 125, 700), (x + 62, 730), (x, 700)], (WHITE, GRIDC)[i % 2], 5)
    for k in range(3):  # shelves with boxes
        y = 900 + k * 180
        p.line([(140, y), (940, y)], 6, caps=False)
        for j in range(5):
            x = 170 + j * 150
            p.rect((x, y - 90, x + 120, y), (GRIDC, WHITE)[(j + k) % 2], 5)
            p.line([(x, y - 70), (x + 120, y - 70)], 4, caps=False)


BUILDERS = {"study": bg_study, "workshop": bg_workshop, "street_night": lambda p: _night(p, False),
            "split_night": lambda p: _night(p, True), "town": bg_town, "track": bg_track, "field": bg_field,
            "memorial": bg_memorial, "office": bg_office, "factory": bg_factory, "city": bg_city, "shop": bg_shop}


@lru_cache(maxsize=None)
def background(name: str) -> Image.Image:
    im = paper()
    p = Pen(ImageDraw.Draw(im))
    BUILDERS[name](p)
    p.line([(-10, FLOOR_Y), (W + 10, FLOOR_Y)], 5, caps=False)
    return im.resize((W, H), Image.LANCZOS)


@lru_cache(maxsize=1)
def blank() -> Image.Image:
    return paper().resize((W, H), Image.LANCZOS)


def bg_frame(name: str, lt: float = 0.0, dur: float = 1.0) -> Image.Image:
    """Style B keeps the camera still: the grid has to stay crisp."""
    return background(name).copy()
