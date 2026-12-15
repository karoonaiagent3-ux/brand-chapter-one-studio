"""Delete rendered videos of clips that are live, so they stop using storage.

Owner's choice (15 Dec 2026): once a clip is public on every enabled platform, its
.mp4 files are deleted from the GitHub release `content-<ID>`. Subtitles (.srt),
scripts, research, rights, captions, thumbnails and contact sheets stay.

A clip is skipped unless all of these hold:
  - the ticket status is "published"
  - every enabled platform reports status "public" for real (not simulated)
  - the ticket's current render version is not newer than the version that was posted
    (a newer render means someone is working on a fix that has not gone out yet)

python -m studio.release_cleanup            delete
python -m studio.release_cleanup --dry-run  only list what would go
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime

from .office_media import live_since
from .ticket import Ticket, ROOT, BKK, atomic_write_json

LOG = ROOT / "state" / "release_cleanup.json"


def _repo() -> str:
    return os.environ.get("GITHUB_REPOSITORY", "karoonaiagent3-ux/brand-chapter-one-studio")


def _gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout


def eligible(t: Ticket) -> bool:
    if t.data.get("status") != "published" or live_since(t) is None:
        return False
    posted = [p.get("render_version") for p in t.data["publish"]["platforms"].values() if p.get("render_version")]
    current = (t.data.get("versions") or {}).get("render")
    return bool(posted) and (current is None or current <= min(posted))


def release_videos(cid: str) -> list:
    try:
        rel = json.loads(_gh(f"repos/{_repo()}/releases/tags/content-{cid}"))
    except subprocess.CalledProcessError:
        return []
    return [a for a in rel.get("assets", []) if a["name"].lower().endswith(".mp4")]


def run(dry: bool = False) -> dict:
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    out = {"deleted": [], "freed_bytes": 0, "skipped": []}
    for t in Ticket.all():
        if not eligible(t):
            out["skipped"].append(t.id)
            continue
        for a in release_videos(t.id):
            if not dry:
                _gh("-X", "DELETE", f"repos/{_repo()}/releases/assets/{a['id']}")
                log.setdefault(t.id, []).append({"name": a["name"], "size": a["size"],
                                                 "deleted_at": datetime.now(BKK).isoformat(timespec="seconds")})
            out["deleted"].append(a["name"])
            out["freed_bytes"] += a["size"]
    if not dry:
        atomic_write_json(LOG, log)
    return out


if __name__ == "__main__":
    print(json.dumps(run(dry="--dry-run" in sys.argv), ensure_ascii=False, indent=1))
