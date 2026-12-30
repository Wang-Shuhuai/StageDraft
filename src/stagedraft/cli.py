"""Generate SigLIP-guided video conditions and evaluate a complete run."""
from __future__ import annotations

import argparse
import contextlib
import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from .contract import DATASETS, Condition, check, file_version, prompts, read, save
from .handoff import seal
from .scoring import evaluate
from .minimax import Client, ffmpeg

ROOT = Path(__file__).resolve().parents[2]


def settings(root):
    cfg = read(root / "configs/stagedraft.json")
    cfg["server"] = os.getenv("STAGEDRAFT_SERVER") or cfg["server"]
    return cfg


def load_env(root):
    env = root / ".env"
    allowed = {"PLANNER_MODEL", "PLANNER_BASE_URL", "PLANNER_API_KEY"}
    if env.exists():
        for row in env.read_text(encoding="utf-8-sig").splitlines():
            if not row.strip() or row.lstrip().startswith("#"):
                continue
            key, sep, val = row.partition("=")
            check(sep and key.strip() in allowed, "Use only the three planner settings in .env")
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                val = val[1:-1]
            os.environ.setdefault(key.strip(), val)
    missing = [k for k in sorted(allowed) if not os.getenv(k, "").strip()]
    check(not missing, "Missing online settings: " + ", ".join(missing))


@contextlib.contextmanager
def run_lock(directory):
    """Advisory OS lock. A crashed process releases it immediately."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".running").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another process holds this run") from exc
        yield


def online_conditions(root, dataset, run, *, siglip_dir=None):
    from . import online
    bank = prompts(root, dataset)
    cache = run / "conditions"
    cache.mkdir(exist_ok=True)
    items = []
    path = run / "run.json"
    state = read(path)
    jobs = state["jobs"]
    check(jobs.keys() <= bank.keys(), "Run contains unknown IDs")
    for key, original in bank.items():
        dest = cache / key
        check(not dest.is_symlink(), f"{key}: linked condition")
        if not dest.exists():
            check(key not in jobs, f"{key}: missing prepared condition")
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                stage = Path(temp) / "job"
                online.prepare(original, stage, root=root, siglip_dir=siglip_dir)
                Condition.from_folder(key, original, stage)
                stage.rename(dest)
        item = Condition.from_folder(key, original, dest)
        if key not in jobs:
            jobs[key] = dict(inputs=item.version(), status="prepared")
            save(path, state)
        check(jobs[key]["inputs"] == item.version(), f"{key}: changed online condition")
        items.append(item)
    return items


def record_run(root, run, dataset, server, resume, siglip_dir, recipe):
    """One replaceable checkpoint per batch, shared by preparation and generation."""
    meta = dict(dataset=dataset, run_id=run.parent.name, server=server, recipe=recipe,
                model=os.environ["PLANNER_MODEL"],
                reasoning_effort=os.getenv("STAGEDRAFT_REASONING_EFFORT", "").strip(),
                encoder=[file_version(siglip_dir / f) for f in
                         ("config.json", "tokenizer.json", "model.safetensors")],
                head=file_version(root / "weights/siglip_head.json"),
                instruction=file_version(root / "instructions/stagedraft.en.txt"),
                schema=file_version(root / "instructions/plan.schema.json"))
    path = run / "run.json"
    check(not path.is_symlink(), "Linked run state")
    if path.exists():
        check(resume, "Run ID already used. Use a new ID or --resume for this exact run.")
        check(read(path).get("settings") == meta, "Run settings changed, choose a new run ID")
    else:
        check(not any(p.name != ".running" for p in run.iterdir()), "Untracked files in run directory")
        save(path, dict(settings=meta, jobs={}))


def show_result(dataset, result):
    score = result["macro"]
    if dataset == "vbench2":
        excluded = len(result["excluded_ids"])
        total = result["count"]
        print(f"VBench 2.0 | valid {total - excluded}/{total} | excluded {excluded} | macro {score:.2%}")
    else:
        print(f"PhyGenBench | open macro {score:.4f}")


def pipeline(args, root=ROOT):
    selection = list(DATASETS) if args.dataset == "all" else [args.dataset]
    if args.action == "download":
        from .benchmarks import download
        for dataset in selection:
            download(root, dataset, args.from_dir)
        return
    rid = args.run_id or datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,89}", rid) and not rid.endswith("."),
          "Use a simple run ID without path separators")
    directory = root / "runs" / "online" / rid
    check(directory.resolve().is_relative_to((root / "runs").resolve()), "Unsafe run path")
    if not args.run_id:
        print(f"Run ID: {rid}", flush=True)

    if args.action == "evaluate":
        check(args.prepare_only or len(selection) == 1, "Choose one dataset to evaluate.")
        for dataset in selection:
            run = directory / dataset
            check((run / "handoff.json").is_file(), f"Missing handoff in {run}")
            with run_lock(run):
                path = evaluate(root, run, dataset, prepare=args.prepare_only, scores=args.scores,
                                llava_dir=args.llava_dir)
                if args.prepare_only:
                    print(path.relative_to(root))
                else:
                    show_result(dataset, read(path))
        return

    check(args.run_id or not args.resume, "Specify --run-id with --resume")
    check(args.resume or not args.retry_failed, "Use --retry-failed together with --resume")
    for dataset in selection:
        prompts(root, dataset)
    load_env(root)
    from . import online
    cfg = settings(root)
    recipe = read(root / "configs/minimax_h3.json")
    folder = args.siglip_dir or os.getenv("STAGEDRAFT_SIGLIP_DIR") or cfg["siglip_dir"]
    siglip_dir = (root / Path(folder).expanduser()).resolve()
    online.preflight(root=root, siglip_dir=siglip_dir)
    if not args.prepare_only:
        ffmpeg()
    client = Client(args.server or cfg["server"], poll=cfg["poll_seconds"],
                    timeout=cfg["job_timeout_seconds"])
    for dataset in selection:
        run = directory / dataset
        with run_lock(run):
            record_run(root, run, dataset, client.base, args.resume, siglip_dir, recipe)
            items = online_conditions(root, dataset, run, siglip_dir=siglip_dir)
            if args.prepare_only:
                print((run / "conditions").relative_to(root))
                continue
            for item in items:
                client.generate(item, recipe, run, retry_failed=args.retry_failed)
            handoff = seal(dataset, run, items, recipe)
            print(handoff.relative_to(root))


def parser():
    p = argparse.ArgumentParser(prog="stagedraft", description="StageDraft physical video generation")
    actions = p.add_subparsers(dest="action", required=True)
    fetch = actions.add_parser("download", help="Prepare benchmark data from official JSON files")
    fetch.add_argument("--from-dir", type=Path, help="Read manually downloaded JSON files offline")
    generate = actions.add_parser("online", help="Plan and render sketches with SigLIP and generate videos")
    grade = actions.add_parser("evaluate", help="Run VBench 2.0, export videos or summarize scores")
    for sub in (fetch, generate, grade):
        sub.add_argument("--dataset", choices=["all", *DATASETS], default="all")
    for sub in (generate, grade):
        sub.add_argument("--run-id", required=sub is grade)
    generate.add_argument("--siglip-dir", type=Path, help="Local SigLIP snapshot directory")
    generate.add_argument("--resume", action="store_true", help="Continue a previous run")
    generate.add_argument("--retry-failed", action="store_true", help="Retry failed MiniMax jobs on resume")
    generate.add_argument("--server", help="Local MiniMax server URL, with no /v1 suffix")
    stage = generate.add_mutually_exclusive_group()
    stage.add_argument("--prepare-only", action="store_true",
                       help="Use the planner, renderer and SigLIP, then stop before MiniMax")
    stage.add_argument("--generate-only", action="store_true", help="Generate the batch and handoff (default)")
    group = grade.add_mutually_exclusive_group()
    group.add_argument("--prepare-only", action="store_true", help="Export a video list for scoring")
    group.add_argument("--scores", type=Path, help="PhyGenBench only, CSV with id,score")
    group.add_argument("--llava-dir", type=Path, help="VBench only, local LLaVA-Video-7B-Qwen2 checkpoint")
    return p


def main():
    args = parser().parse_args()
    try:
        pipeline(args)
    except (OSError, ValueError, RuntimeError, KeyError, ImportError, subprocess.SubprocessError) as exc:
        print(f"StageDraft error: {exc}", file=sys.stderr)
        return 1
    return 0
