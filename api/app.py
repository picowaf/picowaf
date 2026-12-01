"""HTTP aplikacija: rute, autentifikacija i dispatch.

`App.handle()` je cista funkcija (bez socket-a) pa se lako testira.
"""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Any, Dict, Optional, Union

from generator import crud
from generator.models import Global, IPList, Location, Preset, Site
from generator.render import render_html
from generator.store import DEFAULT_PATH
from generator.validate import validate

from .errors import ApiError
from .openapi import DOCS_HTML, PUBLIC, build_spec
from .response import Response
from .router import Router, _MethodNotAllowed
from .store import ConfigStore


def _token_from(headers: Dict[str, str]) -> str:
    auth = headers.get("authorization", "") or headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("x-api-token", "") or headers.get("X-API-Token", "")


def _as_bool(value: Optional[str]) -> bool:
    return str(value).lower() in ("1", "true", "yes", "on")


def _redact_global(data: Dict[str, Any]) -> Dict[str, Any]:
    api = data.get("global", {}).get("api")
    if isinstance(api, dict) and "token" in api:
        api["token"] = "***"
    return data


class App:
    def __init__(self, config_path: Union[str, Path] = DEFAULT_PATH, *, require_auth: bool = True):
        self.store = ConfigStore(config_path)
        self.require_auth = require_auth
        self.router = Router()
        self._register()

    # --- dispatch ----------------------------------------------------------

    def handle(
        self,
        method: str,
        path: str,
        query: Dict[str, str],
        headers: Dict[str, str],
        raw_body: bytes,
    ) -> Response:
        try:
            if not (method.upper() == "GET" and path in PUBLIC):
                self._check_auth(headers)
            body = self._parse_body(raw_body)
            match = self.router.match(method, path)
            if match is None:
                raise ApiError(404, f"nema rute: {method} {path}")
            handler, params = match
            result = handler(params, body, query)
            if isinstance(result, Response):
                return result
            status, payload = result
            return Response.json_response(status, payload)
        except _MethodNotAllowed:
            return Response.json_response(405, {"error": "metod nije dozvoljen"})
        except ApiError as exc:
            payload: Dict[str, Any] = {"error": exc.message}
            if exc.details is not None:
                payload["details"] = exc.details
            return Response.json_response(exc.status, payload)
        except (crud.CrudError, ValueError) as exc:
            return Response.json_response(400, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - sigurnosna mreza
            return Response.json_response(500, {"error": f"{type(exc).__name__}: {exc}"})

    def _check_auth(self, headers: Dict[str, str]) -> None:
        if not self.require_auth:
            return
        root = self.store.read()
        api = root.global_.api
        if not api.enabled:
            raise ApiError(503, "API je iskljucen (global.api.enabled=false)")
        provided = _token_from(headers)
        if not provided:
            raise ApiError(401, "nedostaje token (Authorization: Bearer ... ili X-API-Token)")
        if not api.token or not secrets.compare_digest(provided, api.token):
            raise ApiError(403, "nevalidan token")

    @staticmethod
    def _parse_body(raw: bytes) -> Any:
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(400, f"nevalidan JSON body: {exc}") from None

    @staticmethod
    def _model(cls, body: Any):
        if body is None:
            raise ApiError(400, "ocekivan JSON body")
        if not isinstance(body, dict):
            raise ApiError(400, "ocekivan JSON objekat")
        return cls.from_dict(body)

    @staticmethod
    def _require_query(query: Dict[str, str], key: str) -> str:
        value = query.get(key)
        if value is None or value == "":
            raise ApiError(400, f"nedostaje query parametar '{key}'")
        return value

    # --- rute --------------------------------------------------------------

    def _register(self) -> None:
        r = self.router

        r.add("GET", "/api", self._visualize)
        r.add("GET", "/api/", self._visualize)
        r.add("GET", "/api/visualize", self._visualize)
        r.add("GET", "/api/docs", self._docs)
        r.add("GET", "/api/openapi.json", self._openapi)
        r.add("GET", "/api/health", self._health)
        r.add("GET", "/api/config", self._get_config)
        r.add("GET", "/api/validate", self._validate)

        r.add("GET", "/api/global", self._get_global)
        r.add("PUT", "/api/global", self._put_global)
        r.add("PATCH", "/api/global", self._patch_global)

        r.add("GET", "/api/sites", self._list_sites)
        r.add("POST", "/api/sites", self._create_site)
        r.add("GET", "/api/sites/{name}", self._get_site)
        r.add("PUT", "/api/sites/{name}", self._put_site)
        r.add("DELETE", "/api/sites/{name}", self._delete_site)
        r.add("GET", "/api/sites/{name}/locations", self._list_locations)
        r.add("POST", "/api/sites/{name}/locations", self._create_location)
        r.add("PUT", "/api/sites/{name}/locations", self._put_location)
        r.add("DELETE", "/api/sites/{name}/locations", self._delete_location)
        r.add("POST", "/api/sites/{name}/presets", self._attach_preset)
        r.add("DELETE", "/api/sites/{name}/presets/{preset}", self._detach_preset)

        r.add("GET", "/api/presets", self._list_presets)
        r.add("POST", "/api/presets/{name}", self._create_preset)
        r.add("GET", "/api/presets/{name}", self._get_preset)
        r.add("PUT", "/api/presets/{name}", self._put_preset)
        r.add("DELETE", "/api/presets/{name}", self._delete_preset)
        r.add("POST", "/api/presets/{name}/rename", self._rename_preset)
        r.add("GET", "/api/presets/{name}/references", self._preset_references)

        r.add("GET", "/api/ip-lists", self._list_ip_lists)
        r.add("POST", "/api/ip-lists/{name}", self._create_ip_list)
        r.add("GET", "/api/ip-lists/{name}", self._get_ip_list)
        r.add("PUT", "/api/ip-lists/{name}", self._put_ip_list)
        r.add("DELETE", "/api/ip-lists/{name}", self._delete_ip_list)
        r.add("POST", "/api/ip-lists/{name}/rename", self._rename_ip_list)
        r.add("GET", "/api/ip-lists/{name}/references", self._ip_list_references)
        r.add("POST", "/api/ip-lists/{name}/ips", self._add_ip)
        r.add("DELETE", "/api/ip-lists/{name}/ips", self._remove_ip)

    # --- health / config ---------------------------------------------------

    def _health(self, params, body, query):
        root = self.store.read()
        return 200, {
            "status": "ok",
            "version": root.version,
            "api_enabled": root.global_.api.enabled,
            "counts": {
                "sites": len(root.sites),
                "presets": len(root.presets),
                "ip_lists": len(root.ip_lists),
            },
        }

    def _get_config(self, params, body, query):
        return 200, _redact_global(self.store.read().to_dict())

    def _visualize(self, params, body, query):
        """Live HTML vizualizacija trenutne konfiguracije (token redigovan)."""
        html = render_html(self.store.read())
        return Response.html(200, html, download=_as_bool(query.get("download")))

    def _docs(self, params, body, query):
        return Response.html(200, DOCS_HTML)

    def _openapi(self, params, body, query):
        return 200, build_spec()

    def _validate(self, params, body, query):
        errors = validate(self.store.read())
        return 200, {"ok": not errors, "errors": errors}

    # --- global ------------------------------------------------------------

    def _get_global(self, params, body, query):
        data = self.store.read().global_.to_dict()
        return 200, _redact_global({"global": data})["global"]

    def _put_global(self, params, body, query):
        new = self._model(Global, body)
        result = self.store.mutate(lambda root: crud.replace_global(root, new))
        return 200, _redact_global({"global": result.to_dict()})["global"]

    def _patch_global(self, params, body, query):
        if not isinstance(body, dict):
            raise ApiError(400, "ocekivan JSON objekat")

        def fn(root):
            merged = {**root.global_.to_dict(), **body}
            return crud.replace_global(root, Global.from_dict(merged))

        result = self.store.mutate(fn)
        return 200, _redact_global({"global": result.to_dict()})["global"]

    # --- sites -------------------------------------------------------------

    def _list_sites(self, params, body, query):
        return 200, [s.to_dict() for s in self.store.read().sites]

    def _create_site(self, params, body, query):
        site = self._model(Site, body)
        result = self.store.mutate(lambda root: crud.add_site(root, site))
        return 201, result.to_dict()

    def _get_site(self, params, body, query):
        return 200, crud.get_site(self.store.read(), params["name"]).to_dict()

    def _put_site(self, params, body, query):
        site = self._model(Site, body)
        result = self.store.mutate(lambda root: crud.replace_site(root, params["name"], site))
        return 200, result.to_dict()

    def _delete_site(self, params, body, query):
        self.store.mutate(lambda root: crud.remove_site(root, params["name"]))
        return 200, {"deleted": params["name"]}

    # --- locations ---------------------------------------------------------

    def _list_locations(self, params, body, query):
        site = crud.get_site(self.store.read(), params["name"])
        return 200, [loc.to_dict() for loc in site.locations]

    def _create_location(self, params, body, query):
        loc = self._model(Location, body)
        result = self.store.mutate(lambda root: crud.add_location(root, params["name"], loc))
        return 201, result.to_dict()

    def _put_location(self, params, body, query):
        path = self._require_query(query, "path")
        loc = self._model(Location, body)
        result = self.store.mutate(lambda root: crud.replace_location(root, params["name"], path, loc))
        return 200, result.to_dict()

    def _delete_location(self, params, body, query):
        path = self._require_query(query, "path")
        self.store.mutate(lambda root: crud.remove_location(root, params["name"], path))
        return 200, {"deleted": path}

    def _attach_preset(self, params, body, query):
        if not isinstance(body, dict) or not body.get("preset"):
            raise ApiError(400, "ocekivan body {\"preset\": \"...\", \"location\": \"/path\"}")
        preset = body["preset"]
        location = body.get("location")
        self.store.mutate(lambda root: crud.attach_preset(root, preset, params["name"], location))
        return 200, {"attached": preset, "site": params["name"], "location": location}

    def _detach_preset(self, params, body, query):
        location = query.get("location")
        self.store.mutate(lambda root: crud.detach_preset(root, params["preset"], params["name"], location))
        return 200, {"detached": params["preset"], "site": params["name"], "location": location}

    # --- presets -----------------------------------------------------------

    def _list_presets(self, params, body, query):
        return 200, [{"name": n, **p.to_dict()} for n, p in self.store.read().presets.items()]

    def _create_preset(self, params, body, query):
        preset = self._model(Preset, body)
        result = self.store.mutate(lambda root: crud.add_preset(root, params["name"], preset))
        return 201, result.to_dict()

    def _get_preset(self, params, body, query):
        return 200, crud.get_preset(self.store.read(), params["name"]).to_dict()

    def _put_preset(self, params, body, query):
        preset = self._model(Preset, body)
        result = self.store.mutate(lambda root: crud.replace_preset(root, params["name"], preset))
        return 200, result.to_dict()

    def _delete_preset(self, params, body, query):
        force = _as_bool(query.get("force"))
        self.store.mutate(lambda root: crud.remove_preset(root, params["name"], force=force))
        return 200, {"deleted": params["name"]}

    def _rename_preset(self, params, body, query):
        new_name = self._new_name(body)
        self.store.mutate(lambda root: crud.rename_preset(root, params["name"], new_name))
        return 200, {"renamed": {"from": params["name"], "to": new_name}}

    def _preset_references(self, params, body, query):
        refs = crud.referencing_sites(self.store.read(), params["name"])
        return 200, {"references": refs}

    # --- ip lists ----------------------------------------------------------

    def _list_ip_lists(self, params, body, query):
        return 200, [{"name": n, **l.to_dict()} for n, l in self.store.read().ip_lists.items()]

    def _create_ip_list(self, params, body, query):
        ip_list = self._model(IPList, body)
        result = self.store.mutate(lambda root: crud.add_ip_list(root, params["name"], ip_list))
        return 201, result.to_dict()

    def _get_ip_list(self, params, body, query):
        return 200, crud.get_ip_list(self.store.read(), params["name"]).to_dict()

    def _put_ip_list(self, params, body, query):
        ip_list = self._model(IPList, body)
        result = self.store.mutate(lambda root: crud.replace_ip_list(root, params["name"], ip_list))
        return 200, result.to_dict()

    def _delete_ip_list(self, params, body, query):
        force = _as_bool(query.get("force"))
        self.store.mutate(lambda root: crud.remove_ip_list(root, params["name"], force=force))
        return 200, {"deleted": params["name"]}

    def _rename_ip_list(self, params, body, query):
        new_name = self._new_name(body)
        self.store.mutate(lambda root: crud.rename_ip_list(root, params["name"], new_name))
        return 200, {"renamed": {"from": params["name"], "to": new_name}}

    def _ip_list_references(self, params, body, query):
        refs = crud.referencing_presets(self.store.read(), params["name"])
        return 200, {"references": refs}

    def _add_ip(self, params, body, query):
        if not isinstance(body, dict) or not body.get("entry"):
            raise ApiError(400, "ocekivan body {\"entry\": \"1.2.3.4\"}")
        result = self.store.mutate(lambda root: crud.add_ip(root, params["name"], body["entry"]))
        return 201, result.to_dict()

    def _remove_ip(self, params, body, query):
        entry = self._require_query(query, "entry")
        result = self.store.mutate(lambda root: crud.remove_ip(root, params["name"], entry))
        return 200, result.to_dict()

    # --- pomocno -----------------------------------------------------------

    @staticmethod
    def _new_name(body: Any) -> str:
        if not isinstance(body, dict) or not body.get("new_name"):
            raise ApiError(400, "ocekivan body {\"new_name\": \"...\"}")
        return body["new_name"]
