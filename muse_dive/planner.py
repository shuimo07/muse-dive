"""Planners: turn (goal, screenshot, history) into a list of actions.

The real planner talks to any OpenAI-compatible chat-completions endpoint.
The API key is read from the environment at call time and is never written
to disk, task files, or the audit log.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Protocol

from .actions import Action, ActionError
from .capture import Frame

SYSTEM_PROMPT = """You are the planner of a computer-use agent.
Reply with ONLY a JSON array of action objects, no prose.
Coordinates are integers on a 0..1000 grid (x right, y down).
Allowed actions:
{"type":"click","x":500,"y":500,"reason":"..."}
{"type":"type","text":"hello","reason":"..."}
{"type":"key","key":"enter","reason":"..."}
{"type":"scroll","x":500,"y":500,"amount":-3,"reason":"..."}
{"type":"drag","x":100,"y":100,"x2":300,"y2":100,"reason":"..."}
{"type":"wait","seconds":1,"reason":"..."}
{"type":"done","reason":"goal reached"}
Return at most 5 actions. If the goal is already met, return [{"type":"done"}].
Never plan actions on password, payment, or credential screens; return done instead."""


class Planner(Protocol):
    def plan(self, goal: str, frame: Frame | None, history: list[dict]) -> list[Action]:
        ...


def parse_actions(text: str) -> list[Action]:
    """Parse a planner reply into validated actions. Empty reply -> []."""
    cleaned = re.sub(r"```(?:json)?", "", text or "").strip()
    if not cleaned:
        return []
    start, end = cleaned.find("["), cleaned.rfind("]")
    if start == -1 or end <= start:
        raise ActionError(f"planner reply contains no JSON array: {text[:200]!r}")
    raw_list = json.loads(cleaned[start:end + 1])
    if not isinstance(raw_list, list):
        raise ActionError("planner reply is not a JSON array")
    return [Action.from_dict(item) for item in raw_list[:5]]


class FakePlanner:
    """Deterministic planner for tests and offline demos (no network, no key)."""

    def __init__(self, script: list[list[dict]]):
        self._script = [list(step) for step in script]
        self.calls = 0

    @classmethod
    def from_file(cls, path: str) -> "FakePlanner":
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            data = data.get("steps", [])
        return cls(data)

    def plan(self, goal, frame, history):
        self.calls += 1
        if not self._script:
            return []
        return [Action.from_dict(item) for item in self._script.pop(0)]


class OpenAICompatiblePlanner:
    def __init__(self, model: str | None = None, base_url: str | None = None,
                 timeout: float = 60.0):
        self.model = model or os.environ.get("MUSE_DIVE_MODEL", "")
        self.base_url = (base_url or os.environ.get(
            "MUSE_DIVE_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.timeout = timeout

    def _api_key(self) -> str:
        key = os.environ.get("MUSE_DIVE_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        if not key:
            raise RuntimeError(
                "no API key: set MUSE_DIVE_API_KEY (or OPENAI_API_KEY) in the "
                "environment; keys are never read from task files")
        return key

    def plan(self, goal, frame, history):
        if not self.model:
            raise RuntimeError("no model: set MUSE_DIVE_MODEL or task planner.model")
        content: list[dict] = [{
            "type": "text",
            "text": f"Goal: {goal}\nHistory so far: {json.dumps(history[-10:])}",
        }]
        if frame is not None:
            content.append({"type": "image_url",
                            "image_url": {"url": frame.data_uri()}})
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
        }).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self._api_key()}"})
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            payload = json.loads(resp.read().decode())
        text = payload["choices"][0]["message"]["content"]
        return parse_actions(text)
