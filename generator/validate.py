"""Validacija PicoWAF konfiguracije.

`validate(root)` vraca listu greska (prazna lista = sve OK).
`validate_or_raise(root)` baca `ValidationError` sa svim greskama.

Pored tipova i dozvoljenih vrednosti, proverava i reference
(preset -> ip_lists, site/location -> presets) i nepoznate kljuceve.
"""

from __future__ import annotations

import ipaddress
import re
import typing
from dataclasses import fields

from .models import (
    IPLIST_ACTIONS,
    LOCATION_MATCH,
    LOG_LEVELS,
    LOGGING_TYPES,
    PRESET_FACETS,
    SSL_MODES,
    WAF_MODES,
    Global,
    IPList,
    Location,
    Node,
    Preset,
    Root,
    Site,
)

__all__ = ["ValidationError", "validate", "validate_or_raise"]

_HEADER_NAME_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_RATE_RE = re.compile(r"^\d+(r/s|r/m)$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")


class ValidationError(Exception):
    def __init__(self, errors: typing.List[str]):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


# --- pomocne funkcije ------------------------------------------------------


def _iter_nodes(node: Node, path: str = ""):
    """Rekurzivno obilazi sve cvorove i daje (putanja, cvor)."""
    yield path, node
    for f in fields(node):
        key = f.metadata.get("key", f.name)
        value = getattr(node, f.name)
        child = f"{path}.{key}" if path else key
        if isinstance(value, Node):
            yield from _iter_nodes(value, child)
        elif isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, Node):
                    yield from _iter_nodes(v, f"{child}.{k}")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                if isinstance(v, Node):
                    yield from _iter_nodes(v, f"{child}[{i}]")


def _check_unknown(root: Root, errors: typing.List[str]) -> None:
    for path, node in _iter_nodes(root):
        for key in getattr(node, "unknown_keys", {}):
            where = path or "<root>"
            errors.append(f"{where}: nepoznat kljuc '{key}'")


def _check_headers(headers, path: str, errors: typing.List[str]) -> None:
    if headers is None:
        return
    for name, value in headers.add.items():
        if not _HEADER_NAME_RE.match(name):
            errors.append(f"{path}.add: nevalidan naziv headera '{name}'")
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            errors.append(f"{path}.add['{name}']: vrednost sadrzi zabranjene znake")
    for name in headers.remove:
        if not _HEADER_NAME_RE.match(name):
            errors.append(f"{path}.remove: nevalidan naziv headera '{name}'")


def _check_rate(rate, path: str, errors: typing.List[str]) -> None:
    if rate is None:
        return
    if not _RATE_RE.match(rate.rate):
        errors.append(f"{path}.rate: '{rate.rate}' nije validan (npr. '10r/s' ili '60r/m')")
    if not isinstance(rate.burst, int) or rate.burst < 0:
        errors.append(f"{path}.burst: mora biti ceo broj >= 0")


# --- sekcije ---------------------------------------------------------------


def _validate_global(g: Global, errors: typing.List[str]) -> None:
    if g.logging.type not in LOGGING_TYPES:
        errors.append(
            f"global.logging.type: '{g.logging.type}' nije dozvoljen "
            f"(dozvoljeno: {', '.join(LOGGING_TYPES)})"
        )
    if g.logging.level not in LOG_LEVELS:
        errors.append(
            f"global.logging.level: '{g.logging.level}' nije dozvoljen "
            f"(dozvoljeno: {', '.join(LOG_LEVELS)})"
        )
    if g.logging.type == "file" and not g.logging.path:
        errors.append("global.logging.path: obavezan kada je type=file")
    if g.logging.type == "syslog" and not g.logging.server:
        errors.append("global.logging.server: obavezan kada je type=syslog")

    if not g.geoip.db:
        errors.append("global.geoip.db: putanja do GeoIP baze je obavezna")

    if not g.timing.header or not _HEADER_NAME_RE.match(g.timing.header):
        errors.append(f"global.timing.header: nevalidan naziv headera '{g.timing.header}'")

    if not isinstance(g.api.port, int) or not (1 <= g.api.port <= 65535):
        errors.append(f"global.api.port: '{g.api.port}' nije validan port")
    if g.api.enabled and not g.api.token:
        errors.append("global.api.token: obavezan kada je api.enabled")

    if not g.acme.provider:
        errors.append("global.acme.provider: obavezan")

    _check_headers(g.headers, "global.headers", errors)
    _check_rate(g.defaults.rate_limit, "global.defaults.rate_limit", errors)


def _validate_ip_lists(lists: typing.Dict[str, IPList], errors: typing.List[str]) -> None:
    for name, lst in lists.items():
        path = f"ip_lists.{name}"
        if lst.action not in IPLIST_ACTIONS:
            errors.append(
                f"{path}.action: '{lst.action}' nije dozvoljen "
                f"(dozvoljeno: {', '.join(IPLIST_ACTIONS)})"
            )
        if not lst.ips and not lst.sources:
            errors.append(f"{path}: mora imati bar jedan IP ili source")
        for entry in lst.ips:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError:
                errors.append(f"{path}.ips: '{entry}' nije validan IP/CIDR")
        for src in lst.sources:
            if not isinstance(src, str) or not src.startswith(("http://", "https://")):
                errors.append(f"{path}.sources: '{src}' nije validan URL")


def _validate_presets(
    presets: typing.Dict[str, Preset],
    ip_lists: typing.Dict[str, IPList],
    errors: typing.List[str],
) -> None:
    for name, preset in presets.items():
        path = f"presets.{name}"
        if not preset.facets():
            errors.append(
                f"{path}: preset mora imati bar jedan facet "
                f"({', '.join(PRESET_FACETS)})"
            )
        _check_headers(preset.headers, f"{path}.headers", errors)

        if preset.ip_list is not None:
            target = preset.ip_list.list_name
            if not target:
                errors.append(f"{path}.ip_list.list: ime liste je obavezno")
            elif target not in ip_lists:
                errors.append(f"{path}.ip_list.list: lista '{target}' ne postoji u ip_lists")
            if preset.ip_list.action is not None and preset.ip_list.action not in IPLIST_ACTIONS:
                errors.append(
                    f"{path}.ip_list.action: '{preset.ip_list.action}' nije dozvoljen"
                )

        for facet in ("geoblock", "geoallow"):
            obj = getattr(preset, facet)
            if obj is None:
                continue
            if not obj.countries:
                errors.append(f"{path}.{facet}.countries: bar jedna drzava je obavezna")
            for cc in obj.countries:
                if not _COUNTRY_RE.match(cc):
                    errors.append(f"{path}.{facet}.countries: '{cc}' nije ISO kod (npr. 'RS')")

        if preset.captcha is not None:
            if not preset.captcha.provider:
                errors.append(f"{path}.captcha.provider: obavezan")

        if preset.wordpress is not None:
            _check_rate(preset.wordpress.rate_limit, f"{path}.wordpress.rate_limit", errors)


def _validate_ssl(ssl, path: str, acme, errors: typing.List[str]) -> None:
    if ssl.mode not in SSL_MODES:
        errors.append(
            f"{path}.mode: '{ssl.mode}' nije dozvoljen (dozvoljeno: {', '.join(SSL_MODES)})"
        )
        return
    if ssl.mode == "custom":
        if not ssl.cert:
            errors.append(f"{path}.cert: obavezan kada je mode=custom")
        if not ssl.key:
            errors.append(f"{path}.key: obavezan kada je mode=custom")
    if ssl.mode == "acme" and not acme.email:
        errors.append(f"{path}.mode=acme: global.acme.email mora biti postavljen")


def _validate_sites(
    sites: typing.List[Site],
    presets: typing.Dict[str, Preset],
    acme,
    errors: typing.List[str],
) -> None:
    seen_names: set = set()
    for idx, site in enumerate(sites):
        path = f"sites[{idx}]"
        if not site.name:
            errors.append(f"{path}.name: obavezan")
        elif site.name in seen_names:
            errors.append(f"{path}.name: duplikat '{site.name}'")
        else:
            seen_names.add(site.name)
        path = f"sites[{idx}]({site.name or '?'})"

        if not site.server_name:
            errors.append(f"{path}.server_name: bar jedno ime je obavezno")

        for label, port in (("http", site.listen.http), ("https", site.listen.https)):
            if not isinstance(port, int) or not (1 <= port <= 65535):
                errors.append(f"{path}.listen.{label}: '{port}' nije validan port")

        _validate_ssl(site.ssl, f"{path}.ssl", acme, errors)

        if site.waf.mode not in WAF_MODES:
            errors.append(
                f"{path}.waf.mode: '{site.waf.mode}' nije dozvoljen "
                f"(dozvoljeno: {', '.join(WAF_MODES)})"
            )

        if site.ssl.enabled and site.ssl.mode != "off":
            if not site.upstream.name:
                errors.append(f"{path}.upstream.name: obavezan")
            if not site.upstream.servers:
                errors.append(f"{path}.upstream.servers: bar jedan server je obavezan")

        for ref in site.presets:
            if ref not in presets:
                errors.append(f"{path}.presets: preset '{ref}' ne postoji")

        _check_headers(site.headers, f"{path}.headers", errors)

        seen_paths: set = set()
        for j, loc in enumerate(site.locations):
            lpath = f"{path}.locations[{j}]"
            if not loc.path:
                errors.append(f"{lpath}.path: obavezan")
            elif loc.path in seen_paths:
                errors.append(f"{lpath}.path: duplikat '{loc.path}'")
            else:
                seen_paths.add(loc.path)
            if loc.match not in LOCATION_MATCH:
                errors.append(
                    f"{lpath}.match: '{loc.match}' nije dozvoljen "
                    f"(dozvoljeno: {', '.join(LOCATION_MATCH)})"
                )
            for ref in loc.presets:
                if ref not in presets:
                    errors.append(f"{lpath}.presets: preset '{ref}' ne postoji")


# --- ulaz ------------------------------------------------------------------


def validate(root: Root) -> typing.List[str]:
    errors: typing.List[str] = []

    if not isinstance(root.version, int) or root.version < 1:
        errors.append("version: mora biti ceo broj >= 1")

    _validate_global(root.global_, errors)
    _validate_ip_lists(root.ip_lists, errors)
    _validate_presets(root.presets, root.ip_lists, errors)
    _validate_sites(root.sites, root.presets, root.global_.acme, errors)

    _check_unknown(root, errors)
    return errors


def validate_or_raise(root: Root) -> None:
    errors = validate(root)
    if errors:
        raise ValidationError(errors)
