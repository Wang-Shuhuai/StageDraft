"""Shared, annotation-free generation contracts."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
from dataclasses import dataclass

DATASETS = {"vbench2": 157, "phygenbench": 160}


def check(ok: bool, why: str):
    if not ok:
        raise ValueError(why)


def read(path: Path):
    def pairs(rows):
        obj = dict(rows)
        check(len(rows) == len(obj), f"Duplicate field in {path.name}")
        return obj
    return json.loads(path.read_bytes(), object_pairs_hook=pairs)


def encoded(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode()


def write(path: Path, data: bytes):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
    try:
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def save(path: Path, obj):
    write(path, encoded(obj))


def file_version(path: Path) -> list[int]:
    """Check for local edits on resume without copying the file's contents."""
    info = path.stat()
    return [info.st_size, info.st_mtime_ns]


def prompts(root: Path, dataset: str) -> dict[str, str]:
    expected = DATASETS[dataset]
    path = root / "data/prompts" / (dataset + ".json")
    check(path.is_file(), f"Missing prompts. Run python scripts/run.py download --dataset {dataset}")
    rows = read(path)
    check(isinstance(rows, list) and len(rows) == expected, "Prompt count mismatch")
    prefix = "V" if dataset == "vbench2" else "P"
    bank = {}
    for row in rows:
        check(isinstance(row, dict) and set(row) == {"id", "prompt"},
              "Prompt file must contain only id and prompt")
        key, text = row["id"], row["prompt"]
        check(isinstance(key, str) and re.fullmatch(prefix + r"[1-9][0-9]*", key) and key not in bank,
              "Invalid or duplicate id")
        check(isinstance(text, str) and text.strip() and not any(x in text for x in ("\r", "\n", "<Video 1>")),
              f"Bad prompt for {key}")
        bank[key] = text
    return bank


@dataclass(frozen=True)
class Condition:
    id: str
    original_prompt: str
    draft: Path
    prompt: Path

    def validate(self) -> str:
        check(self.draft.is_file() and not self.draft.is_symlink() and self.draft.stat().st_size > 0,
              f"{self.id}: missing or empty draft")
        check(self.prompt.is_file() and not self.prompt.is_symlink(), f"{self.id}: missing prompt")
        text = self.prompt.read_bytes().decode("utf-8")
        check(text.startswith(self.original_prompt + "\n") and text.count("<Video 1>") == 1,
              f"{self.id}: wrong reference text")
        return text

    def version(self) -> list[list[int]]:
        return [file_version(self.draft), file_version(self.prompt)]

    @classmethod
    def from_folder(cls, key: str, original: str, folder: Path):
        item = cls(key, original, folder / "draft.mp4", folder / "prompt.txt")
        item.validate()
        return item
