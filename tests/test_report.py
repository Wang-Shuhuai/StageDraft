"""Exercise both evaluation paths with isolated test inputs."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from stagedraft.contract import DATASETS, read, save
from stagedraft.scoring import GROUPS, evaluate, read_phygen_scores


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.table = self.root / "scores.csv"

    def make_run(self, dataset, subjects, run_id="example"):
        groups = {category: list(subjects.values()).count(category) for category in set(subjects.values())}
        for obj, value in ((DATASETS, len(subjects)), (GROUPS, groups)):
            change = patch.dict(obj, {dataset: value})
            change.start()
            self.addCleanup(change.stop)
        run = self.root / "runs" / "online" / run_id / dataset
        (run / "final").mkdir(parents=True)
        rows, videos = [], {}
        for key in subjects:
            prompt = f"Example prompt {key}."
            rows.append(dict(id=key, prompt=prompt))
            size = (run / "final" / f"{key}.mp4").write_bytes(key.encode())
            videos[key] = dict(prompt=prompt, server_id=f"job-{key}", bytes=size)
        save(self.root / "data/prompts" / f"{dataset}.json", rows)
        save(self.root / "evaluation" / f"{dataset}.json", subjects)
        save(run / "handoff.json", dict(dataset=dataset, run_id=run.parent.name, videos=videos))
        return run

    def test_invalid_phygen_tables(self):
        cases = ("id,grade\nP1,1", "id,score,score\nP1,0,1", "id,score\n",
                 "id,score\nP1", "id,score\nP1,4", "id,score\nP2,1", "id,score\nP1,1,0",
                 "id,score\nP1,1\nP1,0", "id,score\nP1,0.5")
        for text in cases:
            with self.subTest(text=text):
                self.table.write_text(text, encoding="utf8")
                with self.assertRaises(ValueError):
                    read_phygen_scores(self.table, {"P1": "Force"})

    def make_vbench(self, run_id="example", *, mechanics_only=False):
        groups = dict(V1="Mechanics", V4="Mechanics", V7="Mechanics")
        if not mechanics_only:
            groups.update(V10="Thermotics", V13="Material")
        run = self.make_run("vbench2", groups, run_id)
        info = self.root / "evaluation/VBench-2.0/vbench2/VBench2_full_info.json"
        # The official question order need not agree with the order of the generated videos.
        save(info, [dict(prompt_en=f"Example prompt {k}.", dimension=[groups[k]],
                         auxiliary_info=[f"{k}?"] if k == "V1" else [f"{k}?", "Outcome?"])
                    for k in reversed(groups)])
        return run

    def test_vbench_maps_prompts_and_recomputes_denominators(self):
        def judge(upstream, group, source, checkpoint):
            rows = []
            for item in reversed(read(source)):
                path, = item["video_list"]
                key = Path(path).stem
                self.assertEqual(path, str((run / "final" / f"{key}.mp4").resolve()))
                self.assertEqual(item["dimension"], [group])
                self.assertEqual(item["prompt_en"], f"Example prompt {key}.")
                self.assertEqual(item["auxiliary_info"][0], f"{key}?")
                rows.append(dict(video_path=path, video_results=verdicts[key]))
            return rates[group], rows

        for name, score, rate, valid in (("excluded", -1, 1 / 2, 2), ("included", 1, 2 / 3, 3)):
            run = self.make_vbench(name)
            verdicts = dict(V1=0, V4=score, V7=1, V10=1, V13=0)
            rates = dict(Mechanics=rate, Thermotics=1, Material=0)
            with patch("stagedraft.vbench._compute", side_effect=judge) as compute:
                stats = read(evaluate(self.root, run, "vbench2", llava_dir=self.root))
            self.assertEqual(compute.call_count, 3)
            self.assertEqual(stats["excluded_ids"], ["V4"] if score == -1 else [])
            self.assertEqual(stats["categories"]["Mechanics"]["valid"], valid)
            self.assertEqual(stats["categories"]["Mechanics"]["failed"], 1)
            self.assertAlmostEqual(stats["macro"], (rate + 1) / 3)

    def test_invalid_vbench_results(self):
        run = self.make_vbench(mechanics_only=True)
        cases = (("wrong number", 1, [("V1", 1), ("V7", 1)]),
                 ("repeated", 1, [("V1", 1), ("V4", 1), ("V4", 1)]),
                 ("single-question", 1, [("V1", -1), ("V4", 1), ("V7", 1)]),
                 ("inconsistent", 1, [("V1", 0), ("V4", -1), ("V7", 1)]))
        for error, avg, entries in cases:
            rows = [dict(video_path=str((run / "final" / f"{k}.mp4").resolve()), video_results=v)
                    for k, v in entries]
            with (self.subTest(error=error), patch("stagedraft.vbench._compute", return_value=(avg, rows)),
                  self.assertRaisesRegex(ValueError, error)):
                evaluate(self.root, run, "vbench2", llava_dir=self.root)

    def test_vbench_rejects_external_scores(self):
        run = self.make_vbench()
        self.table.write_text("id,score\nV1,1\n", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "--scores"):
            evaluate(self.root, run, "vbench2", scores=self.table)

    def test_manifest_and_phygen_macro(self):
        run = self.make_run("phygenbench", {"P1": "Force", "P2": "Force", "P3": "Heat"})
        manifest = read(evaluate(self.root, run, "phygenbench", prepare=True))
        self.assertEqual(manifest["P1"], dict(id="P1", file="final/P1.mp4",
                                              category="Force", prompt="Example prompt P1."))
        self.table.write_text("id,score\nP1,0\nP2,2\nP3,3\n", encoding="utf8")
        result = read(evaluate(self.root, run, "phygenbench", scores=self.table))
        self.assertAlmostEqual(result["macro"], (1 / 3 + 1) / 2)
        self.assertNotIn("excluded_ids", result)
        self.table.write_text("id,score\nP1,-1\nP2,2\nP3,3\n", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Invalid score"):
            evaluate(self.root, run, "phygenbench", scores=self.table)

    def test_reject_wrong_run_and_video_mismatches(self):
        run = self.make_run("phygenbench", {"P1": "Force", "P2": "Force"})
        handoff = read(run / "handoff.json")
        save(run / "handoff.json", dict(handoff, run_id="different"))
        with self.assertRaisesRegex(ValueError, "Run ID"):
            evaluate(self.root, run, "phygenbench", prepare=True)
        save(run / "handoff.json", handoff)
        final = run / "final/P2.mp4"
        final.write_bytes(b"P1")
        with self.assertRaisesRegex(ValueError, "repeated video"):
            evaluate(self.root, run, "phygenbench", prepare=True)
        final.write_bytes(b"truncated")
        with self.assertRaisesRegex(ValueError, "invalid video"):
            evaluate(self.root, run, "phygenbench", prepare=True)
