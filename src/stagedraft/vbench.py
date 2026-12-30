"""Run the three official VBench 2.0 judges on one new video per prompt."""
import gc
from importlib import import_module
import math
from pathlib import Path
import sys
import tempfile

from .contract import check, read, save


def questions(upstream, bank, subjects):
    """Match by dimension and original text, independently of file or ID order."""
    path = upstream / "vbench2/VBench2_full_info.json"
    check(path.is_file(), "Missing VBench questions. Run python scripts/run.py download --dataset vbench2")
    info = read(path)
    groups = set(subjects.values())
    lookup = {}
    for entry in info:
        dims = entry["dimension"]
        if len(dims) != 1 or dims[0] not in groups:
            continue
        pair = (dims[0], entry["prompt_en"])
        aux = entry["auxiliary_info"]
        check(pair not in lookup, "Duplicate VBench annotation")
        check(isinstance(aux, list) and aux and all(isinstance(q, str) and q.strip() for q in aux),
              "Invalid VBench questions")
        lookup[pair] = aux
    expected = {(subjects[k], text) for k, text in bank.items()}
    check(len(expected) == len(bank) and lookup.keys() == expected,
          "VBench prompts or categories differ from the official annotations")
    return {k: lookup[subjects[k], text] for k, text in bank.items()}


def _compute(upstream, group, source, checkpoint):
    import torch
    check(torch.cuda.is_available(), "VBench 2.0 requires CUDA")
    name = group.lower()
    sys.path.insert(0, str(upstream))
    try:
        judge = import_module("vbench2." + name)
        check(Path(judge.__file__).resolve() == upstream / "vbench2" / (name + ".py"),
              "Another VBench installation is loaded")
        fn = getattr(judge, "compute_" + name)
        return fn(str(source), torch.device("cuda"), {"llava": str(checkpoint)})
    finally:
        sys.path.pop(0)
        gc.collect()
        torch.cuda.empty_cache()


def score_videos(upstream, checkpoint, run, bank, subjects, auxiliary):
    upstream = upstream.resolve(strict=True)
    if checkpoint is None:
        from huggingface_hub import snapshot_download
        checkpoint = Path(snapshot_download(
            "lmms-lab/LLaVA-Video-7B-Qwen2", revision="013210b3aff822f1558b166d39c1046dd109520f",
            local_files_only=True))
    check(checkpoint.is_dir(), "Provide a local LLaVA-Video checkpoint directory")
    scores = {}
    with tempfile.TemporaryDirectory() as folder:
        for group in dict.fromkeys(subjects.values()):
            paths = {str((run / "final" / f"{k}.mp4").resolve()): k
                     for k in bank if subjects[k] == group}
            source = Path(folder) / (group + ".json")
            save(source, [dict(prompt_en=bank[k], dimension=[group], auxiliary_info=auxiliary[k],
                               video_list=[path]) for path, k in paths.items()])
            try:
                avg, rows = _compute(upstream, group, source, checkpoint.resolve())
            except ZeroDivisionError as exc:
                raise ValueError(f"{group}: VBench could not compute a mean. Check videos and eligibility") from exc
            check(len(rows) == len(paths), f"{group}: wrong number of VBench results")
            batch = {}
            for row in rows:
                key = paths.get(row["video_path"])
                check(key is not None and key not in batch, f"{group}: unexpected or repeated video")
                value = row["video_results"]
                check(type(value) is int and value in (-1, 0, 1), f"{key}: invalid VBench result")
                check(value != -1 or len(auxiliary[key]) > 1, f"{key}: single-question video cannot be excluded")
                batch[key] = value
            valid = [v for v in batch.values() if v != -1]
            check(valid and math.isclose(sum(valid) / len(valid), float(avg)),
                  f"{group}: no eligible videos or inconsistent VBench mean")
            scores.update(batch)
    return scores
