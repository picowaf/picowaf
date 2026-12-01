"""Render sloj (za sada: HTML vizualizacija konfiguracije).

`render_html(root)` vraca samostalan (self-contained) HTML string:
JSON je ugradjen u stranicu, pa fajl radi i bez servera (file://),
a sav CSS/JS je inline — nema spoljnih zavisnosti.

Token iz `global.api.token` se pri ugradnji rediguje u `***`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from ..models import Root
from ..store import DEFAULT_PATH, load

__all__ = ["render_html", "render_file"]

_PLACEHOLDER = "/*__PICOWAF_CONFIG__*/null"


def _embed(root: Root) -> str:
    data = root.to_dict()
    api = data.get("global", {}).get("api")
    if isinstance(api, dict) and api.get("token"):
        api["token"] = "***"
    text = json.dumps(data, ensure_ascii=False)
    # Ne dozvoli da se JSON string zatvori preko </script>.
    return text.replace("</", "<\\/")


def render_html(root: Root) -> str:
    """Vrati kompletan HTML dokument kao string."""
    return _TEMPLATE.replace(_PLACEHOLDER, _embed(root))


def render_file(
    config_path: Union[str, Path] = DEFAULT_PATH,
    out_path: Union[str, Path] = "www/index.html",
) -> Path:
    """Ucitaj konfiguraciju i upisi HTML na `out_path`."""
    root = load(config_path)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(root), encoding="utf-8")
    return out


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="sr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PicoWAF &middot; konfiguracija</title>
<style>
  :root {
    --bg: #0f1115; --panel: #171a21; --panel2: #1e222b; --line: #2a2f3a;
    --fg: #e6e9ef; --muted: #8b93a7; --accent: #4f9cf9; --green: #3fb950;
    --red: #f85149; --yellow: #d29922; --purple: #bc8cff;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--fg);
    font: 14px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  a { color: var(--accent); text-decoration: none; }
  header { padding: 22px 26px; border-bottom: 1px solid var(--line);
    display: flex; flex-wrap: wrap; gap: 14px; align-items: baseline; }
  header h1 { margin: 0; font-size: 20px; letter-spacing: .3px; }
  header .ver { color: var(--muted); font-size: 13px; }
  .stats { margin-left: auto; display: flex; gap: 8px; flex-wrap: wrap; }
  nav { position: sticky; top: 0; z-index: 5; background: rgba(15,17,21,.92);
    backdrop-filter: blur(6px); border-bottom: 1px solid var(--line);
    padding: 10px 26px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }
  nav a { color: var(--muted); font-size: 13px; }
  nav a:hover { color: var(--fg); }
  nav input { margin-left: auto; background: var(--panel); color: var(--fg);
    border: 1px solid var(--line); border-radius: 8px; padding: 7px 11px; width: 240px; }
  main { padding: 22px 26px 60px; max-width: 1200px; }
  section { margin-bottom: 34px; }
  h2 { font-size: 15px; text-transform: uppercase; letter-spacing: 1.2px;
    color: var(--muted); margin: 0 0 14px; }
  .grid { display: grid; gap: 14px; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); }
  .card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
    padding: 14px 16px; }
  .card h3 { margin: 0 0 10px; font-size: 15px; display: flex; align-items: center; gap: 8px; }
  .card h3 .id { color: var(--muted); font-weight: 400; font-size: 12px; }
  .kv { display: flex; justify-content: space-between; gap: 12px; padding: 3px 0;
    border-bottom: 1px dashed rgba(255,255,255,.05); }
  .kv:last-child { border-bottom: 0; }
  .kv .k { color: var(--muted); }
  .kv .v { text-align: right; word-break: break-word; }
  .chip { display: inline-block; background: var(--panel2); border: 1px solid var(--line);
    border-radius: 999px; padding: 2px 9px; margin: 2px 3px 2px 0; font-size: 12px; }
  .chip.ref { border-color: var(--accent); color: var(--accent); }
  .badge { display: inline-block; border-radius: 6px; padding: 1px 7px; font-size: 11px;
    font-weight: 600; letter-spacing: .4px; }
  .badge.on { background: rgba(63,185,80,.16); color: var(--green); }
  .badge.off { background: rgba(248,81,73,.14); color: var(--red); }
  .badge.facet { background: rgba(188,140,255,.15); color: var(--purple); }
  .badge.allow { background: rgba(63,185,80,.16); color: var(--green); }
  .badge.deny { background: rgba(248,81,73,.14); color: var(--red); }
  .badge.mode { background: rgba(79,156,249,.15); color: var(--accent); }
  details { margin-top: 8px; }
  summary { cursor: pointer; color: var(--muted); font-size: 13px; }
  summary:hover { color: var(--fg); }
  pre { background: var(--panel2); border: 1px solid var(--line); border-radius: 8px;
    padding: 10px 12px; overflow: auto; font-size: 12px; margin: 8px 0 0; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 13px; }
  th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); }
  th { color: var(--muted); font-weight: 500; }
  .empty { color: var(--muted); font-style: italic; }
  .flash { animation: flash 1.4s ease-out; }
  @keyframes flash { 0% { background: rgba(79,156,249,.28); } 100% { background: transparent; } }
  .hidden { display: none !important; }
  footer { color: var(--muted); font-size: 12px; padding: 0 26px 40px; }
</style>
</head>
<body>
<header>
  <h1>PicoWAF</h1>
  <span class="ver">konfiguracija &middot; verzija <span id="ver"></span></span>
  <div class="stats" id="stats"></div>
</header>
<nav>
  <a href="#global">Global</a>
  <a href="#ip-lists">IP liste</a>
  <a href="#presets">Preseti</a>
  <a href="#sites">Sajtovi</a>
  <input id="search" type="search" placeholder="pretraga (ime, IP, domen...)">
</nav>
<main>
  <section id="global"><h2>Global</h2><div class="grid" id="global-grid"></div></section>
  <section id="ip-lists"><h2>IP liste</h2><div class="grid" id="iplists-grid"></div></section>
  <section id="presets"><h2>Preseti</h2><div class="grid" id="presets-grid"></div></section>
  <section id="sites"><h2>Sajtovi</h2><div id="sites-list"></div></section>
</main>
<footer>Generisano iz config.json &middot; PicoWAF</footer>

<script type="application/json" id="cfg">/*__PICOWAF_CONFIG__*/null</script>
<script>
const CFG = JSON.parse(document.getElementById('cfg').textContent);
const G = CFG.global || {};
const SITES = CFG.sites || [];
const PRESETS = CFG.presets || {};
const IPLISTS = CFG.ip_lists || {};
const FACETS = ['headers','ip_list','geoblock','geoallow','captcha','wordpress'];

const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const bool = b => `<span class="badge ${b?'on':'off'}">${b?'on':'off'}</span>`;
const chips = (arr, cls) => (arr||[]).map(x => `<span class="chip ${cls||''}">${esc(x)}</span>`).join('') || '<span class="empty">nema</span>';
const kv = (k, v) => `<div class="kv"><span class="k">${esc(k)}</span><span class="v">${v}</span></div>`;

// reference mape
const presetUsedBy = {}, ipListUsedBy = {};
const push = (m,k,v) => { (m[k] = m[k] || []).push(v); };
SITES.forEach(s => {
  (s.presets||[]).forEach(p => push(presetUsedBy, p, s.name));
  (s.locations||[]).forEach(l => (l.presets||[]).forEach(p => push(presetUsedBy, p, `${s.name}:${l.path}`)));
});
Object.entries(PRESETS).forEach(([n,p]) => { if (p.ip_list && p.ip_list.list) push(ipListUsedBy, p.ip_list.list, n); });

const presetChip = name => presetUsedBy[name] || PRESETS[name]
  ? `<a class="chip ref" href="#preset-${esc(name)}" onclick="flash('preset-${esc(name)}')">${esc(name)}</a>`
  : `<span class="chip">${esc(name)}</span>`;

function flash(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
  el.scrollIntoView({behavior:'smooth', block:'center'});
}

// --- global ---
function renderGlobal() {
  const cards = [];
  const api = G.api || {};
  cards.push(card('API', `port ${api.port||'-'}`, [
    kv('enabled', bool(api.enabled)),
    kv('port', esc(api.port ?? '-')),
    kv('token', `<span class="chip">${esc(api.token || '(nije postavljen)')}</span>`),
  ]));
  const dbg = G.debug || {};
  cards.push(card('Debug', '', [kv('enabled', bool(dbg.enabled)), kv('verbose', bool(dbg.verbose))]));
  const tm = G.timing || {};
  cards.push(card('Timing', '', [kv('enabled', bool(tm.enabled)), kv('header', esc(tm.header||'-'))]));
  cards.push(card('GeoIP', '', [kv('db', esc((G.geoip||{}).db||'-'))]));
  const lg = G.logging || {};
  cards.push(card('Logging', lg.type||'', [
    kv('type', `<span class="badge mode">${esc(lg.type||'-')}</span>`),
    kv('level', esc(lg.level||'-')),
    lg.path ? kv('path', esc(lg.path)) : '',
    lg.server ? kv('server', esc(lg.server)) : '',
  ].join('')));
  const d = G.defaults || {};
  cards.push(card('Defaults', '', [
    kv('ssl', bool(d.ssl)), kv('http2', bool(d.http2)),
    kv('client_max_body_size', esc(d.client_max_body_size||'-')),
    d.rate_limit ? kv('rate_limit', `${esc(d.rate_limit.rate)} / burst ${esc(d.rate_limit.burst)}`) : '',
  ].join('')));
  const a = G.acme || {};
  cards.push(card('ACME', a.provider||'', [
    kv('enabled', bool(a.enabled)), kv('email', esc(a.email||'-')),
    kv('staging', bool(a.staging)),
  ]));
  const sh = G.security_headers || {};
  cards.push(card('Security headers', '', [
    kv('hsts', bool(sh.hsts)),
    kv('x_frame_options', esc(sh.x_frame_options||'-')),
    kv('x_content_type_options', bool(sh.x_content_type_options)),
  ]));
  const h = G.headers || {};
  cards.push(card('Headers', '', [
    kv('hide_upstream', bool(h.hide_upstream)),
    kv('add', Object.entries(h.add||{}).map(([k,v]) => `<span class="chip">${esc(k)}: ${esc(v)}</span>`).join('') || '<span class="empty">nema</span>'),
    kv('remove', chips(h.remove)),
  ]));
  document.getElementById('global-grid').innerHTML = cards.join('');
}

function card(title, id, body) {
  return `<div class="card"><h3>${esc(title)} ${id?`<span class="id">${esc(id)}</span>`:''}</h3>${body}</div>`;
}

// --- ip lists ---
function renderIpLists() {
  const names = Object.keys(IPLISTS);
  const el = document.getElementById('iplists-grid');
  if (!names.length) { el.innerHTML = '<div class="empty">nema IP lista</div>'; return; }
  el.innerHTML = names.map(n => {
    const l = IPLISTS[n];
    const used = (ipListUsedBy[n]||[]).map(p => `<span class="chip">${esc(p)}</span>`).join('') || '<span class="empty">nema</span>';
    return card(n, '', [
      kv('action', `<span class="badge ${l.action}">${esc(l.action)}</span>`),
      kv('ips', (l.ips||[]).map(ip => `<span class="chip">${esc(ip)}</span>`).join('') || '<span class="empty">nema</span>'),
      (l.sources||[]).length ? kv('sources', l.sources.map(s => `<span class="chip">${esc(s)}</span>`).join('')) : '',
      kv('koristi se u', used),
    ].join(''));
  }).join('');
}

// --- presets ---
function renderPresets() {
  const names = Object.keys(PRESETS);
  const el = document.getElementById('presets-grid');
  if (!names.length) { el.innerHTML = '<div class="empty">nema preseta</div>'; return; }
  el.innerHTML = names.map(n => {
    const p = PRESETS[n];
    const facets = FACETS.filter(f => p[f] != null);
    const used = (presetUsedBy[n]||[]).map(x => `<span class="chip">${esc(x)}</span>`).join('') || '<span class="empty">nema</span>';
    const body = [
      kv('enabled', bool(p.enabled)),
      kv('faceti', facets.map(f => `<span class="badge facet">${esc(f)}</span>`).join('') || '<span class="empty">nema</span>'),
      kv('koristi se na', used),
      `<details><summary>detalji facet-a</summary><pre>${esc(JSON.stringify(
        Object.fromEntries(facets.map(f => [f, p[f]])), null, 2))}</pre></details>`,
    ].join('');
    return `<div class="card" id="preset-${esc(n)}"><h3>${esc(n)}</h3>${body}</div>`;
  }).join('');
}

// --- sites ---
function renderSites() {
  const el = document.getElementById('sites-list');
  if (!SITES.length) { el.innerHTML = '<div class="empty">nema sajtova</div>'; return; }
  el.innerHTML = SITES.map(s => {
    const ssl = s.ssl || {}, up = s.upstream || {}, waf = s.waf || {}, lis = s.listen || {};
    const locs = (s.locations||[]).map(l => `<tr>
      <td><span class="chip">${esc(l.path)}</span></td>
      <td>${esc(l.match||'prefix')}</td>
      <td>${l.proxy_pass ? `<span class="chip">${esc(l.proxy_pass)}</span>` : '<span class="empty">-</span>'}</td>
      <td>${(l.presets||[]).map(presetChip).join('') || '<span class="empty">-</span>'}</td>
    </tr>`).join('');
    const head = [
      s.enabled === false ? '<span class="badge off">disabled</span>' : '',
      `<span class="chip">${esc((s.server_name||[]).join(', '))}</span>`,
    ].join(' ');
    return `<div class="card" style="margin-bottom:14px">
      <h3>${esc(s.name)} ${head}</h3>
      <div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(240px,1fr))">
        <div>${kv('listen', `http ${esc(lis.http)} / https ${esc(lis.https)}`)}${kv('waf', `${bool(waf.enabled)} <span class="badge mode">${esc(waf.mode||'-')}</span>`)}</div>
        <div>${kv('ssl', `<span class="badge mode">${esc(ssl.mode||'-')}</span>`)}${kv('upstream', esc(up.name||'-'))}${kv('servers', chips(up.servers))}</div>
        <div>${kv('preseti', (s.presets||[]).map(presetChip).join('') || '<span class="empty">nema</span>')}</div>
      </div>
      <details open><summary>lokacije (${(s.locations||[]).length})</summary>
        <table><thead><tr><th>path</th><th>match</th><th>proxy_pass</th><th>preseti</th></tr></thead>
        <tbody>${locs || '<tr><td colspan="4" class="empty">nema</td></tr>'}</tbody></table>
      </details>
    </div>`;
  }).join('');
}

// --- init ---
function renderStats() {
  document.getElementById('ver').textContent = CFG.version ?? '?';
  document.getElementById('stats').innerHTML = [
    `<span class="chip">${SITES.length} sajtova</span>`,
    `<span class="chip">${Object.keys(PRESETS).length} preseta</span>`,
    `<span class="chip">${Object.keys(IPLISTS).length} IP lista</span>`,
    `<span class="chip">API ${G.api && G.api.enabled ? 'on' : 'off'}</span>`,
  ].join('');
}

document.getElementById('search').addEventListener('input', e => {
  const q = e.target.value.toLowerCase().trim();
  document.querySelectorAll('main .card, #sites-list > .card').forEach(c => {
    c.classList.toggle('hidden', q && !c.textContent.toLowerCase().includes(q));
  });
});

renderStats();
renderGlobal();
renderIpLists();
renderPresets();
renderSites();
</script>
</body>
</html>
"""
