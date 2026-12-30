"""Capture one drawing and encode it with the per-frame contour curve."""
import math
import os
from pathlib import Path
import shutil
import subprocess

import cv2 as cv
import numpy as np

from . import sandbox
from .allocation import WINDOW

SHAPE = (120, 540, 960, 3)
PREVIEW_FIRST = (*WINDOW, *(n for n in range(120) if n not in WINDOW))


def ffmpeg() -> str:
    explicit = os.getenv("FFMPEG")
    if explicit:
        if not shutil.which(explicit):
            raise FileNotFoundError("FFMPEG does not identify a usable encoder")
        return explicit
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise RuntimeError("Install FFmpeg with libx264 or imageio-ffmpeg") from None


def capture(program: str) -> np.ndarray:
    cv.setNumThreads(1)
    raw = np.empty(SHAPE, dtype=np.uint8)
    seen = set()
    # Preserve the original SigLIP sampling order for stateful drawing programs.
    for n, frame in sandbox.frames(program, PREVIEW_FIRST):
        if n in seen or n not in range(120) or frame.shape != raw.shape[1:] or frame.dtype != np.uint8:
            raise sandbox.InvalidDrawing("Invalid RGB output")
        raw[n] = frame
        seen.add(n)
    if len(seen) != 120:
        raise sandbox.InvalidDrawing("Incomplete drawing")
    raw.setflags(write=False)
    return raw


def preview(raw: np.ndarray) -> np.ndarray:
    images = np.stack([cv.resize(raw[n], (320, 180), interpolation=cv.INTER_AREA) for n in WINDOW])
    if not np.any(images != images[0]):
        raise sandbox.InvalidDrawing("The 13 preview frames are identical")
    return images


def contour_curve(adjusted: dict) -> np.ndarray:
    gate = adjusted["gate"]
    curve = np.interp(range(120), gate["samples"], gate["weights"])
    if not np.isfinite(curve).all() or np.any((curve < 0) | (curve > 1)):
        raise ValueError("Invalid contour weights")
    if not math.isclose(float(curve.mean()), adjusted["mean"], rel_tol=0., abs_tol=1e-10):
        raise ArithmeticError("Unexpected change in mean contour weight")
    return curve


def verify(path: Path):
    cap = cv.VideoCapture(str(path))
    try:
        if not cap.isOpened() or not math.isclose(cap.get(cv.CAP_PROP_FPS), 24):
            raise RuntimeError("Expected a 24 fps reference video")
        for _ in range(120):
            ok, frame = cap.read()
            if not ok or frame.shape != (720, 1280, 3):
                raise RuntimeError("Incomplete reference video or incorrect frame size")
        if cap.read()[0]:
            raise RuntimeError("Unexpected extra frames")
    finally:
        cap.release()


def encode(raw: np.ndarray, dest: Path, *, curve: np.ndarray) -> None:
    if raw.shape != SHAPE or raw.dtype != np.uint8 or not raw.flags.c_contiguous:
        raise ValueError("Expected 120 contiguous RGB frames, 960 by 540 pixels")
    if (curve.shape != (120,) or not np.isfinite(curve).all()
            or np.any((curve < 0) | (curve > 1))):
        raise ValueError("Expected 120 finite contour weights in [0, 1]")
    cmd = [
        ffmpeg(), "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "960x540", "-r", "24", "-i", "-", "-an", "-filter_threads", "1",
        "-vf", "scale=1280:720:flags=bicubic", "-threads", "2", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dest),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, env=sandbox.clean_env(),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            for n, frame in enumerate(raw):
                w = float(curve[n])
                frame = cv.addWeighted(frame, w, cv.GaussianBlur(frame, (17, 17), 3.7), 1 - w, 0)
                chunk = memoryview(frame).cast("B")
                if process.stdin.write(chunk) != len(chunk):
                    raise RuntimeError("Incomplete RGB frame write")
            process.stdin.close()
            if process.wait(timeout=120):
                raise RuntimeError("FFmpeg failed to encode reference video")
        finally:
            if process.poll() is None:
                process.kill()
    verify(dest)
