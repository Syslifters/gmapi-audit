"""
All probes, grouped by category.

Probe ids are stable: they are used by `--only` and as pricing keys.
Where Google offers both a modern and a legacy surface, both are probed because
they are enabled independently in a project.
"""
from __future__ import annotations

import json
from typing import Any, List

import httpx

from ..http import curl_command, request_headers, safe_json, sh_quote
from ..models import Poc, ProbeContext
from .base import Outcome, Probe, is_image, json_has, json_list_count, legacy_ok

MAPS_API = "https://maps.googleapis.com/maps/api"
TILE_API = "https://tile.googleapis.com/v1"

# 1x1 transparent PNG, used as Vision input so the probe is tiny.
_PIXEL_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


# ---- multi-step / special probes --------------------------------------------


def _tile_session_body(map_type: str) -> dict:
    return {"mapType": map_type, "language": "en-US", "region": "US"}


def _tile_run(map_type: str, path: str, check):
    """Map Tiles API: createSession -> GET resource with the session token."""

    def run(client: httpx.Client, ctx: ProbeContext) -> Outcome:
        from ..http import poc_headers

        hdrs = request_headers(poc_headers(referer=ctx.referer, origin=ctx.origin))
        sess = client.post(
            f"{TILE_API}/createSession?key={ctx.api_key}",
            headers=hdrs,
            json=_tile_session_body(map_type),
            timeout=ctx.timeout_s,
        )
        data = safe_json(sess)
        token = data.get("session") if isinstance(data, dict) else None
        if sess.status_code != 200 or not isinstance(token, str) or not token:
            return Outcome(False, response=sess)
        resp = client.get(f"{TILE_API}/{path}session={token}&key={ctx.api_key}", headers=hdrs, timeout=ctx.timeout_s)
        res = check(resp, safe_json(resp))
        if res is False:
            return Outcome(False, response=resp)
        return Outcome(True, res if isinstance(res, str) else "OK", resp)

    return run


def _tile_poc(map_type: str, path: str, output: str = ""):
    """Self-contained shell PoC: create a fresh session, then fetch the resource."""

    def poc(ctx: ProbeContext) -> Poc:
        from ..http import poc_headers

        hdrs = poc_headers(referer=ctx.referer, origin=ctx.origin)
        hdr_args = "".join(f" -H {sh_quote(f'{k}: {v}')}" for k, v in hdrs.items())
        body = sh_quote(json.dumps(_tile_session_body(map_type), separators=(",", ":")))
        create = (
            f"curl -sS -X POST{hdr_args} -H 'Content-Type: application/json' --data {body}"
            f" '{TILE_API}/createSession?key={ctx.api_key}'"
        )
        extract = "python3 -c 'import sys,json;print(json.load(sys.stdin)[\"session\"])'"
        out = f" -o {output} -w '%{{http_code}} %{{content_type}}\\n'" if output else " -i"
        fetch = f'curl -sS{out}{hdr_args} "{TILE_API}/{path}session=$S&key={ctx.api_key}"'
        step1 = f"S=$({create} | {extract})"

        # Readable variant: one option per line.
        create_ml = curl_command(
            method="POST", url=f"{TILE_API}/createSession?key={ctx.api_key}", headers=hdrs,
            json_body=_tile_session_body(map_type), multiline=True,
        ).replace("curl -sS -i", "curl -sS", 1)
        fetch_ml = curl_command(
            method="GET", url="__URL__", headers=hdrs, output_file=output or None, multiline=True
        ).replace(sh_quote("__URL__"), f'"{TILE_API}/{path}session=$S&key={ctx.api_key}"')
        pretty = f"S=$({create_ml} \\\n  | {extract})\n{fetch_ml}"
        return Poc("shell", f"{step1} && {fetch}", pretty)

    return poc


def _mapsjs_poc(ctx: ProbeContext) -> Poc:
    html = (
        '<div id="map" style="height:100vh"></div>\n'
        "<script>function initMap(){new google.maps.Map(map,{center:{lat:48.2082,lng:16.3738},zoom:12})}\n"
        "window.gm_authFailure=()=>document.body.prepend('gm_authFailure: key rejected')</script>\n"
        f'<script async src="https://maps.googleapis.com/maps/api/js?key={ctx.api_key}&callback=initMap"></script>'
    )
    return Poc("html", html.replace("\n", ""), html)


def _solar_ok(resp: httpx.Response, data: Any):
    if resp.status_code == 200 and isinstance(data, dict) and "name" in data:
        return "OK (building insights returned)."
    if resp.status_code == 404 and "not found" in (resp.text or "").lower():
        return "OK (API reachable; no building at test location)."
    return False


def _route_matrix_ok(resp: httpx.Response, data: Any) -> bool:
    # Returns a JSON array of elements; any 200 without an error object counts.
    return resp.status_code == 200 and isinstance(data, list)


# ---- catalog ----------------------------------------------------------------

LATLNG_GOOGLEPLEX = {"latitude": 37.419734, "longitude": -122.0827784}
LATLNG_GOOGLEPLEX_2 = {"latitude": 37.4220, "longitude": -122.0841}

PROBES: List[Probe] = [
    # ---------------- Maps
    Probe("staticmaps", "Static Maps", "Maps", f"{MAPS_API}/staticmap",
          params="center=45%2C10&zoom=7&size=400x400", check=is_image, image=True,
          docs="https://developers.google.com/maps/documentation/maps-static"),
    Probe("streetview", "Street View Static", "Maps", f"{MAPS_API}/streetview",
          params="size=400x400&location=40.720032,-73.988354&fov=90&heading=235&pitch=10", check=is_image, image=True,
          docs="https://developers.google.com/maps/documentation/streetview"),
    Probe("streetviewmeta", "Street View Metadata", "Maps", f"{MAPS_API}/streetview/metadata",
          params="location=40.720032,-73.988354", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/streetview/metadata"),
    Probe("mapsjs", "Maps JavaScript API", "Maps", "https://maps.googleapis.com/maps/api/js",
          manual=True, custom_poc=_mapsjs_poc,
          impact="Key is only validated in the browser. Host the HTML PoC on an allowed origin and check for gm_authFailure.",
          docs="https://developers.google.com/maps/documentation/javascript"),
    Probe("embed", "Maps Embed API", "Maps", "https://www.google.com/maps/embed/v1/place",
          params="q=Eiffel+Tower",
          check=lambda r, d: r.status_code == 200 and "rejected your request" not in (r.text or "").lower(),
          docs="https://developers.google.com/maps/documentation/embed"),
    Probe("elevation", "Elevation", "Maps", f"{MAPS_API}/elevation/json",
          params="locations=39.7391536,-104.9847034", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/elevation"),
    Probe("timezone", "Time Zone", "Maps", f"{MAPS_API}/timezone/json",
          params="location=39.6034810,-119.6822510&timestamp=1331161200", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/timezone"),
    Probe("geocode", "Geocoding", "Maps", f"{MAPS_API}/geocode/json",
          params="latlng=40,30", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/geocoding"),
    Probe("geocodev4beta", "Geocoding v4beta", "Maps", "https://geocode.googleapis.com/v4beta/geocode/address",
          params="addressQuery=1600+Amphitheatre+Parkway,+Mountain+View,+CA&regionCode=US&languageCode=en",
          check=json_has("results", "geocode"),
          docs="https://developers.google.com/maps/documentation/geocoding/reference/rest/v4beta/geocode.address/geocodeAddress"),
    Probe("geolocation", "Geolocation", "Maps", "https://www.googleapis.com/geolocation/v1/geolocate",
          method="POST", body={"considerIp": True}, check=json_has("location"),
          docs="https://developers.google.com/maps/documentation/geolocation"),
    Probe("addressvalidation", "Address Validation", "Maps", "https://addressvalidation.googleapis.com/v1:validateAddress",
          method="POST", body={"address": {"regionCode": "US", "addressLines": ["1600 Amphitheatre Pkwy, Mountain View, CA"]}},
          check=json_has("result"),
          docs="https://developers.google.com/maps/documentation/address-validation"),
    Probe("aerialview", "Aerial View", "Maps", "https://aerialview.googleapis.com/v1/videos:lookupVideoMetadata",
          params="address=600%20Montgomery%20St%2C%20San%20Francisco%2C%20CA%2094111",
          check=json_has("state", "video", "metadata"),
          docs="https://developers.google.com/maps/documentation/aerial-view"),
    # ---------------- Places
    Probe("places", "Places Text Search (New)", "Places", "https://places.googleapis.com/v1/places:searchText",
          method="POST", key_in_header=True,
          headers={"X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location"},
          body={"textQuery": "Museum of Contemporary Art Australia", "pageSize": 1}, check=json_has("places"),
          docs="https://developers.google.com/maps/documentation/places/web-service/text-search"),
    Probe("placesv1autocomplete", "Places Autocomplete (New)", "Places", "https://places.googleapis.com/v1/places:autocomplete",
          method="POST", key_in_header=True, body={"input": "pizza in New York"}, check=json_has(),
          docs="https://developers.google.com/maps/documentation/places/web-service/place-autocomplete"),
    Probe("placestextsearch", "Places Text Search (legacy)", "Places", f"{MAPS_API}/place/textsearch/json",
          params="query=museum+in+sydney", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/places/web-service/legacy/search-text"),
    Probe("placesnearby", "Places Nearby Search (legacy)", "Places", f"{MAPS_API}/place/nearbysearch/json",
          params="location=-33.8670522,151.1957362&radius=500", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/places/web-service/legacy/search-nearby"),
    Probe("placesautocomplete", "Places Autocomplete (legacy)", "Places", f"{MAPS_API}/place/autocomplete/json",
          params="input=Vict", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/places/web-service/legacy/autocomplete"),
    # ---------------- Routes & Roads
    Probe("directions", "Directions (legacy)", "Routes", f"{MAPS_API}/directions/json",
          params="origin=Disneyland&destination=Universal+Studios+Hollywood", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/directions"),
    Probe("distancematrix", "Distance Matrix (legacy)", "Routes", f"{MAPS_API}/distancematrix/json",
          params="units=metric&origins=40.6655101,-73.8918897&destinations=40.6905615,-73.9976592", check=legacy_ok,
          docs="https://developers.google.com/maps/documentation/distance-matrix"),
    Probe("routes", "Routes: computeRoutes", "Routes", "https://routes.googleapis.com/directions/v2:computeRoutes",
          method="POST", headers={"X-Goog-FieldMask": "routes.duration,routes.distanceMeters"},
          body={"origin": {"location": {"latLng": LATLNG_GOOGLEPLEX}},
                "destination": {"location": {"latLng": LATLNG_GOOGLEPLEX_2}}, "travelMode": "DRIVE"},
          check=json_has("routes"),
          docs="https://developers.google.com/maps/documentation/routes"),
    Probe("routematrix", "Routes: computeRouteMatrix", "Routes", "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix",
          method="POST", headers={"X-Goog-FieldMask": "originIndex,destinationIndex,status,distanceMeters,duration"},
          body={"origins": [{"waypoint": {"location": {"latLng": LATLNG_GOOGLEPLEX}}}],
                "destinations": [{"waypoint": {"location": {"latLng": LATLNG_GOOGLEPLEX_2}}}], "travelMode": "DRIVE"},
          check=_route_matrix_ok,
          docs="https://developers.google.com/maps/documentation/routes/compute_route_matrix"),
    Probe("roadsnearest", "Roads: Nearest Roads", "Routes", "https://roads.googleapis.com/v1/nearestRoads",
          params="points=60.170880,24.942795", check=json_has(),
          docs="https://developers.google.com/maps/documentation/roads/nearest"),
    Probe("roadssnap", "Roads: Snap to Roads", "Routes", "https://roads.googleapis.com/v1/snapToRoads",
          params="path=-35.27801,149.12958%7C-35.28032,149.12907", check=json_has(),
          docs="https://developers.google.com/maps/documentation/roads/snap"),
    Probe("speedlimits", "Roads: Speed Limits", "Routes", "https://roads.googleapis.com/v1/speedLimits",
          params="path=38.75807927603043,-9.03741754643809", check=json_has("speedLimits", "snappedPoints"),
          docs="https://developers.google.com/maps/documentation/roads/speed-limits"),
    # ---------------- Environment
    Probe("airquality", "Air Quality", "Environment", "https://airquality.googleapis.com/v1/currentConditions:lookup",
          method="POST", body={"location": LATLNG_GOOGLEPLEX}, check=json_has("dateTime"),
          docs="https://developers.google.com/maps/documentation/air-quality"),
    Probe("pollen", "Pollen", "Environment", "https://pollen.googleapis.com/v1/forecast:lookup",
          params="location.latitude=32.32&location.longitude=35.32&days=1", check=json_has("dailyInfo", "regionCode"),
          docs="https://developers.google.com/maps/documentation/pollen"),
    Probe("weather", "Weather", "Environment", "https://weather.googleapis.com/v1/currentConditions:lookup",
          params="location.latitude=37.4220&location.longitude=-122.0841", check=json_has(),
          docs="https://developers.google.com/maps/documentation/weather"),
    Probe("solar", "Solar: Building Insights", "Environment", "https://solar.googleapis.com/v1/buildingInsights:findClosest",
          params="location.latitude=37.4450&location.longitude=-122.1390", check=_solar_ok,
          docs="https://developers.google.com/maps/documentation/solar"),
    # ---------------- Tiles
    Probe("maptiles2d", "Map Tiles: 2D roadmap", "Tiles", f"{TILE_API}/2dtiles/0/0/0",
          custom_run=_tile_run("roadmap", "2dtiles/0/0/0?", is_image),
          custom_poc=_tile_poc("roadmap", "2dtiles/0/0/0?", output="maptiles2d.png"),
          docs="https://developers.google.com/maps/documentation/tile/roadmap"),
    Probe("streetviewtiles", "Map Tiles: Street View", "Tiles", f"{TILE_API}/streetview/metadata",
          custom_run=_tile_run("streetview", "streetview/metadata?lat=47.62066&lng=-122.34923&radius=50&", json_has("panoId")),
          custom_poc=_tile_poc("streetview", "streetview/metadata?lat=47.62066&lng=-122.34923&radius=50&"),
          docs="https://developers.google.com/maps/documentation/tile/streetview"),
    Probe("maptiles3d", "Map Tiles: Photorealistic 3D", "Tiles", f"{TILE_API}/3dtiles/root.json",
          check=json_has("root", "asset"),
          docs="https://developers.google.com/maps/documentation/tile/3d-tiles"),
    # ---------------- Gemini
    Probe("gemini", "Gemini: list models", "Gemini", "https://generativelanguage.googleapis.com/v1beta/models",
          check=json_list_count("models", "model(s)"), high_risk=True,
          impact="Key can call Gemini (billable LLM usage on the owner's project).",
          docs="https://trufflesecurity.com/blog/google-api-keys-werent-secrets-but-then-gemini-changed-the-rules"),
    Probe("geminifiles", "Gemini: uploaded files", "Gemini", "https://generativelanguage.googleapis.com/v1beta/files",
          check=json_list_count("files", "file(s)"), high_risk=True,
          impact="Key can list and download files uploaded to Gemini by the project.",
          docs="https://ai.google.dev/api/files"),
    Probe("geminicache", "Gemini: cached contents", "Gemini", "https://generativelanguage.googleapis.com/v1beta/cachedContents",
          check=json_list_count("cachedContents", "cached content(s)"), high_risk=True,
          impact="Key can read the project's cached prompts/context.",
          docs="https://ai.google.dev/api/caching"),
    # ---------------- Other Google APIs commonly enabled in the same project
    Probe("translate", "Cloud Translation v2", "Other", "https://translation.googleapis.com/language/translate/v2",
          params="q=hello&target=de", check=json_has("data"),
          docs="https://cloud.google.com/translate/docs/reference/rest/v2/translate"),
    Probe("vision", "Cloud Vision", "Other", "https://vision.googleapis.com/v1/images:annotate",
          method="POST",
          body={"requests": [{"image": {"content": _PIXEL_PNG}, "features": [{"type": "LABEL_DETECTION", "maxResults": 1}]}]},
          check=json_has("responses"),
          docs="https://cloud.google.com/vision/docs/reference/rest/v1/images/annotate"),
    Probe("language", "Cloud Natural Language", "Other", "https://language.googleapis.com/v1/documents:analyzeSentiment",
          method="POST", body={"document": {"type": "PLAIN_TEXT", "content": "hello world"}},
          check=json_has("documentSentiment"),
          docs="https://cloud.google.com/natural-language/docs/reference/rest/v1/documents/analyzeSentiment"),
    Probe("youtube", "YouTube Data v3", "Other", "https://www.googleapis.com/youtube/v3/videos",
          params="part=id&id=jNQXAC9IVRw", check=json_has("items"),
          docs="https://developers.google.com/youtube/v3/docs/videos/list"),
]

CATEGORIES = ["Maps", "Places", "Routes", "Environment", "Tiles", "Gemini", "Other"]
