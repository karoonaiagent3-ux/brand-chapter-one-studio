"""Push office state to the Make data store the Claude-app office reads (no Make operations used).
Needs MAKE_API_TOKEN (Make > Profile > API access, scopes data-stores:read + data-stores:write)."""
import json, os, sys, urllib.request
from pathlib import Path

ZONE = os.environ.get("MAKE_ZONE", "eu1.make.com")
STORE = os.environ.get("MAKE_OFFICE_STORE", "285222")


def main():
    tok = os.environ.get("MAKE_API_TOKEN")
    if not tok:
        print("MAKE_API_TOKEN not set: Claude-app office keeps its last data"); return
    state = json.loads(Path("dashboard/state.json").read_text(encoding="utf-8"))
    for c in state.get("clips", []):
        c["history"] = c.get("history", [])[-6:]
    body = json.dumps({"json": json.dumps(state, ensure_ascii=False), "updated_at": state["generated_at"]}).encode()
    req = urllib.request.Request(f"https://{ZONE}/api/v2/data-stores/{STORE}/data/office", data=body, method="PUT",
                                 headers={"Authorization": "Token " + tok, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print("make office state:", r.status)


if __name__ == "__main__":
    main()
