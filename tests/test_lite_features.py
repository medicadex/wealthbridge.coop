import unittest
import os
import sys
from decimal import Decimal
from datetime import date

# Ensure import paths
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wbmf_db import WealthbridgeDB

class TestLiteFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = WealthbridgeDB()
        conn = cls.db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            # Fetch a test active member
            cur.execute("SELECT id, member_code FROM members WHERE status IN ('ACTIVE', 'APPROVED') ORDER BY id ASC LIMIT 1;")
            m = cur.fetchone()
            if not m:
                # Seed or raise
                raise RuntimeError("No active test member found in DB.")
            cls.test_member_id = m["id"]
            cls.test_member_code = m["member_code"]
        finally:
            cur.close()
            conn.close()

    def test_01_guarantor_candidates_privacy(self):
        """Verify guarantor candidates list does not leak private savings balances."""
        candidates = self.db.get_active_guarantor_candidates(exclude_member_id=self.test_member_id)
        self.assertIsInstance(candidates, list)
        if candidates:
            first = candidates[0]
            self.assertIn("member_code", first)
            self.assertIn("first_name", first)
            self.assertNotIn("total_savings", first, "Privacy violation: total_savings must not be exposed!")
            self.assertNotIn("available_savings", first, "Privacy violation: available_savings must not be exposed!")

    def test_02_loan_cancel_and_modify_at_zero_percent(self):
        """Verify that a member can modify and cancel a loan application at 0% (pending committee)."""
        # Apply for loan
        loan = self.db.apply_for_loan(
            member_id=self.test_member_id,
            principal_amount=10000.0,
            tenure_months=6,
            purpose_narration="Initial Micro-Credit Test"
        )
        loan_id = loan.get("id") or loan.get("loan_id")
        self.assertEqual(loan["approval_level_percent"], 0)

        # Modify loan at 0%
        mod_res = self.db.modify_loan_application(
            loan_id=loan_id,
            member_id=self.test_member_id,
            principal_amount=15000.0,
            tenure_months=12,
            purpose_narration="Modified Micro-Credit Test"
        )
        self.assertEqual(mod_res["status"], "SUCCESS")

        # Verify DB values were updated
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT principal_amount, tenure_months, purpose_narration, approval_level_percent FROM loans WHERE id = %s;", (loan_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        self.assertEqual(float(row["principal_amount"]), 15000.0)
        self.assertEqual(row["tenure_months"], 12)
        self.assertEqual(row["purpose_narration"], "Modified Micro-Credit Test")
        self.assertEqual(row["approval_level_percent"], 0)

        # Cancel loan at 0%
        can_res = self.db.cancel_loan_application(loan_id=loan_id, member_id=self.test_member_id)
        self.assertEqual(can_res["status"], "SUCCESS")

        # Verify status is CANCELLED
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT status FROM loans WHERE id = %s;", (loan_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        self.assertEqual(row["status"], "CANCELLED")

    def test_03_loan_locked_after_committee_approval(self):
        """Verify that once a loan reaches >= 33% approval, it cannot be modified or cancelled."""
        loan = self.db.apply_for_loan(
            member_id=self.test_member_id,
            principal_amount=20000.0,
            tenure_months=6,
            purpose_narration="Locked Loan Test"
        )
        loan_id = loan.get("id") or loan.get("loan_id")

        # Simulate credit committee approval (sets 33%)
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("UPDATE loans SET approval_level_percent = 33, current_approval_stage = 'FINANCIAL_SECRETARY' WHERE id = %s;", (loan_id,))
        conn.commit()
        cur.close()
        conn.close()

        # Attempt to cancel - should fail
        with self.assertRaises(ValueError) as ctx_cancel:
            self.db.cancel_loan_application(loan_id=loan_id, member_id=self.test_member_id)
        self.assertIn("passed committee approval", str(ctx_cancel.exception))

        # Attempt to modify - should fail
        with self.assertRaises(ValueError) as ctx_mod:
            self.db.modify_loan_application(
                loan_id=loan_id,
                member_id=self.test_member_id,
                principal_amount=25000.0,
                tenure_months=6
            )
        self.assertIn("passed committee approval", str(ctx_mod.exception))

        # Clean up test loan
        conn = self.db.get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM loans WHERE id = %s;", (loan_id,))
        conn.commit()
        cur.close()
        conn.close()

    def test_04_declined_loan_can_be_modified_or_cancelled(self):
        """Verify that a declined loan can be modified (for resubmission) or cancelled."""
        loan = self.db.apply_for_loan(
            member_id=self.test_member_id,
            principal_amount=12000.0,
            tenure_months=6,
            purpose_narration="Decline Test"
        )
        loan_id = loan.get("id") or loan.get("loan_id")

        # Simulate decline
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("UPDATE loans SET status = 'DECLINED', decline_reason = 'Credit risk unfulfilled' WHERE id = %s;", (loan_id,))
        conn.commit()
        cur.close()
        conn.close()

        # Modify & resubmit
        res_mod = self.db.modify_loan_application(
            loan_id=loan_id,
            member_id=self.test_member_id,
            principal_amount=10000.0,
            tenure_months=6,
            purpose_narration="Resubmitted after adjustment"
        )
        self.assertEqual(res_mod["status"], "SUCCESS")

        # Check that status reset to PENDING and approval_level_percent is 0
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT status, approval_level_percent, decline_reason FROM loans WHERE id = %s;", (loan_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        self.assertEqual(row["status"], "PENDING")
        self.assertEqual(row["approval_level_percent"], 0)
        self.assertIsNone(row["decline_reason"])

        # Cancel it
        res_can = self.db.cancel_loan_application(loan_id=loan_id, member_id=self.test_member_id)
        self.assertEqual(res_can["status"], "SUCCESS")

    def test_05_financial_health_and_net_worth_fiscal_year(self):
        """Verify Financial Health Net Worth and 12-Month Fiscal matrix (Oct to Sep)."""
        health = self.db.get_member_financial_health(member_id=self.test_member_id, fiscal_year=2026)
        self.assertIn("member", health)
        self.assertIn("net_worth", health)
        self.assertIn("monthly_matrix", health)

        # Net worth integrity
        nw = health["net_worth"]
        self.assertIn("total_assets", nw)
        self.assertIn("total_liabilities", nw)
        self.assertIn("net_worth_amount", nw)
        expected_nw = round(nw["total_assets"] - nw["total_liabilities"], 2)
        self.assertEqual(nw["net_worth_amount"], expected_nw)

        # 12-month fiscal sequence check: Month 1 must be October, Month 12 must be September
        matrix = health["monthly_matrix"]
        self.assertEqual(len(matrix), 12, "Matrix must have exactly 12 fiscal months.")
        self.assertEqual(matrix[0]["month_name"], "October", "Fiscal Month 1 must be October.")
        self.assertEqual(matrix[0]["fiscal_month_index"], 1)
        self.assertEqual(matrix[11]["month_name"], "September", "Fiscal Month 12 must be September.")
        self.assertEqual(matrix[11]["fiscal_month_index"], 12)

        # Calendar year progression
        # FY 2026 starts in Oct 2025 and ends in Sep 2026
        self.assertEqual(matrix[0]["calendar_year"], 2025)
        self.assertEqual(matrix[11]["calendar_year"], 2026)

        # Each month has status in ('PAID', 'MISSED', 'UPCOMING')
        for m in matrix:
            self.assertIn(m["status"], ("PAID", "MISSED", "UPCOMING"))

    def test_06_payment_waterfall_breakdown(self):
        """Verify waterfall lookup returns valid priority distribution data."""
        # Find or create a test payment distribution
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT payment_reference FROM payment_advice_distributions WHERE member_id = %s LIMIT 1;", (self.test_member_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()

        ref = row["payment_reference"] if row else "TEST-NONEXISTENT-REF"
        waterfall = self.db.get_payment_waterfall_breakdown(member_id=self.test_member_id, ref_or_id=ref)
        if row:
            self.assertIsNotNone(waterfall)
            self.assertIn("allocations", waterfall)
            self.assertIn("fines", waterfall["allocations"])
            self.assertIn("regular_savings", waterfall["allocations"])
        else:
            # If no distribution exists, lookup returns None gracefully
            self.assertIsNone(waterfall)


if __name__ == "__main__":
    unittest.main()
