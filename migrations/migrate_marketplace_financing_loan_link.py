"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 5 (LOAN PLATFORM INTEGRATION)
-----------------------------------------------------------------------------
Reversible migration linking marketplace purchase financing to the EXISTING
loan platform, and adding marketplace-admin-controlled settings.

Creates (up):
  1. loans.loan_category       — 'STANDARD' (default) or 'MARKETPLACE_PURCHASE'.
  2. loans.source_order_id     — the marketplace order that financed the loan.
  3. loans.source_financing_id — the marketplace_purchase_financing row.
  4. marketplace_purchase_financing.loan_id — the linked loan platform record.
  5. marketplace_settings      — marketplace-admin-controlled charges,
                                 commissions, financing profit and mode.

These columns are ADDITIVE. No existing loan/product/financial row is altered,
deleted or truncated, and the loan approval workflow is untouched (marketplace
financing simply enters the same pipeline as a tagged category).

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / guarded DO blocks / DROP ... IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.
  - Does NOT create/alter/approve anything automatically in the loan platform.

Usage:
  python migrations/migrate_marketplace_financing_loan_link.py            # up, local only
  python migrations/migrate_marketplace_financing_loan_link.py --down     # reverse
  python migrations/migrate_marketplace_financing_loan_link.py --remote    # allow non-local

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
    # 1. Tag marketplace purchase-financing loans as a distinct category
    #    (spec §11: "Loan/Purchase Type: MARKETPLACE PURCHASE").
    "ALTER TABLE public.loans ADD COLUMN IF NOT EXISTS loan_category VARCHAR(40) NOT NULL DEFAULT 'STANDARD';",
    # 2/3. Link the loan back to the marketplace purchase that originated it.
    "ALTER TABLE public.loans ADD COLUMN IF NOT EXISTS source_order_id INTEGER;",
    "ALTER TABLE public.loans ADD COLUMN IF NOT EXISTS source_financing_id INTEGER;",
    # 4. Link the financing request back to the loan platform record.
    "ALTER TABLE public.marketplace_purchase_financing ADD COLUMN IF NOT EXISTS loan_id INTEGER;",
    # 5. Guarded CHECK on the new category (existing rows default to STANDARD).
    """
    DO $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'loans_loan_category_check') THEN
        ALTER TABLE public.loans ADD CONSTRAINT loans_loan_category_check
          CHECK (loan_category IN ('STANDARD','MARKETPLACE_PURCHASE'));
      END IF;
    END $$;
    """,
    # 6. Referential integrity between the loan platform and the marketplace.
    """
    DO $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'loans_source_order_fk') THEN
        ALTER TABLE public.loans ADD CONSTRAINT loans_source_order_fk
          FOREIGN KEY (source_order_id) REFERENCES public.marketplace_orders(id) ON DELETE SET NULL;
      END IF;
    END $$;
    """,
    """
    DO $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'loans_source_financing_fk') THEN
        ALTER TABLE public.loans ADD CONSTRAINT loans_source_financing_fk
          FOREIGN KEY (source_financing_id) REFERENCES public.marketplace_purchase_financing(id) ON DELETE SET NULL;
      END IF;
    END $$;
    """,
    """
    DO $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'mp_financing_loan_fk') THEN
        ALTER TABLE public.marketplace_purchase_financing ADD CONSTRAINT mp_financing_loan_fk
          FOREIGN KEY (loan_id) REFERENCES public.loans(id) ON DELETE SET NULL;
      END IF;
    END $$;
    """,
    # 7. Marketplace-admin-controlled settings (spec §16, §27).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_settings (
        id SERIAL PRIMARY KEY,
        setting_key VARCHAR(60) NOT NULL UNIQUE,
        setting_value TEXT,
        data_type VARCHAR(20) NOT NULL DEFAULT 'TEXT',
        category VARCHAR(40) NOT NULL DEFAULT 'GENERAL',
        description TEXT,
        updated_by VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT marketplace_settings_type_check
            CHECK (data_type IN ('TEXT','DECIMAL','INTEGER','BOOLEAN'))
    );
    """,
    # 8. Seed defaults — NON-RESTRICTIVE by default (spec §9): zero charges,
    #    zero financing profit, qualification disabled until the cooperative
    #    adopts its actual requirements.
    """
    INSERT INTO public.marketplace_settings (setting_key, setting_value, data_type, category, description) VALUES
      ('store_opening_fee','0.00','DECIMAL','CHARGES','Fee charged to a member to open a store.'),
      ('sales_commission_percent','0.00','DECIMAL','CHARGES','Cooperative commission (%) deducted from each sale at settlement.'),
      ('buyer_financing_profit_percent','0.00','DECIMAL','CHARGES','Profit (%) added to the buyer''s cooperative financing repayment.'),
      ('voucher_commission_percent','0.00','DECIMAL','CHARGES','Commission (%) on External Market voucher generation.'),
      ('financing_mode','LINKED_TO_MARKETPLACE','TEXT','FINANCING','How cooperative purchase financing is funded: DEBIT_SAVINGS | ORDINARY_LOAN_2X | APPROVED_SALES_LIMIT | LINKED_TO_MARKETPLACE.'),
      ('financing_qualification_enabled','false','BOOLEAN','FINANCING','When true, enforces the configured purchase qualification rules (default: disabled).'),
      ('default_financing_tenure_months','6','INTEGER','FINANCING','Default repayment tenure (months) for marketplace purchase financing.'),
      ('buyer_confirmation_window_days','7','INTEGER','FULFILMENT','Days a buyer has to confirm delivery before auto-escalation.')
    ON CONFLICT (setting_key) DO NOTHING;
    """,
    # 9. Indexes.
    "CREATE INDEX IF NOT EXISTS idx_loans_category ON public.loans (loan_category);",
    "CREATE INDEX IF NOT EXISTS idx_loans_source_order ON public.loans (source_order_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_financing_loan ON public.marketplace_purchase_financing (loan_id);",
    # 10. RLS parity with the existing marketplace tables (permissive).
    "ALTER TABLE public.marketplace_settings ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_settings\" ON public.marketplace_settings;",
    "CREATE POLICY \"Permissive full access for marketplace_settings\" ON public.marketplace_settings FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_settings\" ON public.marketplace_settings;",
    "DROP TABLE IF EXISTS public.marketplace_settings;",
    "DROP INDEX IF EXISTS public.idx_mp_financing_loan;",
    "DROP INDEX IF EXISTS public.idx_loans_source_order;",
    "DROP INDEX IF EXISTS public.idx_loans_category;",
    "ALTER TABLE public.marketplace_purchase_financing DROP CONSTRAINT IF EXISTS mp_financing_loan_fk;",
    "ALTER TABLE public.loans DROP CONSTRAINT IF EXISTS loans_source_financing_fk;",
    "ALTER TABLE public.loans DROP CONSTRAINT IF EXISTS loans_source_order_fk;",
    "ALTER TABLE public.loans DROP CONSTRAINT IF EXISTS loans_loan_category_check;",
    "ALTER TABLE public.marketplace_purchase_financing DROP COLUMN IF EXISTS loan_id;",
    "ALTER TABLE public.loans DROP COLUMN IF EXISTS source_financing_id;",
    "ALTER TABLE public.loans DROP COLUMN IF EXISTS source_order_id;",
    "ALTER TABLE public.loans DROP COLUMN IF EXISTS loan_category;",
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
    print(f"CO-CARE MARKETPLACE STAGE 5 MIGRATION — {direction.upper()}")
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
        print(f"[SUCCESS] Marketplace financing/loan-link migration ({direction}) completed.")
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
