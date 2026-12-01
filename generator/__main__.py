"""CLI za PicoWAF JSON sloj.

Primeri:
    python -m generator init [putanja]        # napravi config.json sa default-ima
    python -m generator validate [putanja]    # proveri semu i reference
    python -m generator show [putanja]        # ispisi normalizovan JSON

Ako putanja nije data, koristi se `config.json` u tekucem direktorijumu.
"""

from __future__ import annotations

import argparse
import sys

from . import store
from .render import render_file
from .validate import validate as run_validate


def _cmd_init(args: argparse.Namespace) -> int:
    path = store.ensure(args.path, force=args.force)
    print(f"OK: {path}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    root = store.load(args.path)
    errors = run_validate(root)
    if errors:
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        print(f"Greske: {len(errors)}", file=sys.stderr)
        return 1
    print(f"OK: {args.path} je validan")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    root = store.load(args.path)
    sys.stdout.write(store.dumps(root))
    return 0


def _cmd_html(args: argparse.Namespace) -> int:
    out = render_file(args.path, args.out)
    print(f"OK: {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="generator", description="PicoWAF config manager")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="napravi config.json sa default-ima")
    p_init.add_argument("path", nargs="?", default=store.DEFAULT_PATH)
    p_init.add_argument("--force", action="store_true", help="prepisi postojeci fajl")
    p_init.set_defaults(func=_cmd_init)

    p_val = sub.add_parser("validate", help="proveri konfiguraciju")
    p_val.add_argument("path", nargs="?", default=store.DEFAULT_PATH)
    p_val.set_defaults(func=_cmd_validate)

    p_show = sub.add_parser("show", help="ispisi normalizovan JSON")
    p_show.add_argument("path", nargs="?", default=store.DEFAULT_PATH)
    p_show.set_defaults(func=_cmd_show)

    p_html = sub.add_parser("html", help="generisi staticnu HTML vizualizaciju")
    p_html.add_argument("path", nargs="?", default=store.DEFAULT_PATH)
    p_html.add_argument("-o", "--out", default="www/index.html", help="izlazni HTML fajl")
    p_html.set_defaults(func=_cmd_html)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
