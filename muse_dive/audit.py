"""Append-only JSONL audit log with secret redaction."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

_SECRET_KEY = re.compile(r"(api[_-]?key|authorization|token|password|secret|cookie)", re.I)


class AuditLog:
    def __init__(self, path: str | Path | None, secrets: tuple[str, ...] = ()):
        self.path = Path(path) if path else None
        self._secrets = tuple(s for s in secrets if s)
        self.events: list[dict] = []
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def _redact(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: ("[redacted]" if _SECRET_KEY.search(str(k)) else self._redact(v))
                for k, v in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [self._redact(v) for v in value]
        if isinstance(value, str):
            for secret in self._secrets:
                if secret in value:
                    value = value.replace(secret, "[redacted]")
            return value
        return value

    def log(self, event: str, **fields: Any) -> dict:
        record = {"ts": round(time.time(), 3), "event": event, **self._redact(fields)}
        self.events.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record
