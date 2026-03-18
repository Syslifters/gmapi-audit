from __future__ import annotations

from typing import List, Optional, Set

import httpx

from .models import ProbeContext, ProbeResult, ProbeStatus
from .probes import all_probes


def run_probes(
    *,
    api_key: str,
    referer: Optional[str],
    origin: Optional[str],
    timeout_s: float,
    only: Optional[Set[str]] = None,
) -> List[ProbeResult]:
    ctx = ProbeContext(api_key=api_key, referer=referer, origin=origin, timeout_s=timeout_s)

    selected = []
    for p in all_probes():
        if only and p.probe_id not in only:
            continue
        selected.append(p)

    results: List[ProbeResult] = []
    with httpx.Client(follow_redirects=False) as client:
        for p in selected:
            try:
                r = p.run(client, ctx)
                # Ensure the user-facing probe id is stable and matches `--only` / pricing keys.
                # Keep any lower-level detail id for debugging.
                detail_id = r.probe_id
                meta = dict(r.meta or {})
                if detail_id != p.probe_id:
                    meta.setdefault("detail_id", detail_id)
                results.append(
                    ProbeResult(
                        probe_id=p.probe_id,
                        label=r.label,
                        status=r.status,
                        why=r.why,
                        poc=r.poc,
                        http_status=r.http_status,
                        endpoint=r.endpoint,
                        meta=meta or None,
                    )
                )
            except httpx.RequestError as e:
                results.append(
                    ProbeResult(
                        probe_id=p.probe_id,
                        label=p.label,
                        status=ProbeStatus.FAIL,
                        why=f"Network error: {e}",
                    )
                )
    return results

