"""Submit a prepared sketch and its text to MiniMax-H3."""
from __future__ import annotations

import filecmp
import json
from functools import cached_property
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request

from .contract import Condition, check, encoded, read, save


def request(item: Condition, recipe: dict) -> dict:
    """Use the exact prepared text, with no second template or prompt trimming."""
    return dict(recipe, prompt=item.validate(),
                conditions=[dict(uri=item.draft.resolve().as_uri(), role="reference", type="video")])


def ffmpeg() -> str:
    program = os.getenv("FFMPEG") or shutil.which("ffmpeg")
    if not program:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            program = get_ffmpeg_exe()
        except (ImportError, RuntimeError) as exc:
            raise RuntimeError("Install ffmpeg or imageio-ffmpeg to verify video output") from exc
    return program


def probe(path: Path, *, draft=False) -> dict:
    """Decode every video frame. Reject damaged, truncated and mismatched output."""
    expected = (1280, 720, 120) if draft else (864, 480, 124)
    result = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-xerror", "-i", str(path),
                             "-map", "0:v:0", "-an", "-progress", "pipe:1", "-nostats",
                             "-threads", "2", "-f", "null", "-"], capture_output=True, timeout=180,
                            env={k: v for k, v in os.environ.items() if not k.upper().startswith("PLANNER_")})
    if result.returncode:
        raise ValueError(f"{path.name}: FFmpeg could not decode video")
    info = result.stderr.decode("utf-8", "replace")
    video = next((s for s in info.splitlines() if "Video:" in s and "Stream #" in s), "")
    size = re.search(r"\b([1-9]\d{2,4})x([1-9]\d{2,4})\b", video)
    fps = re.search(r"([\d.]+)\s+fps\b", video)
    frames = re.findall(rb"(?m)^frame=\s*(\d+)", result.stdout)
    check(size and fps and frames, f"{path.name}: missing video metadata")
    width, height = map(int, size.groups())
    count, rate = int(frames[-1]), float(fps[1])
    check((width, height, count) == expected and abs(rate - 24) < 0.01,
          f"{path.name}: unexpected video {width}x{height} {count} frames {rate} fps")
    return dict(width=width, height=height, frames=count, fps=rate)


def _job_id(value: str) -> str:
    check(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.-]+", value)
          and value not in (".", ".."), "Invalid MiniMax job ID")
    return value


def checked_job(item: Condition, state: dict, run: Path) -> dict:
    """Return the current job only. Prompts and service responses stay out of the checkpoint."""
    job = state["jobs"].get(item.id)
    check(job is not None and job["inputs"] == item.version(), f"{item.id}: run inputs changed")
    if job["status"] in ("submitted", "completed"):
        _job_id(job["server_id"])
    if job["status"] == "completed":
        path = run / "final" / f"{item.id}.mp4"
        check(not path.is_symlink() and path.is_file() and path.stat().st_size == job["bytes"] > 0,
              f"{item.id}: missing output or changed video size")
    return job


class Client:
    """Submit once, remember the remote ID before polling, and resume without resubmission."""

    def __init__(self, server, *, poll=5, timeout=2700):
        url = urllib.parse.urlsplit(server)
        check(url.scheme in ("http", "https") and url.hostname and not url.username and
              not url.password and not url.query and not url.fragment,
              "Use a MiniMax server URL without credentials, query string or fragment")
        self.base = server.rstrip("/")
        self.poll, self.timeout = poll, timeout

    @cached_property
    def http(self):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def query(self, suffix, body=None):
        req = urllib.request.Request(self.base + "/v1/videos" + suffix,
                                     data=encoded(body) if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        with self.http.open(req, timeout=120) as response:
            return json.load(response)

    def download(self, suffix, dst):
        with self.http.open(self.base + "/v1/videos" + suffix + "/content", timeout=600) as response:
            with dst.open("wb") as file:
                shutil.copyfileobj(response, file, length=1024 * 1024)

    def generate(self, item: Condition, recipe: dict, run: Path, *, retry_failed=False) -> dict:
        path = run / "run.json"
        final = run / "final" / f"{item.id}.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        check(not path.is_symlink() and not final.is_symlink(), f"{item.id}: linked output")
        batch = read(path)
        check(batch["settings"]["server"] == self.base and batch["settings"]["recipe"] == recipe,
              "Cannot resume with different MiniMax settings")
        rec = checked_job(item, batch, run)
        if rec["status"] == "completed":
            return rec
        if rec["status"] in ("prepared", "failed"):
            check(not final.exists(), f"{item.id}: untracked output file")
            check(rec["status"] != "failed" or retry_failed,
                  f"{item.id}: previous job failed. Use --resume --retry-failed to retry.")
            vid = _job_id(self.query("", request(item, recipe))["id"])
            rec.update(status="submitted", server_id=vid)
            save(path, batch)
        check(rec["status"] == "submitted", f"{item.id}: unknown job status")
        suffix = "/" + urllib.parse.quote(rec["server_id"], safe="")
        deadline = time.monotonic() + self.timeout
        while True:
            state = self.query(suffix)
            check(state.get("id", rec["server_id"]) == rec["server_id"], f"{item.id}: job ID mismatch")
            if state["status"] == "completed":
                break
            if state["status"] in ("failed", "canceled", "cancelled", "error", "expired"):
                rec["status"] = "failed"
                rec.pop("server_id")
                save(path, batch)
                raise RuntimeError(f"{item.id}: MiniMax job failed. Use --resume --retry-failed to retry.")
            if time.monotonic() > deadline:
                raise TimeoutError(f"{item.id}: timeout, resume this run to poll the same job")
            time.sleep(self.poll)
        part = final.with_suffix(".mp4.part")
        check(not part.is_symlink(), f"{item.id}: linked partial download")
        try:
            self.download(suffix, part)
            size = part.stat().st_size
            check(size > 0, f"{item.id}: empty output")
            media = probe(part)
            check(media["frames"] == 124, f"{item.id}: unexpected frame count")
            if final.exists():
                check(filecmp.cmp(final, part, shallow=False), f"{item.id}: conflicting output file")
            else:
                os.replace(part, final)
        finally:
            part.unlink(missing_ok=True)
        rec.update(status="completed", bytes=size)
        save(path, batch)
        return rec
