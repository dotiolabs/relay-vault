"""SQLite database schema, connection management, and realistic seed data."""

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from backend.ledger import append_ledger_entry

DEFAULT_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "relay_vault.db"
)


def compute_item_dna_hash(
    title: str, serial_masked: str, checklist: list, replacement_value: int
) -> str:
    """Create a deterministic Item DNA fingerprint used by Porters to verify exact items."""
    raw = json.dumps(
        {
            "title": title.strip(),
            "serial": serial_masked.strip().upper(),
            "checklist": checklist,
            "replacement_value": replacement_value,
        },
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row factory and foreign keys."""
    path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create database tables and indexes if they do not exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            handle TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL CHECK(role IN ('member', 'porter')),
            avatar_color TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            neighborhood TEXT NOT NULL,
            token_balance INTEGER NOT NULL DEFAULT 0,
            escrow_locked INTEGER NOT NULL DEFAULT 0,
            trust_score INTEGER NOT NULL DEFAULT 90,
            completed_lends INTEGER NOT NULL DEFAULT 0,
            completed_borrows INTEGER NOT NULL DEFAULT 0,
            porter_verifications INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL REFERENCES users(id),
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            serial_masked TEXT NOT NULL,
            item_dna_hash TEXT NOT NULL,
            hourly_rate INTEGER NOT NULL,
            daily_rate INTEGER NOT NULL,
            replacement_value INTEGER NOT NULL,
            security_token_deposit INTEGER NOT NULL,
            min_hours INTEGER NOT NULL DEFAULT 1,
            max_days INTEGER NOT NULL DEFAULT 14,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            neighborhood TEXT NOT NULL,
            condition_grade TEXT NOT NULL,
            baseline_health_score INTEGER NOT NULL DEFAULT 98,
            checklist_json TEXT NOT NULL,
            accent_color TEXT NOT NULL,
            icon_key TEXT NOT NULL,
            photo_data TEXT,
            is_available INTEGER NOT NULL DEFAULT 1,
            total_rentals INTEGER NOT NULL DEFAULT 0,
            rating REAL NOT NULL DEFAULT 4.9,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bookings (
            id TEXT PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES items(id),
            borrower_id TEXT NOT NULL REFERENCES users(id),
            owner_id TEXT NOT NULL REFERENCES users(id),
            porter_id TEXT REFERENCES users(id),
            status TEXT NOT NULL,
            duration_unit TEXT NOT NULL CHECK(duration_unit IN ('hours', 'days')),
            duration_value INTEGER NOT NULL,
            total_hours INTEGER NOT NULL,
            rental_fee_vt INTEGER NOT NULL,
            porter_fee_vt INTEGER NOT NULL,
            escrow_token_held INTEGER NOT NULL,
            damage_token_award INTEGER NOT NULL DEFAULT 0,
            refund_token_amount INTEGER NOT NULL DEFAULT 0,
            distance_km REAL NOT NULL,
            pickup_pin TEXT NOT NULL,
            delivery_pin TEXT NOT NULL,
            seal_tag TEXT,
            pickup_health_score INTEGER,
            return_health_score INTEGER,
            damage_severity TEXT DEFAULT 'NONE',
            damage_notes TEXT,
            smart_cap_applied INTEGER NOT NULL DEFAULT 0,
            smart_savings_vt INTEGER NOT NULL DEFAULT 0,
            started_at TEXT,
            due_at TEXT,
            settled_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS inspection_reports (
            id TEXT PRIMARY KEY,
            booking_id TEXT NOT NULL REFERENCES bookings(id),
            porter_id TEXT NOT NULL REFERENCES users(id),
            stage TEXT NOT NULL CHECK(stage IN ('PICKUP', 'RETURN')),
            serial_verified INTEGER NOT NULL,
            exact_item_match INTEGER NOT NULL,
            seal_tag TEXT,
            checklist_results_json TEXT NOT NULL,
            health_score INTEGER NOT NULL,
            damage_severity TEXT NOT NULL,
            recommended_deduction INTEGER NOT NULL DEFAULT 0,
            actual_deduction INTEGER NOT NULL DEFAULT 0,
            evidence_photo_data TEXT,
            notes TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ledger_entries (
            seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id TEXT REFERENCES bookings(id),
            from_user_id TEXT REFERENCES users(id),
            to_user_id TEXT REFERENCES users(id),
            event_type TEXT NOT NULL,
            amount_vt INTEGER NOT NULL,
            description TEXT NOT NULL,
            prev_hash TEXT NOT NULL,
            entry_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_items_owner ON items(owner_id);
        CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status);
        CREATE INDEX IF NOT EXISTS idx_ledger_booking ON ledger_entries(booking_id);
        """
    )


def seed_database(conn: sqlite3.Connection) -> None:
    """Populate initial demo users, items, bookings, inspections, and ledger if empty."""
    existing = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if existing > 0:
        return

    now = datetime.now(timezone.utc)
    iso = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    users = [
        (
            "usr_maya",
            "Maya Chen",
            "@mayachen",
            "member",
            "#10b981",
            12.9716,
            77.6412,
            "Indiranagar Central",
            1450,
            238,  # 110 (active booking) + 128? Let's keep exact sum of active escrows!
            97,
            4,
            11,
            0,
            iso(now - timedelta(days=45)),
        ),
        (
            "usr_arjun",
            "Arjun Mehta",
            "@arjun.gear",
            "member",
            "#f59e0b",
            12.9784,
            77.6408,
            "100ft Road Indiranagar",
            1180,
            0,
            99,
            19,
            3,
            0,
            iso(now - timedelta(days=60)),
        ),
        (
            "usr_vikram",
            "Vikram Rao",
            "@porter.vikram07",
            "porter",
            "#38bdf8",
            12.9660,
            77.6350,
            "Domlur Porter Hub",
            640,
            0,
            99,
            0,
            1,
            142,
            iso(now - timedelta(days=90)),
        ),
        (
            "usr_elena",
            "Elena Vance",
            "@elena.studio",
            "member",
            "#a78bfa",
            12.9352,
            77.6245,
            "Koramangala 4th Block",
            980,
            0,
            94,
            12,
            6,
            0,
            iso(now - timedelta(days=30)),
        ),
    ]
    conn.executemany(
        """
        INSERT INTO users (
            id, name, handle, role, avatar_color, lat, lng, neighborhood,
            token_balance, escrow_locked, trust_score,
            completed_lends, completed_borrows, porter_verifications, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    seed_items = [
        (
            "itm_fx3",
            "usr_arjun",
            "Sony FX3 Cinema Camera Kit",
            "Cameras & Film",
            "Full-frame 4K120 cinema body paired with 24-70mm GM II lens, XLR top handle, dual batteries, and Pelican hard case.",
            "SN-FX3-8921",
            14,
            85,
            3200,
            350,
            2,
            7,
            12.9784,
            77.6408,
            "100ft Road Indiranagar",
            "A+ Mint",
            99,
            ["Sony FX3 Body", "24-70mm f/2.8 GM II Lens", "2x NP-FZ100 Batteries", "XLR Handle Unit", "Pelican 1510 Case"],
            "#f59e0b",
            "camera",
            1,
            14,
            4.98,
        ),
        (
            "itm_drill",
            "usr_arjun",
            "Bosch 18V Brushless Hammer Drill Kit",
            "Power Tools",
            "Heavy-duty cordless hammer drill with masonry/wood bit cassette, fast charger, and two 5.0Ah packs.",
            "SN-BSH-4410",
            5,
            28,
            280,
            110,
            2,
            10,
            12.9688,
            77.6468,
            "HAL 2nd Stage",
            "A Excellent",
            96,
            ["Bosch GSB 18V-55 Drill", "2x 5.0Ah Batteries", "GAL 18V-40 Fast Charger", "24-Piece Bit Case"],
            "#38bdf8",
            "tool",
            0,  # Currently out in active rental seed
            21,
            4.92,
        ),
        (
            "itm_dj",
            "usr_elena",
            "Pioneer DDJ-FLX6 4-Channel DJ Deck",
            "Audio & DJ",
            "Club-layout 4-deck Rekordbox/Serato controller with padded flight bag and balanced TRS studio cables.",
            "SN-PIO-7732",
            12,
            68,
            780,
            260,
            3,
            7,
            12.9522,
            77.6380,
            "Ejipura / Koramangala",
            "A+ Mint",
            98,
            ["DDJ-FLX6 Controller", "Braided USB-C Cable", "2x 1/4-inch TRS Cables", "Decksaver Dust Cover", "Padded Flight Bag"],
            "#a78bfa",
            "audio",
            0,  # Pending pickup verification seed
            9,
            4.95,
        ),
        (
            "itm_drone",
            "usr_arjun",
            "DJI Mini 4 Pro Fly More Combo",
            "Tech & Drones",
            "Sub-249g 4K/60 HDR omnidirectional obstacle-sensing drone with RC 2 screen controller and ND filter pack.",
            "SN-DJI-1094",
            16,
            92,
            1150,
            380,
            2,
            5,
            12.9890,
            77.6305,
            "Ulsoor Lakefront",
            "A+ Mint",
            99,
            ["DJI Mini 4 Pro Aircraft", "DJI RC 2 Smart Controller", "3x Flight Batteries + Hub", "ND16/64/256 Filters", "Gimbal Protector"],
            "#10b981",
            "drone",
            1,
            11,
            4.97,
        ),
        (
            "itm_tent",
            "usr_elena",
            "Quechua 4-Person Blackout Expedition Tent",
            "Outdoor & Gear",
            "Fresh&Black waterproof dome tent with 2 rechargeable camp lanterns and dual insulated sleeping pads.",
            "SN-QCH-3305",
            4,
            22,
            260,
            120,
            6,
            14,
            12.9352,
            77.6245,
            "Koramangala 4th Block",
            "A Excellent",
            95,
            ["Main Tent Shell & Flysheet", "3x Fiberglass Poles", "16x Steel Pegs Bag", "2x LED Camp Lanterns", "Compression Carry Bag"],
            "#22c55e",
            "outdoor",
            1,
            16,
            4.89,
        ),
        (
            "itm_quest",
            "usr_arjun",
            "Meta Quest 3 512GB + BoboVR Battery Strap",
            "Gaming & VR",
            "Mixed-reality headset with magnetic hot-swap battery headstrap, Touch Plus controllers, and microfiber hard case.",
            "SN-MQ3-6120",
            9,
            48,
            650,
            220,
            2,
            7,
            12.9756,
            77.6066,
            "MG Road / CBD",
            "A+ Mint",
            98,
            ["Quest 3 Headset (512GB)", "L + R Touch Plus Controllers", "BoboVR M3 Battery Pack", "USB-C PD Charger", "Hard Travel Case"],
            "#60a5fa",
            "vr",
            1,
            13,
            4.94,
        ),
        (
            "itm_espresso",
            "usr_elena",
            "Breville Barista Express Espresso Station",
            "Kitchen & Party",
            "Conical burr grinder + PID espresso machine for weekend brunches, pop-ups, and dinner parties. Comes descaled & ready.",
            "SN-BRV-2158",
            7,
            38,
            720,
            200,
            4,
            7,
            12.9121,
            77.6446,
            "HSR Sector 2",
            "A Excellent",
            97,
            ["Barista Express Unit", "54mm Portafilter + 2 Baskets", "Stainless Milk Frothing Pitcher", "Tamper & Razor Tool"],
            "#fb7185",
            "kitchen",
            1,
            7,
            4.91,
        ),
        (
            "itm_scooter",
            "usr_arjun",
            "Segway Ninebot Max G2 Electric Scooter",
            "Fitness & Mobility",
            "65 km range commuter e-scooter with dual suspension, built-in turn indicators, U-lock, and fast charging cable.",
            "SN-SEG-9914",
            6,
            32,
            880,
            240,
            2,
            14,
            12.9698,
            77.7500,
            "Whitefield Tech Hub",
            "B+ Great",
            93,
            ["Ninebot Max G2 Scooter", "Kryptonite U-Lock + 2 Keys", "Charging Cable", "Helmet (Medium)"],
            "#34d399",
            "mobility",
            1,
            8,
            4.86,
        ),
    ]

    for row in seed_items:
        (
            item_id, owner_id, title, category, description, serial_masked,
            hourly_rate, daily_rate, replacement_value, deposit_vt,
            min_hours, max_days, lat, lng, neighborhood, condition_grade,
            health_score, checklist, accent_color, icon_key, is_available,
            total_rentals, rating,
        ) = row
        dna = compute_item_dna_hash(title, serial_masked, checklist, replacement_value)
        conn.execute(
            """
            INSERT INTO items (
                id, owner_id, title, category, description, serial_masked,
                item_dna_hash, hourly_rate, daily_rate, replacement_value,
                security_token_deposit, min_hours, max_days, lat, lng,
                neighborhood, condition_grade, baseline_health_score,
                checklist_json, accent_color, icon_key, photo_data,
                is_available, total_rentals, rating, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?)
            """,
            (
                item_id, owner_id, title, category, description, serial_masked,
                dna, hourly_rate, daily_rate, replacement_value, deposit_vt,
                min_hours, max_days, lat, lng, neighborhood, condition_grade,
                health_score, json.dumps(checklist), accent_color, icon_key,
                is_available, total_rentals, rating, iso(now - timedelta(days=20)),
            ),
        )

    # Seed 3 illustrative bookings across lifecycle stages:
    # 1) Historical settled booking WITH partial damage claim (shows owner payout + borrower refund)
    b1_created = now - timedelta(days=3, hours=5)
    b1_settled = now - timedelta(days=2, hours=1)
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "bkg_hist01",
            "itm_tent",
            "usr_maya",
            "usr_elena",
            "usr_vikram",
            "SETTLED_WITH_DAMAGE_CLAIM",
            "days",
            1,
            24,
            22,
            16,
            102,
            31,
            71,
            4.43,
            "4821",
            "7193",
            "RV-SEAL-1042",
            95,
            82,
            "MISSING_ACCESSORY",
            "1 LED camp lantern cracked lens & 3 steel pegs missing on Porter return check. 31 VT awarded to owner; 71 VT refunded.",
            0,
            0,
            iso(b1_created + timedelta(minutes=35)),
            iso(b1_created + timedelta(days=1, minutes=35)),
            iso(b1_settled),
            iso(b1_created),
            iso(b1_settled),
        ),
    )

    # 2) Active rental right now (Bosch Hammer Drill rented for 6 hours by Maya from Arjun)
    b2_created = now - timedelta(hours=2)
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "bkg_act02",
            "itm_drill",
            "usr_maya",
            "usr_arjun",
            "usr_vikram",
            "ACTIVE_RENTAL",
            "hours",
            6,
            6,
            28,
            8,
            94,
            0,
            0,
            0.68,
            "9145",
            "2608",
            "RV-SEAL-4821",
            96,
            None,
            "NONE",
            None,
            1,
            2,
            iso(b2_created + timedelta(minutes=22)),
            iso(b2_created + timedelta(hours=6, minutes=22)),
            None,
            iso(b2_created),
            iso(b2_created + timedelta(minutes=22)),
        ),
    )

    # 3) Pending Porter Pickup Verification (Pioneer DDJ-FLX6 booked for 2 days by Maya from Elena)
    b3_created = now - timedelta(minutes=18)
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
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "bkg_pick03",
            "itm_dj",
            "usr_maya",
            "usr_elena",
            "usr_vikram",
            "PORTER_ASSIGNED",
            "days",
            2,
            48,
            136,
            11,
            221,
            0,
            0,
            2.18,
            "5530",
            "8841",
            None,
            None,
            None,
            "NONE",
            None,
            0,
            0,
            None,
            None,
            None,
            iso(b3_created),
            iso(b3_created + timedelta(minutes=4)),
        ),
    )

    # Update Maya's escrow_locked to exact sum of open bookings (94 + 221 = 315 VT, plus pending fees held!)
    # Let's keep escrow_locked = sum of active escrow_token_held + pending rental/porter fees in flight:
    # bkg_act02: 28 + 8 + 94 = 130 VT held until settlement
    # bkg_pick03: 136 + 11 + 221 = 368 VT held until settlement
    # Total locked = 498 VT
    conn.execute(
        "UPDATE users SET escrow_locked = 498 WHERE id = 'usr_maya'"
    )

    # Seed inspection reports for bkg_hist01 and bkg_act02
    tent_checks = [
        {"label": "Main Tent Shell & Flysheet", "status": "INTACT"},
        {"label": "3x Fiberglass Poles", "status": "INTACT"},
        {"label": "16x Steel Pegs Bag", "status": "INTACT"},
        {"label": "2x LED Camp Lanterns", "status": "INTACT"},
        {"label": "Compression Carry Bag", "status": "INTACT"},
    ]
    tent_return_checks = [
        {"label": "Main Tent Shell & Flysheet", "status": "INTACT"},
        {"label": "3x Fiberglass Poles", "status": "INTACT"},
        {"label": "16x Steel Pegs Bag", "status": "MISSING"},
        {"label": "2x LED Camp Lanterns", "status": "DAMAGED"},
        {"label": "Compression Carry Bag", "status": "INTACT"},
    ]
    drill_checks = [
        {"label": "Bosch GSB 18V-55 Drill", "status": "INTACT"},
        {"label": "2x 5.0Ah Batteries", "status": "INTACT"},
        {"label": "GAL 18V-40 Fast Charger", "status": "INTACT"},
        {"label": "24-Piece Bit Case", "status": "INTACT"},
    ]

    conn.executemany(
        """
        INSERT INTO inspection_reports (
            id, booking_id, porter_id, stage, serial_verified, exact_item_match,
            seal_tag, checklist_results_json, health_score, damage_severity,
            recommended_deduction, actual_deduction, evidence_photo_data, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
        """,
        [
            (
                "ins_hist_p",
                "bkg_hist01",
                "usr_vikram",
                "PICKUP",
                1,
                1,
                "RV-SEAL-1042",
                json.dumps(tent_checks),
                95,
                "NONE",
                0,
                0,
                "Serial SN-QCH-3305 matched Item DNA. All 5 kit groups complete and sealed.",
                iso(b1_created + timedelta(minutes=18)),
            ),
            (
                "ins_hist_r",
                "bkg_hist01",
                "usr_vikram",
                "RETURN",
                1,
                1,
                "RV-SEAL-1042",
                json.dumps(tent_return_checks),
                82,
                "MISSING_ACCESSORY",
                31,
                31,
                "Exact tent shell verified; 1 lantern lens cracked and 3 pegs missing. Awarded 31 VT from stored token escrow.",
                iso(b1_settled),
            ),
            (
                "ins_act_p",
                "bkg_act02",
                "usr_vikram",
                "PICKUP",
                1,
                1,
                "RV-SEAL-4821",
                json.dumps(drill_checks),
                96,
                "NONE",
                0,
                0,
                "Serial SN-BSH-4410 verified via PIN 9145. Both 5.0Ah packs charged; tamper seal RV-SEAL-4821 locked.",
                iso(b2_created + timedelta(minutes=10)),
            ),
        ],
    )

    # Hash-chained audit ledger entries for historical & active bookings
    ledger_seed = [
        (
            "bkg_hist01",
            "usr_maya",
            None,
            "ESCROW_LOCK",
            140,
            "Locked 22 VT rental + 16 VT porter + 102 VT security token deposit for Quechua 4-Person Tent.",
            iso(b1_created),
        ),
        (
            "bkg_hist01",
            None,
            "usr_elena",
            "RENTAL_PAYOUT",
            22,
            "Released 1-day rental fee to Elena Vance upon verified return.",
            iso(b1_settled),
        ),
        (
            "bkg_hist01",
            None,
            "usr_vikram",
            "PORTER_PAYOUT",
            16,
            "Released round-trip pickup & return inspection payout to Porter Vikram Rao.",
            iso(b1_settled),
        ),
        (
            "bkg_hist01",
            None,
            "usr_elena",
            "DAMAGE_COMPENSATION_TO_OWNER",
            31,
            "Porter return diff verified missing/damaged accessories; transferred 31 VT from stored escrow to owner Elena Vance.",
            iso(b1_settled),
        ),
        (
            "bkg_hist01",
            None,
            "usr_maya",
            "ESCROW_REFUND_TO_BORROWER",
            71,
            "Refunded remaining 71 VT token deposit balance to Maya Chen after damage deduction.",
            iso(b1_settled),
        ),
        (
            "bkg_act02",
            "usr_maya",
            None,
            "ESCROW_LOCK",
            130,
            "Locked 28 VT (Smart 6h cap) + 8 VT porter + 94 VT security token deposit for Bosch Hammer Drill.",
            iso(b2_created),
        ),
        (
            "bkg_pick03",
            "usr_maya",
            None,
            "ESCROW_LOCK",
            368,
            "Locked 136 VT (2-day) + 11 VT porter + 221 VT security token deposit for Pioneer DDJ-FLX6.",
            iso(b3_created),
        ),
    ]
    for b_id, from_u, to_u, ev_type, amt, desc, ts in ledger_seed:
        append_ledger_entry(
            conn,
            booking_id=b_id,
            from_user_id=from_u,
            to_user_id=to_u,
            event_type=ev_type,
            amount_vt=amt,
            description=desc,
            created_at=ts,
        )

    conn.commit()
