"""Reliability tests: restart recovery, version-locked approvals, budget hold,
check-before-retry publishing, and STOP Auto Publish.

python -m unittest tests.test_pipeline -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import ticket as tk, publisher as pub  # noqa: E402
from studio.ticket import BKK  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.content = self.tmp / "content"
        self.state = self.tmp / "state"
        self._orig = (tk.CONTENT_DIR, pub.STATE, pub.CONTROL)
        tk.CONTENT_DIR = self.content
        pub.STATE = self.state
        pub.CONTROL = self.state / "control.json"
        os.environ["PUBLISH_BACKEND"] = "simulated"
        os.environ["ALLOW_SIMULATED_PUBLISH"] = "1"
        self._now = pub._now
        pub._now = lambda: datetime.now(BKK) + timedelta(days=3)   # past tonight's slot unless a test says otherwise
        # Ticket.all() default arg was bound at import: rebind
        tk.Ticket.all = classmethod(lambda cls, base=None: (cls(json.loads(p.read_text()), p)
                                                            for p in sorted(self.content.glob("*/ticket.json"))))
        tk.Ticket.load = classmethod(lambda cls, cid, base=None: cls(json.loads((self.content / cid / "ticket.json").read_text()),
                                                                      self.content / cid / "ticket.json"))
        pub.SimulatedPlatform.__init__.__defaults__ = (None,)

    def tearDown(self):
        tk.CONTENT_DIR, pub.STATE, pub.CONTROL = self._orig
        pub._now = self._now
        shutil.rmtree(self.tmp)

    def ready_ticket(self, cid="T-001"):
        t = tk.Ticket.create(cid, "test", {"budget_cap_thb": 0}, base=self.content)
        for s in ["brief", "research", "story"]:
            t.complete(s)
        t.bump_version("script")
        t.complete("script")
        t.record_verdict("fact_rights_reviewer", "script_review", "PASS")
        t.complete("script_review")
        t.complete("graphics")
        t.complete("voice")
        t.bump_version("render")
        t.complete("edit", {"video": "content/x.mp4", "video_vertical": "content/x-vertical.mp4", "video_youtube_upload": "content/x-yt.mp4"})
        (t.dir / "script.json").write_text(json.dumps({"title_options": ["ชื่อคลิป"], "brand": "X"}), encoding="utf-8")
        t.record_verdict("fact_rights_reviewer", "final_factcheck", "PASS"); t.complete("final_factcheck")
        t.record_verdict("final_qc", "final_qc", "PASS"); t.complete("final_qc")
        t.record_verdict("executive_producer", "approval", "APPROVE"); t.complete("approval")
        return t


class TestRecovery(Base):
    def test_restart_resumes_from_ticket(self):
        t = tk.Ticket.create("T-001", "x", {}, base=self.content)
        t.complete("brief")
        t.start("research")               # crash happens here: process dies
        del t
        t2 = tk.Ticket.load("T-001")      # new process after restart
        self.assertEqual(t2.stage("research")["status"], "in_progress")
        self.assertEqual(t2.stage("brief")["status"], "done")
        self.assertEqual(t2.next_stages(), ["research"])  # picks up exactly where it stopped

    def test_crash_during_write_keeps_last_good_ticket(self):
        t = tk.Ticket.create("T-001", "x", {}, base=self.content)
        good = t.path.read_text()
        orig = os.replace
        def boom(*a, **k):
            raise OSError("power cut")
        os.replace = boom
        try:
            t.data["title"] = "changed"
            with self.assertRaises(OSError):
                t.save()
        finally:
            os.replace = orig
        self.assertEqual(json.loads(t.path.read_text())["title"], json.loads(good)["title"])
        self.assertFalse(list(t.dir.glob(".tmp-*")))

    def test_parallel_stages_and_hold_isolated(self):
        a = self.ready_ticket("T-A")
        b = tk.Ticket.create("T-B", "y", {}, base=self.content)
        b.complete("brief")
        a.block("final_qc", "HOLD", "สิทธิ์เพลงไม่ชัด")
        self.assertEqual(a.data["status"], "hold")
        self.assertEqual(b.next_stages(), ["research"])  # other clips keep moving


class TestGates(Base):
    def test_rerender_invalidates_old_approvals(self):
        t = self.ready_ticket()
        self.assertTrue(t.publish_gate()[0])
        t.reopen("edit", "แก้ช่วงตัด", "video_editor")
        t.bump_version("render")
        ok, probs = t.publish_gate()
        self.assertFalse(ok)
        self.assertTrue(any("เวอร์ชันเก่า" in p for p in probs))

    def test_budget_cap_zero_holds_paid_step(self):
        t = self.ready_ticket()
        self.assertTrue(t.charge("free step", 0))
        self.assertFalse(t.charge("paid voice", 12.5))
        self.assertEqual(t.data["status"], "hold")
        self.assertFalse(t.publish_gate()[0])


class TestPublishing(Base):
    def test_draft_mode_sends_nothing(self):
        t = self.ready_ticket()
        r = pub.publish(t)
        self.assertFalse(r["sent"])
        self.assertIn("Draft", " ".join(r["problems"]))

    def test_timeout_then_check_before_retry(self):
        pub.set_auto_publish(True)
        t = self.ready_ticket()
        orig_platform = pub.platform
        sims = {}
        def plat(name):
            sims.setdefault(name, pub.SimulatedPlatform(name, self.state / f"sim_{name}.json"))
            return sims[name]
        pub.platform = plat
        try:
            plat("youtube").fail_next_after_commit = True     # platform accepted, but we saw a timeout
            pub.publish(t)
            yt = t.data["publish"]["platforms"]["youtube"]
            self.assertEqual(yt["attempts"][-1]["outcome"], "timeout")
            self.assertNotIn("post_id", yt)
            pub.publish(t)                                     # retry run
            yt = t.data["publish"]["platforms"]["youtube"]
            self.assertTrue(yt["attempts"][-1]["checked_before_retry"]["found"])
            posts = json.loads((self.state / "sim_youtube.json").read_text())["posts"]
            self.assertEqual(len(posts), 1, "must not upload twice")
            self.assertEqual(yt["status"], "scheduled")
        finally:
            pub.platform = orig_platform

    def test_each_platform_gets_its_own_frame(self):
        pub.set_auto_publish(True)
        t = self.ready_ticket()
        orig_platform = pub.platform
        pub.platform = lambda n: pub.SimulatedPlatform(n, self.state / f"sim_{n}.json")
        try:
            pub.publish(t)
            yt = json.loads((self.state / "sim_youtube.json").read_text())["posts"][0]
            fb = json.loads((self.state / "sim_facebook.json").read_text())["posts"][0]
            self.assertEqual(yt["video"], "content/x-yt.mp4")
            self.assertEqual(fb["video"], "content/x-vertical.mp4")
        finally:
            pub.platform = orig_platform

    def test_facebook_waits_without_vertical(self):
        pub.set_auto_publish(True)
        t = self.ready_ticket()
        t.stage("edit")["outputs"].pop("video_vertical")
        orig_platform = pub.platform
        pub.platform = lambda n: pub.SimulatedPlatform(n, self.state / f"sim_{n}.json")
        try:
            res = pub.publish(t)
            self.assertNotIn("facebook", res["platforms"])
            self.assertTrue(any("video_vertical" in p for p in res["problems"]))
        finally:
            pub.platform = orig_platform

    def test_facebook_waits_for_the_slot(self):
        pub.set_auto_publish(True)
        t = self.ready_ticket()
        pub._now = lambda: datetime.now(BKK)
        orig_platform = pub.platform
        pub.platform = lambda n: pub.SimulatedPlatform(n, self.state / f"sim_{n}.json")
        try:
            res = pub.publish(t)
            self.assertEqual(res["platforms"]["youtube"]["status"], "scheduled")
            self.assertIn("waiting_for_slot", res["platforms"]["facebook"])
            self.assertFalse((self.state / "sim_facebook.json").exists())
            self.assertNotEqual(t.data["status"], "queued")
            pub._now = lambda: datetime.fromisoformat(t.data["publish"]["slot"])
            pub.publish(t)
            fb = json.loads((self.state / "sim_facebook.json").read_text())["posts"]
            self.assertEqual(len(fb), 1)
            self.assertEqual(fb[0]["status"], "public")
        finally:
            pub.platform = orig_platform

    def test_stop_auto_publish_cancels_scheduled(self):
        pub.set_auto_publish(True)
        t = self.ready_ticket()
        pub._now = lambda: datetime.now(BKK)          # before 19:00: YouTube scheduled, Facebook waiting
        orig_platform = pub.platform
        pub.platform = lambda n: pub.SimulatedPlatform(n, self.state / f"sim_{n}.json")
        try:
            pub.publish(t)
            rep = pub.stop_auto_publish()
            self.assertTrue(rep["queue_paused"])
            self.assertEqual({r["platform"] for r in rep["scheduled_on_platforms"]}, {"youtube"})
            pub._now = lambda: datetime.fromisoformat(t.data["publish"]["slot"])
            pub.publish(t)                                   # the 19:00 job must not post after STOP
            self.assertFalse((self.state / "sim_facebook.json").exists())
            self.assertTrue(all(r["cancelled"] and r["status_now"] == "cancelled" for r in rep["scheduled_on_platforms"]))
            t2 = self.ready_ticket("T-002")
            r = pub.publish(t2)
            self.assertFalse(r["sent"])            # queue frozen
        finally:
            pub.platform = orig_platform

    def test_owner_only_commands(self):
        from studio import cli
        r = cli.apply({"action": "auto-publish", "on": True, "by": "growth_analyst"})
        self.assertFalse(r["ok"])
        r = cli.apply({"action": "auto-publish", "on": True, "by": "owner"})
        self.assertTrue(r["ok"])


if __name__ == "__main__":
    unittest.main()


class TestReleaseCleanup(unittest.TestCase):
    def test_only_live_clips_at_posted_version(self):
        from studio import release_cleanup as rc
        now = datetime.now(BKK).isoformat()

        class T:
            def __init__(self, tid, status, live, posted, current):
                self.id = tid
                pub = {p: {"status": "public" if live else "scheduled", "publish_at": now, "render_version": posted}
                       for p in ("youtube", "facebook")}
                self.data = {"status": status, "versions": {"render": current}, "publish": {"platforms": pub}}

        self.assertTrue(rc.eligible(T("A", "published", True, 2, 2)))
        self.assertFalse(rc.eligible(T("B", "approved", False, 1, 1)))    # scheduled, not live
        self.assertFalse(rc.eligible(T("C", "published", True, 1, 2)))    # newer render waiting
        half = T("D", "published", True, 1, 1)
        half.data["publish"]["platforms"]["facebook"]["status"] = "scheduled"
        self.assertFalse(rc.eligible(half))                                # live on one platform only


class TestOfficeMediaCleanup(unittest.TestCase):
    def test_old_version_and_live_clip_removed(self):
        from studio import office_media as om
        tmp = Path(tempfile.mkdtemp())
        orig = (om.DONE, om.Ticket, om._req)
        calls = []
        now = datetime.now(BKK)

        class T:
            def __init__(self, tid, live_days):
                self.id = tid
                pub = {} if live_days is None else {
                    p: {"status": "public", "publish_at": (now - timedelta(days=live_days)).isoformat()}
                    for p in ("youtube", "facebook")}
                self.data = {"publish": {"platforms": pub}}
                self._o = {"edit": {"video": f"content/{tid}/renders/{tid}-long-v2.mp4",
                                    "video_vertical": f"content/{tid}/renders/{tid}-vertical-v2.mp4"},
                           "graphics": {"thumbnails": [f"content/{tid}/thumbnails/a.jpg"]}}

            def stage(self, s):
                return {"outputs": self._o.get(s)}

        tickets = [T("A-001", None), T("B-001", 8), T("C-001", 2)]
        done = {}
        for t in tickets:
            for k in ("video", "video_vertical"):
                done[t._o["edit"][k]] = {}
            done[t._o["graphics"]["thumbnails"][0]] = {}
        done["content/A-001/renders/A-001-long-v1.mp4"] = {}
        try:
            om.DONE = tmp / "media.json"
            om.DONE.write_text(json.dumps(done))
            om.Ticket = type("TT", (), {"all": staticmethod(lambda: tickets)})
            om._req = lambda m, path, d, c: calls.append((m, path))
            gone = set(om.prune())
            self.assertEqual(gone, {"content/A-001/renders/A-001-long-v1.mp4",
                                    "content/B-001/renders/B-001-long-v2.mp4",
                                    "content/B-001/renders/B-001-vertical-v2.mp4",
                                    "content/C-001/renders/C-001-long-v2.mp4",
                                    "content/C-001/renders/C-001-vertical-v2.mp4"})
            self.assertTrue(all(m == "DELETE" for m, _ in calls))
            left = json.loads(om.DONE.read_text())
            self.assertIn("content/B-001/thumbnails/a.jpg", left)
            self.assertIn("content/A-001/renders/A-001-long-v2.mp4", left)   # not live yet: kept
        finally:
            om.DONE, om.Ticket, om._req = orig
            shutil.rmtree(tmp)
