"""Private end-to-end check of the Make publisher scenario. Nothing becomes public:
  * Facebook: reads the page's info only (proves the connection and the page are right).
  * YouTube: uploads the latest clip's small copy as PRIVATE with a test title,
    reads its status back, then deletes it.
Run: python -m studio.make_check   (GitHub Actions: control → make_test)"""
from __future__ import annotations

import json
import os
import sys
import time

from .publisher import MakePlatform
from .ticket import Ticket


def main() -> int:
    if not os.environ.get("MAKE_PUBLISHER_WEBHOOK"):
        print(json.dumps({"ok": False, "error": "ยังไม่ได้ตั้ง MAKE_PUBLISHER_WEBHOOK"}, ensure_ascii=False))
        return 1
    out = {}
    fb = MakePlatform("facebook")
    try:
        out["facebook_page"] = fb._call({"action": "fb_info"}).get("page")
    except Exception as e:
        out["facebook_page"] = {"error": str(e)}
    yt = MakePlatform("youtube")
    t = next((t for t in Ticket.all() if (t.stage("edit")["outputs"] or {}).get("video_youtube_upload")), None)
    if not t:
        out["youtube"] = {"error": "ยังไม่มีไฟล์ขนาดเล็กสำหรับ YouTube ให้ทดสอบ"}
    else:
        meta = {"title": f"[ทดสอบระบบ ไม่เผยแพร่] {t.id}", "tags": [],
                "description": "ไฟล์ทดสอบระบบลงคลิปของ Brand Chapter One ตั้งเป็นส่วนตัว และจะถูกลบทันที #make-test"}
        y = {}
        try:
            post = yt.upload(t.stage("edit")["outputs"]["video_youtube_upload"], meta, None)
            y["uploaded"] = post
            time.sleep(5)
            y["status_read_back"] = yt.status(post["id"])
            yt.yt_api("DELETE", "/v3/videos", {"id": post["id"]})
            time.sleep(3)
            y["deleted"] = yt.status(post["id"]) is None   # read back: gone means deleted
            y["private_only"] = post["status"] == "private"
        except Exception as e:
            y["error"] = f"{type(e).__name__}: {e}"
        out["youtube"] = y
    ok = bool(out["facebook_page"] and out["facebook_page"].get("id")) and bool(out["youtube"].get("deleted"))
    out["ok"] = ok
    if ok:   # from now on the publisher uses Make for real (still only for clips the owner approved)
        from .ticket import now_iso, atomic_write_json
        from .publisher import STATE
        atomic_write_json(STATE / "make_ready.json", {"passed_at": now_iso(), "facebook_page": out["facebook_page"],
                                                      "youtube_test_video_deleted": True})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
