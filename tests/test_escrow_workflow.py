"""Unit tests for RelayVault escrow state machine, Porter checks, and SHA-256 ledger."""

import os
import tempfile
import unittest

from backend import service
from backend.db import get_connection, init_schema, seed_database
from backend.ledger import verify_ledger_chain


class EscrowWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.conn = get_connection(self.db_path)
        init_schema(self.conn)
        seed_database(self.conn)

    def tearDown(self) -> None:
        self.conn.close()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def _total_system_tokens(self) -> int:
        row = self.conn.execute(
            "SELECT SUM(token_balance + escrow_locked) AS total FROM users"
        ).fetchone()
        return int(row["total"])

    def test_spotless_rental_conserves_tokens_and_refunds_escrow(self) -> None:
        before_total = self._total_system_tokens()
        booking = service.create_booking(
            self.conn,
            {
                "item_id": "itm_fx3",
                "borrower_id": "usr_maya",
                "duration_unit": "hours",
                "duration_value": 4,
            },
        )
        self.assertEqual(booking["status"], "PORTER_ASSIGNED")
        self.assertEqual(self._total_system_tokens(), before_total)

        # Wrong PIN should fail
        with self.assertRaises(service.ServiceError):
            service.porter_pickup_verify(
                self.conn,
                booking["id"],
                {
                    "porter_id": "usr_vikram",
                    "pickup_pin": "0000",
                    "exact_item_match": True,
                },
            )

        # Correct PIN transitions to IN_TRANSIT_TO_BORROWER
        picked = service.porter_pickup_verify(
            self.conn,
            booking["id"],
            {
                "porter_id": "usr_vikram",
                "pickup_pin": booking["pickup_pin"],
                "exact_item_match": True,
                "seal_tag": "RV-SEAL-9988",
                "health_score": 99,
            },
        )
        self.assertEqual(picked["status"], "IN_TRANSIT_TO_BORROWER")
        self.assertEqual(picked["seal_tag"], "RV-SEAL-9988")

        active = service.confirm_delivery(
            self.conn,
            booking["id"],
            {
                "borrower_id": "usr_maya",
                "delivery_pin": booking["delivery_pin"],
            },
        )
        self.assertEqual(active["status"], "ACTIVE_RENTAL")

        extended = service.extend_booking(
            self.conn,
            booking["id"],
            {
                "borrower_id": "usr_maya",
                "extra_unit": "hours",
                "extra_value": 2,
            },
        )
        self.assertEqual(extended["total_hours"], 6)
        self.assertGreater(extended["rental_fee_vt"], booking["rental_fee_vt"])

        req_ret = service.request_return(
            self.conn, booking["id"], {"actor_id": "usr_maya"}
        )
        self.assertEqual(req_ret["status"], "RETURN_REQUESTED")

        settled = service.porter_return_inspect_and_settle(
            self.conn,
            booking["id"],
            {
                "porter_id": "usr_vikram",
                "damage_severity": "NONE",
                "return_health_score": 99,
                "notes": "Spotless return.",
            },
        )
        self.assertEqual(settled["status"], "SETTLED")
        self.assertEqual(settled["damage_token_award"], 0)
        self.assertEqual(settled["refund_token_amount"], booking["escrow_token_held"])
        self.assertEqual(self._total_system_tokens(), before_total)
        self.assertTrue(verify_ledger_chain(self.conn)["valid"])

    def test_damage_claim_transfers_tokens_to_owner(self) -> None:
        owner_before = self.conn.execute(
            "SELECT token_balance FROM users WHERE id = 'usr_arjun'"
        ).fetchone()["token_balance"]
        borrower_before = self.conn.execute(
            "SELECT token_balance FROM users WHERE id = 'usr_maya'"
        ).fetchone()["token_balance"]

        booking = service.create_booking(
            self.conn,
            {
                "item_id": "itm_quest",
                "borrower_id": "usr_maya",
                "duration_unit": "days",
                "duration_value": 1,
            },
        )
        service.porter_pickup_verify(
            self.conn,
            booking["id"],
            {
                "porter_id": "usr_vikram",
                "pickup_pin": booking["pickup_pin"],
                "exact_item_match": True,
                "health_score": 98,
            },
        )
        service.confirm_delivery(
            self.conn,
            booking["id"],
            {"borrower_id": "usr_maya", "delivery_pin": booking["delivery_pin"]},
        )

        # Porter flags moderate damage and awards 75 VT from escrow to owner
        settled = service.porter_return_inspect_and_settle(
            self.conn,
            booking["id"],
            {
                "porter_id": "usr_vikram",
                "damage_severity": "MODERATE_FUNCTIONAL",
                "damage_token_award": 75,
                "return_health_score": 74,
                "notes": "Left controller thumbstick drift & cracked battery cover.",
            },
        )
        self.assertEqual(settled["status"], "SETTLED_WITH_DAMAGE_CLAIM")
        self.assertEqual(settled["damage_token_award"], 75)
        expected_refund = booking["escrow_token_held"] - 75
        self.assertEqual(settled["refund_token_amount"], expected_refund)

        owner_after = self.conn.execute(
            "SELECT token_balance FROM users WHERE id = 'usr_arjun'"
        ).fetchone()["token_balance"]
        borrower_after = self.conn.execute(
            "SELECT token_balance FROM users WHERE id = 'usr_maya'"
        ).fetchone()["token_balance"]

        self.assertEqual(owner_after, owner_before + booking["rental_fee_vt"] + 75)
        self.assertEqual(
            borrower_after,
            borrower_before - booking["rental_fee_vt"] - booking["porter_fee_vt"] - 75,
        )
        self.assertTrue(verify_ledger_chain(self.conn)["valid"])

    def test_porter_mismatch_rejection_refunds_borrower_100_percent(self) -> None:
        borrower_before = self.conn.execute(
            "SELECT token_balance, escrow_locked FROM users WHERE id = 'usr_maya'"
        ).fetchone()

        # Use seeded pending booking bkg_pick03 or create a new one
        rejected = service.porter_pickup_verify(
            self.conn,
            "bkg_pick03",
            {
                "porter_id": "usr_vikram",
                "exact_item_match": False,
                "health_score": 60,
                "notes": "Owner tried handing over DDJ-400 instead of DDJ-FLX6.",
            },
        )
        self.assertEqual(rejected["status"], "MISMATCH_REJECTED")
        borrower_after = self.conn.execute(
            "SELECT token_balance, escrow_locked FROM users WHERE id = 'usr_maya'"
        ).fetchone()
        self.assertEqual(
            borrower_after["token_balance"],
            borrower_before["token_balance"] + rejected["refund_token_amount"],
        )
        self.assertLess(
            borrower_after["escrow_locked"], borrower_before["escrow_locked"]
        )
        self.assertTrue(verify_ledger_chain(self.conn)["valid"])

    def test_ledger_tampering_detection(self) -> None:
        self.assertTrue(verify_ledger_chain(self.conn)["valid"])
        self.conn.execute("UPDATE ledger_entries SET amount_vt = 999999 WHERE seq_id = 1")
        result = verify_ledger_chain(self.conn)
        self.assertFalse(result["valid"])
        self.assertEqual(result["broken_seq_id"], 1)


if __name__ == "__main__":
    unittest.main()
