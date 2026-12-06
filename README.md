# FeeMatrix

Lightweight, zero-dependency web matrix and local JSON store for comparing cross-exchange cryptocurrency transfer fees, finding optimal deposit/withdrawal network intersections, and auditing exchange maintenance/fee changes via public APIs.

## Features

- **Primary Channel Routing**: Highlights cheapest verified transfer paths grouped by exchange roles (`c2c`, `vcard`, `fiat`).
- **N×N Route Matrix**: Computes valid sender → receiver network intersections, total fee, tie counts, and minimum deposit/withdrawal thresholds.
- **Drag-and-Drop Reordering**: Drag exchange headers, filter chips, or rows in the sort modal to customize exchange order across all views.
- **Live Public API Audit (`巡检`)**: Queries Binance, Bitget, Gate.io, and Coinbase unauthenticated public endpoints in parallel to flag withdrawal/deposit maintenance suspensions and fee drifts with one-click apply.
- **Foldable Matrix & Mobile Card View**: Collapsible exchange column groups for desktop and responsive card layout for mobile browsers.
- **Multi-Currency & Portability**: Supports `USDT`, `USDC`, or custom assets, plus JSON / YAML / CSV import and export.

## Quick Start

Requires Python 3.9+ (standard library only, no third-party packages).

```bash
python crypto-fee-server.py --host 0.0.0.0 --port 8888
```

Then open `http://localhost:8888/` in your browser.

## Files

- `crypto-fee-server.py` — Dual-stack (`[::]` / `0.0.0.0`) Python HTTP server providing static HTML, atomic JSON persistence, and live exchange auditing.
- `crypto-fee-editor.html` — Single-file frontend UI with embedded fallback data and live server sync.
- `crypto-transfer-fees.json` — Canonical fee matrix data file.

## HTTP API

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Serves `crypto-fee-editor.html` |
| `/api/fees` | `GET` | Returns current `crypto-transfer-fees.json` |
| `/api/fees` | `POST` | Atomically saves updated JSON payload |
| `/api/audit?currency=USDT` | `GET` | Audits Binance, Bitget, Gate, and Coinbase live public endpoints against local JSON |
| `/health` | `GET` | Health check (`{"ok": true}`) |

## Data Schema

Each `currencies[CURRENCY][NETWORK][EXCHANGE]` entry stores:

```json
{
  "withdraw_enabled": true,
  "withdraw": 0.01,
  "deposit_enabled": true,
  "deposit_fee": 0,
  "min_deposit": 0.01,
  "min_withdraw": 3,
  "source": "verified"
}
```

- `source`: `"verified"` (manually verified), `"live"` (fetched from exchange API), or `"ref"` (reference / unverified).

## License

[MIT](./LICENSE)
