"""Testovi za PicoWAF JSON sloj (model, store, validacija).

Pokretanje:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import unittest

from generator import store, validate_config
from generator.models import Preset, Root, default_root


class RoundTripTest(unittest.TestCase):
    def test_default_round_trip(self) -> None:
        root = default_root()
        self.assertEqual(store.loads(store.dumps(root)).to_dict(), root.to_dict())

    def test_global_key_mapping(self) -> None:
        data = default_root().to_dict()
        self.assertIn("global", data)
        self.assertNotIn("global_", data)

    def test_none_facets_are_omitted(self) -> None:
        data = Root().to_dict()
        self.assertEqual(data["presets"], {})
        preset = Preset().to_dict()
        self.assertNotIn("geoblock", preset)
        self.assertNotIn("headers", preset)


class ValidationTest(unittest.TestCase):
    def _valid(self) -> Root:
        return store.loads(
            json.dumps(
                {
                    "version": 1,
                    "global": {"api": {"token": "t"}},
                    "ip_lists": {"office": {"action": "allow", "ips": ["10.0.0.0/8"]}},
                    "presets": {"p": {"ip_list": {"list": "office"}}},
                    "sites": [
                        {
                            "name": "s",
                            "server_name": ["s.example"],
                            "ssl": {"enabled": True, "mode": "acme"},
                            "upstream": {"name": "u", "servers": ["app:8000"]},
                            "presets": ["p"],
                        }
                    ],
                }
            )
        )

    def test_valid_config_has_no_errors(self) -> None:
        root = self._valid()
        root.global_.acme.email = "a@b.c"
        self.assertEqual(validate_config(root), [])

    def test_api_token_required(self) -> None:
        root = self._valid()
        root.global_.api.token = ""
        self.assertTrue(any("api.token" in e for e in validate_config(root)))

    def test_api_port_validated(self) -> None:
        root = self._valid()
        root.global_.api.port = 99999
        self.assertTrue(any("api.port" in e for e in validate_config(root)))

    def test_unknown_key_is_reported(self) -> None:
        root = store.loads(json.dumps({"version": 1, "nope": 1}))
        self.assertTrue(any("nepoznat kljuc 'nope'" in e for e in validate_config(root)))

    def test_bad_logging_type(self) -> None:
        root = self._valid()
        root.global_.logging.type = "carrier-pigeon"
        self.assertTrue(any("logging.type" in e for e in validate_config(root)))

    def test_custom_ssl_requires_cert_and_key(self) -> None:
        root = self._valid()
        root.global_.acme.email = "a@b.c"
        root.sites[0].ssl.mode = "custom"
        errors = validate_config(root)
        self.assertTrue(any("ssl.cert" in e for e in errors))
        self.assertTrue(any("ssl.key" in e for e in errors))

    def test_unknown_preset_reference(self) -> None:
        root = self._valid()
        root.sites[0].presets.append("ghost")
        self.assertTrue(any("'ghost' ne postoji" in e for e in validate_config(root)))

    def test_invalid_ip(self) -> None:
        root = self._valid()
        root.ip_lists["office"].ips.append("999.1.1.1")
        self.assertTrue(any("nije validan IP" in e for e in validate_config(root)))

    def test_preset_without_facet(self) -> None:
        root = self._valid()
        root.presets["empty"] = Preset()
        self.assertTrue(any("bar jedan facet" in e for e in validate_config(root)))


if __name__ == "__main__":
    unittest.main()
