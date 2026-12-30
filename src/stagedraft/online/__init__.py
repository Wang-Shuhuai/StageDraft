"""Plan a drawing from the English prompt and prepare a MiniMax video condition."""
from functools import lru_cache
import os
from pathlib import Path
import time

from . import planner, render, sandbox, siglip
from .adaptive_constraints import adjust
from .condition import ORDER


def _model_folder(root, siglip_dir):
    folder = siglip_dir or os.environ.get("STAGEDRAFT_SIGLIP_DIR") or "weights/siglip-so400m-patch14-384"
    return (root / Path(folder).expanduser()).resolve()


@lru_cache(maxsize=2)
def _check_runtime(root: Path, model_dir: Path):
    planner.load_instruction(root)
    render.ffmpeg()
    siglip.load_head(root / "weights/siglip_head.json")
    siglip.check_files(model_dir)
    sandbox.preflight()
    siglip.load_model(model_dir)


def preflight(*, root: Path, siglip_dir: Path | None = None) -> None:
    planner.settings()
    _check_runtime(root.resolve(), _model_folder(root, siglip_dir))


def _condition(prompt, plan, preview, model_dir, head_path):
    meta = {"original": prompt, "stages": {stage: plan[stage] for stage in ORDER}}
    verification = siglip.score(meta, preview, model_dir=model_dir, head_path=head_path)
    adjusted = adjust(meta, verification["scores"], verification["pixel_delta"])
    curve = render.contour_curve(adjusted)
    text = adjusted["text"].encode("utf-8")
    constraints = {
        "gate": adjusted["gate"], "base_weights": adjusted["base_weights"],
        "mean": adjusted["mean"], "gain": adjusted["gain"], "per_frame": curve.tolist(),
    }
    return text, curve, verification, constraints


def prepare(prompt: str, output: Path, *, root: Path, siglip_dir: Path | None = None) -> None:
    """Prepare one fresh condition in an empty, caller-owned staging directory."""
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise FileExistsError(f"Online output must be empty: {output}")
    model_dir = _model_folder(root, siglip_dir)
    preflight(root=root, siglip_dir=model_dir)
    output.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, 7):
        try:
            plan = planner.request_plan(prompt, root=root)
            raw = render.capture(plan["code"])
            preview = render.preview(raw)
            break
        except (planner.RetryPlan, sandbox.InvalidDrawing) as exc:
            if attempt == 6:
                raise RuntimeError(f"Online planning exhausted six technical attempts: {exc}") from exc
            time.sleep(min(2 ** (attempt - 1), 16))

    text, curve, _, _ = _condition(
        prompt, plan, preview, model_dir, root / "weights/siglip_head.json")
    render.encode(raw, output / "draft.mp4", curve=curve)
    (output / "prompt.txt").write_bytes(text)
