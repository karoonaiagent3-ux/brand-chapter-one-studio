"""Build the dashboard page.

python -m studio.dashboard snapshot   -> dashboard/snapshot.html (state + images embedded, read-only)
python -m studio.dashboard state      -> dashboard/state.json (what the Cloudflare worker serves)
"""
from __future__ import annotations

import base64
import io
import json
import sys

from PIL import Image

from .cli import export
from .ticket import ROOT

DASH = ROOT / "dashboard"


def data_uri(path, max_w=640, fmt="JPEG"):
    im = Image.open(path).convert("RGB" if fmt == "JPEG" else "RGBA")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, fmt, quality=82) if fmt == "JPEG" else im.save(buf, fmt)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()


def snapshot():
    state = export()
    assets = {}
    for c in state["clips"]:
        for p in c["files"].get("graphics", {}).get("thumbnails", []):
            assets[p] = data_uri(ROOT / p)
    html = (DASH / "src" / "index.html").read_text(encoding="utf-8")
    html = html.replace("__LOGO__", data_uri(ROOT / "brand" / "logo.png", 96, "PNG"))
    inject = ("<script>window.__STATE__=" + json.dumps(state, ensure_ascii=False) +
              ";window.__ASSETS__=" + json.dumps(assets) +
              ";window.__ASSET__=p=>window.__ASSETS__[p]||'';</script>")
    html = html.replace("<script>\nconst STAGES", inject + "\n<script>\nconst STAGES", 1)
    out = DASH / "snapshot.html"
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["state"]:
        (DASH / "state.json").write_text(json.dumps(export(), ensure_ascii=False), encoding="utf-8")
    else:
        print(snapshot())
