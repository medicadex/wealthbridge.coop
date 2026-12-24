import io, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(dotenv_path=ROOT / ".env", override=True)

import psycopg2
from wbmf_db import WealthbridgeDB

creds = WealthbridgeDB._parse_pg_creds()
conn = psycopg2.connect(host=creds["host"], port=creds["port"], user=creds["user"],
                        password=creds["password"], dbname=creds["dbname"],
                        sslmode=creds.get("sslmode", "require"), connect_timeout=15)
cur = conn.cursor()
out = []
out.append("HOST=%s DB=%s" % (creds["host"], creds["dbname"]))

out.append("\n== marketplace_* tables present ==")
cur.execute("""
    SELECT table_name FROM information_schema.tables
    WHERE table_schema='public' AND table_name LIKE 'marketplace%%'
    ORDER BY table_name;
""")
for (t,) in cur.fetchall():
    out.append("  " + t)

for tbl in ("marketplace_merchants", "marketplace_products", "members"):
    out.append("\n== columns of %s ==" % tbl)
    cur.execute("""
        SELECT column_name, data_type, numeric_precision, numeric_scale, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema='public' AND table_name=%s
        ORDER BY ordinal_position;
    """, (tbl,))
    for c in cur.fetchall():
        out.append("  %s | %s(%s,%s) | null=%s | def=%s" % c)

out.append("\n== sample product price type check ==")
cur.execute("""
    SELECT p.id, p.merchant_id, p.price, pg_typeof(p.price), p.stock_quantity, p.listing_status
    FROM marketplace_products p LIMIT 3;
""")
for r in cur.fetchall():
    out.append("  " + repr(r))

out.append("\n== members sample columns ==")
cur.execute("""
    SELECT column_name FROM information_schema.columns
    WHERE table_schema='public' AND table_name='members'
    ORDER BY ordinal_position;
""")
out.append("  " + ", ".join(r[0] for r in cur.fetchall()))

cur.close(); conn.close()
with io.open("_dbinspect.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))
