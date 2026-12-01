"""Pydantic seme za FastAPI (request/response tela).

Ogledaju konfiguracione modele iz `generator.models`; u endpointima se
pretvaraju u dataclass modele preko `Model.from_dict(...)`.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field

__all__ = [
    "Headers", "RateLimit", "API", "Debug", "Timing", "GeoIP", "Logging",
    "Defaults", "ACME", "SecurityHeaders", "Global",
    "IPList", "IPListFacet", "GeoBlockFacet", "GeoAllowFacet", "CaptchaFacet",
    "WordpressRateLimit", "WordpressFacet", "Preset",
    "Listen", "SSL", "Upstream", "WAF", "Location", "Site",
    "RenameBody", "AttachBody", "EntryBody",
]


class Headers(BaseModel):
    add: Dict[str, str] = Field(default_factory=dict)
    remove: List[str] = Field(default_factory=list)
    hide_upstream: bool = True


class RateLimit(BaseModel):
    zone: str = "default"
    rate: str = "10r/s"
    burst: int = 20


class API(BaseModel):
    enabled: bool = True
    port: int = 8000
    token: str = ""


class Debug(BaseModel):
    enabled: bool = False
    verbose: bool = False


class Timing(BaseModel):
    enabled: bool = True
    header: str = "X-Request-Time"


class GeoIP(BaseModel):
    db: str = "/etc/nginx/geoip/GeoLite2-Country.mmdb"


class Logging(BaseModel):
    type: str = "stdout"
    level: str = "warn"
    path: Optional[str] = None
    server: Optional[str] = None
    facility: Optional[str] = None


class Defaults(BaseModel):
    ssl: bool = True
    http2: bool = True
    client_max_body_size: str = "10m"
    rate_limit: RateLimit = Field(default_factory=RateLimit)


class ACME(BaseModel):
    enabled: bool = True
    email: str = ""
    provider: str = "letsencrypt"
    staging: bool = False


class SecurityHeaders(BaseModel):
    hsts: bool = True
    x_frame_options: str = "SAMEORIGIN"
    x_content_type_options: bool = True


class Global(BaseModel):
    enabled: bool = True
    debug: Debug = Field(default_factory=Debug)
    timing: Timing = Field(default_factory=Timing)
    api: API = Field(default_factory=API)
    geoip: GeoIP = Field(default_factory=GeoIP)
    logging: Logging = Field(default_factory=Logging)
    defaults: Defaults = Field(default_factory=Defaults)
    acme: ACME = Field(default_factory=ACME)
    security_headers: SecurityHeaders = Field(default_factory=SecurityHeaders)
    headers: Headers = Field(default_factory=Headers)


class IPList(BaseModel):
    action: str = "deny"
    ips: List[str] = Field(default_factory=list)
    sources: List[str] = Field(default_factory=list)


class IPListFacet(BaseModel):
    list: str = ""
    action: Optional[str] = None


class GeoBlockFacet(BaseModel):
    countries: List[str] = Field(default_factory=list)


class GeoAllowFacet(BaseModel):
    countries: List[str] = Field(default_factory=list)


class CaptchaFacet(BaseModel):
    provider: str = "turnstile"
    action: str = "challenge"


class WordpressRateLimit(BaseModel):
    path: str = "/wp-login.php"
    zone: str = "wp_login"
    rate: str = "5r/s"
    burst: int = 10


class WordpressFacet(BaseModel):
    block_urls: List[str] = Field(default_factory=list)
    block_user_agents: List[str] = Field(default_factory=list)
    rate_limit: Optional[WordpressRateLimit] = None


class Preset(BaseModel):
    """Kompozitni preset; bar jedan facet mora biti prisutan."""

    enabled: bool = True
    headers: Optional[Headers] = None
    ip_list: Optional[IPListFacet] = None
    geoblock: Optional[GeoBlockFacet] = None
    geoallow: Optional[GeoAllowFacet] = None
    captcha: Optional[CaptchaFacet] = None
    wordpress: Optional[WordpressFacet] = None


class Listen(BaseModel):
    http: int = 80
    https: int = 443


class SSL(BaseModel):
    enabled: bool = True
    mode: str = "acme"
    cert: Optional[str] = None
    key: Optional[str] = None
    chain: Optional[str] = None


class Upstream(BaseModel):
    name: str = ""
    servers: List[str] = Field(default_factory=list)


class WAF(BaseModel):
    enabled: bool = True
    mode: str = "block"


class Location(BaseModel):
    path: str = "/"
    match: str = "prefix"
    proxy_pass: Optional[str] = None
    presets: List[str] = Field(default_factory=list)


class Site(BaseModel):
    name: str = ""
    enabled: bool = True
    server_name: List[str] = Field(default_factory=list)
    listen: Listen = Field(default_factory=Listen)
    ssl: SSL = Field(default_factory=SSL)
    upstream: Upstream = Field(default_factory=Upstream)
    presets: List[str] = Field(default_factory=list)
    waf: WAF = Field(default_factory=WAF)
    headers: Optional[Headers] = None
    locations: List[Location] = Field(default_factory=list)


class RenameBody(BaseModel):
    new_name: str


class AttachBody(BaseModel):
    preset: str
    location: Optional[str] = None


class EntryBody(BaseModel):
    entry: str
