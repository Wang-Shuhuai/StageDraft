"""Run generation plumbing with one synthetic prompt and a fake MiniMax transport."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from stagedraft import cli, handoff, minimax, scoring
from stagedraft.contract import DATASETS, Condition, read, save

ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        shutil.copytree(ROOT / "configs", root / "configs")
        roster = patch.dict(DATASETS, {"vbench2": 1})
        roster.start()
        self.addCleanup(roster.stop)
        self.run_dir = root / "runs/online/qa/vbench2"
        self.src = root / "example"
        self.src.mkdir()
        self.draw("A toy rolls.", self.src / "V1")
        self.item = Condition.from_folder("V1", "A toy rolls.", self.src / "V1")
        save(root / "data/prompts/vbench2.json", [{"id": "V1", "prompt": self.item.original_prompt}])
        self.recipe = read(root / "configs/minimax_h3.json")
        shutil.copytree(ROOT / "instructions", root / "instructions")
        (root / "weights").mkdir()
        shutil.copyfile(ROOT / "weights/siglip_head.json", root / "weights/siglip_head.json")
        encoder = root / "weights/siglip-so400m-patch14-384"
        encoder.mkdir()
        for name in ("config.json", "tokenizer.json", "model.safetensors"):
            (encoder / name).write_bytes(b"fixture")

    def prepared_state(self, client):
        settings = dict(server=client.base, recipe=self.recipe, run_id="qa", dataset="vbench2")
        jobs = {"V1": dict(inputs=self.item.version(), status="prepared")}
        save(self.run_dir / "run.json", dict(settings=settings, jobs=jobs))

    @staticmethod
    def draw(prompt, dest, **kwargs):
        dest.mkdir()
        (dest / "draft.mp4").write_bytes(b"mock-video-bytes")
        (dest / "prompt.txt").write_bytes((prompt + "\nIt moves right.\nReference <Video 1>.").encode())

    def call(self, *argv):
        with redirect_stdout(io.StringIO()):
            cli.pipeline(cli.parser().parse_args(argv), root=self.root)

    def test_prepare_resume_and_generate(self):
        try:
            from stagedraft import online
        except ModuleNotFoundError as exc:
            if exc.name not in ("cv2", "numpy", "requests"):
                raise
            self.skipTest("Needs online dependencies")
        args = ["online", "--run-id", "qa", "--dataset", "vbench2"]
        env = {"PLANNER_BASE_URL": "https://planner.invalid", "PLANNER_MODEL": "test-model",
               "PLANNER_API_KEY": "example-key"}
        with (patch.dict(os.environ, env), patch.object(online, "preflight"),
              patch.object(online, "prepare", side_effect=self.draw) as draw,
              patch.object(minimax.Client, "query", side_effect=[{"id":"job"}, {"status":"completed"}]) as query,
              patch.object(minimax.Client, "download", side_effect=lambda _, p: p.write_bytes(b"test output")),
              patch.object(cli, "ffmpeg"), patch.object(minimax, "probe", return_value={"frames":124})):
            self.call(*args, "--prepare-only")
            query.assert_not_called()
            self.assertRaises(ValueError, self.call, *args, "--prepare-only")
            self.assertRaises(ValueError, self.call, *args, "--resume", "--server", "http://localhost:54321")
            self.call(*args, "--resume")
            self.call(*args, "--resume")
            self.assertEqual(query.call_count, 2)
            draw.assert_called_once()
            self.assertEqual(draw.call_args.kwargs["siglip_dir"].name, "siglip-so400m-patch14-384")
        req = query.call_args_list[0].args[1]
        self.assertEqual(req["prompt"], self.item.validate())
        self.assertEqual(req["num_inference_steps"], 24)
        self.assertEqual(req["target"]["short_edge"], 480)
        self.assertEqual(req["seed"], 42)
        checkpoint = (self.run_dir / "run.json").read_text(encoding="utf8")
        for forbidden in ("example-key", "A toy rolls.", "It moves right.", self.root.name, "file://"):
            self.assertNotIn(forbidden, checkpoint)
        files = {p.relative_to(self.run_dir).as_posix() for p in self.run_dir.rglob("*") if p.is_file()}
        self.assertEqual(files, {".running", "run.json", "handoff.json", "conditions/V1/draft.mp4",
                                 "conditions/V1/prompt.txt", "final/V1.mp4"})
        self.assertEqual(read(self.run_dir / "handoff.json")["videos"]["V1"]["server_id"], "job")
        save(self.root / "evaluation/vbench2.json", {"V1":"Mechanics"})
        self.call("evaluate", "--run-id", "qa", "--dataset", "vbench2", "--prepare-only")
        self.assertTrue((self.run_dir / "evaluation_input/manifest.json").is_file())

    def test_incomplete_condition(self):
        self.item.draft.write_bytes(b"")
        with self.assertRaises(ValueError):
            self.item.validate()

    def test_missing_planner_settings(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "Missing online settings"):
                self.call("online", "--dataset", "vbench2", "--prepare-only")

    def test_resume_and_handoff(self):
        client = minimax.Client("http://localhost:30011", poll=0)
        self.prepared_state(client)
        item, recipe, run = self.item, self.recipe, self.run_dir
        with patch.object(client, "query", side_effect=[{"id": "job"}, TimeoutError()]):
            self.assertRaises(TimeoutError, client.generate, item, recipe, run)
        self.assertRaises(ValueError, handoff.seal, "vbench2", run, [item], recipe)
        with patch.object(client, "query", return_value={"status": "completed"}) as api, \
             patch.object(client, "download", side_effect=lambda _, p: p.write_bytes(b"mock output")), \
             patch.object(minimax, "probe", return_value={"frames": 124}):
            client.generate(item, recipe, run)
            client.generate(item, recipe, run)
            api.assert_called_once_with("/job")
        handoff_path = handoff.seal("vbench2", run, [item], recipe)
        row = read(handoff_path)["videos"]["V1"]
        self.assertEqual(row["prompt"], item.original_prompt)
        self.assertNotIn("<Video 1>", json.dumps(row))
        (run / "final/V1.mp4").write_bytes(b"modified")
        self.assertRaises(ValueError, client.generate, item, recipe, run)
        self.assertRaises(ValueError, scoring.evaluate, self.root, run, "vbench2")

    def test_unsafe_id(self):
        with self.assertRaises(ValueError):
            self.call("online", "--run-id", "../unsafe", "--prepare-only")

    def test_explicit_retry(self):
        client = minimax.Client("http://localhost:30011", poll=0)
        self.prepared_state(client)
        data = self.item, self.recipe, self.run_dir
        with patch.object(client, "query", side_effect=[{"id": "one"}, {"status": "failed", "error": "private-response"}]):
            self.assertRaises(RuntimeError, client.generate, *data)
        state = read(self.run_dir / "run.json")
        self.assertEqual(state["jobs"]["V1"], dict(inputs=self.item.version(), status="failed"))
        self.assertNotIn("private-response", json.dumps(state))
        self.assertRaises(ValueError, client.generate, *data)
        with patch.object(client, "query", side_effect=[{"id": "two"}, {"status": "completed"}]), \
             patch.object(client, "download", side_effect=lambda _, p: p.write_bytes(b"new result")), \
             patch.object(minimax, "probe", return_value={"frames": 124}):
            rec = client.generate(*data, retry_failed=True)
        self.assertEqual(rec["server_id"], "two")
        self.assertEqual(read(self.run_dir / "run.json")["jobs"]["V1"], rec)
        self.assertEqual({p.name for p in self.run_dir.iterdir()}, {"run.json", "final"})

    def test_resume_refuses_modified_prompt(self):
        client = minimax.Client("http://localhost:30011", poll=0)
        self.prepared_state(client)
        self.item.prompt.write_bytes(b"A toy rolls.\nChanged condition.\nReference <Video 1>.")
        with patch.object(client, "query") as query, self.assertRaisesRegex(ValueError, "inputs changed"):
            client.generate(self.item, self.recipe, self.run_dir)
        query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
