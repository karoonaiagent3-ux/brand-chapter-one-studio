"""Publisher & Channel Manager.

Rules this module enforces:
  * Publishes only the exact render version that passed script review, final
    fact-check, final QC and the Executive Producer (Ticket.publish_gate).
  * Draft mode / Auto Publish OFF: nothing is sent; the clip waits for the owner.
  * Idempotent: an attempt is written to the ticket *before* calling the platform.
    If a call times out or the result is unclear, the next run first searches the
    platform for the clip's marker (e.g. "#BCO-001r3") and only uploads if no post exists.
  * "published" is recorded only after the platform itself confirms status + URL.
  * Stopping Auto Publish freezes the queue and tries to cancel every post already
    scheduled on a platform, recording the real cancel result per post.

Platforms are reached through Make (webhooks to scenarios that hold the YouTube and
Facebook connections), so no platform secrets live in this repo. A file-backed
simulator stands in until the owner connects the accounts in Make.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from .ticket import Ticket, ROOT, BKK, now_iso, atomic_write_json

STATE = ROOT / "state"
CONTROL = STATE / "control.json"


# ------------------------------------------------------------------ control
def control() -> dict:
    if CONTROL.exists():
        return json.loads(CONTROL.read_text(encoding="utf-8"))
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    return {"auto_publish": cfg["mode"]["auto_publish"], "mode": cfg["mode"]["publishing"],
            "queue_paused": False, "history": []}


def save_control(c: dict) -> None:
    atomic_write_json(CONTROL, c)


# ------------------------------------------------------------------ platforms
class PlatformTimeout(Exception):
    pass


class SimulatedPlatform:
    """Stand-in for YouTube/Facebook while accounts aren't connected in Make.
    Can be told to 'time out after committing' to test check-before-retry."""

    def __init__(self, name: str, store: Path | None = None):
        self.name = name
        self.store = store or STATE / f"sim_{name}.json"
        self.fail_next_after_commit = False

    def _load(self):
        return json.loads(self.store.read_text()) if self.store.exists() else {"posts": []}

    def _save(self, d):
        atomic_write_json(self.store, d)

    def find(self, marker: str):
        return next((p for p in self._load()["posts"] if marker in p["description"]), None)

    def upload(self, video: str, meta: dict, publish_at: str | None):
        d = self._load()
        pid = f"sim-{self.name}-{len(d['posts']) + 1:04}"
        post = {"id": pid, "title": meta["title"], "description": meta["description"], "video": video,
                "status": "scheduled" if publish_at else "public", "publish_at": publish_at,
                "url": f"https://sim.local/{self.name}/{pid}", "simulated": True}
        d["posts"].append(post)
        self._save(d)
        if self.fail_next_after_commit:
            self.fail_next_after_commit = False
            raise PlatformTimeout("simulated timeout after the platform accepted the upload")
        return post

    def status(self, post_id: str):
        return next((p for p in self._load()["posts"] if p["id"] == post_id), None)

    def cancel(self, post_id: str):
        d = self._load()
        for p in d["posts"]:
            if p["id"] == post_id and p["status"] == "scheduled":
                p["status"] = "cancelled"
                self._save(d)
                return {"cancelled": True, "status": "cancelled"}
        st = self.status(post_id)
        return {"cancelled": False, "status": st["status"] if st else "not_found"}


class MakePlatform:
    """Calls a Make scenario through its webhook. The scenario answers with a
    Webhook Response module: {"ok":true,"post":{id,status,url,publish_at}}."""

    def __init__(self, name: str):
        self.name = name
        self.url = os.environ.get("MAKE_PUBLISHER_WEBHOOK")
        self.key = os.environ.get("MAKE_WEBHOOK_KEY", "")
        if not self.url:
            raise RuntimeError("ยังไม่ได้ตั้ง MAKE_PUBLISHER_WEBHOOK (ต้องเชื่อม YouTube/Facebook ใน Make ก่อน)")

    def _call(self, payload: dict, timeout=90):
        req = urllib.request.Request(self.url, data=json.dumps({**payload, "platform": self.name}).encode(),
                                     headers={"Content-Type": "application/json", "x-make-apikey": self.key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except TimeoutError as e:
            raise PlatformTimeout(str(e))

    def find(self, marker):
        return self._call({"action": "find", "marker": marker}).get("post")

    def upload(self, video, meta, publish_at):
        return self._call({"action": "upload", "video_url": video, "meta": meta, "publish_at": publish_at},
                          timeout=600)["post"]

    def status(self, post_id):
        return self._call({"action": "status", "post_id": post_id}).get("post")

    def cancel(self, post_id):
        return self._call({"action": "cancel", "post_id": post_id})


def platform(name: str):
    return SimulatedPlatform(name) if os.environ.get("PUBLISH_BACKEND", "simulated") == "simulated" else MakePlatform(name)


# ------------------------------------------------------------------ metadata
def build_meta(t: Ticket, script: dict, platform_name: str) -> dict:
    rv = t.data["versions"]["render"]
    marker = f"#{t.id}r{rv}"
    title = t.data.get("chosen_title") or script["title_options"][0]
    srcs = t.data.get("public_sources", [])
    desc = "\n".join([
        script.get("description", ""),
        "",
        "แหล่งอ้างอิง:",
        *[f"• {s}" for s in srcs],
        "",
        "เสียงบรรยายสร้างด้วย AI · กราฟิกและดนตรีสร้างโดยช่อง",
        f"ช่องนี้ไม่มีส่วนเกี่ยวข้องกับ {script.get('brand', 'แบรนด์ที่กล่าวถึง')}",
        "",
        "#BrandChapterOne #จุดเริ่มต้นของแบรนด์ " + marker,
    ]).strip()
    return {"title": title[:100], "description": desc, "marker": marker,
            "tags": script.get("tags", []), "language": "th",
            "made_for_kids": False, "synthetic_content_label": False}


def next_slot(cfg: dict) -> str:
    hh, mm = map(int, cfg["schedule"]["publish_time_local"].split(":"))
    now = datetime.now(BKK)
    slot = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if slot <= now + timedelta(minutes=20):
        slot += timedelta(days=1)
    return slot.isoformat()


# ------------------------------------------------------------------ publish
def publish(t: Ticket, owner_override: bool = False) -> dict:
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    ctl = control()
    ok, problems = t.publish_gate()
    result = {"content_id": t.id, "sent": False, "problems": problems, "platforms": {}}
    if not ok:
        return result
    if ctl["queue_paused"]:
        result["problems"].append("คิวเผยแพร่ถูกพักโดยเจ้าของ")
        return result
    ov = t.latest_verdict("owner_approval")
    if ov and ov["verdict"] == "APPROVE" and ov["script_version"] == t.data["versions"]["script"] \
            and ov["render_version"] == t.data["versions"]["render"]:
        owner_override = True   # the owner approved this exact version by email; retries keep that approval
    if not (ctl["auto_publish"] or owner_override):
        result["problems"].append("โหมด Draft: รอเจ้าของตอบอีเมลอนุมัติ")
        return result
    if os.environ.get("PUBLISH_BACKEND", "simulated") == "simulated" and not os.environ.get("ALLOW_SIMULATED_PUBLISH"):
        result["problems"].append("ยังไม่ได้เชื่อม YouTube/Facebook ใน Make: เก็บการอนุมัติไว้ จะลงเมื่อเชื่อมเสร็จ")
        return result
    script = json.loads((t.dir / "script.json").read_text(encoding="utf-8"))
    rv = t.data["versions"]["render"]
    eo = t.stage("edit")["outputs"]
    publish_at = next_slot(cfg)
    t.start("publish")
    for name, pc in cfg["platforms"].items():
        if not pc["enabled"]:
            continue
        rec = t.data["publish"]["platforms"].setdefault(name, {"attempts": []})
        meta = build_meta(t, script, name)
        # each platform gets the file made for it: Facebook the 9:16 reframe, YouTube the 16:9 master
        video = eo.get(pc["video_key"], eo["video"]) if pc.get("video_key") else eo["video"]
        if pc.get("video_key") and not eo.get(pc["video_key"]):
            result["problems"].append(f"{name}: ไม่มีไฟล์ {pc['video_key']} ในไฟล์ v{rv}")
            continue
        plat = platform(name)
        if rec.get("post_id") and rec.get("render_version") == rv:
            st = plat.status(rec["post_id"])
            rec.update(status=st["status"] if st else "not_found", checked_at=now_iso())
            result["platforms"][name] = rec
            continue
        # an earlier attempt that never got a clear answer: look before sending again
        if rec["attempts"] and rec["attempts"][-1]["outcome"] in ("sent", "timeout", "error"):
            found = plat.find(meta["marker"])
            rec["attempts"][-1]["checked_before_retry"] = {"at": now_iso(), "found": bool(found)}
            if found:
                rec.update(post_id=found["id"], status=found["status"], url=found["url"],
                           publish_at=found.get("publish_at"), render_version=rv,
                           simulated=found.get("simulated", False), confirmed_at=now_iso())
                t.log("publisher", "found_existing_post", f"{name}: พบโพสต์เดิม {found['id']} ไม่ส่งซ้ำ")
                t.save()
                result["platforms"][name] = rec
                continue
        attempt = {"at": now_iso(), "render_version": rv, "marker": meta["marker"], "outcome": "sent"}
        rec["attempts"].append(attempt)
        t.save()  # write intent first: a crash after this point is recovered by the check above
        try:
            post = plat.upload(video, meta, publish_at)
            attempt["outcome"] = "accepted"
            rec.update(post_id=post["id"], status=post["status"], url=post["url"], publish_at=post.get("publish_at"),
                       render_version=rv, simulated=post.get("simulated", False), confirmed_at=now_iso())
        except PlatformTimeout as e:
            attempt["outcome"] = "timeout"
            attempt["error"] = str(e)
            t.log("publisher", "publish_unclear", f"{name}: หมดเวลา จะตรวจว่ามีโพสต์แล้วหรือยังก่อนส่งซ้ำ")
        except Exception as e:
            attempt["outcome"] = "error"
            attempt["error"] = str(e)
        t.save()
        result["platforms"][name] = rec
    states = [r.get("status") for r in t.data["publish"]["platforms"].values()]
    if states and all(s in ("public", "scheduled") for s in states):
        t.data["status"] = "published" if all(s == "public" for s in states) else "queued"
        t.complete("publish", {"platforms": {k: {kk: v.get(kk) for kk in ("post_id", "status", "url", "simulated")}
                                             for k, v in t.data["publish"]["platforms"].items()}})
    t.save()
    result["sent"] = True
    return result


def stop_auto_publish(by: str = "owner") -> dict:
    """Owner pressed STOP: freeze the queue, then try to cancel everything already
    scheduled on the platforms and report the real outcome for each post."""
    ctl = control()
    ctl.update(auto_publish=False, queue_paused=True)
    ctl["history"].append({"at": now_iso(), "by": by, "action": "stop_auto_publish"})
    save_control(ctl)
    report = []
    for t in Ticket.all():
        for name, rec in t.data["publish"]["platforms"].items():
            if rec.get("status") == "scheduled" and rec.get("post_id"):
                res = platform(name).cancel(rec["post_id"])
                rec.update(status=res.get("status", rec["status"]), cancel_result=res, checked_at=now_iso())
                t.log("publisher", "cancel_scheduled", f"{name} {rec['post_id']}: {res}")
                t.save()
                report.append({"content_id": t.id, "platform": name, "post_id": rec["post_id"],
                               "publish_at": rec.get("publish_at"), "cancelled": res.get("cancelled"),
                               "status_now": res.get("status")})
    ctl["last_stop_report"] = report
    save_control(ctl)
    return {"queue_paused": True, "scheduled_on_platforms": report}


def set_auto_publish(on: bool, by: str = "owner") -> dict:
    if not on:
        return stop_auto_publish(by)
    ctl = control()
    ctl.update(auto_publish=True, queue_paused=False, mode="auto")
    ctl["history"].append({"at": now_iso(), "by": by, "action": "start_auto_publish"})
    save_control(ctl)
    return {"auto_publish": True}
