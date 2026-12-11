from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from rich import box
from rich.console import Console
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from . import __version__
from .models import AuditReport, ProbeResult, Status, mask_key
from .pricing import PRICING_AS_OF, PRICING_SOURCE_URL


# Short, human wording for failure reasons (full explanation stays in `why`).
SHORT_REASON = {
    "invalid_key": "invalid API key",
    "referrer_unsupported": "server-side API rejects referrer-restricted keys",
    "referrer_blocked": "blocked by HTTP referrer restriction",
    "ip_blocked": "blocked by IP restriction",
    "android_blocked": "blocked by Android app restriction",
    "ios_blocked": "blocked by iOS app restriction",
    "api_restricted": "excluded by the key's API restrictions",
    "api_disabled": "API not enabled in the project",
    "billing_disabled": "billing not enabled",
    "oauth_required": "OAuth only, API keys not accepted",
    "quota": "quota exceeded (API probably enabled)",
    "forbidden": "permission denied",
    "not_found": "endpoint not found",
    "bad_request": "bad request",
}

INDENT = 2


def poc_results(report: AuditReport, poc_all: bool) -> List[ProbeResult]:
    """PoCs in display order: usable APIs (ranked) first, then manual checks, then (with --poc-all) the rest."""
    ranked = _rank(report.enabled)
    if not report.key_invalid:
        ranked += report.by_status(Status.MANUAL)
    if poc_all:
        ranked += [r for r in report.results if r not in ranked]
    return [r for r in ranked if r.poc]


def _rank(rows: List[ProbeResult]) -> List[ProbeResult]:
    """High risk first, then most expensive first."""
    return sorted(rows, key=lambda r: (not r.high_risk, -((r.pricing.price_usd or 0) if r.pricing else 0)))


def _short_endpoint(url: str) -> str:
    return url.split("://", 1)[-1]


def _http(r: ProbeResult) -> str:
    return "" if r.http_status is None else str(r.http_status)


def short_reason(r: ProbeResult) -> str:
    if r.status == Status.MANUAL:
        return "check manually in a browser"
    if r.status == Status.ENABLED:
        return "usable"
    reason = r.meta.get("reason", "")
    if reason in SHORT_REASON:
        return SHORT_REASON[reason]
    return r.why.rstrip(".")


# ---------------------------------------------------------------------------
# Terminal
# ---------------------------------------------------------------------------


def _section(console: Console, title: str, subtitle: str = "") -> None:
    """Coloured section bar, e.g. '▌ ENDPOINT RESULTS  38 probes'."""
    t = Text("▌", style="bold blue") + Text(f" {title.upper()} ", style="bold white on blue")
    if subtitle:
        t.append(f"  {subtitle}", style="bright_black")
    console.print(t)


def _verdict(report: AuditReport) -> Text:
    n_total = len(report.results)
    n_ok = len(report.enabled)
    if report.key_invalid:
        return Text(" INVALID KEY ", style="bold white on red") + Text("  Google rejected the key on every endpoint", style="red")
    if n_ok == 0 and all(r.status in (Status.ERROR, Status.MANUAL) for r in report.results):
        return Text(" INCONCLUSIVE ", style="bold black on yellow") + Text("  every probe errored", style="yellow")
    if n_ok == 0:
        t = Text(" NOTHING USABLE ", style="bold black on green")
        t.append(f"  none of the {n_total} tested APIs accept this key", style="green")
        if report.referrer_blocked:
            t.append("\n").append("key is referrer-restricted, retry with --referer / --origin", style="yellow")
        return t
    t = Text(f" {n_ok} of {n_total} APIs USABLE ", style="bold white on red")
    if report.high_risk:
        t.append("  ")
        t.append(f" {len(report.high_risk)} HIGH RISK ", style="bold white on dark_red")
    return t


def _header(report: AuditReport, console: Console) -> None:
    title = Text(" gmapi-audit ", style="bold white on blue")
    title.append(f" {__version__}", style="bright_black")
    if report.test_mode:
        title.append("   ")
        title.append(" TEST MODE ", style="bold black on yellow")
        title.append(" synthetic data, no requests sent", style="yellow")
    console.print(title)

    grid = Table.grid(padding=(0, 3))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    grid.add_row("Key", report.api_key if report.test_mode else mask_key(report.api_key))
    if report.referer:
        grid.add_row("Referer", report.referer)
    if report.origin:
        grid.add_row("Origin", report.origin)
    if report.projects:
        grid.add_row("GCP project", Text(", ".join(report.projects), style="bold magenta") + Text("   leaked in an error message", style="bright_black"))
    grid.add_row("Result", _verdict(report))
    console.print(Padding(grid, (1, 0, 1, INDENT), expand=False))


STATUS_BADGE = {
    Status.ENABLED: ("✔ ENABLED", "bold green"),
    Status.MANUAL: ("? MANUAL", "bold cyan"),
    Status.ERROR: ("! ERROR", "bold yellow"),
    Status.DENIED: ("✖ DENIED", "bright_black"),
}


def _impact_cell(r: ProbeResult, poc_no: Dict[str, int], verbose: bool) -> Text:
    if r.status == Status.ENABLED:
        p = r.pricing
        t = Text()
        if p is None:
            t.append("–")
        elif p.price_usd is None:
            t.append(p.price_display, style="bold")
            if p.free_cap not in ("", "-", "unlimited"):
                t.append(f"  ·  {p.free_cap}", style="bright_black")
        else:
            t.append(f"${p.price_usd:,.2f}", style="bold yellow" if p.price_usd >= 10 else "bold")
            t.append(f" / {p.per}")
            t.append(f"  ·  {p.free_cap} free", style="bright_black")
        if r.why and r.why != "OK":
            t.append("\n" + r.why)
        if r.impact:
            t.append("\n" + r.impact, style="red" if r.high_risk else "bright_black")
    elif r.status == Status.MANUAL:
        t = Text("key is checked in the browser, open the HTML PoC", style="cyan")
    else:
        t = Text(short_reason(r), style="yellow" if r.status == Status.ERROR else "bright_black")
    if verbose and r.detail:
        t.append("\n" + r.detail, style="bright_black italic")
    return t


def _results_table(report: AuditReport, console: Console, poc_no: Dict[str, int], verbose: bool, show_denied: bool) -> None:
    enabled = _rank(report.enabled)
    rest = report.by_status(Status.MANUAL) + report.by_status(Status.ERROR)
    denied = report.by_status(Status.DENIED)
    shown = enabled + rest + (denied if show_denied else [])
    hidden = len(report.results) - len(shown)
    _section(console, "Endpoint results", f"{len(report.results)} probes · {len(enabled)} enabled")

    show_endpoint = verbose or console.width >= 110
    t = Table(
        box=box.ROUNDED,
        header_style="bold cyan",
        border_style="bright_black",
        expand=console.width < 160,
        width=None if console.width < 160 else 158,
    )
    t.add_column("Status", no_wrap=True)
    t.add_column("API", no_wrap=True)
    if show_endpoint:
        t.add_column("Endpoint", ratio=1, min_width=20, no_wrap=not verbose,
                     overflow="fold" if verbose else "ellipsis")
    impact_title = "Impact (cost / limits)" + (" · reason" if rest or (denied and show_denied) else "")
    t.add_column(impact_title, ratio=1, min_width=26)
    if poc_no:
        t.add_column("PoC", justify="right", style="bold", no_wrap=True, min_width=3)

    groups = [g for g in (enabled, rest, denied if show_denied else []) if g]
    for gi, group in enumerate(groups):
        for i, r in enumerate(group):
            label, style = STATUS_BADGE[r.status]
            name = Text(r.label, style="bold" if r.status == Status.ENABLED else ("" if r.status != Status.DENIED else "bright_black"))
            if r.high_risk and r.status == Status.ENABLED:
                name.append(" ⚠", style="bold red")
            endpoint = Text(_short_endpoint(r.endpoint), style="cyan" if r.status != Status.DENIED else "bright_black")
            cells = [Text(label, style=style), name] + ([endpoint] if show_endpoint else []) + [_impact_cell(r, poc_no, verbose)]
            if poc_no:
                cells.append(str(poc_no[r.probe_id]) if r.probe_id in poc_no else "")
            t.add_row(*cells, end_section=(i == len(group) - 1 and gi < len(groups) - 1))
    console.print(Padding(t, (0, 0, 0, INDENT - 1), expand=False))
    if hidden:
        console.print(Padding(Text(f"{hidden} denied probes hidden (drop --hide-denied to show them)", style="bright_black"), (0, 0, 0, INDENT)))
    console.print()


def _poc_table(console: Console, pocs: List[ProbeResult]) -> None:
    """
    PoC table laid out by hand: rich would crop/fold long cells, which breaks copy & paste.
    The PoC column is written raw; long lines are soft-wrapped by the terminal and stay one logical line.
    """
    _section(console, "Proof of concept", "copy & paste ready")
    num_w = len(str(len(pocs)))
    api_w = max(len("API"), *(len(r.label) + (2 if r.high_risk else 0) for r in pocs))
    type_w = max(len("Type"), *(len(POC_TYPE[r.poc.kind]) for r in pocs if r.poc))
    pad = " " * INDENT
    gap = "   "
    head = Text(pad)
    head.append("#".rjust(num_w) + gap + "API".ljust(api_w) + gap + "Type".ljust(type_w) + gap + "PoC", style="bold cyan")
    console.print(head)
    console.print(Text(pad + "─" * max(console.width - INDENT * 2, 20), style="bright_black"))
    poc_col = INDENT + num_w + api_w + type_w + len(gap) * 3
    for r in pocs:
        assert r.poc
        line = Text(pad)
        line.append(str(pocs.index(r) + 1).rjust(num_w), style="bold")
        line.append(gap)
        name = Text(r.label, style="bold" if r.status == Status.ENABLED else "")
        if r.high_risk:
            name.append(" ⚠", style="bold red")
        name.pad_right(api_w - name.cell_len)
        if r.status != Status.ENABLED:
            name.stylize(STATUS_BADGE[r.status][1])
        line.append_text(name)
        line.append(gap)
        line.append(POC_TYPE[r.poc.kind].ljust(type_w), style="magenta")
        line.append(gap)
        body = r.poc.display.splitlines() or [""]
        first = Text(body[0], style=f"link {r.poc.value}" if r.poc.kind == "url" else "")
        line.append_text(first)
        console.print(line, soft_wrap=True, highlight=False, crop=False)
        for cont in body[1:]:
            console.print(Text(" " * poc_col + cont), soft_wrap=True, highlight=False, crop=False)
    console.print()


POC_TYPE = {"url": "URL", "curl": "curl", "shell": "shell", "html": "HTML"}


def render_terminal(
    report: AuditReport,
    console: Console,
    *,
    verbose: bool = False,
    show_poc: bool = True,
    poc_all: bool = False,
    hide_denied: bool = False,
) -> None:
    pocs = poc_results(report, poc_all) if show_poc else []
    poc_no = {r.probe_id: i for i, r in enumerate(pocs, 1)}

    console.print()
    _header(report, console)
    if report.key_invalid and not verbose:
        console.print(Padding(Text("No endpoint accepted the key, so there are no results to list (-v shows every probe).",
                                   style="bright_black"), (0, 0, 1, INDENT), expand=False))
    else:
        _results_table(report, console, poc_no, verbose, show_denied=not hide_denied or verbose)
    if pocs:
        _poc_table(console, pocs)

    foot = Text(style="bright_black")
    if report.enabled:
        foot.append(f"Costs: lowest paid tier, as of {PRICING_AS_OF} — {PRICING_SOURCE_URL}\n")
    foot.append(f"{len(report.results)} probes in {report.duration_s:.1f}s · exit code {report.exit_code}")
    console.print(Padding(foot, (0, 0, 0, INDENT), expand=False))
    console.print()


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------


def report_to_dict(report: AuditReport) -> dict:
    def pricing(r: ProbeResult) -> Optional[dict]:
        p = r.pricing
        if not p:
            return None
        return {
            "sku": p.sku,
            "price_usd_cap_tier": p.price_usd,
            "per": p.per,
            "free_cap": p.free_cap,
            "notes": p.notes or None,
            "source": p.source or PRICING_SOURCE_URL,
        }

    return {
        "tool": {"name": "gmapi-audit", "version": __version__},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "test_mode": report.test_mode,
        "target": {"api_key": report.api_key, "referer": report.referer, "origin": report.origin},
        "summary": {
            "verdict": report.verdict,
            "exit_code": report.exit_code,
            "counts": {s.value.lower(): len(report.by_status(s)) for s in Status},
            "high_risk": [r.probe_id for r in report.high_risk],
            "leaked_projects": report.projects,
            "duration_s": round(report.duration_s, 2),
        },
        "results": [
            {
                "probe_id": r.probe_id,
                "label": r.label,
                "category": r.category,
                "status": r.status.value,
                "why": r.why,
                "detail": r.detail,
                "http_status": r.http_status,
                "endpoint": r.endpoint,
                "high_risk": r.high_risk,
                "impact": r.impact or None,
                "poc": {"type": r.poc.kind, "value": r.poc.value} if r.poc else None,
                "pricing": pricing(r),
            }
            for r in report.results
        ],
    }


def render_json(report: AuditReport) -> str:
    return json.dumps(report_to_dict(report), indent=2, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Markdown (for reports / SysReptor)
# ---------------------------------------------------------------------------


def _md_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", "<br>")


def _md_table(headers: List[str], rows: Iterable[List[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_md_cell(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def _fence(lang: str, body: str) -> str:
    fence = "```"
    while fence in body:
        fence += "`"
    return f"{fence}{lang}\n{body}\n{fence}"


def render_markdown(report: AuditReport, *, poc_all: bool = False) -> str:
    md: List[str] = ["# Google Maps Platform API key audit", ""]
    if report.test_mode:
        md += ["> **Test mode:** synthetic data, no requests were sent.", ""]
    target = [["API key", f"`{report.api_key}`"]]
    if report.referer:
        target.append(["Referer", f"`{report.referer}`"])
    if report.origin:
        target.append(["Origin", f"`{report.origin}`"])
    if report.projects:
        target.append(["Leaked GCP project", ", ".join(f"`{p}`" for p in report.projects)])
    target.append(["Verdict", f"**{report.verdict}**"])
    target.append(["Generated", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") + f" with gmapi-audit {__version__}"])
    md += [_md_table(["", ""], target), ""]

    enabled = report.enabled
    md += [f"## Usable APIs ({len(enabled)})", ""]
    if enabled:
        rows = []
        for r in enabled:
            p = r.pricing
            name = f"**{r.label}** ⚠️" if r.high_risk else r.label
            note = " ".join(x for x in (r.why, r.impact, p.notes if p else "") if x)
            rows.append([name, f"`{r.endpoint}`", p.price_display if p else "–", p.free_cap if p else "", note])
        md += [_md_table(["API", "Endpoint", "Cost (cap tier)", "Free tier", "Notes"], rows), ""]
        md += [f"_Prices: {PRICING_SOURCE_URL} (as of {PRICING_AS_OF})._", ""]
    else:
        md += ["None of the tested APIs could be used with this key.", ""]

    pocs = poc_results(report, poc_all)
    if pocs:
        md += ["## Proof of concept", ""]
        for r in pocs:
            lang = {"curl": "bash", "shell": "bash", "html": "html"}.get(r.poc.kind, "")
            suffix = "" if r.status == Status.ENABLED else f" ({r.status.value})"
            md += [f"### {r.label}{suffix}", ""]
            if r.poc.kind == "url":
                md += [f"<{r.poc.value}>", ""]
            else:
                md += [_fence(lang, r.poc.display), ""]

    others = [r for r in report.results if r.status in (Status.DENIED, Status.ERROR, Status.MANUAL)]
    if others:
        md += ["## Other probes", ""]
        md += [
            _md_table(
                ["API", "Status", "HTTP", "Reason"],
                [[r.label, r.status.value, _http(r), r.why + (f" ({r.detail})" if r.detail else "")] for r in others],
            ),
            "",
        ]
    return "\n".join(md)


# ---------------------------------------------------------------------------
# PoC file
# ---------------------------------------------------------------------------


def render_poc_file(report: AuditReport, poc_all: bool) -> str:
    out = []
    for r in poc_results(report, poc_all):
        out.append(f"# {r.label} [{r.probe_id}] - {r.status.value}")
        out.append(r.poc.display)
        out.append("")
    return "\n".join(out)
