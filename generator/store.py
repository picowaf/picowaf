"""Citanje i pisanje `config.json`.

Ovo je jedina tacka gde se pristupa fajlu. Upis je atomican
(pisi u `.tmp` pa `os.replace`), da se konfiguracija ne bi ostetila
u slucaju prekida.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Union

from .models import Root, default_root

__all__ = ["load", "save", "dumps", "loads", "ensure", "DEFAULT_PATH"]

DEFAULT_PATH = "config.json"


def loads(text: str) -> Root:
    """Parsira JSON tekst u `Root`."""
    return Root.from_dict(json.loads(text))


def dumps(root: Root) -> str:
    """Serijalizuje `Root` u formatiran JSON (indent=2, UTF-8, novi red na kraju)."""
    return json.dumps(root.to_dict(), indent=2, ensure_ascii=False) + "\n"


def load(path: Union[str, Path] = DEFAULT_PATH) -> Root:
    """Ucita `Root` iz fajla."""
    return loads(Path(path).read_text(encoding="utf-8"))


def save(root: Root, path: Union[str, Path] = DEFAULT_PATH) -> Path:
    """Atomicno upise `Root` u fajl i vrati putanju."""
    path = Path(path)
    text = dumps(root)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def ensure(path: Union[str, Path] = DEFAULT_PATH, *, force: bool = False) -> Path:
    """Napravi `config.json` sa default-ima ako ne postoji (ili uz `force`)."""
    path = Path(path)
    if path.exists() and not force:
        return path
    return save(default_root(), path)
