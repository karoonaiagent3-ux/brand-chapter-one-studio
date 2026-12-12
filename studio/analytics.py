"""Read real YouTube performance for published clips (YouTube Analytics API v2, read-only).

Needs three GitHub secrets set by the owner (see knowledge/analytics_setup.md):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN  (scopes yt-analytics.readonly + youtube / youtube.readonly)
The same token also reads live counters from the YouTube Data API (videos.list, IMP-017): the
Analytics API runs 48-72 hours behind, videos.list does not, so the 24-hour review has numbers.
Without them it writes nothing and says so. Numbers are copied from the API as-is; YouTube
processes analytics with a delay of about 1-2 days, so every snapshot carries its as-of date.

python -m studio.analytics          # fetch and update knowledge/performance.json
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "knowledge" / "performance.json"
BKK = timezone(timedelta(hours=7))
METRICS = ["views", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage",
           "likes", "comments", "shares", "subscribersGained"]
API = "https://youtubeanalytics.googleapis.com/v2/reports"


def _post(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def access_token() -> str | None:
    cid, sec, ref = (os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and sec and ref):
        return None
    return _post("https://oauth2.googleapis.com/token", {"client_id": cid, "client_secret": sec,
                                                          "refresh_token": ref, "grant_type": "refresh_token"})["access_token"]


def query(token: str, **params) -> dict:
    url = API + "?" + urllib.parse.urlencode({"ids": "channel==MINE", **params})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def published_videos() -> list[dict]:
    out = []
    for p in sorted((ROOT / "content").glob("BCO-*/ticket.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        yt = ((t.get("publish") or {}).get("platforms") or {}).get("youtube") or {}
        if yt.get("post_id") and yt.get("status") == "public" and not yt.get("simulated"):
            out.append({"content_id": t["content_id"], "video_id": yt["post_id"],
                        "published_at": yt.get("publish_at") or yt.get("confirmed_at"),
                        "seconds": ((t["stages"].get("edit") or {}).get("outputs") or {}).get("seconds")})
    return out


def fetch(token: str, v: dict, today: str) -> dict:
    start = (v["published_at"] or today)[:10]
    tot = query(token, startDate=start, endDate=today, metrics=",".join(METRICS), filters=f"video=={v['video_id']}")
    rows = tot.get("rows") or []
    totals = dict(zip([h["name"] for h in tot.get("columnHeaders", [])] or METRICS, rows[0])) if rows else None
    ret = query(token, startDate=start, endDate=today, metrics="audienceWatchRatio,relativeRetentionPerformance",
                dimensions="elapsedVideoTimeRatio", filters=f"video=={v['video_id']}")
    curve = [[r[0], r[1], r[2]] for r in ret.get("rows") or []]
    intro = None
    if curve and v.get("seconds"):
        at = 30 / v["seconds"]  # share of viewers still watching at 0:30 (YouTube's "intro" moment)
        intro = min(curve, key=lambda r: abs(r[0] - at))[1]
    return {"totals": totals, "retention": curve, "watch_ratio_at_30s": intro}


def public_stats(key: str, ids: list[str]) -> dict:
    """YouTube Data API v3 with an API key: public counters only (views, likes, comments). Never expires."""
    url = "https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(
        {"part": "statistics", "id": ",".join(ids), "key": key})
    with urllib.request.urlopen(url, timeout=30) as r:
        return {i["id"]: {k: int(v) for k, v in i.get("statistics", {}).items() if v.isdigit()}
                for i in json.loads(r.read()).get("items", [])}


def data_api_stats(token: str, ids: list[str]) -> dict:
    """IMP-017: live public counters through OAuth (scope youtube.readonly, or youtube which covers it).
    Unlike the Analytics API these are not delayed, so a clip has numbers at 24 hours."""
    url = "https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(
        {"part": "statistics", "id": ",".join(ids)})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return {i["id"]: {k: int(v) for k, v in i.get("statistics", {}).items() if v.isdigit()}
                for i in json.loads(r.read()).get("items", [])}


def main() -> int:
    now = datetime.now(BKK)
    today = now.date().isoformat()
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"videos": {}}
    vids = published_videos()
    key = os.environ.get("YT_API_KEY")
    if key and vids:  # durable fallback: public counters
        stats = public_stats(key, [v["video_id"] for v in vids])
        for v in vids:
            if v["video_id"] in stats:
                rec = data["videos"].setdefault(v["content_id"], {"video_id": v["video_id"], "snapshots": {}})
                rec["public_stats"] = {**stats[v["video_id"]], "as_of": now.isoformat(timespec="minutes")}
    try:
        token = access_token()
    except urllib.error.HTTPError as e:  # Testing-mode refresh tokens expire after 7 days
        token = None
        data["auth_error"] = f"{today}: refresh token rejected ({e.code}); re-authorize in OAuth Playground and update YT_REFRESH_TOKEN"
        print(f"::warning::YouTube Analytics token rejected ({e.code}) - re-authorize (knowledge/analytics_setup.md)")
    if not token:
        if key and vids:
            data["fetched_at"] = now.isoformat(timespec="seconds")
            OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print("public counters only (Data API key); Analytics not available")
            return 0
        print("YouTube Analytics not connected (YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN missing): nothing written")
        return 0
    data.pop("auth_error", None)
    if vids:  # IMP-017: live counters, not delayed like the Analytics API
        try:
            stats = data_api_stats(token, [v["video_id"] for v in vids])
            for v in vids:
                if v["video_id"] in stats:
                    rec = data["videos"].setdefault(v["content_id"], {"video_id": v["video_id"], "snapshots": {}})
                    rec["public_stats"] = {**stats[v["video_id"]], "as_of": now.isoformat(timespec="minutes"),
                                           "source": "YouTube Data API videos.list (OAuth)"}
            data["data_api"] = {"ok": True, "videos": len(stats), "checked_at": now.isoformat(timespec="minutes")}
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            need = "insufficient" in body.lower() or "scope" in body.lower()
            data["data_api"] = {"ok": False, "http": e.code, "error": body,
                                "fix": "re-authorize with scope youtube.readonly added (knowledge/analytics_setup.md)" if need else None}
            print(f"::warning::YouTube Data API videos.list failed ({e.code})" + (": token lacks youtube.readonly" if need else ""))
        except Exception as e:
            data["data_api"] = {"ok": False, "error": str(e)[:200]}
    # Which channel did the owner authorize? List that channel's own videos (last 90 days).
    try:
        top = query(token, startDate=(now - timedelta(days=90)).date().isoformat(), endDate=today,
                    metrics="views", dimensions="video", sort="-views", maxResults=50)
        mine = [r[0] for r in top.get("rows") or []]
        ours = {v["video_id"] for v in vids}
        data["channel_check"] = {"videos_seen": len(mine), "bco_videos_seen": len(ours & set(mine)),
                                 "note": "0 จาก BCO = ยังไม่มีข้อมูล (YouTube ประมวลผลช้า) หรือ token อนุญาตช่องอื่น ไม่ใช่ Brand Chapter One"}
    except Exception as e:
        data["channel_check"] = {"error": str(e)[:200]}
    data.update(source="YouTube Analytics API v2 (yt-analytics.readonly)", fetched_at=now.isoformat(timespec="seconds"),
                note="YouTube ประมวลผลข้อมูลช้าประมาณ 1-2 วัน ตัวเลขของวันล่าสุดอาจยังไม่ครบ")
    errors = []
    for v in vids:
        try:
            r = fetch(token, v, today)
        except Exception as e:  # keep the other videos; report the failure plainly
            errors.append(f"{v['content_id']}: {e}")
            continue
        rec = data["videos"].setdefault(v["content_id"], {"video_id": v["video_id"], "snapshots": {}})
        rec.update(video_id=v["video_id"], published_at=v["published_at"], latest=r["totals"],
                   status="ok" if r["totals"] else "no rows yet",
                   retention=r["retention"], watch_ratio_at_30s=r["watch_ratio_at_30s"], as_of=today)
        if v["published_at"]:
            age_h = (now - datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))).total_seconds() / 3600
            rec["age_hours"] = round(age_h, 1)
        if r["totals"]:
            rec["snapshots"][today] = r["totals"]
    data["errors"] = errors
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"updated {len(data['videos'])} videos" + (f"; errors: {errors}" if errors else ""))
    return 1 if errors and not data["videos"] else 0


if __name__ == "__main__":
    sys.exit(main())
