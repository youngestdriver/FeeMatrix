# FeeMatrix

Lightweight, zero-dependency web matrix and local JSON store for comparing cross-exchange cryptocurrency transfer fees, finding optimal deposit/withdrawal network intersections, and auditing exchange maintenance/fee changes via public APIs.

## Features

- **Primary Channel Routing**: Highlights cheapest verified transfer paths grouped by exchange roles (`c2c`, `vcard`, `fiat`).
- **N×N Route Matrix**: Computes valid sender → receiver network intersections, total fee, tie counts, and minimum deposit/withdrawal thresholds.
- **Drag-and-Drop Reordering**: Drag exchange headers, filter chips, or rows in the sort modal to customize exchange order across all views.
- **Live Public API Audit (`巡检`)**: Queries Binance, Bitget, Gate.io, and Coinbase unauthenticated public endpoints in parallel to flag withdrawal/deposit maintenance suspensions and fee drifts with one-click apply.
- **Foldable Matrix & Mobile Card View**: Collapsible exchange column groups for desktop and responsive card layout for mobile browsers.
- **Installable PWA & Desktop Icons**: Full Web App Manifest, Service Worker offline app shell (`localStorage` fallback), URL shortcuts (`?currency=USDT`, `?action=audit`), and multi-platform PNG/ICO/SVG icons.
- **Multi-Currency & Portability**: Supports `USDT`, `USDC`, or custom assets, plus JSON / YAML / CSV import and export.

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
docker compose up -d --build
```

Fee data is automatically seeded into `./data/crypto-transfer-fees.json` (`FEEMATRIX_DATA_DIR=/data`).
If your server needs an HTTP proxy for `/api/audit` (Binance / Bitget / Gate / Coinbase), create an untracked `compose.override.yml` setting `HTTP_PROXY` / `HTTPS_PROXY`.

### Option 2: Run Directly with Python

Requires Python 3.9+ (standard library only, no third-party packages).

```bash
python crypto-fee-server.py --host 0.0.0.0 --port 8888
```

Then open `http://localhost:8888/` in your browser.

## Files

- `crypto-fee-server.py` — Dual-stack (`[::]` / `0.0.0.0`) Python HTTP server providing static HTML, PWA assets, atomic JSON persistence (`FEEMATRIX_DATA_DIR`), and live exchange auditing.
- `crypto-fee-editor.html` — Single-file frontend UI with embedded fallback data, PWA install/update integration, and live server sync.
- `manifest.webmanifest` / `sw.js` / `icons/` — Installable PWA manifest, Service Worker app shell caching, and desktop/mobile icon assets (`icon.svg`, `icon-192.png`, `icon-512.png`, `icon-maskable-*.png`, `apple-touch-icon.png`, `favicon.ico`).
- `crypto-transfer-fees.json` — Canonical seed fee matrix data file.
- `Dockerfile` / `docker-compose.yml` — Lightweight `python:3.12-alpine` container setup with `/data` volume persistence and healthcheck.

## HTTP API

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/` | `GET` | Serves `crypto-fee-editor.html` |
| `/manifest.webmanifest` | `GET` | Serves the PWA Web App Manifest |
| `/sw.js` | `GET` | Serves the Service Worker (`Service-Worker-Allowed: /`) |
| `/icons/*`, `/favicon.ico`, `/apple-touch-icon.png` | `GET` | Serves desktop, mobile, and maskable app icons |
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
