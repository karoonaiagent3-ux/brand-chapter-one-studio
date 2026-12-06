"""Command line used by the agents, GitHub Actions and the dashboard bridge.

  python -m studio.cli status                       # every ticket, stage, owner, blockers
  python -m studio.cli verdict ID GATE VERDICT --role R --evidence FILE [--note ...]
  python -m studio.cli approve ID                   # Executive Producer approval (same versions)
  python -m studio.cli pause ID "reason"            # owner: pause one clip
  python -m studio.cli resume ID
  python -m studio.cli send-back ID STAGE "note"    # owner/EP: send back for rework
  python -m studio.cli exception ID "reason"        # owner: approve a special case (logged)
  python -m studio.cli auto-publish on|off          # owner only (from the dashboard)
  python -m studio.cli publish ID [--owner-approved]
  python -m studio.cli apply-commands FILE.json     # commands queued from the dashboard
  python -m studio.cli export                       # state JSON for the dashboard
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ticket import Ticket, ROOT, now_iso, STAGE_NAMES
from . import publisher

OWNER_ONLY = {"auto-publish", "exception", "raise-budget", "change-account"}


def export() -> dict:
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    ctl = publisher.control()
    clips = []
    for t in Ticket.all():
        d = t.data
        active = [s for s in STAGE_NAMES if d["stages"][s]["status"] in ("in_progress", "revise", "hold")]
        nxt = t.next_stages()
        rv = d["versions"]["render"]
        qc = None
        for gate in ("final_qc", "final_factcheck", "script_review", "approval", "owner_approval"):
            v = t.latest_verdict(gate)
            if v:
                (qc := qc or {})[gate] = {"verdict": v["verdict"], "render_version": v["render_version"],
                                          "script_version": v["script_version"], "at": v["at"]}
        gate_ok, problems = t.publish_gate()
        clips.append({
            "content_id": t.id, "title": d["title"], "status": d["status"], "hold_reason": d["hold_reason"],
            "versions": d["versions"],
            "stages": {s: {"status": d["stages"][s]["status"], "owner": d["stages"][s]["owner"],
                           "note": d["stages"][s]["note"]} for s in STAGE_NAMES},
            "working_now": [{"stage": s, "owner": d["stages"][s]["owner"]} for s in active] or
                           [{"stage": s, "owner": d["stages"][s]["owner"], "waiting": True} for s in nxt],
            "verdicts": qc or {}, "publish_gate": {"ok": gate_ok, "problems": problems},
            "budget": d["budget"], "usage": d.get("usage", {}),
            "publish": d["publish"]["platforms"],
            "files": {s: d["stages"][s]["outputs"] for s in ("edit", "graphics") if d["stages"][s]["outputs"]},
            "history": d["history"][-40:],
            "email_approval": {k: (d.get("owner_approval_request") or {}).get(k) for k in
                               ("sent_at", "render_version", "answered")} if d.get("owner_approval_request") else None,
        })
    return {"generated_at": now_iso(), "channel": cfg["channel"], "mode": cfg["mode"]["publishing"],
            "control": ctl, "schedule": cfg["schedule"],
            "posts_per_day": cfg["schedule"]["long_form_per_day"],
            "platforms_enabled": [k for k, x in cfg["platforms"].items() if x["enabled"]], "budget_caps": cfg["budget"], "clips": clips,
            "notifications": cfg["notifications"]}


def apply(cmd: dict) -> dict:
    """A command from the dashboard: {"id","action","content_id"?, ..., "by":"owner"}."""
    a, by = cmd["action"], cmd.get("by", "unknown")
    if a in OWNER_ONLY and by != "owner":
        return {"id": cmd.get("id"), "ok": False, "error": "เฉพาะเจ้าของสั่งได้"}
    if a == "auto-publish":
        return {"id": cmd.get("id"), "ok": True, "result": publisher.set_auto_publish(cmd["on"], by)}
    t = Ticket.load(cmd["content_id"])
    if a == "pause":
        t.data["status"] = "hold"
        t.data["hold_reason"] = {"stage": "owner", "reason": cmd.get("reason", "เจ้าของสั่งพัก"), "at": now_iso(), "options": []}
        t.log(by, "paused", cmd.get("reason", ""))
    elif a == "resume":
        t.data["status"] = "active"
        t.data["hold_reason"] = None
        t.log(by, "resumed")
    elif a == "send-back":
        t.save()
        touched = t.reopen(cmd["stage"], cmd.get("note", ""), by)
        return {"id": cmd.get("id"), "ok": True, "reopened": touched}
    elif a == "exception":
        t.record_verdict("owner", "exception", "APPROVE", cmd.get("reason", ""))
        t.log(by, "owner_exception", cmd.get("reason", ""))
    elif a == "approve-publish":
        t.save()
        return {"id": cmd.get("id"), "ok": True, "result": publisher.publish(t, owner_override=True)}
    else:
        return {"id": cmd.get("id"), "ok": False, "error": f"ไม่รู้จักคำสั่ง {a}"}
    t.save()
    return {"id": cmd.get("id"), "ok": True}


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("export")
    v = sub.add_parser("verdict")
    v.add_argument("id"); v.add_argument("gate"); v.add_argument("verdict")
    v.add_argument("--role", required=True); v.add_argument("--evidence", default=""); v.add_argument("--note", action="append")
    v.add_argument("--complete", action="store_true")
    for name in ("approve", "resume"):
        sub.add_parser(name).add_argument("id")
    p = sub.add_parser("pause"); p.add_argument("id"); p.add_argument("reason")
    s = sub.add_parser("send-back"); s.add_argument("id"); s.add_argument("stage"); s.add_argument("note")
    e = sub.add_parser("exception"); e.add_argument("id"); e.add_argument("reason")
    ao = sub.add_parser("auto-publish"); ao.add_argument("state", choices=["on", "off"])
    pb = sub.add_parser("publish"); pb.add_argument("id"); pb.add_argument("--owner-approved", action="store_true")
    ac = sub.add_parser("apply-commands"); ac.add_argument("file")
    a = ap.parse_args(argv)

    if a.cmd == "status":
        for c in export()["clips"]:
            print(f"{c['content_id']}  [{c['status']}]  {c['title']}  v(script {c['versions']['script']}, render {c['versions']['render']})")
            for w in c["working_now"]:
                print(f"   {'รอ' if w.get('waiting') else 'กำลังทำ'}: {w['stage']} → {w['owner']}")
            if not c["publish_gate"]["ok"]:
                print("   ยังเผยแพร่ไม่ได้: " + "; ".join(c["publish_gate"]["problems"]))
    elif a.cmd == "export":
        print(json.dumps(export(), ensure_ascii=False, indent=1))
    elif a.cmd == "verdict":
        t = Ticket.load(a.id)
        t.record_verdict(a.role, a.gate, a.verdict, a.evidence, a.note)
        if a.complete and a.verdict in ("PASS", "APPROVE"):
            t.complete(a.gate, {"evidence": a.evidence})
        elif a.verdict in ("REVISE", "HOLD"):
            t.block(a.gate, a.verdict, "; ".join(a.note or []) or a.evidence, actor=a.role)
    elif a.cmd == "approve":
        t = Ticket.load(a.id)
        pending = [g for g in ("final_factcheck", "final_qc") if t.stage(g)["status"] != "done"]
        if pending:
            sys.exit(f"ยังอนุมัติไม่ได้: {pending} ยังไม่ผ่าน")
        t.start("approval")
        t.record_verdict("executive_producer", "approval", "APPROVE", "QC และ Fact-check ผ่านครบในเวอร์ชันเดียวกัน")
        ok, probs = t.publish_gate()
        if not ok:
            t.block("approval", "HOLD", "; ".join(probs), actor="executive_producer")
            sys.exit("; ".join(probs))
        t.data["status"] = "approved"
        t.complete("approval", {"render_version": t.data["versions"]["render"]})
    elif a.cmd in ("pause", "resume", "send-back", "exception"):
        cmd = {"action": a.cmd, "content_id": a.id, "by": "owner"}
        cmd.update({k: getattr(a, k) for k in ("reason", "stage", "note") if hasattr(a, k)})
        print(json.dumps(apply(cmd), ensure_ascii=False))
    elif a.cmd == "auto-publish":
        print(json.dumps(publisher.set_auto_publish(a.state == "on", "owner"), ensure_ascii=False, indent=1))
    elif a.cmd == "publish":
        print(json.dumps(publisher.publish(Ticket.load(a.id), a.owner_approved), ensure_ascii=False, indent=1))
    elif a.cmd == "apply-commands":
        cmds = json.loads(Path(a.file).read_text(encoding="utf-8"))
        print(json.dumps([apply(c) for c in cmds], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
