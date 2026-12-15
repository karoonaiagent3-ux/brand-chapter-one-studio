"""Upload preview videos and thumbnails to the office Worker (stored in D1) and make signed links.

python -m studio.office_media sync      upload what the current clip versions need
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .ticket import Ticket, ROOT, atomic_write_json

OFFICE = os.environ.get("DASHBOARD_URL", "https://bco-office.karoonaiagent3.workers.dev")
CHUNK = 512 * 1024
DONE = ROOT / "state" / "media.json"
TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".png": "image/png"}


def _pw() -> str:
    pw = os.environ.get("OWNER_PASSWORD", "")
    if not pw:
        raise RuntimeError("OWNER_PASSWORD not set")
    return pw


def _hmac(msg: str) -> str:
    return hmac.new(_pw().encode(), msg.encode(), hashlib.sha256).hexdigest()


def signed_url(name: str, title: str = "", days: int = 30) -> str:
    e = int(time.time()) + days * 86400
    q = urllib.parse.urlencode({"e": e, "s": _hmac(f"media:{name}:{e}"), "t": title})
    return f"{OFFICE}/v/{urllib.parse.quote(name)}?{q}"


def _req(method, path, data, ctype):
    r = urllib.request.Request(OFFICE + path, data=data, method=method, headers={
        "Authorization": "Bearer " + _hmac("bco-sync"), "Content-Type": ctype, "User-Agent": "bco-studio"})
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read() or b"{}")


def upload(path: Path, name: str) -> dict:
    data = path.read_bytes()
    q = urllib.parse.quote(name, safe="/")
    parts = (len(data) + CHUNK - 1) // CHUNK
    for i in range(parts):
        _req("PUT", f"/api/sync/media/{q}?i={i}", data[i * CHUNK:(i + 1) * CHUNK], "application/octet-stream")
    _req("POST", f"/api/sync/media/{q}", json.dumps({"type": TYPES[path.suffix], "size": len(data),
                                                    "chunk": CHUNK, "parts": parts}).encode(), "application/json")
    return {"size": len(data), "sha": hashlib.sha256(data).hexdigest()[:16]}


KEEP_DAYS_AFTER_LIVE = 0   # owner's choice (15 Dec 2026): drop videos as soon as the clip is live everywhere;
                           # studio.release_cleanup then deletes the originals from the GitHub release too


def live_since(t: Ticket):
    """When the clip became live on every enabled platform, or None if it is not live everywhere yet."""
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    recs = t.data["publish"]["platforms"]
    times = []
    for name, pc in cfg["platforms"].items():
        if not pc["enabled"]:
            continue
        r = recs.get(name) or {}
        if r.get("status") != "public" or r.get("simulated"):
            return None
        times.append(r.get("publish_at") or r.get("confirmed_at"))
    times = [datetime.fromisoformat(x) for x in times if x]
    return max(times) if times else None


def wanted(t: Ticket) -> list:
    """Office copies this clip still needs: the current version's videos until it is live everywhere."""
    files = list((t.stage("graphics")["outputs"] or {}).get("thumbnails", []))
    ls = live_since(t)
    if ls and datetime.now(timezone.utc) - ls >= timedelta(days=KEEP_DAYS_AFTER_LIVE):
        return files
    eo = t.stage("edit")["outputs"] or {}
    return files + [eo[k] for k in ("video", "video_vertical") if eo.get(k)]


def prune() -> list:
    """Delete office videos nobody needs any more (old versions; clips that are live)."""
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    keep = {n for t in Ticket.all() for n in wanted(t)}
    gone = []
    for name in list(done):
        if name.endswith(".mp4") and name not in keep:
            _req("DELETE", f"/api/sync/media/{urllib.parse.quote(name, safe='/')}", None, "application/json")
            done.pop(name)
            gone.append(name)
    atomic_write_json(DONE, done)
    return gone


def sync() -> list:
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    out = []
    for t in Ticket.all():
        if t.data["status"] in ("archived",):
            continue
        files = wanted(t)
        for name in files:
            p = ROOT / name
            if name in done:
                continue
            if not p.exists() and name.endswith(".mp4"):   # videos live in the GitHub release, not in git
                p.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(["gh", "release", "download", f"content-{t.id}", "-p", p.name, "-D", str(p.parent), "--clobber"], check=True)
            if not p.exists():
                continue
            done[name] = upload(p, name)
            out.append(name)
    atomic_write_json(DONE, done)
    return out


def verify() -> dict:
    """Open each clip's signed link the way a phone would (range request) and report what came back."""
    res = {}
    for t in Ticket.all():
        if live_since(t):   # live clips have no office copy any more
            continue
        eo = t.stage("edit")["outputs"] or {}
        for key in ("video", "video_vertical"):
            video = eo.get(key)
            if not video:
                continue
            url = signed_url(video, "check", days=1)
            page = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30)
            murl = url.replace("/v/", "/m/", 1)
            r = urllib.request.urlopen(urllib.request.Request(murl, headers={"Range": "bytes=0-1023", "User-Agent": "Mozilla/5.0"}), timeout=30)
            body = r.read()
            res[f"{t.id}:{key}"] = {"page": page.status, "video": r.status, "content_range": r.headers.get("content-range"),
                                    "bytes": len(body), "mp4": body[4:8] == b"ftyp"}
    return res


if __name__ == "__main__":
    if not os.environ.get("OWNER_PASSWORD"):
        print("OWNER_PASSWORD not set: media sync skipped"); sys.exit(0)
    removed = prune()   # first, so a failed upload never keeps old videos in the office
    out = {"removed": removed, "uploaded": sync(), "check": verify()}
    print(json.dumps(out, ensure_ascii=False))
    if out["check"] and all(v["video"] == 206 and v["mp4"] for v in out["check"].values()):
        Path("/tmp/media_ok").write_text("1")
