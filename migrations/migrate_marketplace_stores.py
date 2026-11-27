"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 2 (INTERNAL MARKET STORES)
-----------------------------------------------------------------------------
Reversible migration for the marketplace store layer.

Adds / creates (up):
  1. Store profile & approval columns on `marketplace_merchants`
     (the existing store table; `member_id` is already UNIQUE, which is the
     spec's "one store per member" constraint).
  2. Extended store status set: PENDING_APPROVAL, APPROVED (Active),
     SUSPENDED, CLOSED, REJECTED.
  3. `marketplace_store_categories` (admin-managed store category reference).
  4. `marketplace_store_status_history` (spec section 25: status history).

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / DROP CONSTRAINT IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.

Usage:
  python migrations/migrate_marketplace_stores.py            # up, local only
  python migrations/migrate_marketplace_stores.py --down     # reverse
  python migrations/migrate_marketplace_stores.py --remote    # allow non-local

Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import os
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


SEED_CATEGORIES = [
    ("Foodstuff & Groceries", "Rice, oils, provisions, foodstuff and general groceries."),
    ("Agriculture & Farm Produce", "Farm produce, livestock, seeds, agro-inputs and agribusiness."),
    ("Fashion & Clothing", "Clothing, footwear, fabrics, tailoring and fashion accessories."),
    ("Electronics & Gadgets", "Phones, computers, electronics and related accessories."),
    ("Household & Home Appliances", "Home appliances, kitchenware and household items."),
    ("Furniture & Interiors", "Furniture, fittings and interior decoration."),
    ("Building Materials & Hardware", "Cement, tiles, plumbing, electricals and hardware."),
    ("Health & Beauty", "Personal care, cosmetics, wellness and pharmacy."),
    ("Books & Stationery", "Books, school supplies and office stationery."),
    ("Professional Services", "Consulting, legal, accounting and other professional services."),
    ("Transport & Logistics", "Haulage, courier and logistics services."),
    ("Hospitality & Catering", "Catering, event and hospitality services."),
    ("Others", "Any other trade not covered by the listed categories."),
]


UP_STATEMENTS = [
    # 1. Store profile + approval columns on the existing store table.
    """
    ALTER TABLE public.marketplace_merchants
        ADD COLUMN IF NOT EXISTS store_description TEXT,
        ADD COLUMN IF NOT EXISTS logo_url TEXT,
        ADD COLUMN IF NOT EXISTS contact_phone VARCHAR(30),
        ADD COLUMN IF NOT EXISTS contact_email VARCHAR(150),
        ADD COLUMN IF NOT EXISTS store_location VARCHAR(200),
        ADD COLUMN IF NOT EXISTS approved_by INTEGER,
        ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ,
        ADD COLUMN IF NOT EXISTS approval_note TEXT,
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP;
    """,
    # 2. Wider status set.
    "ALTER TABLE public.marketplace_merchants DROP CONSTRAINT IF EXISTS marketplace_merchants_status_check;",
    """
    ALTER TABLE public.marketplace_merchants
        ADD CONSTRAINT marketplace_merchants_status_check
        CHECK (status IN ('PENDING_APPROVAL','APPROVED','SUSPENDED','CLOSED','REJECTED'));
    """,
    "CREATE INDEX IF NOT EXISTS idx_mp_merchant_status ON public.marketplace_merchants (status);",
    # 3. Store categories.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_store_categories (
        id SERIAL PRIMARY KEY,
        name VARCHAR(100) NOT NULL UNIQUE,
        description TEXT,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        sort_order INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 4. Store status history.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_store_status_history (
        id SERIAL PRIMARY KEY,
        store_id INTEGER NOT NULL REFERENCES public.marketplace_merchants(id) ON DELETE CASCADE,
        old_status TEXT,
        new_status TEXT NOT NULL,
        changed_by VARCHAR(50),
        changed_by_role TEXT,
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_mp_store_history ON public.marketplace_store_status_history (store_id, created_at);",
    # 5. RLS parity with the existing marketplace tables (permissive; app connects as postgres owner).
    "ALTER TABLE public.marketplace_store_categories ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_store_categories\" ON public.marketplace_store_categories;",
    "CREATE POLICY \"Permissive full access for marketplace_store_categories\" ON public.marketplace_store_categories FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_store_status_history ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_store_status_history\" ON public.marketplace_store_status_history;",
    "CREATE POLICY \"Permissive full access for marketplace_store_status_history\" ON public.marketplace_store_status_history FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_store_status_history\" ON public.marketplace_store_status_history;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_store_categories\" ON public.marketplace_store_categories;",
    "DROP TABLE IF EXISTS public.marketplace_store_status_history;",
    "DROP TABLE IF EXISTS public.marketplace_store_categories;",
    "DROP INDEX IF EXISTS public.idx_mp_merchant_status;",
    "ALTER TABLE public.marketplace_merchants DROP CONSTRAINT IF EXISTS marketplace_merchants_status_check;",
    """
    ALTER TABLE public.marketplace_merchants
        ADD CONSTRAINT marketplace_merchants_status_check
        CHECK (status IN ('PENDING_APPROVAL','APPROVED','SUSPENDED'));
    """,
    """
    ALTER TABLE public.marketplace_merchants
        DROP COLUMN IF EXISTS store_description,
        DROP COLUMN IF EXISTS logo_url,
        DROP COLUMN IF EXISTS contact_phone,
        DROP COLUMN IF EXISTS contact_email,
        DROP COLUMN IF EXISTS store_location,
        DROP COLUMN IF EXISTS approved_by,
        DROP COLUMN IF EXISTS approved_at,
        DROP COLUMN IF EXISTS approval_note,
        DROP COLUMN IF EXISTS updated_at;
    """,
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


def _seed_categories(conn):
    cur = conn.cursor()
    try:
        cur.execute("SELECT COUNT(*) FROM public.marketplace_store_categories;")
        if cur.fetchone()[0] == 0:
            for idx, (name, desc) in enumerate(SEED_CATEGORIES):
                cur.execute(
                    """
                    INSERT INTO public.marketplace_store_categories (name, description, sort_order)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (name) DO NOTHING;
                    """,
                    (name, desc, idx),
                )
            print(f"[SUCCESS] Seeded {len(SEED_CATEGORIES)} store categories.")
        else:
            print("[SKIP] Store categories already seeded.")
    finally:
        cur.close()


def migrate(direction: str = "up", allow_remote: bool = False) -> int:
    print("=" * 70)
    print(f"CO-CARE MARKETPLACE STAGE 2 MIGRATION — {direction.upper()}")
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

        if direction == "up":
            _seed_categories(conn)
        print(f"[SUCCESS] Marketplace store migration ({direction}) completed.")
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
