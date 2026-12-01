"""Render sloj: iz `Root` objekta u izlazne fajlove.

Za sada: HTML vizualizacija (`render.html`).
Nginx/WAF/ACME renderi dolaze u sledecoj fazi.
"""

from .html import render_file, render_html

__all__ = ["render_html", "render_file"]
