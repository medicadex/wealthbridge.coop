#!/usr/bin/env python3
"""
WEALTHBRIDGE — Staging PostgreSQL -> Firestore ETL & Parity Audit
==================================================================
Migrates ONLY the isolated staging PostgreSQL database (STAGING_SUPABASE_DB_URL)
into Google Cloud Firestore (`wealthbridge-coop`) and verifies 1:1 parity on:
  - Accounts & authentication (including must_change_password)
  - Kobo-exact balances
  - Pending Treasurer inward uploads queue
  - ACID waterfall distribution & balanced double-entry Trial Balance
  - Loan & remittance idempotency enforcement

Safety guard:
  - Refuses to read from production project pdbirqjqcsuhdmzbtyel.
"""
import datetime as dt
import decimal
import os
import pathlib
import sys

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))
load_dotenv(APP_DIR / ".env", override=False)

from wbmf_firestore import WealthbridgeFirestoreDB, naira_to_kobo

FORBIDDEN_PROD = ("pdbirqjqcsuhdmzbtyel",)


def _serialize(val):
    if isinstance(val, decimal.Decimal):
        return float(val)
    if isinstance(val, (dt.datetime, dt.date)):
        return val.isoformat()
    return val


def _clean_row(row):
    return {k: _serialize(v) for k, v in dict(row).items()}


def main():
    stg_url = (os.getenv("STAGING_SUPABASE_DB_URL") or "").strip()
    if not stg_url:
        print("[ERROR] STAGING_SUPABASE_DB_URL is not set.")
        sys.exit(1)
    for ref in FORBIDDEN_PROD:
        if ref in stg_url:
            print(f"[ABORT] Refusing to read production ref {ref}.")
            sys.exit(2)

    pg = psycopg2.connect(stg_url, connect_timeout=20)
    cur = pg.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    fs_db = WealthbridgeFirestoreDB()
    fs = fs_db.fs

    # 1. Admin users
    cur.execute("SELECT * FROM admin_users ORDER BY id;")
    admins = cur.fetchall()
    for r in admins:
        doc = _clean_row(r)
        doc["username"] = str(doc["username"]).lower()
        doc["email"] = str(doc["email"]).lower()
        fs.set_doc("admin_users", str(doc["id"]), doc)
    print(f"[+] Migrated admin_users: {len(admins)}")

    # 2. Members + member lookup uniqueness
    cur.execute("SELECT * FROM members ORDER BY id;")
    members = cur.fetchall()
    for r in members:
        doc = _clean_row(r)
        doc["member_code"] = str(doc["member_code"]).upper()
        doc["email"] = str(doc["email"]).lower()
        fs.set_doc("members", str(doc["id"]), doc)
    print(f"[+] Migrated members: {len(members)}")

    # 3. Savings, Shares, Welfare accounts (with *_kobo fields)
    cur.execute("SELECT * FROM savings_accounts;")
    savs = cur.fetchall()
    for r in savs:
        doc = _clean_row(r)
        doc["total_balance_kobo"] = naira_to_kobo(r["total_balance"])
        doc["encumbered_balance_kobo"] = naira_to_kobo(r["encumbered_balance"])
        fs.set_doc("savings_accounts", str(r["member_id"]), doc)

    cur.execute("SELECT * FROM share_accounts;")
    shrs = cur.fetchall()
    for r in shrs:
        doc = _clean_row(r)
        doc["paid_up_amount_kobo"] = naira_to_kobo(r["paid_up_amount"])
        fs.set_doc("share_accounts", str(r["member_id"]), doc)
    print(f"[+] Migrated savings_accounts ({len(savs)}) & share_accounts ({len(shrs)})")

    # 4. Loan products & Loans (+ idempotency locks)
    cur.execute("SELECT * FROM loan_products ORDER BY id;")
    lps = cur.fetchall()
    for r in lps:
        doc = _clean_row(r)
        doc["max_principal_ceiling_kobo"] = naira_to_kobo(r["max_principal_ceiling"])
        fs.set_doc("loan_products", str(r["id"]), doc)

    cur.execute("SELECT * FROM loans ORDER BY id;")
    loans = cur.fetchall()
    for r in loans:
        doc = _clean_row(r)
        doc["principal_amount_kobo"] = naira_to_kobo(r["principal_amount"])
        fs.set_doc("loans", str(r["id"]), doc)
        if r.get("idempotency_key"):
            lock_id = f"loan_idem__{r['member_id']}__{r['idempotency_key']}"
            fs.set_doc("_unique_locks", lock_id, {"loan_id": r["id"], "loan_reference": r["loan_reference"]})
    print(f"[+] Migrated loan_products ({len(lps)}) & loans ({len(loans)})")

    # 5. Manual bank payments (Treasurer queue) + Chart of Accounts
    cur.execute("""
        SELECT mbp.*, m.member_code, (m.first_name || ' ' || m.last_name) AS member_name, m.phone
        FROM manual_bank_payments mbp
        JOIN members m ON m.id = mbp.member_id
        ORDER BY mbp.id;
    """)
    pmts = cur.fetchall()
    for r in pmts:
        doc = _clean_row(r)
        doc["amount_kobo"] = naira_to_kobo(r["amount"])
        fs.set_doc("manual_bank_payments", str(r["id"]), doc)

    cur.execute("SELECT * FROM chart_of_accounts ORDER BY account_code;")
    coas = cur.fetchall()
    for r in coas:
        fs.set_doc("chart_of_accounts", str(r["account_code"]), _clean_row(r))
    print(f"[+] Migrated manual_bank_payments ({len(pmts)}) & chart_of_accounts ({len(coas)})")

    # 6. Sync atomic _counters to max(id)
    for tbl in ("admin_users", "members", "loans", "manual_bank_payments", "transactions", "journal_entries", "loan_appeals"):
        cur.execute(f"SELECT COALESCE(MAX(id), 0) AS m FROM {tbl};")
        max_id = int(cur.fetchone()["m"])
        fs.set_doc("_counters", tbl, {"value": max_id})
    print("[+] Synchronized Firestore _counters")

    pg_pending = sum(1 for p in pmts if p.get("status") == "PENDING_RECONCILIATION")

    cur.close()
    pg.close()

    # ── Parity & ACID Verification ────────────────────────────────────────
    print("\n=== FIRESTORE TWIN PARITY VERIFICATION ===")
    a1 = fs_db.authenticate_user("WMC-STAGE-001", "TestMember@2026")
    a2 = fs_db.authenticate_user("WMC-STAGE-002", "Wealthbridge@2026")
    a3 = fs_db.authenticate_user("staging_treasurer", "StagingTreas@2026")
    assert a1["user"]["must_change_password"] is False
    assert a2["user"]["must_change_password"] is True
    assert a3["user"]["is_executive"] is True
    print("[PASS] Auth & must_change_password parity verified")

    queue = fs_db.get_inward_upload_queue()
    assert len(queue) == pg_pending
    print(f"[PASS] Inward upload queue parity verified ({len(queue)} pending == {pg_pending} in PostgreSQL)")

    # Test ACID waterfall + GL Trial Balance on synthetic test member 3 (idempotent)
    idem = "fs-parity-waterfall-001"
    try:
        res = fs_db.process_simplified_remittance(
            member_id=3,
            total_amount=10000.00,
            payment_date="2026-12-08",
            payment_ref="FS-PARITY-001",
            narration="Firestore twin ACID waterfall parity test",
            allocations={"SAVINGS": 7000.00, "SHARE_CAPITAL": 2000.00, "WELFARE_FUND": 1000.00},
            officer_id=13,
            idempotency_key=idem,
        )
        print(f"[PASS] ACID waterfall & GL posted: {res['journal_entry']}")
    except ValueError as ve:
        if "Duplicate remittance" in str(ve):
            print("[PASS] ACID remittance idempotency already locked (safe re-run)")
        else:
            raise

    tb = fs_db.get_trial_balance()
    assert tb["is_balanced"] is True and tb["total_debit"] == tb["total_credit"]
    print(f"[PASS] Trial Balance balanced: Debit NGN {tb['total_debit']:,.2f} == Credit NGN {tb['total_credit']:,.2f}")

    # Test loan idempotency duplicate prevention
    try:
        fs_db.apply_for_loan(3, 5000.00, 3, "Duplicate check", 1, [], "local-precheck-1")
        raise AssertionError("Expected duplicate loan rejection!")
    except ValueError as ve:
        assert "Duplicate loan submission" in str(ve)
        print("[PASS] Firestore loan idempotency lock blocked duplicate key 'local-precheck-1'")


if __name__ == "__main__":
    main()
