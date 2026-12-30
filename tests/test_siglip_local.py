"""Optional offline test using a local SigLIP checkpoint and a synthetic motion sequence."""
import math
import os
from pathlib import Path
import unittest


@unittest.skipUnless(os.getenv("KD_TEST_SIGLIP") == "1", "Set KD_TEST_SIGLIP=1 with local model files")
class SiglipCheckpointTests(unittest.TestCase):
    def test_local_checkpoint(self):
        import cv2 as cv
        import numpy as np
        from stagedraft import online
        from stagedraft.online import siglip

        root = Path(__file__).resolve().parents[1]
        folder = online._model_folder(root, None)
        head = root / "weights/siglip_head.json"
        siglip.check_files(folder)
        frames = np.full((13, 180, 320, 3), 255, np.uint8)
        for i, frame in enumerate(frames):
            cv.circle(frame, (40 + 20 * i, 90), 22, (30, 90, 230), -1)
        plan = dict(initial="A blue circle is near the left edge of a white field.",
                    process="A blue circle moves through the middle of the white field.",
                    terminal="A blue circle reaches the right edge of the white field.")
        question = "A blue circle moves from left to right."
        text, curve, verification, constraints = online._condition(
            question, plan, frames, folder, head)
        scores = verification["scores"]
        matrix = np.asarray(scores["matrix"])
        self.assertEqual(matrix.shape, (13, 3))
        self.assertTrue(np.isfinite(matrix).all())
        self.assertGreater(float(matrix.max() - matrix.min()), 0)
        for name in ["center", "probability"]:
            self.assertEqual(len(scores[name]), 3)
            self.assertTrue(all(0 <= p <= 1 for p in scores[name]))
        self.assertTrue(text.startswith((question + "\n").encode()))
        self.assertEqual(len(curve), 120)
        self.assertTrue(all(0 <= w <= 1 for w in curve))
        self.assertAlmostEqual(math.fsum(curve) / 120, constraints["mean"], places=10)
        self.assertEqual(constraints["per_frame"], curve.tolist())


if __name__ == "__main__":
    unittest.main()
