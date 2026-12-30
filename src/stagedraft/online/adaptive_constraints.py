"""Convert independent image-text checks into contour weights and caption cues."""
import math

import numpy as np

from .allocation import WINDOW, timeline
from .condition import ORDER, SUFFIX, check_metadata

# start (inclusive), anchor index, end (exclusive) in WINDOW
BANDS = [(0, 0, 4), (4, 6, 9), (9, 12, 13)]
CUES = (
    "Frame the entire subject beside a fixed reference.",
    "Keep the affected area visible through the change.",
    "Show the result long enough to see it clearly.",
)


def logit(p):
    p = max(1e-6, min(1 - 1e-6, p))
    return math.log(p / (1 - p))


def compensate(weights):
    curve = timeline(weights)
    mean = math.fsum(curve) / 120
    radius = max(abs(t - mean) for t in curve)
    gain = min(4.0, min(mean, 1.0 - mean) / radius) if radius else 0.0
    new = [min(1.0, max(0.0, mean - gain * (w - mean))) for w in weights]
    if abs(math.fsum(timeline(new)) / 120 - mean) > 1e-12:
        raise ArithmeticError("Adaptive constraint changed the temporal mean")
    return new, mean, gain


def adjust(meta, scores, delta):
    """Independent of the encoder. scores contains a 13x3 matrix and head outputs."""
    check_metadata(meta)
    m = np.asarray(scores["matrix"], dtype=float)
    if m.shape != (13, 3) or not np.isfinite(m).all():
        raise ValueError("Non-finite or malformed 13 x 3 similarity matrix")
    if len(delta) != 2 or not all(0 <= d <= 255 for d in delta):
        raise ValueError("Invalid raw motion deltas")
    for k in ("center", "probability"):
        if len(scores[k]) != 3 or not all(0 <= v <= 1 for v in scores[k]):
            raise ValueError(f"Invalid {k} probabilities")
    m = m - m.mean(1, keepdims=True)
    m -= m.mean(0, keepdims=True)
    checks, base, flags, phrases = [], [], [], []
    for j, (lo, h, hi) in enumerate(BANDS):
        near = float(np.mean(np.delete(m[lo:hi, j], h - lo) > 1e-7))
        anchor = bool(m[h, j] > 1e-7)
        weak = not anchor or near < 0.5
        discord = anchor != (near >= 0.5)
        checks.append(dict(anchor=anchor, neighbor_support=round(near, 4), weak=weak, discord=discord))
        alpha = 0.6 if discord else 0.8
        z = alpha * logit(scores["center"][j]) + (1 - alpha) * logit(scores["probability"][j])
        soft = 1 / (1 + math.exp(-z / 3))
        presence = 1 if j == 0 else 1 - math.exp(-delta[j - 1] / 2)
        factor = 0.9 + 0.1 * checks[-1]["neighbor_support"] if weak else 1
        w = round(0.28 + (0.78 - 0.28) * soft * (0.55 + 0.45 * presence) * factor, 5)
        base.append(w)
        # Text is frozen BEFORE the visual reflection, never re-thresholded.
        flags.append(w < 0.58 or discord)
        phrases.append(meta["stages"][ORDER[j]] + (" " + CUES[j] if flags[-1] else ""))
    weights, mean, gain = compensate(base)
    gate = dict(samples=[0, 60, 119], weights=weights, extra_text=flags, pixel_delta=delta,
                match=scores["center"], median=scores["probability"], checks=checks, windows=WINDOW)
    text = "\n".join([meta["original"], " ".join(phrases), SUFFIX])
    return dict(gate=gate, base_weights=base, mean=mean, gain=gain, text=text)
