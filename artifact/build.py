"""Build the Claude-app office page (artifact/office.html).

It reuses the floor plan, people and cables from dashboard/src/index.html, and reads live
state from the Make data store "BCO Office state" through the viewer's Make connector.
A snapshot of state is embedded as a fallback.

python -m artifact.build
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.dashboard import data_uri  # noqa: E402
from studio.cli import export  # noqa: E402

src = (ROOT / "dashboard/src/index.html").read_text(encoding="utf-8")
css = re.search(r"<style>(.*?)</style>", src, re.S).group(1)
js = src[src.index("const ROLES=["):src.index("function clipCard")]
page = (ROOT / "artifact/office.template.html").read_text(encoding="utf-8")
state = export()
for c in state["clips"]:
    c["history"] = c["history"][-6:]
page = (page.replace("/*OFFICE_CSS*/", css)
            .replace("/*OFFICE_JS*/", js)
            .replace("__LOGO__", data_uri(ROOT / "brand/logo.png", 160, "PNG"))
            .replace("/*SNAPSHOT*/null", json.dumps(state, ensure_ascii=False).replace("<", "\\u003c")))
(ROOT / "artifact/office.html").write_text(page, encoding="utf-8")
print("artifact/office.html", len(page))
