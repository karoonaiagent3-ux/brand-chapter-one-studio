"""Publisher & Channel Manager.

Rules this module enforces:
  * Publishes only the exact render version that passed script review, final
    fact-check, final QC and the Executive Producer (Ticket.publish_gate).
  * Draft mode / Auto Publish OFF: nothing is sent; the clip waits for the owner.
  * Idempotent: an attempt is written to the ticket *before* calling the platform.
    If a call times out or the result is unclear, the next run first searches the
    platform for the clip's marker (e.g. "#BCO-001r3") and only uploads if no post exists.
  * "published" is recorded only after the platform itself confirms status + URL.
  * Stopping Auto Publish freezes the queue and tries to cancel every post already
    scheduled on a platform, recording the real cancel result per post.

Platforms are reached directly from GitHub Actions (DirectPlatform: YouTube Data API with
an OAuth refresh token, Facebook Graph API with a Page token, both kept as repo secrets).
The older Make route (MakePlatform) is kept as a fallback. A file-backed simulator stands
in until the accounts are connected and the private test has passed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from .ticket import Ticket, ROOT, BKK, now_iso, atomic_write_json

STATE = ROOT / "state"
CONTROL = STATE / "control.json"


# ------------------------------------------------------------------ control
def control() -> dict:
    if CONTROL.exists():
        return json.loads(CONTROL.read_text(encoding="utf-8"))
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    return {"auto_publish": cfg["mode"]["auto_publish"], "mode": cfg["mode"]["publishing"],
            "queue_paused": False, "history": []}


def save_control(c: dict) -> None:
    atomic_write_json(CONTROL, c)


# ------------------------------------------------------------------ platforms
class PlatformTimeout(Exception):
    pass


class SimulatedPlatform:
    """Stand-in for YouTube/Facebook while accounts aren't connected in Make.
    Can be told to 'time out after committing' to test check-before-retry."""

    can_find = True

    def __init__(self, name: str, store: Path | None = None):
        self.name = name
        self.store = store or STATE / f"sim_{name}.json"
        self.fail_next_after_commit = False

    def _load(self):
        return json.loads(self.store.read_text()) if self.store.exists() else {"posts": []}

    def _save(self, d):
        atomic_write_json(self.store, d)

    def find(self, marker: str):
        return next((p for p in self._load()["posts"] if marker in p["description"]), None)

    def upload(self, video: str, meta: dict, publish_at: str | None):
        d = self._load()
        pid = f"sim-{self.name}-{len(d['posts']) + 1:04}"
        post = {"id": pid, "title": meta["title"], "description": meta["description"], "video": video,
                "status": "scheduled" if publish_at else "public", "publish_at": publish_at,
                "url": f"https://sim.local/{self.name}/{pid}", "simulated": True}
        d["posts"].append(post)
        self._save(d)
        if self.fail_next_after_commit:
            self.fail_next_after_commit = False
            raise PlatformTimeout("simulated timeout after the platform accepted the upload")
        return post

    def status(self, post_id: str):
        return next((p for p in self._load()["posts"] if p["id"] == post_id), None)

    def cancel(self, post_id: str):
        d = self._load()
        for p in d["posts"]:
            if p["id"] == post_id and p["status"] == "scheduled":
                p["status"] = "cancelled"
                self._save(d)
                return {"cancelled": True, "status": "cancelled"}
        st = self.status(post_id)
        return {"cancelled": False, "status": st["status"] if st else "not_found"}


REPO = os.environ.get("GITHUB_REPOSITORY", "karoonaiagent3-ux/brand-chapter-one-studio")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def release_url(path: str) -> str:
    """A short-lived (about 5 minutes) direct download link for a video stored in the
    private GitHub release, made right before Make fetches it. Nothing permanent is shared."""
    name = Path(path).name
    tid = Path(path).parts[1] if Path(path).parts[0] == "content" else name.split("-")[0] + "-" + name.split("-")[1]
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise RuntimeError("ไม่มี GH_TOKEN สำหรับสร้างลิงก์ไฟล์ให้ Make")
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "User-Agent": "bco-studio"}
    rel = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/releases/tags/content-{tid}", headers=h), timeout=30).read())
    asset = next((a for a in rel["assets"] if a["name"] == name), None)
    if not asset:
        raise RuntimeError(f"ไม่พบไฟล์ {name} ใน release content-{tid}")
    req = urllib.request.Request(asset["url"], headers={**h, "Accept": "application/octet-stream"})
    try:
        urllib.request.build_opener(_NoRedirect).open(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
        raise
    raise RuntimeError("GitHub ไม่ได้ให้ลิงก์ดาวน์โหลดชั่วคราว")


def repo_file_url(path: str) -> str:
    """A short-lived download link for a file kept in the private repo (a cover image): the
    contents API answers a private repo with a raw link that carries a temporary token."""
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise RuntimeError("ไม่มี GH_TOKEN สำหรับสร้างลิงก์ไฟล์ให้ Make")
    h = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "User-Agent": "bco-studio"}
    meta = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/contents/{path}?ref=main", headers=h), timeout=30).read())
    if not meta.get("download_url"):
        raise RuntimeError(f"GitHub ไม่ได้ให้ลิงก์ของ {path}")
    return meta["download_url"]


# Owner approved 8 Dec: videos can be embedded and show their view count.
SHARE_SETTINGS = {"embeddable": True, "publicStatsViewable": True}


class MakePlatform:
    """One Make scenario (free plan, started by a Custom Webhook) holds the YouTube and
    Facebook connections. Actions: yt_upload, yt_api (find/status/delete), fb_upload, fb_info.
    The scenario answers through a Webhook Response module. Blueprint: make/bco-publisher.blueprint.json"""

    can_find = True

    def __init__(self, name: str):
        self.name = name
        self.url = os.environ.get("MAKE_PUBLISHER_WEBHOOK")
        self.key = os.environ.get("MAKE_WEBHOOK_KEY", "")
        if not self.url:
            raise RuntimeError("ยังไม่ได้ตั้ง MAKE_PUBLISHER_WEBHOOK (ต้องเชื่อม YouTube/Facebook ใน Make ก่อน)")
        self.can_find = name == "youtube"   # Facebook has no lookup in the free scenario: never resend blindly

    def _call(self, payload: dict, timeout=90):
        h = {"Content-Type": "application/json"}
        if self.key:
            h["x-make-apikey"] = self.key
        req = urllib.request.Request(self.url, data=json.dumps(payload, ensure_ascii=False).encode(), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode()
        except TimeoutError as e:
            raise PlatformTimeout(str(e))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Make ตอบ {e.code}: {e.read().decode(errors='replace')[:300]}")
        try:
            return json.loads(body)
        except ValueError:
            raise RuntimeError(f"Make ตอบไม่ใช่ JSON: {body[:200]}")

    def yt_api(self, method: str, path: str, qs: dict, body=None):
        r = self._call({"action": "yt_api", "method": method, "path": path,
                        "qs": [{"key": k, "value": str(v)} for k, v in qs.items()],
                        "body": json.dumps(body) if body else ""})
        code, b = r.get("status"), r.get("body")
        # On 6 Dec the Make module's Method field was fixed to GET, so a DELETE came back as a
        # video list with 200 and was counted as deleted. A list answer to a write is a failure.
        if method != "GET" and isinstance(b, dict) and str(b.get("kind", "")).endswith("ListResponse"):
            raise RuntimeError(f"Make ส่ง {method} เป็น GET: ช่อง Method ในโมดูล YouTube 'Make an API Call' ต้องแมปเป็น {{{{1.method}}}}")
        return code, b

    @staticmethod
    def _yt_status(st: dict) -> str:
        if st.get("uploadStatus") in ("failed", "rejected", "deleted"):
            return st["uploadStatus"]
        if st.get("privacyStatus") == "private":
            return "scheduled" if st.get("publishAt") else "private"
        return st.get("privacyStatus", "unknown")

    def find(self, marker):
        if self.name != "youtube":
            return None
        _, ch = self.yt_api("GET", "/v3/channels", {"part": "contentDetails", "mine": "true"})
        uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        _, pl = self.yt_api("GET", "/v3/playlistItems", {"part": "snippet,status", "playlistId": uploads, "maxResults": 25})
        for it in pl.get("items", []):
            if marker in it["snippet"].get("description", ""):
                vid = it["snippet"]["resourceId"]["videoId"]
                return self.status(vid)
        return None

    def upload(self, video, meta, publish_at):
        url = release_url(video)
        if self.name == "youtube":
            r = self._call({"action": "yt_upload", "video_url": url, "file_name": Path(video).name,
                            "title": meta["title"], "description": meta["description"], "tags": meta.get("tags", []),
                            "publish_at": publish_at or ""}, timeout=600)
            p = r["post"]
            st = self._yt_status({"privacyStatus": p.get("privacy"), "publishAt": p.get("publish_at"),
                                  "uploadStatus": p.get("upload_status")})
            out = {"id": p["id"], "status": st, "url": f"https://youtu.be/{p['id']}", "publish_at": p.get("publish_at") or None}
            for step, fn in (("ai_label", lambda: self.set_ai_label(p["id"])),
                             ("thumbnail", lambda: self.set_thumbnail(p["id"], meta["thumbnail"]) if meta.get("thumbnail") else None)):
                try:
                    out[step] = fn()
                except Exception as e:   # the video is already up: report, don't fail the publish
                    out[step] = {"error": str(e)[:300]}
            return out
        r = self._call({"action": "fb_upload", "video_url": url, "title": meta["title"],
                        "description": meta["description"]}, timeout=600)
        pid = r["post"]["id"]
        return {"id": pid, "status": "public", "url": f"https://www.facebook.com/{pid}", "publish_at": None}

    # ---- after-upload steps (owner approved 8 Dec: IMP-005 thumbnails, IMP-007 AI label)
    def set_ai_label(self, vid: str, also: dict | None = None) -> dict:
        """Turn on YouTube's altered/synthetic content label (AI narration). videos.update with
        part=status replaces every status field, so the current values are read and sent back
        unchanged with only containsSyntheticMedia flipped (plus SHARE_SETTINGS); YouTube reads never show
        the label, so it is checked in the write response and the rest is read back."""
        _, cur = self.yt_api("GET", "/v3/videos", {"part": "status", "id": vid})
        items = (cur or {}).get("items", [])
        if not items:
            return {"id": vid, "ai_label": None, "error": "not found"}
        st = items[0]["status"]
        also = also if also is not None else SHARE_SETTINGS
        keep = {k: st[k] for k in ("privacyStatus", "embeddable", "license", "publicStatsViewable", "publishAt") if k in st}
        body = {"id": vid, "status": {**keep, "selfDeclaredMadeForKids": bool(st.get("madeForKids", False)),
                                      "containsSyntheticMedia": True, **also}}
        code, put = self.yt_api("PUT", "/v3/videos", {"part": "status"}, body)
        # videos.list never returns containsSyntheticMedia; only the write response echoes it
        echoed = ((put or {}).get("status") or {}).get("containsSyntheticMedia")
        _, back = self.yt_api("GET", "/v3/videos", {"part": "status", "id": vid})
        b = back["items"][0]["status"]
        return {"id": vid, "ai_label": echoed is True, "changed": True, "http": code,
                **{k: b.get(k) for k in also},
                "privacy_kept": b.get("privacyStatus") == st.get("privacyStatus")
                and b.get("publishAt") == st.get("publishAt")}

    def set_thumbnail(self, vid: str, image: str) -> dict:
        """Upload the designed cover through the Make route 'yt_thumb' (Set a Video Thumbnail).
        Needs that route in the scenario and a phone-verified channel; any failure is reported,
        never retried blindly, and never blocks the upload."""
        try:
            r = self._call({"action": "yt_thumb", "video_id": vid, "image_url": repo_file_url(image),
                            "file_name": Path(image).name}, timeout=180)
        except RuntimeError as e:
            msg = str(e)
            if "ไม่ใช่ JSON" in msg and "Accepted" in msg:
                msg = "ยังไม่มีเส้นทาง yt_thumb ใน Make scenario"
            return {"id": vid, "thumbnail": False, "error": msg[:300]}
        return {"id": vid, "thumbnail": bool(r.get("ok")), "url": r.get("thumb")}

    def status(self, post_id):
        if self.name != "youtube":
            return {"id": post_id, "status": "public", "url": f"https://www.facebook.com/{post_id}"}
        code, b = self.yt_api("GET", "/v3/videos", {"part": "status", "id": post_id})
        items = (b or {}).get("items", [])
        if not items:
            return None
        st = items[0]["status"]
        return {"id": post_id, "status": self._yt_status(st), "url": f"https://youtu.be/{post_id}",
                "publish_at": st.get("publishAt")}

    def cancel(self, post_id):
        if self.name != "youtube":
            return {"cancelled": False, "status": "public", "note": "Facebook ลงทันทีตอน 19:00 ยกเลิกย้อนหลังจากระบบไม่ได้"}
        st = self.status(post_id)
        if not st or st["status"] != "scheduled":
            return {"cancelled": False, "status": st["status"] if st else "not_found"}
        try:
            self.yt_api("DELETE", "/v3/videos", {"id": post_id})
        except RuntimeError as e:
            return {"cancelled": False, "status": st["status"], "error": str(e)[:300]}
        after = self.status(post_id)     # believe YouTube, not the call's status code
        gone = after is None
        return {"cancelled": gone, "status": "cancelled" if gone else after["status"],
                **({} if gone else {"error": "YouTube ยังมีวิดีโอนี้อยู่หลังสั่งลบ"})}


YT_API = "https://www.googleapis.com/youtube"
YT_UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
FB_PAGE_ID_DEFAULT = "1548894991632221"   # Brand Chapter One page, as read back by the Make test on 6 Dec


def direct_creds(name: str | None = None) -> bool:
    yt = all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    fb = bool(os.environ.get("FB_PAGE_TOKEN"))
    return {"youtube": yt, "facebook": fb}.get(name, yt and fb)


class DirectPlatform(MakePlatform):
    """Talks to YouTube and Facebook straight from the runner, answering the same actions the
    Make scenario answered (yt_upload, yt_api, yt_thumb, fb_upload, fb_info) in the same shape,
    so find/status/cancel/AI label/thumbnail work unchanged and no Make credits are used.
    Secrets: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, FB_PAGE_TOKEN (+ optional FB_PAGE_ID)."""

    def __init__(self, name: str):
        self.name = name
        self.can_find = name == "youtube"
        self._tok = None
        if not direct_creds(name):
            need = "YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN" if name == "youtube" else "FB_PAGE_TOKEN"
            raise RuntimeError(f"ยังไม่ได้ตั้ง secret {need} ใน GitHub")
        self.page = os.environ.get("FB_PAGE_ID") or FB_PAGE_ID_DEFAULT
        self.graph = f"https://graph.facebook.com/{os.environ.get('FB_GRAPH_VERSION', 'v26.0')}"

    # ---- plumbing
    @staticmethod
    def _http(req, timeout, who):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, dict(r.headers), r.read()
        except TimeoutError as e:
            raise PlatformTimeout(str(e))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{who} ตอบ {e.code}: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            if isinstance(e.reason, TimeoutError) or "timed out" in str(e.reason):
                raise PlatformTimeout(str(e))
            raise

    def _token(self) -> str:
        if not self._tok:
            data = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"],
                                           "client_secret": os.environ["YT_CLIENT_SECRET"],
                                           "refresh_token": os.environ["YT_REFRESH_TOKEN"],
                                           "grant_type": "refresh_token"}).encode()
            _, _, b = self._http(urllib.request.Request("https://oauth2.googleapis.com/token", data=data), 30, "Google OAuth")
            self._tok = json.loads(b)["access_token"]
        return self._tok

    def _yt(self, method, url, body: bytes | None = None, ctype="application/json", timeout=90, extra=None):
        h = {"Authorization": f"Bearer {self._token()}", **(extra or {})}
        if body is not None:
            h["Content-Type"] = ctype
        return self._http(urllib.request.Request(url, data=body, headers=h, method=method), timeout, "YouTube")

    def _fetch(self, url: str, timeout=300) -> bytes:
        return self._http(urllib.request.Request(url, headers={"User-Agent": "bco-studio"}), timeout, "ดาวน์โหลดไฟล์")[2]

    def _fb(self, method, path, params: dict, timeout=90):
        q = urllib.parse.urlencode({**params, "access_token": os.environ["FB_PAGE_TOKEN"]})
        url = f"{self.graph}/{path}"
        req = urllib.request.Request(url, data=q.encode(), method="POST") if method == "POST" \
            else urllib.request.Request(f"{url}?{q}")
        return json.loads(self._http(req, timeout, "Facebook")[2])

    # ---- the scenario's routes
    def _call(self, payload: dict, timeout=90):
        a = payload["action"]
        if a == "yt_api":
            qs = urllib.parse.urlencode({x["key"]: x["value"] for x in payload.get("qs", [])})
            body = payload.get("body") or None
            code, _, b = self._yt(payload["method"], f"{YT_API}{payload['path']}?{qs}",
                                  body.encode() if body else None, timeout=timeout)
            return {"ok": True, "status": code, "body": json.loads(b) if b.strip() else {}}
        if a == "yt_upload":
            data = self._fetch(payload["video_url"])
            status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}
            if payload.get("publish_at"):
                status["publishAt"] = payload["publish_at"]
            meta = {"snippet": {"title": payload["title"], "description": payload["description"],
                                "tags": payload.get("tags") or [], "categoryId": "27"}, "status": status}
            _, h, _ = self._yt("POST", f"{YT_UPLOAD}/videos?uploadType=resumable&part=snippet,status&notifySubscribers=true",
                               json.dumps(meta).encode(), "application/json; charset=UTF-8", 60,
                               {"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(data))})
            loc = next((v for k, v in h.items() if k.lower() == "location"), None)
            if not loc:
                raise RuntimeError("YouTube ไม่ได้ให้ลิงก์อัปโหลด")
            _, _, b = self._yt("PUT", loc, data, "video/mp4", timeout)
            v = json.loads(b)
            return {"ok": True, "post": {"id": v["id"], "privacy": v["status"].get("privacyStatus"),
                                         "publish_at": v["status"].get("publishAt"),
                                         "upload_status": v["status"].get("uploadStatus")}}
        if a == "yt_thumb":
            img = self._fetch(payload["image_url"], 60)
            ctype = "image/png" if payload.get("file_name", "").endswith(".png") else "image/jpeg"
            _, _, b = self._yt("POST", f"{YT_UPLOAD}/thumbnails/set?videoId={payload['video_id']}&uploadType=media",
                               img, ctype, timeout)
            items = json.loads(b).get("items") or [{}]
            best = items[0].get("maxres") or items[0].get("high") or items[0].get("default") or {}
            return {"ok": True, "thumb": best.get("url")}
        if a == "fb_upload":
            r = self._fb("POST", f"{self.page}/videos", {"file_url": payload["video_url"], "title": payload["title"],
                                                         "description": payload["description"]}, timeout)
            return {"ok": True, "post": {"id": r["id"]}}
        if a == "fb_info":
            return {"ok": True, "page": self._fb("GET", self.page, {"fields": "id,name,link"})}
        raise RuntimeError(f"ไม่รู้จักคำสั่ง {a}")


def backend() -> str:
    """'direct' once the YouTube/Facebook secrets exist AND the private test passed
    (state/direct_ready.json, written by studio.publish_check); that wins over Make.
    Otherwise 'make' on the same terms (state/make_ready.json), else the simulator.
    PUBLISH_BACKEND=direct|make|simulated forces one."""
    env = os.environ.get("PUBLISH_BACKEND", "simulated")
    if env not in ("simulated", "make"):
        return env
    if direct_creds() and (STATE / "direct_ready.json").exists():
        return "direct"
    if env == "make":
        return env
    if os.environ.get("MAKE_PUBLISHER_WEBHOOK") and (STATE / "make_ready.json").exists():
        return "make"
    return "simulated"


def platform(name: str):
    b = backend()
    return SimulatedPlatform(name) if b == "simulated" else DirectPlatform(name) if b == "direct" else MakePlatform(name)


def live_platform(name: str):
    """For owner tools (yt_fix, checks): the real account, directly if the secrets exist, else via Make."""
    return DirectPlatform(name) if direct_creds(name) else MakePlatform(name)


# ------------------------------------------------------------------ metadata
def build_meta(t: Ticket, script: dict, platform_name: str) -> dict:
    rv = t.data["versions"]["render"]
    marker = f"#{t.id}r{rv}"
    title = t.data.get("chosen_title") or script["title_options"][0]
    srcs = t.data.get("public_sources", [])
    lang = script.get("language", "th")
    if lang == "en":
        lines = ["", "AI-generated narration · graphics and music made by the channel",
                 f"This channel is not affiliated with {script.get('brand', 'the brand featured')}",
                 "#BrandChapterOne #BrandHistory "]
    else:
        lines = ["", "เสียงบรรยายสร้างด้วย AI · กราฟิกและดนตรีสร้างโดยช่อง",
                 f"ช่องนี้ไม่มีส่วนเกี่ยวข้องกับ {script.get('brand', 'แบรนด์ที่กล่าวถึง')}",
                 "#BrandChapterOne #จุดเริ่มต้นของแบรนด์ "]
    # The post text carries no source or credit list (owner's request, 7 Dec). Sources stay in
    # research.md; every photo is credited on screen under the photo, as its licence asks.
    cpath = ROOT / "content" / t.id / "images" / "credits.json"
    # One link to a public credits page in TASL form (title, author, source, licence); owner approved
    # this on 8 Dec (IMP-006) in place of a list in the post.
    curl = credits_url(t.id)
    photo_line = ([(f"Photo credits: {curl}" if lang == "en" else f"เครดิตภาพ: {curl}")] if cpath.exists() else [])
    thumbs = sorted((ROOT / "content" / t.id / "thumbnails").glob(f"{t.id}-thumb-*.jpg"))
    pick = t.data.get("chosen_thumbnail") or "A"
    thumb = next((str(x.relative_to(ROOT)) for x in thumbs if x.stem.endswith(f"-thumb-{pick}")), None)
    desc = "\n".join([
        script.get("description", ""),
        "",
        lines[1],
        *photo_line,
        lines[2],
        "",
        lines[3] + marker,
    ]).strip()
    return {"title": title[:100], "description": desc, "marker": marker,
            "tags": script.get("tags", []), "language": lang,
            "made_for_kids": False, "synthetic_content_label": True, "thumbnail": thumb}


def credits_url(cid: str) -> str:
    base = os.environ.get("DASHBOARD_URL") or "https://bco-office.karoonaiagent3.workers.dev"
    return f"{base.rstrip('/')}/credits/{cid}"


def _now() -> datetime:
    return datetime.now(BKK)


def next_slot(cfg: dict, exclude: str | None = None) -> str:
    """The next free daily slot: one clip per day (schedule.long_form_per_day), so a slot
    already held by another clip is skipped, and so is one with less than 20 minutes to go."""
    hh, mm = map(int, cfg["schedule"]["publish_time_local"].split(":"))
    per_day = int(cfg["schedule"].get("long_form_per_day", 1))
    now = datetime.now(BKK)
    taken: dict = {}
    for other in Ticket.all():
        if other.id == exclude:
            continue
        pub = other.data.get("publish", {})
        recs = pub.get("platforms", {}).values()
        if pub.get("slot") and any(r.get("post_id") or r.get("waiting_for_slot") for r in recs):
            day = pub["slot"][:10]
            taken[day] = taken.get(day, 0) + 1
    slot = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if slot <= now + timedelta(minutes=20):
        slot += timedelta(days=1)
    while taken.get(slot.isoformat()[:10], 0) >= per_day:
        slot += timedelta(days=1)
    return slot.isoformat()


# ------------------------------------------------------------------ publish
def publish(t: Ticket, owner_override: bool = False) -> dict:
    cfg = json.loads((ROOT / "config" / "studio.json").read_text(encoding="utf-8"))
    ctl = control()
    ok, problems = t.publish_gate()
    result = {"content_id": t.id, "sent": False, "problems": problems, "platforms": {}}
    if not ok:
        return result
    if ctl["queue_paused"]:
        result["problems"].append("คิวเผยแพร่ถูกพักโดยเจ้าของ")
        return result
    ov = t.latest_verdict("owner_approval")
    if ov and ov["verdict"] == "APPROVE" and ov["script_version"] == t.data["versions"]["script"] \
            and ov["render_version"] == t.data["versions"]["render"]:
        owner_override = True   # the owner approved this exact version by email; retries keep that approval
    if not (ctl["auto_publish"] or owner_override):
        result["problems"].append("โหมด Draft: รอเจ้าของตอบอีเมลอนุมัติ")
        return result
    if backend() == "simulated" and not os.environ.get("ALLOW_SIMULATED_PUBLISH"):
        result["problems"].append("ยังไม่ได้เชื่อม YouTube/Facebook (secret ใน GitHub + ทดสอบ publish_test): เก็บการอนุมัติไว้ จะลงเมื่อเชื่อมเสร็จ")
        return result
    script = json.loads((t.dir / "script.json").read_text(encoding="utf-8"))
    rv = t.data["versions"]["render"]
    eo = t.stage("edit")["outputs"]
    pub = t.data["publish"]
    # the slot is fixed the first time this version is sent, so a late run never moves it to tomorrow
    # owner asked in chat to post this exact render as soon as it is approved, not at the next 19:00
    post_now = pub.get("post_now_render") == rv
    if pub.get("slot_render_version") != rv or not pub.get("slot"):
        slot = (_now() + timedelta(minutes=6)).replace(microsecond=0).isoformat() if post_now else next_slot(cfg, exclude=t.id)
        pub.update(slot=slot, slot_render_version=rv)
    publish_at = pub["slot"]
    now = _now()
    slot_dt = datetime.fromisoformat(publish_at)
    t.start("publish")
    for name, pc in cfg["platforms"].items():
        if not pc["enabled"]:
            continue
        rec = t.data["publish"]["platforms"].setdefault(name, {"attempts": []})
        meta = build_meta(t, script, name)
        # each platform gets the file made for it: Facebook the 9:16 reframe, YouTube the 16:9 master
        video = eo.get(pc["video_key"], eo["video"]) if pc.get("video_key") else eo["video"]
        if pc.get("video_key") and not eo.get(pc["video_key"]):
            result["problems"].append(f"{name}: ไม่มีไฟล์ {pc['video_key']} ในไฟล์ v{rv}")
            continue
        if rec.get("post_id") is None and pc.get("post_at_slot") and not post_now and now < slot_dt - timedelta(minutes=2):
            # Facebook has no scheduling in the free Make scenario: the 19:00 job posts it then
            rec["waiting_for_slot"] = publish_at
            result["platforms"][name] = rec
            continue
        plat = platform(name)
        if rec.get("post_id") and rec.get("render_version") == rv:
            if rec.get("status") in ("scheduled", "public") and now < slot_dt + timedelta(minutes=5):
                result["platforms"][name] = rec        # nothing to learn before the slot: save Make operations
                continue
            ca = rec.get("checked_at") or rec.get("confirmed_at")
            if rec.get("status") == "public" and ca and now - datetime.fromisoformat(ca) < timedelta(hours=24):
                result["platforms"][name] = rec        # public and read back today: save Make operations (free plan)
                continue
            try:
                st = plat.status(rec["post_id"])
            except Exception as e:   # a slow status read must not stop the other clips from posting
                result["problems"].append(f"{name}: อ่านสถานะไม่ได้ ({str(e)[:100]})")
                result["platforms"][name] = rec
                continue
            rec.update(status=st["status"] if st else "not_found", checked_at=now_iso())
            result["platforms"][name] = rec
            continue
        # an earlier attempt that never got a clear answer: look before sending again
        if rec["attempts"] and rec["attempts"][-1]["outcome"] in ("sent", "timeout", "error") \
                and rec["attempts"][-1].get("render_version") == rv and not getattr(plat, "can_find", True):
            # no way to look the post up: never risk a double post, ask the owner to check the page
            result["problems"].append(f"{name}: ส่งไปแล้วแต่ไม่ได้คำตอบชัดเจน ({rec['attempts'][-1].get('error', '')[:120]}) "
                                      f"ตรวจหน้าเพจก่อน แล้วสั่งส่งใหม่เองถ้ายังไม่มีคลิป")
            result["platforms"][name] = rec
            continue
        if rec["attempts"] and rec["attempts"][-1]["outcome"] in ("sent", "timeout", "error"):
            found = plat.find(meta["marker"])
            rec["attempts"][-1]["checked_before_retry"] = {"at": now_iso(), "found": bool(found)}
            if found:
                rec.update(post_id=found["id"], status=found["status"], url=found["url"],
                           publish_at=found.get("publish_at"), render_version=rv,
                           simulated=found.get("simulated", False), confirmed_at=now_iso())
                t.log("publisher", "found_existing_post", f"{name}: พบโพสต์เดิม {found['id']} ไม่ส่งซ้ำ")
                t.save()
                result["platforms"][name] = rec
                continue
        rec.pop("waiting_for_slot", None)
        attempt = {"at": now_iso(), "render_version": rv, "marker": meta["marker"], "outcome": "sent"}
        rec["attempts"].append(attempt)
        t.save()  # write intent first: a crash after this point is recovered by the check above
        try:
            post = plat.upload(video, meta, None if pc.get("post_at_slot") else publish_at)
            attempt["outcome"] = "accepted"
            rec.update(post_id=post["id"], status=post["status"], url=post["url"], publish_at=post.get("publish_at"),
                       render_version=rv, simulated=post.get("simulated", False), confirmed_at=now_iso(),
                       **{k: post[k] for k in ("ai_label", "thumbnail") if post.get(k)})
        except PlatformTimeout as e:
            attempt["outcome"] = "timeout"
            attempt["error"] = str(e)
            t.log("publisher", "publish_unclear", f"{name}: หมดเวลา จะตรวจว่ามีโพสต์แล้วหรือยังก่อนส่งซ้ำ")
        except Exception as e:
            attempt["outcome"] = "error"
            attempt["error"] = str(e)
        t.save()
        result["platforms"][name] = rec
    states = [r.get("status") for r in t.data["publish"]["platforms"].values()]
    if states and all(s in ("public", "scheduled") for s in states):
        t.data["status"] = "published" if all(s == "public" for s in states) else "queued"
        t.complete("publish", {"platforms": {k: {kk: v.get(kk) for kk in ("post_id", "status", "url", "simulated")}
                                             for k, v in t.data["publish"]["platforms"].items()}})
    t.save()
    result["sent"] = True
    return result


def stop_auto_publish(by: str = "owner") -> dict:
    """Owner pressed STOP: freeze the queue, then try to cancel everything already
    scheduled on the platforms and report the real outcome for each post."""
    ctl = control()
    ctl.update(auto_publish=False, queue_paused=True)
    ctl["history"].append({"at": now_iso(), "by": by, "action": "stop_auto_publish"})
    save_control(ctl)
    report = []
    for t in Ticket.all():
        for name, rec in t.data["publish"]["platforms"].items():
            if rec.get("status") == "scheduled" and rec.get("post_id"):
                res = platform(name).cancel(rec["post_id"])
                rec.update(status=res.get("status", rec["status"]), cancel_result=res, checked_at=now_iso())
                t.log("publisher", "cancel_scheduled", f"{name} {rec['post_id']}: {res}")
                t.save()
                report.append({"content_id": t.id, "platform": name, "post_id": rec["post_id"],
                               "publish_at": rec.get("publish_at"), "cancelled": res.get("cancelled"),
                               "status_now": res.get("status")})
    ctl["last_stop_report"] = report
    save_control(ctl)
    return {"queue_paused": True, "scheduled_on_platforms": report}


def set_auto_publish(on: bool, by: str = "owner") -> dict:
    if not on:
        return stop_auto_publish(by)
    ctl = control()
    ctl.update(auto_publish=True, queue_paused=False, mode="auto")
    ctl["history"].append({"at": now_iso(), "by": by, "action": "start_auto_publish"})
    save_control(ctl)
    return {"auto_publish": True}


def cancel_and_hold(content_id: str, reason: str, by: str = "owner") -> dict:
    """Owner asked to pull one clip before it goes live: delete the scheduled (still private)
    YouTube upload, stop the 19:00 Facebook post, and hold the ticket. Reports what really happened."""
    t = Ticket.load(content_id)
    report = []
    for name, rec in t.data["publish"]["platforms"].items():
        if rec.get("status") == "scheduled" and rec.get("post_id"):
            res = platform(name).cancel(rec["post_id"])
            rec.update(status=res.get("status", rec["status"]), cancel_result=res, checked_at=now_iso())
            report.append({"platform": name, "post_id": rec["post_id"], "cancelled": res.get("cancelled"),
                           "status_now": res.get("status")})
        elif rec.get("waiting_for_slot") and not rec.get("post_id"):
            rec["waiting_for_slot"] = False
            rec["status"] = "cancelled"
            report.append({"platform": name, "cancelled": True, "status_now": "not posted"})
    t.data["status"] = "hold"
    t.data["hold_reason"] = {"stage": "owner", "reason": reason, "at": now_iso(), "options": []}
    t.log(by, "cancel_and_hold", json.dumps(report, ensure_ascii=False))
    t.save()
    return {"content_id": content_id, "held": True, "platforms": report}
