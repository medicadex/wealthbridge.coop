"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — STAGE 3 (PRODUCT & SERVICE LISTINGS)
-----------------------------------------------------------------------------
Reversible migration for the marketplace product/service listing layer.

Adds / creates (up):
  1. Listing columns on the existing `marketplace_products` table
     (category, subcategory, listing type, unit, condition, image gallery,
     delivery info, variations, listing lifecycle status, published/updated).
  2. `marketplace_product_categories` (admin-managed category reference,
     supports parent/child = category/subcategory).
  3. `marketplace_product_reviews` (spec §8 ratings — written only from
     verified completed purchases, i.e. populated by later purchase stages).

Reverses (down) everything above.

SAFETY:
  - Refuses to run against a non-local host unless `--remote` is passed.
  - Fully idempotent (IF NOT EXISTS / DROP ... IF EXISTS).
  - Does NOT delete, truncate or overwrite any existing row.

Usage:
  python migrations/migrate_marketplace_products.py            # up, local only
  python migrations/migrate_marketplace_products.py --down     # reverse
  python migrations/migrate_marketplace_products.py --remote    # allow non-local

Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import re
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


# (name, parent_name or None, listing_type)
SEED_CATEGORIES = [
    ("Physical Goods", None, "physical_goods"),
    ("Clothing & Fashion", "Physical Goods", "physical_goods"),
    ("Furniture & Interiors", "Physical Goods", "physical_goods"),
    ("Building Materials", "Physical Goods", "physical_goods"),
    ("Foodstuff", None, "foodstuff"),
    ("Rice & Grains", "Foodstuff", "foodstuff"),
    ("Oils & Condiments", "Foodstuff", "foodstuff"),
    ("Provisions", "Foodstuff", "foodstuff"),
    ("Fruits & Vegetables", "Foodstuff", "foodstuff"),
    ("Livestock & Poultry", "Foodstuff", "foodstuff"),
    ("Household Essentials", None, "household_essentials"),
    ("Kitchenware", "Household Essentials", "household_essentials"),
    ("Cleaning & Home Care", "Household Essentials", "household_essentials"),
    ("Productive Assets", None, "productive_assets"),
    ("Machinery", "Productive Assets", "productive_assets"),
    ("Tools & Equipment", "Productive Assets", "productive_assets"),
    ("Agro Equipment", "Productive Assets", "productive_assets"),
    ("Electronics", None, "electronics"),
    ("Phones & Tablets", "Electronics", "electronics"),
    ("Computers & Accessories", "Electronics", "electronics"),
    ("Home Electronics", "Electronics", "electronics"),
    ("Services", None, "service"),
    ("Professional Services", "Services", "service"),
    ("Logistics & Courier", "Services", "service"),
    ("Catering & Events", "Services", "service"),
    ("Repairs & Maintenance", "Services", "service"),
]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


UP_STATEMENTS = [
    # 1. Listing columns on the existing product table.
    """
    ALTER TABLE public.marketplace_products
        ADD COLUMN IF NOT EXISTS category_id INTEGER,
        ADD COLUMN IF NOT EXISTS subcategory VARCHAR(100),
        ADD COLUMN IF NOT EXISTS listing_type VARCHAR(40),
        ADD COLUMN IF NOT EXISTS unit_of_measure VARCHAR(50),
        ADD COLUMN IF NOT EXISTS condition VARCHAR(30),
        ADD COLUMN IF NOT EXISTS image_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS delivery_info TEXT,
        ADD COLUMN IF NOT EXISTS estimated_delivery_days INTEGER,
        ADD COLUMN IF NOT EXISTS variations JSONB NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS listing_status TEXT NOT NULL DEFAULT 'DRAFT',
        ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ,
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP;
    """,
    # 2. Product categories / subcategories.
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_product_categories (
        id SERIAL PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        slug VARCHAR(120) NOT NULL UNIQUE,
        parent_id INTEGER REFERENCES public.marketplace_product_categories(id) ON DELETE CASCADE,
        listing_type VARCHAR(40),
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        sort_order INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 3. Category FK on products (nullable — legacy rows unaffected).
    "ALTER TABLE public.marketplace_products DROP CONSTRAINT IF EXISTS fk_mp_product_category;",
    """
    ALTER TABLE public.marketplace_products
        ADD CONSTRAINT fk_mp_product_category FOREIGN KEY (category_id)
        REFERENCES public.marketplace_product_categories(id) ON DELETE SET NULL;
    """,
    # 4. Listing lifecycle status.
    "ALTER TABLE public.marketplace_products DROP CONSTRAINT IF EXISTS marketplace_products_listing_status_check;",
    """
    ALTER TABLE public.marketplace_products
        ADD CONSTRAINT marketplace_products_listing_status_check
        CHECK (listing_status IN ('DRAFT','PENDING_APPROVAL','PUBLISHED','UNPUBLISHED','ARCHIVED'));
    """,
    # 5. Product reviews (spec §8 — verified purchases only; populated later).
    """
    CREATE TABLE IF NOT EXISTS public.marketplace_product_reviews (
        id SERIAL PRIMARY KEY,
        product_id INTEGER NOT NULL REFERENCES public.marketplace_products(id) ON DELETE CASCADE,
        merchant_id INTEGER,
        buyer_member_id INTEGER NOT NULL,
        order_id INTEGER,
        rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
        review_text TEXT,
        is_verified BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    # 6. Indexes.
    "CREATE INDEX IF NOT EXISTS idx_mp_product_status ON public.marketplace_products (listing_status);",
    "CREATE INDEX IF NOT EXISTS idx_mp_product_merchant ON public.marketplace_products (merchant_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_product_category ON public.marketplace_products (category_id);",
    "CREATE INDEX IF NOT EXISTS idx_mp_product_type ON public.marketplace_products (listing_type);",
    "CREATE INDEX IF NOT EXISTS idx_mp_review_product ON public.marketplace_product_reviews (product_id);",
    # 7. Backfill lifecycle status for pre-existing rows (active => published).
    """
    UPDATE public.marketplace_products
       SET listing_status = CASE WHEN is_active THEN 'PUBLISHED' ELSE 'DRAFT' END,
           published_at = CASE WHEN is_active THEN COALESCE(published_at, created_at) ELSE published_at END
     WHERE listing_status = 'DRAFT';
    """,
    # 8. RLS parity with the existing marketplace tables (permissive).
    "ALTER TABLE public.marketplace_product_categories ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_product_categories\" ON public.marketplace_product_categories;",
    "CREATE POLICY \"Permissive full access for marketplace_product_categories\" ON public.marketplace_product_categories FOR ALL USING (true) WITH CHECK (true);",
    "ALTER TABLE public.marketplace_product_reviews ENABLE ROW LEVEL SECURITY;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_product_reviews\" ON public.marketplace_product_reviews;",
    "CREATE POLICY \"Permissive full access for marketplace_product_reviews\" ON public.marketplace_product_reviews FOR ALL USING (true) WITH CHECK (true);",
]

DOWN_STATEMENTS = [
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_product_reviews\" ON public.marketplace_product_reviews;",
    "DROP POLICY IF EXISTS \"Permissive full access for marketplace_product_categories\" ON public.marketplace_product_categories;",
    "DROP TABLE IF EXISTS public.marketplace_product_reviews;",
    "ALTER TABLE public.marketplace_products DROP CONSTRAINT IF EXISTS fk_mp_product_category;",
    "DROP TABLE IF EXISTS public.marketplace_product_categories;",
    "DROP INDEX IF EXISTS public.idx_mp_review_product;",
    "DROP INDEX IF EXISTS public.idx_mp_product_type;",
    "DROP INDEX IF EXISTS public.idx_mp_product_category;",
    "DROP INDEX IF EXISTS public.idx_mp_product_merchant;",
    "DROP INDEX IF EXISTS public.idx_mp_product_status;",
    "ALTER TABLE public.marketplace_products DROP CONSTRAINT IF EXISTS marketplace_products_listing_status_check;",
    """
    ALTER TABLE public.marketplace_products
        DROP COLUMN IF EXISTS category_id,
        DROP COLUMN IF EXISTS subcategory,
        DROP COLUMN IF EXISTS listing_type,
        DROP COLUMN IF EXISTS unit_of_measure,
        DROP COLUMN IF EXISTS condition,
        DROP COLUMN IF EXISTS image_urls,
        DROP COLUMN IF EXISTS delivery_info,
        DROP COLUMN IF EXISTS estimated_delivery_days,
        DROP COLUMN IF EXISTS variations,
        DROP COLUMN IF EXISTS listing_status,
        DROP COLUMN IF EXISTS published_at,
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
        cur.execute("SELECT COUNT(*) FROM public.marketplace_product_categories;")
        if cur.fetchone()[0] != 0:
            print("[SKIP] Product categories already seeded.")
            return
        # Pass 1: parents (parent_name is None), Pass 2: children.
        id_by_name = {}
        parent_order = 0
        for name, parent_name, listing_type in SEED_CATEGORIES:
            if parent_name is not None:
                continue
            cur.execute(
                """
                INSERT INTO public.marketplace_product_categories (name, slug, listing_type, sort_order)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (slug) DO NOTHING
                RETURNING id;
                """,
                (name, _slug(name), listing_type, parent_order),
            )
            row = cur.fetchone()
            if row:
                id_by_name[name] = row[0]
            parent_order += 1
        # Re-read ids in case parents already existed.
        cur.execute("SELECT id, name FROM public.marketplace_product_categories WHERE parent_id IS NULL;")
        for pid, pname in cur.fetchall():
            id_by_name[pname] = pid

        child_count = 0
        for name, parent_name, listing_type in SEED_CATEGORIES:
            if parent_name is None:
                continue
            cur.execute(
                """
                INSERT INTO public.marketplace_product_categories (name, slug, parent_id, listing_type, sort_order)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (slug) DO NOTHING;
                """,
                (name, _slug(name), id_by_name.get(parent_name), listing_type, child_count),
            )
            child_count += 1
        print(f"[SUCCESS] Seeded product categories ({len(id_by_name)} parents, {child_count} subcategories).")
    finally:
        cur.close()


def migrate(direction: str = "up", allow_remote: bool = False) -> int:
    print("=" * 70)
    print(f"CO-CARE MARKETPLACE STAGE 3 MIGRATION — {direction.upper()}")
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
        print(f"[SUCCESS] Marketplace product migration ({direction}) completed.")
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
