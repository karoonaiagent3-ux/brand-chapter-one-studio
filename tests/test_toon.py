"""Cartoon Short: shot lists validate, the automatic fallback covers every script, frames render.

python -m unittest tests.test_toon -v
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.toon import shotlist  # noqa: E402
from studio.toon.engine import Renderer, Timeline  # noqa: E402

SCRIPTS = sorted(ROOT.glob("content/*/script.json"))


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


class ToonShotlist(unittest.TestCase):
    def test_bco006_toon_json_is_valid(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = load(ROOT / "content/BCO-006/toon.json")
        self.assertEqual(shotlist.validate(spec, script), [])

    def test_auto_shotlist_valid_for_every_script(self):
        for p in SCRIPTS:
            script = load(p)
            spec = shotlist.auto(script)
            self.assertEqual(shotlist.validate(spec, script), [], p.parent.name)

    def test_short_drops_outro_and_promo_lines(self):
        script = load(ROOT / "content/BCO-006/script.json")
        keep, drop = shotlist.kept_segments(script, None)
        self.assertIn("s20", drop)   # outro: subscribe
        self.assertIn("s02b", drop)  # "Today on Brand Chapter One..."
        self.assertTrue(all("subscribe" not in s["narration"].lower() for s in keep))

    def test_validation_catches_mistakes(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = copy.deepcopy(load(ROOT / "content/BCO-006/toon.json"))
        spec["shots"][0]["actors"][0]["track"][0]["pose"] = "moonwalk"
        spec["shots"][0]["bg"] = "moon"
        spec["shots"][1]["segments"].remove("s04")
        errs = " ".join(shotlist.validate(spec, script))
        for word in ("moonwalk", "moon", "s04"):
            self.assertIn(word, errs)

    def test_time_refs(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = load(ROOT / "content/BCO-006/toon.json")
        keep, _ = shotlist.kept_segments(script, spec)
        tl = Timeline(spec, {s["id"]: 2.0 for s in keep})
        a, b = tl.seg["s01"]
        span = tl.shots[0][:2]
        self.assertAlmostEqual(tl.ref("s01+50%", span), a + 1.0)
        self.assertAlmostEqual(tl.ref("s01.end-0.5", span), b - 0.5)
        self.assertAlmostEqual(tl.ref("shot+0.3", span), span[0] + 0.3)

    def test_frames_render(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = load(ROOT / "content/BCO-006/toon.json")
        keep, _ = shotlist.kept_segments(script, spec)
        r = Renderer(spec, {s["id"]: 2.0 for s in keep}, [{"start": 0, "end": 5, "lines": ["Hello", "world"]}], "BCO TEST")
        for t in (0.5, r.tl.seg["s04b"][0] + 1.0, r.tl.total - 0.5):
            im = r.frame(t)
            self.assertEqual(im.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
