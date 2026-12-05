"""Art Director: two cover options per episode (1280x720), readable on a phone.

python -m studio.thumbnail content/<ID>
Reads script.json -> "thumbnails": [{"id","big","small","style"}]
Styles: "statement" (huge claim + brick drawing), "year" (giant year + claim)
Also writes a 320px preview to check legibility at the size a phone feed shows.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from .design import C, font, text_sprite, paper, brick_drawing, logo_badge, wrap, text_size

W, H = 1280, 720


def tag(d, x, y, txt, size=30):
    f = font("heading", size)
    tw, th = text_size(txt, f)
    d.rectangle([x, y, x + tw + 36, y + size * 1.55], fill=C["orange"])
    d.text((x + 18, y + size * 0.12), txt, font=f, fill=C["white"])


def statement(spec):
    im = paper(W, H, "").copy()
    d = ImageDraw.Draw(im)
    br = brick_drawing(int(W * 0.40), int(H * 0.62), 1.0, "top")
    bx, by = int(W * 0.585), int(H * 0.06)
    im.alpha_composite(br, (bx, by))
    # one stud in brand orange: the "first piece"
    bw, bh = W * 0.40 * 0.84, H * 0.62 * 0.46
    x0, y0 = bx + (W * 0.40 - bw) / 2, by + H * 0.62 * 0.28
    r = bh * 0.17
    cx, cy = x0 + bw * 0.125, y0 + bh * 0.25
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=C["orange"])
    big = text_sprite(spec["big"], "display_heavy", 118, C["ink"], max_w=int(W * 0.54), line_gap=0.98)
    im.alpha_composite(big, (64, int(H * 0.5 - big.height / 2) - 20))
    tag(d, 64, int(H * 0.5 + big.height / 2) + 4, spec["small"], 38)
    lg = logo_badge(120)
    im.alpha_composite(lg, (W - 150, H - 150))
    d.rectangle([0, 0, W, 10], fill=C["orange"])
    return im


def year(spec):
    im = Image.new("RGBA", (W, H), C["ink"] + (255,))
    d = ImageDraw.Draw(im)
    step = 48
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=(40, 40, 40, 255), width=1)
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=(40, 40, 40, 255), width=1)
    yf = font("display_heavy", 270)
    yr = str(spec.get("year", ""))
    d.text((56, 0), yr[:-1], font=yf, fill=C["paper"])
    d.text((56 + text_size(yr[:-1], yf)[0] + 10, 0), yr[-1:], font=yf, fill=C["orange"])
    big = text_sprite(spec["big"], "display_heavy", 96, C["white"], max_w=int(W * 0.86), line_gap=0.98)
    by = H - 70 - 60 - big.height
    im.alpha_composite(big, (64, by))
    tag(d, 64, by + big.height + 4, spec["small"], 34)
    lg = logo_badge(120)
    im.alpha_composite(lg, (W - 150, 40))
    return im


STYLES = {"statement": statement, "year": year}


def main():
    cdir = Path(sys.argv[1]).resolve()
    script = json.loads((cdir / "script.json").read_text(encoding="utf-8"))
    out = cdir / "thumbnails"
    out.mkdir(exist_ok=True)
    made = []
    for spec in script["thumbnails"]:
        im = STYLES[spec["style"]](spec).convert("RGB")
        p = out / f"{cdir.name}-thumb-{spec['id']}.jpg"
        im.save(p, quality=92)
        im.resize((320, 180), Image.LANCZOS).save(out / f"{cdir.name}-thumb-{spec['id']}-phone.jpg", quality=90)
        made.append(str(p))
    print(json.dumps(made, ensure_ascii=False))


if __name__ == "__main__":
    main()
