"""Photo scene crop: any source size must give a valid Pillow box at every frame.

python -m unittest tests.test_photo_crop -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402
from studio.scenes import Photo  # noqa: E402

# 832x1068 is BCO-007 s01/s18, which crashed at t=0 in 16:9 with "box offset can't be negative";
# 155x185 is the tiny s14; the rest are odd and extreme shapes.
SIZES = [(832, 1068), (155, 185), (705, 511), (600, 1132), (1, 1), (3, 2000), (2000, 3), (1920, 1080)]


class PhotoCropTest(unittest.TestCase):
    def test_every_size_every_frame(self):
        with tempfile.TemporaryDirectory() as d:
            for iw, ih in SIZES:
                f = Path(d) / f"{iw}x{ih}.jpg"
                Image.new("RGB", (iw, ih), (120, 90, 60)).save(f)
                for W, H in ((1920, 1080), (1080, 1920)):
                    sc = Photo({"type": "photo", "_img": str(f)}, W, H, "T")
                    x0, y0, x1, y1 = sc.box
                    for i in range(0, 61):
                        t = 6.0 * i / 60
                        with self.subTest(size=(iw, ih), frame=(W, H), t=t):
                            ph = sc.frame(t, 6.0)
                            self.assertEqual(ph.size, (x1 - x0, y1 - y0))


if __name__ == "__main__":
    unittest.main()
