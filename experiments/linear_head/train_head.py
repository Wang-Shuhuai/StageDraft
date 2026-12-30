"""Train the 3-feature linear head on synthetic drawings. The two SigLIP towers stay frozen."""

import argparse
import json
from pathlib import Path as P
import random
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--siglip", required=True, type=P, help="Local google/siglip-so400m-patch14-384 snapshot"
)
parser.add_argument("--device", default="cuda")
parser.add_argument("--out", required=True, type=P, help="New output JSON (will not overwrite)")
args = parser.parse_args()
if args.out.exists():
    parser.error("Output already exists.")
args.out.parent.mkdir(parents=True, exist_ok=True)

import torch
import numpy as np
from PIL import Image, ImageDraw
from tokenizers import Tokenizer
from transformers import SiglipModel

torch.set_num_threads(2)
torch.manual_seed(42)
model_path = args.siglip.resolve()
if __package__:
    from .fetch_siglip import REVISION
else:
    from fetch_siglip import REVISION

device = args.device
dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
model = SiglipModel.from_pretrained(str(model_path), local_files_only=True, use_safetensors=True, torch_dtype=dtype)
model.eval().requires_grad_(False).to(device)
tok = Tokenizer.from_file(str(model_path / "tokenizer.json"))
tok.enable_truncation(max_length=64)
tok.enable_padding(length=64, pad_id=1, pad_token="</s>")
assert tok.encode("a blue ball").ids[4] == 1


def normal(x):
    return torch.nn.functional.normalize(x.float(), dim=-1)


anchors = json.loads(P(__file__).with_name("strings.json").read_bytes())["anchors"]


@torch.inference_mode()
def texts(words):
    vals = []
    for i in range(0, len(words), 96):
        z = tok.encode_batch([re.sub(r"[^\w\s]", "", s.lower()) for s in words[i : i + 96]])
        ids = torch.tensor([q.ids for q in z], device=device)
        vals.append(normal(model.text_model(input_ids=ids).pooler_output).cpu())
    return torch.cat(vals)


@torch.inference_mode()
def images(frames):
    vals = []
    for start in range(0, len(frames), 16):
        a = np.stack(
            [
                np.asarray(im.resize((384, 384), Image.Resampling.BICUBIC))
                for im in frames[start : start + 16]
            ]
        )
        a = torch.from_numpy(a).to(device, dtype).permute(0, 3, 1, 2) / 127.5 - 1
        vals.append(normal(model.vision_model(pixel_values=a).pooler_output).cpu())
    return torch.cat(vals)


def features(images, words):
    sim = (images * texts(words)).sum(1)
    prior = images @ texts(anchors).T
    return torch.stack((sim, sim - prior.mean(1), sim - prior.max(1).values), 1)


def shape_set(seed, n):
    # Synthetic shapes with independent choices of color and geometry.
    rng = random.Random(seed)
    colors = ["red", "yellow", "green", "purple", "blue", "orange", "pink"]
    things = ["circle", "triangle", "square", "star", "heart", "crescent", "cross", "diamond"]
    frames = []
    positive = []
    negative = []
    for _ in range(n):
        c, d = rng.sample(colors, 2)
        a, b = rng.sample(things, 2)
        bg = rng.choice(["#546b7a", "#b8c6ca", "#414e6a", "#cccccc", "#f5f5f5"])
        im = Image.new("RGB", (320, 180), bg)
        g = ImageDraw.Draw(im)
        x = rng.randint(95, 225)
        y = rng.randint(65, 115)
        r = rng.randint(30, 62)
        box = (x - r, y - r, x + r, y + r)
        if a == "circle":
            g.ellipse(box, c)
        if a == "square":
            g.rectangle(box, c)
        if a == "triangle":
            g.polygon([(x - r, y + r), (x + r, y + r), (x, y - r)], c)
        if a == "diamond":
            g.polygon([(x - r, y), (x, y + r), (x + r, y), (x, y - r)], c)
        if a == "cross":
            g.rectangle((x - r, y - r // 3, x + r, y + r // 3), c)
            g.rectangle((x - r // 3, y - r, x + r // 3, y + r), c)
        if a == "crescent":
            g.ellipse(box, c)
            g.ellipse((x - r // 2, y - r, x + r * 1.4, y + r), bg)
        if a == "star":
            g.polygon(
                [
                    (x + r * m * np.sin(t * np.pi / 5), y - r * m * np.cos(t * np.pi / 5))
                    for t, m in enumerate([1, 0.43] * 5)
                ],
                c,
            )
        if a == "heart":
            for k in [-1, 1]:
                u = x + k * r * 0.48
                g.ellipse((u - r * 0.52, y - r, u + r * 0.52, y), c)
            g.polygon([(x - r * 0.98, y - r * 0.4), (x, y + r), (x + r * 0.98, y - r * 0.4)], c)
        frames.append(im)
        positive.append("a simple illustration of a " + c + " " + a)
        negative.append(
            "a simple illustration of a " + rng.choice([d + " " + a, c + " " + b, d + " " + b])
        )
    e = images(frames)
    return torch.cat([features(e, positive), features(e, negative)]), torch.cat(
        [torch.ones(n), torch.zeros(n)]
    )


def train():
    x, y = shape_set(8421, 256)
    xt, yt = shape_set(10426, 96)
    mean = x.mean(0)
    std = x.std(0).clamp(min=1e-5)
    clf = torch.nn.Linear(3, 1)
    opt = torch.optim.AdamW(clf.parameters(), lr=0.025, weight_decay=0.04)
    for i in range(350):
        loss = torch.nn.functional.binary_cross_entropy_with_logits(clf((x - mean) / std).flatten(), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
    with torch.no_grad():
        prob = clf((xt - mean) / std).flatten().sigmoid()
        acc = ((prob >= 0.5) == yt.bool()).float().mean().item()
        pair = (prob[:96] > prob[96:]).float().mean().item()
        assert pair > 0.65 and acc > 0.53, (acc, pair)
    result = dict(
        task="synthetic shape-caption matching only",
        train_pairs=len(y),
        validation_pairs=len(yt),
        validation_accuracy=acc,
        paired_ranking=pair,
        encoder=REVISION,
        mean=mean.tolist(),
        scale=std.tolist(),
        weights=clf.weight.flatten().tolist(),
        bias=clf.bias.item(),
        train_seed=8421,
        val_seed=10426,
    )
    with args.out.open("x", encoding="utf-8") as h:
        json.dump(result, h, indent=1)
    print(f"Saved {args.out.name}")


if __name__ == "__main__":
    train()
