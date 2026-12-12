"""Scene templates. Each scene draws itself at time t (seconds) within its duration.

Scene types (storyboard "scene.type"):
  cold_open  - big question / hook line, orange underline draws in
  chapter    - chapter number + title with a self-drawing dimension line
  year       - giant year (counts up from a previous year) + caption
  fact       - headline + supporting line + blueprint annotation
  quote      - quotation with attribution (only verified quotes)
  timeline   - nodes appear along a line
  brick      - in-house line drawing of a generic brick (top or underside)
  stat       - big number + label
  outro      - logo, next-episode tease, subscribe CTA
"""
from __future__ import annotations

import zlib
from PIL import Image, ImageDraw

from .design import (C, font, ease_out, ease_in_out, text_sprite, paste_alpha, paper,
                     dimension_line, brick_drawing, logo_badge, text_size)


class Scene:
    def __init__(self, spec: dict, W: int, H: int, label: str):
        self.s = spec
        self.W, self.H = W, H
        self.label = label
        self.S = min(W, H)       # type and spacing unit: same sizes in 16:9 and 9:16
        self.P = H > W           # portrait (Facebook 9:16): text stacks, drawings go under the text
        self.m = int(W * (0.09 if self.P else 0.075))  # left margin
        self.cache = {}
        self.prepare()

    def prepare(self):
        pass

    def sprite(self, key, *a, **k):
        if key not in self.cache:
            sp = text_sprite(*a, **k)
            lim = k.get("max_w")
            # a Thai word with no break point can be wider than the column (common in 9:16):
            # shrink the type until the line fits instead of letting it run off the frame
            if lim and sp.width > lim and len(a) >= 3:
                size = int(a[2])
                while sp.width > lim and size > 12:
                    size = int(size * min(0.95, lim / sp.width))
                    sp = text_sprite(a[0], a[1], size, *a[3:], **k)
            self.cache[key] = sp
        return self.cache[key]

    def mw(self, f):
        """Text width: a fraction of the frame in 16:9, nearly full width in 9:16."""
        return int(self.W * (0.82 if self.P else f))

    def top(self, f16):
        """Where a text block starts: the 16:9 fraction, or the upper-middle of a 9:16 frame
        (clear of the platform's top bar and of the captions and buttons at the bottom)."""
        return int(self.H * (0.2 if self.P else f16))

    def enter(self, t, delay=0.0, dur=0.55):
        return ease_out((t - delay) / dur)

    def drift(self, t):
        # slow, continuous camera drift so no frame is ever a true freeze
        return int(t * 3.2)

    def base(self):
        return paper(self.W, self.H, self.label).copy()

    def draw(self, t: float, dur: float) -> Image.Image:
        raise NotImplementedError


def slide(img, sprite, x, y, k, dist=40):
    paste_alpha(img, sprite, (x, y + (1 - k) * dist), k)


# Sizes and gaps use self.S (the short side), so type is the same size in both formats.
# Positions: 16:9 keeps its original layout; 9:16 stacks text from self.top() downward and
# puts any drawing underneath, all inside y 0.12–0.66 of the frame. Below that sit our captions
# (bottom edge at 0.80) and, at the very bottom and right, Facebook's own buttons and description.

class ColdOpen(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.kicker = self.sprite("k", self.s.get("kicker", "BRAND CHAPTER ONE"), "mono", int(H * 0.026), C["orange"])
        self.head = self.sprite("h", self.s["text"], "display", int(H * 0.088), C["ink"],
                                max_w=self.mw(0.5 if self.s.get("art") else 0.72), line_gap=1.08)

    def draw(self, t, dur):
        img = self.base()
        S = self.S
        x, y = self.m - self.drift(t) // 3, self.top(0.25)
        if self.P:
            y = int(self.H * 0.14)
        if self.s.get("art") == "brick":
            if self.P:
                bw, bh = int(self.W * 0.8), int(S * 0.5)
                pos = (int(self.W * 0.1) + self.drift(t) // 5, y + int(S * 0.06) + self.head.height + int(S * 0.08))
            else:
                bw, bh = int(self.W * 0.40), int(self.H * 0.5)
                pos = (int(self.W * 0.55) + self.drift(t) // 5, int(self.H * 0.2))
            img.alpha_composite(brick_drawing(bw, bh, (t - 0.3) / 2.2, "top"), pos)
        slide(img, self.kicker, x, y, self.enter(t, 0.05))
        slide(img, self.head, x, y + int(S * 0.06), self.enter(t, 0.2, 0.7), 60)
        d = ImageDraw.Draw(img)
        k = ease_in_out((t - 0.9) / 0.8)
        if k > 0:
            yy = y + int(S * 0.06) + self.head.height + 18
            d.line([(x, yy), (x + int(self.W * (0.5 if self.P else 0.28) * k), yy)], fill=C["orange"], width=10)
        return img


class Chapter(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.num = self.sprite("n", self.s.get("number", "บทที่ 1"), "mono", int(self.S * 0.03), C["orange"])
        self.title = self.sprite("t", self.s["title"], "display_heavy", int(self.S * 0.125), C["ink"], max_w=self.mw(0.8), line_gap=1.05)
        self.sub = self.sprite("s", self.s.get("subtitle", ""), "body", int(self.S * 0.036), C["muted"], max_w=self.mw(0.7)) if self.s.get("subtitle") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        S = self.S
        x = self.m + self.drift(t) // 3
        y = self.top(0.30) + (int(self.H * 0.1) if self.P else 0)
        # keep the whole block (number, title, rule, subtitle) clear of the caption band
        block = int(S * 0.06) + self.title.height + 34 + (36 + self.sub.height if self.sub else 0)
        y = max(int(self.H * 0.08), min(y, int(self.H * (0.66 if self.P else 0.78)) - block))
        slide(img, self.num, x, y, self.enter(t))
        slide(img, self.title, x, y + int(S * 0.06), self.enter(t, 0.15, 0.6), 50)
        ly = y + int(S * 0.06) + self.title.height + 34
        dimension_line(d, x, x + int(self.W * (0.8 if self.P else 0.55)), ly, (t - 0.5) / 0.9, C["ink"])
        if self.sub:
            slide(img, self.sub, x, ly + 36, self.enter(t, 0.9))
        return img


class Year(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.cap = self.sprite("c", self.s.get("caption", ""), "heading", int(H * 0.056), C["ink"], max_w=self.mw(0.62)) if self.s.get("caption") else None
        self.tag = self.sprite("g", self.s.get("tag", ""), "mono", int(H * 0.034), C["orange"]) if self.s.get("tag") else None
        self.yf = font("display_heavy", int(H * (0.3 if self.P else 0.36)))

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        S = self.S
        y1 = int(self.s["year"]) if str(self.s["year"]).isdigit() else None
        y0 = int(self.s.get("from_year", y1 - 12 if y1 else 0)) if y1 else None
        if y1:
            k = ease_out(t / 1.1)
            shown = str(round(y0 + (y1 - y0) * k))
        else:
            shown = str(self.s["year"])
        x = self.m - self.drift(t) // 4
        y = self.top(0.16)
        # last digit in orange: the "chapter" being written
        head, last = shown[:-1], shown[-1]
        d.text((x, y), head, font=self.yf, fill=C["ink"])
        hw = text_size(head, self.yf)[0] if head else 0
        d.text((x + hw + int(S * 0.012), y), last, font=self.yf, fill=C["orange"])
        by = y + int(S * (0.37 if self.P else 0.43))
        if self.tag:
            slide(img, self.tag, x + 6, by, self.enter(t, 0.6))
        if self.cap:
            slide(img, self.cap, x + 6, by + int(S * 0.05), self.enter(t, 0.75))
        return img


class Fact(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.label_s = self.sprite("l", self.s.get("label", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("label") else None
        self.head = self.sprite("h", self.s["headline"], "display", int(H * 0.092), C["ink"], max_w=self.mw(0.72), line_gap=1.08)
        self.body = self.sprite("b", self.s.get("body", ""), "body", int(H * 0.044), C["ink"], max_w=self.mw(0.6)) if self.s.get("body") else None
        self.note = self.sprite("n", self.s.get("note", ""), "mono", int(H * 0.03), C["muted"], max_w=self.mw(0.6) - (64 if self.P else 0)) if self.s.get("note") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        x, y = self.m + self.drift(t) // 3, self.top(0.22)
        if self.label_s:
            slide(img, self.label_s, x, y, self.enter(t))
        hy = y + int(self.S * 0.055)
        k = ease_in_out((t - 0.1) / 0.5)
        d.rectangle([x - 28, hy + 8, x - 20, hy + 8 + (self.head.height - 10) * k], fill=C["orange"])
        slide(img, self.head, x, hy, self.enter(t, 0.15, 0.6), 50)
        if self.body:
            slide(img, self.body, x, hy + self.head.height + 30, self.enter(t, 0.5))
        if self.note:
            ny = hy + self.head.height + 30 + (self.body.height + 40 if self.body else 0)
            kk = ease_in_out((t - 0.9) / 0.6)
            if kk > 0:
                d.line([(x, ny + self.note.height // 2), (x + 48 * kk, ny + self.note.height // 2)], fill=C["orange"], width=3)
            slide(img, self.note, x + 64, ny, self.enter(t, 1.1))
        return img


class Quote(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.q = self.sprite("q", self.s["quote"], "heading", int(H * 0.085), C["ink"], max_w=self.mw(0.7) - (int(W * 0.04) if self.P else 0), line_gap=1.15)
        self.by = self.sprite("a", "— " + self.s.get("by", ""), "mono", int(H * 0.026), C["muted"], max_w=self.mw(0.7))
        self.mark = self.sprite("m", "“", "display_heavy", int(H * 0.3), C["orange"])

    def draw(self, t, dur):
        img = self.base()
        S = self.S
        if self.P:
            x, y = self.m + int(self.W * 0.04), int(self.H * 0.3)
            mpos = (self.m - int(S * 0.03), y - int(S * 0.24))
        else:
            x, y = self.m + int(self.W * 0.05), int(self.H * 0.28)
            mpos = (x - int(self.W * 0.075), y - int(self.H * 0.24))
        paste_alpha(img, self.mark, mpos, self.enter(t, 0, 0.4))
        slide(img, self.q, x + self.drift(t) // 4, y, self.enter(t, 0.15, 0.7), 40)
        slide(img, self.by, x, y + self.q.height + 40, self.enter(t, 0.7))
        return img


class Timeline(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.items = []
        for i, it in enumerate(self.s["items"]):
            self.items.append((self.sprite(f"y{i}", str(it["year"]), "display", int(H * 0.06), C["ink"]),
                               self.sprite(f"l{i}", it["label"], "body", int(H * 0.03), C["ink"],
                                           max_w=int(W * (0.52 if self.P else 0.17)))))
        self.title = self.sprite("t", self.s.get("title", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("title") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        n = len(self.items)
        span = max(0.8, min(dur - 0.8, n * 0.9))
        k = ease_in_out(t / span)
        if self.P:
            # vertical line down the left third: year left of the dot, label to the right
            lx, y0, y1 = int(self.W * 0.34), int(self.H * 0.2), int(self.H * 0.64)
            if self.title:
                slide(img, self.title, self.m, int(self.H * 0.13), self.enter(t))
            d.line([(lx, y0), (lx, y0 + (y1 - y0) * k)], fill=C["ink"], width=3)
            for i, (ys, ls) in enumerate(self.items):
                cy = y0 + (y1 - y0) * (i + 0.5) / n
                appear = (t - span * (i + 0.5) / n) / 0.45
                if appear > 0:
                    a = ease_out(appear)
                    r = 12 + 4 * a
                    d.ellipse([lx - r, cy - r, lx + r, cy + r], fill=C["orange"] if i == n - 1 else C["ink"])
                    slide(img, ys, lx - ys.width - 36, cy - ys.height / 2, a, 20)
                    slide(img, ls, lx + 36, cy - ls.height / 2, a, 20)
            return img
        x0, x1, y = self.m, self.W - self.m, int(self.H * 0.48)
        if self.title:
            slide(img, self.title, x0, int(self.H * 0.2), self.enter(t))
        d.line([(x0, y), (x0 + (x1 - x0) * k, y)], fill=C["ink"], width=3)
        for i, (ys, ls) in enumerate(self.items):
            cx = x0 + (x1 - x0) * (i + 0.5) / n
            appear = (t - span * (i + 0.5) / n) / 0.45
            if appear > 0:
                a = ease_out(appear)
                r = 12 + 4 * a
                fill = C["orange"] if i == n - 1 else C["ink"]
                d.ellipse([cx - r, y - r, cx + r, y + r], fill=fill)
                slide(img, ys, cx - ys.width / 2, y - ys.height - 40, a, 20)
                slide(img, ls, cx - ls.width / 2, y + 40, a, 20)
        return img


class Brick(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.cap = self.sprite("c", self.s.get("caption", ""), "heading", int(H * 0.05), C["ink"], max_w=self.mw(0.36)) if self.s.get("caption") else None
        self.label_s = self.sprite("l", self.s.get("label", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("label") else None
        self.lf = font("mono", int(H * 0.024))

    def draw(self, t, dur):
        img = self.base()
        S = self.S
        x = self.m
        if self.P:
            ty = int(self.H * 0.14)
            if self.label_s:
                slide(img, self.label_s, x, ty, self.enter(t, 0.2))
            cy = ty + (self.label_s.height + 24 if self.label_s else 0)
            if self.cap:
                slide(img, self.cap, x, cy, self.enter(t, 0.35))
            bw, bh = int(self.W * 0.84), int(S * 0.52)
            bx = int(self.W * 0.08) + self.drift(t) // 4
            by = max(int(self.H * 0.3), cy + (self.cap.height if self.cap else 0) + int(S * 0.06))
        else:
            bw, bh = int(self.W * 0.5), int(self.H * 0.62)
            bx, by = int(self.W * 0.45) + self.drift(t) // 4, int(self.H * 0.14)
        prog = t / max(1.2, min(dur * 0.55, 3.0))
        br = brick_drawing(bw, bh, prog, self.s.get("view", "top"), int(self.s.get("tubes", 3)),
                           self.s.get("highlight", False))
        img.alpha_composite(br, (bx, by))
        d = ImageDraw.Draw(img)
        dimension_line(d, bx + bw * 0.08, bx + bw * 0.92, by + bh * 0.86,
                       (t - 1.0) / 0.8, C["ink"], self.s.get("dim", ""), self.lf)
        if not self.P:
            if self.label_s:
                slide(img, self.label_s, x, int(self.H * 0.3), self.enter(t, 0.2))
            if self.cap:
                slide(img, self.cap, x, int(self.H * 0.35), self.enter(t, 0.35))
        return img


class Stat(Scene):
    def prepare(self):
        H, W = self.S, self.W
        # keep the value on one line ("6,500 m²" wrapped in 9:16): no break, shrink to fit instead
        self.num = self.sprite("n", self.s["value"].replace(" ", "\u00a0"), "display_heavy", int(H * 0.24), C["orange"], max_w=self.mw(0.84))
        self.lab = self.sprite("l", self.s["label"], "heading", int(H * 0.06), C["ink"], max_w=self.mw(0.6))

    def draw(self, t, dur):
        img = self.base()
        x, y = self.m + self.drift(t) // 4, self.top(0.22) + (int(self.H * 0.06) if self.P else 0)
        slide(img, self.num, x, y, self.enter(t, 0, 0.6), 60)
        slide(img, self.lab, x + 8, y + int(self.num.height * (0.75 if self.P else 0.62)), self.enter(t, 0.35))
        return img


class Outro(Scene):
    def prepare(self):
        H, W = self.S, self.W
        self.logo = logo_badge(int(H * (0.42 if self.P else 0.36)))
        self.next = self.sprite("n", self.s.get("next", ""), "heading", int(H * 0.045), C["ink"], max_w=self.mw(0.48)) if self.s.get("next") else None
        self.cta = self.sprite("c", self.s.get("cta", "กดติดตาม Brand Chapter One"), "display", int(H * 0.055), C["ink"], max_w=self.mw(0.5))
        self.kick = self.sprite("k", "NEXT CHAPTER", "mono", int(H * 0.026), C["orange"])

    def draw(self, t, dur):
        img = self.base()
        k = self.enter(t, 0, 0.7)
        x = self.m
        if self.P:
            ly = int(self.H * 0.12)
            paste_alpha(img, self.logo, ((self.W - self.logo.width) // 2, ly + (1 - k) * 30), k)
            cy = ly + self.logo.height + int(self.S * 0.08)
            slide(img, self.cta, x, cy, self.enter(t, 0.2))
            if self.next:
                ky = cy + self.cta.height + int(self.S * 0.08)
                slide(img, self.kick, x, ky, self.enter(t, 0.5))
                slide(img, self.next, x, ky + int(self.S * 0.045), self.enter(t, 0.6))
            return img
        lx = int(self.W * 0.62)
        paste_alpha(img, self.logo, (lx, int(self.H * 0.28) + (1 - k) * 30), k)
        slide(img, self.cta, x, int(self.H * 0.30), self.enter(t, 0.2))
        if self.next:
            slide(img, self.kick, x, int(self.H * 0.48), self.enter(t, 0.5))
            slide(img, self.next, x, int(self.H * 0.52), self.enter(t, 0.6))
        return img


class Photo(Scene):
    """A real photo (Wikimedia Commons, licence checked by studio.images) in a blueprint frame,
    with a slow push-in so it never sits still, a short tag and caption beside it (16:9) or
    under it (9:16), and the author/licence credit under the photo."""
    def prepare(self):
        S = self.S
        self.img = None
        if self.s.get("_img"):
            try:
                self.img = Image.open(self.s["_img"]).convert("RGB")
            except OSError:
                self.img = None
        if self.P:
            self.box = (int(self.W * 0.09), int(self.H * 0.13), int(self.W * 0.91), int(self.H * 0.45))
            tw = self.mw(0.8)
        else:
            self.box = (int(self.W * 0.45), int(self.H * 0.12), int(self.W * 0.93), int(self.H * 0.78))
            tw = int(self.W * 0.31)
        self.tag = self.sprite("g", self.s.get("tag", ""), "mono", int(S * 0.026), C["orange"]) if self.s.get("tag") else None
        self.cap = self.sprite("c", self.s.get("caption", ""), "heading", int(S * 0.05), C["ink"], max_w=tw, line_gap=1.12) if self.s.get("caption") else None
        self.cred = self.sprite("r", self.s.get("_credit", ""), "mono", int(S * 0.015), C["muted"],
                                max_w=self.box[2] - self.box[0]) if self.s.get("_credit") else None

    def frame(self, t, dur):
        x0, y0, x1, y1 = self.box
        bw, bh = x1 - x0, y1 - y0
        if self.img is None:
            return None
        iw, ih = self.img.size
        z = 1.0 + 0.08 * min(1.0, t / max(dur, 0.1))
        scale = max(bw / iw, bh / ih) * z
        # bw / (bw / iw) can come out a hair above iw in floating point (e.g. 832 -> 832.0000000000001
        # at t=0), which made left = iw - cw slightly negative and Pillow refused the box. Clamp the
        # crop to the source so any image size, tiny ones included, gives a valid box.
        cw, ch = min(bw / scale, iw), min(bh / scale, ih)
        fx = 0.5 + 0.04 * (t / max(dur, 0.1) - 0.5) * (1 if zlib.crc32(str(self.s.get("_img")).encode()) % 2 else -1)
        # focus_y (0-1, default the middle) keeps a face in frame on a tall photo (BCO-007 s14 cut her head off)
        cx, cy = iw * fx, ih * float(self.s.get("focus_y", 0.5))
        left = max(0.0, min(cx - cw / 2, iw - cw)); top = max(0.0, min(cy - ch / 2, ih - ch))
        return self.img.resize((bw, bh), Image.LANCZOS, box=(left, top, left + cw, top + ch))

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = self.box
        k = self.enter(t, 0.0, 0.6)
        ph = self.frame(t, dur)
        if ph is not None:
            ph = ph.convert("RGBA")
            ph.putalpha(int(255 * k))
            img.alpha_composite(ph, (x0, y0))
        else:
            d.rectangle([x0, y0, x1, y1], fill=C["line"] if "line" in C else (230, 226, 216))
        d.rectangle([x0, y0, x1, y1], outline=C["ink"], width=3)
        L = int(self.S * 0.03)
        for (cx, cy, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            d.line([(cx - sx * 12, cy), (cx + sx * L, cy)], fill=C["orange"], width=6)
            d.line([(cx, cy - sy * 12), (cx, cy + sy * L)], fill=C["orange"], width=6)
        if self.cred:
            paste_alpha(img, self.cred, (x0, y1 + 10), k)
        if self.P:
            x, y = self.m, y1 + int(self.H * 0.035)
        else:
            x, y = self.m, int(self.H * 0.32)
        if self.tag:
            slide(img, self.tag, x, y, self.enter(t, 0.3)); y += self.tag.height + int(self.S * 0.02)
        if self.cap:
            slide(img, self.cap, x, y, self.enter(t, 0.45, 0.6))
        return img


TYPES = {"cold_open": ColdOpen, "chapter": Chapter, "year": Year, "fact": Fact, "quote": Quote,
         "timeline": Timeline, "brick": Brick, "stat": Stat, "outro": Outro, "photo": Photo}


def make_scene(spec, W, H, label):
    return TYPES[spec["type"]](spec, W, H, label)
