"""End-to-end HTTP API integration tests against an ephemeral RelayVault server."""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from server import create_server


class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        fd, cls.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        cls.httpd = create_server(host="127.0.0.1", port=0, db_path=cls.db_path)
        cls.port = cls.httpd.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()
        if os.path.exists(cls.db_path):
            os.remove(cls.db_path)

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(f"{self.base_url}{path}", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def _post(self, path: str, payload: dict) -> tuple:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_bootstrap_and_item_creation_and_booking_flow(self) -> None:
        boot = self._get("/api/bootstrap")
        self.assertGreaterEqual(len(boot["users"]), 4)
        self.assertTrue(boot["vault"]["chain_integrity"]["valid"])

        status, created = self._post(
            "/api/items",
            {
                "owner_id": "usr_arjun",
                "title": "Fluke 87V Digital Multimeter",
                "category": "Power Tools",
                "description": "True-RMS industrial multimeter with magnetic hanger and leads.",
                "serial_masked": "SN-FLK-3321",
                "hourly_rate": 4,
                "daily_rate": 20,
                "replacement_value": 400,
                "security_token_deposit": 120,
                "checklist": ["Fluke 87V Meter", "Red/Black Test Leads", "Soft Case"],
            },
        )
        self.assertEqual(status, 201)
        item_id = created["item"]["id"]

        items_resp = self._get("/api/items?lat=12.9716&lng=77.6412&radius_km=10")
        ids = [it["id"] for it in items_resp["items"]]
        self.assertIn(item_id, ids)

        quote_resp = self._get(
            f"/api/quote?item_id={item_id}&borrower_id=usr_maya&duration_unit=hours&duration_value=3"
        )
        self.assertEqual(quote_resp["quote"]["rental_fee_vt"], 12)

        b_status, b_resp = self._post(
            "/api/bookings",
            {
                "item_id": item_id,
                "borrower_id": "usr_maya",
                "duration_unit": "hours",
                "duration_value": 3,
            },
        )
        self.assertEqual(b_status, 201)
        bkg = b_resp["booking"]

        _, p_resp = self._post(
            f"/api/bookings/{bkg['id']}/porter-pickup",
            {
                "porter_id": "usr_vikram",
                "pickup_pin": bkg["pickup_pin"],
                "exact_item_match": True,
                "health_score": 99,
            },
        )
        self.assertEqual(p_resp["booking"]["status"], "IN_TRANSIT_TO_BORROWER")

        _, d_resp = self._post(
            f"/api/bookings/{bkg['id']}/confirm-delivery",
            {
                "borrower_id": "usr_maya",
                "delivery_pin": bkg["delivery_pin"],
            },
        )
        self.assertEqual(d_resp["booking"]["status"], "ACTIVE_RENTAL")

        _, r_resp = self._post(
            f"/api/bookings/{bkg['id']}/porter-return",
            {
                "porter_id": "usr_vikram",
                "damage_severity": "MINOR_COSMETIC",
                "damage_token_award": 18,
                "return_health_score": 91,
                "notes": "Minor scuff on rubber holster.",
            },
        )
        self.assertEqual(r_resp["booking"]["status"], "SETTLED_WITH_DAMAGE_CLAIM")
        self.assertEqual(r_resp["booking"]["damage_token_award"], 18)

        vault = self._get("/api/vault")
        self.assertTrue(vault["chain_integrity"]["valid"])


if __name__ == "__main__":
    unittest.main()
