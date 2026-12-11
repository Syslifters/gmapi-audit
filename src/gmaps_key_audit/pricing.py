from __future__ import annotations

from typing import Dict, Optional

from .models import PricingInfo

PRICING_SOURCE_URL = "https://developers.google.com/maps/billing-and-pricing/pricing"
# Hardcoded from Google's official pricing list ("Cap - 100,000" tier).
PRICING_AS_OF = "2026-12-10"

_CLOUD = "https://cloud.google.com/pricing/list"
_GEMINI = "https://ai.google.dev/gemini-api/docs/pricing"

_P = PricingInfo

# Probe id -> pricing. Prices are USD in the lowest paid ("Cap - 100,000") tier.
PRICING: Dict[str, PricingInfo] = {
    # Maps
    "staticmaps": _P("Static Maps", 2.00, "1k", "10k / mo"),
    "streetview": _P("Static Street View", 7.00, "1k", "10k / mo"),
    "streetviewmeta": _P("Street View Metadata", None, "1k", "unlimited",
                         "Free, but confirms the Street View Static API is enabled."),
    "mapsjs": _P("Dynamic Maps", 7.00, "1k loads", "10k / mo"),
    "embed": _P("Embed", None, "1k", "unlimited"),
    "elevation": _P("Elevation", 5.00, "1k", "5k / mo"),
    "timezone": _P("Time Zone", 5.00, "1k", "10k / mo"),
    "geocode": _P("Geocoding", 5.00, "1k", "10k / mo"),
    "geocodev4beta": _P("Geocoding", 5.00, "1k", "10k / mo", "Same SKU, newer geocode.googleapis.com v4beta surface."),
    "geolocation": _P("Geolocation", 5.00, "1k", "10k / mo"),
    "addressvalidation": _P("Address Validation Pro", 17.00, "1k", "5k / mo"),
    "aerialview": _P("Aerial View", 16.00, "1k", "5k / mo"),
    # Places
    "places": _P("Places API Text Search Pro", 32.00, "1k", "5k / mo",
                 "SKU depends on the requested field mask; this probe requests Pro fields."),
    "placesv1autocomplete": _P("Autocomplete Requests", 2.83, "1k", "10k / mo"),
    "placestextsearch": _P("Places - Text Search (Legacy)", 32.00, "1k", "5k / mo"),
    "placesnearby": _P("Places - Nearby Search (Legacy)", 32.00, "1k", "5k / mo"),
    "placesautocomplete": _P("Autocomplete - Per Request (Legacy)", 2.83, "1k", "10k / mo"),
    # Routes / Roads
    "directions": _P("Directions (Legacy)", 5.00, "1k", "10k / mo"),
    "distancematrix": _P("Distance Matrix (Legacy)", 5.00, "1k elements", "10k / mo"),
    "routes": _P("Compute Routes Essentials", 5.00, "1k", "10k / mo"),
    "routematrix": _P("Compute Route Matrix Essentials", 5.00, "1k elements", "10k / mo"),
    "roadsnearest": _P("Roads - Nearest Road", 10.00, "1k", "5k / mo"),
    "roadssnap": _P("Roads - Route Traveled", 10.00, "1k", "5k / mo"),
    "speedlimits": _P("Roads - Speed Limits", 20.00, "1k", "5k / mo", "Requires an Asset Tracking license."),
    # Environment
    "airquality": _P("Air Quality Usage", 5.00, "1k", "10k / mo"),
    "pollen": _P("Pollen Usage", 10.00, "1k", "5k / mo"),
    "weather": _P("Weather Usage Essentials", 0.15, "1k", "10k / mo"),
    "solar": _P("Solar API Building Insights", 10.00, "1k", "10k / mo",
                "Data Layers on the same API cost $75 / 1k."),
    # Tiles
    "maptiles2d": _P("Map Tiles API: 2D Map Tiles", 0.60, "1k", "100k / mo"),
    "streetviewtiles": _P("Map Tiles API: Street View Tiles", 2.00, "1k", "100k / mo"),
    "maptiles3d": _P("Map Tiles API: Photorealistic 3D Tiles", 6.00, "1k root req.", "1k / mo"),
    # Gemini
    "gemini": _P("Gemini API", None, "", "-",
                 "Listing is free; generateContent is billed per token on paid projects.", _GEMINI, "per token"),
    "geminifiles": _P("Gemini API", None, "", "-", "Data exposure rather than cost.", _GEMINI, "data exposure"),
    "geminicache": _P("Gemini API", None, "", "-", "Data exposure rather than cost.", _GEMINI, "data exposure"),
    # Other Google APIs
    "translate": _P("Cloud Translation", 20.00, "1M chars", "500k chars / mo", source=_CLOUD),
    "vision": _P("Cloud Vision (label detection)", 1.50, "1k units", "1k units / mo", source=_CLOUD),
    "language": _P("Natural Language (sentiment)", 1.00, "1k units", "5k units / mo", source=_CLOUD),
    "youtube": _P("YouTube Data API v3", None, "", "10k quota units / day",
                  "Free, but quota exhaustion breaks the owner's integrations.", label="quota"),
}


def pricing_for_probe(probe_id: str) -> Optional[PricingInfo]:
    return PRICING.get(probe_id)
