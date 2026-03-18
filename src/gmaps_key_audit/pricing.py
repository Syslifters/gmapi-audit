from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


PRICING_SOURCE_URL = "https://developers.google.com/maps/billing-and-pricing/pricing"
# Hardcoded from Google's official pricing list.
PRICING_AS_OF = "2026-03-18"


@dataclass(frozen=True)
class PricingInfo:
    sku: str
    unit: str
    free_cap: str
    tier_cap_100k_usd_per_1k: Optional[float]
    notes: str = ""


# Probe id -> pricing mapping
# Values are based on the "Cap - 100,000" price tier when present.
PRICING: Dict[str, PricingInfo] = {
    "staticmaps": PricingInfo(
        sku="Static Maps",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=2.00,
    ),
    "streetview": PricingInfo(
        sku="Static Street View",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=7.00,
    ),
    "geocode": PricingInfo(
        sku="Geocoding",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
        notes="Geocoding appears under Places API (New) in the global pricing list.",
    ),
    "geocodev4beta": PricingInfo(
        sku="Geocoding",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
        notes="Same Geocoding SKU; this probe uses the newer geocode.googleapis.com v4beta surface.",
    ),
    "directions": PricingInfo(
        sku="Directions (Legacy)",
        unit="per 1,000 requests",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
    ),
    "distancematrix": PricingInfo(
        sku="Distance Matrix (Legacy)",
        unit="per 1,000 elements",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
    ),
    "routes": PricingInfo(
        sku="Routes: Compute Routes Essentials",
        unit="per 1,000 requests",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
        notes="This probe uses a basic route request (Essentials-like).",
    ),
    "routematrix": PricingInfo(
        sku="Routes: Compute Route Matrix Essentials",
        unit="per 1,000 elements",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
        notes="Route Matrix bills per element; this probe requests 1 element.",
    ),
    "places": PricingInfo(
        sku="Places API Text Search Pro (New)",
        unit="per 1,000 requests",
        free_cap="5,000 / month",
        tier_cap_100k_usd_per_1k=32.00,
        notes="This tool requests multiple fields; SKU depends on fields/features. Price shown is Text Search Pro (Cap-100k tier).",
    ),
    "geolocation": PricingInfo(
        sku="Geolocation",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
    ),
    "addressvalidation": PricingInfo(
        sku="Address Validation Pro",
        unit="per 1,000 requests",
        free_cap="5,000 / month",
        tier_cap_100k_usd_per_1k=17.00,
    ),
    "airquality": PricingInfo(
        sku="Air Quality Usage",
        unit="per 1,000 events",
        free_cap="10,000 / month",
        tier_cap_100k_usd_per_1k=5.00,
    ),
    "aerialview": PricingInfo(
        sku="Aerial View",
        unit="per 1,000 events",
        free_cap="5,000 / month",
        tier_cap_100k_usd_per_1k=16.00,
    ),
    "maptiles2d": PricingInfo(
        sku="Map Tiles API: 2D Map Tiles",
        unit="per 1,000 events",
        free_cap="100,000 / month",
        tier_cap_100k_usd_per_1k=0.60,
        notes="Pricing table for this SKU uses a 1,000,000 tier; value shown is the cap tier price.",
    ),
    "streetviewtiles": PricingInfo(
        sku="Map Tiles API: Street View Tiles",
        unit="per 1,000 events",
        free_cap="100,000 / month",
        tier_cap_100k_usd_per_1k=2.00,
        notes="Pricing table for this SKU uses a 1,000,000 tier; value shown is the cap tier price.",
    ),
}


def pricing_for_probe(probe_id: str) -> Optional[PricingInfo]:
    return PRICING.get(probe_id)

