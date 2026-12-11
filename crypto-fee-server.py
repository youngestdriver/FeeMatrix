#!/usr/bin/env python3
"""Lightweight HTTP server for crypto-fee-editor.html and crypto-transfer-fees.json persistence."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("FEEMATRIX_DATA_DIR") or str(BASE_DIR)).resolve()
HTML_FILE = BASE_DIR / "crypto-fee-editor.html"
SEED_JSON_FILE = BASE_DIR / "crypto-transfer-fees.json"
JSON_FILE = DATA_DIR / "crypto-transfer-fees.json"
ICONS_DIR = BASE_DIR / "icons"
MAX_BODY_BYTES = 2 * 1024 * 1024
FILE_LOCK = threading.Lock()

PWA_STATIC_ROUTES: dict[str, tuple[Path, str, str, dict[str, str] | None]] = {
    "/manifest.webmanifest": (
        BASE_DIR / "manifest.webmanifest",
        "application/manifest+json; charset=utf-8",
        "no-cache",
        None,
    ),
    "/sw.js": (
        BASE_DIR / "sw.js",
        "application/javascript; charset=utf-8",
        "no-cache",
        {"Service-Worker-Allowed": "/"},
    ),
    "/favicon.ico": (ICONS_DIR / "favicon.ico", "image/x-icon", "public, max-age=86400", None),
    "/apple-touch-icon.png": (ICONS_DIR / "apple-touch-icon.png", "image/png", "public, max-age=86400", None),
    "/icons/icon.svg": (ICONS_DIR / "icon.svg", "image/svg+xml; charset=utf-8", "public, max-age=86400", None),
    "/icons/icon-maskable.svg": (
        ICONS_DIR / "icon-maskable.svg",
        "image/svg+xml; charset=utf-8",
        "public, max-age=86400",
        None,
    ),
    "/icons/icon-192.png": (ICONS_DIR / "icon-192.png", "image/png", "public, max-age=86400", None),
    "/icons/icon-512.png": (ICONS_DIR / "icon-512.png", "image/png", "public, max-age=86400", None),
    "/icons/icon-maskable-192.png": (
        ICONS_DIR / "icon-maskable-192.png",
        "image/png",
        "public, max-age=86400",
        None,
    ),
    "/icons/icon-maskable-512.png": (
        ICONS_DIR / "icon-maskable-512.png",
        "image/png",
        "public, max-age=86400",
        None,
    ),
    "/icons/apple-touch-icon.png": (ICONS_DIR / "apple-touch-icon.png", "image/png", "public, max-age=86400", None),
    "/icons/favicon-32.png": (ICONS_DIR / "favicon-32.png", "image/png", "public, max-age=86400", None),
    "/icons/favicon.ico": (ICONS_DIR / "favicon.ico", "image/x-icon", "public, max-age=86400", None),
}


def _ensure_data_file() -> None:
    """Ensure DATA_DIR exists and seed JSON_FILE from SEED_JSON_FILE if missing."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not JSON_FILE.is_file() and SEED_JSON_FILE.is_file() and JSON_FILE != SEED_JSON_FILE:
        shutil.copyfile(SEED_JSON_FILE, JSON_FILE)
CACHE_LOCK = threading.Lock()
BINANCE_CACHE = {"ts": 0.0, "data": None}
AUDIT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

NET_MAP_BINANCE = {
    "ARBITRUM": "ARBITRUM",
    "MATIC": "POLYGON",
    "BSC": "BSC",
    "OPBNB": "OPBNB",
    "SOL": "SOL",
    "TRX": "TRC20",
    "TON": "TON",
    "APT": "APT",
    "AVAXC": "AVAXC",
    "PLASMA": "PLASMA",
    "ETH": "ERC20",
}

NET_MAP_BITGET = {
    "arbitrumone": "ARBITRUM",
    "polygon": "POLYGON",
    "bep20": "BSC",
    "opbnb": "OPBNB",
    "sol": "SOL",
    "trc20": "TRC20",
    "ton": "TON",
    "aptos": "APT",
    "avaxc-chain": "AVAXC",
    "plasma": "PLASMA",
    "erc20": "ERC20",
    "tempo": "TEMPO",
}

NET_MAP_GATE = {
    "ARBEVM": "ARBITRUM",
    "MATIC": "POLYGON",
    "BSC": "BSC",
    "OPBNB": "OPBNB",
    "SOL": "SOL",
    "TRX": "TRC20",
    "TON": "TON",
    "APT": "APT",
    "AVAX_C": "AVAXC",
    "XPL": "PLASMA",
    "ETH": "ERC20",
}

NET_MAP_COINBASE = {
    "arbitrum": "ARBITRUM",
    "polygon": "POLYGON",
    "bsc": "BSC",
    "solana": "SOL",
    "tron": "TRC20",
    "ton": "TON",
    "aptos": "APT",
    "avalanche": "AVAXC",
    "plasma": "PLASMA",
    "ethereum": "ERC20",
    "tempo": "TEMPO",
}


def _fetch_json(url: str, timeout: int = 12) -> object:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": AUDIT_UA, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _to_float(val: object) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if num == num else None


def _round_clean(num: float | None) -> float | None:
    if num is None:
        return None
    return float(f"{num:.6f}".rstrip("0").rstrip(".") or "0")


def _fmt_num(num: float | None) -> str:
    if num is None:
        return "-"
    return f"{num:.6f}".rstrip("0").rstrip(".") or "0"


def _fetch_binance_live(currency: str) -> dict:
    now = time.time()
    with CACHE_LOCK:
        cached = BINANCE_CACHE["data"] if (now - BINANCE_CACHE["ts"] < 60 and BINANCE_CACHE["data"] is not None) else None
    if cached is None:
        payload = _fetch_json("https://www.binance.com/bapi/capital/v1/public/capital/getNetworkCoinAll")
        cached = payload.get("data") or []
        with CACHE_LOCK:
            BINANCE_CACHE["ts"] = time.time()
            BINANCE_CACHE["data"] = cached

    coin_row = next((x for x in cached if str(x.get("coin", "")).upper() == currency), None)
    nets = {}
    for item in (coin_row.get("networkList") or []) if coin_row else []:
        net_id = NET_MAP_BINANCE.get(str(item.get("network", "")).upper())
        if not net_id:
            continue
        nets[net_id] = {
            "withdraw_enabled": bool(item.get("withdrawEnable")),
            "withdraw": _round_clean(_to_float(item.get("withdrawFee"))),
            "min_withdraw": _round_clean(_to_float(item.get("withdrawMin"))),
            "deposit_enabled": bool(item.get("depositEnable")),
            "min_deposit": _round_clean(_to_float(item.get("depositDust"))),
        }
    return {"ok": True, "mode": "full", "networks": nets, "error": ""}


def _fetch_bitget_live(currency: str) -> dict:
    payload = _fetch_json(f"https://api.bitget.com/api/v2/spot/public/coins?coin={urllib.parse.quote(currency)}")
    if payload.get("code") != "00000":
        raise RuntimeError(f"bitget code {payload.get('code')}")
    rows = payload.get("data") or []
    coin_row = next((x for x in rows if str(x.get("coin", "")).upper() == currency), None)
    nets = {}
    for ch in (coin_row.get("chains") or []) if coin_row else []:
        net_id = NET_MAP_BITGET.get(str(ch.get("chain", "")).strip().lower())
        if not net_id:
            continue
        nets[net_id] = {
            "withdraw_enabled": str(ch.get("withdrawable")).lower() == "true",
            "withdraw": _round_clean(_to_float(ch.get("withdrawFee"))),
            "min_withdraw": _round_clean(_to_float(ch.get("minWithdrawAmount"))),
            "deposit_enabled": str(ch.get("rechargeable")).lower() == "true",
            "min_deposit": _round_clean(_to_float(ch.get("minDepositAmount"))),
        }
    return {"ok": True, "mode": "full", "networks": nets, "error": ""}


def _fetch_gate_live(currency: str) -> dict:
    payload = _fetch_json(f"https://api.gateio.ws/api/v4/spot/currencies/{urllib.parse.quote(currency)}")
    nets = {}
    for ch in payload.get("chains") or []:
        net_id = NET_MAP_GATE.get(str(ch.get("name", "")).upper())
        if not net_id:
            continue
        nets[net_id] = {
            "withdraw_enabled": not bool(ch.get("withdraw_disabled")),
            "deposit_enabled": not bool(ch.get("deposit_disabled")),
            "withdraw_delayed": bool(ch.get("withdraw_delayed")),
        }
    return {"ok": True, "mode": "status", "networks": nets, "error": ""}


def _fetch_coinbase_live(currency: str) -> dict:
    payload = _fetch_json(f"https://api.exchange.coinbase.com/currencies/{urllib.parse.quote(currency)}")
    nets = {}
    for ch in payload.get("supported_networks") or []:
        net_id = NET_MAP_COINBASE.get(str(ch.get("id", "")).strip().lower())
        if not net_id:
            continue
        nets[net_id] = {
            "deposit_enabled": ch.get("status") == "online",
        }
    for net_id in NET_MAP_COINBASE.values():
        if net_id not in nets:
            nets[net_id] = {"deposit_enabled": False}
    return {"ok": True, "mode": "deposit", "networks": nets, "error": ""}


AUDIT_FETCHERS = {
    "binance": ("Binance", _fetch_binance_live),
    "bitget": ("Bitget", _fetch_bitget_live),
    "gate": ("Gate", _fetch_gate_live),
    "coinbase": ("Coinbase", _fetch_coinbase_live),
}


def run_live_audit(currency: str) -> dict:
    ccy = (currency or "USDT").strip().upper()
    with FILE_LOCK:
        _ensure_data_file()
        if not JSON_FILE.is_file():
            raise FileNotFoundError("crypto-transfer-fees.json not found")
        local_data = json.loads(JSON_FILE.read_text(encoding="utf-8"))

    local_ex_map = {e["id"]: e for e in local_data.get("exchanges", []) if isinstance(e, dict) and e.get("id")}
    local_nets = [n["id"] for n in local_data.get("networks", []) if isinstance(n, dict) and n.get("id")]
    ccy_map = (local_data.get("currencies") or {}).get(ccy, {})

    target_exs = [ex_id for ex_id in AUDIT_FETCHERS if ex_id in local_ex_map]
    live_by_ex = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(AUDIT_FETCHERS[ex_id][1], ccy): ex_id for ex_id in target_exs}
        for fut in concurrent.futures.as_completed(futs):
            ex_id = futs[fut]
            name = local_ex_map[ex_id].get("name") or AUDIT_FETCHERS[ex_id][0]
            try:
                res = fut.result()
                live_by_ex[ex_id] = {"id": ex_id, "name": name, **res}
            except Exception as exc:
                live_by_ex[ex_id] = {
                    "id": ex_id,
                    "name": name,
                    "ok": False,
                    "mode": "none",
                    "networks": {},
                    "error": str(exc)[:180],
                }

    findings = []
    for ex_id in target_exs:
        ex_res = live_by_ex.get(ex_id)
        if not ex_res or not ex_res["ok"]:
            continue
        mode = ex_res["mode"]
        dep_only = bool(local_ex_map[ex_id].get("deposit_only"))
        live_nets = ex_res["networks"]
        for net_id in local_nets:
            live = live_nets.get(net_id)
            if not live:
                continue
            loc = (ccy_map.get(net_id) or {}).get(ex_id) or {}
            loc_wd_en = bool(loc.get("withdraw_enabled")) and not dep_only
            loc_dep_en = bool(loc.get("deposit_enabled"))
            loc_wd = _to_float(loc.get("withdraw"))
            loc_mw = _to_float(loc.get("min_withdraw"))
            live_wd_en = live.get("withdraw_enabled") if mode in ("full", "status") else None
            live_dep_en = live.get("deposit_enabled")
            live_wd = live.get("withdraw") if mode == "full" else None
            live_mw = live.get("min_withdraw") if mode == "full" else None

            wd_maint = (not dep_only) and loc_wd_en and (live_wd_en is False)
            dep_maint = loc_dep_en and (live_dep_en is False)
            wd_reopen = (not dep_only) and (not loc_wd_en) and (live_wd_en is True)
            dep_reopen = (not loc_dep_en) and (live_dep_en is True)
            fee_diff = (
                mode == "full"
                and live_wd is not None
                and loc_wd_en
                and (loc_wd is None or abs(loc_wd - live_wd) > max(1e-6, 0.005 * abs(live_wd)))
            )
            min_diff = (
                mode == "full"
                and live_mw is not None
                and loc_wd_en
                and (live_wd_en is True)
                and loc_mw is not None
                and abs(loc_mw - live_mw) > max(0.05, 0.01 * live_mw)
            )

            kind = None
            summary = ""
            if wd_maint or dep_maint:
                kind = "maintenance"
                summary = "暂停充提" if (wd_maint and dep_maint) else ("暂停提现" if wd_maint else "暂停充值")
            elif fee_diff:
                kind = "fee_diff"
                summary = f"提费 {_fmt_num(loc_wd)} → {_fmt_num(live_wd)}"
            elif wd_reopen or dep_reopen:
                kind = "status_diff"
                summary = "可充提" if (wd_reopen and dep_reopen) else ("可提现" if wd_reopen else "可充值")
            elif min_diff:
                kind = "min_diff"
                summary = f"提最小 {_fmt_num(loc_mw)} → {_fmt_num(live_mw)}"

            if kind:
                findings.append({
                    "exchange": ex_id,
                    "exchange_name": ex_res["name"],
                    "network": net_id,
                    "kind": kind,
                    "summary": summary,
                    "mode": mode,
                    "live": live,
                })

    exchanges_summary = {
        ex_id: {
            "name": live_by_ex[ex_id]["name"],
            "ok": live_by_ex[ex_id]["ok"],
            "mode": live_by_ex[ex_id]["mode"],
            "error": live_by_ex[ex_id]["error"],
        }
        for ex_id in target_exs
    }
    return {
        "ok": True,
        "currency": ccy,
        "checked_at": datetime.datetime.now().strftime("%H:%M:%S"),
        "exchanges": exchanges_summary,
        "findings": findings,
    }


class FeeEditorHandler(BaseHTTPRequestHandler):
    """Serve the crypto fee editor HTML and JSON read/write API."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ip = self.client_address[0]
        if ip.startswith("::ffff:"):
            ip = ip[7:]
        sys.stdout.write(f"[{ts}] {ip} - {format % args}\n")
        sys.stdout.flush()

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        cache_control: str = "no-store",
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.close_connection = True
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache_control)
            if extra_headers:
                for key, val in extra_headers.items():
                    self.send_header(key, val)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _send_json(self, status: int, payload: object, cache_control: str = "no-store") -> None:
        body = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body, cache_control=cache_control)

    def do_GET(self) -> None:
        path = urllib.parse.urlsplit(self.path).path

        if path in ("/", "/index.html", "/crypto-fee-editor.html"):
            if not HTML_FILE.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "crypto-fee-editor.html not found"})
                return
            data = HTML_FILE.read_bytes()
            self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", data, cache_control="no-cache")
            return

        if path in ("/api/fees", "/crypto-transfer-fees.json"):
            with FILE_LOCK:
                _ensure_data_file()
                if not JSON_FILE.is_file():
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "crypto-transfer-fees.json not found"})
                    return
                raw = JSON_FILE.read_bytes()
            self._send_bytes(HTTPStatus.OK, "application/json; charset=utf-8", raw, cache_control="no-store")
            return

        static_entry = PWA_STATIC_ROUTES.get(path)
        if static_entry is not None:
            file_path, content_type, cache_control, extra_headers = static_entry
            if not file_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"{file_path.name} not found"})
                return
            self._send_bytes(
                HTTPStatus.OK,
                content_type,
                file_path.read_bytes(),
                cache_control=cache_control,
                extra_headers=extra_headers,
            )
            return

        if path == "/api/audit":
            qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            ccy = (qs.get("currency") or ["USDT"])[0]
            try:
                result = run_live_audit(ccy)
                self._send_json(HTTPStatus.OK, result)
            except FileNotFoundError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if path != "/api/fees":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return

        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._send_json(HTTPStatus.LENGTH_REQUIRED, {"error": "Content-Length required"})
            return
        try:
            length = int(raw_len)
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid Content-Length"})
            return

        if length <= 0 or length > MAX_BODY_BYTES:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE if length > MAX_BODY_BYTES else HTTPStatus.BAD_REQUEST,
                {"error": f"payload size must be between 1 and {MAX_BODY_BYTES} bytes"},
            )
            return

        body = self.rfile.read(length)
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"invalid JSON: {exc}"})
            return

        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("currencies"), dict)
            or not isinstance(payload.get("exchanges"), list)
            or not isinstance(payload.get("networks"), list)
        ):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "JSON must contain dict currencies, list exchanges, list networks"},
            )
            return

        formatted = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        with FILE_LOCK:
            _ensure_data_file()
            fd, tmp_name = tempfile.mkstemp(prefix=".crypto-fees-", suffix=".tmp", dir=str(DATA_DIR))
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(formatted)
                os.replace(tmp_name, JSON_FILE)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

        self._send_json(
            HTTPStatus.OK,
            {"ok": True, "updated_at": payload.get("updated_at", "")},
        )


class DualStackThreadingHTTPServer(ThreadingHTTPServer):
    """Dual-stack IPv6+IPv4 ThreadingHTTPServer so ::1, 127.0.0.1, and LAN IPs all work."""

    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        if hasattr(socket, "IPV6_V6ONLY"):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    """Create a dual-stack server for wildcard binds, else bind the specified family."""
    if host in ("0.0.0.0", "::", ""):
        try:
            return DualStackThreadingHTTPServer(("::", port), FeeEditorHandler)
        except OSError:
            return ThreadingHTTPServer(("0.0.0.0", port), FeeEditorHandler)
    if ":" in host:
        return DualStackThreadingHTTPServer((host, port), FeeEditorHandler)
    return ThreadingHTTPServer((host, port), FeeEditorHandler)


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve crypto fee editor and JSON API")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8888, help="Bind port (default: 8888)")
    args = parser.parse_args()

    with FILE_LOCK:
        _ensure_data_file()

    server = create_server(args.host, args.port)
    bind_desc = f"[::]:{args.port} (IPv4+IPv6)" if server.address_family == socket.AF_INET6 else f"{args.host}:{args.port}"
    print(f"Serving crypto fee editor at http://{bind_desc} (http://localhost:{args.port})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
