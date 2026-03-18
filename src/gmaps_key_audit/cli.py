from __future__ import annotations

import json
from typing import Dict, Optional, Set, Tuple

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text
from rich import box

from .probes import probe_ids
from .runner import run_probes
from .models import ProbeStatus
from .pricing import PRICING_AS_OF, PRICING_SOURCE_URL, pricing_for_probe


app = typer.Typer(add_completion=False, help="Audit a Google Maps Platform API key against modern + legacy endpoints.")
console = Console()


def _parse_only(value: Optional[str]) -> Optional[Set[str]]:
    if not value:
        return None
    parts = [p.strip().lower() for p in value.split(",") if p.strip()]
    allowed = set(probe_ids())
    unknown = [p for p in parts if p not in allowed]
    if unknown:
        raise typer.BadParameter(f"Unknown probe(s): {', '.join(unknown)}. Valid: {', '.join(sorted(allowed))}")
    return set(parts)


@app.command()
def run(
    api_key: str = typer.Option(..., "--api-key", "-k", help="Google Maps Platform API key."),
    referer: Optional[str] = typer.Option(None, "--referer", help="Value for the HTTP Referer header."),
    origin: Optional[str] = typer.Option(None, "--origin", help="Value for the Origin header."),
    only: Optional[str] = typer.Option(None, "--only", help="Comma-separated probe ids to run (e.g. places,routes)."),
    timeout: float = typer.Option(20.0, "--timeout", help="Per-request timeout in seconds."),
    show_poc: bool = typer.Option(True, "--show-poc/--no-poc", help="Print PoCs after the table."),
    poc_all: bool = typer.Option(False, "--poc-all", help="Print PoCs for FAIL probes too (default: only PASS)."),
    poc_file: Optional[str] = typer.Option(None, "--poc-file", help="Write all PoCs to a text file (one per probe)."),
    output: str = typer.Option("table", "--output", help="Output format: table or json."),
) -> None:
    """Run all probes (or a selected subset) against an API key.

    This checks which Google APIs the key can access and prints PoC requests and a pricing
    summary for passed probes.
    """
    only_set = _parse_only(only)
    results = run_probes(api_key=api_key, referer=referer, origin=origin, timeout_s=timeout, only=only_set)

    if output.lower() == "json":
        payload = []
        for r in results:
            payload.append(
                {
                    "probe_id": r.probe_id,
                    "label": r.label,
                    "status": r.status.value,
                    "why": r.why,
                    "http_status": r.http_status,
                    "endpoint": r.endpoint,
                    "poc": ({"title": r.poc.title, "value": r.poc.command_or_url} if r.poc else None),
                }
            )
        console.print_json(json.dumps({"results": payload}, ensure_ascii=False))
        failed = sum(1 for r in results if r.status == ProbeStatus.FAIL)
        if failed:
            raise typer.Exit(code=2)
        return

    if output.lower() != "table":
        raise typer.BadParameter("Invalid --output. Use 'table' or 'json'.")

    table = Table(
        title="gmapi-audit results",
        show_lines=True,
        row_styles=["none", "dim"],
        box=box.SIMPLE_HEAVY,
    )
    table.add_column("Status", no_wrap=True)
    table.add_column("Probe", no_wrap=True)
    table.add_column("Why", overflow="fold")
    passed = 0
    failed = 0
    pocs: Dict[str, str] = {}
    for r in results:
        if r.status == ProbeStatus.PASS:
            passed += 1
            status = Text("PASS", style="bold green")
        elif r.status == ProbeStatus.SKIP:
            status = Text("SKIP", style="bold yellow")
        else:
            failed += 1
            status = Text("FAIL", style="bold red")

        why = r.why
        if r.http_status is not None:
            why = f"(HTTP {r.http_status}) {why}"

        if show_poc and r.poc and (poc_all or r.status == ProbeStatus.PASS):
            # Use the descriptive label as the key for display.
            # If duplicates ever exist, append the probe id.
            key = r.label
            if key in pocs:
                key = f"{r.label} ({r.probe_id})"
            pocs[key] = r.poc.command_or_url

        table.add_row(status, r.label, why)

    console.print(table)
    console.print(f"\nSummary: [green]{passed} passed[/green], [red]{failed} failed[/red].")

    if show_poc:
        if pocs:
            console.print("\nPoCs (copy/paste):")
            for title, cmd in pocs.items():
                console.print(f"- {title}")
                # Print without Rich truncation; avoid inserting hard wraps.
                console.print(cmd, soft_wrap=True, overflow="ignore")
                console.print()
        else:
            console.print("\nPoCs: none")

        if poc_file and pocs:
            with open(poc_file, "w", encoding="utf-8") as f:
                for pid, cmd in pocs.items():
                    f.write(pid + "\n")
                    f.write(cmd + "\n\n")
            console.print(f"Wrote PoCs to `{poc_file}`.")

    # Second table: passed probes + pricing
    passed_rows: list[Tuple[str, str, str, str, str]] = []
    for r in results:
        if r.status != ProbeStatus.PASS:
            continue
        info = pricing_for_probe(r.probe_id)
        if info is None:
            continue
        price = "-" if info.tier_cap_100k_usd_per_1k is None else f"${info.tier_cap_100k_usd_per_1k:.2f}"
        passed_rows.append((r.label, info.sku, info.free_cap, f"{price} / {info.unit}", info.notes))

    if passed_rows:
        price_table = Table(
            title=f"Passed probes: pricing (as of {PRICING_AS_OF})",
            show_lines=True,
            row_styles=["none", "dim"],
            box=box.SIMPLE_HEAVY,
        )
        price_table.add_column("Probe", no_wrap=True)
        price_table.add_column("SKU")
        price_table.add_column("Free cap")
        price_table.add_column("Cap-100k tier")
        price_table.add_column("Notes")
        for row in passed_rows:
            price_table.add_row(*row)
        console.print()
        console.print(price_table)
        console.print(f"Source: `{PRICING_SOURCE_URL}`")

    if failed > 0:
        raise typer.Exit(code=2)


@app.command()
def list_probes() -> None:
    """List available probe ids for --only."""
    for pid in probe_ids():
        console.print(pid)

