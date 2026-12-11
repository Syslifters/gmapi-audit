from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, List, Optional

import httpx

from .models import AuditReport, ProbeContext, ProbeResult
from .probes import Probe


def run_probes(
    probes: List[Probe],
    ctx: ProbeContext,
    *,
    concurrency: int = 8,
    on_result: Optional[Callable[[ProbeResult], None]] = None,
) -> AuditReport:
    """Run probes concurrently; results keep catalog order."""
    started = time.monotonic()
    results: List[Optional[ProbeResult]] = [None] * len(probes)
    limits = httpx.Limits(max_connections=max(concurrency, 1) * 2)
    with httpx.Client(follow_redirects=False, limits=limits) as client:
        with ThreadPoolExecutor(max_workers=max(concurrency, 1)) as pool:
            futures = {pool.submit(p.run, client, ctx): i for i, p in enumerate(probes)}
            for fut in as_completed(futures):
                res = fut.result()
                results[futures[fut]] = res
                if on_result:
                    on_result(res)
    return AuditReport(
        api_key=ctx.api_key,
        referer=ctx.referer,
        origin=ctx.origin,
        results=[r for r in results if r is not None],
        duration_s=time.monotonic() - started,
    )
