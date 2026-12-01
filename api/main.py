"""PicoWAF API na FastAPI.

Pokretanje:
    python -m api [--config config.json] [--host 0.0.0.0] [--port 8000]
    # ili: uvicorn api.main:app --host 0.0.0.0 --port 8000

Swagger UI:  /api/docs      OpenAPI:  /api/openapi.json
Vizualizacija:  /api  ili  /api/visualize
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any, Dict, Optional, Union

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Security
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from generator import crud
from generator.models import Global as GlobalModel
from generator.models import IPList as IPListModel
from generator.models import Location as LocationModel
from generator.models import Preset as PresetModel
from generator.models import Site as SiteModel
from generator.render import render_html
from generator.store import DEFAULT_PATH
from generator.validate import validate

from . import schemas
from .store import ConfigStore

__all__ = ["create_app", "app"]


# --- zavisnosti ------------------------------------------------------------


def get_store(request: Request) -> ConfigStore:
    return request.app.state.store


_bearer = HTTPBearer(auto_error=False, scheme_name="bearerAuth")
_apikey = APIKeyHeader(name="X-API-Token", auto_error=False, scheme_name="apiKeyAuth")


def auth(
    request: Request,
    cred: Optional[HTTPAuthorizationCredentials] = Security(_bearer),
    key: Optional[str] = Security(_apikey),
) -> None:
    api = request.app.state.store.read().global_.api
    if not api.enabled:
        raise HTTPException(503, "API je iskljucen (global.api.enabled=false)")
    provided = cred.credentials if cred is not None else (key or "")
    if not provided:
        raise HTTPException(401, "nedostaje token (Authorization: Bearer ... ili X-API-Token)")
    if not api.token or not secrets.compare_digest(provided, api.token):
        raise HTTPException(403, "nevalidan token")


def _to(model_cls, schema: BaseModel):
    return model_cls.from_dict(schema.model_dump(exclude_none=True))


def _redact(data: Dict[str, Any]) -> Dict[str, Any]:
    api = data.get("global", {}).get("api")
    if isinstance(api, dict) and "token" in api:
        api["token"] = "***"
    return data


# --- aplikacija ------------------------------------------------------------


def create_app(config_path: Union[str, Path, None] = None) -> FastAPI:
    path = Path(config_path) if config_path is not None else Path(DEFAULT_PATH)

    app = FastAPI(
        title="PicoWAF API",
        version="1.0.0",
        description=(
            "CRUD nad `config.json` + HTML vizualizacija. Autentifikacija: "
            "`Authorization: Bearer <token>` ili `X-API-Token: <token>` "
            "(token iz `global.api.token`)."
        ),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        openapi_tags=[
            {"name": "Sistem"},
            {"name": "Vizualizacija"},
            {"name": "Global"},
            {"name": "Sajtovi"},
            {"name": "Lokacije"},
            {"name": "Preseti"},
            {"name": "IP liste"},
        ],
    )
    app.state.store = ConfigStore(path)

    @app.exception_handler(crud.CrudError)
    async def _crud_error(_: Request, exc: crud.CrudError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    # --- javne rute --------------------------------------------------------

    @app.get("/api/health", tags=["Sistem"], summary="Status API-ja")
    def health(store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        root = store.read()
        return {
            "status": "ok",
            "version": root.version,
            "api_enabled": root.global_.api.enabled,
            "counts": {
                "sites": len(root.sites),
                "presets": len(root.presets),
                "ip_lists": len(root.ip_lists),
            },
        }

    @app.get("/api", response_class=HTMLResponse, tags=["Vizualizacija"],
             summary="HTML vizualizacija konfiguracije")
    @app.get("/api/", response_class=HTMLResponse, include_in_schema=False)
    @app.get("/api/visualize", response_class=HTMLResponse, tags=["Vizualizacija"],
             summary="HTML vizualizacija (live)")
    def visualize(store: ConfigStore = Depends(get_store), download: bool = False) -> HTMLResponse:
        html = render_html(store.read())
        headers = {"Content-Disposition": 'attachment; filename="picowaf.html"'} if download else None
        return HTMLResponse(html, headers=headers)

    # --- zasticene rute ----------------------------------------------------

    protected = APIRouter(dependencies=[Depends(auth)])

    @protected.get("/api/config", tags=["Sistem"], summary="Cela konfiguracija (token redigovan)")
    def get_config(store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return _redact(store.read().to_dict())

    @protected.get("/api/validate", tags=["Sistem"], summary="Validacija konfiguracije")
    def validate_config(store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        errors = validate(store.read())
        return {"ok": not errors, "errors": errors}

    # --- global ---

    @protected.get("/api/global", tags=["Global"], summary="Globalna sekcija")
    def get_global(store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return _redact({"global": store.read().global_.to_dict()})["global"]

    @protected.put("/api/global", tags=["Global"], summary="Zameni globalnu sekciju")
    def put_global(body: schemas.Global, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        result = store.mutate(lambda root: crud.replace_global(root, _to(GlobalModel, body)))
        return _redact({"global": result.to_dict()})["global"]

    @protected.patch("/api/global", tags=["Global"], summary="Delimicna izmena globalne sekcije")
    def patch_global(body: schemas.Global, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        changes = body.model_dump(exclude_unset=True)

        def fn(root):
            merged = {**root.global_.to_dict(), **changes}
            return crud.replace_global(root, GlobalModel.from_dict(merged))

        return _redact({"global": store.mutate(fn).to_dict()})["global"]

    # --- sites ---

    @protected.get("/api/sites", tags=["Sajtovi"], summary="Lista sajtova")
    def list_sites(store: ConfigStore = Depends(get_store)) -> list:
        return [s.to_dict() for s in store.read().sites]

    @protected.post("/api/sites", status_code=201, tags=["Sajtovi"], summary="Dodaj sajt")
    def create_site(body: schemas.Site, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        site = _to(SiteModel, body)
        return store.mutate(lambda root: crud.add_site(root, site)).to_dict()

    @protected.get("/api/sites/{name}", tags=["Sajtovi"], summary="Jedan sajt")
    def get_site(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return crud.get_site(store.read(), name).to_dict()

    @protected.put("/api/sites/{name}", tags=["Sajtovi"], summary="Zameni sajt")
    def put_site(name: str, body: schemas.Site, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        site = _to(SiteModel, body)
        return store.mutate(lambda root: crud.replace_site(root, name, site)).to_dict()

    @protected.delete("/api/sites/{name}", tags=["Sajtovi"], summary="Obrisi sajt")
    def delete_site(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.remove_site(root, name))
        return {"deleted": name}

    # --- locations ---

    @protected.get("/api/sites/{name}/locations", tags=["Lokacije"], summary="Lokacije sajta")
    def list_locations(name: str, store: ConfigStore = Depends(get_store)) -> list:
        return [loc.to_dict() for loc in crud.get_site(store.read(), name).locations]

    @protected.post("/api/sites/{name}/locations", status_code=201, tags=["Lokacije"], summary="Dodaj lokaciju")
    def create_location(name: str, body: schemas.Location, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        loc = _to(LocationModel, body)
        return store.mutate(lambda root: crud.add_location(root, name, loc)).to_dict()

    @protected.put("/api/sites/{name}/locations", tags=["Lokacije"], summary="Zameni lokaciju")
    def put_location(name: str, body: schemas.Location, path: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        loc = _to(LocationModel, body)
        return store.mutate(lambda root: crud.replace_location(root, name, path, loc)).to_dict()

    @protected.delete("/api/sites/{name}/locations", tags=["Lokacije"], summary="Obrisi lokaciju")
    def delete_location(name: str, path: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.remove_location(root, name, path))
        return {"deleted": path}

    @protected.post("/api/sites/{name}/presets", tags=["Sajtovi"], summary="Zakaci preset na sajt/lokaciju")
    def attach_preset(name: str, body: schemas.AttachBody, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.attach_preset(root, body.preset, name, body.location))
        return {"attached": body.preset, "site": name, "location": body.location}

    @protected.delete("/api/sites/{name}/presets/{preset}", tags=["Sajtovi"], summary="Skini preset sa sajta/lokacije")
    def detach_preset(name: str, preset: str, location: Optional[str] = None,
                      store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.detach_preset(root, preset, name, location))
        return {"detached": preset, "site": name, "location": location}

    # --- presets ---

    @protected.get("/api/presets", tags=["Preseti"], summary="Lista preseta")
    def list_presets(store: ConfigStore = Depends(get_store)) -> list:
        return [{"name": n, **p.to_dict()} for n, p in store.read().presets.items()]

    @protected.post("/api/presets/{name}", status_code=201, tags=["Preseti"], summary="Dodaj preset")
    def create_preset(name: str, body: schemas.Preset, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        preset = _to(PresetModel, body)
        return store.mutate(lambda root: crud.add_preset(root, name, preset)).to_dict()

    @protected.get("/api/presets/{name}", tags=["Preseti"], summary="Jedan preset")
    def get_preset(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return crud.get_preset(store.read(), name).to_dict()

    @protected.put("/api/presets/{name}", tags=["Preseti"], summary="Zameni preset")
    def put_preset(name: str, body: schemas.Preset, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        preset = _to(PresetModel, body)
        return store.mutate(lambda root: crud.replace_preset(root, name, preset)).to_dict()

    @protected.delete("/api/presets/{name}", tags=["Preseti"], summary="Obrisi preset")
    def delete_preset(name: str, force: bool = False, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.remove_preset(root, name, force=force))
        return {"deleted": name}

    @protected.post("/api/presets/{name}/rename", tags=["Preseti"], summary="Preimenuj preset")
    def rename_preset(name: str, body: schemas.RenameBody, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.rename_preset(root, name, body.new_name))
        return {"renamed": {"from": name, "to": body.new_name}}

    @protected.get("/api/presets/{name}/references", tags=["Preseti"], summary="Gde se preset koristi")
    def preset_references(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return {"references": crud.referencing_sites(store.read(), name)}

    # --- ip lists ---

    @protected.get("/api/ip-lists", tags=["IP liste"], summary="Lista IP listi")
    def list_ip_lists(store: ConfigStore = Depends(get_store)) -> list:
        return [{"name": n, **l.to_dict()} for n, l in store.read().ip_lists.items()]

    @protected.post("/api/ip-lists/{name}", status_code=201, tags=["IP liste"], summary="Dodaj IP listu")
    def create_ip_list(name: str, body: schemas.IPList, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        ip_list = _to(IPListModel, body)
        return store.mutate(lambda root: crud.add_ip_list(root, name, ip_list)).to_dict()

    @protected.get("/api/ip-lists/{name}", tags=["IP liste"], summary="Jedna IP lista")
    def get_ip_list(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return crud.get_ip_list(store.read(), name).to_dict()

    @protected.put("/api/ip-lists/{name}", tags=["IP liste"], summary="Zameni IP listu")
    def put_ip_list(name: str, body: schemas.IPList, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        ip_list = _to(IPListModel, body)
        return store.mutate(lambda root: crud.replace_ip_list(root, name, ip_list)).to_dict()

    @protected.delete("/api/ip-lists/{name}", tags=["IP liste"], summary="Obrisi IP listu")
    def delete_ip_list(name: str, force: bool = False, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.remove_ip_list(root, name, force=force))
        return {"deleted": name}

    @protected.post("/api/ip-lists/{name}/rename", tags=["IP liste"], summary="Preimenuj IP listu")
    def rename_ip_list(name: str, body: schemas.RenameBody, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        store.mutate(lambda root: crud.rename_ip_list(root, name, body.new_name))
        return {"renamed": {"from": name, "to": body.new_name}}

    @protected.get("/api/ip-lists/{name}/references", tags=["IP liste"], summary="Koji preseti koriste listu")
    def ip_list_references(name: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return {"references": crud.referencing_presets(store.read(), name)}

    @protected.post("/api/ip-lists/{name}/ips", status_code=201, tags=["IP liste"], summary="Dodaj IP/CIDR u listu")
    def add_ip(name: str, body: schemas.EntryBody, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return store.mutate(lambda root: crud.add_ip(root, name, body.entry)).to_dict()

    @protected.delete("/api/ip-lists/{name}/ips", tags=["IP liste"], summary="Ukloni IP/CIDR iz liste")
    def remove_ip(name: str, entry: str, store: ConfigStore = Depends(get_store)) -> Dict[str, Any]:
        return store.mutate(lambda root: crud.remove_ip(root, name, entry)).to_dict()

    app.include_router(protected)
    return app


app = create_app()
