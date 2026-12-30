"""Sample the 13 previews and interpolate the three contour weights over 120 frames."""
from math import isfinite

WINDOW = (0, 8, 16, 24, 36, 48, 60, 72, 84, 95, 103, 111, 119)


def timeline(values) -> list[float]:
    """Interpolate the anchors at frame indices 0, 60, 119, including both ends."""
    if len(values) != 3 or not all(isfinite(v) and 0 <= v <= 1 for v in values):
        raise ValueError("Expected three finite contour weights in [0, 1]")
    a, b, c = values
    return ([a + (b - a) * i / 60 for i in range(60)] +
            [b + (c - b) * i / 59 for i in range(59)] + [c])
