"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 4 (INTERNAL PURCHASE WORKFLOW)
-----------------------------------------------------------------------------
Reversible migration for the marketplace internal purchase/order layer.

Creates (up):
  1. `marketplace_orders`               — a member purchase (spec §9–§12).
  2. `marketplace_order_items`          — line items (product snapshot + qty).
  3. `marketplace_purchase_financing`   — financing requests for options B/C
                                          (linked to the loan platform in
                                          Stage 5; no approval engine here).
  4. `marketplace_payments`             — payment/deposit records (intent only;
                                          confirmation + ledger posting are later
                                          stages — nothing is auto-confirmed).
  5. `marketplace_order_status_history` — full, append-only order timeline.

All monetary columns use NUMERIC(15,2) — never floating point (spec §25).

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / DROP ... IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.
  - Does NOT create/alter/approve anything in the existing loan platform.
    Stage 4 only RECORDS the member's financing request; routing it into the
    loan platform is Stage 5.

Usage:
  python migrations/migrate_marketplace_orders.py            # up, local only
  python migrations/migrate_marketplace_orders.py --down     # reverse
  python migrations/migrate_marketplace_orders.py --remote    # allow non-local

Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(dotenv_path=ROOT / ".env", override=True)

try:
    import psycopg2
except ImportError:  # pragma: no cover
    print("[FAIL] psycopg2 is required. Install it before running this migration.")
    sys.exit(1)


UP_STATEMENTS = [
    # 1. Orders (a member purchase).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_orders (
        id SERIAL PRIMARY KEY,
        order_reference VARCHAR(40) NOT NULL UNIQUE,
        buyer_member_id INTEGER NOT NULL REFERENCES public.members(id),
        merchant_id INTEGER NOT NULL REFERENCES public.marketplace_merchants(id),
        payment_option VARCHAR(30) NOT NULL,
        subtotal NUMERIC(15,2) NOT NULL DEFAULT 0,
        deposit_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        financing_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        total_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        payment_method VARCHAR(40),
        deposit_reference VARCHAR(60),
        order_status VARCHAR(30) NOT NULL DEFAULT 'AWAITING_PAYMENT',
        payment_status VARCHAR(30) NOT NULL DEFAULT 'UNPAID',
        financing_status VARCHAR(30) NOT NULL DEFAULT 'NOT_REQUESTED',
        delivery_status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
        delivery_address TEXT,
        buyer_note TEXT,
        expected_delivery_date DATE,
        cancelled_at TIMESTAMPTZ,
        cancelled_reason TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_orders_payment_option_check
            CHECK (payment_option IN ('PAY_UPFRONT','DEPOSIT_PLUS_FINANCING','FULL_FINANCING')),
        CONSTRAINT marketplace_orders_status_check
            CHECK (order_status IN ('AWAITING_PAYMENT','FINANCING_PENDING','APPROVED','PROCESSING',
                                    'AWAITING_DELIVERY','DELIVERED','COMPLETED','CANCELLED','DISPUTED')),
        CONSTRAINT marketplace_orders_payment_status_check
            CHECK (payment_status IN ('UNPAID','DEPOSIT_PAID','PARTIAL','PAID','REFUNDED')),
        CONSTRAINT marketplace_orders_financing_status_check
            CHECK (financing_status IN ('NOT_REQUESTED','SUBMITTED','UNDER_REVIEW','PENDING_INFO',
                                        'APPROVED','REJECTED','CANCELLED','DISBURSED','COMPLETED')),
        CONSTRAINT marketplace_orders_delivery_status_check
            CHECK (delivery_status IN ('PENDING','PREPARING','SHIPPED','DELIVERED','CONFIRMED','CANCELLED'))
    );
    """,
    # 2. Order line items.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_order_items (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        product_id INTEGER REFERENCES public.marketplace_products(id) ON DELETE SET NULL,
        product_title VARCHAR(200) NOT NULL,
        unit_of_measure VARCHAR(50),
        variation VARCHAR(200),
        unit_price NUMERIC(15,2) NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        line_total NUMERIC(15,2) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 3. Purchase financing requests (options B & C). Recorded here in Stage 4;
    #    routed into the existing loan platform in Stage 5.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_purchase_financing (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        member_id INTEGER NOT NULL REFERENCES public.members(id),
        financing_reference VARCHAR(40) NOT NULL UNIQUE,
        financing_option VARCHAR(30) NOT NULL,
        product_summary VARCHAR(300),
        store_summary VARCHAR(200),
        total_purchase_value NUMERIC(15,2) NOT NULL,
        member_deposit NUMERIC(15,2) NOT NULL DEFAULT 0,
        financing_amount NUMERIC(15,2) NOT NULL,
        quantity INTEGER,
        supporting_documents JSONB NOT NULL DEFAULT '[]'::jsonb,
        status VARCHAR(30) NOT NULL DEFAULT 'SUBMITTED',
        loan_application_reference VARCHAR(60),
        decision_by INTEGER,
        decision_at TIMESTAMPTZ,
        decision_note TEXT,
        application_date TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_financing_option_check
            CHECK (financing_option IN ('DEPOSIT_PLUS_FINANCING','FULL_FINANCING')),
        CONSTRAINT marketplace_financing_status_check
            CHECK (status IN ('SUBMITTED','UNDER_REVIEW','PENDING_INFO','APPROVED','REJECTED',
                              'CANCELLED','DISBURSED','COMPLETED'))
    );
    """,
    # 4. Payments / deposits (recorded as intent; never auto-confirmed here).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_payments (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        member_id INTEGER NOT NULL REFERENCES public.members(id),
        payment_reference VARCHAR(60),
        amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        payment_type VARCHAR(30) NOT NULL DEFAULT 'FULL_PAYMENT',
        payment_method VARCHAR(40),
        status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        recorded_by INTEGER,
        confirmed_at TIMESTAMPTZ,
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_payments_type_check
            CHECK (payment_type IN ('FULL_PAYMENT','DEPOSIT','BALANCE')),
        CONSTRAINT marketplace_payments_status_check
            CHECK (status IN ('PENDING','CONFIRMED','FAILED','REFUNDED'))
    );
    """,
    # 5. Append-only order timeline (member purchase history — spec §12).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_order_status_history (
        id SERIAL PRIMARY KEY,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        old_status VARCHAR(30),
        new_status VARCHAR(30) NOT NULL,
        changed_by VARCHAR(120),
        changed_by_role VARCHAR(40),
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 6. Indexes.
    "CREATE INDEX IF NOT EXISTS idx_mp_order_buyer ON public.marketplace_orders (buyer_member_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_order_merchant ON public.marketplace_orders (merchant_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_order_status ON public.marketplace_orders (order_status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_order_item_order ON public.marketplace_order_items (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_financing_order ON public.marketplace_purchase_financing (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_financing_member ON public.marketplace_purchase_financing (member_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_payment_order ON public.marketplace_payments (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_order_history_order ON public.marketplace_order_status_history (order_id);",
    # 7. RLS parity with the existing marketplace tables (permissive).
    "ALTER TABLE public.marketplace_orders ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_orders\" ON public.marketplace_orders;",
    "CREATE POLICY \"Permissive full access for marketplace_orders\" ON public.marketplace_orders FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_order_items ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_order_items\" ON public.marketplace_order_items;",
    "CREATE POLICY \"Permissive full access for marketplace_order_items\" ON public.marketplace_order_items FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_purchase_financing ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_purchase_financing\" ON public.marketplace_purchase_financing;",
    "CREATE POLICY \"Permissive full access for marketplace_purchase_financing\" ON public.marketplace_purchase_financing FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_payments ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_payments\" ON public.marketplace_payments;",
    "CREATE POLICY \"Permissive full access for marketplace_payments\" ON public.marketplace_payments FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_order_status_history ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_order_status_history\" ON public.marketplace_order_status_history;",
    "CREATE POLICY \"Permissive full access for marketplace_order_status_history\" ON public.marketplace_order_status_history FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_order_status_history\" ON public.marketplace_order_status_history;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_payments\" ON public.marketplace_payments;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_purchase_financing\" ON public.marketplace_purchase_financing;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_order_items\" ON public.marketplace_order_items;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_orders\" ON public.marketplace_orders;",
    "DROP TABLE IF EXISTS public.marketplace_order_status_history;",
    "DROP TABLE IF EXISTS public.marketplace_payments;",
    "DROP TABLE IF EXISTS public.marketplace_purchase_financing;",
    "DROP TABLE IF EXISTS public.marketplace_order_items;",
    "DROP TABLE IF EXISTS public.marketplace_orders;",
]


def _connect():
    from wbmf_db import WealthbridgeDB
    creds = WealthbridgeDB._parse_pg_creds()
    return creds, psycopg2.connect(
        host=creds["host"],
        port=creds["port"],
        user=creds["user"],
        password=creds["password"],
        dbname=creds["dbname"],
        sslmode=creds.get("sslmode", "require"),
        connect_timeout=15,
    )


def migrate(direction: str = "up", allow_remote: bool = False) -> int:
    print("=" * 70)
    print(f"CO-CARE MARKETPLACE STAGE 4 MIGRATION — {direction.upper()}")
    print("=" * 70)

    creds, conn = _connect()
    is_local = creds["host"] in ("127.0.0.1", "localhost", "::1")
    print(f"[CHECK] Target: host={creds['host']} port={creds['port']} dbname={creds['dbname']}")

    if not is_local and not allow_remote:
        print(f"[FAIL] Refusing to run against non-local host '{creds['host']}'. Pass --remote to override.")
        conn.close()
        return 1

    statements = UP_STATEMENTS if direction == "up" else DOWN_STATEMENTS
    try:
        conn.autocommit = True
        cur = conn.cursor()
        try:
            for i, stmt in enumerate(statements, 1):
                cur.execute(stmt)
                print(f"  [{i}/{len(statements)}] OK")
        finally:
            cur.close()
        print(f"[SUCCESS] Marketplace order migration ({direction}) completed.")
        return 0
    except Exception as exc:
        print(f"[FAIL] Migration error: {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    direction = "down" if "--down" in sys.argv else "up"
    allow_remote = "--remote" in sys.argv
    sys.exit(migrate(direction=direction, allow_remote=allow_remote))
