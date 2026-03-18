from __future__ import annotations

import httpx

from ..errors import explain_failure
from ..http import build_common_headers, curl_command, safe_json
from ..models import Poc, ProbeContext, ProbeResult, ProbeStatus


def _create_tile_session(client: httpx.Client, ctx: ProbeContext, map_type: str) -> tuple[bool, str, httpx.Response]:
    url = f"https://tile.googleapis.com/v1/createSession?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    body = {"mapType": map_type, "language": "en-US", "region": "US"}
    resp = client.post(url, headers={**headers, "Content-Type": "application/json"}, json=body, timeout=ctx.timeout_s)
    data = safe_json(resp)
    if resp.status_code == 200 and isinstance(data, dict) and isinstance(data.get("session"), str) and data["session"]:
        return True, data["session"], resp
    return False, "", resp


def map_tiles_2d_roadmap(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Map Tiles API (2D tiles) - modern alternative to rendering static maps.

    Docs: https://developers.google.com/maps/documentation/tile/roadmap
    Flow: createSession -> GET /v1/2dtiles/0/0/0
    """
    ok_sess, session, sess_resp = _create_tile_session(client, ctx, map_type="roadmap")
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    if not ok_sess:
        poc = Poc(
            "curl",
            curl_command(
                method="POST",
                url=f"https://tile.googleapis.com/v1/createSession?key={ctx.api_key}",
                headers={**headers, "Content-Type": "application/json"},
                json_body={"mapType": "roadmap", "language": "en-US", "region": "US"},
            ),
        )
        return ProbeResult(
            probe_id="maptiles2d.v1.createSession",
            label="Map Tiles API (2D Tiles) - createSession",
            status=ProbeStatus.FAIL,
            why=explain_failure(sess_resp),
            poc=poc,
            http_status=sess_resp.status_code,
            endpoint="https://tile.googleapis.com/v1/createSession",
        )

    tile_url = f"https://tile.googleapis.com/v1/2dtiles/0/0/0?session={session}&key={ctx.api_key}"
    resp = client.get(tile_url, headers=headers, timeout=ctx.timeout_s)
    content_type = (resp.headers.get("Content-Type") or "").lower()
    ok = resp.status_code == 200 and content_type.startswith("image/")
    poc = Poc("curl", curl_command(method="GET", url=tile_url, headers=headers))
    return ProbeResult(
        probe_id="maptiles2d.v1.2dtiles",
        label="Map Tiles API (2D Tiles) - roadmap tile",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK (returned image tile)" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint="https://tile.googleapis.com/v1/2dtiles/0/0/0",
        meta={"session": "created"},
    )


def street_view_tiles_thumbnail(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Map Tiles API - Street View Tiles (modern alternative to Street View Static).

    Docs: https://developers.google.com/maps/documentation/tile/streetview
    Flow: createSession(mapType=streetview) -> GET thumbnail by lat/lng
    """
    ok_sess, session, sess_resp = _create_tile_session(client, ctx, map_type="streetview")
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    if not ok_sess:
        poc = Poc(
            "curl",
            curl_command(
                method="POST",
                url=f"https://tile.googleapis.com/v1/createSession?key={ctx.api_key}",
                headers={**headers, "Content-Type": "application/json"},
                json_body={"mapType": "streetview", "language": "en-US", "region": "US"},
            ),
        )
        return ProbeResult(
            probe_id="streetviewtiles.v1.createSession",
            label="Street View Tiles (Map Tiles API) - createSession",
            status=ProbeStatus.FAIL,
            why=explain_failure(sess_resp),
            poc=poc,
            http_status=sess_resp.status_code,
            endpoint="https://tile.googleapis.com/v1/createSession",
        )

    # Use metadata by lat/lng to avoid transient panoIds
    meta_url = f"https://tile.googleapis.com/v1/streetview/metadata?session={session}&key={ctx.api_key}&lat=47.62066&lng=-122.34923&radius=50"
    resp = client.get(meta_url, headers=headers, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and isinstance(data.get("panoId"), str)
    poc = Poc("curl", curl_command(method="GET", url=meta_url, headers=headers))
    return ProbeResult(
        probe_id="streetviewtiles.v1.metadata",
        label="Street View Tiles (Map Tiles API) - metadata",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint="https://tile.googleapis.com/v1/streetview/metadata",
        meta={"session": "created"},
    )


def geocoding_v4beta_address(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Geocoding API - modern REST surface (v4beta) on geocode.googleapis.com.

    Docs: https://developers.google.com/maps/documentation/geocoding/reference/rest/v4beta/geocode.address/geocodeAddress

    Note: Documentation emphasizes OAuth scopes; this probe checks whether the API key also works.
    """
    url = (
        "https://geocode.googleapis.com/v4beta/geocode/address"
        f"?addressQuery=1600+Amphitheatre+Parkway,+Mountain+View,+CA&regionCode=US&languageCode=en&key={ctx.api_key}"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and ("results" in data or "geocode" in data)
    poc = Poc("curl", curl_command(method="GET", url=url, headers=headers))
    why = "OK" if ok else explain_failure(resp)
    if not ok and resp.status_code in (401, 403) and "oauth" in (resp.text or "").lower():
        why = why + " (This endpoint may require OAuth instead of API keys.)"
    return ProbeResult(
        probe_id="geocode.v4beta.address",
        label="Geocoding API v4beta (geocode.googleapis.com) - address",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why=why,
        poc=poc,
        http_status=resp.status_code,
        endpoint="https://geocode.googleapis.com/v4beta/geocode/address",
    )


def gemini_list_models_v1beta(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Gemini / Generative Language API key probe.

    Article describes retroactive privilege expansion:
    https://trufflesecurity.com/blog/google-api-keys-werent-secrets-but-then-gemini-changed-the-rules

    Minimal call:
      GET https://generativelanguage.googleapis.com/v1beta/models?key=KEY
    """
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and isinstance(data.get("models"), list)
    poc = Poc("curl", curl_command(method="GET", url=url, headers=headers))
    return ProbeResult(
        probe_id="gemini.v1beta.models",
        label="Gemini API (Generative Language) - list models",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint="https://generativelanguage.googleapis.com/v1beta/models",
    )

def places_search_text_v1(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Places API (New) v1.
    Endpoint: POST https://places.googleapis.com/v1/places:searchText
    Requires: X-Goog-Api-Key + X-Goog-FieldMask
    """
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin, api_key_header=ctx.api_key)
    # This probe intentionally requests a richer field set to better reflect
    # real-world (and potentially costly) usage if a key is leaked.
    # Billing SKU depends on requested fields/features; we align pricing display
    # to the commonly applicable "Text Search Pro" SKU.
    headers["X-Goog-FieldMask"] = "places.id,places.displayName,places.formattedAddress,places.location"

    body = {"textQuery": "Museum of Contemporary Art Australia", "pageSize": 1}
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)

    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and isinstance(data.get("places"), list)

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="places.v1.searchText",
        label="Places API v1 (New) - Text Search",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url,
    )


def routes_compute_routes_v2(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Routes API v2.
    Endpoint: POST https://routes.googleapis.com/directions/v2:computeRoutes?key=...
    Requires: X-Goog-FieldMask
    """
    url = f"https://routes.googleapis.com/directions/v2:computeRoutes?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    headers["X-Goog-FieldMask"] = "routes.duration,routes.distanceMeters"

    body = {
        "origin": {"location": {"latLng": {"latitude": 37.419734, "longitude": -122.0827784}}},
        "destination": {"location": {"latLng": {"latitude": 37.4220, "longitude": -122.0841}}},
        "travelMode": "DRIVE",
    }
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)
    ok = resp.status_code == 200 and "routes" in (resp.text or "")

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="routes.v2.computeRoutes",
        label="Routes API v2 - computeRoutes",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def routes_compute_route_matrix_v2(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Routes API v2 - Route Matrix (modern Distance Matrix replacement).
    Endpoint: POST https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix?key=...
    Requires: X-Goog-FieldMask
    """
    url = f"https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    headers["X-Goog-FieldMask"] = "originIndex,destinationIndex,status,distanceMeters,duration"

    body = {
        "origins": [{"waypoint": {"location": {"latLng": {"latitude": 37.419734, "longitude": -122.0827784}}}}],
        "destinations": [{"waypoint": {"location": {"latLng": {"latitude": 37.4220, "longitude": -122.0841}}}}],
        "travelMode": "DRIVE",
    }
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)

    # This API can return a stream/array-like JSON. We accept any 200 without an error object.
    ok = resp.status_code == 200 and "error" not in (resp.text or "").lower()

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="routes.v2.computeRouteMatrix",
        label="Routes API v2 - computeRouteMatrix",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def geolocation_v1(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Geolocation API (JSON POST).
    Endpoint: POST https://www.googleapis.com/geolocation/v1/geolocate?key=...
    """
    url = f"https://www.googleapis.com/geolocation/v1/geolocate?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    body = {"considerIp": True}
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and "location" in data

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="geolocation.v1",
        label="Geolocation API v1",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def address_validation_v1(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Address Validation API.
    Endpoint: POST https://addressvalidation.googleapis.com/v1:validateAddress?key=...
    """
    url = f"https://addressvalidation.googleapis.com/v1:validateAddress?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    body = {"address": {"regionCode": "US", "addressLines": ["1600 Amphitheatre Pkwy, Mountain View, CA"]}}
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)
    ok = resp.status_code == 200 and "error" not in (resp.text or "").lower()

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="addressvalidation.v1",
        label="Address Validation API v1",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def air_quality_current_conditions_v1(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Air Quality API.
    Endpoint: POST https://airquality.googleapis.com/v1/currentConditions:lookup?key=...
    """
    url = f"https://airquality.googleapis.com/v1/currentConditions:lookup?key={ctx.api_key}"
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    body = {"location": {"latitude": 37.419734, "longitude": -122.0827784}}
    resp = client.post(url, headers=headers, json=body, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and "dateTime" in data

    poc = Poc("curl", curl_command(method="POST", url=url, headers=headers, json_body=body))
    return ProbeResult(
        probe_id="airquality.v1.currentConditions",
        label="Air Quality API v1 - currentConditions",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )


def aerial_view_lookup_video_metadata_v1(client: httpx.Client, ctx: ProbeContext) -> ProbeResult:
    """
    Aerial View API.
    Endpoint: GET https://aerialview.googleapis.com/v1/videos:lookupVideoMetadata?key=...&address=...
    """
    url = (
        "https://aerialview.googleapis.com/v1/videos:lookupVideoMetadata"
        f"?key={ctx.api_key}&address=600%20Montgomery%20St%2C%20San%20Francisco%2C%20CA%2094111"
    )
    headers = build_common_headers(referer=ctx.referer, origin=ctx.origin)
    resp = client.get(url, headers=headers, timeout=ctx.timeout_s)
    data = safe_json(resp)
    ok = resp.status_code == 200 and isinstance(data, dict) and ("state" in data or "video" in data)

    poc = Poc("curl", curl_command(method="GET", url=url, headers=headers))
    return ProbeResult(
        probe_id="aerialview.v1.lookupVideoMetadata",
        label="Aerial View API v1 - lookupVideoMetadata",
        status=ProbeStatus.PASS if ok else ProbeStatus.FAIL,
        why="OK" if ok else explain_failure(resp),
        poc=poc,
        http_status=resp.status_code,
        endpoint=url.split("?")[0],
    )

