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


class ToonInkBlueprint(unittest.TestCase):
    """Style B · Ink Blueprint: paper + grid, ink, white, grid fill, orange accent only."""

    def _frame(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = load(ROOT / "content/BCO-006/toon.json")
        keep, _ = shotlist.kept_segments(script, spec)
        r = Renderer(spec, {s["id"]: 2.0 for s in keep}, [], "BCO TEST")
        return r.frame(r.tl.seg["s03"][0] + 1.5)

    def test_paper_background_and_palette(self):
        import numpy as np
        a = np.asarray(self._frame()).astype(int)
        self.assertEqual(tuple(a[1900, 30]), (246, 243, 236))  # paper below the floor, off the grid
        # every strongly saturated pixel must be the brand orange (no other colours, no tints)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        sat = (a.max(-1) - a.min(-1)) > 60
        off = sat & ((abs(r - 255) > 40) | (abs(g - 81) > 60) | (b > 90))
        self.assertLess(off.mean(), 0.001)

    def test_orange_stays_an_accent(self):
        import numpy as np
        a = np.asarray(self._frame()).astype(int)
        orange = (abs(a[..., 0] - 255) < 30) & (abs(a[..., 1] - 81) < 40) & (a[..., 2] < 60)
        self.assertLess(orange.mean(), 0.15)

    def test_focus_limit(self):
        script = load(ROOT / "content/BCO-006/script.json")
        spec = copy.deepcopy(load(ROOT / "content/BCO-006/toon.json"))
        spec["shots"][0]["overlays"] += [{"type": "focus", "x": 1, "y": 1}, {"type": "focus", "x": 2, "y": 2}]
        self.assertTrue(any("focus" in e for e in shotlist.validate(spec, script)))


if __name__ == "__main__":
    unittest.main()
