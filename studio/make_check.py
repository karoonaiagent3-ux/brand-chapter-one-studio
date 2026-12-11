"""Private end-to-end check of the publisher connection. Nothing becomes public:
  * Facebook: reads the page's info only (proves the token and the page are right).
  * YouTube: uploads the latest clip's small copy as PRIVATE with a test title,
    reads its status back, then deletes it.
Run: python -m studio.publish_check   (direct: GitHub secrets; GitHub Actions: control → publish_test)
     python -m studio.make_check      (old Make scenario; control → make_test)
A pass writes state/direct_ready.json (or make_ready.json), which switches the publisher over."""
from __future__ import annotations

import json
import os
import sys
import time

from .publisher import MakePlatform, DirectPlatform, direct_creds
from .ticket import Ticket


def run(cls, ready_file: str) -> int:
    if cls is MakePlatform and not os.environ.get("MAKE_PUBLISHER_WEBHOOK"):
        print(json.dumps({"ok": False, "error": "ยังไม่ได้ตั้ง MAKE_PUBLISHER_WEBHOOK"}, ensure_ascii=False))
        return 1
    if cls is DirectPlatform and not direct_creds():
        missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN", "FB_PAGE_TOKEN") if not os.environ.get(k)]
        print(json.dumps({"ok": False, "error": f"ยังไม่ได้ตั้ง secret: {', '.join(missing)}"}, ensure_ascii=False))
        return 1
    out = {"backend": "direct" if cls is DirectPlatform else "make"}
    try:
        fb = cls("facebook")
        out["facebook_page"] = fb._call({"action": "fb_info"}).get("page")
    except Exception as e:
        out["facebook_page"] = {"error": str(e)}
    t = next((t for t in Ticket.all() if (t.stage("edit")["outputs"] or {}).get("video_youtube_upload")), None)
    if not t:
        out["youtube"] = {"error": "ยังไม่มีไฟล์ขนาดเล็กสำหรับ YouTube ให้ทดสอบ"}
    else:
        meta = {"title": f"[ทดสอบระบบ ไม่เผยแพร่] {t.id}", "tags": [],
                "description": "ไฟล์ทดสอบระบบลงคลิปของ Brand Chapter One ตั้งเป็นส่วนตัว และจะถูกลบทันที #publish-test"}
        y = {}
        try:
            yt = cls("youtube")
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
    if ok:   # from now on the publisher uses this route for real (still only for clips the owner approved)
        from .ticket import now_iso, atomic_write_json
        from .publisher import STATE
        atomic_write_json(STATE / ready_file, {"passed_at": now_iso(), "facebook_page": out["facebook_page"],
                                               "youtube_test_video_deleted": True})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def main() -> int:
    return run(MakePlatform, "make_ready.json")


if __name__ == "__main__":
    sys.exit(main())
