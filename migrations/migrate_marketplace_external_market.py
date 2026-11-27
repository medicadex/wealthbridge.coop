"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 7 (EXTERNAL MARKET / SUREGIFT VOUCHERS)
-----------------------------------------------------------------------------
Reversible migration for the External Market layer (spec §17–§21, §29
"Stage 7"): member external purchase requests, the cooperative approval and
payment flow, and the secure storage of the SureGift voucher once (and ONLY
when) the provider confirms the transaction.

Creates (up):
  1. `marketplace_external_requests`       — a member's external purchase
                                             request and its lifecycle (§18/§20).
  2. `marketplace_external_vouchers`       — the provider voucher record once
                                             generated; voucher codes are stored
                                             securely and only ever returned to
                                             the owning member or an admin (§19).
  3. `marketplace_external_status_history` — append-only request timeline
                                             (traceability / reconciliation).

All monetary columns use NUMERIC(15,2) — never floating point (spec §25).

NOTHING is fabricated and NOTHING is auto-confirmed: voucher rows are only ever
created when the SureGift adapter returns a provider-confirmed success. Until the
official SureGift API documentation and credentials are supplied the adapter
stays "NOT_CONFIGURED" and no voucher row is written.

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / guarded DO blocks / DROP ... IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.
  - Does NOT create/alter/approve anything in the existing loan platform.
  - Does NOT post, transfer or settle any funds.

Usage:
  python migrations/migrate_marketplace_external_market.py            # up, local only
  python migrations/migrate_marketplace_external_market.py --down     # reverse
  python migrations/migrate_marketplace_external_market.py --remote    # allow non-local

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
    # 1. External purchase requests (§18/§20).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_external_requests (
        id SERIAL PRIMARY KEY,
        request_reference VARCHAR(40) NOT NULL UNIQUE,
        member_id INTEGER NOT NULL REFERENCES public.members(id) ON DELETE CASCADE,
        requested_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        currency VARCHAR(8) NOT NULL DEFAULT 'NGN',
        preferred_product VARCHAR(200),
        preferred_merchant VARCHAR(200),
        product_description TEXT,
        quantity INTEGER NOT NULL DEFAULT 1,
        purpose TEXT,
        additional_info TEXT,
        status VARCHAR(30) NOT NULL DEFAULT 'REQUEST_SUBMITTED',
        payment_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        approved_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        commission_percent NUMERIC(7,4) NOT NULL DEFAULT 0,
        commission_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        payable_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        linked_loan_id INTEGER REFERENCES public.loans(id) ON DELETE SET NULL,
        linked_loan_reference VARCHAR(64),
        decided_by INTEGER,
        decided_at TIMESTAMPTZ,
        decision_note TEXT,
        failure_reason TEXT,
        cancellation_reason TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_external_requests_status_check
            CHECK (status IN ('REQUEST_SUBMITTED','UNDER_REVIEW','APPROVED','REJECTED',
                              'AWAITING_PAYMENT','PROCESSING_WITH_SUREGIFT','VOUCHER_GENERATED',
                              'VOUCHER_DELIVERED','FAILED','CANCELLED','REFUNDED')),
        CONSTRAINT marketplace_external_requests_payment_status_check
            CHECK (payment_status IN ('PENDING','PAID','FAILED','REFUNDED')),
        CONSTRAINT marketplace_external_requests_amounts_check
            CHECK (requested_amount >= 0 AND approved_amount >= 0
                   AND commission_amount >= 0 AND payable_amount >= 0)
    );
    """,
    # 2. Generated vouchers — written ONLY on provider-confirmed success (§20).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_external_vouchers (
        id SERIAL PRIMARY KEY,
        voucher_reference VARCHAR(64) NOT NULL UNIQUE,
        request_id INTEGER NOT NULL REFERENCES public.marketplace_external_requests(id) ON DELETE CASCADE,
        member_id INTEGER NOT NULL REFERENCES public.members(id) ON DELETE CASCADE,
        provider VARCHAR(40) NOT NULL DEFAULT 'SUREGIFT',
        provider_transaction_reference VARCHAR(120),
        product_code VARCHAR(80),
        denomination NUMERIC(15,2) NOT NULL DEFAULT 0,
        currency VARCHAR(8) NOT NULL DEFAULT 'NGN',
        voucher_code TEXT,
        voucher_pin TEXT,
        voucher_serial VARCHAR(80),
        redemption_instructions TEXT,
        status VARCHAR(30) NOT NULL DEFAULT 'PENDING',
        idempotency_key VARCHAR(80) NOT NULL UNIQUE,
        failure_reason TEXT,
        provider_response JSONB NOT NULL DEFAULT '{}'::jsonb,
        generated_at TIMESTAMPTZ,
        delivered_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_external_vouchers_status_check
            CHECK (status IN ('PENDING','PROCESSING','GENERATED','DELIVERED',
                              'FAILED','CANCELLED','REFUNDED'))
    );
    """,
    # 3. Append-only request timeline.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_external_status_history (
        id SERIAL PRIMARY KEY,
        request_id INTEGER NOT NULL REFERENCES public.marketplace_external_requests(id) ON DELETE CASCADE,
        old_status VARCHAR(30),
        new_status VARCHAR(30) NOT NULL,
        changed_by VARCHAR(64),
        changed_by_role VARCHAR(30),
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 4. Indexes.
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_req_member ON public.marketplace_external_requests (member_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_req_status ON public.marketplace_external_requests (status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_vou_request ON public.marketplace_external_vouchers (request_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_vou_member ON public.marketplace_external_vouchers (member_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_vou_status ON public.marketplace_external_vouchers (status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_ext_hist_request ON public.marketplace_external_status_history (request_id);",
    # 5. RLS parity with the existing marketplace tables (permissive).
    "ALTER TABLE public.marketplace_external_requests ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_requests\" ON public.marketplace_external_requests;",
    "CREATE POLICY \"Permissive full access for marketplace_external_requests\" ON public.marketplace_external_requests FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_external_vouchers ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_vouchers\" ON public.marketplace_external_vouchers;",
    "CREATE POLICY \"Permissive full access for marketplace_external_vouchers\" ON public.marketplace_external_vouchers FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_external_status_history ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_status_history\" ON public.marketplace_external_status_history;",
    "CREATE POLICY \"Permissive full access for marketplace_external_status_history\" ON public.marketplace_external_status_history FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_status_history\" ON public.marketplace_external_status_history;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_vouchers\" ON public.marketplace_external_vouchers;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_external_requests\" ON public.marketplace_external_requests;",
    "DROP TABLE IF EXISTS public.marketplace_external_status_history;",
    "DROP TABLE IF EXISTS public.marketplace_external_vouchers;",
    "DROP TABLE IF EXISTS public.marketplace_external_requests;",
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
    print(f"CO-CARE MARKETPLACE STAGE 7 MIGRATION (EXTERNAL MARKET) — {direction.upper()}")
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
        print(f"[SUCCESS] External Market migration ({direction}) completed.")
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
