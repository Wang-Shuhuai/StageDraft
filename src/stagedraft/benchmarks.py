"""Prepare local benchmark inputs from fixed upstream revisions. No model dependencies."""
from collections import Counter
import json
from pathlib import Path
from urllib.request import urlopen

from .contract import DATASETS, check, read, save
from .scoring import GROUPS

SOURCES = {
    "vbench2": "https://raw.githubusercontent.com/Vchitect/VBench/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/vbench2/VBench2_full_info.json",
    "phygenbench": "https://raw.githubusercontent.com/PhyGenBench/PhyGenBench/6afd52f9060bb232cfab1668459010f13bb3de0d/PhyGenBench/prompts.json",
}


def _vbench(rows):
    # The source orders dimensions differently. Preserve order within each dimension
    # and use the first video ID of each original three-sample slot.
    groups = {g: [] for g in ("Mechanics", "Thermotics", "Material")}
    annotations = []
    for row in rows:
        dims = row["dimension"]
        if len(dims) != 1 or dims[0] not in groups:
            continue
        aux = row["auxiliary_info"]
        check(isinstance(aux, list) and aux and all(isinstance(q, str) and q.strip() for q in aux),
              "Missing VBench auxiliary questions")
        groups[dims[0]].append(row["prompt_en"])
        annotations.append(dict(prompt_en=row["prompt_en"], dimension=dims, auxiliary_info=aux))
    check(sum(len(r["auxiliary_info"]) for r in annotations) == 290, "VBench questions differ")
    ordered = [(text, group) for group, texts in groups.items() for text in texts]
    return [(f"V{3*i+1}", text, group) for i, (text, group) in enumerate(ordered)], annotations


def _phygen(rows):
    items = []
    for i, row in enumerate(rows, 1):
        group = row["main_category"]
        if group in ("Physical Properties", "Chemical Properties"):
            group = "Materials"
        items.append((f"P{i}", row["caption"], group))
    return items


def download(root: Path, dataset: str, from_dir: Path | None = None):
    url = SOURCES[dataset]
    if from_dir is not None:
        rows = read(from_dir / url.rsplit("/", 1)[-1])
    else:
        try:
            with urlopen(url, timeout=45) as response:
                rows = json.load(response)
        except OSError as exc:
            raise ValueError(f"Could not download {url}. See README for --from-dir. {exc}") from exc
    check(isinstance(rows, list) and all(isinstance(r, dict) for r in rows), "Expected a JSON list")
    files = {}
    if dataset == "vbench2":
        items, info = _vbench(rows)
        files["evaluation/VBench-2.0/vbench2/VBench2_full_info.json"] = info
    else:
        items = _phygen(rows)
    check(len(items) == DATASETS[dataset] and Counter(g for _, _, g in items) == GROUPS[dataset],
          f"{dataset}: unexpected category counts")
    check(all(isinstance(p, str) and p.strip() and not any(c in p for c in ("\r", "\n", "<Video 1>"))
              for _, p, _ in items), "Invalid source prompt")
    check(len({p for _, p, _ in items}) == len(items), "Duplicate source prompt")
    files[f"evaluation/{dataset}.json"] = {k: group for k, _, group in items}
    files[f"data/prompts/{dataset}.json"] = [dict(id=k, prompt=p) for k, p, _ in items]
    for name, value in files.items():
        path = root / name
        check(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()), f"Unsafe path: {name}")
        check(not path.exists() or read(path) == value, f"Existing {name} differs. Move it before retrying.")
    for name, value in files.items():
        if not (root / name).exists():
            save(root / name, value)
    print(f"{dataset}: {len(items)} prompts ready")
