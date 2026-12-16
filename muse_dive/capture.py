"""Screenshot capture abstraction.

MVP sources, in order of preference:
1. A local image file (``--screenshot`` / task ``screenshot_path``) — used for
   offline demos, tests, and replaying a captured frame.
2. A live screen grab via an external tool already on the machine
   (Linux: ``scrot``, ``gnome-screenshot``, ImageMagick ``import``;
   macOS: ``screencapture``). No third-party Python dependency is required.

Capture never reads password fields or other app internals; it is a plain
picture of the screen, and in dry-run mode nothing is sent anywhere unless a
real planner endpoint is configured.
"""
from __future__ import annotations

import base64
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Frame:
    path: str
    width: int | None = None
    height: int | None = None
    source: str = "file"

    def data_uri(self) -> str:
        data = Path(self.path).read_bytes()
        mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(data).decode()


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", data[16:24])
        return width, height
    return None


def frame_from_file(path: str | Path) -> Frame:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"screenshot file not found: {p}")
    size = _png_size(p.read_bytes()[:64])
    return Frame(path=str(p), width=size[0] if size else None,
                 height=size[1] if size else None, source="file")


def capture_screen(out_path: str | Path | None = None) -> Frame:
    out = Path(out_path) if out_path else Path(tempfile.mkstemp(suffix=".png")[1])
    candidates: list[list[str]] = []
    if sys.platform == "darwin":
        candidates.append(["screencapture", "-x", str(out)])
    else:
        candidates += [
            ["scrot", str(out)],
            ["gnome-screenshot", "-f", str(out)],
            ["import", "-window", "root", str(out)],
        ]
    for cmd in candidates:
        if shutil.which(cmd[0]):
            subprocess.run(cmd, check=True, capture_output=True, timeout=30)
            frame = frame_from_file(out)
            frame.source = f"screen:{cmd[0]}"
            return frame
    raise RuntimeError(
        "no screenshot tool found (tried scrot/gnome-screenshot/import/"
        "screencapture); pass --screenshot <file> instead"
    )
