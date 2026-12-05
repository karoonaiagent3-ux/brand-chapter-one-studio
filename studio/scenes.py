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

from PIL import Image, ImageDraw

from .design import (C, font, ease_out, ease_in_out, text_sprite, paste_alpha, paper,
                     dimension_line, brick_drawing, logo_badge, text_size)


class Scene:
    def __init__(self, spec: dict, W: int, H: int, label: str):
        self.s = spec
        self.W, self.H = W, H
        self.label = label
        self.m = int(W * 0.075)  # left margin
        self.cache = {}
        self.prepare()

    def prepare(self):
        pass

    def sprite(self, key, *a, **k):
        if key not in self.cache:
            self.cache[key] = text_sprite(*a, **k)
        return self.cache[key]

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


class ColdOpen(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.kicker = self.sprite("k", self.s.get("kicker", "BRAND CHAPTER ONE"), "mono", int(H * 0.026), C["orange"])
        self.head = self.sprite("h", self.s["text"], "display", int(H * 0.088), C["ink"],
                                max_w=int(W * (0.5 if self.s.get("art") else 0.72)), line_gap=1.08)

    def draw(self, t, dur):
        img = self.base()
        if self.s.get("art") == "brick":
            bw, bh = int(self.W * 0.40), int(self.H * 0.5)
            br = brick_drawing(bw, bh, (t - 0.3) / 2.2, "top")
            img.alpha_composite(br, (int(self.W * 0.55) + self.drift(t) // 5, int(self.H * 0.2)))
        x, y = self.m - self.drift(t) // 3, int(self.H * 0.25)
        slide(img, self.kicker, x, y, self.enter(t, 0.05))
        slide(img, self.head, x, y + int(self.H * 0.06), self.enter(t, 0.2, 0.7), 60)
        d = ImageDraw.Draw(img)
        k = ease_in_out((t - 0.9) / 0.8)
        if k > 0:
            yy = y + int(self.H * 0.06) + self.head.height + 18
            d.line([(x, yy), (x + int(self.W * 0.28 * k), yy)], fill=C["orange"], width=10)
        return img


class Chapter(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.num = self.sprite("n", self.s.get("number", "บทที่ 1"), "mono", int(H * 0.03), C["orange"])
        self.title = self.sprite("t", self.s["title"], "display_heavy", int(H * 0.125), C["ink"], max_w=int(W * 0.8), line_gap=1.05)
        self.sub = self.sprite("s", self.s.get("subtitle", ""), "body", int(H * 0.036), C["muted"], max_w=int(W * 0.7)) if self.s.get("subtitle") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        x = self.m + self.drift(t) // 3
        y = int(self.H * 0.30)
        slide(img, self.num, x, y, self.enter(t))
        slide(img, self.title, x, y + int(self.H * 0.06), self.enter(t, 0.15, 0.6), 50)
        ly = y + int(self.H * 0.06) + self.title.height + 34
        dimension_line(d, x, x + int(self.W * 0.55), ly, (t - 0.5) / 0.9, C["ink"])
        if self.sub:
            slide(img, self.sub, x, ly + 36, self.enter(t, 0.9))
        return img


class Year(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.cap = self.sprite("c", self.s.get("caption", ""), "heading", int(H * 0.056), C["ink"], max_w=int(W * 0.62)) if self.s.get("caption") else None
        self.tag = self.sprite("g", self.s.get("tag", ""), "mono", int(H * 0.034), C["orange"]) if self.s.get("tag") else None
        self.yf = font("display_heavy", int(H * 0.36))

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        y1 = int(self.s["year"]) if str(self.s["year"]).isdigit() else None
        y0 = int(self.s.get("from_year", y1 - 12 if y1 else 0)) if y1 else None
        if y1:
            k = ease_out(t / 1.1)
            shown = str(round(y0 + (y1 - y0) * k))
        else:
            shown = str(self.s["year"])
        x = self.m - self.drift(t) // 4
        y = int(self.H * 0.16)
        # last digit in orange: the "chapter" being written
        head, last = shown[:-1], shown[-1]
        d.text((x, y), head, font=self.yf, fill=C["ink"])
        hw = text_size(head, self.yf)[0] if head else 0
        d.text((x + hw + int(self.H * 0.012), y), last, font=self.yf, fill=C["orange"])
        by = y + int(self.H * 0.43)
        if self.tag:
            slide(img, self.tag, x + 6, by, self.enter(t, 0.6))
        if self.cap:
            slide(img, self.cap, x + 6, by + int(self.H * 0.05), self.enter(t, 0.75))
        return img


class Fact(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.label_s = self.sprite("l", self.s.get("label", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("label") else None
        self.head = self.sprite("h", self.s["headline"], "display", int(H * 0.092), C["ink"], max_w=int(W * 0.72), line_gap=1.08)
        self.body = self.sprite("b", self.s.get("body", ""), "body", int(H * 0.044), C["ink"], max_w=int(W * 0.6)) if self.s.get("body") else None
        self.note = self.sprite("n", self.s.get("note", ""), "mono", int(H * 0.03), C["muted"], max_w=int(W * 0.6)) if self.s.get("note") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        x, y = self.m + self.drift(t) // 3, int(self.H * 0.22)
        if self.label_s:
            slide(img, self.label_s, x, y, self.enter(t))
        hy = y + int(self.H * 0.055)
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
        H, W = self.H, self.W
        self.q = self.sprite("q", self.s["quote"], "heading", int(H * 0.085), C["ink"], max_w=int(W * 0.7), line_gap=1.15)
        self.by = self.sprite("a", "— " + self.s.get("by", ""), "mono", int(H * 0.026), C["muted"])
        self.mark = self.sprite("m", "“", "display_heavy", int(H * 0.3), C["orange"])

    def draw(self, t, dur):
        img = self.base()
        x, y = self.m + int(self.W * 0.05), int(self.H * 0.28)
        paste_alpha(img, self.mark, (x - int(self.W * 0.075), y - int(self.H * 0.24)), self.enter(t, 0, 0.4))
        slide(img, self.q, x + self.drift(t) // 4, y, self.enter(t, 0.15, 0.7), 40)
        slide(img, self.by, x, y + self.q.height + 40, self.enter(t, 0.7))
        return img


class Timeline(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.items = []
        for i, it in enumerate(self.s["items"]):
            self.items.append((self.sprite(f"y{i}", str(it["year"]), "display", int(H * 0.06), C["ink"]),
                               self.sprite(f"l{i}", it["label"], "body", int(H * 0.03), C["ink"], max_w=int(W * 0.17))))
        self.title = self.sprite("t", self.s.get("title", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("title") else None

    def draw(self, t, dur):
        img = self.base()
        d = ImageDraw.Draw(img)
        n = len(self.items)
        x0, x1, y = self.m, self.W - self.m, int(self.H * 0.48)
        if self.title:
            slide(img, self.title, x0, int(self.H * 0.2), self.enter(t))
        span = max(0.8, min(dur - 0.8, n * 0.9))
        k = ease_in_out(t / span)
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
        H, W = self.H, self.W
        self.cap = self.sprite("c", self.s.get("caption", ""), "heading", int(H * 0.05), C["ink"], max_w=int(W * 0.36)) if self.s.get("caption") else None
        self.label_s = self.sprite("l", self.s.get("label", ""), "mono", int(H * 0.026), C["orange"]) if self.s.get("label") else None
        self.lf = font("mono", int(H * 0.024))

    def draw(self, t, dur):
        img = self.base()
        bw, bh = int(self.W * 0.5), int(self.H * 0.62)
        prog = t / max(1.2, min(dur * 0.55, 3.0))
        br = brick_drawing(bw, bh, prog, self.s.get("view", "top"), int(self.s.get("tubes", 3)),
                           self.s.get("highlight", False))
        bx = int(self.W * 0.45) + self.drift(t) // 4
        img.alpha_composite(br, (bx, int(self.H * 0.14)))
        d = ImageDraw.Draw(img)
        dimension_line(d, bx + bw * 0.08, bx + bw * 0.92, int(self.H * 0.14) + bh * 0.86,
                       (t - 1.0) / 0.8, C["ink"], self.s.get("dim", ""), self.lf)
        x = self.m
        if self.label_s:
            slide(img, self.label_s, x, int(self.H * 0.3), self.enter(t, 0.2))
        if self.cap:
            slide(img, self.cap, x, int(self.H * 0.35), self.enter(t, 0.35))
        return img


class Stat(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.num = self.sprite("n", self.s["value"], "display_heavy", int(H * 0.24), C["orange"])
        self.lab = self.sprite("l", self.s["label"], "heading", int(H * 0.06), C["ink"], max_w=int(W * 0.6))

    def draw(self, t, dur):
        img = self.base()
        x, y = self.m + self.drift(t) // 4, int(self.H * 0.22)
        slide(img, self.num, x, y, self.enter(t, 0, 0.6), 60)
        slide(img, self.lab, x + 8, y + int(self.num.height * 0.62), self.enter(t, 0.35))
        return img


class Outro(Scene):
    def prepare(self):
        H, W = self.H, self.W
        self.logo = logo_badge(int(H * 0.36))
        self.next = self.sprite("n", self.s.get("next", ""), "heading", int(H * 0.045), C["ink"], max_w=int(W * 0.48)) if self.s.get("next") else None
        self.cta = self.sprite("c", self.s.get("cta", "กดติดตาม Brand Chapter One"), "display", int(H * 0.055), C["ink"], max_w=int(W * 0.5))
        self.kick = self.sprite("k", "NEXT CHAPTER", "mono", int(H * 0.026), C["orange"])

    def draw(self, t, dur):
        img = self.base()
        k = self.enter(t, 0, 0.7)
        lx = int(self.W * 0.62)
        paste_alpha(img, self.logo, (lx, int(self.H * 0.28) + (1 - k) * 30), k)
        x = self.m
        slide(img, self.cta, x, int(self.H * 0.30), self.enter(t, 0.2))
        if self.next:
            slide(img, self.kick, x, int(self.H * 0.48), self.enter(t, 0.5))
            slide(img, self.next, x, int(self.H * 0.52), self.enter(t, 0.6))
        return img


TYPES = {"cold_open": ColdOpen, "chapter": Chapter, "year": Year, "fact": Fact, "quote": Quote,
         "timeline": Timeline, "brick": Brick, "stat": Stat, "outro": Outro}


def make_scene(spec, W, H, label):
    return TYPES[spec["type"]](spec, W, H, label)
