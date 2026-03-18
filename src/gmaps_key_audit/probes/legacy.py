from __future__ import annotations

from typing import Dict, Optional

import httpx

from ..errors import explain_failure
from ..http import build_common_headers, curl_command, safe_json
from ..models import Poc, ProbeContext, ProbeResult, ProbeStatus


def _legacy_ok(resp: httpx.Response) -> bool:
    if resp.status_code != 200:
        return False
    data = safe_json(resp)
    if not isinstance(data, dict):
        return False
    if "error_message" in data or "errorMessage" in data:
        return False
    status = data.get("status")
    if isinstance(status, str) and status.upper() not in ("OK", "ZERO_RESULTS"):
        return False
    return True


def static_maps(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    url = (
        "https://maps.googleapis.com/maps/api/staticmap"
        f"?center=45%2C10&zoom=7&size=400x400&key={ctx.api_key}"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)

    content_type = (resp.headers.get("Content-Type") or "").lower()
    ok = resp.status_code == 200 and (content_type.startswith("image/") or resp.content[:8] == b"\x89PNG\r\n\x1a\n")
    poc = (
        Poc("URL", url)
        if not headers
        else Poc("curl", curl_command(method="GET", url=url, headers=headers))
    )
    return ProbeResult(
        probe_id="staticmaps.legacy",
        label="Static Maps API (legacy)",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="Returned an image." if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def street_view_static(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    url = (
        "https://maps.googleapis.com/maps/api/streetview"
        f"?size=400x400&location=40.720032,-73.988354&fov=90&heading=235&pitch=10&key={ctx.api_key}"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)

    content_type = (resp.headers.get("Content-Type") or "").lower()
    ok = resp.status_code == 200 and (content_type.startswith("image/") or resp.content[:8] == b"\x89PNG\r\n\x1a\n")
    poc = (
        Poc("URL", url)
        if not headers
        else Poc("curl", curl_command(method="GET", url=url, headers=headers))
    )
    return ProbeResult(
        probe_id="streetview.legacy",
        label="Street View Static API (legacy)",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="Returned an image." if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def geocoding(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    url = f"https://maps.googleapis.com/maps/api/geocode/json?latlng=40,30&key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    ok = _legacy_ok(resp)

    poc = (
        Poc("URL", url)
        if not headers
        else Poc("curl", curl_command(method="GET", url=url, headers=headers))
    )
    return ProbeResult(
        probe_id="geocode.legacy",
        label="Geocoding API (legacy)",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def directions(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    url = (
        "https://maps.googleapis.com/maps/api/directions/json"
        f"?origin=Disneyland&destination=Universal+Studios+Hollywood&key={ctx.api_key}"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    ok = _legacy_ok(resp)

    poc = (
        Poc("URL", url)
        if not headers
        else Poc("curl", curl_command(method="GET", url=url, headers=headers))
    )
    return ProbeResult(
        probe_id="directions.legacy",
        label="Directions API (legacy)",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def distance_matrix(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    # Keep the request tiny (1 origin, 1 destination).
    url = (
        "https://maps.googleapis.com/maps/api/distancematrix/json"
        f"?units=metric&origins=40.6655101,-73.8918897&destinations=40.6905615,-73.9976592&key={ctx.api_key}"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    ok = _legacy_ok(resp)

    poc = (
        Poc("URL", url)
        if not headers
        else Poc("curl", curl_command(method="GET", url=url, headers=headers))
    )
    return ProbeResult(
        probe_id="distancematrix.legacy",
        label="Distance Matrix API (legacy)",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )

