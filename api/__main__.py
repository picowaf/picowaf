"""Ulazna tacka: `python -m api`.

Port se, ako nije zadat, cita iz `global.api.port` u konfiguraciji.
"""

from __future__ import annotations

import argparse
import os

import uvicorn

from generator.store import DEFAULT_PATH, load

from .main import create_app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="api", description="PicoWAF API (FastAPI)")
    parser.add_argument("--config", default=DEFAULT_PATH, help="putanja do config.json")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=None, help="default: global.api.port")
    parser.add_argument("--reload", action="store_true", help="auto-reload (dev)")
    args = parser.parse_args(argv)

    port = args.port if args.port is not None else load(args.config).global_.api.port

    if args.reload:
        os.environ["PICOWAF_CONFIG"] = args.config
        uvicorn.run("api.main:app", host=args.host, port=port, reload=True)
    else:
        uvicorn.run(create_app(args.config), host=args.host, port=port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
