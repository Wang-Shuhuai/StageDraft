"""Check contour interpolation and the per-video mean using synthetic anchors."""
from math import fsum, inf, nan
from random import Random
import unittest

try:
    from stagedraft.online.adaptive_constraints import compensate
    from stagedraft.online.allocation import WINDOW, timeline
except ModuleNotFoundError as error:
    if error.name not in {"cv2", "numpy", "requests"}:
        raise
    raise unittest.SkipTest(f"Install the online dependencies to run these tests ({error.name})") from error


class TestContours(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(WINDOW, (0, 8, 16, 24, 36, 48, 60, 72, 84, 95, 103, 111, 119))
        for j in range(3):
            a, b, c = (float(i == j) for i in range(3))
            expected = [((60 - i)*a + i*b) / 60 if i < 60 else ((119 - i)*b + (i - 60)*c) / 59
                        for i in range(120)]
            actual = timeline([a, b, c])
            self.assertEqual(len(actual), 120)
            self.assertEqual([actual[0], actual[60], actual[119]], [a, b, c])
            for x, y in zip(actual, expected):
                self.assertAlmostEqual(x, y, places=14)

    def test_contour_compensation(self):
        rng = Random(42)
        cases = [[0., 1., 0.], [1., 0., 1.], [.5] * 3, [0.] * 3, [1.] * 3]
        cases.extend([rng.uniform(.28, .78) for _ in range(3)] for _ in range(100))
        for base in cases:
            weights, mean, gain = compensate(base)
            self.assertTrue(0 <= min(weights) <= max(weights) <= 1)
            self.assertTrue(0 <= gain <= 4)
            self.assertAlmostEqual(fsum(timeline(base)) / 120, mean, places=14)
            self.assertAlmostEqual(fsum(timeline(weights)) / 120, mean, places=14)
            for w, v in zip(weights, base):
                self.assertAlmostEqual(w, mean - gain * (v - mean), places=14)

    def test_invalid_anchors(self):
        for bad in ([1., .5, 1.01], [-1., 1., 1.], [1., 1.], [nan] * 3, [inf] * 3):
            with self.assertRaises(ValueError):
                timeline(bad)


if __name__ == "__main__":
    unittest.main()
