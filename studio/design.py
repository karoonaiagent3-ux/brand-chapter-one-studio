"""Brand Chapter One visual system: blueprint-editorial motion graphics.

All graphics are drawn in code (Pillow + Raqm for correct Thai shaping), so every
pixel on screen is made in-house and rights-clean. Text layers are cached as RGBA
sprites; each video frame is a cheap composite of cached layers.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BRAND = json.loads((ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))
FONTS = ROOT / "brand" / "fonts"
C = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in BRAND["colors"].items()}


@lru_cache(maxsize=64)
def font(role: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / BRAND["fonts"][role]), size,
                              layout_engine=ImageFont.Layout.RAQM)


def ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def ease_in_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def text_size(txt: str, f) -> tuple[int, int]:
    l, t, r, b = f.getbbox(txt)
    return r - l, b - t


_NO_BREAK_BEFORE = set(chr(c) for c in [*range(0x0E30, 0x0E3B), 0x0E45, *range(0x0E47, 0x0E4F)])
_NO_BREAK_AFTER = set(chr(c) for c in range(0x0E40, 0x0E45))   # leading vowels เ แ โ ใ ไ


def split_long(word: str, f, max_w: int) -> list[str]:
    """A Thai run with no spaces that is wider than the line: break it between Thai words
    (PyThaiNLP dictionary), or, without it, between characters but never before a vowel/tone
    mark or after a leading vowel, so no glyph is split."""
    try:
        from pythainlp.tokenize import word_tokenize
        out, cur = [], ""
        for tok in word_tokenize(word, engine="newmm"):
            if cur and text_size(cur + tok, f)[0] > max_w:
                out.append(cur)
                cur = tok
            else:
                cur += tok
        if cur:
            out.append(cur)
        if all(text_size(x, f)[0] <= max_w for x in out):
            return out
    except ImportError:
        pass
    out, cur = [], ""
    for i, ch in enumerate(word):
        ok = cur and ch not in _NO_BREAK_BEFORE and cur[-1] not in _NO_BREAK_AFTER
        if ok and text_size(cur + ch, f)[0] > max_w:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def wrap(txt: str, f, max_w: int, split: bool = False) -> list[str]:
    """Wrap on spaces (Thai phrases are separated by spaces in our scripts). With split=True a
    single run wider than the line is broken between characters (captions in 9:16)."""
    words = []   # (piece, joins_previous_without_space)
    for w in txt.split(" "):
        parts = split_long(w, f, max_w) if split and text_size(w, f)[0] > max_w else [w]
        words += [(p, i > 0) for i, p in enumerate(parts)]
    lines, cur = [], ""
    for word, glued in words:
        trial = (cur + ("" if glued else " ") + word).strip()
        if cur and text_size(trial, f)[0] > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


THAI = re.compile(r"[\u0E00-\u0E7F]")


def pick_role(txt: str, role: str) -> str:
    """IBM Plex Mono has no Thai glyphs: Thai labels fall back to IBM Plex Sans Thai."""
    return "body" if role == "mono" and THAI.search(txt) else role


def text_sprite(txt: str, role: str, size: int, color, max_w: int | None = None,
                line_gap: float = 1.18, align: str = "left") -> Image.Image:
    role = pick_role(txt, role)
    f = font(role, size)
    lines = wrap(txt, f, max_w) if max_w else txt.split("\n")
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * line_gap)
    w = max(text_size(l, f)[0] for l in lines) + 8
    h = lh * len(lines) + desc
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        lw = text_size(l, f)[0]
        x = (w - lw) // 2 if align == "center" else 0
        d.text((x, i * lh), l, font=f, fill=color + (255,) if len(color) == 3 else color)
    return im


def paste_alpha(base: Image.Image, sprite: Image.Image, xy, alpha: float = 1.0) -> None:
    if alpha <= 0:
        return
    if alpha < 1:
        sprite = sprite.copy()
        a = sprite.getchannel("A").point(lambda v: int(v * alpha))
        sprite.putalpha(a)
    base.alpha_composite(sprite, (int(xy[0]), int(xy[1])))


# ---------------------------------------------------------------- background
@lru_cache(maxsize=4)
def paper(w: int, h: int, label: str = "") -> Image.Image:
    im = Image.new("RGBA", (w, h), C["paper"] + (255,))
    d = ImageDraw.Draw(im)
    u = min(w, h)  # same grid and marks in 16:9 and 9:16
    step = round(u / 18)
    for i, x in enumerate(range(0, w + step, step)):
        d.line([(x, 0), (x, h)], fill=C["grid"] + (255,), width=2 if i % 5 == 0 else 1)
    for i, y in enumerate(range(0, h + step, step)):
        d.line([(0, y), (w, y)], fill=C["grid"] + (255,), width=2 if i % 5 == 0 else 1)
    # registration marks in the corners
    m = int(u * 0.055)
    for cx, cy in [(m, m), (w - m, m), (m, h - m), (w - m, h - m)]:
        d.line([(cx - 14, cy), (cx + 14, cy)], fill=C["ink"] + (255,), width=2)
        d.line([(cx, cy - 14), (cx, cy + 14)], fill=C["ink"] + (255,), width=2)
    if label:
        f = font("mono", int(u * 0.018))
        d.text((m + 28, m - 12), label, font=f, fill=C["muted"] + (255,))
    # subtle vignette for depth
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.rectangle([0, 0, w, h], fill=0)
    vd.ellipse([-w * 0.25, -h * 0.35, w * 1.25, h * 1.35], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(h * 0.12))
    shade = Image.new("RGBA", (w, h), (60, 50, 30, 26))
    shade.putalpha(Image.eval(vig, lambda v: int((255 - v) * 0.10)))
    im.alpha_composite(shade)
    return im


def dimension_line(d: ImageDraw.ImageDraw, x0, x1, y, progress: float, color, label: str = "",
                   label_font=None) -> None:
    """A blueprint dimension line that draws itself from left to right."""
    xe = x0 + (x1 - x0) * ease_in_out(progress)
    d.line([(x0, y), (xe, y)], fill=color, width=3)
    d.line([(x0, y - 16), (x0, y + 16)], fill=color, width=3)
    if progress >= 0.98:
        d.line([(x1, y - 16), (x1, y + 16)], fill=color, width=3)
        if label and label_font:
            tw = text_size(label, label_font)[0]
            d.rectangle([(x0 + x1) / 2 - tw / 2 - 12, y - 18, (x0 + x1) / 2 + tw / 2 + 12, y + 18],
                        fill=C["paper"])
            d.text(((x0 + x1) / 2 - tw / 2, y - 16), label, font=label_font, fill=color)


def brick_drawing(w: int, h: int, progress: float, view: str = "top", tubes: int = 3,
                  highlight: bool = False) -> Image.Image:
    """Generic 2x4 stud brick as a line drawing (no logos, no trade marks on studs)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink, org = C["ink"] + (255,), C["orange"] + (255,)
    p = ease_in_out(progress)
    bw, bh = w * 0.84, h * 0.46
    x0, y0 = (w - bw) / 2, h * 0.28
    if view == "top":
        # outline drawn progressively as a perimeter path
        pts = [(x0, y0), (x0 + bw, y0), (x0 + bw, y0 + bh), (x0, y0 + bh), (x0, y0)]
        total = 2 * (bw + bh)
        remain = total * p
        for a, b in zip(pts, pts[1:]):
            seg = math.dist(a, b)
            if remain <= 0:
                break
            f = min(1, remain / seg)
            d.line([a, (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)], fill=ink, width=5)
            remain -= seg
        r = bh * 0.17
        for i in range(4):
            for j in range(2):
                k = i * 2 + j
                if p > 0.35 + k * 0.07:
                    cx = x0 + bw * (i + 0.5) / 4
                    cy = y0 + bh * (j + 0.5) / 2
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ink, width=4)
    else:  # underside: the tubes are what made the 1958 brick grip
        d.rectangle([x0, y0, x0 + bw, y0 + bh], outline=ink, width=5)
        inset = bh * 0.09
        d.rectangle([x0 + inset, y0 + inset, x0 + bw - inset, y0 + bh - inset], outline=ink, width=2)
        r = bh * 0.15
        for k in range(tubes):
            if p > 0.25 + k * 0.18:
                cx = x0 + bw * (k + 1) / (tubes + 1)
                cy = y0 + bh / 2
                col = org if highlight else ink
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=7)
                d.ellipse([cx - r * 0.62, cy - r * 0.62, cx + r * 0.62, cy + r * 0.62], outline=col, width=3)
    return im


def caption_sprite(txt: str, w: int, h: int) -> Image.Image:
    u, portrait = min(w, h), h > w
    f = font("body", int(u * 0.043))
    lines = wrap(txt, f, int(w * (0.76 if portrait else 0.72)), split=True)[:3 if portrait else 2]
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.12)
    tw = max(text_size(l, f)[0] for l in lines)
    pad_x, pad_y = int(u * 0.028), int(u * 0.022)
    bw, bh = tw + pad_x * 2, lh * len(lines) + pad_y * 2
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=int(u * 0.012), fill=C["ink"] + (228,))
    for i, l in enumerate(lines):
        lw = text_size(l, f)[0]
        d.text(((bw - lw) / 2, pad_y + i * lh), l, font=f, fill=C["white"] + (255,))
    return im


@lru_cache(maxsize=2)
def logo_badge(size: int) -> Image.Image:
    lg = Image.open(ROOT / "brand" / "logo.png").convert("RGBA")
    return lg.resize((size, size), Image.LANCZOS)
