"""Geospatial distance, neighborhood projection, and Porter dispatch fee math."""

import math
from typing import Dict, Tuple

EARTH_RADIUS_KM = 6371.0

NEIGHBORHOOD_PRESETS: Dict[str, Dict[str, float]] = {
    "central_hub": {
        "name": "Indiranagar Central",
        "lat": 12.9716,
        "lng": 77.6412,
    },
    "koramangala": {
        "name": "Koramangala 4th Block",
        "lat": 12.9352,
        "lng": 77.6245,
    },
    "mg_road": {
        "name": "MG Road / CBD",
        "lat": 12.9756,
        "lng": 77.6066,
    },
    "hsr_layout": {
        "name": "HSR Sector 2",
        "lat": 12.9121,
        "lng": 77.6446,
    },
    "whitefield": {
        "name": "Whitefield Tech Hub",
        "lat": 12.9698,
        "lng": 77.7500,
    },
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Return great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 2)


def relative_km_offset(
    origin_lat: float, origin_lng: float, target_lat: float, target_lng: float
) -> Tuple[float, float]:
    """Project target coordinates into local east/north km offsets for the SVG radar."""
    avg_lat_rad = math.radians((origin_lat + target_lat) / 2.0)
    dx_km = (target_lng - origin_lng) * 111.32 * math.cos(avg_lat_rad)
    dy_km = (target_lat - origin_lat) * 110.57
    return round(dx_km, 2), round(dy_km, 2)


def calculate_porter_dispatch(distance_km: float) -> Dict[str, int]:
    """Compute round-trip Porter inspection & delivery fee (VT) and pickup ETA (min).

    Covers two verified legs: Owner -> Borrower (pickup check) and Borrower -> Owner (return check).
    """
    clamped = max(0.2, distance_km)
    porter_fee_vt = max(8, round(6 + clamped * 2.2))
    eta_minutes = max(12, round(10 + clamped * 3.5))
    return {
        "porter_fee_vt": porter_fee_vt,
        "eta_minutes": eta_minutes,
    }
