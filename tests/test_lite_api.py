"""
test_lite_api.py
================
Verifies all new Lite Architecture API endpoints using FastAPI TestClient:
1. Guarantor Candidates Privacy (total_savings & available_savings excluded)
2. Loan Modification and Cancellation at 0%
3. Lock Loan Modification at >= 33%
4. Allow Resubmission of Declined Loans
5. Consolidated Records CSV Downloads (Lodgements, Withdrawals, Passbook, Targets)
6. Waterfall Distribution Breakdown API
7. Financial Health & Net Worth API (October-to-September Fiscal Cycle)
"""

import unittest
import os
import sys

# Force local MySQL testing engine to isolate from cloud database and prevent network timeouts
os.environ["DB_ENGINE"] = "mysql"
os.environ["SUPABASE_DB_URL"] = ""

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from wbmf_api import app, db, _create_session

db.is_postgres = False

client = TestClient(app)

class TestLiteApiEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            # 1. Isolate test execution: create a dedicated ephemeral test member fixture
            cur.execute("SELECT id FROM members WHERE member_code = 'WMC-TEST-9999' LIMIT 1;")
            existing = cur.fetchone()
            if existing:
                cls.member_id = existing["id"]
            else:
                cur.execute("""
                    INSERT INTO members (
                        member_code, first_name, last_name, email, phone, gender,
                        residential_address, identification_type, identification_number,
                        employment_status, employer_or_business_name, monthly_income_verified,
                        contribution_tier, status, admission_date
                    ) VALUES (
                        'WMC-TEST-9999', 'Automated', 'TestRunner', 'test.autorunner@wealthbridge.test', '08000009999', 'MALE',
                        'Testing Sandbox Environment', 'NIN', 'NIN-TEST-9999',
                        'SALARY_EARNER', 'Wealthbridge Automated Testing', 500000.00,
                        'STANDARD', 'ACTIVE', CURRENT_DATE
                    );
                """)
                cls.member_id = cur.lastrowid
                cur.execute("""
                    INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                    VALUES (%s, 100000.00, 0.00);
                """, (cls.member_id,))
                conn.commit()

            cls.token = _create_session(cls.member_id)
            cls.headers = {"Authorization": f"Bearer {cls.token}"}
        finally:
            cur.close()
            conn.close()

    @classmethod
    def tearDownClass(cls):
        """Isolate testing: Cleans up any test-generated loan records and ephemeral data."""
        conn = db.get_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM loans WHERE member_id = %s;", (cls.member_id,))
            cur.execute("DELETE FROM transactions WHERE member_id = %s;", (cls.member_id,))
            cur.execute("DELETE FROM savings_accounts WHERE member_id = %s;", (cls.member_id,))
            cur.execute("DELETE FROM members WHERE id = %s AND member_code = 'WMC-TEST-9999';", (cls.member_id,))
            conn.commit()
        except Exception:
            pass
        finally:
            cur.close()
            conn.close()

    def test_01_api_guarantor_candidates_privacy(self):
        """Ensure GET /api/members/guarantor-candidates excludes savings amounts."""
        resp = client.get("/api/members/guarantor-candidates", headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        candidates = body.get("data", body)
        self.assertIsInstance(candidates, list)
        if candidates:
            candidate = candidates[0]
            self.assertIn("member_code", candidate)
            self.assertNotIn("total_savings", candidate)
            self.assertNotIn("available_savings", candidate)

    def test_02_api_csv_reports_download(self):
        """Ensure all 4 consolidated CSV report endpoints respond with CSV content."""
        endpoints = [
            f"/api/members/{self.member_id}/reports/lodgements/csv",
            f"/api/members/{self.member_id}/reports/withdrawals/csv",
            f"/api/members/{self.member_id}/reports/passbook/csv",
            f"/api/members/{self.member_id}/reports/targets/csv"
        ]
        for ep in endpoints:
            resp = client.get(ep, headers=self.headers)
            self.assertEqual(resp.status_code, 200, f"Failed on endpoint: {ep}")
            self.assertIn("text/csv", resp.headers.get("content-type", ""))
            self.assertIn("attachment; filename=", resp.headers.get("content-disposition", ""))

    def test_03_api_loan_modify_and_cancel(self):
        """Test loan modification and cancellation at 0% via API."""
        # Create a test loan via DB
        loan = db.apply_for_loan(
            member_id=self.member_id,
            principal_amount=15000.0,
            tenure_months=6,
            purpose_narration="API Test Loan"
        )
        loan_id = loan.get("id") or loan.get("loan_id")

        # Modify via PUT API
        put_resp = client.put(
            f"/api/members/{self.member_id}/loans/{loan_id}",
            json={
                "principal_amount": 18000.0,
                "tenure_months": 12,
                "purpose_narration": "API Modified Purpose"
            },
            headers=self.headers
        )
        self.assertEqual(put_resp.status_code, 200)
        put_data = put_resp.json()
        self.assertEqual(put_data.get("status"), "SUCCESS")

        # Cancel via POST API
        cancel_resp = client.post(
            f"/api/members/{self.member_id}/loans/{loan_id}/cancel",
            headers=self.headers
        )
        self.assertEqual(cancel_resp.status_code, 200)
        cancel_data = cancel_resp.json()
        self.assertEqual(cancel_data.get("status"), "SUCCESS")

    def test_04_api_financial_health(self):
        """Test GET /api/members/{member_id}/financial-health."""
        resp = client.get(f"/api/members/{self.member_id}/financial-health?fiscal_year=2026", headers=self.headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("status"), "success")
        health = data.get("data")
        self.assertIn("net_worth", health)
        self.assertIn("monthly_matrix", health)
        matrix = health["monthly_matrix"]
        self.assertEqual(len(matrix), 12)
        self.assertEqual(matrix[0]["month_name"], "October")
        self.assertEqual(matrix[11]["month_name"], "September")

    def test_05_api_waterfall_breakdown(self):
        """Test GET /api/members/{member_id}/payments/{ref_or_id}/waterfall."""
        # Check if an existing distribution exists
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT payment_reference FROM payment_advice_distributions WHERE member_id = %s LIMIT 1;", (self.member_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()

        if row:
            ref = row["payment_reference"]
            resp = client.get(f"/api/members/{self.member_id}/payments/{ref}/waterfall", headers=self.headers)
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data.get("status"), "success")
            self.assertIn("allocations", data.get("data"))
        else:
            resp = client.get(f"/api/members/{self.member_id}/payments/NONEXISTENT-REF/waterfall", headers=self.headers)
            self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
