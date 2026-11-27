"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 6 (SELLER FULFILMENT AND SETTLEMENT)
-----------------------------------------------------------------------------
Reversible migration for the marketplace fulfilment, buyer-confirmation,
dispute and seller-settlement layer (spec §13–§16, §29 "Stage 6").

Creates (up):
  1. `marketplace_deliveries`  — a seller's fulfilment record for an order
                                 (prepare → ship → deliver) plus the buyer's
                                 confirmation of receipt (§14).
  2. `marketplace_settlements` — the seller settlement for a confirmed order:
                                 gross, commission, net payable, settlement
                                 status and the linked double-entry journal
                                 (§15). Nothing is auto-transferred.
  3. `marketplace_disputes`    — buyer/seller disputes investigated before
                                 settlement (§15).
  4. Two statutory GL accounts (1050 Marketplace Clearing, 4090 Marketplace
     Commission Income) used by the settlement engine.
  5. Idempotent extension of `journal_entries.source_module` to permit
     `MARKETPLACE_SETTLEMENT`.

All monetary columns use NUMERIC(15,2) — never floating point (spec §25).

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / guarded DO blocks / DROP ... IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.
  - Does NOT post, transfer or settle any funds. Stage 6 only RECORDS fulfilment
    and settlement; the accounting entry is posted on demand by an authorised
    officer through the API.
  - Does NOT alter the existing loan platform or approval workflow.

Usage:
  python migrations/migrate_marketplace_fulfilment_settlement.py            # up, local only
  python migrations/migrate_marketplace_fulfilment_settlement.py --down     # reverse
  python migrations/migrate_marketplace_fulfilment_settlement.py --remote    # allow non-local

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
    # 1. Deliveries + buyer confirmation (§13/§14).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_deliveries (
        id SERIAL PRIMARY KEY,
        delivery_reference VARCHAR(40) NOT NULL UNIQUE,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        merchant_id INTEGER REFERENCES public.marketplace_merchants(id) ON DELETE SET NULL,
        seller_member_id INTEGER REFERENCES public.members(id) ON DELETE SET NULL,
        carrier VARCHAR(120),
        tracking_number VARCHAR(120),
        delivery_address TEXT,
        delivery_note TEXT,
        evidence_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
        status VARCHAR(30) NOT NULL DEFAULT 'PREPARING',
        shipped_at TIMESTAMPTZ,
        delivered_at TIMESTAMPTZ,
        confirmed_at TIMESTAMPTZ,
        confirmed_by INTEGER,
        confirmation_note TEXT,
        created_by INTEGER,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_deliveries_status_check
            CHECK (status IN ('PREPARING','SHIPPED','DELIVERED','CONFIRMED','CANCELLED'))
    );
    """,
    # 2. Seller settlements (§15).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_settlements (
        id SERIAL PRIMARY KEY,
        settlement_reference VARCHAR(40) NOT NULL UNIQUE,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        merchant_id INTEGER REFERENCES public.marketplace_merchants(id) ON DELETE SET NULL,
        seller_member_id INTEGER REFERENCES public.members(id) ON DELETE SET NULL,
        gross_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        commission_percent NUMERIC(7,4) NOT NULL DEFAULT 0,
        commission_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        other_charges NUMERIC(15,2) NOT NULL DEFAULT 0,
        net_amount NUMERIC(15,2) NOT NULL DEFAULT 0,
        status VARCHAR(30) NOT NULL DEFAULT 'AWAITING_BUYER_CONFIRMATION',
        journal_entry_id INTEGER REFERENCES public.journal_entries(id) ON DELETE SET NULL,
        journal_entry_number VARCHAR(64),
        reversal_journal_entry_id INTEGER REFERENCES public.journal_entries(id) ON DELETE SET NULL,
        reversal_journal_entry_number VARCHAR(64),
        settled_at TIMESTAMPTZ,
        settled_by INTEGER,
        reversed_at TIMESTAMPTZ,
        reversed_by INTEGER,
        failure_reason TEXT,
        admin_note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_settlements_status_check
            CHECK (status IN ('AWAITING_BUYER_CONFIRMATION','PENDING_SETTLEMENT','SETTLEMENT_PROCESSING',
                              'SETTLED','SETTLEMENT_FAILED','DISPUTED','REVERSED')),
        CONSTRAINT marketplace_settlements_amounts_check
            CHECK (gross_amount >= 0 AND commission_amount >= 0 AND other_charges >= 0 AND net_amount >= 0)
    );
    """,
    # 3. Disputes (§15).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_disputes (
        id SERIAL PRIMARY KEY,
        dispute_reference VARCHAR(40) NOT NULL UNIQUE,
        order_id INTEGER NOT NULL REFERENCES public.marketplace_orders(id) ON DELETE CASCADE,
        settlement_id INTEGER REFERENCES public.marketplace_settlements(id) ON DELETE SET NULL,
        raised_by INTEGER,
        raised_by_role VARCHAR(20) NOT NULL DEFAULT 'BUYER',
        reason_category VARCHAR(40) NOT NULL DEFAULT 'OTHER',
        description TEXT,
        evidence_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
        status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
        resolution_note TEXT,
        resolved_by INTEGER,
        resolved_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_disputes_role_check
            CHECK (raised_by_role IN ('BUYER','SELLER','ADMIN')),
        CONSTRAINT marketplace_disputes_reason_check
            CHECK (reason_category IN ('NOT_RECEIVED','INCOMPLETE_DELIVERY','DEFECTIVE','WRONG_ITEM','OTHER')),
        CONSTRAINT marketplace_disputes_status_check
            CHECK (status IN ('OPEN','UNDER_REVIEW','RESOLVED','REJECTED','CANCELLED'))
    );
    """,
    # 4. Statutory GL accounts used by the settlement engine.
    """
    INSERT INTO public.chart_of_accounts (account_code, account_name, account_type, description, is_active, is_system_controlled)
    VALUES
      ('1050','Marketplace Clearing Account','ASSET','Funds held in the cooperative marketplace pool pending seller settlement',TRUE,TRUE),
      ('4090','Marketplace Commission Income','INCOME','Cooperative commission earned on marketplace sales at settlement',TRUE,TRUE)
    ON CONFLICT (account_code) DO NOTHING;
    """,
    # 5. Idempotently permit the MARKETPLACE_SETTLEMENT source module.
    """
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'journal_entries_source_module_check')
         AND (SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'journal_entries_source_module_check') NOT LIKE '%MARKETPLACE_SETTLEMENT%' THEN
        ALTER TABLE public.journal_entries DROP CONSTRAINT journal_entries_source_module_check;
      END IF;
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'journal_entries_source_module_check') THEN
        ALTER TABLE public.journal_entries ADD CONSTRAINT journal_entries_source_module_check
          CHECK (source_module = ANY (ARRAY[
            'REMITTANCE_WATERFALL','LOAN_DISBURSEMENT','LOAN_REPAYMENT','EXIT_SETTLEMENT',
            'WELFARE_PAYOUT','DIVIDEND_DISTRIBUTION','MANUAL_JOURNAL','LOAN_FORECLOSURE',
            'MEMBER_ONBOARDING','ADMINISTRATIVE_GL','INTERNAL_TRANSFER','MARKETPLACE_SETTLEMENT'
          ]::text[]));
      END IF;
    END $$;
    """,
    # 6. Indexes.
    "CREATE INDEX IF NOT EXISTS idx_mp_delivery_order ON public.marketplace_deliveries (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_delivery_merchant ON public.marketplace_deliveries (merchant_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_delivery_status ON public.marketplace_deliveries (status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_settlement_order ON public.marketplace_settlements (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_settlement_merchant ON public.marketplace_settlements (merchant_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_settlement_seller ON public.marketplace_settlements (seller_member_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_settlement_status ON public.marketplace_settlements (status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_dispute_order ON public.marketplace_disputes (order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_dispute_status ON public.marketplace_disputes (status);",
    # 7. RLS parity with the existing marketplace tables (permissive).
    "ALTER TABLE public.marketplace_deliveries ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_deliveries\" ON public.marketplace_deliveries;",
    "CREATE POLICY \"Permissive full access for marketplace_deliveries\" ON public.marketplace_deliveries FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_settlements ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_settlements\" ON public.marketplace_settlements;",
    "CREATE POLICY \"Permissive full access for marketplace_settlements\" ON public.marketplace_settlements FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_disputes ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_disputes\" ON public.marketplace_disputes;",
    "CREATE POLICY \"Permissive full access for marketplace_disputes\" ON public.marketplace_disputes FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    # 1. Restore journal source_module CHECK WITHOUT the marketplace module.
    """
    DO $$
    BEGIN
      IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'journal_entries_source_module_check')
         AND (SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'journal_entries_source_module_check') LIKE '%MARKETPLACE_SETTLEMENT%' THEN
        ALTER TABLE public.journal_entries DROP CONSTRAINT journal_entries_source_module_check;
        ALTER TABLE public.journal_entries ADD CONSTRAINT journal_entries_source_module_check
          CHECK (source_module = ANY (ARRAY[
            'REMITTANCE_WATERFALL','LOAN_DISBURSEMENT','LOAN_REPAYMENT','EXIT_SETTLEMENT',
            'WELFARE_PAYOUT','DIVIDEND_DISTRIBUTION','MANUAL_JOURNAL','LOAN_FORECLOSURE',
            'MEMBER_ONBOARDING','ADMINISTRATIVE_GL','INTERNAL_TRANSFER'
          ]::text[]));
      END IF;
    END $$;
    """,
    # 2. Remove the Stage 6 GL accounts only when nothing references them.
    """
    DELETE FROM public.chart_of_accounts
    WHERE account_code IN ('1050','4090')
      AND id NOT IN (SELECT account_id FROM public.journal_entry_lines WHERE account_id IS NOT NULL);
    """,
    # 3. Drop policies and tables.
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_disputes\" ON public.marketplace_disputes;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_settlements\" ON public.marketplace_settlements;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_deliveries\" ON public.marketplace_deliveries;",
    "DROP TABLE IF EXISTS public.marketplace_disputes;",
    "DROP TABLE IF EXISTS public.marketplace_settlements;",
    "DROP TABLE IF EXISTS public.marketplace_deliveries;",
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
    print(f"CO-CARE MARKETPLACE STAGE 6 MIGRATION — {direction.upper()}")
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
        print(f"[SUCCESS] Marketplace fulfilment/settlement migration ({direction}) completed.")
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
