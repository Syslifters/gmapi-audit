from __future__ import annotations

from typing import List

from .base import Probe
from .legacy import (
    directions,
    distance_matrix,
    geocoding,
    static_maps,
    street_view_static,
)
from .modern import places_search_text_v1, routes_compute_route_matrix_v2, routes_compute_routes_v2
from .modern import (
    address_validation_v1,
    aerial_view_lookup_video_metadata_v1,
    air_quality_current_conditions_v1,
    geolocation_v1,
)
from .modern import (
    geocoding_v4beta_address,
    gemini_list_models_v1beta,
    map_tiles_2d_roadmap,
    street_view_tiles_thumbnail,
)


def all_probes() -> List[Probe]:
    """
    Important: "modern for every API" means:
    - If Google provides a modern endpoint, we probe it.
    - If the product is legacy-only, we probe the legacy endpoint.
    """
    return [
        Probe("staticmaps", "Static Maps", static_maps),
        Probe("streetview", "Street View Static", street_view_static),
        Probe("geocode", "Geocoding", geocoding),
        Probe("geocodev4beta", "Geocoding (v4beta)", geocoding_v4beta_address),
        Probe("directions", "Directions", directions),
        Probe("distancematrix", "Distance Matrix (legacy)", distance_matrix),
        Probe("maptiles2d", "Map Tiles (2D)", map_tiles_2d_roadmap),
        Probe("streetviewtiles", "Street View Tiles", street_view_tiles_thumbnail),
        # Modern equivalents / modern products:
        Probe("routes", "Routes (computeRoutes)", routes_compute_routes_v2),
        Probe("routematrix", "Route Matrix (computeRouteMatrix)", routes_compute_route_matrix_v2),
        Probe("places", "Places v1 (New)", places_search_text_v1),
        Probe("geolocation", "Geolocation", geolocation_v1),
        Probe("addressvalidation", "Address Validation", address_validation_v1),
        Probe("airquality", "Air Quality", air_quality_current_conditions_v1),
        Probe("aerialview", "Aerial View", aerial_view_lookup_video_metadata_v1),
        Probe("gemini", "Gemini API", gemini_list_models_v1beta),
    ]


def probe_ids() -> List[str]:
    return [p.probe_id for p in all_probes()]

