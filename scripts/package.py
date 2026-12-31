"""Build a clean StageDraft ZIP. Never copy .env, generated videos, caches or large checkpoints."""
import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]

PATTERNS = [
    "experiments/README.md", "experiments/README_ZH.md",
    "evaluation/README.md", "evaluation/README_ZH.md", "evaluation/VBench-2.0/LICENSE",
    "evaluation/VBench-2.0/vbench2/__init__.py", "evaluation/VBench-2.0/vbench2/utils.py",
    "evaluation/VBench-2.0/vbench2/distributed.py", "evaluation/VBench-2.0/vbench2/mechanics.py",
    "evaluation/VBench-2.0/vbench2/thermotics.py", "evaluation/VBench-2.0/vbench2/material.py",
    "assets/StageDraft.svg", "assets/StageDraft-wordmark.svg", "assets/motivation.png",
    "assets/framework.png", "NOTICE.md",
    "README.md", "README_ZH.md", ".env.example", ".gitignore", ".gitattributes", "pyproject.toml",
    "configs/stagedraft.json", "configs/minimax_h3.json", "src/stagedraft/benchmarks.py",
    "instructions/*.txt", "instructions/*.json",
    "src/stagedraft/__init__.py", "src/stagedraft/__main__.py", "src/stagedraft/cli.py",
    "src/stagedraft/contract.py", "src/stagedraft/handoff.py", "src/stagedraft/minimax.py",
    "src/stagedraft/scoring.py", "src/stagedraft/vbench.py",
    "src/stagedraft/online/*.py", "src/stagedraft/online/Dockerfile",
    "weights/siglip_head.json",
    "experiments/linear_head/fetch_siglip.py", "experiments/linear_head/train_head.py",
    "experiments/linear_head/strings.json", "experiments/linear_head/requirements*.txt",
    "weights/README.md", "weights/README_ZH.md",
    "scripts/run.py", "scripts/test.py", "scripts/package.py", "scripts/serve_minimax.sh",
    "tests/test_allocation.py", "tests/test_dataset.py", "tests/test_online.py",
    "tests/test_pipeline.py", "tests/test_report.py", "tests/test_siglip_local.py", "runs/.gitkeep",
]


def build(target):
    files = set()
    for pattern in PATTERNS:
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise FileNotFoundError(pattern)
        files.update(matches)
    example = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    if example != ["PLANNER_BASE_URL=", "PLANNER_API_KEY=", "PLANNER_MODEL="]:
        raise ValueError("Only empty planner settings may be distributed")
    with zipfile.ZipFile(target, "x") as z:
        for p in sorted(files):
            name = p.relative_to(ROOT).as_posix()
            if p.is_symlink() or not p.resolve().is_relative_to(ROOT) or not p.is_file():
                raise ValueError(f"Unexpected source {name}")
            info = zipfile.ZipInfo("StageDraft/" + name)
            info.create_system = 3
            mode = 0o755 if name.endswith(".sh") else 0o644
            info.external_attr = (0o100000 | mode) << 16
            z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as z:
        if len(z.namelist()) != len(files) or z.testzip():
            raise ValueError("ZIP integrity check failed")
    print(target.name, len(files), "files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="New ZIP path, must not already exist")
    build(ap.parse_args().out.resolve())
