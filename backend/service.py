"""Core business logic for RelayVault lending, Porter verification, and token escrow."""

import json
import math
import random
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend.db import compute_item_dna_hash
from backend.geo import (
    NEIGHBORHOOD_PRESETS,
    calculate_porter_dispatch,
    haversine_km,
    relative_km_offset,
)
from backend.ledger import append_ledger_entry, utc_now_iso, verify_ledger_chain
from backend.pricing import DAMAGE_TIERS, calculate_rental_quote, recommended_damage_award


class ServiceError(Exception):
    """Domain error carrying an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _parse_iso(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _format_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _new_pin() -> str:
    return f"{random.randint(1000, 9999)}"


def _new_seal_tag() -> str:
    return f"RV-SEAL-{random.randint(1000, 9999)}"


def _serialize_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "handle": row["handle"],
        "role": row["role"],
        "avatar_color": row["avatar_color"],
        "lat": row["lat"],
        "lng": row["lng"],
        "neighborhood": row["neighborhood"],
        "token_balance": row["token_balance"],
        "escrow_locked": row["escrow_locked"],
        "trust_score": row["trust_score"],
        "completed_lends": row["completed_lends"],
        "completed_borrows": row["completed_borrows"],
        "porter_verifications": row["porter_verifications"],
        "created_at": row["created_at"],
    }


def _require_user(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row:
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        raise ServiceError(f"User '{user_id}' not found.", 404)
    return user


def _require_item(conn: sqlite3.Connection, item_id: str) -> sqlite3.Row:
    item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        raise ServiceError(f"Item '{item_id}' not found.", 404)
    return item


def _require_booking(conn: sqlite3.Connection, booking_id: str) -> sqlite3.Row:
    booking = conn.execute(
        "SELECT * FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if not booking:
        raise ServiceError(f"Booking '{booking_id}' not found.", 404)
    return booking


def _serialize_item(
    row: sqlite3.Row,
    owner: sqlite3.Row,
    origin_lat: float,
    origin_lng: float,
) -> Dict[str, Any]:
    dist_km = haversine_km(origin_lat, origin_lng, row["lat"], row["lng"])
    dx_km, dy_km = relative_km_offset(origin_lat, origin_lng, row["lat"], row["lng"])
    dispatch = calculate_porter_dispatch(dist_km)
    return {
        "id": row["id"],
        "owner_id": row["owner_id"],
        "owner_name": owner["name"],
        "owner_handle": owner["handle"],
        "owner_trust_score": owner["trust_score"],
        "owner_lends": owner["completed_lends"],
        "title": row["title"],
        "category": row["category"],
        "description": row["description"],
        "serial_masked": row["serial_masked"],
        "item_dna_hash": row["item_dna_hash"],
        "hourly_rate": row["hourly_rate"],
        "daily_rate": row["daily_rate"],
        "replacement_value": row["replacement_value"],
        "security_token_deposit": row["security_token_deposit"],
        "min_hours": row["min_hours"],
        "max_days": row["max_days"],
        "lat": row["lat"],
        "lng": row["lng"],
        "neighborhood": row["neighborhood"],
        "distance_km": dist_km,
        "dx_km": dx_km,
        "dy_km": dy_km,
        "porter_fee_vt": dispatch["porter_fee_vt"],
        "eta_minutes": dispatch["eta_minutes"],
        "condition_grade": row["condition_grade"],
        "baseline_health_score": row["baseline_health_score"],
        "checklist": json.loads(row["checklist_json"]),
        "accent_color": row["accent_color"],
        "icon_key": row["icon_key"],
        "photo_data": row["photo_data"],
        "is_available": bool(row["is_available"]),
        "total_rentals": row["total_rentals"],
        "rating": row["rating"],
        "created_at": row["created_at"],
    }


def _serialize_inspection(row: sqlite3.Row, porter_name: str) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "booking_id": row["booking_id"],
        "porter_id": row["porter_id"],
        "porter_name": porter_name,
        "stage": row["stage"],
        "serial_verified": bool(row["serial_verified"]),
        "exact_item_match": bool(row["exact_item_match"]),
        "seal_tag": row["seal_tag"],
        "checklist_results": json.loads(row["checklist_results_json"]),
        "health_score": row["health_score"],
        "damage_severity": row["damage_severity"],
        "recommended_deduction": row["recommended_deduction"],
        "actual_deduction": row["actual_deduction"],
        "evidence_photo_data": row["evidence_photo_data"],
        "notes": row["notes"],
        "created_at": row["created_at"],
    }


def _serialize_booking(conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
    item = conn.execute("SELECT * FROM items WHERE id = ?", (row["item_id"],)).fetchone()
    borrower = conn.execute(
        "SELECT id, name, handle, trust_score, neighborhood FROM users WHERE id = ?",
        (row["borrower_id"],),
    ).fetchone()
    owner = conn.execute(
        "SELECT id, name, handle, trust_score, neighborhood FROM users WHERE id = ?",
        (row["owner_id"],),
    ).fetchone()
    porter = None
    if row["porter_id"]:
        porter = conn.execute(
            "SELECT id, name, handle, porter_verifications FROM users WHERE id = ?",
            (row["porter_id"],),
        ).fetchone()

    inspections_rows = conn.execute(
        "SELECT * FROM inspection_reports WHERE booking_id = ? ORDER BY created_at ASC",
        (row["id"],),
    ).fetchall()
    inspections: List[Dict[str, Any]] = []
    for ins in inspections_rows:
        p = conn.execute(
            "SELECT name FROM users WHERE id = ?", (ins["porter_id"],)
        ).fetchone()
        inspections.append(_serialize_inspection(ins, p["name"] if p else "Porter"))

    remaining_seconds = None
    if row["status"] in ("ACTIVE_RENTAL", "RETURN_REQUESTED") and row["due_at"]:
        now_dt = datetime.now(timezone.utc)
        due_dt = _parse_iso(row["due_at"])
        remaining_seconds = int((due_dt - now_dt).total_seconds())

    return {
        "id": row["id"],
        "item_id": row["item_id"],
        "item_title": item["title"] if item else "Unknown Item",
        "item_category": item["category"] if item else "",
        "item_serial_masked": item["serial_masked"] if item else "",
        "item_dna_hash": item["item_dna_hash"] if item else "",
        "item_checklist": json.loads(item["checklist_json"]) if item else [],
        "item_baseline_health": item["baseline_health_score"] if item else 100,
        "item_hourly_rate": item["hourly_rate"] if item else 0,
        "item_daily_rate": item["daily_rate"] if item else 0,
        "item_neighborhood": item["neighborhood"] if item else "",
        "item_accent_color": item["accent_color"] if item else "#10b981",
        "borrower_id": row["borrower_id"],
        "borrower_name": borrower["name"] if borrower else "",
        "borrower_handle": borrower["handle"] if borrower else "",
        "borrower_neighborhood": borrower["neighborhood"] if borrower else "",
        "owner_id": row["owner_id"],
        "owner_name": owner["name"] if owner else "",
        "owner_handle": owner["handle"] if owner else "",
        "owner_neighborhood": owner["neighborhood"] if owner else "",
        "porter_id": row["porter_id"],
        "porter_name": porter["name"] if porter else None,
        "porter_handle": porter["handle"] if porter else None,
        "status": row["status"],
        "duration_unit": row["duration_unit"],
        "duration_value": row["duration_value"],
        "total_hours": row["total_hours"],
        "rental_fee_vt": row["rental_fee_vt"],
        "porter_fee_vt": row["porter_fee_vt"],
        "escrow_token_held": row["escrow_token_held"],
        "damage_token_award": row["damage_token_award"],
        "refund_token_amount": row["refund_token_amount"],
        "distance_km": row["distance_km"],
        "pickup_pin": row["pickup_pin"],
        "delivery_pin": row["delivery_pin"],
        "seal_tag": row["seal_tag"],
        "pickup_health_score": row["pickup_health_score"],
        "return_health_score": row["return_health_score"],
        "damage_severity": row["damage_severity"],
        "damage_notes": row["damage_notes"],
        "smart_cap_applied": bool(row["smart_cap_applied"]),
        "smart_savings_vt": row["smart_savings_vt"],
        "started_at": row["started_at"],
        "due_at": row["due_at"],
        "remaining_seconds": remaining_seconds,
        "settled_at": row["settled_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "inspections": inspections,
    }


def list_users(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM users ORDER BY role ASC, name ASC").fetchall()
    return [_serialize_user(r) for r in rows]


def get_presets() -> Dict[str, Any]:
    return {
        "neighborhoods": NEIGHBORHOOD_PRESETS,
        "damage_tiers": DAMAGE_TIERS,
    }


def topup_tokens(
    conn: sqlite3.Connection, user_id: str, amount_vt: int
) -> Dict[str, Any]:
    if not isinstance(amount_vt, int) or amount_vt < 10 or amount_vt > 10000:
        raise ServiceError("Top-up amount must be between 10 and 10,000 VT.", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        user = _require_user(conn, user_id)
        conn.execute(
            "UPDATE users SET token_balance = token_balance + ? WHERE id = ?",
            (amount_vt, user_id),
        )
        append_ledger_entry(
            conn,
            booking_id=None,
            from_user_id=None,
            to_user_id=user_id,
            event_type="TOKEN_TOPUP",
            amount_vt=amount_vt,
            description=f"Added {amount_vt} VT to {user['name']}'s wallet.",
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    updated = _require_user(conn, user_id)
    return _serialize_user(updated)


def update_user_location(
    conn: sqlite3.Connection,
    user_id: str,
    lat: float,
    lng: float,
    neighborhood: str,
) -> Dict[str, Any]:
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ServiceError("Invalid coordinates.", 400)
    clean_name = (neighborhood or "Custom Location").strip()[:80]
    conn.execute("BEGIN IMMEDIATE")
    try:
        _require_user(conn, user_id)
        conn.execute(
            "UPDATE users SET lat = ?, lng = ?, neighborhood = ? WHERE id = ?",
            (float(lat), float(lng), clean_name, user_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return _serialize_user(_require_user(conn, user_id))


def list_items(
    conn: sqlite3.Connection,
    *,
    origin_lat: float,
    origin_lng: float,
    radius_km: float = 25.0,
    category: Optional[str] = None,
    query: Optional[str] = None,
    available_only: bool = False,
) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM items WHERE 1=1"
    params: List[Any] = []
    if category and category != "All":
        sql += " AND category = ?"
        params.append(category)
    if available_only:
        sql += " AND is_available = 1"

    rows = conn.execute(sql, params).fetchall()
    owners_by_id = {
        u["id"]: u for u in conn.execute("SELECT * FROM users").fetchall()
    }
    q = (query or "").strip().lower()

    results: List[Dict[str, Any]] = []
    for row in rows:
        owner = owners_by_id.get(row["owner_id"])
        if not owner:
            continue
        item_dict = _serialize_item(row, owner, origin_lat, origin_lng)
        if item_dict["distance_km"] > radius_km:
            continue
        if q:
            haystack = " ".join(
                [
                    item_dict["title"],
                    item_dict["category"],
                    item_dict["description"],
                    item_dict["neighborhood"],
                ]
            ).lower()
            if q not in haystack:
                continue
        results.append(item_dict)

    results.sort(key=lambda x: (not x["is_available"], x["distance_km"]))
    return results


def create_item(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    owner_id = str(payload.get("owner_id") or "").strip()
    title = str(payload.get("title") or "").strip()
    category = str(payload.get("category") or "Everyday & Other").strip()
    description = str(payload.get("description") or "").strip()
    serial_masked = str(payload.get("serial_masked") or "").strip().upper()
    condition_grade = str(payload.get("condition_grade") or "A Excellent").strip()
    accent_color = str(payload.get("accent_color") or "#10b981").strip()
    icon_key = str(payload.get("icon_key") or "box").strip()
    photo_data = payload.get("photo_data")

    if not owner_id or not title or not description:
        raise ServiceError("owner_id, title, and description are required.", 400)
    if len(title) < 3 or len(title) > 100:
        raise ServiceError("Item title must be between 3 and 100 characters.", 400)

    try:
        hourly_rate = int(payload.get("hourly_rate", 0))
        daily_rate = int(payload.get("daily_rate", 0))
        replacement_value = int(payload.get("replacement_value", 0))
        deposit_vt = int(payload.get("security_token_deposit", 0))
        min_hours = int(payload.get("min_hours", 1))
        max_days = int(payload.get("max_days", 14))
        baseline_health = int(payload.get("baseline_health_score", 98))
    except (TypeError, ValueError) as exc:
        raise ServiceError("Rates, deposit, and bounds must be valid integers.", 400) from exc

    if hourly_rate < 1 or daily_rate < 1 or replacement_value < 10 or deposit_vt < 10:
        raise ServiceError(
            "Rates must be >= 1 VT and replacement value / token deposit >= 10 VT.", 400
        )
    if deposit_vt > replacement_value:
        raise ServiceError(
            "Security token deposit cannot exceed the item's replacement value.", 400
        )
    if not (50 <= baseline_health <= 100):
        raise ServiceError("Baseline health score must be between 50 and 100.", 400)

    raw_checklist = payload.get("checklist") or []
    if isinstance(raw_checklist, str):
        checklist = [s.strip() for s in raw_checklist.split(",") if s.strip()]
    elif isinstance(raw_checklist, list):
        checklist = [str(s).strip() for s in raw_checklist if str(s).strip()]
    else:
        checklist = []
    if not checklist:
        checklist = [f"{title} Main Unit", "Primary Accessories / Carrying Pack"]

    if not serial_masked:
        serial_masked = f"SN-RV-{random.randint(1000, 9999)}"

    if photo_data is not None and not isinstance(photo_data, str):
        raise ServiceError("photo_data must be a base64 data URL string.", 400)
    if photo_data and len(photo_data) > 600_000:
        raise ServiceError("Uploaded image is too large (max ~450 KB).", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        owner = _require_user(conn, owner_id)
        lat = float(payload.get("lat") if payload.get("lat") is not None else owner["lat"])
        lng = float(payload.get("lng") if payload.get("lng") is not None else owner["lng"])
        neighborhood = str(payload.get("neighborhood") or owner["neighborhood"]).strip()
        item_id = _new_id("itm")
        dna_hash = compute_item_dna_hash(title, serial_masked, checklist, replacement_value)
        now_iso = utc_now_iso()

        conn.execute(
            """
            INSERT INTO items (
                id, owner_id, title, category, description, serial_masked,
                item_dna_hash, hourly_rate, daily_rate, replacement_value,
                security_token_deposit, min_hours, max_days, lat, lng,
                neighborhood, condition_grade, baseline_health_score,
                checklist_json, accent_color, icon_key, photo_data,
                is_available, total_rentals, rating, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 5.0, ?)
            """,
            (
                item_id, owner_id, title, category, description, serial_masked,
                dna_hash, hourly_rate, daily_rate, replacement_value, deposit_vt,
                max(1, min_hours), max(1, max_days), lat, lng, neighborhood,
                condition_grade, baseline_health, json.dumps(checklist),
                accent_color, icon_key, photo_data, now_iso,
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    row = _require_item(conn, item_id)
    owner = _require_user(conn, owner_id)
    return _serialize_item(row, owner, owner["lat"], owner["lng"])


def quote_booking(
    conn: sqlite3.Connection,
    *,
    item_id: str,
    borrower_id: str,
    duration_unit: str,
    duration_value: int,
    origin_lat: Optional[float] = None,
    origin_lng: Optional[float] = None,
) -> Dict[str, Any]:
    item = _require_item(conn, item_id)
    borrower = _require_user(conn, borrower_id)

    b_lat = origin_lat if origin_lat is not None else borrower["lat"]
    b_lng = origin_lng if origin_lng is not None else borrower["lng"]
    dist_km = haversine_km(b_lat, b_lng, item["lat"], item["lng"])
    dispatch = calculate_porter_dispatch(dist_km)

    try:
        quote = calculate_rental_quote(
            hourly_rate=item["hourly_rate"],
            daily_rate=item["daily_rate"],
            base_deposit_vt=item["security_token_deposit"],
            duration_unit=duration_unit,
            duration_value=duration_value,
            porter_fee_vt=dispatch["porter_fee_vt"],
            borrower_trust_score=borrower["trust_score"],
        )
    except ValueError as exc:
        raise ServiceError(str(exc), 400) from exc

    quote["distance_km"] = dist_km
    quote["eta_minutes"] = dispatch["eta_minutes"]
    quote["borrower_balance_vt"] = borrower["token_balance"]
    quote["sufficient_balance"] = borrower["token_balance"] >= quote["total_upfront_vt"]
    return quote


def create_booking(conn: sqlite3.Connection, payload: Dict[str, Any]) -> Dict[str, Any]:
    item_id = str(payload.get("item_id") or "").strip()
    borrower_id = str(payload.get("borrower_id") or "").strip()
    duration_unit = str(payload.get("duration_unit") or "hours").strip()
    try:
        duration_value = int(payload.get("duration_value", 0))
    except (TypeError, ValueError) as exc:
        raise ServiceError("duration_value must be an integer.", 400) from exc

    if not item_id or not borrower_id:
        raise ServiceError("item_id and borrower_id are required.", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        item = _require_item(conn, item_id)
        borrower = _require_user(conn, borrower_id)

        if item["owner_id"] == borrower_id:
            raise ServiceError("You cannot borrow your own listed item.", 400)
        if not item["is_available"]:
            raise ServiceError("This item is currently reserved or out on rental.", 409)

        if duration_unit == "hours":
            if duration_value < item["min_hours"] or duration_value > 72:
                raise ServiceError(
                    f"Hourly rentals for this item must be {item['min_hours']}–72 hours.",
                    400,
                )
        elif duration_unit == "days":
            if duration_value < 1 or duration_value > item["max_days"]:
                raise ServiceError(
                    f"Daily rentals for this item must be 1–{item['max_days']} days.",
                    400,
                )
        else:
            raise ServiceError("duration_unit must be 'hours' or 'days'.", 400)

        b_lat = payload.get("origin_lat")
        b_lng = payload.get("origin_lng")
        dist_km = haversine_km(
            float(b_lat) if b_lat is not None else borrower["lat"],
            float(b_lng) if b_lng is not None else borrower["lng"],
            item["lat"],
            item["lng"],
        )
        dispatch = calculate_porter_dispatch(dist_km)
        quote = calculate_rental_quote(
            hourly_rate=item["hourly_rate"],
            daily_rate=item["daily_rate"],
            base_deposit_vt=item["security_token_deposit"],
            duration_unit=duration_unit,
            duration_value=duration_value,
            porter_fee_vt=dispatch["porter_fee_vt"],
            borrower_trust_score=borrower["trust_score"],
        )

        total_upfront = int(quote["total_upfront_vt"])
        if borrower["token_balance"] < total_upfront:
            raise ServiceError(
                f"Insufficient Vault Tokens: need {total_upfront} VT (includes {quote['escrow_token_vt']} VT refundable damage escrow), have {borrower['token_balance']} VT.",
                409,
            )

        booking_id = _new_id("bkg")
        now_iso = utc_now_iso()
        pickup_pin = _new_pin()
        delivery_pin = _new_pin()

        # Auto-dispatch an available Porter if requested or leave ready to claim
        default_porter = conn.execute(
            "SELECT id FROM users WHERE role = 'porter' LIMIT 1"
        ).fetchone()
        porter_id = default_porter["id"] if default_porter else None
        status = "PORTER_ASSIGNED" if porter_id else "ESCROW_LOCKED"

        conn.execute(
            """
            UPDATE users
            SET token_balance = token_balance - ?,
                escrow_locked = escrow_locked + ?
            WHERE id = ?
            """,
            (total_upfront, total_upfront, borrower_id),
        )
        conn.execute("UPDATE items SET is_available = 0 WHERE id = ?", (item_id,))
        conn.execute(
            """
            INSERT INTO bookings (
                id, item_id, borrower_id, owner_id, porter_id, status,
                duration_unit, duration_value, total_hours, rental_fee_vt,
                porter_fee_vt, escrow_token_held, damage_token_award,
                refund_token_amount, distance_km, pickup_pin, delivery_pin,
                seal_tag, pickup_health_score, return_health_score,
                damage_severity, damage_notes, smart_cap_applied, smart_savings_vt,
                started_at, due_at, settled_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, NULL, NULL, NULL, 'NONE', NULL, ?, ?, NULL, NULL, NULL, ?, ?)
            """,
            (
                booking_id,
                item_id,
                borrower_id,
                item["owner_id"],
                porter_id,
                status,
                duration_unit,
                duration_value,
                quote["total_hours"],
                quote["rental_fee_vt"],
                quote["porter_fee_vt"],
                quote["escrow_token_vt"],
                dist_km,
                pickup_pin,
                delivery_pin,
                1 if quote["smart_cap_applied"] else 0,
                quote["smart_savings_vt"],
                now_iso,
                now_iso,
            ),
        )

        append_ledger_entry(
            conn,
            booking_id=booking_id,
            from_user_id=borrower_id,
            to_user_id=None,
            event_type="ESCROW_LOCK",
            amount_vt=total_upfront,
            description=(
                f"Locked {quote['rental_fee_vt']} VT rental + {quote['porter_fee_vt']} VT porter + "
                f"{quote['escrow_token_vt']} VT damage escrow token for {item['title']}."
            ),
            created_at=now_iso,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def porter_pickup_verify(
    conn: sqlite3.Connection, booking_id: str, payload: Dict[str, Any]
) -> Dict[str, Any]:
    """Porter verifies exact Item DNA, PIN, and checklist at Owner pickup—or rejects mismatch."""
    porter_id = str(payload.get("porter_id") or "").strip()
    exact_match = bool(payload.get("exact_item_match", True))
    pickup_pin = str(payload.get("pickup_pin") or "").strip()
    seal_tag = str(payload.get("seal_tag") or "").strip().upper() or _new_seal_tag()
    notes = str(payload.get("notes") or "").strip()
    evidence_photo = payload.get("evidence_photo_data")
    checklist_results = payload.get("checklist_results") or []

    try:
        health_score = int(payload.get("health_score", 98))
    except (TypeError, ValueError) as exc:
        raise ServiceError("health_score must be an integer.", 400) from exc

    if not (0 <= health_score <= 100):
        raise ServiceError("health_score must be 0–100.", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        porter = _require_user(conn, porter_id)
        if porter["role"] != "porter":
            raise ServiceError("Only a certified Porter account can verify pickup.", 403)

        booking = _require_booking(conn, booking_id)
        if booking["status"] not in ("ESCROW_LOCKED", "PORTER_ASSIGNED"):
            raise ServiceError(
                f"Booking is in '{booking['status']}' and cannot undergo pickup check.",
                409,
            )

        item = _require_item(conn, booking["item_id"])
        now_iso = utc_now_iso()

        if not checklist_results:
            checklist = json.loads(item["checklist_json"])
            checklist_results = [
                {"label": label, "status": "INTACT" if exact_match else "MISSING"}
                for label in checklist
            ]

        if not exact_match:
            # Exact-item protection: abort handover before item leaves owner, refund borrower 100%!
            total_held = (
                booking["rental_fee_vt"]
                + booking["porter_fee_vt"]
                + booking["escrow_token_held"]
            )
            reason = notes or (
                f"Porter rejected pickup: item presented did not match DNA {item['item_dna_hash']} "
                f"({item['serial_masked']}). Full escrow unlocked to borrower."
            )
            conn.execute(
                """
                UPDATE users
                SET token_balance = token_balance + ?,
                    escrow_locked = MAX(0, escrow_locked - ?)
                WHERE id = ?
                """,
                (total_held, total_held, booking["borrower_id"]),
            )
            conn.execute(
                "UPDATE users SET trust_score = MAX(50, trust_score - 4) WHERE id = ?",
                (booking["owner_id"],),
            )
            conn.execute(
                """
                UPDATE users SET porter_verifications = porter_verifications + 1
                WHERE id = ?
                """,
                (porter_id,),
            )
            conn.execute("UPDATE items SET is_available = 1 WHERE id = ?", (item["id"],))
            conn.execute(
                """
                UPDATE bookings
                SET status = 'MISMATCH_REJECTED',
                    porter_id = ?,
                    refund_token_amount = ?,
                    damage_notes = ?,
                    settled_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (porter_id, total_held, reason, now_iso, now_iso, booking_id),
            )
            conn.execute(
                """
                INSERT INTO inspection_reports (
                    id, booking_id, porter_id, stage, serial_verified, exact_item_match,
                    seal_tag, checklist_results_json, health_score, damage_severity,
                    recommended_deduction, actual_deduction, evidence_photo_data, notes, created_at
                ) VALUES (?, ?, ?, 'PICKUP', 0, 0, NULL, ?, ?, 'TOTAL_LOSS', 0, 0, ?, ?, ?)
                """,
                (
                    _new_id("ins"),
                    booking_id,
                    porter_id,
                    json.dumps(checklist_results),
                    health_score,
                    evidence_photo,
                    reason,
                    now_iso,
                ),
            )
            append_ledger_entry(
                conn,
                booking_id=booking_id,
                from_user_id=None,
                to_user_id=booking["borrower_id"],
                event_type="MISMATCH_FULL_REFUND",
                amount_vt=total_held,
                description=f"Porter rejected mismatched item at pickup; refunded {total_held} VT to borrower.",
                created_at=now_iso,
            )
            conn.commit()
            return _serialize_booking(conn, _require_booking(conn, booking_id))

        # Exact match path: require matching Owner Handover PIN!
        if pickup_pin != booking["pickup_pin"]:
            raise ServiceError(
                "Handover PIN mismatch. Confirm the 4-digit Owner Pickup PIN before sealing.",
                400,
            )

        clean_notes = notes or (
            f"Exact item DNA {item['item_dna_hash']} & serial {item['serial_masked']} verified. "
            f"Tamper seal {seal_tag} applied."
        )
        conn.execute(
            """
            UPDATE bookings
            SET status = 'IN_TRANSIT_TO_BORROWER',
                porter_id = ?,
                seal_tag = ?,
                pickup_health_score = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (porter_id, seal_tag, health_score, now_iso, booking_id),
        )
        conn.execute(
            "UPDATE users SET porter_verifications = porter_verifications + 1 WHERE id = ?",
            (porter_id,),
        )
        conn.execute(
            """
            INSERT INTO inspection_reports (
                id, booking_id, porter_id, stage, serial_verified, exact_item_match,
                seal_tag, checklist_results_json, health_score, damage_severity,
                recommended_deduction, actual_deduction, evidence_photo_data, notes, created_at
            ) VALUES (?, ?, ?, 'PICKUP', 1, 1, ?, ?, ?, 'NONE', 0, 0, ?, ?, ?)
            """,
            (
                _new_id("ins"),
                booking_id,
                porter_id,
                seal_tag,
                json.dumps(checklist_results),
                health_score,
                evidence_photo,
                clean_notes,
                now_iso,
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def confirm_delivery(
    conn: sqlite3.Connection, booking_id: str, payload: Dict[str, Any]
) -> Dict[str, Any]:
    """Borrower verifies intact Porter seal & delivery PIN to start the rental clock."""
    borrower_id = str(payload.get("borrower_id") or "").strip()
    delivery_pin = str(payload.get("delivery_pin") or "").strip()

    conn.execute("BEGIN IMMEDIATE")
    try:
        booking = _require_booking(conn, booking_id)
        if booking["borrower_id"] != borrower_id:
            raise ServiceError("Only the booking borrower can confirm delivery.", 403)
        if booking["status"] != "IN_TRANSIT_TO_BORROWER":
            raise ServiceError(
                f"Booking is '{booking['status']}', expected IN_TRANSIT_TO_BORROWER.",
                409,
            )
        if delivery_pin and delivery_pin != booking["delivery_pin"]:
            raise ServiceError("Delivery PIN mismatch.", 400)

        now_dt = datetime.now(timezone.utc)
        due_dt = now_dt + timedelta(hours=booking["total_hours"])
        now_iso = _format_iso(now_dt)

        conn.execute(
            """
            UPDATE bookings
            SET status = 'ACTIVE_RENTAL',
                started_at = ?,
                due_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (now_iso, _format_iso(due_dt), now_iso, booking_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def extend_booking(
    conn: sqlite3.Connection, booking_id: str, payload: Dict[str, Any]
) -> Dict[str, Any]:
    """Extend an active rental by additional hours or days while locking extra fee."""
    borrower_id = str(payload.get("borrower_id") or "").strip()
    extra_unit = str(payload.get("extra_unit") or "hours").strip()
    try:
        extra_value = int(payload.get("extra_value", 0))
    except (TypeError, ValueError) as exc:
        raise ServiceError("extra_value must be an integer.", 400) from exc

    if extra_unit not in ("hours", "days") or extra_value < 1:
        raise ServiceError("Provide valid extra_unit ('hours'|'days') and extra_value >= 1.", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        booking = _require_booking(conn, booking_id)
        if booking["borrower_id"] != borrower_id:
            raise ServiceError("Only the borrower can extend this rental.", 403)
        if booking["status"] != "ACTIVE_RENTAL":
            raise ServiceError("Only active rentals can be extended.", 409)

        item = _require_item(conn, booking["item_id"])
        borrower = _require_user(conn, borrower_id)

        if extra_unit == "hours":
            raw_fee = item["hourly_rate"] * extra_value
            cap_fee = item["daily_rate"] * max(1, math.ceil(extra_value / 24.0))
            extra_fee = min(raw_fee, cap_fee)
            extra_hours = extra_value
        else:
            extra_fee = item["daily_rate"] * extra_value
            extra_hours = extra_value * 24

        if borrower["token_balance"] < extra_fee:
            raise ServiceError(
                f"Need {extra_fee} VT to extend rental, available {borrower['token_balance']} VT.",
                409,
            )

        current_due = _parse_iso(booking["due_at"]) if booking["due_at"] else datetime.now(timezone.utc)
        new_due = current_due + timedelta(hours=extra_hours)
        now_iso = utc_now_iso()

        conn.execute(
            """
            UPDATE users
            SET token_balance = token_balance - ?,
                escrow_locked = escrow_locked + ?
            WHERE id = ?
            """,
            (extra_fee, extra_fee, borrower_id),
        )
        conn.execute(
            """
            UPDATE bookings
            SET total_hours = total_hours + ?,
                rental_fee_vt = rental_fee_vt + ?,
                due_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (extra_hours, extra_fee, _format_iso(new_due), now_iso, booking_id),
        )
        append_ledger_entry(
            conn,
            booking_id=booking_id,
            from_user_id=borrower_id,
            to_user_id=None,
            event_type="RENTAL_EXTENSION",
            amount_vt=extra_fee,
            description=f"Extended rental by {extra_value} {extra_unit} (+{extra_fee} VT locked).",
            created_at=now_iso,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def request_return(
    conn: sqlite3.Connection, booking_id: str, payload: Dict[str, Any]
) -> Dict[str, Any]:
    """Signal Porter return pickup when the rental finishes."""
    actor_id = str(payload.get("actor_id") or "").strip()

    conn.execute("BEGIN IMMEDIATE")
    try:
        booking = _require_booking(conn, booking_id)
        actor = _require_user(conn, actor_id)
        if actor_id != booking["borrower_id"] and actor["role"] != "porter":
            raise ServiceError("Only the borrower or assigned Porter can initiate return.", 403)
        if booking["status"] != "ACTIVE_RENTAL":
            raise ServiceError("Booking must be ACTIVE_RENTAL to request return.", 409)

        now_iso = utc_now_iso()
        conn.execute(
            "UPDATE bookings SET status = 'RETURN_REQUESTED', updated_at = ? WHERE id = ?",
            (now_iso, booking_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def porter_return_inspect_and_settle(
    conn: sqlite3.Connection, booking_id: str, payload: Dict[str, Any]
) -> Dict[str, Any]:
    """Porter compares return condition vs pickup baseline & atomically settles stored token escrow."""
    porter_id = str(payload.get("porter_id") or "").strip()
    damage_severity = str(payload.get("damage_severity") or "NONE").strip().upper()
    notes = str(payload.get("notes") or "").strip()
    evidence_photo = payload.get("evidence_photo_data")
    checklist_results = payload.get("checklist_results") or []
    exact_item_match = bool(payload.get("exact_item_match", True))

    if damage_severity not in DAMAGE_TIERS:
        raise ServiceError(f"Unsupported damage_severity: {damage_severity}", 400)

    try:
        return_health = int(payload.get("return_health_score", 98))
    except (TypeError, ValueError) as exc:
        raise ServiceError("return_health_score must be an integer.", 400) from exc

    if not (0 <= return_health <= 100):
        raise ServiceError("return_health_score must be 0–100.", 400)

    conn.execute("BEGIN IMMEDIATE")
    try:
        porter = _require_user(conn, porter_id)
        if porter["role"] != "porter":
            raise ServiceError("Only a certified Porter can settle return inspections.", 403)

        booking = _require_booking(conn, booking_id)
        if booking["status"] not in ("ACTIVE_RENTAL", "RETURN_REQUESTED"):
            raise ServiceError(
                f"Booking is '{booking['status']}' and cannot be return-settled.", 409
            )

        item = _require_item(conn, booking["item_id"])
        escrow_held = int(booking["escrow_token_held"])
        recommended_vt = recommended_damage_award(escrow_held, damage_severity)

        if payload.get("damage_token_award") is not None:
            try:
                damage_award = int(payload["damage_token_award"])
            except (TypeError, ValueError) as exc:
                raise ServiceError("damage_token_award must be an integer.", 400) from exc
        else:
            damage_award = recommended_vt

        if damage_award < 0 or damage_award > escrow_held:
            raise ServiceError(
                f"damage_token_award must be between 0 and {escrow_held} VT.", 400
            )
        if damage_severity == "NONE" and damage_award > 0:
            raise ServiceError(
                "Select a damage severity tier when awarding damage tokens.", 400
            )

        if not exact_item_match and damage_award == 0:
            damage_severity = "TOTAL_LOSS"
            damage_award = escrow_held
            recommended_vt = escrow_held

        refund_amount = escrow_held - damage_award
        rental_fee = int(booking["rental_fee_vt"])
        porter_fee = int(booking["porter_fee_vt"])
        total_locked_for_booking = rental_fee + porter_fee + escrow_held
        now_iso = utc_now_iso()

        if not checklist_results:
            checklist = json.loads(item["checklist_json"])
            checklist_results = [
                {
                    "label": label,
                    "status": "INTACT" if damage_severity == "NONE" else "CHECKED",
                }
                for label in checklist
            ]

        final_status = (
            "SETTLED_WITH_DAMAGE_CLAIM" if damage_award > 0 else "SETTLED"
        )
        clean_notes = notes or (
            f"Spotless return verified for {item['title']}. 100% of {escrow_held} VT escrow refunded."
            if damage_award == 0
            else (
                f"Porter flagged {DAMAGE_TIERS[damage_severity]['label']}. "
                f"Awarded {damage_award} VT from stored token escrow to owner; "
                f"refunded {refund_amount} VT to borrower."
            )
        )

        # Atomic token transfers conserving total VT across all accounts:
        conn.execute(
            """
            UPDATE users
            SET token_balance = token_balance + ?,
                escrow_locked = MAX(0, escrow_locked - ?),
                completed_borrows = completed_borrows + 1,
                trust_score = MIN(100, MAX(40, trust_score + ?))
            WHERE id = ?
            """,
            (
                refund_amount,
                total_locked_for_booking,
                1 if damage_award == 0 else -max(2, round(damage_award / max(1, escrow_held) * 10)),
                booking["borrower_id"],
            ),
        )
        conn.execute(
            """
            UPDATE users
            SET token_balance = token_balance + ?,
                completed_lends = completed_lends + 1
            WHERE id = ?
            """,
            (rental_fee + damage_award, booking["owner_id"]),
        )
        conn.execute(
            """
            UPDATE users
            SET token_balance = token_balance + ?,
                porter_verifications = porter_verifications + 1
            WHERE id = ?
            """,
            (porter_fee, porter_id),
        )

        item_available_next = 0 if damage_severity == "TOTAL_LOSS" else 1
        conn.execute(
            """
            UPDATE items
            SET is_available = ?,
                total_rentals = total_rentals + 1
            WHERE id = ?
            """,
            (item_available_next, item["id"]),
        )

        conn.execute(
            """
            UPDATE bookings
            SET status = ?,
                porter_id = ?,
                damage_token_award = ?,
                refund_token_amount = ?,
                return_health_score = ?,
                damage_severity = ?,
                damage_notes = ?,
                settled_at = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                final_status,
                porter_id,
                damage_award,
                refund_amount,
                return_health,
                damage_severity,
                clean_notes,
                now_iso,
                now_iso,
                booking_id,
            ),
        )

        conn.execute(
            """
            INSERT INTO inspection_reports (
                id, booking_id, porter_id, stage, serial_verified, exact_item_match,
                seal_tag, checklist_results_json, health_score, damage_severity,
                recommended_deduction, actual_deduction, evidence_photo_data, notes, created_at
            ) VALUES (?, ?, ?, 'RETURN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _new_id("ins"),
                booking_id,
                porter_id,
                1 if exact_item_match else 0,
                1 if exact_item_match else 0,
                booking["seal_tag"],
                json.dumps(checklist_results),
                return_health,
                damage_severity,
                recommended_vt,
                damage_award,
                evidence_photo,
                clean_notes,
                now_iso,
            ),
        )

        append_ledger_entry(
            conn,
            booking_id=booking_id,
            from_user_id=None,
            to_user_id=booking["owner_id"],
            event_type="RENTAL_PAYOUT",
            amount_vt=rental_fee,
            description=f"Released {rental_fee} VT rental payout to owner for {item['title']}.",
            created_at=now_iso,
        )
        append_ledger_entry(
            conn,
            booking_id=booking_id,
            from_user_id=None,
            to_user_id=porter_id,
            event_type="PORTER_PAYOUT",
            amount_vt=porter_fee,
            description=f"Released {porter_fee} VT two-way verification payout to Porter {porter['name']}.",
            created_at=now_iso,
        )
        if damage_award > 0:
            append_ledger_entry(
                conn,
                booking_id=booking_id,
                from_user_id=None,
                to_user_id=booking["owner_id"],
                event_type="DAMAGE_COMPENSATION_TO_OWNER",
                amount_vt=damage_award,
                description=(
                    f"Porter return audit ({DAMAGE_TIERS[damage_severity]['label']}) "
                    f"transferred {damage_award} VT from stored token escrow to owner."
                ),
                created_at=now_iso,
            )
        if refund_amount > 0:
            append_ledger_entry(
                conn,
                booking_id=booking_id,
                from_user_id=None,
                to_user_id=booking["borrower_id"],
                event_type="ESCROW_REFUND_TO_BORROWER",
                amount_vt=refund_amount,
                description=(
                    f"Refunded {refund_amount} VT token escrow balance to borrower after Porter return check."
                ),
                created_at=now_iso,
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return _serialize_booking(conn, _require_booking(conn, booking_id))


def list_bookings(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM bookings ORDER BY created_at DESC"
    ).fetchall()
    return [_serialize_booking(conn, r) for r in rows]


def get_vault_overview(conn: sqlite3.Connection) -> Dict[str, Any]:
    users = {u["id"]: u["name"] for u in conn.execute("SELECT id, name FROM users").fetchall()}
    active_escrow_row = conn.execute(
        """
        SELECT COALESCE(SUM(escrow_token_held), 0) AS total_escrow,
               COUNT(*) AS active_count
        FROM bookings
        WHERE status IN ('ESCROW_LOCKED', 'PORTER_ASSIGNED', 'IN_TRANSIT_TO_BORROWER', 'ACTIVE_RENTAL', 'RETURN_REQUESTED')
        """
    ).fetchone()
    settled_stats = conn.execute(
        """
        SELECT COALESCE(SUM(damage_token_award), 0) AS total_damage_paid,
               COALESCE(SUM(refund_token_amount), 0) AS total_refunded,
               COUNT(*) AS settled_count
        FROM bookings
        WHERE status IN ('SETTLED', 'SETTLED_WITH_DAMAGE_CLAIM')
        """
    ).fetchone()

    ledger_rows = conn.execute(
        "SELECT * FROM ledger_entries ORDER BY seq_id DESC LIMIT 100"
    ).fetchall()
    entries = []
    for row in ledger_rows:
        entries.append(
            {
                "seq_id": row["seq_id"],
                "booking_id": row["booking_id"],
                "from_user_id": row["from_user_id"],
                "from_user_name": users.get(row["from_user_id"], "RelayVault Escrow"),
                "to_user_id": row["to_user_id"],
                "to_user_name": users.get(row["to_user_id"], "RelayVault Escrow"),
                "event_type": row["event_type"],
                "amount_vt": row["amount_vt"],
                "description": row["description"],
                "prev_hash": row["prev_hash"],
                "entry_hash": row["entry_hash"],
                "created_at": row["created_at"],
            }
        )

    integrity = verify_ledger_chain(conn)
    return {
        "metrics": {
            "active_escrow_tokens_vt": active_escrow_row["total_escrow"],
            "active_escrow_bookings": active_escrow_row["active_count"],
            "total_damage_paid_vt": settled_stats["total_damage_paid"],
            "total_escrow_refunded_vt": settled_stats["total_refunded"],
            "settled_bookings": settled_stats["settled_count"],
        },
        "chain_integrity": integrity,
        "entries": entries,
    }
