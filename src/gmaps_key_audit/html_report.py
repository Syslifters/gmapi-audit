"""Self-contained HTML report (no external resources). All dynamic values are HTML-escaped."""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from typing import Dict, List

from . import __version__
from .models import AuditReport, ProbeResult, Status, mask_key
from .pricing import PRICING_AS_OF, PRICING_SOURCE_URL
from .render import _rank, poc_results, short_reason

_STATUS = {
    Status.ENABLED: ("enabled", "✔ ENABLED"),
    Status.MANUAL: ("manual", "? MANUAL"),
    Status.ERROR: ("error", "! ERROR"),
    Status.DENIED: ("denied", "✖ DENIED"),
}
_POC_TYPE = {"url": "URL", "curl": "curl", "shell": "shell", "html": "HTML"}

_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1d2330;--muted:#6b7385;--line:#e3e6ec;--head:#1f4fd1;
--green:#13804b;--green-bg:#e3f5ea;--red:#c22b2b;--red-bg:#fde8e8;--yellow:#9a6700;--yellow-bg:#fff4d6;
--cyan:#0b7285;--cyan-bg:#e0f4f7;--code:#f1f3f7;--magenta:#9c36b5}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--card:#1a1f29;--fg:#e4e8f0;--muted:#8b93a7;--line:#2a3140;
--head:#6c95ff;--green:#4cc38a;--green-bg:#123524;--red:#ff6b6b;--red-bg:#3a1717;--yellow:#f0b429;--yellow-bg:#3a2d0c;
--cyan:#4fc3d4;--cyan-bg:#0f3036;--code:#11151d;--magenta:#d48cf0}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1200px;margin:0 auto;padding:32px 16px 48px}
h1{font-size:22px;margin:0 0 4px}
h1 small{color:var(--muted);font-weight:400;font-size:14px}
h2{font-size:15px;text-transform:uppercase;letter-spacing:.06em;color:var(--head);margin:36px 0 10px;
border-left:4px solid var(--head);padding-left:10px}
h2 small{color:var(--muted);text-transform:none;letter-spacing:0;font-weight:400;margin-left:8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 20px}
.meta{display:grid;grid-template-columns:max-content 1fr;gap:6px 24px;margin-top:16px}
.meta dt{font-weight:600}.meta dd{margin:0;word-break:break-all}
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-weight:700;font-size:13px;margin-right:6px}
.b-red{background:var(--red);color:#fff}.b-dark{background:#7a1010;color:#fff}.b-green{background:var(--green);color:#fff}
.b-yellow{background:var(--yellow);color:#fff}.b-test{background:var(--yellow-bg);color:var(--yellow);border:1px solid var(--yellow)}
.wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--head);background:var(--code);
padding:9px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
tr.sep td{border-top:2px solid var(--line)}
.st{font-weight:700;white-space:nowrap;font-size:12px;padding:2px 8px;border-radius:6px;display:inline-block}
.st.enabled{color:var(--green);background:var(--green-bg)}.st.error{color:var(--yellow);background:var(--yellow-bg)}
.st.manual{color:var(--cyan);background:var(--cyan-bg)}.st.denied{color:var(--muted);background:var(--code)}
tr.denied td{color:var(--muted)}
.api{font-weight:600;white-space:nowrap}.risk{color:var(--red);font-weight:700}
.ep{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px;color:var(--cyan);word-break:break-all}
tr.denied .ep{color:var(--muted)}
.price{font-weight:700}.price.high{color:var(--yellow)}.muted{color:var(--muted)}.impact{color:var(--red)}
.detail{font-size:12px;color:var(--muted);font-style:italic;margin-top:2px}
.num{text-align:right;font-weight:700;white-space:nowrap}
.num a{color:var(--head);text-decoration:none}
.toggle{display:block;text-align:right;font-size:13px;color:var(--head);margin:-4px 0 6px;cursor:pointer;user-select:none}
#hide-denied:checked ~ .wrap tr.denied{display:none}
.poc{margin-bottom:14px;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;scroll-margin-top:16px}
.poc header{display:flex;align-items:center;gap:10px;padding:9px 14px;border-bottom:1px solid var(--line);background:var(--code)}
.poc header .n{font-weight:700;color:var(--head)}.poc header .t{font-size:12px;color:var(--magenta);font-weight:600}
.poc header button{margin-left:auto;font:inherit;font-size:12px;padding:3px 12px;border-radius:6px;border:1px solid var(--line);
background:var(--card);color:var(--fg);cursor:pointer}
.poc header button.ok{background:var(--green);color:#fff;border-color:var(--green)}
.poc pre{margin:0;padding:12px 14px;overflow-x:auto;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
white-space:pre}
.poc pre a{color:inherit}
footer{margin-top:32px;color:var(--muted);font-size:12px}
footer a{color:inherit}
"""

_JS = """
document.querySelectorAll('.poc button').forEach(function(b){
  b.addEventListener('click',function(){
    var txt=document.getElementById(b.dataset.target).innerText;
    var done=function(){b.textContent='Copied';b.classList.add('ok');
      setTimeout(function(){b.textContent='Copy';b.classList.remove('ok')},1500)};
    if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(txt).then(done)}
    else{var t=document.createElement('textarea');t.value=txt;document.body.appendChild(t);t.select();
      try{document.execCommand('copy');done()}catch(e){}document.body.removeChild(t)}
  });
});
"""


def _verdict_html(report: AuditReport) -> str:
    n_ok, n = len(report.enabled), len(report.results)
    if report.key_invalid:
        return '<span class="badge b-red">INVALID KEY</span> Google rejected the key on every endpoint'
    if n_ok == 0 and all(r.status in (Status.ERROR, Status.MANUAL) for r in report.results):
        return '<span class="badge b-yellow">INCONCLUSIVE</span> every probe errored'
    if n_ok == 0:
        extra = " &middot; key is referrer-restricted, retry with --referer / --origin" if report.referrer_blocked else ""
        return f'<span class="badge b-green">NOTHING USABLE</span> none of the {n} tested APIs accept this key{extra}'
    out = f'<span class="badge b-red">{n_ok} of {n} APIs USABLE</span>'
    if report.high_risk:
        out += f'<span class="badge b-dark">{len(report.high_risk)} HIGH RISK</span>'
    return out


def _impact_html(r: ProbeResult) -> str:
    parts: List[str] = []
    if r.status == Status.ENABLED:
        p = r.pricing
        if p is None:
            parts.append("–")
        elif p.price_usd is None:
            line = f'<span class="price">{escape(p.price_display)}</span>'
            if p.free_cap not in ("", "-", "unlimited"):
                line += f' <span class="muted">&middot; {escape(p.free_cap)}</span>'
            parts.append(line)
        else:
            cls = "price high" if p.price_usd >= 10 else "price"
            parts.append(
                f'<span class="{cls}">${p.price_usd:,.2f}</span> / {escape(p.per)} '
                f'<span class="muted">&middot; {escape(p.free_cap)} free</span>'
            )
        if r.why and r.why != "OK":
            parts.append(escape(r.why))
        if r.impact:
            parts.append(f'<span class="{"impact" if r.high_risk else "muted"}">{escape(r.impact)}</span>')
        if p and p.notes:
            parts.append(f'<span class="muted">{escape(p.notes)}</span>')
    elif r.status == Status.MANUAL:
        parts.append("Key is checked in the browser, open the HTML PoC.")
    else:
        parts.append(escape(short_reason(r)))
    out = "<br>".join(parts)
    if r.detail and r.status != Status.ENABLED:
        out += f'<div class="detail">{escape(r.detail)}</div>'
    return out


def render_html(report: AuditReport, *, poc_all: bool = False) -> str:
    pocs = poc_results(report, poc_all)
    poc_no: Dict[str, int] = {r.probe_id: i for i, r in enumerate(pocs, 1)}
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # ---- header
    meta = [("Key", escape(report.api_key if report.test_mode else mask_key(report.api_key)))]
    if report.referer:
        meta.append(("Referer", escape(report.referer)))
    if report.origin:
        meta.append(("Origin", escape(report.origin)))
    if report.projects:
        meta.append(("GCP project", f'<b style="color:var(--magenta)">{escape(", ".join(report.projects))}</b>'
                                    ' <span class="muted">leaked in an error message</span>'))
    meta.append(("Result", _verdict_html(report)))
    meta_html = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in meta)
    test = '<span class="badge b-test">TEST MODE &middot; synthetic data</span>' if report.test_mode else ""

    # ---- results table
    groups = [g for g in (_rank(report.enabled),
                          report.by_status(Status.MANUAL) + report.by_status(Status.ERROR),
                          report.by_status(Status.DENIED)) if g]
    rows: List[str] = []
    for gi, group in enumerate(groups):
        for i, r in enumerate(group):
            cls, label = _STATUS[r.status]
            tr_cls = [cls] + (["sep"] if gi and i == 0 else [])
            risk = ' <span class="risk" title="high risk">⚠</span>' if r.high_risk and r.status == Status.ENABLED else ""
            num = f'<a href="#poc-{poc_no[r.probe_id]}">{poc_no[r.probe_id]}</a>' if r.probe_id in poc_no else ""
            http = f' &middot; HTTP {r.http_status}' if r.http_status and r.status != Status.ENABLED else ""
            rows.append(
                f'<tr class="{" ".join(tr_cls)}"><td><span class="st {cls}">{label}</span></td>'
                f'<td class="api">{escape(r.label)}{risk}<br><span class="muted" style="font-weight:400">'
                f'{escape(r.category)}{http}</span></td>'
                f'<td class="ep">{escape(r.endpoint)}</td><td>{_impact_html(r)}</td><td class="num">{num}</td></tr>'
            )
    n_denied = len(report.by_status(Status.DENIED))
    toggle = (f'<input type="checkbox" id="hide-denied" hidden>'
              f'<label class="toggle" for="hide-denied">show / hide {n_denied} denied</label>') if n_denied else ""

    # ---- PoCs
    poc_blocks: List[str] = []
    for i, r in enumerate(pocs, 1):
        assert r.poc
        body = escape(r.poc.display)
        if r.poc.kind == "url":
            body = f'<a href="{escape(r.poc.value, quote=True)}" target="_blank" rel="noopener noreferrer">{body}</a>'
        cls, label = _STATUS[r.status]
        status = "" if r.status == Status.ENABLED else f'<span class="st {cls}">{label}</span>'
        risk = ' <span class="risk">⚠</span>' if r.high_risk else ""
        poc_blocks.append(
            f'<section class="poc" id="poc-{i}"><header><span class="n">#{i}</span>'
            f'<b>{escape(r.label)}</b>{risk}<span class="t">{_POC_TYPE.get(r.poc.kind, escape(r.poc.kind))}</span>'
            f'{status}<button type="button" data-target="poc-body-{i}">Copy</button></header>'
            f'<pre id="poc-body-{i}">{body}</pre></section>'
        )

    pricing_note = (f'Costs: lowest paid tier, as of {PRICING_AS_OF} &mdash; '
                    f'<a href="{PRICING_SOURCE_URL}">{PRICING_SOURCE_URL}</a>. Always verify against the official list.<br>'
                    if report.enabled else "")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>gmapi-audit report &middot; {escape(mask_key(report.api_key))}</title>
<style>{_CSS}</style></head>
<body><main>
<h1>Google API key audit <small>gmapi-audit {__version__} &middot; {generated}</small> {test}</h1>
<div class="card"><dl class="meta">{meta_html}</dl></div>

<h2>Endpoint results <small>{len(report.results)} probes &middot; {len(report.enabled)} enabled</small></h2>
{toggle}
<div class="wrap"><table>
<thead><tr><th>Status</th><th>API</th><th>Endpoint</th><th>Impact (cost / limits) &middot; reason</th><th>PoC</th></tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>

{f'<h2>Proof of concept <small>copy &amp; paste ready</small></h2>{"".join(poc_blocks)}' if poc_blocks else ""}

<footer>{pricing_note}{len(report.results)} probes in {report.duration_s:.1f}s &middot; exit code {report.exit_code}</footer>
</main><script>{_JS}</script></body></html>
"""
