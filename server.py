#!/usr/bin/env python3
"""RelayVault HTTP server & REST API (zero external dependencies)."""

import argparse
import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from backend import service
from backend.db import DEFAULT_DB_PATH, get_connection, init_schema, seed_database

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")


class RelayVaultHandler(BaseHTTPRequestHandler):
    """REST API + static frontend request handler."""

    db_path: str = DEFAULT_DB_PATH

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # Keep server output concise unless debugging.
        return

    def _send_json(self, status_code: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 2_000_000:
            raise service.ServiceError("Request body too large.", 413)
        raw = self.rfile.read(length).decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise service.ServiceError("Invalid JSON request body.", 400) from exc
        if not isinstance(data, dict):
            raise service.ServiceError("JSON body must be an object.", 400)
        return data

    def _serve_static(self, raw_path: str) -> None:
        rel_path = raw_path.lstrip("/") or "index.html"
        if rel_path == "":
            rel_path = "index.html"
        safe_path = os.path.normpath(os.path.join(FRONTEND_DIR, rel_path))
        if not safe_path.startswith(FRONTEND_DIR) or not os.path.isfile(safe_path):
            self._send_json(404, {"error": "Not found"})
            return

        mime_type, _ = mimetypes.guess_type(safe_path)
        with open(safe_path, "rb") as fh:
            data = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        conn = get_connection(self.db_path)
        try:
            if path == "/api/health":
                self._send_json(200, {"status": "ok", "service": "RelayVault"})
            elif path == "/api/bootstrap":
                self._send_json(
                    200,
                    {
                        "users": service.list_users(conn),
                        "presets": service.get_presets(),
                        "bookings": service.list_bookings(conn),
                        "vault": service.get_vault_overview(conn),
                    },
                )
            elif path == "/api/users":
                self._send_json(200, {"users": service.list_users(conn)})
            elif path == "/api/items":
                lat = float(qs.get("lat", ["12.9716"])[0])
                lng = float(qs.get("lng", ["77.6412"])[0])
                radius_km = float(qs.get("radius_km", ["25"])[0])
                category = qs.get("category", ["All"])[0]
                query = qs.get("q", [""])[0]
                available_only = qs.get("available_only", ["false"])[0].lower() == "true"
                items = service.list_items(
                    conn,
                    origin_lat=lat,
                    origin_lng=lng,
                    radius_km=radius_km,
                    category=category,
                    query=query,
                    available_only=available_only,
                )
                self._send_json(200, {"items": items})
            elif path == "/api/quote":
                item_id = qs.get("item_id", [""])[0]
                borrower_id = qs.get("borrower_id", [""])[0]
                duration_unit = qs.get("duration_unit", ["hours"])[0]
                duration_value = int(qs.get("duration_value", ["2"])[0])
                lat = float(qs["lat"][0]) if "lat" in qs else None
                lng = float(qs["lng"][0]) if "lng" in qs else None
                quote = service.quote_booking(
                    conn,
                    item_id=item_id,
                    borrower_id=borrower_id,
                    duration_unit=duration_unit,
                    duration_value=duration_value,
                    origin_lat=lat,
                    origin_lng=lng,
                )
                self._send_json(200, {"quote": quote})
            elif path == "/api/bookings":
                self._send_json(200, {"bookings": service.list_bookings(conn)})
            elif path == "/api/vault":
                self._send_json(200, service.get_vault_overview(conn))
            else:
                self._send_json(404, {"error": f"Unknown endpoint: {path}"})
        except service.ServiceError as exc:
            self._send_json(exc.status_code, {"error": exc.message})
        except ValueError as exc:
            self._send_json(400, {"error": f"Invalid query parameter: {exc}"})
        finally:
            conn.close()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Not found"})
            return

        conn = get_connection(self.db_path)
        try:
            body = self._read_json_body()

            if path == "/api/items":
                item = service.create_item(conn, body)
                self._send_json(201, {"item": item})
                return

            if path == "/api/bookings":
                booking = service.create_booking(conn, body)
                self._send_json(201, {"booking": booking})
                return

            if path == "/api/demo/reset":
                conn.close()
                if os.path.exists(self.db_path):
                    os.remove(self.db_path)
                fresh = get_connection(self.db_path)
                init_schema(fresh)
                seed_database(fresh)
                fresh.close()
                self._send_json(200, {"status": "reset_complete"})
                return

            m_topup = re.fullmatch(r"/api/users/([^/]+)/topup", path)
            if m_topup:
                user = service.topup_tokens(
                    conn, m_topup.group(1), int(body.get("amount_vt", 0))
                )
                self._send_json(200, {"user": user})
                return

            m_loc = re.fullmatch(r"/api/users/([^/]+)/location", path)
            if m_loc:
                user = service.update_user_location(
                    conn,
                    m_loc.group(1),
                    float(body.get("lat", 0)),
                    float(body.get("lng", 0)),
                    str(body.get("neighborhood") or "Custom Hub"),
                )
                self._send_json(200, {"user": user})
                return

            m_pickup = re.fullmatch(r"/api/bookings/([^/]+)/porter-pickup", path)
            if m_pickup:
                booking = service.porter_pickup_verify(conn, m_pickup.group(1), body)
                self._send_json(200, {"booking": booking})
                return

            m_deliv = re.fullmatch(r"/api/bookings/([^/]+)/confirm-delivery", path)
            if m_deliv:
                booking = service.confirm_delivery(conn, m_deliv.group(1), body)
                self._send_json(200, {"booking": booking})
                return

            m_ext = re.fullmatch(r"/api/bookings/([^/]+)/extend", path)
            if m_ext:
                booking = service.extend_booking(conn, m_ext.group(1), body)
                self._send_json(200, {"booking": booking})
                return

            m_ret_req = re.fullmatch(r"/api/bookings/([^/]+)/request-return", path)
            if m_ret_req:
                booking = service.request_return(conn, m_ret_req.group(1), body)
                self._send_json(200, {"booking": booking})
                return

            m_ret_settle = re.fullmatch(r"/api/bookings/([^/]+)/porter-return", path)
            if m_ret_settle:
                booking = service.porter_return_inspect_and_settle(
                    conn, m_ret_settle.group(1), body
                )
                self._send_json(200, {"booking": booking})
                return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})
        except service.ServiceError as exc:
            self._send_json(exc.status_code, {"error": exc.message})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        finally:
            try:
                conn.close()
            except Exception:
                pass


def create_server(host: str = "127.0.0.1", port: int = 8787, db_path: Optional[str] = None) -> ThreadingHTTPServer:
    """Initialize SQLite schema/seed data and return a configured HTTP server."""
    resolved_db = db_path or DEFAULT_DB_PATH
    conn = get_connection(resolved_db)
    init_schema(conn)
    seed_database(conn)
    conn.close()

    class BoundHandler(RelayVaultHandler):
        pass

    BoundHandler.db_path = resolved_db
    return ThreadingHTTPServer((host, port), BoundHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the RelayVault local server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8787, help="Port to listen on (default: 8787)")
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help="Path to SQLite database file")
    args = parser.parse_args()

    httpd = create_server(host=args.host, port=args.port, db_path=args.db)
    print(f"RelayVault running at http://{args.host}:{args.port} (DB: {args.db})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down RelayVault server.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
