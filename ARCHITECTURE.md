# RelayVault Architecture & Protocol

## 1. Booking & Porter Verification State Machine

Every rental progresses through a strictly validated chain of custody:

```
ESCROW_LOCKED / PORTER_ASSIGNED
   ├──[Porter rejects mismatch at pickup]──► MISMATCH_REJECTED (100% instant refund to Borrower)
   └──[Porter verifies PIN + Item DNA + Seal]──► IN_TRANSIT_TO_BORROWER
         └──[Borrower confirms delivery PIN / Seal]──► ACTIVE_RENTAL (Countdown + Extensions)
               └──[Optional: RETURN_REQUESTED]──► Porter Return Diff Inspection
                     ├──[0 Damage]──► SETTLED (100% Escrow Refunded to Borrower)
                     └──[Damage > 0]──► SETTLED_WITH_DAMAGE_CLAIM (Award → Owner, Remainder → Borrower)
```

## 2. Token Conservation Invariant

All monetary movements operate inside `BEGIN IMMEDIATE` SQLite transactions in `backend/service.py`:
- At booking creation: `total_upfront = rental_fee + porter_fee + escrow_token_held` moves atomically from `users.token_balance` into `users.escrow_locked`.
- On pickup mismatch rejection: `total_upfront` returns atomically from `escrow_locked` back to `borrower.token_balance`.
- On return settlement:
  - `borrower.escrow_locked` decreases by `total_upfront` (plus any extensions).
  - `owner.token_balance` increases by `rental_fee + damage_token_award`.
  - `porter.token_balance` increases by `porter_fee`.
  - `borrower.token_balance` increases by `escrow_token_held - damage_token_award`.
  - Net sum of all `token_balance + escrow_locked` across every user remains strictly conserved.

## 3. Hash-Chained Audit Ledger

`backend/ledger.py` links every entry `i` via:

`entry_hash = SHA256(prev_hash | booking_id | from_user_id | to_user_id | event_type | amount_vt | description | created_at)`

Any row modification or deletion immediately breaks `verify_ledger_chain()` and surfaces a tamper alert in the Token Vault UI and `/api/vault` API.
