"""Check input preparation without network access, stored prompts or model weights."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from stagedraft.benchmarks import SOURCES, download
from stagedraft.contract import DATASETS, prompts, read, save
from stagedraft.vbench import questions


class DatasetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        quiet = patch("builtins.print")
        quiet.start()
        self.addCleanup(quiet.stop)

    def test_vbench_download(self):
        rows = [dict(dimension=["Unrelated"])]
        for group, size in (("Material", 50), ("Mechanics", 57), ("Thermotics", 50)):
            for i in range(size):
                rows.append(dict(prompt_en=f"{group} example {i}", dimension=[group],
                                 auxiliary_info=["Result?"]))
        for row in rows[1:1 + (290 - 157)]:
            row["auxiliary_info"].insert(0, "Scene?")
        with patch("stagedraft.benchmarks.urlopen", return_value=io.BytesIO(json.dumps(rows).encode())) as get:
            download(self.root, "vbench2")
        self.assertEqual(get.call_args.args[0], SOURCES["vbench2"])
        bank = prompts(self.root, "vbench2")
        self.assertEqual(list(bank), [f"V{1+3*i}" for i in range(157)])
        self.assertEqual(bank["V1"], "Mechanics example 0")
        self.assertEqual(bank["V172"], "Thermotics example 0")
        self.assertEqual(bank["V469"], "Material example 49")
        subjects = read(self.root / "evaluation/vbench2.json")
        auxiliary = questions(self.root / "evaluation/VBench-2.0", bank, subjects)
        self.assertEqual(auxiliary.keys(), bank.keys())
        self.assertEqual(sum(map(len, auxiliary.values())), 290)

    def test_phygen_offline_import(self):
        groups = (["Force"] * 40 + ["Light"] * 50 + ["Heat"] * 30 +
                  ["Physical Properties"] * 25 + ["Chemical Properties"] * 15)
        rows = [dict(main_category=g, caption=f"Example {i} ") for i, g in enumerate(groups)]
        save(self.source / "prompts.json", rows)
        with patch("stagedraft.benchmarks.urlopen", side_effect=AssertionError):
            for _ in range(2):
                download(self.root, "phygenbench", self.source)
        self.assertEqual(list(prompts(self.root, "phygenbench").values()), [r["caption"] for r in rows])
        subjects = read(self.root / "evaluation/phygenbench.json")
        self.assertEqual([subjects[k] for k in ("P41", "P91", "P121", "P160")],
                         ["Light", "Heat", "Materials", "Materials"])
        rows[0]["caption"] = "Changed"
        save(self.source / "prompts.json", rows)
        with self.assertRaisesRegex(ValueError, "differs"):
            download(self.root, "phygenbench", self.source)
        self.assertEqual(prompts(self.root, "phygenbench")["P1"], "Example 0 ")

    def test_missing_and_incomplete_data(self):
        with self.assertRaisesRegex(ValueError, "download --dataset vbench2"):
            prompts(self.root, "vbench2")
        save(self.source / "VBench2_full_info.json", [])
        with self.assertRaises(ValueError):
            download(self.root, "vbench2", self.source)
        self.assertFalse((self.root / "data").exists())

    def test_duplicate_or_invalid_entry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(DATASETS, {"vbench2": 2}):
            root = Path(tmp)
            first = {"id": "V1", "prompt": "A toy rolls."}
            for other in (first, {"id": "P2", "prompt": "A ball falls."},
                          {"id": "V2", "prompt": "A toy rolls.\n<Video 1>"},
                          {"id": "V2", "prompt": "An apple falls.", "label": 1}):
                save(root / "data/prompts/vbench2.json", [first, other])
                with self.assertRaises(ValueError):
                    prompts(root, "vbench2")
