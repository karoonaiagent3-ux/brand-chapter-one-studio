"""Continuous-improvement loop: knowledge-base checks and objective production metrics.

Everything here is read from files in the repo. Nothing is estimated or invented:
a metric that can't be read from a file is reported as None ("ไม่มีข้อมูล").

python -m studio.learning check      # validate knowledge/*.jsonl (fails on bad entries)
python -m studio.learning metrics    # recompute knowledge/metrics.json from content/
python -m studio.learning summary    # JSON used by the office dashboard
python -m studio.learning seen "topic words"   # was this already learned? (dedupe before learning)
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge"

# The 8 learning roles map onto the 11 production positions in TEAM.md (no new positions).
ROLES = {
    "head": {"th": "หัวหน้าทีม / Creative Director", "positions": ["executive_producer"]},
    "research": {"th": "นักค้นคว้า", "positions": ["researcher"]},
    "story_script": {"th": "นักวางเรื่อง + เขียนบท", "positions": ["story_analyst", "scriptwriter"]},
    "visual": {"th": "ภาพและปก", "positions": ["art_director"]},
    "production": {"th": "ตัดต่อ + เสียง", "positions": ["video_editor", "voice_producer"]},
    "qa": {"th": "ตรวจคุณภาพ + ข้อเท็จจริง/สิทธิ์", "positions": ["fact_rights_reviewer", "final_qc"]},
    "publishing_growth": {"th": "เผยแพร่ + การเติบโต", "positions": ["publisher"]},
    "data": {"th": "นักวิเคราะห์ข้อมูล", "positions": ["growth_analyst"]},
}
RELIABILITY = {"high", "medium", "low"}
ENTRY_STATUS = {"new", "trial", "adopted", "rejected", "waiting_data", "needs_owner", "not_applicable"}
EXP_STATUS = {"planned", "running", "done", "failed", "cancelled"}
IMP_STATUS = {"proposed", "approved", "implemented", "rejected", "rolled_back"}
RISK = {"low", "medium", "high"}

ENTRY_FIELDS = ["id", "date", "agent", "kind", "topic", "sources", "reliability", "key_points",
                "application", "experiment", "experiment_result", "status", "limits_risks", "share_with"]
EXP_FIELDS = ["id", "date", "owner", "hypothesis", "baseline", "change", "metric", "target",
              "content_ids", "result", "status", "decision"]
IMP_FIELDS = ["id", "date", "proposed_by", "title", "evidence", "change", "risk", "needs_owner",
              "status", "files", "commit", "rollback"]


def _jsonl(name: str) -> list[dict]:
    p = KB / name
    if not p.exists():
        return []
    rows = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{name}:{i} is not valid JSON: {e}") from e
    return rows


def _is_date(s) -> bool:
    try:
        date.fromisoformat(str(s)[:10])
        return True
    except ValueError:
        return False


def check() -> list[str]:
    """Return a list of problems; empty means the knowledge base is valid."""
    errs: list[str] = []
    entries, exps, imps = _jsonl("entries.jsonl"), _jsonl("experiments.jsonl"), _jsonl("improvements.jsonl")
    ids = set()
    for e in entries:
        tag = f"entries {e.get('id', '?')}"
        errs += [f"{tag}: missing {f}" for f in ENTRY_FIELDS if f not in e]
        if e.get("id") in ids:
            errs.append(f"{tag}: duplicate id")
        ids.add(e.get("id"))
        if e.get("agent") not in ROLES:
            errs.append(f"{tag}: unknown agent {e.get('agent')}")
        if not _is_date(e.get("date")):
            errs.append(f"{tag}: bad date")
        if e.get("reliability") not in RELIABILITY:
            errs.append(f"{tag}: reliability must be one of {sorted(RELIABILITY)}")
        if e.get("status") not in ENTRY_STATUS:
            errs.append(f"{tag}: status must be one of {sorted(ENTRY_STATUS)}")
        srcs = e.get("sources") or []
        if not srcs:
            errs.append(f"{tag}: needs at least one source")
        for s in srcs:
            if not str(s.get("url", "")).startswith(("http://", "https://")):
                errs.append(f"{tag}: source without a real URL")
            if not _is_date(s.get("accessed")):
                errs.append(f"{tag}: source {s.get('url')} needs an accessed date")
            if "published" not in s:
                errs.append(f"{tag}: source {s.get('url')} needs 'published' (a date, or \"not shown\")")
    exp_ids = {x.get("id") for x in exps}
    for x in exps:
        tag = f"experiments {x.get('id', '?')}"
        errs += [f"{tag}: missing {f}" for f in EXP_FIELDS if f not in x]
        if x.get("status") not in EXP_STATUS:
            errs.append(f"{tag}: status must be one of {sorted(EXP_STATUS)}")
        if x.get("status") == "done" and not x.get("result"):
            errs.append(f"{tag}: done without a result")
    for e in entries:
        if e.get("experiment") and e["experiment"] not in exp_ids:
            errs.append(f"entries {e.get('id')}: experiment {e['experiment']} not in experiments.jsonl")
    for m in imps:
        tag = f"improvements {m.get('id', '?')}"
        errs += [f"{tag}: missing {f}" for f in IMP_FIELDS if f not in m]
        if m.get("status") not in IMP_STATUS:
            errs.append(f"{tag}: status must be one of {sorted(IMP_STATUS)}")
        if m.get("risk") not in RISK:
            errs.append(f"{tag}: risk must be one of {sorted(RISK)}")
        if m.get("risk") == "high" and not m.get("needs_owner"):
            errs.append(f"{tag}: high-risk changes need the owner")
        if m.get("status") == "implemented" and m.get("needs_owner") and not m.get("owner_approved"):
            errs.append(f"{tag}: implemented without owner approval")
    return errs


def seen(query: str) -> list[dict]:
    """Entries whose topic shares most words with the query, to avoid re-learning the same thing."""
    q = set(re.findall(r"\w+", query.lower()))
    out = []
    for e in _jsonl("entries.jsonl"):
        t = set(re.findall(r"\w+", e.get("topic", "").lower()))
        if q and len(q & t) / len(q) >= 0.5:
            out.append({k: e.get(k) for k in ("id", "date", "agent", "topic", "status")})
    return out


# ---------------------------------------------------------------- production metrics

def _srt_events(p: Path) -> list[tuple[float, list[str]]]:
    out = []
    for block in p.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.split("\n")
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+) --> (\d+):(\d+):(\d+)[,.](\d+)", lines[1] if len(lines) > 1 else "")
        if not m:
            continue
        g = list(map(int, m.groups()))
        dur = (g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000) - (g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000)
        out.append((dur, lines[2:]))
    return out


def caption_stats(p: Path) -> dict | None:
    """Reading speed against the Netflix English guide: <=20 chars/s (adult), <=42 chars/line, <=2 lines."""
    if not p.exists():
        return None
    ev = _srt_events(p)
    if not ev:
        return None
    cps = [len(" ".join(t)) / d for d, t in ev if d > 0]
    return {"events": len(ev), "over_20cps": sum(c > 20 for c in cps),
            "over_20cps_share": round(sum(c > 20 for c in cps) / len(ev), 3),
            "max_cps": round(max(cps), 1), "lines_over_42": sum(any(len(x) > 42 for x in t) for _, t in ev),
            "events_over_2_lines": sum(len(t) > 2 for _, t in ev)}


def _scene_types(script: dict) -> list[str]:
    return [(s.get("scene") or {}).get("type", "?") for s in script.get("segments", [])]


def _performance(cid: str) -> dict | None:
    """Copied from knowledge/performance.json (YouTube Analytics API); never estimated."""
    p = KB / "performance.json"
    if not p.exists():
        return None
    v = json.loads(p.read_text(encoding="utf-8")).get("videos", {}).get(cid)
    if not v:
        return None
    if not v.get("latest") and v.get("public_stats"):  # Data API key only: public counters
        ps = v["public_stats"]
        return {"as_of": ps.get("as_of"), "views": ps.get("viewCount"), "likes": ps.get("likeCount"),
                "comments": ps.get("commentCount"), "source": "public counters (Data API)"}
    if not v.get("latest"):
        return None
    keys = ("views", "averageViewDuration", "averageViewPercentage", "likes", "comments", "shares", "subscribersGained")
    out = {"as_of": v.get("as_of"), "age_hours": v.get("age_hours"), "watch_ratio_at_30s": v.get("watch_ratio_at_30s"),
           **{k: v["latest"].get(k) for k in keys}}
    if v.get("public_stats"):  # IMP-017: live counters (Analytics runs 48-72 h behind)
        ps = v["public_stats"]
        out["live"] = {"as_of": ps.get("as_of"), "views": ps.get("viewCount"), "likes": ps.get("likeCount"),
                       "comments": ps.get("commentCount")}
    return out


FIRST_PASS_RUBRIC = [
    ("script_fixes_le_2", "ตรวจบทรอบแรกแก้ไม่เกิน 2 จุด", "script_review.md บรรทัด 'แก้ N จุด'"),
    ("qc_v1_pass", "QC อัตโนมัติของเรนเดอร์ v1 = PASS", "renders/<ID>-long-v1-qc.json automated_verdict"),
    ("speech_v1_ge_092", "เสียงพูดตรงบท ≥ 0.92 ใน v1", "renders/<ID>-long-v1-qc.json speech.avg_similarity"),
    ("photo_share_ge_033", "ฉากรูปจริง ≥ 1/3 ของฉากทั้งหมด", "script.json segments[].scene.type"),
    ("captions_v1_le_5pct_fast", "ซับเร็วเกิน 20 ตัวอักษร/วิ ไม่เกิน 5% ใน v1", "renders/<ID>-long-v1.srt"),
]


def clip_metrics(cdir: Path, prev_types: list[str] | None) -> dict:
    cid = cdir.name
    t = json.loads((cdir / "ticket.json").read_text(encoding="utf-8"))
    sp = cdir / "script.json"
    script = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    types = _scene_types(script)
    words = sum(len((s.get("narration") or "").split()) for s in script.get("segments", []))
    rv = t["versions"]["render"]
    review = cdir / "script_review.md"
    fixes = None
    if review.exists():
        txt = review.read_text(encoding="utf-8")
        m = re.search(r"รอบ(?:ที่)? ?1[^\n]*?แก้ (\d+) จุด", txt)
        fixes = int(m.group(1)) if m else None  # not recorded = unknown, never assumed 0

    def qc(v):
        p = cdir / "renders" / f"{cid}-long-v{v}-qc.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    qcs = [q for q in (qc(v) for v in range(1, rv + 1)) if q]
    q1, ql = qc(1), qc(rv)
    cap1 = caption_stats(cdir / "renders" / f"{cid}-long-v1.srt")
    capl = caption_stats(cdir / "renders" / f"{cid}-long-v{rv}.srt")
    non_pass = sum(1 for a in t["approvals"] if a["verdict"] in ("REVISE", "HOLD"))
    photo_share = round(types.count("photo") / len(types), 3) if types else None
    similarity = round(difflib.SequenceMatcher(None, prev_types, types).ratio(), 3) if prev_types and types else None
    checks = {
        "script_fixes_le_2": None if fixes is None else fixes <= 2,
        "qc_v1_pass": None if not q1 else q1.get("automated_verdict") == "PASS",
        # the 0.92 bar is for English narration (agents/final_review.md); early Thai renders are not scored
        "speech_v1_ge_092": None if not q1 or not (q1.get("speech") or {}).get("checked")
        or re.search(r"[\u0e00-\u0e7f]", q1["speech"].get("transcript", "")) else q1["speech"]["avg_similarity"] >= 0.92,
        "photo_share_ge_033": None if not types else types.count("photo") * 3 >= len(types),  # exact, not the rounded share
        "captions_v1_le_5pct_fast": None if not cap1 else cap1["over_20cps_share"] <= 0.05,
    }
    known = [v for v in checks.values() if v is not None]
    yt = (t["publish"].get("platforms") or {}).get("youtube") or {}
    return {
        "content_id": cid, "title": t["title"], "status": t["status"], "created_at": t["created_at"],
        "language": script.get("language", "th"), "segments": len(types), "words": words,
        "photo_share": photo_share, "script_versions": t["versions"]["script"], "render_versions": rv,
        "script_review_round1_fixes": fixes,
        "qc_runs": len(qcs), "qc_runs_not_pass": sum(1 for q in qcs if q.get("automated_verdict") != "PASS"),
        "gate_revise_or_hold": non_pass,
        "qc_v1": None if not q1 else {"verdict": q1.get("automated_verdict"), "issues": len(q1.get("issues", [])),
                                      "speech": (q1.get("speech") or {}).get("avg_similarity")},
        "qc_latest": None if not ql else {"render": rv, "verdict": ql.get("automated_verdict"),
                                          "speech": (ql.get("speech") or {}).get("avg_similarity"),
                                          "lufs": (ql.get("sound") or {}).get("integrated_lufs")},
        "captions_v1": cap1, "captions_latest": capl,
        "structure_similarity_to_previous": similarity,
        "first_pass": {"checks": checks, "passed": sum(known), "known": len(known), "of": len(checks)},
        "youtube": {"status": yt.get("status"), "url": yt.get("url")} if yt else None,
        "performance": _performance(cid),  # None until YouTube Analytics is connected (studio/analytics.py)
    }


def _performance_note() -> str:
    p = KB / "performance.json"
    if not p.exists():
        return "ยังไม่มีข้อมูล Performance: รอเชื่อม YouTube Analytics API (knowledge/analytics_setup.md)"
    d = json.loads(p.read_text(encoding="utf-8"))
    return (f"จาก {d.get('source')} ดึงเมื่อ {d.get('fetched_at')} · {d.get('note', '')} · "
            "ห้ามใช้ยอดวิวอย่างเดียวตัดสินคุณภาพ ข้อมูลยังน้อยเกินจะสรุปว่าอะไรได้ผล")


def metrics(write: bool = True) -> dict:
    clips, prev = [], None
    for cdir in sorted((ROOT / "content").glob("BCO-*")):
        if not (cdir / "ticket.json").exists():
            continue
        m = clip_metrics(cdir, prev)
        sp = cdir / "script.json"
        prev = _scene_types(json.loads(sp.read_text(encoding="utf-8"))) if sp.exists() else prev
        clips.append(m)
    out = {"generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "rubric": [{"key": k, "th": th, "source": src} for k, th, src in FIRST_PASS_RUBRIC],
           "performance_note": _performance_note(),
           "clips": clips}
    if write:
        (KB / "metrics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def summary() -> dict:
    """Small JSON for the office page. Every number traces back to a file."""
    entries, exps, imps = _jsonl("entries.jsonl"), _jsonl("experiments.jsonl"), _jsonl("improvements.jsonl")
    mpath = KB / "metrics.json"
    met = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else metrics(write=False)
    roles = []
    for key, r in ROLES.items():
        mine = sorted((e for e in entries if e["agent"] == key), key=lambda e: (e["date"], e["id"]))
        last = mine[-1] if mine else None
        roles.append({"key": key, "th": r["th"], "positions": r["positions"], "entries": len(mine),
                      "last_date": last["date"] if last else None, "last_topic": last["topic"] if last else None,
                      "adopted": sum(e["status"] == "adopted" for e in mine),
                      "next": last.get("next_objective") if last else None})
    weekly = sorted((KB / "weekly").glob("*.md")) if (KB / "weekly").exists() else []
    daily = sorted((KB / "daily").glob("*.md")) if (KB / "daily").exists() else []

    def head(p, n=12):
        return "\n".join(p.read_text(encoding="utf-8").splitlines()[:n]) if p else None

    return {
        "roles": roles,
        "kb": {"entries": len(entries), "lessons": sum(e["kind"] == "lesson" for e in entries),
               "sources": len({s["url"] for e in entries for s in e["sources"]}),
               "reviews": len(list((KB / "reviews").glob("*.md"))) if (KB / "reviews").exists() else 0},
        "experiments": [{k: x.get(k) for k in ("id", "owner", "hypothesis", "metric", "target", "status", "result")}
                        for x in exps if x["status"] in ("planned", "running")],
        "experiments_done": [{k: x.get(k) for k in ("id", "owner", "hypothesis", "result", "decision")}
                             for x in exps if x["status"] in ("done", "failed")],
        "improvements_pending": [{k: m.get(k) for k in ("id", "title", "risk", "needs_owner", "status")}
                                 for m in imps if m["status"] in ("proposed", "approved")],
        "improvements_done": [{k: m.get(k) for k in ("id", "title", "commit", "date")}
                              for m in imps if m["status"] == "implemented"],
        "quality_trend": [{"id": c["content_id"], "first_pass": c["first_pass"], "fixes": c["script_review_round1_fixes"],
                           "renders": c["render_versions"], "photo_share": c["photo_share"],
                           "structure_similarity": c["structure_similarity_to_previous"]} for c in met["clips"]],
        "performance": [{"id": c["content_id"], **c["performance"]} for c in met["clips"] if c.get("performance")],
        "rubric": met["rubric"], "performance_note": met["performance_note"],
        "weekly": {"file": weekly[-1].name, "head": head(weekly[-1])} if weekly else None,
        "daily": {"file": daily[-1].name, "head": head(daily[-1], 3)} if daily else None,
        "metrics_at": met["generated_at"],
    }


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "check":
        errs = check()
        print("\n".join(errs) if errs else "knowledge base OK")
        return 1 if errs else 0
    if cmd == "metrics":
        m = metrics()
        for c in m["clips"]:
            fp = c["first_pass"]
            print(f"{c['content_id']}: first-pass {fp['passed']}/{fp['known']} known of {fp['of']} · "
                  f"fixes {c['script_review_round1_fixes']} · renders {c['render_versions']} · photos {c['photo_share']}")
        return 0
    if cmd == "summary":
        print(json.dumps(summary(), ensure_ascii=False, indent=1))
        return 0
    if cmd == "seen":
        print(json.dumps(seen(" ".join(argv[2:])), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
