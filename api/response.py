"""HTTP odgovor nezavisan od formata (JSON ili HTML)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict

__all__ = ["Response"]


@dataclass
class Response:
    status: int
    body: bytes
    content_type: str = "application/json; charset=utf-8"
    headers: Dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))

    @classmethod
    def json_response(cls, status: int, payload: Any) -> "Response":
        body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        return cls(status, body, "application/json; charset=utf-8")

    @classmethod
    def html(cls, status: int, text: str, *, download: bool = False) -> "Response":
        headers: Dict[str, str] = {}
        if download:
            headers["Content-Disposition"] = 'attachment; filename="picowaf.html"'
        return cls(status, text.encode("utf-8"), "text/html; charset=utf-8", headers)
