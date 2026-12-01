"""Testovi za CRUD sloj (generator.crud).

Pokretanje:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from generator import crud, store, validate_config
from generator.models import Headers, IPList, Location, Preset, Site, Upstream


def _root():
    return store.loads(
        json.dumps(
            {
                "version": 1,
                "global": {"api": {"token": "t"}, "acme": {"email": "a@b.c"}},
                "ip_lists": {"office": {"action": "allow", "ips": ["10.0.0.0/8"]}},
                "presets": {"p": {"ip_list": {"list": "office"}}},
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


def _site(name: str, **kw) -> Site:
    site = Site(name=name, server_name=[f"{name}.example"],
                upstream=Upstream(name=f"{name}_up", servers=["app:8000"]))
    for key, value in kw.items():
        setattr(site, key, value)
    return site


class SiteCrudTest(unittest.TestCase):
    def test_add_get_list_remove(self) -> None:
        root = _root()
        crud.add_site(root, _site("new"))
        self.assertEqual(crud.list_sites(root), ["s", "new"])
        self.assertEqual(crud.get_site(root, "new").name, "new")
        crud.remove_site(root, "new")
        self.assertEqual(crud.list_sites(root), ["s"])

    def test_duplicate_site_raises(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.add_site(root, _site("s"))

    def test_overwrite(self) -> None:
        root = _root()
        crud.add_site(root, _site("s", server_name=["changed"]), overwrite=True)
        self.assertEqual(crud.get_site(root, "s").server_name, ["changed"])

    def test_unknown_preset_ref_is_rolled_back(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.add_site(root, _site("bad", presets=["ghost"]))
        self.assertNotIn("bad", crud.list_sites(root))

    def test_update_unknown_field_raises(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.update_site(root, "s", nope=1)


class LocationCrudTest(unittest.TestCase):
    def test_add_update_remove(self) -> None:
        root = _root()
        crud.add_location(root, "s", Location(path="/admin"))
        crud.update_location(root, "s", "/admin", match="exact")
        self.assertEqual(crud.get_location(root, "s", "/admin").match, "exact")
        crud.remove_location(root, "s", "/admin")
        self.assertEqual(crud.get_site(root, "s").locations, [])


class PresetCrudTest(unittest.TestCase):
    def test_remove_referenced_requires_force(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.remove_preset(root, "p")
        crud.remove_preset(root, "p", force=True)
        self.assertNotIn("p", crud.list_presets(root))
        self.assertEqual(crud.get_site(root, "s").presets, [])

    def test_rename_updates_references(self) -> None:
        root = _root()
        crud.rename_preset(root, "p", "p2")
        self.assertIn("p2", crud.list_presets(root))
        self.assertEqual(crud.get_site(root, "s").presets, ["p2"])

    def test_empty_preset_rejected(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.add_preset(root, "empty", Preset())
        self.assertNotIn("empty", crud.list_presets(root))


class IPListCrudTest(unittest.TestCase):
    def test_add_invalid_ip_is_rolled_back(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.add_ip(root, "office", "999.1.1.1")
        self.assertNotIn("999.1.1.1", crud.get_ip_list(root, "office").ips)

    def test_add_valid_ip(self) -> None:
        root = _root()
        crud.add_ip(root, "office", "203.0.113.5")
        self.assertIn("203.0.113.5", crud.get_ip_list(root, "office").ips)

    def test_rename_updates_preset_refs(self) -> None:
        root = _root()
        crud.rename_ip_list(root, "office", "corp")
        self.assertIn("corp", crud.list_ip_lists(root))
        self.assertEqual(crud.get_preset(root, "p").ip_list.list_name, "corp")

    def test_force_remove_that_empties_preset_is_rolled_back(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.remove_ip_list(root, "office", force=True)
        # rollback: i lista i referenca su ostale
        self.assertIn("office", crud.list_ip_lists(root))
        self.assertEqual(crud.get_preset(root, "p").ip_list.list_name, "office")


class ReferenceCrudTest(unittest.TestCase):
    def test_attach_detach(self) -> None:
        root = _root()
        crud.add_preset(root, "p2", Preset(headers=Headers()))
        crud.attach_preset(root, "p2", "s")
        self.assertIn("p2", crud.get_site(root, "s").presets)
        crud.detach_preset(root, "p2", "s")
        self.assertNotIn("p2", crud.get_site(root, "s").presets)

    def test_attach_to_location(self) -> None:
        root = _root()
        crud.add_location(root, "s", Location(path="/admin"))
        crud.attach_preset(root, "p", "s", "/admin")
        self.assertIn("p", crud.get_location(root, "s", "/admin").presets)

    def test_attach_unknown_preset_raises(self) -> None:
        root = _root()
        with self.assertRaises(crud.CrudError):
            crud.attach_preset(root, "ghost", "s")


class ConfigFacadeTest(unittest.TestCase):
    def test_save_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            store.save(_root(), path)
            cfg = crud.Config(path)
            crud.add_ip(cfg.root, "office", "203.0.113.5")
            cfg.save()
            again = crud.Config(path)
            self.assertIn("203.0.113.5", crud.get_ip_list(again.root, "office").ips)
            self.assertEqual(validate_config(again.root), [])


if __name__ == "__main__":
    unittest.main()
