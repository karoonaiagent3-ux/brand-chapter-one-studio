"""Content ticket (ใบงาน): one Content ID per story.

Everything about a story lives in content/<CONTENT_ID>/ticket.json:
brief, evidence, files, budget, version numbers and the full approval history.
Writes are atomic (write temp file, fsync, rename) so a crash or restart never
leaves a half-written ticket, and every stage is resumable from the ticket alone.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
BKK = timezone(timedelta(hours=7))

# Order of the production line. Each stage names the role that owns it.
STAGES = [
    ("brief", "executive_producer"),
    ("research", "researcher"),
    ("story", "story_analyst"),
    ("script", "scriptwriter"),
    ("script_review", "fact_rights_reviewer"),
    ("graphics", "art_director"),          # runs in parallel with voice
    ("voice", "voice_producer"),           # runs in parallel with graphics
    ("edit", "video_editor"),
    ("final_factcheck", "fact_rights_reviewer"),
    ("final_qc", "final_qc"),
    ("approval", "executive_producer"),
    ("publish", "publisher"),
    ("analytics_24h", "growth_analyst"),
    ("analytics_7d", "growth_analyst"),
]
STAGE_NAMES = [s for s, _ in STAGES]
STAGE_OWNER = dict(STAGES)
# What each stage waits for.
DEPENDS = {
    "brief": [],
    "research": ["brief"],
    "story": ["research"],
    "script": ["story"],
    "script_review": ["script"],
    "graphics": ["script_review"],
    "voice": ["script_review"],
    "edit": ["graphics", "voice"],
    "final_factcheck": ["edit"],
    "final_qc": ["edit"],
    "approval": ["final_factcheck", "final_qc"],
    "publish": ["approval"],
    "analytics_24h": ["publish"],
    "analytics_7d": ["analytics_24h"],
}
# When something upstream changes, these stages must be re-checked.
INVALIDATES = {
    "script": ["script_review", "graphics", "voice", "edit", "final_factcheck", "final_qc", "approval"],
    "graphics": ["edit", "final_factcheck", "final_qc", "approval"],
    "voice": ["edit", "final_factcheck", "final_qc", "approval"],
    "edit": ["final_factcheck", "final_qc", "approval"],
}
VERDICTS = {"PASS", "REVISE", "HOLD", "APPROVE"}


def now_iso() -> str:
    return datetime.now(BKK).isoformat(timespec="seconds")


def atomic_write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Ticket:
    def __init__(self, data: dict, path: Path):
        self.data = data
        self.path = path

    # ---------- creation / loading ----------
    @classmethod
    def create(cls, content_id: str, title: str, brief: dict, base: Path = CONTENT_DIR) -> "Ticket":
        path = base / content_id / "ticket.json"
        if path.exists():
            raise FileExistsError(f"{content_id} already exists")
        data = {
            "content_id": content_id,
            "title": title,
            "created_at": now_iso(),
            "status": "active",          # active | hold | revise | approved | queued | published | archived
            "hold_reason": None,
            "brief": brief,
            "versions": {"script": 0, "render": 0},
            "stages": {s: {"status": "pending", "owner": STAGE_OWNER[s], "updated_at": None,
                           "note": None, "outputs": {}} for s in STAGE_NAMES},
            "approvals": [],
            "budget": {"cap_thb": brief.get("budget_cap_thb", 0), "spent_thb": 0.0, "lines": []},
            "usage": {},
            "rights": [],
            "publish": {"platforms": {}},
            "history": [],
        }
        t = cls(data, path)
        t.log("executive_producer", "ticket_created", f"เปิดใบงาน {content_id}: {title}")
        t.save()
        return t

    @classmethod
    def load(cls, content_id: str, base: Path = CONTENT_DIR) -> "Ticket":
        path = base / content_id / "ticket.json"
        return cls(json.loads(path.read_text(encoding="utf-8")), path)

    @classmethod
    def all(cls, base: Path = CONTENT_DIR):
        for p in sorted(base.glob("*/ticket.json")):
            yield cls(json.loads(p.read_text(encoding="utf-8")), p)

    @property
    def id(self) -> str:
        return self.data["content_id"]

    @property
    def dir(self) -> Path:
        return self.path.parent

    def save(self) -> None:
        self.data["updated_at"] = now_iso()
        atomic_write_json(self.path, self.data)

    def log(self, actor: str, event: str, detail: str = "", **extra) -> None:
        self.data["history"].append({"at": now_iso(), "actor": actor, "event": event,
                                     "detail": detail, **extra})

    # ---------- stage control ----------
    def stage(self, name: str) -> dict:
        return self.data["stages"][name]

    def ready(self, name: str) -> bool:
        """A stage can start when the ticket isn't paused and all deps are done."""
        if self.data["status"] in ("hold", "archived"):
            return False
        st = self.stage(name)["status"]
        if st == "done":
            return False
        return all(self.stage(d)["status"] == "done" for d in DEPENDS[name])

    def next_stages(self):
        return [s for s in STAGE_NAMES if self.ready(s)]

    def start(self, name: str, actor: str | None = None) -> None:
        st = self.stage(name)
        st.update(status="in_progress", updated_at=now_iso())
        self.log(actor or st["owner"], "stage_started", name)
        self.save()

    def complete(self, name: str, outputs: dict | None = None, note: str | None = None,
                 actor: str | None = None, next_owner: str | None = None) -> None:
        st = self.stage(name)
        st.update(status="done", updated_at=now_iso(), note=note)
        if outputs:
            st["outputs"].update(outputs)
        nxt = next_owner or ", ".join(STAGE_OWNER[s] for s in STAGE_NAMES if name in DEPENDS[s])
        self.log(actor or st["owner"], "stage_done", name, note=note, handoff_to=nxt)
        self.save()

    def block(self, name: str, verdict: str, reason: str, actor: str | None = None,
              options: list | None = None) -> None:
        """REVISE sends work back; HOLD pauses only this ticket (others keep running)."""
        assert verdict in ("REVISE", "HOLD")
        st = self.stage(name)
        st.update(status="revise" if verdict == "REVISE" else "hold", updated_at=now_iso(), note=reason)
        if verdict == "HOLD":
            self.data["status"] = "hold"
            self.data["hold_reason"] = {"stage": name, "reason": reason, "options": options or [],
                                        "at": now_iso()}
        else:
            self.data["status"] = "revise"
        self.log(actor or st["owner"], f"stage_{verdict.lower()}", name, reason=reason, options=options)
        self.save()

    def reopen(self, name: str, reason: str, actor: str) -> list:
        """Rework a stage and invalidate everything downstream that depends on it."""
        touched = [name] + INVALIDATES.get(name, [])
        for s in touched:
            self.stage(s).update(status="pending", updated_at=now_iso())
        if self.data["status"] in ("revise", "hold", "approved"):
            self.data["status"] = "active"
            self.data["hold_reason"] = None
        self.log(actor, "stage_reopened", name, reason=reason, invalidated=touched)
        self.save()
        return touched

    def bump_version(self, kind: str) -> int:
        self.data["versions"][kind] += 1
        self.log("system", "version_bumped", kind, version=self.data["versions"][kind])
        self.save()
        return self.data["versions"][kind]

    # ---------- approvals ----------
    def record_verdict(self, role: str, gate: str, verdict: str, evidence: str = "",
                       notes: list | None = None) -> None:
        assert verdict in VERDICTS, verdict
        if gate == "script_review":   # the verdict belongs to the script on disk (BCO-006 was saved as v0 and render refused)
            sp = self.dir / "script.json"
            if sp.exists():
                sv = json.loads(sp.read_text(encoding="utf-8")).get("script_version")
                if isinstance(sv, int) and sv > self.data["versions"]["script"]:
                    self.data["versions"]["script"] = sv
        self.data["approvals"].append({
            "at": now_iso(), "role": role, "gate": gate, "verdict": verdict,
            "script_version": self.data["versions"]["script"],
            "render_version": self.data["versions"]["render"],
            "evidence": evidence, "notes": notes or [],
        })
        self.log(role, "verdict", f"{gate}: {verdict}", script_version=self.data["versions"]["script"],
                 render_version=self.data["versions"]["render"])
        self.save()

    def latest_verdict(self, gate: str):
        for a in reversed(self.data["approvals"]):
            if a["gate"] == gate:
                return a
        return None

    def publish_gate(self) -> tuple[bool, list]:
        """Publishing is allowed only for the exact versions that passed every check."""
        sv, rv = self.data["versions"]["script"], self.data["versions"]["render"]
        problems = []
        need = [("script_review", "PASS"), ("final_factcheck", "PASS"), ("final_qc", "PASS"),
                ("approval", "APPROVE")]
        for gate, want in need:
            v = self.latest_verdict(gate)
            if not v:
                problems.append(f"{gate}: ยังไม่มีผล")
            elif v["verdict"] != want:
                problems.append(f"{gate}: {v['verdict']}")
            elif v["script_version"] != sv or (gate != "script_review" and v["render_version"] != rv):
                problems.append(f"{gate}: ผลเป็นของเวอร์ชันเก่า (script v{v['script_version']}/render v{v['render_version']})")
        if self.data["status"] == "hold":
            problems.append("ใบงานถูกพักไว้")
        spent, cap = self.data["budget"]["spent_thb"], self.data["budget"]["cap_thb"]
        if spent > cap:
            problems.append(f"เกินงบ: ใช้ {spent} บาท เพดาน {cap} บาท")
        return (not problems, problems)

    # ---------- budget ----------
    def charge(self, item: str, thb: float, usage: dict | None = None) -> bool:
        """Record a cost line. Returns False (and HOLDs) if it would exceed the cap."""
        b = self.data["budget"]
        if b["spent_thb"] + thb > b["cap_thb"]:
            self.block("approval", "HOLD", f"งบไม่พอสำหรับ {item}: ต้องใช้ {thb} บาท เพดาน {b['cap_thb']} บาท",
                       actor="executive_producer",
                       options=["เจ้าของเพิ่มเพดานงบจากมือถือ", "ใช้ทางเลือกฟรีแทน", "ยกเลิกเรื่องนี้"])
            return False
        b["spent_thb"] += thb
        b["lines"].append({"at": now_iso(), "item": item, "thb": thb, "usage": usage or {}})
        for k, v in (usage or {}).items():
            self.data["usage"][k] = self.data["usage"].get(k, 0) + v
        self.save()
        return True
