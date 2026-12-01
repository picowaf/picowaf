"""OpenAPI 3 spec + Swagger UI za PicoWAF API.

Spec je rucno opisan (API je na stdlib-u, bez pydantic/FastAPI), a Swagger UI
se ucita sa CDN-a i cita `/api/openapi.json`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

__all__ = ["build_spec", "DOCS_HTML", "PUBLIC"]

PUBLIC = {
    "/api",
    "/api/",
    "/api/health",
    "/api/visualize",
    "/api/docs",
    "/api/openapi.json",
}


def _ref(name: str) -> Dict[str, Any]:
    return {"$ref": f"#/components/schemas/{name}"}


def _arr(name: str) -> Dict[str, Any]:
    return {"type": "array", "items": _ref(name)}


def _body(schema: Dict[str, Any]) -> Dict[str, Any]:
    return {"content": {"application/json": {"schema": schema}}}


def _qp(name: str, typ: str = "string", description: str = "") -> Dict[str, Any]:
    return {
        "name": name,
        "in": "query",
        "required": False,
        "schema": {"type": typ},
        "description": description,
    }


# (method, path, tag, summary, request_schema, response_schema, query_params)
_ROUTES: List[tuple] = [
    ("GET", "/api", "Vizualizacija", "HTML vizualizacija konfiguracije", None, None, None),
    ("GET", "/api/", "Vizualizacija", "HTML vizualizacija konfiguracije", None, None, None),
    ("GET", "/api/visualize", "Vizualizacija", "HTML vizualizacija (live)", None, None,
     [_qp("download", "boolean", "preuzmi kao fajl")]),
    ("GET", "/api/health", "Sistem", "Status API-ja", None, None, None),
    ("GET", "/api/config", "Sistem", "Cela konfiguracija (token redigovan)", None, None, None),
    ("GET", "/api/validate", "Sistem", "Validacija konfiguracije", None, None, None),

    ("GET", "/api/global", "Global", "Globalna sekcija", None, "Global", None),
    ("PUT", "/api/global", "Global", "Zameni globalnu sekciju", "Global", "Global", None),
    ("PATCH", "/api/global", "Global", "Delimicna izmena globalne sekcije", "Global", "Global", None),

    ("GET", "/api/sites", "Sajtovi", "Lista sajtova", None, None, None),
    ("POST", "/api/sites", "Sajtovi", "Dodaj sajt", "Site", "Site", None),
    ("GET", "/api/sites/{name}", "Sajtovi", "Jedan sajt", None, "Site", None),
    ("PUT", "/api/sites/{name}", "Sajtovi", "Zameni sajt", "Site", "Site", None),
    ("DELETE", "/api/sites/{name}", "Sajtovi", "Obrisi sajt", None, None, None),

    ("GET", "/api/sites/{name}/locations", "Lokacije", "Lokacije sajta", None, None, None),
    ("POST", "/api/sites/{name}/locations", "Lokacije", "Dodaj lokaciju", "Location", "Location", None),
    ("PUT", "/api/sites/{name}/locations", "Lokacije", "Zameni lokaciju", "Location", "Location",
     [_qp("path", "string", "putanja lokacije (obavezno)")]),
    ("DELETE", "/api/sites/{name}/locations", "Lokacije", "Obrisi lokaciju", None, None,
     [_qp("path", "string", "putanja lokacije (obavezno)")]),
    ("POST", "/api/sites/{name}/presets", "Sajtovi", "Zakaci preset na sajt/lokaciju", None, None, None),
    ("DELETE", "/api/sites/{name}/presets/{preset}", "Sajtovi", "Skini preset sa sajta/lokacije", None, None,
     [_qp("location", "string", "putanja lokacije (opciono)")]),

    ("GET", "/api/presets", "Preseti", "Lista preseta", None, None, None),
    ("POST", "/api/presets/{name}", "Preseti", "Dodaj preset", "Preset", "Preset", None),
    ("GET", "/api/presets/{name}", "Preseti", "Jedan preset", None, "Preset", None),
    ("PUT", "/api/presets/{name}", "Preseti", "Zameni preset", "Preset", "Preset", None),
    ("DELETE", "/api/presets/{name}", "Preseti", "Obrisi preset", None, None,
     [_qp("force", "boolean", "skini reference i obrisi")]),
    ("POST", "/api/presets/{name}/rename", "Preseti", "Preimenuj preset", None, None, None),
    ("GET", "/api/presets/{name}/references", "Preseti", "Gde se preset koristi", None, None, None),

    ("GET", "/api/ip-lists", "IP liste", "Lista IP listi", None, None, None),
    ("POST", "/api/ip-lists/{name}", "IP liste", "Dodaj IP listu", "IPList", "IPList", None),
    ("GET", "/api/ip-lists/{name}", "IP liste", "Jedna IP lista", None, "IPList", None),
    ("PUT", "/api/ip-lists/{name}", "IP liste", "Zameni IP listu", "IPList", "IPList", None),
    ("DELETE", "/api/ip-lists/{name}", "IP liste", "Obrisi IP listu", None, None,
     [_qp("force", "boolean", "skini reference i obrisi")]),
    ("POST", "/api/ip-lists/{name}/rename", "IP liste", "Preimenuj IP listu", None, None, None),
    ("GET", "/api/ip-lists/{name}/references", "IP liste", "Koji preseti koriste listu", None, None, None),
    ("POST", "/api/ip-lists/{name}/ips", "IP liste", "Dodaj IP/CIDR u listu", None, "IPList", None),
    ("DELETE", "/api/ip-lists/{name}/ips", "IP liste", "Ukloni IP/CIDR iz liste", None, "IPList",
     [_qp("entry", "string", "IP/CIDR (obavezno)")]),

    ("GET", "/api/docs", "Sistem", "Swagger UI", None, None, None),
    ("GET", "/api/openapi.json", "Sistem", "OpenAPI spec", None, None, None),
]


def _schemas() -> Dict[str, Any]:
    headers = {
        "type": "object",
        "properties": {
            "add": {"type": "object", "additionalProperties": {"type": "string"}},
            "remove": {"type": "array", "items": {"type": "string"}},
            "hide_upstream": {"type": "boolean"},
        },
    }
    rate = {
        "type": "object",
        "properties": {
            "zone": {"type": "string"},
            "rate": {"type": "string", "example": "10r/s"},
            "burst": {"type": "integer"},
        },
    }
    return {
        "Headers": headers,
        "RateLimit": rate,
        "API": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean"},
                "port": {"type": "integer", "minimum": 1, "maximum": 65535},
                "token": {"type": "string"},
            },
        },
        "Logging": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["stdout", "file", "syslog"]},
                "level": {"type": "string", "enum": ["debug", "info", "notice", "warn", "error", "crit"]},
                "path": {"type": "string", "nullable": True},
                "server": {"type": "string", "nullable": True},
                "facility": {"type": "string", "nullable": True},
            },
        },
        "Global": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean"},
                "debug": {"type": "object", "properties": {"enabled": {"type": "boolean"}, "verbose": {"type": "boolean"}}},
                "timing": {"type": "object", "properties": {"enabled": {"type": "boolean"}, "header": {"type": "string"}}},
                "api": _ref("API"),
                "geoip": {"type": "object", "properties": {"db": {"type": "string"}}},
                "logging": _ref("Logging"),
                "defaults": {"type": "object"},
                "acme": {"type": "object"},
                "security_headers": {"type": "object"},
                "headers": _ref("Headers"),
            },
        },
        "IPList": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["allow", "deny"]},
                "ips": {"type": "array", "items": {"type": "string"}, "example": ["10.0.0.0/8"]},
                "sources": {"type": "array", "items": {"type": "string"}},
            },
        },
        "IPListFacet": {
            "type": "object",
            "properties": {"list": {"type": "string"}, "action": {"type": "string", "enum": ["allow", "deny"]}},
        },
        "GeoBlockFacet": {"type": "object", "properties": {"countries": {"type": "array", "items": {"type": "string"}}}},
        "GeoAllowFacet": {"type": "object", "properties": {"countries": {"type": "array", "items": {"type": "string"}}}},
        "CaptchaFacet": {
            "type": "object",
            "properties": {"provider": {"type": "string"}, "action": {"type": "string"}},
        },
        "WordpressFacet": {
            "type": "object",
            "properties": {
                "block_urls": {"type": "array", "items": {"type": "string"}},
                "block_user_agents": {"type": "array", "items": {"type": "string"}},
                "rate_limit": _ref("RateLimit"),
            },
        },
        "Preset": {
            "type": "object",
            "description": "Kompozitni preset; bar jedan facet mora biti prisutan.",
            "properties": {
                "enabled": {"type": "boolean"},
                "headers": _ref("Headers"),
                "ip_list": _ref("IPListFacet"),
                "geoblock": _ref("GeoBlockFacet"),
                "geoallow": _ref("GeoAllowFacet"),
                "captcha": _ref("CaptchaFacet"),
                "wordpress": _ref("WordpressFacet"),
            },
        },
        "Listen": {"type": "object", "properties": {"http": {"type": "integer"}, "https": {"type": "integer"}}},
        "SSL": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean"},
                "mode": {"type": "string", "enum": ["acme", "custom", "off"]},
                "cert": {"type": "string", "nullable": True},
                "key": {"type": "string", "nullable": True},
                "chain": {"type": "string", "nullable": True},
            },
        },
        "Upstream": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "servers": {"type": "array", "items": {"type": "string"}}},
        },
        "WAF": {"type": "object", "properties": {"enabled": {"type": "boolean"}, "mode": {"type": "string", "enum": ["block", "monitor"]}}},
        "Location": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "example": "/admin"},
                "match": {"type": "string", "enum": ["prefix", "exact", "regex"]},
                "proxy_pass": {"type": "string", "nullable": True},
                "presets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["path"],
        },
        "Site": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "enabled": {"type": "boolean"},
                "server_name": {"type": "array", "items": {"type": "string"}},
                "listen": _ref("Listen"),
                "ssl": _ref("SSL"),
                "upstream": _ref("Upstream"),
                "presets": {"type": "array", "items": {"type": "string"}},
                "waf": _ref("WAF"),
                "headers": _ref("Headers"),
                "locations": {"type": "array", "items": _ref("Location")},
            },
            "required": ["name", "server_name"],
        },
    }


def build_spec() -> Dict[str, Any]:
    paths: Dict[str, Any] = {}
    for method, path, tag, summary, req, resp, query in _ROUTES:
        params: List[Dict[str, Any]] = [
            {"name": p, "in": "path", "required": True, "schema": {"type": "string"}}
            for p in re.findall(r"\{([^}]+)\}", path)
        ]
        params += list(query or [])

        op: Dict[str, Any] = {"tags": [tag], "summary": summary}
        if params:
            op["parameters"] = params
        if req:
            op["requestBody"] = {"required": True, **_body(_ref(req))}
        if resp:
            op["responses"] = {"200": {"description": "OK", **_body(_ref(resp))}}
        else:
            op["responses"] = {"200": {"description": "OK"}}
        if path in PUBLIC:
            op["security"] = []

        paths.setdefault(path, {})[method.lower()] = op

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "PicoWAF API",
            "version": "1.0.0",
            "description": "CRUD nad config.json + HTML vizualizacija. Autentifikacija: "
            "`Authorization: Bearer <token>` ili `X-API-Token: <token>` (token iz `global.api.token`).",
        },
        "servers": [{"url": "/", "description": "preko nginx-a ili direktno"}],
        "security": [{"bearerAuth": []}],
        "tags": [
            {"name": "Sistem"}, {"name": "Vizualizacija"}, {"name": "Global"},
            {"name": "Sajtovi"}, {"name": "Lokacije"}, {"name": "Preseti"}, {"name": "IP liste"},
        ],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"},
                "apiKeyAuth": {"type": "apiKey", "in": "header", "name": "X-API-Token"},
            },
            "schemas": _schemas(),
        },
    }


DOCS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PicoWAF API &middot; docs</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
  <style>body{margin:0;background:#fafafa}</style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({
      url: '/api/openapi.json',
      dom_id: '#swagger-ui',
      deepLinking: true,
      persistAuthorization: true,
      tryItOutEnabled: true
    });
  </script>
</body>
</html>
"""
