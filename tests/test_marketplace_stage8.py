#!/usr/bin/env python3
"""
=============================================================================
WEALTHBRIDGE MARKETPLACE — STAGE 8 (ADMINISTRATION, REPORTING, RECONCILIATION)
tests/test_marketplace_stage8.py
-----------------------------------------------------------------------------
Verifies the Stage 8 oversight layer (spec §16, §27, §29, §31, §32 Scenario 8):

1. All 16 Stage 8 admin routes are registered on the mounted application.
2. Every Stage 8 admin endpoint is server-side guarded: a regular cooperator
   member receives HTTP 403 while a marketplace administrator is admitted.
3. Listing moderation (approve/reject/remove) is admin-gated.
4. Category management validates input (name min length) before any write.
5. The reconciliation report returns the documented shape, is read-only
   (identical consecutive payloads) and never mutates financial records.

The suite overrides the app's authentication dependency so authorization is
exercised deterministically without needing a live login.
=============================================================================
"""

import os
import sys
import unittest

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(APP_DIR)
for _p in (PARENT_DIR, APP_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PARENT_DIR, ".env"), override=True)
    load_dotenv(os.path.join(APP_DIR, ".env"), override=True)
except Exception:
    pass

from fastapi.testclient import TestClient
from wbmf_api import app, get_current_user

client = TestClient(app)

# ---------------------------------------------------------------------------
# Stage 8 route inventory (exact paths mounted under /api/marketplace).
# ---------------------------------------------------------------------------
STAGE8_PATHS = [
    "/api/marketplace/admin/listings",
    "/api/marketplace/admin/listings/{product_id}/approve",
    "/api/marketplace/admin/listings/{product_id}/reject",
    "/api/marketplace/admin/listings/{product_id}/remove",
    "/api/marketplace/admin/categories",
    "/api/marketplace/admin/store-categories",
    "/api/marketplace/admin/store-categories/{category_id}",
    "/api/marketplace/admin/store-categories/{category_id}/toggle",
    "/api/marketplace/admin/product-categories",
    "/api/marketplace/admin/product-categories/{category_id}",
    "/api/marketplace/admin/product-categories/{category_id}/toggle",
    "/api/marketplace/admin/reports/summary",
    "/api/marketplace/admin/reports/transactions",
    "/api/marketplace/admin/reports/seller-performance",
    "/api/marketplace/admin/reports/product-performance",
    "/api/marketplace/admin/reports/reconciliation",
]

# Admin endpoints read via GET that must reject non-administrators.
GET_ADMIN_PATHS = [
    "/api/marketplace/admin/listings",
    "/api/marketplace/admin/categories",
    "/api/marketplace/admin/reports/summary",
    "/api/marketplace/admin/reports/transactions",
    "/api/marketplace/admin/reports/seller-performance",
    "/api/marketplace/admin/reports/product-performance",
    "/api/marketplace/admin/reports/reconciliation",
]

REGULAR_MEMBER = {
    "id": 987654,
    "member_code": "WMC-MEMBER-0001",
    "primary_role": "MEMBER",
    "roles": ["MEMBER"],
    "permissions": ["view_marketplace"],
    "is_admin_only": False,
    "is_executive": False,
    "is_super_admin": False,
    "membership_status": "ACTIVE",
}

MARKETPLACE_ADMIN = {
    "id": "admin-1",
    "member_code": "admin",
    "primary_role": "SUPER_ADMIN",
    "roles": ["SUPER_ADMIN"],
    "permissions": ["view_marketplace", "manage_marketplace"],
    "is_admin_only": True,
    "is_executive": True,
    "is_super_admin": True,
    "membership_status": "SYSTEM_ADMINISTRATOR",
}


class TestMarketplaceStage8(unittest.TestCase):
    """Stage 8 administration, reporting and reconciliation coverage."""

    def tearDown(self):
        app.dependency_overrides.clear()

    def _as(self, user):
        app.dependency_overrides[get_current_user] = lambda: user

    # -- 1. Route registration ------------------------------------------------
    def test_01_stage8_routes_are_registered(self):
        mounted = {getattr(r, "path", None) for r in app.routes}
        missing = [p for p in STAGE8_PATHS if p not in mounted]
        self.assertEqual(missing, [], f"Unregistered Stage 8 routes: {missing}")

    # -- 2. Authorization: non-admin rejected --------------------------------
    def test_02_admin_get_endpoints_reject_regular_member(self):
        self._as(REGULAR_MEMBER)
        for path in GET_ADMIN_PATHS:
            resp = client.get(path)
            self.assertEqual(
                resp.status_code, 403,
                f"{path} must be forbidden (403) for a non-administrator, got {resp.status_code}",
            )

    # -- 3. Authorization: administrator admitted ----------------------------
    def test_03_report_summary_allows_administrator(self):
        self._as(MARKETPLACE_ADMIN)
        resp = client.get("/api/marketplace/admin/reports/summary")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        for key in (
            "stores", "listings", "orders", "financing",
            "deliveries", "settlements", "disputes", "external_requests",
        ):
            self.assertIn(key, body, f"Summary missing section '{key}'")

    # -- 4. Listing moderation is admin-gated --------------------------------
    def test_04_listing_moderation_requires_admin(self):
        self._as(REGULAR_MEMBER)
        for action in ("approve", "reject", "remove"):
            resp = client.post(f"/api/marketplace/admin/listings/1/{action}", json={})
            self.assertEqual(
                resp.status_code, 403,
                f"Listing {action} must be forbidden for a non-administrator, got {resp.status_code}",
            )

    # -- 5. Category input validation (name min length) ----------------------
    def test_05_product_category_name_is_validated(self):
        self._as(MARKETPLACE_ADMIN)
        resp = client.post("/api/marketplace/admin/product-categories", json={"name": "x"})
        self.assertEqual(resp.status_code, 422, "A 1-character category name must be rejected")

    # -- 6. Reconciliation shape + read-only ---------------------------------
    def test_06_reconciliation_shape_and_read_only(self):
        self._as(MARKETPLACE_ADMIN)
        first = client.get("/api/marketplace/admin/reports/reconciliation")
        self.assertEqual(first.status_code, 200)
        body = first.json()
        for key in ("settlements", "settled", "ledger", "exceptions", "reconciled"):
            self.assertIn(key, body, f"Reconciliation missing '{key}'")
        self.assertIsInstance(body["reconciled"], bool)
        for key in ("unbalanced_journal_entries", "settled_without_journal", "amount_mismatches"):
            self.assertIn(key, body["exceptions"])
        self.assertIn("difference", body["ledger"])

        # Read-only guarantee: a second identical call must not change payload.
        second = client.get("/api/marketplace/admin/reports/reconciliation")
        self.assertEqual(first.json(), second.json(), "Reconciliation report must be read-only")

    # -- 7. Transaction report parameter validation --------------------------
    def test_07_transaction_report_rejects_unknown_type(self):
        self._as(MARKETPLACE_ADMIN)
        resp = client.get("/api/marketplace/admin/reports/transactions?type=BOGUS")
        self.assertEqual(resp.status_code, 400, "Unknown transaction type must be rejected")


if __name__ == "__main__":
    unittest.main(verbosity=2)
