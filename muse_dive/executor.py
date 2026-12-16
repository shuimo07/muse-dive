"""Executors: carry out validated actions.

Dry-run is the default everywhere in MuseDive: the dry-run executor only
records what *would* happen. Real input injection requires the explicit
``--execute`` flag and, on Linux, ``xdotool``; other platforms get a clear
error instead of a silent no-op.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from typing import Protocol

from .actions import Action


class Executor(Protocol):
    name: str
    def execute(self, action: Action) -> str:
        ...


class DryRunExecutor:
    name = "dry-run"

    def __init__(self):
        self.performed: list[Action] = []

    def execute(self, action: Action) -> str:
        self.performed.append(action)
        return f"dry-run: would {action.type}"


class RecordingExecutor(DryRunExecutor):
    """Test double that behaves like a real executor without touching input."""
    name = "recording"


class XdotoolExecutor:
    """Real executor for Linux/X11 via xdotool. Never used in tests."""
    name = "xdotool"

    def __init__(self, screen_width: int = 1920, screen_height: int = 1080):
        if not shutil.which("xdotool"):
            raise RuntimeError(
                "xdotool not found; install it for --execute on Linux, "
                "or stay in --dry-run")
        self.width, self.height = screen_width, screen_height

    def _px(self, x: int, y: int) -> tuple[int, int]:
        return (round(x / 1000 * self.width), round(y / 1000 * self.height))

    def _run(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], check=True, capture_output=True, timeout=30)

    def execute(self, action: Action) -> str:
        if action.type == "click":
            px, py = self._px(action.x, action.y)
            self._run("mousemove", str(px), str(py), "click", "1")
        elif action.type == "drag":
            x1, y1 = self._px(action.x, action.y)
            x2, y2 = self._px(action.x2, action.y2)
            self._run("mousemove", str(x1), str(y1), "mousedown", "1",
                      "mousemove", str(x2), str(y2), "mouseup", "1")
        elif action.type == "scroll":
            px, py = self._px(action.x, action.y)
            button = "4" if action.amount > 0 else "5"
            self._run("mousemove", str(px), str(py))
            for _ in range(abs(action.amount)):
                self._run("click", button)
        elif action.type == "type":
            self._run("type", "--delay", "10", "--", action.text)
        elif action.type == "key":
            self._run("key", "--", action.key)
        elif action.type == "wait":
            time.sleep(action.seconds)
        elif action.type == "done":
            pass
        return f"executed {action.type}"
