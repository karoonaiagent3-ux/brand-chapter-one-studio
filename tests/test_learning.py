import json
import tempfile
import unittest
from pathlib import Path

from studio import learning


class LearningTest(unittest.TestCase):
    def test_repo_knowledge_base_is_valid(self):
        self.assertEqual(learning.check(), [])

    def test_check_rejects_entry_without_url(self):
        with tempfile.TemporaryDirectory() as d:
            old = learning.KB
            learning.KB = Path(d)
            try:
                bad = {f: None for f in learning.ENTRY_FIELDS}
                bad.update(id="KB-9", date="2026-12-08", agent="qa", kind="learning", reliability="high", status="new",
                           sources=[{"url": "made-up", "accessed": "2026-12-08", "published": "not shown"}])
                (Path(d) / "entries.jsonl").write_text(json.dumps(bad) + "\n", encoding="utf-8")
                self.assertTrue(any("real URL" in e for e in learning.check()))
            finally:
                learning.KB = old

    def test_metrics_never_invent_performance(self):
        # Performance is only ever copied from knowledge/performance.json (YouTube Analytics); a clip
        # with no real numbers there must stay None. (Before analytics was connected every clip was
        # None, and the old test asserted exactly that, so it broke once real views arrived.)
        p = learning.KB / "performance.json"
        real = json.loads(p.read_text(encoding="utf-8")).get("videos", {}) if p.exists() else {}
        m = learning.metrics(write=False)
        self.assertTrue(m["clips"])
        for c in m["clips"]:
            v = real.get(c["content_id"]) or {}
            perf = c["performance"]
            if not v.get("latest") and not v.get("public_stats"):
                self.assertIsNone(perf, c["content_id"])
            elif v.get("latest"):
                for k, val in perf.items():
                    if k in v["latest"]:
                        self.assertEqual(val, v["latest"][k], (c["content_id"], k))
            fp = c["first_pass"]
            self.assertLessEqual(fp["passed"], fp["known"])

    def test_metrics_without_analytics_file_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            old = learning.KB
            learning.KB = Path(d)
            try:
                self.assertIsNone(learning._performance("BCO-001"))
            finally:
                learning.KB = old

    def test_photo_share_exact_third_passes(self):
        # BCO-005 has 10 photo scenes of 30: exactly 1/3 must pass, the rounded 0.333 must not fail it
        c = next(c for c in learning.metrics(write=False)["clips"] if c["content_id"] == "BCO-005")
        self.assertEqual(c["photo_share"], 0.333)
        self.assertTrue(c["first_pass"]["checks"]["photo_share_ge_033"])

    def test_caption_stats(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.srt"
            p.write_text("1\n00:00:00,000 --> 00:00:01,000\nshort\n\n2\n00:00:01,000 --> 00:00:02,000\n"
                         "this caption is far too long to read in one second\n", encoding="utf-8")
            s = learning.caption_stats(p)
            self.assertEqual(s["events"], 2)
            self.assertEqual(s["over_20cps"], 1)



class AnalyticsTest(unittest.TestCase):
    def test_without_secrets_writes_nothing(self):
        import os
        from studio import analytics
        for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
            os.environ.pop(k, None)
        self.assertIsNone(analytics.access_token())

    def test_published_videos_are_real_public_uploads(self):
        from studio import analytics
        for v in analytics.published_videos():
            self.assertTrue(v["video_id"])
            self.assertTrue(v["content_id"].startswith("BCO-"))

    def test_intro_ratio_from_curve(self):
        from unittest import mock
        from studio import analytics
        resp = [{"columnHeaders": [{"name": m} for m in analytics.METRICS], "rows": [[10, 5, 60, 33.0, 1, 0, 0, 0]]},
                {"rows": [[0.1, 0.8, 0.5], [0.2, 0.6, 0.5], [0.5, 0.3, 0.5]]}]
        with mock.patch.object(analytics, "query", side_effect=resp):
            r = analytics.fetch("t", {"video_id": "x", "published_at": "2026-12-06T12:00:00Z", "seconds": 150}, "2026-12-08")
        self.assertEqual(r["totals"]["views"], 10)
        self.assertEqual(r["watch_ratio_at_30s"], 0.6)  # 30 s of 150 s = 0.2 of the video

    def test_empty_rows_are_not_zero(self):
        from unittest import mock
        from studio import analytics
        with mock.patch.object(analytics, "query", side_effect=[{"columnHeaders": [], "rows": []}, {"rows": []}]):
            r = analytics.fetch("t", {"video_id": "x", "published_at": "2026-12-06T12:00:00Z", "seconds": 150}, "2026-12-08")
        self.assertIsNone(r["totals"])


if __name__ == "__main__":
    unittest.main()


class ApprovedImprovementsTest(unittest.TestCase):
    """IMP-005/006/007, owner approved 8 Dec 2026."""

    def _fake(self, status):
        from studio.publisher import MakePlatform
        yt = MakePlatform.__new__(MakePlatform)
        yt.name, calls, state = "youtube", [], {"st": dict(status)}

        def api(method, path, qs, body=None):
            calls.append((method, body))
            if method == "PUT":
                state["st"] = {**body["status"], "madeForKids": body["status"]["selfDeclaredMadeForKids"]}
                return 200, {"status": dict(state["st"])}
            shown = {k: v for k, v in state["st"].items() if k != "containsSyntheticMedia"}   # as YouTube reads do
            return 200, {"items": [{"status": shown}]}
        yt.yt_api = api
        return yt, calls

    def test_ai_label_keeps_privacy_and_schedule(self):
        yt, calls = self._fake({"privacyStatus": "private", "publishAt": "2026-12-09T12:00:00Z", "uploadStatus": "processed",
                                "license": "youtube", "embeddable": True, "publicStatsViewable": True, "madeForKids": False})
        r = yt.set_ai_label("x")
        put = [b for m, b in calls if m == "PUT"][0]["status"]
        self.assertTrue(put["containsSyntheticMedia"] and put["embeddable"] and put["publicStatsViewable"])
        self.assertEqual(put["publishAt"], "2026-12-09T12:00:00Z")
        self.assertNotIn("uploadStatus", put)
        self.assertTrue(r["ai_label"] and r["privacy_kept"])

    def test_ai_label_trusts_write_echo_not_reads(self):
        yt, calls = self._fake({"privacyStatus": "public", "embeddable": False, "publicStatsViewable": False})
        r = yt.set_ai_label("x")
        self.assertTrue(r["ai_label"] and r["embeddable"] and r["publicStatsViewable"])

    def test_meta_has_label_cover_and_one_credits_link(self):
        from studio.publisher import build_meta
        from studio.ticket import Ticket
        root = Path(__file__).resolve().parents[1]
        tp = root / "content/BCO-003/ticket.json"     # built directly: other tests patch Ticket.load
        t = Ticket(json.loads(tp.read_text(encoding="utf-8")), tp)
        meta = build_meta(t, json.loads((root / "content/BCO-003/script.json").read_text(encoding="utf-8")), "youtube")
        self.assertTrue(meta["synthetic_content_label"])
        self.assertTrue(meta["thumbnail"].endswith("BCO-003-thumb-A.jpg"))
        self.assertEqual(meta["description"].count("/credits/BCO-003"), 1)
        self.assertNotIn("commons.wikimedia.org", meta["description"])

    def test_blueprint_label_and_thumb_route(self):
        root = Path(__file__).resolve().parents[1]
        b = json.loads((root / "make/bco-publisher.blueprint.json").read_text(encoding="utf-8"))
        mods = json.dumps(b)
        self.assertIn('"containsSyntheticMedia": true', mods)
        self.assertIn("youtube:setVideoThumbnail", mods)
        self.assertIn('"b": "yt_thumb"', mods)


class DirectPlatformTest(unittest.TestCase):
    """Publishing straight to YouTube/Facebook from Actions (Make credits ran out, 11 Dec 2026)."""

    def setUp(self):
        import os
        self.env = {"YT_CLIENT_ID": "c", "YT_CLIENT_SECRET": "s", "YT_REFRESH_TOKEN": "r", "FB_PAGE_TOKEN": "p"}
        self._old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        import os
        for k, v in self._old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def _plat(self, name, answers):
        import json
        from studio import publisher
        p = publisher.DirectPlatform(name)
        seen = []

        def http(req, timeout, who):
            seen.append((req.get_method(), req.full_url, req.data))
            for key, (code, headers, body) in answers.items():
                if key in req.full_url:
                    return code, headers, json.dumps(body).encode() if body is not None else b""
            raise AssertionError(req.full_url)
        p._http = http
        return p, seen

    def test_youtube_upload_is_private_and_scheduled(self):
        import json
        p, seen = self._plat("youtube", {
            "oauth2": (200, {}, {"access_token": "t"}),
            "release": (200, {}, None),
            "uploadType=resumable": (200, {"Location": "https://upload.example/session"}, {}),
            "upload.example/session": (200, {}, {"id": "vid1", "status": {"privacyStatus": "private",
                                                                          "publishAt": "2026-12-11T12:00:00Z", "uploadStatus": "uploaded"}}),
        })
        r = p._call({"action": "yt_upload", "video_url": "https://release/x.mp4", "title": "T", "description": "D #BCO-006r1",
                     "tags": ["a"], "publish_at": "2026-12-11T12:00:00Z"}, timeout=10)
        self.assertEqual(r["post"], {"id": "vid1", "privacy": "private", "publish_at": "2026-12-11T12:00:00Z", "upload_status": "uploaded"})
        meta = json.loads(next(d for m, u, d in seen if "resumable" in u))
        self.assertEqual(meta["status"]["privacyStatus"], "private")
        self.assertEqual(meta["status"]["publishAt"], "2026-12-11T12:00:00Z")
        self.assertEqual(meta["snippet"]["categoryId"], "27")

    def test_yt_api_delete_and_status_shape(self):
        p, seen = self._plat("youtube", {"oauth2": (200, {}, {"access_token": "t"}),
                                         "/v3/videos?id=v": (204, {}, None)})
        code, body = p.yt_api("DELETE", "/v3/videos", {"id": "v"})
        self.assertEqual((code, body), (204, {}))
        self.assertEqual(seen[-1][0], "DELETE")

    def test_facebook_upload_by_link(self):
        p, seen = self._plat("facebook", {"/videos": (200, {}, {"id": "fb9"})})
        r = p._call({"action": "fb_upload", "video_url": "https://release/v.mp4", "title": "T", "description": "D"})
        self.assertEqual(r["post"]["id"], "fb9")
        self.assertIn(b"file_url=https", seen[0][2])

    def test_direct_wins_after_private_test(self):
        import os, tempfile
        from pathlib import Path
        from studio import publisher
        old_state, old_be = publisher.STATE, os.environ.get("PUBLISH_BACKEND")
        with tempfile.TemporaryDirectory() as d:
            publisher.STATE = Path(d)
            os.environ["PUBLISH_BACKEND"] = "simulated"
            try:
                self.assertEqual(publisher.backend(), "simulated")
                (Path(d) / "direct_ready.json").write_text("{}")
                self.assertEqual(publisher.backend(), "direct")
                self.assertIsInstance(publisher.platform("youtube"), publisher.DirectPlatform)
            finally:
                publisher.STATE = old_state
                os.environ.pop("PUBLISH_BACKEND") if old_be is None else os.environ.__setitem__("PUBLISH_BACKEND", old_be)
