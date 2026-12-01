"""Ulazna tacka: `python -m api`.

Port se, ako nije zadat, cita iz `global.api.port` u konfiguraciji.
"""

from __future__ import annotations

import argparse
import sys

from generator.store import DEFAULT_PATH, load

from .server import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="api", description="PicoWAF CRUD API")
    parser.add_argument("--config", default=DEFAULT_PATH, help="putanja do config.json")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=None, help="default: global.api.port")
    parser.add_argument("--no-auth", action="store_true", help="iskljuci proveru tokena")
    args = parser.parse_args(argv)

    port = args.port
    if port is None:
        port = load(args.config).global_.api.port

    httpd = serve(args.config, args.host, port, require_auth=not args.no_auth)
    print(f"PicoWAF API na http://{args.host}:{port}  (config: {args.config})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nzaustavljeno", file=sys.stderr)
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
