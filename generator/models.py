"""Hijerarhija PicoWAF konfiguracije kao dataclasses.

Svaki cvor nasledjuje `Node`, koji obezbedjuje genericku serijalizaciju
(`to_dict`) i deserijalizaciju (`from_dict`) na osnovu type hints.
Redosled polja u dataclass-i odredjuje redosled kljuceva u JSON-u.

Ako ime polja ne odgovara JSON kljucu, koristi se metadata `{"key": "..."}`.
"""

from __future__ import annotations

import types
import typing
from dataclasses import dataclass, field, fields

__all__ = [
    "Node",
    "Root",
    "Global",
    "Debug",
    "Timing",
    "API",
    "GeoIP",
    "Logging",
    "RateLimit",
    "Defaults",
    "ACME",
    "SecurityHeaders",
    "Headers",
    "IPList",
    "IPListFacet",
    "GeoBlockFacet",
    "GeoAllowFacet",
    "CaptchaFacet",
    "WordpressRateLimit",
    "WordpressFacet",
    "Preset",
    "SSL",
    "Upstream",
    "WAF",
    "Listen",
    "Location",
    "Site",
    "default_root",
]

# --- vrednosti definisane na jednom mestu (koristi i validate.py) ---------

LOGGING_TYPES = ("stdout", "file", "syslog")
LOG_LEVELS = ("debug", "info", "notice", "warn", "error", "crit")
SSL_MODES = ("acme", "custom", "off")
WAF_MODES = ("block", "monitor")
IPLIST_ACTIONS = ("allow", "deny")
LOCATION_MATCH = ("prefix", "exact", "regex")
PRESET_FACETS = ("headers", "ip_list", "geoblock", "geoallow", "captcha", "wordpress")


# --- genericka serijalizacija ---------------------------------------------


def _serialize(value: typing.Any) -> typing.Any:
    if isinstance(value, Node):
        return value.to_dict()
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize(v) for v in value]
    return value


def _is_union(tp: typing.Any) -> bool:
    origin = typing.get_origin(tp)
    return origin is typing.Union or origin is types.UnionType


def _deserialize(tp: typing.Any, value: typing.Any) -> typing.Any:
    if _is_union(tp):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if value is None or not args:
            return None
        return _deserialize(args[0], value)

    origin = typing.get_origin(tp)
    if origin in (list, typing.List):
        item_tp = (typing.get_args(tp) or (typing.Any,))[0]
        return [_deserialize(item_tp, v) for v in value]
    if origin in (dict, typing.Dict):
        args = typing.get_args(tp)
        value_tp = args[1] if len(args) == 2 else typing.Any
        return {k: _deserialize(value_tp, v) for k, v in value.items()}
    if isinstance(tp, type) and issubclass(tp, Node):
        return tp.from_dict(value)
    return value


class Node:
    """Osnova za sve cvorove hijerarhije."""

    # Nepoznati JSON kljucevi (postavlja ih from_dict); validacija ih prijavljuje.
    unknown_keys: dict = {}

    def to_dict(self) -> dict:
        out: dict = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if value is None:
                # Odsutni opcioni cvorovi se izostavljaju (cistiji JSON).
                continue
            key = f.metadata.get("key", f.name)
            out[key] = _serialize(value)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Node":
        if not isinstance(data, dict):
            raise TypeError(f"{cls.__name__}: ocekivan objekat, dobijeno {type(data).__name__}")
        hints = typing.get_type_hints(cls)
        by_key = {f.metadata.get("key", f.name): f for f in fields(cls)}
        kwargs: dict = {}
        unknown: dict = {}
        for key, value in data.items():
            f = by_key.get(key)
            if f is None:
                # Nepoznat kljuc: cuvamo ga da validacija moze da ga prijavi.
                unknown[key] = value
                continue
            kwargs[f.name] = _deserialize(hints[f.name], value)
        obj = cls(**kwargs)
        obj.unknown_keys = unknown
        return obj


# --- global sekcija --------------------------------------------------------


@dataclass
class Debug(Node):
    enabled: bool = False
    verbose: bool = False


@dataclass
class Timing(Node):
    enabled: bool = True
    header: str = "X-Request-Time"


@dataclass
class API(Node):
    enabled: bool = True
    port: int = 8000
    token: str = ""


@dataclass
class GeoIP(Node):
    db: str = "/etc/nginx/geoip/GeoLite2-Country.mmdb"


@dataclass
class Logging(Node):
    type: str = "stdout"
    level: str = "warn"
    path: typing.Optional[str] = None
    server: typing.Optional[str] = None
    facility: typing.Optional[str] = None


@dataclass
class RateLimit(Node):
    zone: str = "default"
    rate: str = "10r/s"
    burst: int = 20


@dataclass
class Defaults(Node):
    ssl: bool = True
    http2: bool = True
    client_max_body_size: str = "10m"
    rate_limit: RateLimit = field(default_factory=RateLimit)


@dataclass
class ACME(Node):
    enabled: bool = True
    email: str = ""
    provider: str = "letsencrypt"
    staging: bool = False


@dataclass
class SecurityHeaders(Node):
    hsts: bool = True
    x_frame_options: str = "SAMEORIGIN"
    x_content_type_options: bool = True


@dataclass
class Headers(Node):
    add: typing.Dict[str, str] = field(default_factory=dict)
    remove: typing.List[str] = field(default_factory=list)
    hide_upstream: bool = True


@dataclass
class Global(Node):
    enabled: bool = True
    debug: Debug = field(default_factory=Debug)
    timing: Timing = field(default_factory=Timing)
    api: API = field(default_factory=API)
    geoip: GeoIP = field(default_factory=GeoIP)
    logging: Logging = field(default_factory=Logging)
    defaults: Defaults = field(default_factory=Defaults)
    acme: ACME = field(default_factory=ACME)
    security_headers: SecurityHeaders = field(default_factory=SecurityHeaders)
    headers: Headers = field(default_factory=Headers)


# --- ip liste --------------------------------------------------------------


@dataclass
class IPList(Node):
    action: str = "deny"
    ips: typing.List[str] = field(default_factory=list)
    sources: typing.List[str] = field(default_factory=list)


# --- preseti (kompozitni: jedan preset = vise facet-a) ---------------------


@dataclass
class IPListFacet(Node):
    list_name: str = field(default="", metadata={"key": "list"})
    action: typing.Optional[str] = None


@dataclass
class GeoBlockFacet(Node):
    countries: typing.List[str] = field(default_factory=list)


@dataclass
class GeoAllowFacet(Node):
    countries: typing.List[str] = field(default_factory=list)


@dataclass
class CaptchaFacet(Node):
    provider: str = "turnstile"
    action: str = "challenge"


@dataclass
class WordpressRateLimit(Node):
    path: str = "/wp-login.php"
    zone: str = "wp_login"
    rate: str = "5r/s"
    burst: int = 10


@dataclass
class WordpressFacet(Node):
    block_urls: typing.List[str] = field(default_factory=list)
    block_user_agents: typing.List[str] = field(default_factory=list)
    rate_limit: typing.Optional[WordpressRateLimit] = None


@dataclass
class Preset(Node):
    enabled: bool = True
    headers: typing.Optional[Headers] = None
    ip_list: typing.Optional[IPListFacet] = None
    geoblock: typing.Optional[GeoBlockFacet] = None
    geoallow: typing.Optional[GeoAllowFacet] = None
    captcha: typing.Optional[CaptchaFacet] = None
    wordpress: typing.Optional[WordpressFacet] = None

    def facets(self) -> typing.List[str]:
        """Imena prisutnih facet-a (bez `enabled`)."""
        return [name for name in PRESET_FACETS if getattr(self, name) is not None]


# --- site sekcija ----------------------------------------------------------


@dataclass
class SSL(Node):
    enabled: bool = True
    mode: str = "acme"
    cert: typing.Optional[str] = None
    key: typing.Optional[str] = None
    chain: typing.Optional[str] = None


@dataclass
class Upstream(Node):
    name: str = ""
    servers: typing.List[str] = field(default_factory=list)


@dataclass
class WAF(Node):
    enabled: bool = True
    mode: str = "block"


@dataclass
class Listen(Node):
    http: int = 80
    https: int = 443


@dataclass
class Location(Node):
    path: str = "/"
    match: str = "prefix"
    proxy_pass: typing.Optional[str] = None
    presets: typing.List[str] = field(default_factory=list)


@dataclass
class Site(Node):
    name: str = ""
    enabled: bool = True
    server_name: typing.List[str] = field(default_factory=list)
    listen: Listen = field(default_factory=Listen)
    ssl: SSL = field(default_factory=SSL)
    upstream: Upstream = field(default_factory=Upstream)
    presets: typing.List[str] = field(default_factory=list)
    waf: WAF = field(default_factory=WAF)
    headers: typing.Optional[Headers] = None
    locations: typing.List[Location] = field(default_factory=list)


# --- root ------------------------------------------------------------------


@dataclass
class Root(Node):
    version: int = 1
    global_: Global = field(default_factory=Global, metadata={"key": "global"})
    ip_lists: typing.Dict[str, IPList] = field(default_factory=dict)
    presets: typing.Dict[str, Preset] = field(default_factory=dict)
    sites: typing.List[Site] = field(default_factory=list)


def default_root() -> Root:
    """Prazna, validna konfiguracija (samo global default-i)."""
    return Root()
