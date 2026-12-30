"""CPU-only tests for planning, SigLIP conditioning and contour rendering."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from stagedraft import online
    from stagedraft.online import adaptive_constraints as constraints, condition, planner, siglip
except ModuleNotFoundError as error:
    if error.name not in {"cv2", "numpy", "requests"}:
        raise
    raise unittest.SkipTest(f"Install the online dependencies to run these tests ({error.name})") from error


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {"PLANNER_BASE_URL": "https://planner.invalid/v1/", "PLANNER_MODEL": "mock-model",
            "PLANNER_API_KEY": "test-only-no-credential", "STAGEDRAFT_REASONING_EFFORT": ""}
PROMPT = "A circular mark moves across an empty field."
PLAN = {
    "initial": "The small circular mark starts near the left edge of the empty field.",
    "process": "The circular mark moves continuously across the center of the empty field.",
    "terminal": "The same circular mark reaches the right edge of the empty field.",
    "code": (
        "import os\n"
        "assert 'PLANNER_API_KEY' not in os.environ\n"
        "def draw(t):\n"
        "    im=np.zeros((540,960,3),np.uint8)\n"
        "    cv2.circle(im,(int(50+860*t),270),32,(250,145,0),-1)\n"
        "    return im\n"
    ),
    "assumption": "METADATA ONLY",
}


SCORES = dict(matrix=[[0.1 + (phase + 1) * 0.01 if j == phase else 0.1 for j in range(3)]
                      for phase in [0] * 4 + [1] * 5 + [2] * 4],
              center=[0.1, 0.5, 0.95], probability=[0.15, 0.65, 0.98])


class Response:
    def __init__(self, plan=PLAN, status_code=200):
        self.status_code = status_code
        self.data = {"choices": [{"message": {"content": json.dumps(plan)}}]}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def iter_content(self, size):
        yield json.dumps(self.data).encode()


@patch.dict(os.environ, SETTINGS)
class PlannerTests(unittest.TestCase):
    def test_one_prompt(self):
        def post(url, *, json, **kwargs):
            self.assertEqual(url, "https://planner.invalid/v1/chat/completions")
            self.assertFalse(kwargs["allow_redirects"])
            self.assertEqual(kwargs["headers"], {"Authorization": "Bearer " + SETTINGS["PLANNER_API_KEY"]})
            expected = (ROOT / "instructions/stagedraft.en.txt").read_bytes().decode() + PROMPT
            self.assertEqual(json["messages"], [{"role": "user", "content": expected}])
            self.assertEqual(set(json), {"model", "messages", "response_format"})
            self.assertEqual(json["response_format"]["type"], "json_schema")
            return Response()

        self.assertEqual(planner.request_plan(PROMPT, root=ROOT, post=post), PLAN)

    def test_opt_in_reasoning_effort(self):
        def post(url, *, json, **kwargs):
            self.assertEqual(json["reasoning_effort"], "high")
            return Response()

        with patch.dict(os.environ, {"STAGEDRAFT_REASONING_EFFORT": "high"}):
            self.assertEqual(planner.request_plan(PROMPT, root=ROOT, post=post), PLAN)

    def test_invalid_input_and_transport(self):
        for plan in (dict(PLAN, extra="ignored"), dict(PLAN, process=""),
                     dict(PLAN, initial="a\nb"), dict(PLAN, assumption=3)):
            with self.assertRaises(planner.RetryPlan):
                planner.validate(plan, PROMPT)
        for status, expected in ((401, RuntimeError), (429, planner.RetryPlan), (500, planner.RetryPlan)):
            with self.assertRaises(expected):
                planner.request_plan(PROMPT, root=ROOT, post=lambda *a, **kw: Response(status_code=status))
        with patch.dict(os.environ, {"PLANNER_API_KEY": ""}):
            with self.assertRaises(ValueError):
                planner.settings()

    def test_adaptive_constraints(self):
        result = constraints.adjust(
            {"original": PROMPT, "stages": PLAN}, SCORES, [12.0, 27.0])
        curve = constraints.timeline(result["gate"]["weights"])
        self.assertEqual(len(curve), 120)
        self.assertAlmostEqual(sum(curve) / 120, result["mean"], places=12)
        self.assertTrue(0 <= min(curve) <= max(curve) <= 1)
        self.assertTrue(result["text"].startswith(PROMPT + "\n"))
        self.assertNotIn(PLAN["assumption"], result["text"])
        with self.assertRaises(ValueError):
            constraints.adjust({"original": PROMPT, "stages": PLAN}, dict(SCORES, matrix=[]), [0, 0])

    def test_in_memory_conditioning(self):
        verification = dict(scores=SCORES, pixel_delta=[12., 27.])
        with patch.object(siglip, "score", return_value=verification):
            text, curve, scores, detail = online._condition(
                PROMPT, PLAN, None, ROOT, ROOT / "weights/siglip_head.json")
        self.assertEqual(scores, verification)
        self.assertEqual(detail["per_frame"], curve.tolist())
        self.assertAlmostEqual(sum(curve) / 120, detail["mean"], places=12)
        self.assertTrue(text.startswith((PROMPT + "\n").encode()))
        self.assertEqual([phrase.encode() in text for phrase in constraints.CUES],
                         detail["gate"]["extra_text"])

    def test_siglip_conditioning_and_retry(self):
        import numpy as np
        frames = np.zeros((13, 180, 320, 3), dtype=np.uint8)
        frames[6] = 12
        frames[12] = 39
        motion = siglip.raw_delta(frames)
        self.assertEqual(motion, [12.0, 27.0])
        verification = dict(scores=SCORES, pixel_delta=motion)

        def encode(raw, dest, *, curve):
            dest.write_bytes(b"mock-video")

        with (tempfile.TemporaryDirectory() as path,
              patch.object(online, "_check_runtime"),
              patch.object(planner.requests, "post", side_effect=[Response(status_code=503), Response()]) as post,
              patch.object(online.time, "sleep") as sleep,
              patch.object(online.render, "capture", return_value=None) as capture,
              patch.object(online.render, "preview", return_value=frames),
              patch.object(siglip, "score", return_value=verification) as score,
              patch.object(online.render, "encode", side_effect=encode) as encoder):
            out = Path(path) / "conditioned"
            online.prepare(PROMPT, out, root=ROOT, siglip_dir=Path(path))
            capture.assert_called_once_with(PLAN["code"])
            score.assert_called_once()
            self.assertIs(score.call_args.args[1], frames)
            self.assertEqual(score.call_args.kwargs["head_path"], ROOT / "weights/siglip_head.json")
            self.assertEqual({p.name for p in out.iterdir()}, {"draft.mp4", "prompt.txt"})
            self.assertEqual(post.call_count, 2)
            sleep.assert_called_once_with(1)
            result = constraints.adjust(score.call_args.args[0], SCORES, motion)
            curve = encoder.call_args.kwargs["curve"].tolist()
            self.assertEqual(curve, online.render.contour_curve(result).tolist())
            self.assertEqual(len(curve), 120)
            self.assertAlmostEqual(sum(curve) / 120, result["mean"], places=12)
            self.assertTrue(0 <= min(curve) < max(curve) <= 1)
            text = (out / "prompt.txt").read_text(encoding="utf-8")
            self.assertIn(constraints.CUES[0], text)
            self.assertNotIn(constraints.CUES[-1], text)
            self.assertNotIn(PLAN["assumption"], text)
            self.assertTrue(text.endswith(condition.SUFFIX))
            self.assertEqual(text, result["text"])
            self.assertNotIn(SETTINGS["PLANNER_API_KEY"], text)
            with self.assertRaises(FileExistsError):
                online.prepare(PROMPT, out, root=ROOT)

    def test_retries_exhausted(self):
        with (tempfile.TemporaryDirectory() as path,
              patch.object(online, "_check_runtime"),
              patch.object(planner, "request_plan", return_value=PLAN) as ask,
              patch.object(online.render, "capture", side_effect=online.sandbox.InvalidDrawing("bad drawing")),
              patch.object(online.time, "sleep") as sleep):
            out = Path(path) / "failed"
            with self.assertRaisesRegex(RuntimeError, "six technical attempts: bad drawing"):
                online.prepare(PROMPT, out, root=ROOT)
            self.assertEqual(ask.call_count, 6)
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2, 4, 8, 16])
            self.assertEqual(list(out.iterdir()), [])

    def test_missing_checkpoint_stops_before_planning(self):
        with (tempfile.TemporaryDirectory() as folder, patch.object(online.render, "ffmpeg"),
              patch.object(online.sandbox, "preflight"), patch.object(siglip, "load_model") as load,
              patch.object(planner, "request_plan") as ask):
            out = Path(folder) / "not-started"
            with self.assertRaises(FileNotFoundError):
                online.prepare(PROMPT, out, root=ROOT, siglip_dir=Path(folder))
            self.assertFalse(out.exists())
            ask.assert_not_called()
            load.assert_not_called()
        online._check_runtime.cache_clear()

    def test_preview_order_and_motion(self):
        import numpy as np
        # A broadcast view keeps the full spatial dimensions without a 186 MB allocation.
        source = np.arange(120, dtype=np.uint8).reshape(120, 1, 1, 1)
        raw = np.broadcast_to(source, online.render.SHAPE)
        preview = online.render.preview(raw)
        self.assertEqual(preview.shape, (13, 180, 320, 3))
        self.assertEqual(preview[:, 0, 0, 0].tolist(), list(constraints.WINDOW))
        self.assertEqual(siglip.raw_delta(preview), [60., 59.])
        with self.assertRaises(online.sandbox.InvalidDrawing):
            online.render.preview(np.broadcast_to(source[0], online.render.SHAPE))

    def test_contour_encoding(self):
        import numpy as np
        import cv2 as cv
        shape = (120, 12, 24, 3)
        raw = np.zeros(shape, dtype=np.uint8)
        raw[:, :, 1::2] = 255
        raw.setflags(write=False)
        curve = np.linspace(0., 1., 120)
        with (patch.object(online.render, "SHAPE", shape),
              patch.object(online.render, "verify"), patch.object(online.render, "ffmpeg", return_value="ffmpeg"),
              patch.object(online.render.subprocess, "Popen") as process):
            proc = process.return_value.__enter__.return_value
            proc.stdin.write.side_effect = len
            proc.wait.return_value = 0
            with self.assertRaises(ValueError):
                online.render.encode(raw, Path("unused.mp4"), curve=curve[:119])
            online.render.encode(raw, Path("unused.mp4"), curve=curve)
            writes = proc.stdin.write.call_args_list
            self.assertEqual(len(writes), 120)
            self.assertEqual(bytes(writes[0].args[0]), cv.GaussianBlur(raw[0], (17, 17), 3.7).tobytes())
            self.assertEqual(bytes(writes[-1].args[0]), raw[-1].tobytes())

    def test_bad_frame(self):
        import numpy as np
        with patch.object(online.render.sandbox, "frames", return_value=[(0, np.zeros((12,10,3),np.uint8))]):
            with self.assertRaises(online.render.sandbox.InvalidDrawing):
                online.render.capture(PLAN["code"])

    @unittest.skipUnless(os.getenv("KD_TEST_RENDERER") == "1", "Set KD_TEST_RENDERER=1 with the sandbox ready")
    @unittest.skipUnless(os.getenv("KD_TEST_SIGLIP") == "1", "Set KD_TEST_SIGLIP=1 with a local model")
    def test_isolated_siglip_pipeline(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(planner.requests, "post", side_effect=lambda *args, **kwargs: Response())):
            out = Path(tmp) / "conditioned"
            online.prepare(PROMPT, out, root=ROOT)
            online.render.verify(out / "draft.mp4")
            self.assertIn("<Video 1>", (out / "prompt.txt").read_text(encoding="utf-8"))
            self.assertEqual({p.name for p in out.iterdir()}, {"draft.mp4", "prompt.txt"})

    @unittest.skipUnless(os.getenv("KD_TEST_RENDERER") == "1", "Set KD_TEST_RENDERER=1 with the sandbox ready")
    def test_isolated_render_and_encode(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(planner.requests, "post", side_effect=lambda *args, **kwargs: Response()),
              patch.object(siglip, "check_files"), patch.object(siglip, "load_model"),
              patch.object(siglip, "score", return_value={"scores": SCORES, "pixel_delta": [12., 27.]})):
            out = Path(tmp) / "encoded"
            online.prepare(PROMPT, out, root=ROOT)
            online.render.verify(out / "draft.mp4")
            self.assertIn(constraints.CUES[0], (out / "prompt.txt").read_text(encoding="utf-8"))
            self.assertEqual({p.name for p in out.iterdir()}, {"draft.mp4", "prompt.txt"})


if __name__ == "__main__":
    unittest.main()
