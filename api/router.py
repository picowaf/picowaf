"""Minijaturni router: `(method, pattern)` -> handler.

Pattern koristi `{ime}` za segmente putanje, npr. `/api/sites/{name}`.
`{ime:path}` hvata i kose crte (greedy) — korisno za putanje lokacija.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional, Tuple

Handler = Callable[..., Tuple[int, object]]


def _compile(pattern: str) -> re.Pattern:
    out = ["^"]
    for part in re.split(r"(\{[^}]+\})", pattern):
        if not part:
            continue
        m = re.fullmatch(r"\{([^}:]+)(?::([^}]+))?\}", part)
        if m:
            name, conv = m.group(1), m.group(2)
            out.append(f"(?P<{name}>.*)" if conv == "path" else f"(?P<{name}>[^/]+)")
        else:
            out.append(re.escape(part))
    out.append("$")
    return re.compile("".join(out))


class Router:
    def __init__(self) -> None:
        self._routes: List[Tuple[str, re.Pattern, Handler]] = []

    def add(self, method: str, pattern: str, handler: Handler) -> None:
        self._routes.append((method.upper(), _compile(pattern), handler))

    def match(self, method: str, path: str) -> Optional[Tuple[Handler, Dict[str, str]]]:
        path_match = None
        for route_method, regex, handler in self._routes:
            m = regex.match(path)
            if not m:
                continue
            if route_method == method.upper():
                return handler, m.groupdict()
            if path_match is None:
                path_match = True
        if path_match:
            raise _MethodNotAllowed()
        return None


class _MethodNotAllowed(Exception):
    pass
