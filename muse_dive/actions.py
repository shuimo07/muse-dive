"""Action model, validation, and risk classification for MuseDive.

Coordinates are normalized to a 0..1000 grid on both axes so a plan made
against one screenshot resolution can be replayed on another screen size.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ACTION_TYPES = {"click", "type", "scroll", "key", "drag", "wait", "done"}

# Substrings (lower-cased) that mark an action as needing human confirmation
# before it may really execute: irreversible or money/credential related.
RISKY_KEYWORDS = (
    "delete", "remove permanently", "pay", "payment", "purchase", "buy now",
    "checkout", "transfer", "send", "submit", "password", "credential",
    "confirm order", "place order",
    "删除", "支付", "付款", "购买", "下单", "转账", "发送", "提交", "密码", "确认订单",
)
RISKY_KEYS = {"ctrl+alt+delete", "ctrl+alt+del", "alt+f4", "cmd+q", "super+l"}


class ActionError(ValueError):
    """Raised when a planned action is malformed or out of bounds."""


def _check_coord(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionError(f"{name} must be a number, got {value!r}")
    ivalue = int(round(value))
    if not 0 <= ivalue <= 1000:
        raise ActionError(f"{name}={ivalue} out of bounds (0..1000)")
    return ivalue


@dataclass
class Action:
    type: str
    x: int | None = None
    y: int | None = None
    x2: int | None = None
    y2: int | None = None
    text: str = ""
    key: str = ""
    amount: int = 0
    seconds: float = 0.0
    reason: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: Any) -> "Action":
        if not isinstance(raw, dict) or not raw:
            raise ActionError(f"empty or non-object action: {raw!r}")
        atype = str(raw.get("type", "")).strip().lower()
        if atype not in ACTION_TYPES:
            raise ActionError(f"unknown action type: {atype!r}")
        action = cls(type=atype, reason=str(raw.get("reason", ""))[:500])
        if atype in ("click", "scroll", "drag"):
            action.x = _check_coord(raw.get("x"), "x")
            action.y = _check_coord(raw.get("y"), "y")
        if atype == "drag":
            action.x2 = _check_coord(raw.get("x2"), "x2")
            action.y2 = _check_coord(raw.get("y2"), "y2")
        if atype == "type":
            action.text = str(raw.get("text", ""))
            if not action.text:
                raise ActionError("type action needs non-empty text")
            if len(action.text) > 2000:
                raise ActionError("type text too long (>2000 chars)")
        if atype == "key":
            action.key = str(raw.get("key", "")).strip().lower()
            if not action.key:
                raise ActionError("key action needs a key")
        if atype == "scroll":
            amount = raw.get("amount", 3)
            if isinstance(amount, bool) or not isinstance(amount, (int, float)):
                raise ActionError("scroll amount must be a number")
            action.amount = max(-20, min(20, int(amount)))
            if action.amount == 0:
                raise ActionError("scroll amount must be non-zero")
        if atype == "wait":
            seconds = raw.get("seconds", 1)
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
                raise ActionError("wait seconds must be a number")
            action.seconds = max(0.0, min(30.0, float(seconds)))
        return action

    def risk_reasons(self) -> list[str]:
        if self.type in ("done", "wait"):
            return []
        reasons: list[str] = []
        haystack = f"{self.reason} {self.text}".lower()
        for kw in RISKY_KEYWORDS:
            if kw in haystack:
                reasons.append(f"keyword:{kw}")
        if self.type == "key" and self.key in RISKY_KEYS:
            reasons.append(f"key:{self.key}")
        return reasons

    @property
    def risky(self) -> bool:
        return bool(self.risk_reasons())

    def to_dict(self) -> dict:
        out: dict[str, Any] = {"type": self.type}
        for name in ("x", "y", "x2", "y2", "text", "key", "amount", "seconds", "reason"):
            value = getattr(self, name)
            if value not in (None, "", 0, 0.0):
                out[name] = value
        out["risky"] = self.risky
        return out
