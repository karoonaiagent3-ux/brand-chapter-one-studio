"""Finish a `git pull --rebase` that stopped on ticket/state JSON conflicts.

Two workflows can save the same ticket minutes apart (e.g. a render and an owner's one-off
post). Each change touches different keys, so a 3-way merge of the JSON keeps both:
keys only one side changed are taken from that side; lists keep the other side's new items;
a value both sides changed takes this run's value."""
from __future__ import annotations
import json, subprocess, sys

def merge(base, up, mine):
    if mine == base:
        return up
    if up == base or up == mine:
        return mine
    if isinstance(base, dict) and isinstance(up, dict) and isinstance(mine, dict):
        out = {}
        for k in list(up) + [k for k in mine if k not in up]:
            b = base.get(k)
            if k not in mine and k in base:        # this run deleted it
                if up.get(k) == b:
                    continue
            out[k] = merge(b, up.get(k), mine.get(k)) if k in mine else up[k]
        return out
    if isinstance(up, list) and isinstance(mine, list):
        base = base if isinstance(base, list) else []
        return up + [x for x in mine if x not in up and x not in base]
    return mine

def show(stage, path):
    r = subprocess.run(["git", "show", f":{stage}:{path}"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}

def main():
    while True:
        files = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], capture_output=True, text=True).stdout.split()
        if not files:
            return 0
        bad = [f for f in files if not f.endswith(".json")]
        if bad:
            print("cannot merge non-JSON conflicts:", bad, file=sys.stderr); return 1
        for f in files:
            # during a rebase, stage 2 is upstream and stage 3 is the commit being replayed (this run)
            merged = merge(show(1, f), show(2, f), show(3, f))
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(merged, fh, ensure_ascii=False, indent=2)
            subprocess.run(["git", "add", f], check=True)
        r = subprocess.run(["git", "-c", "core.editor=true", "rebase", "--continue"])
        if r.returncode != 0 and not subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], capture_output=True, text=True).stdout.strip():
            return r.returncode

if __name__ == "__main__":
    sys.exit(main())
