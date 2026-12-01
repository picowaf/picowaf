"""Thread-safe pristup `config.json`.

Svaka izmena ucitava svez fajl, primeni funkciju, validira/upise i vrati
rezultat — sve pod zakljucavanjem, da paralelni zahtevi ne izgube izmene.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, TypeVar, Union

from generator import store
from generator.models import Root

T = TypeVar("T")


class ConfigStore:
    def __init__(self, path: Union[str, Path] = store.DEFAULT_PATH):
        self.path = Path(path)
        self._lock = threading.RLock()

    def read(self) -> Root:
        with self._lock:
            return store.load(self.path)

    def mutate(self, fn: Callable[[Root], T]) -> T:
        """Ucitaj -> primeni `fn(root)` -> upisi. Vraca rezultat `fn`."""
        with self._lock:
            root = store.load(self.path)
            result = fn(root)
            store.save(root, self.path)
            return result
