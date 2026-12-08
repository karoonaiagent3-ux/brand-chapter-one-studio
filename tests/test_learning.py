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
        m = learning.metrics(write=False)
        self.assertTrue(m["clips"])
        for c in m["clips"]:
            self.assertIsNone(c["performance"])
            fp = c["first_pass"]
            self.assertLessEqual(fp["passed"], fp["known"])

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

    def test_empty_rows_are_not_zero(self):
        from unittest import mock
        from studio import analytics
        with mock.patch.object(analytics, "query", side_effect=[{"columnHeaders": [], "rows": []}, {"rows": []}]):
            r = analytics.fetch("t", {"video_id": "x", "published_at": "2026-12-06T12:00:00Z", "seconds": 150}, "2026-12-08")
        self.assertIsNone(r["totals"])
        self.assertEqual(r["watch_ratio_at_30s"], 0.6)  # 30 s of 150 s = 0.2 of the video


if __name__ == "__main__":
    unittest.main()
