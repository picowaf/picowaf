"""PicoWAF API (FastAPI).

    from api import create_app
    app = create_app("config.json")

Swagger UI: /api/docs   |   OpenAPI: /api/openapi.json
Vizualizacija: /api  ili  /api/visualize
"""

from .main import create_app

__all__ = ["create_app"]
