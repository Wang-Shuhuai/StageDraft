"""Collect the original prompts and completed video records for evaluation."""
import filecmp
from pathlib import Path

from .contract import DATASETS, check, read, save
from .minimax import checked_job


def seal(dataset: str, run: Path, items, recipe: dict) -> Path:
    check(len(items) == DATASETS[dataset], "A partial batch cannot be scored")
    state = read(run / "run.json")
    settings = state["settings"]
    check(settings["recipe"] == recipe and settings["dataset"] == dataset
          and settings["run_id"] == run.parent.name, "Run settings mismatch")
    jobs, videos, by_size = set(), {}, {}
    for item in items:
        item.validate()
        job = checked_job(item, state, run)
        check(job["status"] == "completed", f"{item.id}: unfinished job")
        check(job["server_id"] not in jobs and item.id not in videos, f"{item.id}: duplicate job or id")
        jobs.add(job["server_id"])
        size = job["bytes"]
        path = run / "final" / f"{item.id}.mp4"
        peers = by_size.setdefault(size, [])
        check(not any(filecmp.cmp(path, p, shallow=False) for p in peers), f"{item.id}: duplicate video")
        peers.append(path)
        videos[item.id] = dict(prompt=item.original_prompt, bytes=size, server_id=job["server_id"])
    check({p.stem for p in (run / "final").glob("*.mp4")} == set(videos), "Unexpected final files")
    check(state["jobs"].keys() == videos.keys(), "Unexpected job IDs")
    dest = run / "handoff.json"
    data = dict(dataset=dataset, run_id=run.parent.name, videos=videos)
    if dest.exists():
        check(read(dest) == data, "Conflicting handoff, use a new run ID")
    else:
        save(dest, data)
    return dest
