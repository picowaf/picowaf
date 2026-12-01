"""Testovi za HTML vizualizaciju (generator.render.html).

Pokretanje:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from generator import store
from generator.render import render_file, render_html

_CFG_RE = re.compile(r'<script type="application/json" id="cfg">(.*?)</script>', re.S)


def _root():
    return store.loads(
        json.dumps(
            {
                "version": 1,
                "global": {"api": {"enabled": True, "port": 8000, "token": "top-secret"}},
                "ip_lists": {"office": {"action": "allow", "ips": ["10.0.0.0/8"]}},
                "presets": {"p": {"geoblock": {"countries": ["KP"]}}},
                "sites": [
                    {
                        "name": "s",
                        "server_name": ["s.example"],
                        "upstream": {"name": "u", "servers": ["app:8000"]},
                        "presets": ["p"],
                    }
                ],
            }
        )
    )


class HtmlRenderTest(unittest.TestCase):
    def test_returns_full_document(self) -> None:
        html = render_html(_root())
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("</html>", html)
        self.assertIn('id="cfg"', html)

    def test_embedded_json_parses(self) -> None:
        html = render_html(_root())
        data = json.loads(_CFG_RE.search(html).group(1))
        self.assertEqual(data["version"], 1)
        self.assertEqual(len(data["sites"]), 1)

    def test_token_is_redacted(self) -> None:
        html = render_html(_root())
        self.assertNotIn("top-secret", html)
        data = json.loads(_CFG_RE.search(html).group(1))
        self.assertEqual(data["global"]["api"]["token"], "***")

    def test_closing_script_tag_is_escaped(self) -> None:
        root = _root()
        root.sites[0].server_name = ["evil</script><script>alert(1)</script>"]
        html = render_html(root)
        # JSON mora i dalje da se parsira, bez prekida skripte
        data = json.loads(_CFG_RE.search(html).group(1))
        self.assertEqual(data["sites"][0]["server_name"], ["evil</script><script>alert(1)</script>"])

    def test_render_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            out = Path(tmp) / "sub" / "index.html"
            store.save(_root(), cfg)
            result = render_file(cfg, out)
            self.assertEqual(result, out)
            self.assertTrue(out.exists())
            self.assertIn("PicoWAF", out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
