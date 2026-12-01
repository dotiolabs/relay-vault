# Contributing to RelayVault

Thank you for helping build **RelayVault** — an open-source, hyperlocal peer-to-peer lending platform with Porter-verified item delivery and token escrow protection!

## Local Setup (Zero External Dependencies)

RelayVault uses Python 3.9+ standard library (`sqlite3`, `http.server`, `unittest`) and Vanilla ES6+ HTML/CSS/JS so anyone can contribute without dependency friction.

```bash
git clone https://github.com/dotiolabs/relay-vault.git
cd relay-vault

# Run all unit & API integration tests
python3 -m unittest discover -s tests -v

# Start the local dev server
python3 server.py --port 8787
```

Open `http://127.0.0.1:8787` in your browser.

## Pull Request Workflow

1. **Fork** the repository and create a descriptive branch (`feat/dispute-arbitration`, `fix/countdown-tz`, `docs/api-examples`).
2. **Keep changes focused**: update tests in `tests/` whenever modifying backend state transitions, pricing, or escrow math.
3. **Verify escrow invariants**:
   - Every token lock, refund, damage compensation, and payout must conserve total Vault Tokens across accounts inside `BEGIN IMMEDIATE` SQLite transactions.
   - Every token movement must append to `ledger_entries` via `backend/ledger.py` so `verify_ledger_chain()` stays valid.
4. **Escape frontend outputs**: always pass dynamic text through `escapeHtml()` in `frontend/app.js`.
5. **Run the full test suite** before opening a PR:
   ```bash
   python3 -m unittest discover -s tests -v
   ```

## High-Impact Areas Looking for Collaborators

- **AI Photo Diff Assist**: Compare pickup vs return inspection photos with computer-vision bounding boxes to highlight scratches or missing kit parts.
- **Dispute Arbitration & Multi-Sig Quorum**: 2-of-3 community/porter escalation flow when a borrower contests a Porter damage deduction.
- **Real-Time WebSocket / SSE Dispatch**: Live Porter GPS route telemetry instead of manual polling.
- **Payment Rail Adapters**: Pluggable adapters to back Vault Tokens (`VT`) with Stripe pre-authorizations, UPI mandates, or on-chain escrow contracts.
- **Mobile Porter Companion PWA**: Offline-first mobile scanner for QR/NFC tamper seals at doorstep handovers.
