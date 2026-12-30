"""Validate a complete run, score with VBench 2.0 or aggregate an external CSV."""
import csv
from filecmp import cmp
from pathlib import Path
from statistics import mean

from . import vbench
from .contract import DATASETS, check, prompts, read, save

GROUPS = {
    "vbench2": {"Mechanics": 57, "Thermotics": 50, "Material": 50},
    "phygenbench": {"Force": 40, "Heat": 30, "Light": 50, "Materials": 40},
}


def read_phygen_scores(path, subjects):
    """Read one integer PhyGenBench open score per ID."""
    scores = {}
    with path.open(encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        fields = reader.fieldnames or []
        check(len(fields) == len(set(fields)), "Duplicate CSV column")
        check({"id", "score"} <= set(fields), "Missing id or score column")
        for row in reader:
            key = row["id"]
            check(key in subjects and key not in scores, f"Unexpected or repeated ID: {key}")
            check(None not in row, f"Extra CSV fields for {key}")
            value = (row["score"] or "").strip()
            check(value in {"0", "1", "2", "3"}, f"Invalid score: {key}")
            scores[key] = int(value)
    check(scores.keys() == subjects.keys(), "Missing scores")
    return scores


def summarize(dataset, subjects, scores):
    check(subjects.keys() == scores.keys() and len(scores) == DATASETS[dataset], "Incomplete results")
    rows = {}
    for category, count in GROUPS[dataset].items():
        values = [scores[k] for k, group in subjects.items() if group == category]
        check(len(values) == count, f"Wrong case count for {category}")
        if dataset == "vbench2":
            check(all(type(x) is int and x in (-1, 0, 1) for x in values), "Bad verdict")
            valid = [s for s in values if s != -1]
            check(valid, f"No eligible cases for {category}")
            rows[category] = dict(total=count, passed=sum(valid), failed=len(valid) - sum(valid),
                                  excluded=count - len(valid), valid=len(valid), rate=mean(valid))
        else:
            check(all(type(x) is int and x in range(4) for x in values), "Bad open score")
            rows[category] = dict(n=count, open=mean(v / 3 for v in values))
    field = "rate" if dataset == "vbench2" else "open"
    result = dict(dataset=dataset, count=len(scores), categories=rows,
                  macro=mean(v[field] for v in rows.values()))
    if dataset == "vbench2":
        result["excluded_ids"] = [k for k in subjects if scores[k] == -1]
    return result


def _check_videos(run, dataset, bank):
    obj = read(run / "handoff.json")
    check(run.name == dataset and obj["dataset"] == dataset, "Dataset mismatch")
    check(obj["run_id"] == run.parent.name, "Run ID mismatch")
    videos = obj["videos"]
    check(videos.keys() == bank.keys(), "Incomplete handoff")
    folder = run / "final"
    check(not folder.is_symlink() and {p.stem for p in folder.glob("*.mp4")} == bank.keys(),
          "Missing or extra videos")
    jobs, by_size = set(), {}
    for key, video in videos.items():
        check(video["prompt"] == bank[key], f"{key}: invalid original prompt")
        job = video["server_id"]
        check(isinstance(job, str) and job.strip() and job not in jobs, f"{key}: invalid or repeated job")
        jobs.add(job)
        path = folder / (key + ".mp4")
        size = video["bytes"]
        check(path.is_file() and not path.is_symlink() and type(size) is int
              and size > 0 and path.stat().st_size == size, f"{key}: invalid video")
        # Equal sizes alone do not establish that two clips are identical.
        peers = by_size.setdefault(size, [])
        check(not any(cmp(path, other, shallow=False) for other in peers), f"{key}: repeated video")
        peers.append(path)


def evaluate(root, run, dataset, *, prepare=False, scores=None, llava_dir=None):
    check(scores is None or (dataset == "phygenbench" and not prepare),
          "--scores is only for PhyGenBench. VBench scores the new videos directly.")
    check(llava_dir is None or (dataset == "vbench2" and not prepare),
          "Use --llava-dir only for VBench evaluation")
    check(dataset != "phygenbench" or prepare or scores is not None, "Supply PhyGenBench --scores")
    bank = prompts(root, dataset)
    _check_videos(run, dataset, bank)
    categories = root / "evaluation" / (dataset + ".json")
    check(categories.is_file(), f"Missing categories. Run python scripts/run.py download --dataset {dataset}")
    subjects = read(categories)
    check(subjects.keys() == bank.keys(), "Incomplete category mapping")
    check(all(group in GROUPS[dataset] for group in subjects.values()), "Unknown category")
    if prepare:
        dest = run / "evaluation_input" / "manifest.json"
        data = {k: dict(id=k, prompt=bank[k], category=subjects[k], file=f"final/{k}.mp4")
                for k in bank}
    else:
        dest = run / "evaluation" / "summary.json"
        if dataset == "vbench2":
            check(not dest.exists(), "This run has already been evaluated. Choose a separate run.")
            vbench_root = root / "evaluation/VBench-2.0"
            auxiliary = vbench.questions(vbench_root, bank, subjects)
            values = vbench.score_videos(vbench_root, llava_dir, run, bank, subjects, auxiliary)
        else:
            values = read_phygen_scores(Path(scores), subjects)
        data = summarize(dataset, subjects, values)
        data["run_id"] = run.parent.name
    if dest.exists():
        check(read(dest) == data, "Existing output differs. Choose a separate run.")
    else:
        save(dest, data)
    return dest
