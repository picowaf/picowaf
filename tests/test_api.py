"""Testovi za HTTP API (FastAPI, preko TestClient-a).

Pokretanje:
    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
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
        self.client = TestClient(create_app(self.path))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def headers(self, token: str | None = TOKEN) -> dict:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def call(self, method, path, body=None, *, token=TOKEN, params=None):
        return self.client.request(
            method, path, json=body, headers=self.headers(token), params=params
        )


class AuthTest(ApiTestBase):
    def test_health_is_public(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_visualize_is_public_html(self) -> None:
        resp = self.client.get("/api/visualize")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers["content-type"])
        self.assertIn("<!DOCTYPE html>", resp.text)
        self.assertNotIn(TOKEN, resp.text)

    def test_api_root_is_visualization(self) -> None:
        for path in ("/api", "/api/"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("<!DOCTYPE html>", resp.text)

    def test_visualize_download_header(self) -> None:
        resp = self.client.get("/api/visualize", params={"download": "true"})
        self.assertIn("attachment", resp.headers.get("content-disposition", ""))

    def test_missing_token(self) -> None:
        resp = self.client.get("/api/sites")
        self.assertEqual(resp.status_code, 401)

    def test_wrong_token(self) -> None:
        resp = self.call("GET", "/api/sites", token="nope")
        self.assertEqual(resp.status_code, 403)

    def test_api_disabled(self) -> None:
        store.save(store.loads(json.dumps(_config_dict(api_enabled=False))), self.path)
        resp = self.call("GET", "/api/sites")
        self.assertEqual(resp.status_code, 503)

    def test_token_is_redacted(self) -> None:
        resp = self.call("GET", "/api/config")
        self.assertEqual(resp.json()["global"]["api"]["token"], "***")


class DocsTest(ApiTestBase):
    def test_swagger_docs(self) -> None:
        resp = self.client.get("/api/docs")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("swagger", resp.text.lower())

    def test_openapi_spec(self) -> None:
        resp = self.client.get("/api/openapi.json")
        self.assertEqual(resp.status_code, 200)
        spec = resp.json()
        self.assertEqual(spec["openapi"].startswith("3."), True)
        self.assertIn("/api/sites", spec["paths"])
        self.assertIn("bearerAuth", spec["components"]["securitySchemes"])
        self.assertIn("apiKeyAuth", spec["components"]["securitySchemes"])
        # javna ruta nema security, zasticena ima
        self.assertFalse(spec["paths"]["/api/health"]["get"].get("security"))
        self.assertTrue(spec["paths"]["/api/sites"]["get"].get("security"))


class SiteApiTest(ApiTestBase):
    def test_crud_flow(self) -> None:
        resp = self.call("GET", "/api/sites")
        self.assertEqual([s["name"] for s in resp.json()], ["s"])

        new = {
            "name": "blog",
            "server_name": ["blog.example"],
            "upstream": {"name": "b", "servers": ["app:8000"]},
        }
        resp = self.call("POST", "/api/sites", new)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["name"], "blog")

        resp = self.call("GET", "/api/sites/blog")
        self.assertEqual(resp.json()["server_name"], ["blog.example"])

        resp = self.call("PUT", "/api/sites/blog", {**new, "server_name": ["x.example"]})
        self.assertEqual(resp.json()["server_name"], ["x.example"])

        resp = self.call("DELETE", "/api/sites/blog")
        self.assertEqual(resp.status_code, 200)
        resp = self.call("GET", "/api/sites")
        self.assertEqual([s["name"] for s in resp.json()], ["s"])

    def test_create_invalid_site_returns_400(self) -> None:
        resp = self.call("POST", "/api/sites", {"name": "x", "server_name": ["x"], "presets": ["ghost"]})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("ghost", resp.json()["error"])

    def test_unknown_route_404(self) -> None:
        resp = self.call("GET", "/api/nope")
        self.assertEqual(resp.status_code, 404)

    def test_bad_json_400(self) -> None:
        resp = self.client.post("/api/sites", content=b"{nope", headers=self.headers())
        self.assertEqual(resp.status_code, 422)


class LocationApiTest(ApiTestBase):
    def test_locations(self) -> None:
        resp = self.call("POST", "/api/sites/s/locations", {"path": "/admin", "match": "exact"})
        self.assertEqual(resp.status_code, 201)
        resp = self.call("GET", "/api/sites/s/locations")
        self.assertEqual([l["path"] for l in resp.json()], ["/admin"])
        resp = self.call("PUT", "/api/sites/s/locations", {"path": "/admin", "match": "prefix"},
                         params={"path": "/admin"})
        self.assertEqual(resp.status_code, 200)
        resp = self.call("DELETE", "/api/sites/s/locations", params={"path": "/admin"})
        self.assertEqual(resp.status_code, 200)

    def test_missing_path_query(self) -> None:
        resp = self.call("DELETE", "/api/sites/s/locations")
        self.assertEqual(resp.status_code, 422)


class PresetApiTest(ApiTestBase):
    def test_create_and_references(self) -> None:
        resp = self.call("POST", "/api/presets/geo", {"geoblock": {"countries": ["KP"]}})
        self.assertEqual(resp.status_code, 201)
        resp = self.call("GET", "/api/presets/geo/references")
        self.assertEqual(resp.json()["references"], [])

    def test_attach_detach(self) -> None:
        self.call("POST", "/api/presets/geo", {"geoblock": {"countries": ["KP"]}})
        resp = self.call("POST", "/api/sites/s/presets", {"preset": "geo"})
        self.assertEqual(resp.status_code, 200)
        resp = self.call("GET", "/api/presets/geo/references")
        self.assertEqual(resp.json()["references"], ["s"])
        resp = self.call("DELETE", "/api/sites/s/presets/geo")
        self.assertEqual(resp.status_code, 200)

    def test_delete_referenced_requires_force(self) -> None:
        resp = self.call("DELETE", "/api/presets/p")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("force", resp.json()["error"])
        resp = self.call("DELETE", "/api/presets/p", params={"force": "true"})
        self.assertEqual(resp.status_code, 200)

    def test_rename(self) -> None:
        resp = self.call("POST", "/api/presets/p/rename", {"new_name": "p2"})
        self.assertEqual(resp.status_code, 200)
        resp = self.call("GET", "/api/presets")
        self.assertEqual([p["name"] for p in resp.json()], ["p2"])


class IPListApiTest(ApiTestBase):
    def test_add_and_remove_ip(self) -> None:
        resp = self.call("POST", "/api/ip-lists/office/ips", {"entry": "203.0.113.5"})
        self.assertEqual(resp.status_code, 201)
        self.assertIn("203.0.113.5", resp.json()["ips"])
        resp = self.call("DELETE", "/api/ip-lists/office/ips", params={"entry": "203.0.113.5"})
        self.assertNotIn("203.0.113.5", resp.json()["ips"])

    def test_invalid_ip_400(self) -> None:
        resp = self.call("POST", "/api/ip-lists/office/ips", {"entry": "999.1.1.1"})
        self.assertEqual(resp.status_code, 400)

    def test_references(self) -> None:
        resp = self.call("GET", "/api/ip-lists/office/references")
        self.assertEqual(resp.json()["references"], ["p"])


class GlobalApiTest(ApiTestBase):
    def test_patch_global(self) -> None:
        resp = self.call("PATCH", "/api/global", {"debug": {"enabled": True, "verbose": True}})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["debug"]["enabled"])
        self.assertEqual(resp.json()["api"]["token"], "***")

    def test_validate_endpoint(self) -> None:
        resp = self.call("GET", "/api/validate")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["ok"])


if __name__ == "__main__":
    unittest.main()
