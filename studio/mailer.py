"""Owner approval by email (Gmail, free).

Flow
1. A clip passes Fact-check, Final QC and the EP's approval for one exact version.
2. request_approvals() emails the owner from the studio Gmail account to itself:
   subject "[BCO] ขออนุมัติ BCO-001 r1 ..." with a one-time code bound to that
   script/render version.
3. The owner replies "อนุมัติ" (or "ไม่อนุมัติ <เหตุผล>", or later "ยกเลิก").
4. check_replies() reads the account's *Sent* folder over IMAP. A message can only be in
   Sent if someone signed in to the owner's account sent it, so a forged From header from
   outside never counts. The reply must answer our exact Message-ID, and the clip must still
   be on the version the code was issued for.
5. "อนุมัติ" -> owner_approval APPROVE + publisher.publish(owner_override) which schedules the
   clip for the next 19:00 slot. "ไม่อนุมัติ" -> clip goes back to the EP with the reason.
   "ยกเลิก" -> cancel this clip's scheduled posts and report the real status.

Secrets: GMAIL_APP_PASSWORD (a Google App Password for the studio address).
"""
from __future__ import annotations

import email
from datetime import datetime, timedelta
import email.utils
import imaplib
import json
import os
import re
import secrets
import smtplib
import sys
from email.header import decode_header, make_header
from email.message import EmailMessage

from .ticket import Ticket, ROOT, now_iso
from . import publisher

CFG = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
OWNER = CFG["notifications"]["email"].lower()
# addresses the owner replies from; a reply must also sit in this mailbox's own Sent folder
APPROVERS = {a.lower() for a in CFG["notifications"].get("approver_addresses", [OWNER])} | {OWNER}
SENDER = os.environ.get("GMAIL_ADDRESS", OWNER).lower()
REPO = os.environ.get("GITHUB_REPOSITORY", "karoonaiagent3-ux/brand-chapter-one-studio")
OFFICE = os.environ.get("DASHBOARD_URL", "https://bco-office.karoonaiagent3.workers.dev")


def _pw():
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
    if not pw:
        raise RuntimeError("GMAIL_APP_PASSWORD not set")
    return pw


def _send(msg: EmailMessage) -> None:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(SENDER, _pw())
        s.send_message(msg)


# ------------------------------------------------------------------ outgoing
def _approval_mail(t: Ticket, code: str) -> EmailMessage:
    d = t.data
    sv, rv = d["versions"]["script"], d["versions"]["render"]
    slot = publisher.next_slot(CFG)
    qc = t.latest_verdict("final_qc") or {}
    fc = t.latest_verdict("final_factcheck") or {}
    script = json.loads((t.dir / "script.json").read_text(encoding="utf-8"))
    title = (script.get("titles") or [d["title"]])[0] if isinstance(script.get("titles"), list) else d["title"]
    eo = t.stage("edit")["outputs"] or {}
    video, vertical = eo.get("video", ""), eo.get("video_vertical", "")
    try:
        from .office_media import signed_url
        watch = signed_url(video, d["title"] + " (YouTube 16:9)") if video else "(ยังไม่มีไฟล์)"
        watch_v = signed_url(vertical, d["title"] + " (Facebook 9:16)") if vertical else "(ไม่มีเวอร์ชันแนวตั้ง)"
    except Exception:
        watch = watch_v = f"https://github.com/{REPO}/releases/tag/content-{t.id}"
    m = EmailMessage()
    m["From"] = email.utils.formataddr(("Brand Chapter One Studio", SENDER))
    m["To"] = OWNER
    m["Subject"] = f"[BCO] ขออนุมัติ {t.id} r{rv} · {d['title']} · ลง {slot[:10]} {slot[11:16]} น. #{code}"
    m["Message-ID"] = email.utils.make_msgid(idstring=f"{t.id}-r{rv}", domain="bco.studio")
    m.set_content(f"""คลิป {t.id} (บท v{sv} · ไฟล์ v{rv}) ผ่านครบทุกด่านแล้ว พร้อมลง YouTube และ Facebook

ชื่อคลิป: {title}
เวลาลง: {slot[:10]} เวลา {slot[11:16]} น. (กรุงเทพฯ)
Fact-check ไฟล์สุดท้าย: {fc.get('verdict', '-')} · Final QC: {qc.get('verdict', '-')} · หัวหน้าทีม: APPROVE
ค่าใช้จ่าย: {d['budget']['spent_thb']} บาท

ดูคลิป (เปิดบนมือถือได้ ไม่ต้องล็อกอิน ลิงก์ใช้ได้ 30 วัน):
  YouTube แนวนอน 16:9:   {watch}
  Facebook แนวตั้ง 9:16:  {watch_v}
คำว่า "อนุมัติ" ครอบคลุมทั้ง 2 เวอร์ชันของไฟล์ v{rv} (เนื้อหาและเสียงเดียวกัน ต่างกันที่การจัดหน้า)
ดูในออฟฟิศ: {OFFICE}

วิธีตอบ (กดตอบกลับอีเมลนี้):
  อนุมัติ                 → ระบบตั้งเวลาลงตามเวลาข้างบน
  ไม่อนุมัติ ตามด้วยเหตุผล  → ส่งกลับให้ทีมแก้
  ยกเลิก                  → ยกเลิกคลิปนี้ที่ตั้งเวลาไว้แล้ว (ตอบได้จนถึงก่อนเวลาลง)

ระบบตรวจกล่องอีเมลทุก 3 ชั่วโมง และ 18:30 น. ทุกวัน ตอบก่อน 18:30 น. เพื่อให้ทันรอบ 19:00 น.
รหัสอนุมัติ {code} ใช้ได้กับไฟล์ v{rv} เท่านั้น ถ้าทีมแก้ไฟล์ จะส่งอีเมลฉบับใหม่ให้
""")
    return m


def request_approvals() -> list:
    out = []
    for t in Ticket.all():
        d = t.data
        if d["status"] in ("published", "archived", "hold"):
            continue
        ok, _ = t.publish_gate()
        if not ok:
            continue
        sv, rv = d["versions"]["script"], d["versions"]["render"]
        req = d.get("owner_approval_request")
        if req and req["script_version"] == sv and req["render_version"] == rv:
            continue  # already asked for this exact version
        code = f"{t.id}r{rv}-{secrets.token_hex(3)}"
        m = _approval_mail(t, code)
        _send(m)
        d["owner_approval_request"] = {"message_id": m["Message-ID"], "message_ids": [m["Message-ID"]], "code": code, "script_version": sv,
                                       "render_version": rv, "sent_at": now_iso(), "to": OWNER,
                                       "answered": None}
        t.log("publisher", "approval_email_sent", f"ส่งอีเมลขออนุมัติถึง {OWNER} รหัส {code}")
        t.save()
        out.append({"content_id": t.id, "code": code})
    return out


def resend() -> list:
    """Send the open request again (e.g. with a fixed link). Replies to any copy count, same code."""
    out = []
    for t in Ticket.all():
        req = t.data.get("owner_approval_request")
        if not req or req.get("answered"):
            continue
        if (t.data["versions"]["script"], t.data["versions"]["render"]) != (req["script_version"], req["render_version"]):
            continue
        m = _approval_mail(t, req["code"])
        subj = str(m["Subject"]).replace("[BCO] ขออนุมัติ", "[BCO] ขออนุมัติ (ส่งใหม่ ลิงก์ดูคลิปแก้แล้ว)")
        m.replace_header("Subject", subj)
        _send(m)
        req.setdefault("message_ids", [req["message_id"]]).append(m["Message-ID"])
        req["message_id"] = m["Message-ID"]
        t.log("publisher", "approval_email_resent", f"ส่งอีเมลขออนุมัติซ้ำ รหัส {req['code']}")
        t.save()
        out.append({"content_id": t.id, "code": req["code"]})
    return out


def notify(subject: str, body: str) -> None:
    m = EmailMessage()
    m["From"] = email.utils.formataddr(("Brand Chapter One Studio", SENDER))
    m["To"] = OWNER
    m["Subject"] = "[BCO] " + subject
    m.set_content(body)
    _send(m)


# ------------------------------------------------------------------ incoming
QUOTE_START = re.compile(r"^(>|On .+wrote:|เมื่อ .+เขียนว่า|-----Original|From:|จาก:|วันที่ .+ เขียน)", re.I)


def reply_text(raw: bytes) -> str:
    msg = email.message_from_bytes(raw)
    part = msg
    if msg.is_multipart():
        part = next((p for p in msg.walk() if p.get_content_type() == "text/plain"), None)
        if part is None:
            return ""
    txt = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
    lines = []
    for ln in txt.splitlines():
        if QUOTE_START.match(ln.strip()):
            break
        lines.append(ln)
    return "\n".join(lines).strip()


def decide(text: str) -> tuple[str | None, str]:
    """The owner's own words only (quoted text already removed)."""
    t = text.strip()
    first = t.splitlines()[0].strip() if t else ""
    low = first.lower()
    if low.startswith("ไม่อนุมัติ") or low.startswith("reject") or low.startswith("no"):
        return "reject", t[len(first.split()[0]):].strip() if first else ""
    if low.startswith("ยกเลิก") or low.startswith("cancel"):
        return "cancel", ""
    if low.startswith("อนุมัติ") or low.startswith("approve") or low in ("ok", "yes"):
        return "approve", ""
    return None, first[:80]


def _sent_folder(M) -> str:
    typ, data = M.list()
    for row in data:
        row = row.decode()
        if "\\Sent" in row:
            return row.split(' "/" ')[-1]
    return '"[Gmail]/Sent Mail"'


def cancel_clip(t: Ticket) -> list:
    rep = []
    for name, rec in t.data["publish"]["platforms"].items():
        if rec.get("status") == "scheduled" and rec.get("post_id"):
            res = publisher.platform(name).cancel(rec["post_id"])
            rec.update(status=res.get("status", rec["status"]), cancel_result=res, checked_at=now_iso())
            rep.append({"platform": name, "cancelled": res.get("cancelled"), "status_now": res.get("status")})
    return rep


def act(t: Ticket, verdict: str, words: str, evidence: str) -> dict:
    req = t.data["owner_approval_request"]
    if (t.data["versions"]["script"], t.data["versions"]["render"]) != (req["script_version"], req["render_version"]):
        t.log("publisher", "approval_email_stale", f"ตอบรหัส {req['code']} แต่คลิปเปลี่ยนเวอร์ชันแล้ว ไม่นับ")
        t.save()
        return {"content_id": t.id, "ignored": "stale version"}
    if verdict == "approve":
        t.record_verdict("owner", "owner_approval", "APPROVE", evidence)
        req["answered"] = {"at": now_iso(), "decision": "approve", "evidence": evidence}
        t.save()
        res = publisher.publish(t, owner_override=True)
        return {"content_id": t.id, "approved": True, "publish": res}
    if verdict == "reject":
        t.record_verdict("owner", "owner_approval", "REVISE", evidence, [words] if words else None)
        req["answered"] = {"at": now_iso(), "decision": "reject", "evidence": evidence, "reason": words}
        t.save()
        t.reopen("approval", f"เจ้าของไม่อนุมัติทางอีเมล: {words}", "owner")
        return {"content_id": t.id, "rejected": words}
    if verdict == "cancel":
        rep = cancel_clip(t)
        t.data["status"] = "hold"
        t.data["hold_reason"] = {"stage": "owner", "reason": "เจ้าของสั่งยกเลิกทางอีเมล", "at": now_iso(), "options": []}
        req["answered"] = {"at": now_iso(), "decision": "cancel", "evidence": evidence, "report": rep}
        t.log("owner", "cancel_by_email", json.dumps(rep, ensure_ascii=False))
        t.save()
        return {"content_id": t.id, "cancelled": rep}
    return {}


def check_replies() -> list:
    open_reqs = {}
    for t in Ticket.all():
        req = t.data.get("owner_approval_request")
        if req:
            for mid in req.get("message_ids") or [req["message_id"]]:
                open_reqs[mid] = t
    if not open_reqs:
        return []
    out = []
    M = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    M.login(SENDER, _pw())
    M.select(_sent_folder(M), readonly=True)
    # Gmail's IMAP HEADER search is unreliable for In-Reply-To, so read the headers of the
    # Sent folder since the oldest open request and match the reply chain here.
    oldest = min(datetime.fromisoformat(t.data["owner_approval_request"]["sent_at"]) for t in open_reqs.values())
    typ, data = M.search(None, "SINCE", (oldest - timedelta(days=1)).strftime("%d-%b-%Y"))
    nums = data[0].split() if data and data[0] else []
    heads = {}
    for num in nums[-200:]:
        typ, hd = M.fetch(num, "(BODY.PEEK[HEADER.FIELDS (IN-REPLY-TO REFERENCES FROM SUBJECT DATE)])")
        h = email.message_from_bytes(hd[0][1])
        heads[num] = h
    seen_log = [{"date": h.get("Date", ""), "from": email.utils.parseaddr(h.get("From", ""))[1],
                 "in_reply_to": (h.get("In-Reply-To") or "")[:80],
                 "subject_code": next((c for c in [r.get("code") for r in
                                       [tt.data["owner_approval_request"] for tt in open_reqs.values()]] if c and c in str(h.get("Subject", ""))), None)}
                for h in heads.values()]
    print(json.dumps({"sent_folder_since_request": seen_log[-10:]}, ensure_ascii=False), file=sys.stderr)
    for mid, t0 in open_reqs.items():
        t = Ticket.load(t0.id)   # fresh copy: an earlier reply in this run may have changed it
        req = t.data["owner_approval_request"]
        done = req.get("answered") or {}
        # Every approval email for this clip and file version carries this in its Message-ID,
        # so a reply to a duplicate email for the same version still counts (never another version).
        same = f".{t.id}-r{req['render_version']}@bco.studio>"
        def ours(chain):
            return mid in chain or same in chain
        hits = [n for n, h in heads.items() if ours((h.get("In-Reply-To") or "") + " " + (h.get("References") or ""))]
        for num in hits:
            typ, msgdata = M.fetch(num, "(RFC822)")
            raw = msgdata[0][1]
            msg = email.message_from_bytes(raw)
            frm = email.utils.parseaddr(msg.get("From", ""))[1].lower()
            reply_id = msg.get("Message-ID", "")
            if frm not in APPROVERS or not ours(msg.get("In-Reply-To", "") + " " + msg.get("References", "")):
                continue
            if reply_id in req.setdefault("seen_replies", []):
                continue
            req["seen_replies"].append(reply_id)
            text = reply_text(raw)
            verdict, words = decide(text)
            evidence = f"email reply {reply_id} ({msg.get('Date', '')}) to {req['code']}"
            if verdict is None:
                t.log("publisher", "approval_email_unclear", f"ตอบว่า '{words}' ไม่ใช่ อนุมัติ/ไม่อนุมัติ/ยกเลิก")
                t.save()
                continue
            if verdict == done.get("decision") or (verdict == "approve" and done.get("decision") == "cancel"):
                continue  # an approve after a cancel needs a fresh request
            out.append(act(t, verdict, words, evidence))
            t.save()
    M.logout()
    return out


def main(argv=None):
    cmd = (argv or sys.argv[1:] or ["run"])[0]
    if not os.environ.get("GMAIL_APP_PASSWORD"):
        print(json.dumps({"skipped": "GMAIL_APP_PASSWORD not set"}))
        return
    res = {}
    if cmd in ("run", "check"):
        res["replies"] = check_replies()
    if cmd in ("run", "request"):
        res["requests"] = request_approvals()
    if cmd == "resend":
        res["resent"] = resend()
    if cmd == "test":
        notify("ทดสอบอีเมลจากสตูดิโอ", "ถ้าได้รับอีเมลนี้ แปลว่าระบบส่งอีเมลขออนุมัติพร้อมใช้งานแล้ว\n\nไม่ต้องตอบกลับ")
        res["test"] = "sent"
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
