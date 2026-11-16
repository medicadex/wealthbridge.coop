import unittest
import time
from decimal import Decimal
from wbmf_db import WealthbridgeDB

class TestOnboardingPaymentWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = WealthbridgeDB()
        cls.test_email = f"test_onboard_{int(time.time())}@wealthbridge.ng"
        cls.test_phone = f"0809{int(time.time()) % 10000000:07d}"

    def test_complete_onboarding_lifecycle(self):
        # 1. Register New Cooperator
        reg_payload = {
            "first_name": "Ayotunde",
            "last_name": "OnboardingTest",
            "email": self.test_email,
            "phone": self.test_phone,
            "residential_address": "12, Cooperative Crescent, Odogunyan, Ikorodu",
            "employment_status": "SALARY_EARNER",
            "contribution_tier": "STANDARD",
            "password": "TestPassword@2026"
        }
        reg_res = self.db.register_new_member(reg_payload)
        member_id = reg_res["member_id"]
        member_code = reg_res["member_code"]
        self.assertIsNotNone(member_id)
        self.assertTrue(member_code.startswith("WMC-"))
        self.assertFalse(reg_res["registration_fee_paid"])
        self.assertEqual(reg_res["registration_verification_status"], "UNPAID")
        self.assertEqual(reg_res["registration_fee_amount"], 7000.00)
        self.assertEqual(reg_res["bank_details"]["bank_name"], "Polaris Bank Limited")

        # 2. Check Onboarding Status Endpoint
        status_res = self.db.get_member_onboarding_status(member_id)
        self.assertFalse(status_res["registration_fee_paid"])
        self.assertEqual(status_res["registration_verification_status"], "UNPAID")
        self.assertEqual(status_res["fee_breakdown"]["total_amount"], 7000.00)

        # 3. Upload Payment Receipt
        test_ref = f"POL/TEST/{int(time.time())}"
        up_res = self.db.upload_registration_receipt(
            member_id=member_id,
            payment_reference=test_ref,
            receipt_url="/uploads/test_receipt.png",
            receipt_filename="test_receipt.png",
            payment_method="BANK_TRANSFER",
            amount_paid=7000.00
        )
        self.assertEqual(up_res["status"], "SUCCESS")
        self.assertEqual(up_res["verification_status"], "RECEIPT_UPLOADED")

        # Verify status is now RECEIPT_UPLOADED
        status_after_up = self.db.get_member_onboarding_status(member_id)
        self.assertEqual(status_after_up["registration_verification_status"], "RECEIPT_UPLOADED")
        self.assertEqual(status_after_up["registration_payment_reference"], test_ref)

        # 4. Check Pending Registration Queue for Executive
        pending_list = self.db.get_pending_registration_payments()
        found = any(m["id"] == member_id for m in pending_list)
        self.assertTrue(found, "Member should be in executive pending registration queue")

        # 5. Executive Verification (Approval)
        verify_res = self.db.verify_registration_payment(
            member_id=member_id,
            admin_id=1,
            action="APPROVE"
        )
        self.assertEqual(verify_res["status"], "SUCCESS")
        self.assertTrue(verify_res["registration_fee_paid"])
        self.assertEqual(verify_res["membership_status"], "ACTIVE")

        # Re-check status: now ACTIVE & CONFIRMED
        status_final = self.db.get_member_onboarding_status(member_id)
        self.assertTrue(status_final["registration_fee_paid"])
        self.assertEqual(status_final["registration_verification_status"], "CONFIRMED")
        self.assertEqual(status_final["membership_status"], "ACTIVE")

        # Clean up test member
        conn = self.db.get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM transactions WHERE member_id = %s;", (member_id,))
        cur.execute("DELETE FROM manual_bank_payments WHERE member_id = %s;", (member_id,))
        cur.execute("DELETE FROM share_accounts WHERE member_id = %s;", (member_id,))
        cur.execute("DELETE FROM savings_accounts WHERE member_id = %s;", (member_id,))
        cur.execute("DELETE FROM welfare_accounts WHERE member_id = %s;", (member_id,))
        cur.execute("DELETE FROM members WHERE id = %s;", (member_id,))
        conn.commit()
        cur.close()
        conn.close()

if __name__ == "__main__":
    unittest.main()
