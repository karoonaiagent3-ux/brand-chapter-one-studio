"""Owner-requested one-off: post an older, already-checked version of a clip right away
(e.g. the Thai LEGO file while the English one is being made). Never touches the ticket's
main publish record; results go to ticket.data["extra_posts"].

  python -m studio.post_now BCO-001 --render 2 --script-ref <git-ref>
"""
from __future__ import annotations
import argparse, json, subprocess, sys
from datetime import datetime, timedelta, timezone
from .ticket import Ticket, ROOT, now_iso
from . import publisher


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("id"); ap.add_argument("--render", type=int, required=True)
    ap.add_argument("--script-ref", required=True, help="git ref holding the script.json of that version")
    a = ap.parse_args(argv)
    t = Ticket.load(a.id)
    script = json.loads(subprocess.run(["git", "show", f"{a.script_ref}:content/{a.id}/script.json"],
                                       cwd=ROOT, capture_output=True, check=True, text=True).stdout)
    # the old version must have passed final QC and owner approval for exactly this render
    ok = {g: any(v["gate"] == g and v["render_version"] == a.render and v["verdict"] in ("PASS", "APPROVE")
                 for v in t.data["approvals"]) for g in ("final_factcheck", "final_qc", "owner_approval")}
    if not all(ok.values()):
        sys.exit(f"render v{a.render} has not passed every check: {ok}")
    files = {"youtube": f"content/{a.id}/renders/{a.id}-long-v{a.render}-yt.mp4",
             "facebook": f"content/{a.id}/renders/{a.id}-vertical-v{a.render}.mp4"}
    extra = t.data.setdefault("extra_posts", [])
    report = []
    soon = (datetime.now(timezone.utc) + timedelta(minutes=6)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for name, video in files.items():
        if any(x["platform"] == name and x["render_version"] == a.render and x.get("post_id") for x in extra):
            report.append({"platform": name, "skipped": "already posted"}); continue
        meta = publisher.build_meta(t, script, name)
        meta["marker"] = meta["marker"].replace(f"r{t.data['versions']['render']}", f"r{a.render}")
        meta["description"] = meta["description"].replace(f"#{a.id}r{t.data['versions']['render']}", meta["marker"])
        meta["title"] = script["title_options"][0][:100]
        rec = {"platform": name, "render_version": a.render, "language": script.get("language", "th"),
               "at": now_iso(), "requested_by": "owner"}
        try:
            res = publisher.platform(name).upload(video, meta, soon if name == "youtube" else None)
            rec.update(post_id=res["id"], status=res["status"], url=res["url"], publish_at=res.get("publish_at"))
        except Exception as e:
            rec.update(error=str(e)[:300])
        extra.append(rec); t.save(); report.append(rec)
    t.log("publisher", "extra_post", json.dumps(report, ensure_ascii=False)); t.save()
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
