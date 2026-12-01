"""CRUD operacije nad PicoWAF konfiguracijom (u memoriji).

Sve funkcije rade nad `Root` objektom i menjaju ga na mestu. Svaka izmena je
transakciona: ako unese novu validacionu gresku, promena se ponistava i baca
`CrudError`. Postojece greske u konfiguraciji ne blokiraju izmene (poredi se
razlika pre/posle).

Primer:
    from generator import store, crud
    cfg = crud.Config("config.json")
    crud.add_ip(cfg.root, "office", "203.0.113.5")
    crud.attach_preset(cfg.root, "login_protection", "example")
    cfg.save()
"""

from __future__ import annotations

import copy
from dataclasses import fields
from pathlib import Path
from typing import Dict, List, Optional, Union

from .models import Global, IPList, Location, Node, Preset, Root, Site
from .store import DEFAULT_PATH, load, save
from .validate import validate

__all__ = [
    "CrudError",
    "Config",
    # global
    "get_global",
    "replace_global",
    "update_global",
    # sites
    "list_sites",
    "get_site",
    "add_site",
    "update_site",
    "replace_site",
    "remove_site",
    # locations
    "get_location",
    "add_location",
    "update_location",
    "replace_location",
    "remove_location",
    # presets
    "list_presets",
    "get_preset",
    "add_preset",
    "update_preset",
    "replace_preset",
    "remove_preset",
    "rename_preset",
    # ip lists
    "list_ip_lists",
    "get_ip_list",
    "add_ip_list",
    "update_ip_list",
    "replace_ip_list",
    "remove_ip_list",
    "rename_ip_list",
    "add_ip",
    "remove_ip",
    # references
    "attach_preset",
    "detach_preset",
    "referencing_sites",
    "referencing_presets",
]


class CrudError(Exception):
    """Greska pri CRUD operaciji (nije nadjeno, duplikat, referenca...)."""


# --- transakcioni helper ---------------------------------------------------


def _restore(root: Root, snapshot: Root) -> None:
    root.__dict__.clear()
    root.__dict__.update(snapshot.__dict__)


def _apply(root: Root, mutate) -> None:
    """Izvrsi `mutate()` i ponisti je ako unese novu validacionu gresku."""
    before = set(validate(root))
    snapshot = copy.deepcopy(root)
    mutate()
    new_errors = set(validate(root)) - before
    if new_errors:
        _restore(root, snapshot)
        raise CrudError("\n".join(sorted(new_errors)))


def _set_fields(obj: Node, changes: Dict[str, object]) -> None:
    valid = {f.name for f in fields(obj)}
    for key, value in changes.items():
        if key not in valid:
            raise CrudError(f"{type(obj).__name__}: nepoznato polje '{key}'")
        setattr(obj, key, value)


def _full_changes(obj: Node) -> Dict[str, object]:
    return {f.name: getattr(obj, f.name) for f in fields(obj)}


# --- global ----------------------------------------------------------------


def get_global(root: Root) -> Global:
    return root.global_


def replace_global(root: Root, global_: Global) -> Global:
    _apply(root, lambda: setattr(root, "global_", global_))
    return global_


def update_global(root: Root, **changes: object) -> Global:
    _apply(root, lambda: _set_fields(root.global_, changes))
    return root.global_


# --- sites -----------------------------------------------------------------


def list_sites(root: Root) -> List[str]:
    return [s.name for s in root.sites]


def get_site(root: Root, name: str) -> Site:
    for site in root.sites:
        if site.name == name:
            return site
    raise CrudError(f"site '{name}' ne postoji")


def add_site(root: Root, site: Site, *, overwrite: bool = False) -> Site:
    if not site.name:
        raise CrudError("site.name: obavezan")
    existing = next((s for s in root.sites if s.name == site.name), None)
    if existing is not None and not overwrite:
        raise CrudError(f"site '{site.name}' vec postoji")

    def mutate() -> None:
        if existing is not None:
            root.sites[root.sites.index(existing)] = site
        else:
            root.sites.append(site)

    _apply(root, mutate)
    return site


def update_site(root: Root, name: str, **changes: object) -> Site:
    site = get_site(root, name)
    _apply(root, lambda: _set_fields(site, changes))
    return site


def replace_site(root: Root, name: str, site: Site) -> Site:
    existing = get_site(root, name)
    _apply(root, lambda: _set_fields(existing, _full_changes(site)))
    return existing


def remove_site(root: Root, name: str) -> Site:
    site = get_site(root, name)
    _apply(root, lambda: root.sites.remove(site))
    return site


# --- locations -------------------------------------------------------------


def get_location(root: Root, site_name: str, path: str) -> Location:
    site = get_site(root, site_name)
    for loc in site.locations:
        if loc.path == path:
            return loc
    raise CrudError(f"location '{path}' ne postoji na site-u '{site_name}'")


def add_location(root: Root, site_name: str, location: Location, *, overwrite: bool = False) -> Location:
    site = get_site(root, site_name)
    existing = next((l for l in site.locations if l.path == location.path), None)
    if existing is not None and not overwrite:
        raise CrudError(f"location '{location.path}' vec postoji na site-u '{site_name}'")

    def mutate() -> None:
        if existing is not None:
            site.locations[site.locations.index(existing)] = location
        else:
            site.locations.append(location)

    _apply(root, mutate)
    return location


def update_location(root: Root, site_name: str, path: str, **changes: object) -> Location:
    loc = get_location(root, site_name, path)
    _apply(root, lambda: _set_fields(loc, changes))
    return loc


def replace_location(root: Root, site_name: str, path: str, location: Location) -> Location:
    loc = get_location(root, site_name, path)
    _apply(root, lambda: _set_fields(loc, _full_changes(location)))
    return loc


def remove_location(root: Root, site_name: str, path: str) -> Location:
    loc = get_location(root, site_name, path)
    _apply(root, lambda: get_site(root, site_name).locations.remove(loc))
    return loc


# --- presets ---------------------------------------------------------------


def list_presets(root: Root) -> List[str]:
    return list(root.presets)


def get_preset(root: Root, name: str) -> Preset:
    try:
        return root.presets[name]
    except KeyError:
        raise CrudError(f"preset '{name}' ne postoji") from None


def add_preset(root: Root, name: str, preset: Preset, *, overwrite: bool = False) -> Preset:
    if not name:
        raise CrudError("ime preseta je obavezno")
    if name in root.presets and not overwrite:
        raise CrudError(f"preset '{name}' vec postoji")
    _apply(root, lambda: root.presets.__setitem__(name, preset))
    return preset


def update_preset(root: Root, name: str, **changes: object) -> Preset:
    preset = get_preset(root, name)
    _apply(root, lambda: _set_fields(preset, changes))
    return preset


def replace_preset(root: Root, name: str, preset: Preset) -> Preset:
    get_preset(root, name)  # mora postojati
    _apply(root, lambda: root.presets.__setitem__(name, preset))
    return preset


def rename_preset(root: Root, old: str, new: str) -> Preset:
    preset = get_preset(root, old)
    if new in root.presets:
        raise CrudError(f"preset '{new}' vec postoji")

    def mutate() -> None:
        root.presets[new] = root.presets.pop(old)
        for site in root.sites:
            site.presets = [new if r == old else r for r in site.presets]
            for loc in site.locations:
                loc.presets = [new if r == old else r for r in loc.presets]

    _apply(root, mutate)
    return preset


def remove_preset(root: Root, name: str, *, force: bool = False) -> Preset:
    preset = get_preset(root, name)
    refs = referencing_sites(root, name)
    if refs and not force:
        raise CrudError(f"preset '{name}' se koristi na: {', '.join(refs)} (koristi force=True)")

    def mutate() -> None:
        del root.presets[name]
        if force:
            for site in root.sites:
                site.presets = [r for r in site.presets if r != name]
                for loc in site.locations:
                    loc.presets = [r for r in loc.presets if r != name]

    _apply(root, mutate)
    return preset


# --- ip lists --------------------------------------------------------------


def list_ip_lists(root: Root) -> List[str]:
    return list(root.ip_lists)


def get_ip_list(root: Root, name: str) -> IPList:
    try:
        return root.ip_lists[name]
    except KeyError:
        raise CrudError(f"ip lista '{name}' ne postoji") from None


def add_ip_list(root: Root, name: str, ip_list: IPList, *, overwrite: bool = False) -> IPList:
    if not name:
        raise CrudError("ime ip liste je obavezno")
    if name in root.ip_lists and not overwrite:
        raise CrudError(f"ip lista '{name}' vec postoji")
    _apply(root, lambda: root.ip_lists.__setitem__(name, ip_list))
    return ip_list


def update_ip_list(root: Root, name: str, **changes: object) -> IPList:
    ip_list = get_ip_list(root, name)
    _apply(root, lambda: _set_fields(ip_list, changes))
    return ip_list


def replace_ip_list(root: Root, name: str, ip_list: IPList) -> IPList:
    get_ip_list(root, name)  # mora postojati
    _apply(root, lambda: root.ip_lists.__setitem__(name, ip_list))
    return ip_list


def rename_ip_list(root: Root, old: str, new: str) -> IPList:
    ip_list = get_ip_list(root, old)
    if new in root.ip_lists:
        raise CrudError(f"ip lista '{new}' vec postoji")

    def mutate() -> None:
        root.ip_lists[new] = root.ip_lists.pop(old)
        for preset in root.presets.values():
            if preset.ip_list is not None and preset.ip_list.list_name == old:
                preset.ip_list.list_name = new

    _apply(root, mutate)
    return ip_list


def remove_ip_list(root: Root, name: str, *, force: bool = False) -> IPList:
    ip_list = get_ip_list(root, name)
    refs = referencing_presets(root, name)
    if refs and not force:
        raise CrudError(
            f"ip listu '{name}' koriste preseti: {', '.join(refs)} (koristi force=True)"
        )

    def mutate() -> None:
        del root.ip_lists[name]
        if force:
            for preset in root.presets.values():
                if preset.ip_list is not None and preset.ip_list.list_name == name:
                    preset.ip_list = None

    _apply(root, mutate)
    return ip_list


def add_ip(root: Root, list_name: str, entry: str) -> IPList:
    ip_list = get_ip_list(root, list_name)
    if entry in ip_list.ips:
        raise CrudError(f"'{entry}' je vec u listi '{list_name}'")
    _apply(root, lambda: ip_list.ips.append(entry))
    return ip_list


def remove_ip(root: Root, list_name: str, entry: str) -> IPList:
    ip_list = get_ip_list(root, list_name)
    if entry not in ip_list.ips:
        raise CrudError(f"'{entry}' nije u listi '{list_name}'")
    _apply(root, lambda: ip_list.ips.remove(entry))
    return ip_list


# --- reference -------------------------------------------------------------


def referencing_sites(root: Root, preset_name: str) -> List[str]:
    """Svi site/location koji referenciraju dati preset, kao 'site' ili 'site:path'."""
    refs: List[str] = []
    for site in root.sites:
        if preset_name in site.presets:
            refs.append(site.name)
        for loc in site.locations:
            if preset_name in loc.presets:
                refs.append(f"{site.name}:{loc.path}")
    return refs


def referencing_presets(root: Root, ip_list_name: str) -> List[str]:
    """Svi preseti koji referenciraju datu ip listu."""
    return [
        name
        for name, preset in root.presets.items()
        if preset.ip_list is not None and preset.ip_list.list_name == ip_list_name
    ]


def _preset_refs(root: Root, site_name: str, location_path: Optional[str]) -> List[str]:
    if location_path is None:
        return get_site(root, site_name).presets
    return get_location(root, site_name, location_path).presets


def attach_preset(root: Root, preset_name: str, site_name: str, location_path: Optional[str] = None) -> None:
    get_preset(root, preset_name)  # mora postojati
    refs = _preset_refs(root, site_name, location_path)
    if preset_name in refs:
        raise CrudError(f"preset '{preset_name}' je vec zakacen")
    _apply(root, lambda: refs.append(preset_name))


def detach_preset(root: Root, preset_name: str, site_name: str, location_path: Optional[str] = None) -> None:
    refs = _preset_refs(root, site_name, location_path)
    if preset_name not in refs:
        raise CrudError(f"preset '{preset_name}' nije zakacen")
    _apply(root, lambda: refs.remove(preset_name))


# --- fasada ----------------------------------------------------------------


class Config:
    """Tanka fasada: drzi `root` + `path` i cuva izmene na `save()`."""

    def __init__(self, path: Union[str, Path] = DEFAULT_PATH):
        self.path = Path(path)
        self.root = load(self.path)

    def save(self) -> "Config":
        save(self.root, self.path)
        return self

    def reload(self) -> "Config":
        self.root = load(self.path)
        return self
