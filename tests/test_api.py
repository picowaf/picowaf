"""Testovi za HTTP API (api.app.App.handle).

Pokretanje:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from api.app import App
from generator import store

TOKEN = "secret-token"


def _config_dict(api_enabled: bool = True) -> dict:
    return {
        "version": 1,
        "global": {
            "api": {"enabled": api_enabled, "port": 8000, "token": TOKEN},
            "acme": {"email": "a@b.c"},
        },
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


class ApiTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        store.save(store.loads(json.dumps(_config_dict())), self.path)
        self.app = App(self.path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def call(self, method, path, body=None, *, token=TOKEN, query=None, headers=None):
        raw = json.dumps(body).encode() if body is not None else b""
        hdrs = {"authorization": f"Bearer {token}"}
        if headers:
            hdrs.update(headers)
        resp = self.app.handle(method, path, query or {}, hdrs, raw)
        return resp.status, resp.json()

    def raw(self, method, path, body=None, *, token=TOKEN, query=None, headers=None):
        raw = json.dumps(body).encode() if body is not None else b""
        hdrs = {"authorization": f"Bearer {token}"}
        if headers:
            hdrs.update(headers)
        return self.app.handle(method, path, query or {}, hdrs, raw)


class AuthTest(ApiTestBase):
    def test_health_is_public(self) -> None:
        resp = self.app.handle("GET", "/api/health", {}, {}, b"")
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_visualize_is_public_html(self) -> None:
        resp = self.app.handle("GET", "/api/visualize", {}, {}, b"")
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.content_type, "text/html; charset=utf-8")
        body = resp.body.decode("utf-8")
        self.assertIn("<!DOCTYPE html>", body)
        self.assertNotIn(TOKEN, body)  # token redigovan

    def test_visualize_download_header(self) -> None:
        resp = self.raw("GET", "/api/visualize", query={"download": "1"})
        self.assertIn("attachment", resp.headers.get("Content-Disposition", ""))

    def test_missing_token(self) -> None:
        resp = self.app.handle("GET", "/api/sites", {}, {}, b"")
        self.assertEqual(resp.status, 401)

    def test_wrong_token(self) -> None:
        status, _ = self.call("GET", "/api/sites", token="nope")
        self.assertEqual(status, 403)

    def test_api_disabled(self) -> None:
        store.save(store.loads(json.dumps(_config_dict(api_enabled=False))), self.path)
        status, _ = self.call("GET", "/api/sites")
        self.assertEqual(status, 503)

    def test_token_is_redacted(self) -> None:
        _, payload = self.call("GET", "/api/config")
        self.assertEqual(payload["global"]["api"]["token"], "***")


class SiteApiTest(ApiTestBase):
    def test_crud_flow(self) -> None:
        status, payload = self.call("GET", "/api/sites")
        self.assertEqual([s["name"] for s in payload], ["s"])

        new = {
            "name": "blog",
            "server_name": ["blog.example"],
            "upstream": {"name": "b", "servers": ["app:8000"]},
        }
        status, payload = self.call("POST", "/api/sites", new)
        self.assertEqual(status, 201)
        self.assertEqual(payload["name"], "blog")

        status, payload = self.call("GET", "/api/sites/blog")
        self.assertEqual(status, 200)
        self.assertEqual(payload["server_name"], ["blog.example"])

        status, payload = self.call("PUT", "/api/sites/blog", {**new, "server_name": ["x.example"]})
        self.assertEqual(status, 200)
        self.assertEqual(payload["server_name"], ["x.example"])

        status, _ = self.call("DELETE", "/api/sites/blog")
        self.assertEqual(status, 200)
        _, payload = self.call("GET", "/api/sites")
        self.assertEqual([s["name"] for s in payload], ["s"])

    def test_create_invalid_site_returns_400(self) -> None:
        status, payload = self.call("POST", "/api/sites", {"name": "x", "server_name": ["x"],
                                                            "presets": ["ghost"]})
        self.assertEqual(status, 400)
        self.assertIn("ghost", payload["error"])

    def test_unknown_route_404(self) -> None:
        status, _ = self.call("GET", "/api/nope")
        self.assertEqual(status, 404)

    def test_method_not_allowed_405(self) -> None:
        status, _ = self.call("PATCH", "/api/sites")
        self.assertEqual(status, 405)

    def test_bad_json_400(self) -> None:
        resp = self.app.handle("POST", "/api/sites", {}, {"authorization": f"Bearer {TOKEN}"}, b"{nope")
        self.assertEqual(resp.status, 400)


class LocationApiTest(ApiTestBase):
    def test_locations(self) -> None:
        status, payload = self.call("POST", "/api/sites/s/locations", {"path": "/admin", "match": "exact"})
        self.assertEqual(status, 201)
        status, payload = self.call("GET", "/api/sites/s/locations")
        self.assertEqual([l["path"] for l in payload], ["/admin"])
        status, _ = self.call("PUT", "/api/sites/s/locations", {"path": "/admin", "match": "prefix"},
                              query={"path": "/admin"})
        self.assertEqual(status, 200)
        status, _ = self.call("DELETE", "/api/sites/s/locations", query={"path": "/admin"})
        self.assertEqual(status, 200)

    def test_missing_path_query(self) -> None:
        status, _ = self.call("DELETE", "/api/sites/s/locations")
        self.assertEqual(status, 400)


class PresetApiTest(ApiTestBase):
    def test_create_and_references(self) -> None:
        status, _ = self.call("POST", "/api/presets/geo", {"geoblock": {"countries": ["KP"]}})
        self.assertEqual(status, 201)
        status, payload = self.call("GET", "/api/presets/geo/references")
        self.assertEqual(payload["references"], [])

    def test_attach_detach(self) -> None:
        status, _ = self.call("POST", "/api/presets/geo", {"geoblock": {"countries": ["KP"]}})
        status, payload = self.call("POST", "/api/sites/s/presets", {"preset": "geo"})
        self.assertEqual(status, 200)
        _, payload = self.call("GET", "/api/presets/geo/references")
        self.assertEqual(payload["references"], ["s"])
        status, _ = self.call("DELETE", "/api/sites/s/presets/geo")
        self.assertEqual(status, 200)

    def test_delete_referenced_requires_force(self) -> None:
        status, payload = self.call("DELETE", "/api/presets/p")
        self.assertEqual(status, 400)
        self.assertIn("force", payload["error"])
        status, _ = self.call("DELETE", "/api/presets/p", query={"force": "true"})
        self.assertEqual(status, 200)

    def test_rename(self) -> None:
        status, _ = self.call("POST", "/api/presets/p/rename", {"new_name": "p2"})
        self.assertEqual(status, 200)
        _, payload = self.call("GET", "/api/presets")
        self.assertEqual([p["name"] for p in payload], ["p2"])


class IPListApiTest(ApiTestBase):
    def test_add_and_remove_ip(self) -> None:
        status, payload = self.call("POST", "/api/ip-lists/office/ips", {"entry": "203.0.113.5"})
        self.assertEqual(status, 201)
        self.assertIn("203.0.113.5", payload["ips"])
        status, payload = self.call("DELETE", "/api/ip-lists/office/ips", query={"entry": "203.0.113.5"})
        self.assertEqual(status, 200)
        self.assertNotIn("203.0.113.5", payload["ips"])

    def test_invalid_ip_400(self) -> None:
        status, _ = self.call("POST", "/api/ip-lists/office/ips", {"entry": "999.1.1.1"})
        self.assertEqual(status, 400)

    def test_references(self) -> None:
        _, payload = self.call("GET", "/api/ip-lists/office/references")
        self.assertEqual(payload["references"], ["p"])


class GlobalApiTest(ApiTestBase):
    def test_patch_global(self) -> None:
        status, payload = self.call("PATCH", "/api/global", {"debug": {"enabled": True, "verbose": True}})
        self.assertEqual(status, 200)
        self.assertTrue(payload["debug"]["enabled"])
        self.assertEqual(payload["api"]["token"], "***")

    def test_validate_endpoint(self) -> None:
        status, payload = self.call("GET", "/api/validate")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])


class DocsTest(ApiTestBase):
    def test_api_root_is_visualization(self) -> None:
        for path in ("/api", "/api/"):
            resp = self.app.handle("GET", path, {}, {}, b"")
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.content_type, "text/html; charset=utf-8")
            self.assertIn("<!DOCTYPE html>", resp.body.decode("utf-8"))

    def test_swagger_docs(self) -> None:
        resp = self.app.handle("GET", "/api/docs", {}, {}, b"")
        self.assertEqual(resp.status, 200)
        body = resp.body.decode("utf-8")
        self.assertIn("swagger", body.lower())
        self.assertIn("/api/openapi.json", body)

    def test_openapi_spec(self) -> None:
        resp = self.app.handle("GET", "/api/openapi.json", {}, {}, b"")
        self.assertEqual(resp.status, 200)
        spec = resp.json()
        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertIn("/api/sites", spec["paths"])
        self.assertIn("bearerAuth", spec["components"]["securitySchemes"])
        # javna ruta nema security, zasticena ima
        self.assertEqual(spec["paths"]["/api/health"]["get"]["security"], [])
        self.assertNotIn("security", spec["paths"]["/api/sites"]["get"])


if __name__ == "__main__":
    unittest.main()
