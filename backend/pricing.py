"""Rental pricing engine (hourly/daily with smart day-cap) & escrow token calculator."""

import math
from typing import Dict

DAMAGE_TIERS: Dict[str, Dict[str, object]] = {
    "NONE": {
        "label": "Spotless Match — Zero Damage",
        "ratio": 0.0,
        "description": "Exact item & all accessories returned in baseline condition.",
    },
    "MINOR_COSMETIC": {
        "label": "Minor Cosmetic Wear",
        "ratio": 0.15,
        "description": "Light surface scuff or smudge beyond normal wear; fully functional.",
    },
    "MISSING_ACCESSORY": {
        "label": "Missing Accessory / Part",
        "ratio": 0.30,
        "description": "Item works, but a bundled cable, cap, battery, or case item is missing.",
    },
    "MODERATE_FUNCTIONAL": {
        "label": "Moderate Functional Damage",
        "ratio": 0.55,
        "description": "Requires repair or calibration before next rental.",
    },
    "MAJOR_DAMAGE": {
        "label": "Major Damage",
        "ratio": 0.85,
        "description": "Significant physical or mechanical impairment.",
    },
    "TOTAL_LOSS": {
        "label": "Total Loss / Wrong Item Swap",
        "ratio": 1.0,
        "description": "Unusable, lost, or failed exact-item return verification.",
    },
}


def calculate_rental_quote(
    hourly_rate: int,
    daily_rate: int,
    base_deposit_vt: int,
    duration_unit: str,
    duration_value: int,
    porter_fee_vt: int,
    borrower_trust_score: int = 90,
) -> Dict[str, object]:
    """Calculate rental fee with automatic Smart Day Cap and trust-adjusted token escrow."""
    if duration_unit not in ("hours", "days"):
        raise ValueError("duration_unit must be 'hours' or 'days'")
    if duration_value < 1:
        raise ValueError("duration_value must be at least 1")

    smart_cap_applied = False
    smart_savings_vt = 0

    if duration_unit == "hours":
        raw_hourly_total = hourly_rate * duration_value
        equiv_days = max(1, math.ceil(duration_value / 24.0))
        daily_cap_total = daily_rate * equiv_days
        if raw_hourly_total > daily_cap_total:
            rental_fee_vt = daily_cap_total
            smart_cap_applied = True
            smart_savings_vt = raw_hourly_total - daily_cap_total
        else:
            rental_fee_vt = raw_hourly_total
        total_hours = duration_value
    else:
        rental_fee_vt = daily_rate * duration_value
        total_hours = duration_value * 24

    # High-trust borrowers earn a 15% token lock reduction while retaining strong owner cover.
    trust_discount_applied = borrower_trust_score >= 95
    if trust_discount_applied:
        escrow_token_vt = max(10, round(base_deposit_vt * 0.85))
        trust_discount_vt = max(0, base_deposit_vt - escrow_token_vt)
    else:
        escrow_token_vt = max(10, base_deposit_vt)
        trust_discount_vt = 0

    total_upfront_vt = rental_fee_vt + porter_fee_vt + escrow_token_vt
    return {
        "duration_unit": duration_unit,
        "duration_value": duration_value,
        "total_hours": total_hours,
        "rental_fee_vt": rental_fee_vt,
        "porter_fee_vt": porter_fee_vt,
        "base_deposit_vt": base_deposit_vt,
        "escrow_token_vt": escrow_token_vt,
        "total_upfront_vt": total_upfront_vt,
        "smart_cap_applied": smart_cap_applied,
        "smart_savings_vt": smart_savings_vt,
        "trust_discount_applied": trust_discount_applied,
        "trust_discount_vt": trust_discount_vt,
    }


def recommended_damage_award(escrow_token_vt: int, damage_severity: str) -> int:
    """Compute recommended token compensation to Owner for a Porter-verified damage tier."""
    tier = DAMAGE_TIERS.get(damage_severity)
    if not tier:
        raise ValueError(f"Unsupported damage_severity: {damage_severity}")
    ratio = float(tier["ratio"])
    if ratio <= 0.0:
        return 0
    return min(escrow_token_vt, max(1, round(escrow_token_vt * ratio)))
