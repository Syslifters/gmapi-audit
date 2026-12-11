from __future__ import annotations

import sys
from enum import Enum
from pathlib import Path
from typing import List, Optional

import typer
from rich import box
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .html_report import render_html
from .models import ProbeContext
from .probes import Probe, all_probes, categories, probe_ids
from .pricing import pricing_for_probe
from .render import render_json, render_markdown, render_poc_file, render_terminal
from .runner import run_probes
from .testdata import TEST_KEY, fake_report

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Audit a Google Maps Platform API key: which Google APIs it can use, with ready-to-run PoCs.",
)
console = Console()
err_console = Console(stderr=True)


class OutputFormat(str, Enum):
    table = "table"
    json = "json"
    markdown = "markdown"


def _csv(value: Optional[str]) -> List[str]:
    return [p.strip().lower() for p in (value or "").split(",") if p.strip()]


def _select(only: Optional[str], category: Optional[str]) -> List[Probe]:
    probes = all_probes()
    ids, cats = _csv(only), _csv(category)
    if not ids and not cats:
        return probes
    bad_ids = [i for i in ids if i not in probe_ids()]
    if bad_ids:
        raise typer.BadParameter(
            f"Unknown probe id(s): {', '.join(bad_ids)}. Run `gmapi-audit list-probes`.", param_hint="--only"
        )
    known_cats = [c.lower() for c in categories()]
    bad_cats = [c for c in cats if c not in known_cats]
    if bad_cats:
        raise typer.BadParameter(
            f"Unknown categor(y/ies): {', '.join(bad_cats)}. Valid: {', '.join(known_cats)}.", param_hint="--category"
        )
    return [p for p in probes if p.id in ids or p.category.lower() in cats]


@app.command()
def run(
    api_key: Optional[str] = typer.Option(
        None, "--api-key", "-k", envvar="GMAPI_KEY", show_envvar=True, help="Google API key (AIza…)."
    ),
    referer: Optional[str] = typer.Option(None, "--referer", "-r", help="HTTP Referer header to send (for referrer-restricted keys)."),
    origin: Optional[str] = typer.Option(None, "--origin", help="Origin header to send."),
    only: Optional[str] = typer.Option(None, "--only", help="Comma-separated probe ids (e.g. places,routes). See list-probes."),
    category: Optional[str] = typer.Option(None, "--category", "-C", help="Comma-separated categories (e.g. gemini,tiles). Combined with --only."),
    output: OutputFormat = typer.Option(OutputFormat.table, "--output", "-o", case_sensitive=False, help="Output format."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Add Google's raw error messages and full endpoints."),
    hide_denied: bool = typer.Option(False, "--hide-denied", help="Leave denied probes out of the results table."),
    show_poc: bool = typer.Option(True, "--show-poc/--no-poc", help="Print PoCs (table output)."),
    poc_all: bool = typer.Option(False, "--poc-all", help="Include PoCs for denied/errored probes too."),
    poc_file: Optional[Path] = typer.Option(None, "--poc-file", help="Also write PoCs to this file."),
    html_file: Optional[Path] = typer.Option(None, "--html", help="Also save the results as a self-contained HTML report."),
    redact: bool = typer.Option(False, "--redact", help="Mask the API key in all output, including PoCs."),
    timeout: float = typer.Option(20.0, "--timeout", help="Per-request timeout in seconds."),
    concurrency: int = typer.Option(8, "--concurrency", "-c", min=1, max=32, help="Parallel requests (1 = sequential)."),
    test: bool = typer.Option(False, "--test", help="Render synthetic results without sending any request (no key needed)."),
) -> None:
    """Run all probes (or a subset) against an API key.

    Exit codes: 0 = no API usable, 1 = at least one API usable, 2 = invalid key / inconclusive.
    """
    if not api_key and not test:
        raise typer.BadParameter("Provide --api-key (or GMAPI_KEY), or use --test.", param_hint="--api-key")
    probes = _select(only, category)
    ctx = ProbeContext(api_key=api_key or TEST_KEY, referer=referer, origin=origin, timeout_s=timeout)

    if test:
        report = fake_report(probes, ctx)
    else:
        with Progress(
            SpinnerColumn(),
            TextColumn("[bold]Probing[/]"),
            BarColumn(),
            MofNCompleteColumn(),
            TextColumn("[dim]{task.description}"),
            console=err_console,
            transient=True,
            disable=not err_console.is_terminal,
        ) as progress:
            task = progress.add_task("", total=len(probes))
            report = run_probes(
                probes,
                ctx,
                concurrency=concurrency,
                on_result=lambda r: progress.update(task, advance=1, description=r.label),
            )

    if redact:
        report = report.redacted()

    if output == OutputFormat.json:
        sys.stdout.write(render_json(report) + "\n")
    elif output == OutputFormat.markdown:
        sys.stdout.write(render_markdown(report, poc_all=poc_all) + "\n")
    else:
        render_terminal(report, console, verbose=verbose, show_poc=show_poc, poc_all=poc_all, hide_denied=hide_denied)

    if poc_file:
        poc_file.write_text(render_poc_file(report, poc_all), encoding="utf-8")
        err_console.print(f"[dim]Wrote PoCs to[/] {poc_file}", soft_wrap=True)

    if html_file:
        html_file.write_text(render_html(report, poc_all=poc_all), encoding="utf-8")
        err_console.print(f"[dim]Wrote HTML report to[/] {html_file}", soft_wrap=True)

    raise typer.Exit(code=report.exit_code)


@app.command("list-probes")
def list_probes() -> None:
    """List probe ids (--only) and categories (--category)."""
    t = Table(box=box.SIMPLE_HEAD, header_style="bold", show_edge=False)
    t.add_column("Category", style="dim")
    t.add_column("Id", style="bold cyan", no_wrap=True)
    t.add_column("API")
    t.add_column("Cost (cap tier)", justify="right", no_wrap=True)
    wide = console.width >= 140
    if wide:
        t.add_column("Endpoint", style="dim", overflow="fold")
    last = None
    for p in all_probes():
        price = pricing_for_probe(p.id)
        cat = p.category if p.category != last else ""
        last = p.category
        label = p.label + (" ⚠" if p.high_risk else "") + (" (manual)" if p.manual else "")
        cells = [cat, p.id, label, price.price_display if price else "–"]
        if wide:
            cells.append(p.endpoint.split("://", 1)[-1])
        t.add_row(*cells)
    console.print(t)
    console.print(f"[dim]Categories: {', '.join(c.lower() for c in categories())}[/]")
