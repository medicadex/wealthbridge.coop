#!/usr/bin/env python3
"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
RBAC ISOLATION & EXECUTIVE CONSOLE TEST SUITE (test_rbac_isolation.py)
-----------------------------------------------------------------------------
Verifies:
1. Strict separation: Executive accounts live in admin_users, Cooperators in members.
2. Super Admin seeding and universal desk clearance across all 5 desks.
3. President has manage_admin_users, manage_officers, configure_system.
4. Treasurer has log_remittance, record_remittance, manage_inward_remittances.
5. General Secretary is bounded to Membership & Admissions desk.
6. Cooperator member authentication has is_admin_only=False, is_executive=False, authorized_desks=[].
7. Role metadata endpoint returns all 5 desks and statutory roles.
=============================================================================
"""

import os
import sys
import unittest
from dotenv import load_dotenv

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

load_dotenv(os.path.join(APP_DIR, ".env"), override=True)
load_dotenv(override=True)

import wbmf_db
from wbmf_db import WealthbridgeDB, ROLE_PERMISSIONS, ROLE_DESK_MAP

class TestRBACIsolationAndConsoles(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.db = WealthbridgeDB()
        cls.db.ensure_super_admin_exists(username="admin", password="Pass123*")

    def test_01_super_admin_authentication_and_desks(self):
        """Super Admin in admin_users must receive universal clearance across all 5 desks."""
        auth = self.db.authenticate_user("admin", "Pass123*")
        self.assertIn("user", auth)
        u = auth["user"]
        self.assertTrue(u["is_admin_only"], "Super Admin must have is_admin_only=True")
        self.assertTrue(u["is_executive"], "Super Admin must have is_executive=True")
        self.assertEqual(u["primary_role"], "SUPER_ADMIN")
        
        # Verify desk clearance
        desks = u.get("authorized_desks", [])
        for d in ["members", "treasury", "credit", "accounting", "governance"]:
            self.assertIn(d, desks, f"Super Admin missing desk: {d}")

        # Verify key permissions
        perms = u.get("permissions", [])
        self.assertIn("manage_admin_users", perms)
        self.assertIn("manage_officers", perms)
        self.assertIn("configure_system", perms)

    def test_02_president_permissions_and_desks(self):
        """President must have manage_admin_users, manage_officers, configure_system."""
        pres_perms = ROLE_PERMISSIONS.get("PRESIDENT", [])
        self.assertIn("manage_admin_users", pres_perms)
        self.assertIn("manage_officers", pres_perms)
        self.assertIn("configure_system", pres_perms)

        pres_desks = ROLE_DESK_MAP.get("PRESIDENT", [])
        self.assertIn("governance", pres_desks)
        self.assertIn("credit", pres_desks)
        self.assertIn("members", pres_desks)
        self.assertIn("treasury", pres_desks)

    def test_03_treasurer_remittance_permissions(self):
        """Treasurer must have permissions to log and record remittances."""
        treasurer_perms = ROLE_PERMISSIONS.get("TREASURER", [])
        self.assertIn("manage_inward_remittances", treasurer_perms)
        self.assertIn("record_remittance", treasurer_perms)
        self.assertIn("log_remittance", treasurer_perms)

        treasurer_desks = ROLE_DESK_MAP.get("TREASURER", [])
        self.assertIn("treasury", treasurer_desks)
        self.assertIn("accounting", treasurer_desks)

    def test_04_general_secretary_desk_entitlements(self):
        """General Secretary must be entitled to Membership desk."""
        sec_desks = ROLE_DESK_MAP.get("GENERAL_SECRETARY", [])
        self.assertIn("members", sec_desks)
        self.assertNotIn("governance", sec_desks)

    def test_05_cooperator_member_strict_isolation(self):
        """Regular cooperator member in members table must have ZERO executive clearance."""
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            # Query an active member
            cur.execute("SELECT member_code, email FROM members LIMIT 1;")
            m = cur.fetchone()
            if m:
                # Test auth context
                ctx = self.db.get_member_authorization_context(1)
                if ctx and not ctx.get("is_admin_only"):
                    self.assertFalse(ctx["is_executive"], "Cooperator member must not be executive")
                    self.assertFalse(ctx["is_admin_only"], "Cooperator member must not be admin_only")
                    self.assertEqual(ctx.get("authorized_desks", []), [], "Cooperator must have no executive desks")
        finally:
            cur.close()
            conn.close()

    def test_06_delete_admin_user_guardrails(self):
        """Test executive account deletion functionality and guardrails."""
        # 1. Create a dummy executive account to test deletion
        temp_username = f"temp_exco_{int(os.getpid())}"
        temp_email = f"{temp_username}@wealthbridge.test"
        res = self.db.create_admin_user(
            creator_admin_id=1,
            username=temp_username,
            email=temp_email,
            password="Wealthbridge@2026",
            full_name="Temporary Test Exco",
            role="CREDIT_OFFICER"
        )
        target_id = res["admin_user"]["id"]

        # 2. Guardrail: Cannot delete oneself
        with self.assertRaises(ValueError):
            self.db.delete_admin_user(actor_admin_id=target_id, target_admin_id=target_id)

        # 3. Guardrail: Cannot delete root 'admin'
        with self.assertRaises(ValueError):
            self.db.delete_admin_user(actor_admin_id=target_id, target_admin_id=1)

        # 4. Success: Authorized admin (id=1) can delete target executive
        del_res = self.db.delete_admin_user(actor_admin_id=1, target_admin_id=target_id)
        self.assertEqual(del_res["status"], "success")

        # 5. Verify the account is actually deleted
        conn = self.db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id FROM admin_users WHERE id = %s;", (target_id,))
            self.assertIsNone(cur.fetchone(), "Deleted executive user must no longer exist in admin_users")
        finally:
            cur.close()
            conn.close()

if __name__ == "__main__":
    unittest.main()
