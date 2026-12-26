"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
BILL PAYMENTS (UTILITIES) — DATA/UTILITY LOAN MIGRATION
-----------------------------------------------------------------------------
Idempotently provisions everything the Bill Payments + Pay-Later feature needs:

  1. loan_products row `DATA_UTILITY_LOAN` — the dynamic configuration source
     for the vending envelope:
        max_multiplier_of_savings = 0.05  (5% of member savings)
        max_principal_ceiling     = 50000 (₦50,000 hard cap)
        admin_cost_fee_percent    = 0.0   (exact amount, editable)
        form_fee                  = 0.0
        min/max_tenure_months     = 1/1   (single bullet, next cycle)
        min_membership_months     = 0
        is_active                 = true
     Officers can retune ALL of these from the Executive Loans settings desk —
     no code change and no deploy required.

  2. bill_payments table.
  3. loans.source_vending_ref column + unique index.
  4. loans.loan_category CHECK extended with 'UTILITY_VENDING'.

Safe to run repeatedly. Creates/updates no other row. Never deletes data.

Usage:
  python migrate_data_utility_loan.py

Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

from wbmf_db import WealthbridgeDB

PRODUCT = {
    "product_name": "Data & Utility Loan",
    "product_code": "DATA_UTILITY_LOAN",
    "description": "Pay-later financing for Airtime, Data, Electricity and Cable TV purchases. "
                   "Repayable in full in the next payment cycle.",
    "min_membership_months": 0,
    "max_multiplier_of_savings": 0.05,
    "max_principal_ceiling": 50000.00,
    "admin_cost_fee_percent": 0.0,
    "form_fee": 0.0,
    "min_tenure_months": 1,
    "max_tenure_months": 1,
    "is_active": True,
}


def migrate_data_utility_loan():
    db = WealthbridgeDB()
    conn = db.get_connection()
    cur = conn.cursor(dictionary=True)
    try:
        # 1/2/3/4 — table + loan plumbing (idempotent, same code path the runtime uses).
        db._ensure_bill_payments_readiness(cur)
        conn.commit()

        # 5 — seed/refresh the DATA_UTILITY_LOAN product.
        cur.execute("SELECT id FROM loan_products WHERE UPPER(product_code) = %s;", ("DATA_UTILITY_LOAN",))
        existing = cur.fetchone()
        if existing:
            cur.execute(
                """
                UPDATE loan_products
                   SET product_name = %s, description = %s, min_membership_months = %s,
                       max_multiplier_of_savings = %s, max_principal_ceiling = %s,
                       admin_cost_fee_percent = %s, form_fee = %s,
                       min_tenure_months = %s, max_tenure_months = %s
                 WHERE id = %s;
                """,
                (PRODUCT["product_name"], PRODUCT["description"], PRODUCT["min_membership_months"],
                 PRODUCT["max_multiplier_of_savings"], PRODUCT["max_principal_ceiling"],
                 PRODUCT["admin_cost_fee_percent"], PRODUCT["form_fee"],
                 PRODUCT["min_tenure_months"], PRODUCT["max_tenure_months"], existing["id"]),
            )
            action = f"updated (id={existing['id']})"
        else:
            cur.execute(
                """
                INSERT INTO loan_products (
                    product_name, product_code, description, min_membership_months,
                    max_multiplier_of_savings, max_principal_ceiling, admin_cost_fee_percent,
                    form_fee, min_tenure_months, max_tenure_months, is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                """,
                (PRODUCT["product_name"], PRODUCT["product_code"], PRODUCT["description"],
                 PRODUCT["min_membership_months"], PRODUCT["max_multiplier_of_savings"],
                 PRODUCT["max_principal_ceiling"], PRODUCT["admin_cost_fee_percent"],
                 PRODUCT["form_fee"], PRODUCT["min_tenure_months"], PRODUCT["max_tenure_months"],
                 PRODUCT["is_active"]),
            )
            action = "created"
        conn.commit()
        print(f"[OK] DATA_UTILITY_LOAN product {action}.")

        cur.execute("SELECT id, product_name, max_multiplier_of_savings, max_principal_ceiling "
                    "FROM loan_products WHERE UPPER(product_code) = 'DATA_UTILITY_LOAN';")
        row = cur.fetchone()
        if row:
            print(f"     -> [{row['id']}] {row['product_name']}: "
                  f"{float(row['max_multiplier_of_savings']) * 100:.2f}% of savings, "
                  f"cap NGN {float(row['max_principal_ceiling']):,.2f}")
        print("[SUCCESS] Bill Payments migration completed (bill_payments table, "
              "UTILITY_VENDING category, source_vending_ref).")
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    migrate_data_utility_loan()
