"""Build the Claude-app office page (artifact/office.html).

It reuses the floor plan, people and cables from dashboard/src/index.html and embeds a
snapshot of team state (artifacts cannot fetch the Cloudflare office). Rebuild + republish to refresh.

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
from studio.learning import summary as learning_summary  # noqa: E402

src = (ROOT / "dashboard/src/index.html").read_text(encoding="utf-8")
css = re.search(r"<style>(.*?)</style>", src, re.S).group(1)
js = src[src.index("const ROLES=["):src.index("function clipCard")]
page = (ROOT / "artifact/office.template.html").read_text(encoding="utf-8")
state = export()
state["learning"] = learning_summary()  # Continuous Improvement section (knowledge/)
for c in state["clips"]:
    c["history"] = c["history"][-60:]
page = (page.replace("/*OFFICE_CSS*/", css)
            .replace("/*OFFICE_JS*/", js)
            .replace("__LOGO__", data_uri(ROOT / "brand/logo.png", 160, "PNG"))
            .replace("/*SNAPSHOT*/null", json.dumps(state, ensure_ascii=False).replace("<", "\\u003c")))
(ROOT / "artifact/office.html").write_text(page, encoding="utf-8")
print("artifact/office.html", len(page))
