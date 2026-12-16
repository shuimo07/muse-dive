"""Task spec files: the loop-native unit of work.

A task is a JSON file (or a flat YAML subset) describing one goal, so cron
jobs and agent loops can queue, replay, and audit runs without a human at
the keyboard. Secrets are never allowed in task files.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TaskSpec:
    goal: str
    max_steps: int = 10
    screenshot_path: str | None = None
    screen_width: int = 1920
    screen_height: int = 1080
    model: str | None = None
    base_url: str | None = None
    confirm_risky: bool = False

    @classmethod
    def from_dict(cls, raw: dict) -> "TaskSpec":
        if not isinstance(raw, dict):
            raise ValueError("task spec must be an object")
        for forbidden in ("api_key", "apikey", "password", "token", "secret"):
            if forbidden in raw or forbidden in (raw.get("planner") or {}):
                raise ValueError(
                    f"task files must not contain secrets ({forbidden}); "
                    "use environment variables")
        goal = str(raw.get("goal", "")).strip()
        if not goal:
            raise ValueError("task spec needs a non-empty goal")
        max_steps = int(raw.get("max_steps", 10))
        if not 1 <= max_steps <= 100:
            raise ValueError("max_steps must be between 1 and 100")
        screen = raw.get("screen") or {}
        planner = raw.get("planner") or {}
        return cls(
            goal=goal,
            max_steps=max_steps,
            screenshot_path=raw.get("screenshot_path") or None,
            screen_width=int(screen.get("width", raw.get("screen_width", 1920))),
            screen_height=int(screen.get("height", raw.get("screen_height", 1080))),
            model=planner.get("model") or raw.get("model"),
            base_url=planner.get("base_url") or raw.get("base_url"),
            confirm_risky=bool(raw.get("confirm_risky", False)),
        )


def _parse_flat_yaml(text: str) -> dict:
    """Minimal YAML subset: flat ``key: value`` lines, one nesting level."""
    root: dict = {}
    current: dict | None = None
    for line in text.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        key, sep, value = line.strip().partition(":")
        if not sep:
            raise ValueError(f"unsupported YAML line: {line!r}")
        value = value.strip().strip("'\"")
        if indent == 0 and value == "":
            current = {}
            root[key.strip()] = current
            continue
        target = current if indent > 0 and current is not None else root
        if value.lower() in ("true", "false"):
            parsed: object = value.lower() == "true"
        elif value.isdigit():
            parsed = int(value)
        else:
            parsed = value
        target[key.strip()] = parsed
    return root


def load_task(path: str | Path) -> TaskSpec:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        raw = _parse_flat_yaml(text)
    else:
        raw = json.loads(text)
    return TaskSpec.from_dict(raw)
