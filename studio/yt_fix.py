"""List the channel's uploads with their real status, and optionally make some private or
delete them, reading every change back from YouTube before reporting it.

  python -m studio.yt_fix list
  python -m studio.yt_fix apply '{"private": ["id1"], "delete": ["id2"]}'
"""
from __future__ import annotations
import json, sys
from .publisher import MakePlatform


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
    yt = MakePlatform("youtube")
    out = {}
    if sys.argv[1] == "apply":
        spec = json.loads(sys.argv[2])
        for vid in spec.get("private", []):
            code, body = yt.yt_api("PUT", "/v3/videos", {"part": "status"},
                                   {"id": vid, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}})
            out.setdefault("private", []).append({"id": vid, "http": code, "body": str(body)[:300]})
        for vid in spec.get("delete", []):
            code, body = yt.yt_api("DELETE", "/v3/videos", {"id": vid})
            out.setdefault("delete", []).append({"id": vid, "http": code, "body": str(body)[:300]})
    out["uploads_now"] = uploads(yt)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
