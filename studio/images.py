"""Photos for "photo" scenes, from Wikimedia Commons only, with licences we can use.

A photo scene names a Commons file ("file": "File:Name.jpg") or a search ("search": "words").
This step (run before render, in GitHub Actions) downloads a 1600 px copy to
content/<ID>/images/<segment>.jpg and records who made it and under which licence in
content/<ID>/images/credits.json. That file feeds the on-screen credit line, the video description
and QC's rights check. Licences accepted: public domain, CC0, CC BY, CC BY-SA. Anything else is
skipped, and a photo scene left without a usable image is held at QC.

  python -m studio.images content/BCO-002
"""
from __future__ import annotations
import html, json, re, sys, urllib.parse, urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "BrandChapterOneStudio/1.0 (automated video build; github actions)"}
OK = re.compile(r"^(public domain|pd\b|pd-|cc0|cc[ -]by(-sa)?[ -]?\d)", re.I)


def _get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read())


def _plain(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def info(title: str) -> dict | None:
    d = _get({"action": "query", "titles": title, "prop": "imageinfo",
              "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1600})
    pages = d.get("query", {}).get("pages", [])
    if not pages or "imageinfo" not in pages[0]:
        return None
    ii = pages[0]["imageinfo"][0]
    md = ii.get("extmetadata", {})
    lic = _plain(md.get("LicenseShortName", {}).get("value", ""))
    return {"file": pages[0]["title"], "page": ii.get("descriptionurl"), "thumb": ii.get("thumburl") or ii.get("url"),
            "mime": ii.get("mime"), "width": ii.get("width", 0), "height": ii.get("height", 0),
            "license": lic, "license_url": _plain(md.get("LicenseUrl", {}).get("value", "")),
            "artist": _plain(md.get("Artist", {}).get("value", ""))[:120] or "Unknown author",
            "usable": bool(OK.match(lic))}


def search(q: str, n: int = 12) -> list[dict]:
    d = _get({"action": "query", "list": "search", "srsearch": q + " filetype:bitmap", "srnamespace": 6, "srlimit": n})
    out = []
    for hit in d.get("query", {}).get("search", []):
        i = info(hit["title"])
        if i and i["usable"] and i["mime"] in ("image/jpeg", "image/png") and max(i["width"], i["height"]) >= 800:
            out.append(i)
    return out


def fetch(cdir: Path) -> dict:
    script = json.loads((cdir / "script.json").read_text(encoding="utf-8"))
    idir = cdir / "images"; idir.mkdir(exist_ok=True)
    cpath = idir / "credits.json"
    credits = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else {}
    report = {}
    used = {c["file"] for c in credits.values()}
    for seg in script["segments"]:
        sc = seg.get("scene") or {}
        if sc.get("type") != "photo":
            continue
        want = sc.get("file") or ("search:" + sc.get("search", ""))
        dst = idir / f"{seg['id']}.jpg"
        if dst.exists() and credits.get(seg["id"], {}).get("wanted") == want:
            report[seg["id"]] = "kept"; continue
        pick = None
        if sc.get("file"):
            i = info(sc["file"] if sc["file"].startswith("File:") else "File:" + sc["file"])
            pick = i if i and i["usable"] else None
            if i and not i["usable"]:
                report[seg["id"]] = f"licence not usable: {i['license']}"
        if not pick and sc.get("search"):
            hits = [h for h in search(sc["search"]) if h["file"] not in used]
            pick = hits[0] if hits else None
        if not pick:
            report.setdefault(seg["id"], "no usable image"); credits.pop(seg["id"], None); continue
        req = urllib.request.Request(pick["thumb"], headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        from PIL import Image
        import io
        Image.open(io.BytesIO(raw)).convert("RGB").save(dst, "JPEG", quality=88)
        credits[seg["id"]] = {**{k: pick[k] for k in ("file", "page", "license", "license_url", "artist")}, "wanted": want}
        used.add(pick["file"])
        report[seg["id"]] = pick["file"]
    cpath.write_text(json.dumps(credits, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def credit_line(c: dict) -> str:
    return f"{c['artist']} · {c['license']} · Wikimedia Commons"


if __name__ == "__main__":
    print(json.dumps(fetch(Path(sys.argv[1])), ensure_ascii=False, indent=1))
