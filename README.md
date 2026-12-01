# RelayVault — Hyperlocal P2P Lending with Porter Verification & Token Escrow

> **Lend or borrow any item within your range for hours or days. Every handover is physically verified by a Porter for exact item accuracy, and a stored security token deposit protects the owner against damage.**

[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-38bdf8.svg)](CONTRIBUTING.md)

---

## Why RelayVault?

Borrowing gear from people nearby (cameras, power tools, DJ decks, drones, camping kits, VR headsets, espresso machines) usually breaks down on two trust problems:
1. **"Did they send the exact item and all accessories?"** — RelayVault routes pickups and returns through **Certified Porters** who verify an **Item DNA Fingerprint**, masked serial number, Owner 4-digit Handover PIN, and multi-part kit checklist, locking a **Tamper-Proof Seal Tag** (`RV-SEAL-XXXX`) before delivery. If an item doesn't match at pickup, the Porter rejects it at the door and **100% of the borrower's tokens refund instantly**.
2. **"What if it comes back damaged?"** — Before handover, the borrower's **Security Token Deposit (`VT`)** is locked safely inside **RelayVault Escrow**. On return, the Porter executes a **Side-by-Side Diff Inspection** against the pickup baseline. Zero damage refunds 100% of the stored tokens to the borrower; verified damage atomically transfers the exact damage award from escrow to the owner.

---

## Key Features

- **Hyperlocal Range Radar**: Real-time Haversine distance filtering (`1 km – 25 km`), interactive SVG neighborhood radar map, HTML5 GPS location support, and dynamic Porter round-trip ETA & fee estimation.
- **Hours & Days with Smart Day Cap**: Rent for `1–72 hours` or `1–14 days`. If your hourly total exceeds the item's daily rate, RelayVault automatically applies the **Smart Day Cap** and shows your exact savings.
- **Trust-Tiered Token Escrow**: High-trust borrowers (`Trust >= 95`) earn a 15% reduction on stored deposit lock while preserving owner protection.
- **Porter Console (2-Stage Verification Gate)**:
  - **Pickup DNA Gate**: Handover PIN check, serial/DNA match, kit checklist, tamper-seal assignment, optional evidence photo upload, and instant mismatch rejection.
  - **Return Diff Settlement**: Side-by-side comparison vs. pickup baseline, health score delta, damage tier presets (`Minor Cosmetic`, `Missing Accessory`, `Moderate Functional`, `Major Damage`, `Total Loss`), and live **Escrow Split Meter** previewing Owner compensation vs. Borrower refund.
- **SHA-256 Hash-Chained Escrow Ledger**: Every token lock, extension, payout, damage compensation, and refund appends a cryptographically linked audit record verifiable live via `/api/vault`.
- **Multi-Persona Sandbox Built-In**: Switch seamlessly between **Borrower** (`Maya Chen`), **Owners** (`Arjun Mehta`, `Elena Vance`), and **Certified Porter** (`Vikram Rao`) right in the header to test the entire protocol end-to-end.

---

## Quick Start (Zero External Dependencies)

RelayVault runs on standard Python 3.9+ (`sqlite3` + `http.server`) and Vanilla ES6+ HTML/CSS/JS — no `npm install`, Docker, or external packages needed:

```bash
# 1. Clone the repository
git clone https://github.com/dotiolabs/relay-vault.git
cd relay-vault

# 2. Run the server (auto-creates & seeds relay_vault.db on first launch)
python3 server.py --port 8787
# or: ./start.sh 8787

# 3. Open in your browser
open http://127.0.0.1:8787
```

Run the automated unit & API integration tests:

```bash
python3 -m unittest discover -s tests -v
```

---

## Project Structure

```
relay-vault/
├── backend/
│   ├── db.py          # SQLite schema & realistic seed dataset
│   ├── geo.py         # Haversine distance, radar offsets & Porter dispatch fees
│   ├── ledger.py      # SHA-256 hash-chained escrow ledger & tamper verifier
│   ├── pricing.py     # Hourly/daily Smart Day Cap & damage tier math
│   └── service.py     # Atomic transactions for listings, bookings, Porter checks & settlement
├── frontend/
│   ├── index.html     # 4-view SPA shell (Explore, Lend, Porter Console, Token Vault)
│   ├── styles.css     # Dark precision UI, live SVG radar & escrow split meter
│   └── app.js         # State sync, live countdowns, interactive Porter workflows
├── tests/
│   ├── test_pricing_geo.py
│   ├── test_escrow_workflow.py
│   └── test_api_integration.py
├── server.py          # Zero-dependency REST API & static file server
├── ARCHITECTURE.md    # State machine, token conservation & cryptographic ledger spec
└── CONTRIBUTING.md    # Collaboration guide & open roadmap
```

---

## REST API Overview

| Method & Path | Purpose |
| :--- | :--- |
| `GET /api/bootstrap` | Load users, neighborhood presets, damage tiers, bookings, and vault overview |
| `GET /api/items?lat=&lng=&radius_km=&category=&q=` | Query items within Haversine radius sorted by availability & distance |
| `POST /api/items` | List any new item and compute its deterministic Item DNA hash |
| `GET /api/quote` | Preview rental fee (with Smart Day Cap), Porter fee, and stored escrow deposit |
| `POST /api/bookings` | Lock upfront VT into escrow and dispatch a Porter |
| `POST /api/bookings/<id>/porter-pickup` | Porter verifies exact item + PIN + seal, or rejects mismatch for 100% refund |
| `POST /api/bookings/<id>/confirm-delivery` | Borrower verifies seal / PIN to start live rental countdown |
| `POST /api/bookings/<id>/extend` | Extend an active rental by hours or days |
| `POST /api/bookings/<id>/request-return` | Request Porter pickup for return inspection |
| `POST /api/bookings/<id>/porter-return` | Porter performs return diff audit and atomically settles damage award & refund |
| `GET /api/vault` | Fetch Vault KPIs, hash-chained ledger entries, and live SHA-256 verification status |

---

## Open-Source Collaboration Roadmap

We'd love contributors! Check out [CONTRIBUTING.md](CONTRIBUTING.md) and open Issues for ideas we're building next:
- [ ] **Computer-Vision Pickup vs. Return Photo Diffing** to assist Porters in detecting surface scratches or missing kit parts automatically
- [ ] **2-of-3 Dispute Arbitration Protocol** when a borrower contests a Porter damage deduction
- [ ] **WebSocket / SSE Live Dispatch Telemetry** for real-time Porter route tracking
- [ ] **Pluggable Payment Rail Adapters** (Stripe holds, UPI mandates, or smart-contract escrow) backing Vault Tokens (`VT`)
- [ ] **Offline-First Porter PWA** with camera QR/NFC tamper-seal scanning
