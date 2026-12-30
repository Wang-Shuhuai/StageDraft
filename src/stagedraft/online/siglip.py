"""Frozen image/text representations, stage comparisons and head probabilities."""
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import re

import numpy as np

from .adaptive_constraints import BANDS
from .condition import ORDER, check_metadata

REVISION = "9fdffc58afc957d1a03a25b10dba0329ab15c2a3"
PREFIX = "a simple two dimensional illustration of "
BACKGROUND = [
    "a winding country road", "a library full of books", "a crowded sports stadium",
    "a photograph of a cat", "a large city at night", "a forest and mountain range",
    "a bicycle beside a fence", "a close view of a clock",
]


def normalize(s):
    return re.sub(r"[^\w\s]", "", s.lower())


def shorten(source, phase, count):
    # Preserve the complete stage description, dropping only trailing context.
    parts = (PREFIX + source).split()
    while parts and count(" ".join(parts) + " " + phase) > 64:
        parts.pop()
    text = (" ".join(parts) + " " + phase).strip()
    if count(text) > 64:
        raise ValueError(f"Stage exceeds the 64-token window ({count(text)} tokens): {phase}")
    return text


def raw_delta(rgb):
    if rgb.shape != (13, 180, 320, 3) or rgb.dtype != np.uint8:
        raise ValueError(f"Bad preview, expected uint8 [13,180,320,3], got {rgb.dtype} {rgb.shape}")
    # Compute motion before JPEG coding using the three raw anchor images.
    return [float(np.abs(rgb[i].astype(np.int16) - rgb[i + 6]).mean()) for i in (0, 6)]


def jpeg_preview(image):
    from PIL import Image

    # The source pipeline encoded JPEG quality 93 in OpenCV then decoded with PIL.
    # Pillow's explicit 4:2:0 path supplies the same libjpeg settings without OpenCV.
    try:
        import cv2 as cv
    except ImportError:
        stream = BytesIO()
        Image.fromarray(image).save(stream, "JPEG", quality=93, subsampling=2)
        data = stream.getvalue()
    else:
        ok, buf = cv.imencode(".jpg", cv.cvtColor(image, cv.COLOR_RGB2BGR), [cv.IMWRITE_JPEG_QUALITY, 93])
        if not ok:
            raise ValueError("Preview JPEG encoding failed")
        data = buf.tobytes()
    with Image.open(BytesIO(data)) as decoded:
        return np.asarray(decoded.convert("RGB").resize((384, 384), Image.Resampling.BICUBIC))


def load_head(path: Path) -> dict:
    head = json.loads(path.read_bytes())
    if head["encoder"] != REVISION:
        raise ValueError("Linear head and SigLIP revisions differ")
    vectors = np.asarray([head[key] for key in ("mean", "scale", "weights")], dtype=float)
    if (vectors.shape != (3, 3) or not np.isfinite(vectors).all()
            or (vectors[1] <= 0).any() or not np.isfinite(float(head["bias"]))):
        raise ValueError("Invalid SigLIP linear head")
    return head


def check_files(folder: Path) -> None:
    for name in ("config.json", "tokenizer.json", "model.safetensors"):
        if not (folder / name).is_file():
            raise FileNotFoundError(f"Missing {name} in local google/siglip-so400m-patch14-384 snapshot {REVISION}")
    conf = json.loads((folder / "config.json").read_bytes())
    vision = conf.get("vision_config", {})
    if (conf.get("model_type") != "siglip" or vision.get("patch_size") != 14
            or vision.get("image_size") != 384):
        raise ValueError("Expected a SigLIP patch14-384 checkpoint")


@lru_cache(maxsize=1)
def _load(folder: Path, device: str):
    import torch
    from tokenizers import Tokenizer
    from transformers import SiglipModel, __version__ as transformers_version

    check_files(folder)
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(2)
    torch.manual_seed(42)
    dtype = torch.float32 if torch.device(device).type == "cpu" else torch.bfloat16
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.no_truncation()
    tok.no_padding()
    # Transformers 4.56 renamed torch_dtype to dtype.
    dtype_key = "dtype" if tuple(map(int, transformers_version.split(".")[:2])) >= (4, 56) else "torch_dtype"
    model = SiglipModel.from_pretrained(
        str(folder), local_files_only=True, use_safetensors=True, **{dtype_key: dtype},
    )
    model.eval().requires_grad_(False).to(device)
    return tok, model, device, dtype


def load_model(folder: Path):
    return _load(folder.resolve(), os.environ.get("KD_SIGLIP_DEVICE", "").strip())


def score(meta: dict, rgb: np.ndarray, *, model_dir: Path, head_path: Path) -> dict:
    """Score only the current 13 RGB previews and three captions. No cross-item cache."""
    import torch

    check_metadata(meta)
    motion = raw_delta(rgb)
    head = load_head(head_path)
    tokenizer, model, device, dtype = load_model(model_dir)
    # Use a per-call copy because padding must be disabled when checking the word budget.
    from tokenizers import Tokenizer
    tok = Tokenizer.from_str(tokenizer.to_str())

    def count(s):
        return len(tok.encode(normalize(s)).ids)

    caps = [shorten(meta["original"], meta["stages"][s], count) for s in ORDER]
    lengths = [count(s) for s in caps]
    tok.enable_padding(length=64, pad_id=1, pad_token="</s>")
    if tok.encode("a blue ball").ids[4] != 1:
        raise ValueError("Unexpected SigLIP tokenizer")

    def normalized(x):
        return torch.nn.functional.normalize(x.float(), dim=-1).cpu()

    def texts(words):
        enc = tok.encode_batch([normalize(w) for w in words])
        ids = torch.tensor([t.ids for t in enc], device=device)
        return normalized(model.text_model(input_ids=ids).pooler_output)

    with torch.inference_mode():
        captions = texts(caps)
        prior = texts(BACKGROUND)
        pixel = torch.from_numpy(np.stack([jpeg_preview(im) for im in rgb])).to(device, dtype)
        pixel = pixel.permute(0, 3, 1, 2) / 127.5 - 1
        im = normalized(model.vision_model(pixel_values=pixel).pooler_output)
        sim = im @ captions.T
        ref = im @ prior.T
        feat = torch.stack((sim, sim - ref.mean(1, keepdim=True),
                            sim - ref.max(1, keepdim=True).values), 2)
        z = (feat - torch.tensor(head["mean"])) / torch.tensor(head["scale"])
        scores = z @ torch.tensor(head["weights"]) + head["bias"]
        record = dict(
            matrix=sim.tolist(),
            center=[float(scores[h, j].sigmoid()) for j, (_, h, _) in enumerate(BANDS)],
            probability=[float(scores[lo:hi, j].median().sigmoid())
                         for j, (lo, _, hi) in enumerate(BANDS)],
            lengths=lengths, texts=caps,
        )
    return dict(scores=record, pixel_delta=motion, expected_revision=REVISION, dtype=str(dtype))
