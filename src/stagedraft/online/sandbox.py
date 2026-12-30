"""Run the drawing in a separate, credential-free OS sandbox. Fail closed."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import uuid

import numpy as np

PIXELS = 960 * 540 * 3
TIMEOUT = 300
IMAGE = "stagedraft-renderer:local"
WORKER = Path(__file__).with_name("_worker.py").read_text(encoding="utf8")


class InvalidDrawing(Exception):
    """Only drawing failures may ask for a new plan. Infrastructure failures stop."""


def clean_env():
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("PLANNER_")}


class DockerBox:
    """Use Docker's Linux engine in both Linux and Windows installations."""

    def __init__(self):
        exe = shutil.which("docker")
        if not exe:
            raise RuntimeError("Docker is required for isolated drawings. No host Python fallback.")
        self.exe = exe
        self.name = "stagedraft-draw-" + uuid.uuid4().hex
        self.expired = False
        self.process = subprocess.Popen([
            exe, "run", "--pull=never", "--name", self.name, "--rm", "-i",
            "--network=none", "--read-only", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user", "65534:65534",
            "--cpus=1", "--memory=1g", "--memory-swap=1g", "--pids-limit=32",
            "--ulimit", "core=0:0", "--log-driver", "none", IMAGE, WORKER,
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=clean_env(), bufsize=262144, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = self.process.stdout
        self.timer = threading.Timer(TIMEOUT, self._expire)
        self.timer.daemon = True
        self.timer.start()

    def _kill(self):
        if self.process.poll() is not None:
            return
        try:
            subprocess.run([self.exe, "kill", self.name], env=clean_env(),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            pass
        if self.process.poll() is None:
            self.process.kill()

    def _expire(self):
        self.expired = True
        self._kill()

    def send(self, data):
        self.process.stdin.write(data)
        self.process.stdin.flush()

    def close(self):
        self.timer.cancel()
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._kill()
            self.process.wait(timeout=10)
        finally:
            self.reader.close()


def _open():
    if os.name == "nt" and os.getenv("KD_WINDOWS_RUNTIME"):
        from ._windows import Box, HOME, sid_string
        runtime = json.loads((HOME / "runtime.json").read_bytes())
        if runtime["sid"] != sid_string():
            raise RuntimeError("The read-only Windows renderer has the wrong AppContainer identity")
        return Box(WORKER, timeout=TIMEOUT)
    return DockerBox()


@contextmanager
def _session():
    box = _open()
    try:
        if box.reader.readline(128) != b"ISOLATED\n":
            raise RuntimeError(
                "Isolated renderer failed to start. Check the local stagedraft-renderer:local image "
                "and Linux Docker service, or the configured Windows AppContainer runtime."
            )
        yield box
    finally:
        box.close()


def preflight():
    """Check isolation and worker dependencies before submitting a planner request."""
    with _session():
        pass


def _ack(box, expected):
    if box.reader.readline(128) != expected:
        if box.expired:
            raise InvalidDrawing("Drawing exceeded the sandbox time limit")
        # The child controls all output bytes, so never include its text in a log.
        raise InvalidDrawing("Drawing failed or returned an invalid frame")


def frames(program: str, order):
    """Stream exactly 120 fixed-size byte buffers. No pickle, files or host exec."""
    order = list(order)
    if sorted(order) != list(range(120)):
        raise ValueError("Expected one sample per frame")
    with _session() as box:
        try:
            box.send(json.dumps(program, ensure_ascii=True).encode("ascii") + b"\n")
            _ack(box, b"READY\n")
            for n in order:
                box.send((str(n / 119) + "\n").encode("ascii"))
                _ack(box, b"RGB\n")
                raw = box.reader.read(PIXELS)
                if len(raw) != PIXELS:
                    raise InvalidDrawing("Incomplete RGB frame")
                yield n, np.frombuffer(raw, dtype=np.uint8).reshape(540, 960, 3)
        except (BrokenPipeError, ConnectionResetError):
            raise InvalidDrawing("Renderer exited early") from None
