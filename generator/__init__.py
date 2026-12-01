"""PicoWAF config generator.

Ovaj paket za sada pokriva samo JSON sloj:
  - models.py    : hijerarhija podataka kao dataclasses
  - validate.py  : validacija seme i referenci
  - store.py     : citanje/pisanje config.json

Renderovanje (nginx/waf/acme) dolazi u sledecoj fazi.
"""

from .crud import Config, CrudError
from .models import Root, default_root
from .store import load, save
from .validate import validate as validate_config

__all__ = [
    "Root",
    "default_root",
    "load",
    "save",
    "validate_config",
    "Config",
    "CrudError",
]
