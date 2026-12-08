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


if __name__ == "__main__":
    unittest.main()
