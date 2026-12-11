"""List the channel's uploads with their real status, and optionally make some private or
delete them, reading every change back from YouTube before reporting it.

  python -m studio.yt_fix list
  python -m studio.yt_fix apply '{"private": ["id1"], "delete": ["id2"]}'
  python -m studio.yt_fix apply '{"describe": {"videoId": "BCO-003"}}'   (rewrite the description from build_meta)
  python -m studio.yt_fix apply '{"ai_label": ["videoId"]}'              (turn on the altered/synthetic label, privacy untouched)
  python -m studio.yt_fix apply '{"credits": {"videoId": "BCO-003"}}'    (put the one credits-page link in the description, nothing else changes)
  python -m studio.yt_fix apply '{"thumb": {"videoId": "BCO-003"}}'      (upload the chosen cover (direct, or through Make route yt_thumb))
"""
from __future__ import annotations
import json, sys
from .publisher import live_platform


def uploads(yt) -> list[dict]:
    code, ch = yt.yt_api("GET", "/v3/channels", {"part": "contentDetails", "mine": "true"})
    pl_id = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    code, pl = yt.yt_api("GET", "/v3/playlistItems", {"part": "snippet,status", "playlistId": pl_id, "maxResults": 50})
    ids = [it["snippet"]["resourceId"]["videoId"] for it in pl.get("items", [])]
    # private uploads can be missing from the uploads playlist: ask search for the owner's videos too
    code, se = yt.yt_api("GET", "/v3/search", {"part": "id", "forMine": "true", "type": "video", "maxResults": 50})
    ids += [x["id"]["videoId"] for x in (se or {}).get("items", []) if x["id"].get("videoId") not in ids]
    if not ids:
        return []
    code, vids = yt.yt_api("GET", "/v3/videos", {"part": "snippet,status", "id": ",".join(ids)})
    return [{"id": v["id"], "title": v["snippet"]["title"], "published": v["snippet"].get("publishedAt"),
             "privacy": v["status"].get("privacyStatus"), "publish_at": v["status"].get("publishAt"),
             "marker": next((w for w in v["snippet"].get("description", "").split() if w.startswith("#BCO-")), None)}
            for v in vids.get("items", [])]


def main():
    yt = live_platform("youtube")
    out = {}
    if sys.argv[1] == "apply":
        spec = json.loads(sys.argv[2])
        for vid in spec.get("private", []):
            code, body = yt.yt_api("PUT", "/v3/videos", {"part": "status"},
                                   {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}})
            out.setdefault("private", []).append({"id": vid, "http": code, "body": str(body)[:300]})
        for vid, cid in spec.get("describe", {}).items():
            from pathlib import Path
            from .ticket import Ticket
            from .publisher import build_meta, ROOT
            t = Ticket.load(cid)
            script = json.loads((ROOT / "content" / cid / "script.json").read_text(encoding="utf-8"))
            code, cur = yt.yt_api("GET", "/v3/videos", {"part": "snippet", "id": vid})
            sn = cur["items"][0]["snippet"]
            marker = next((w for w in sn.get("description", "").split() if w.startswith("#BCO-")), None)
            desc = build_meta(t, script, "youtube")["description"]
            if marker:                                   # keep the marker of the version that is live
                desc = " ".join(w if not w.startswith("#BCO-") else marker for w in desc.split(" "))
            body = {"id": vid, "snippet": {"title": sn["title"], "categoryId": sn["categoryId"], "description": desc,
                                           "tags": sn.get("tags", []), "defaultLanguage": sn.get("defaultLanguage")}}
            body["snippet"] = {k: v for k, v in body["snippet"].items() if v is not None}
            code, res = yt.yt_api("PUT", "/v3/videos", {"part": "snippet"}, body)
            code2, back = yt.yt_api("GET", "/v3/videos", {"part": "snippet", "id": vid})
            ok = back["items"][0]["snippet"].get("description", "") == desc
            out.setdefault("describe", []).append({"id": vid, "clip": cid, "http": code, "verified": ok})
        for vid in spec.get("ai_label", []):
            try:
                out.setdefault("ai_label", []).append(yt.set_ai_label(vid))
            except RuntimeError as e:
                out.setdefault("ai_label", []).append({"id": vid, "ai_label": None, "error": str(e)[:300]})
        if spec.get("status_get"):
            code, b = yt.yt_api("GET", "/v3/videos", {"part": "status", "id": ",".join(spec["status_get"])})
            out["status_get"] = [{"id": v["id"], **v["status"]} for v in (b or {}).get("items", [])]
        for vid, st in spec.get("status_probe", {}).items():   # diagnose a refused status update, one field set at a time
            try:
                code, b = yt.yt_api("PUT", "/v3/videos", {"part": "status"}, {"id": vid, "status": st})
                out.setdefault("status_probe", []).append({"id": vid, "sent": st, "http": code})
            except RuntimeError as e:
                out.setdefault("status_probe", []).append({"id": vid, "sent": st, "error": str(e)[:300]})
        for vid, cid in spec.get("credits", {}).items():
            from .publisher import credits_url
            line = f"Photo credits: {credits_url(cid)}"
            import urllib.request
            try:                                           # never link to a page that isn't up
                req = urllib.request.Request(credits_url(cid), headers={"User-Agent": "Mozilla/5.0 (bco-studio link check)"})
                ok = urllib.request.urlopen(req, timeout=30).status == 200
            except Exception as e:
                ok, why = False, str(e)[:120]
            if not ok:
                out.setdefault("credits", []).append({"id": vid, "clip": cid, "changed": False,
                                                      "error": "credits page not reachable: " + locals().get("why", "")})
                continue
            code, cur = yt.yt_api("GET", "/v3/videos", {"part": "snippet", "id": vid})
            sn = cur["items"][0]["snippet"]
            old = sn.get("description", "")
            if line in old:
                out.setdefault("credits", []).append({"id": vid, "clip": cid, "changed": False, "verified": True})
                continue
            rows = old.split("\n")
            at = next((i for i, r in enumerate(rows) if r.startswith(("Photos:", "ภาพ:"))), None)
            if at is not None:
                rows[at] = line
            else:                                         # before the hashtag line at the end
                at = next((i for i in range(len(rows) - 1, -1, -1) if rows[i].startswith("#")), len(rows))
                rows.insert(at, line)
            desc = "\n".join(rows)
            body = {"id": vid, "snippet": {k: v for k, v in {"title": sn["title"], "categoryId": sn["categoryId"],
                    "description": desc, "tags": sn.get("tags"), "defaultLanguage": sn.get("defaultLanguage")}.items() if v is not None}}
            code, _ = yt.yt_api("PUT", "/v3/videos", {"part": "snippet"}, body)
            _, back = yt.yt_api("GET", "/v3/videos", {"part": "snippet", "id": vid})
            b = back["items"][0]["snippet"]
            out.setdefault("credits", []).append({"id": vid, "clip": cid, "http": code, "changed": True,
                                                  "verified": b.get("description") == desc and b.get("title") == sn["title"]})
        for vid, cid in spec.get("thumb", {}).items():
            from .ticket import Ticket
            from .publisher import build_meta, ROOT
            t = Ticket.load(cid)
            script = json.loads((ROOT / "content" / cid / "script.json").read_text(encoding="utf-8"))
            img = build_meta(t, script, "youtube")["thumbnail"]
            out.setdefault("thumb", []).append({"clip": cid, "image": img, **(yt.set_thumbnail(vid, img) if img else {"error": "no cover"})})
        for vid in spec.get("delete", []):
            code, body = yt.yt_api("DELETE", "/v3/videos", {"id": vid})
            out.setdefault("delete", []).append({"id": vid, "http": code, "body": str(body)[:300]})
    out["uploads_now"] = uploads(yt)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
