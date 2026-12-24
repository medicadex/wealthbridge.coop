"""Temp: confirm Stage 4 order tables exist in the local sandbox."""
import os
import traceback
from pathlib import Path

out = []
try:
    from dotenv import load_dotenv
    ROOT = Path(__file__).resolve().parent
    load_dotenv(dotenv_path=ROOT / ".env", override=True)

    import psycopg2
    from wbmf_db import WealthbridgeDB

    creds = WealthbridgeDB._parse_pg_creds()
    out.append("HOST=%s DB=%s" % (creds.get("host"), creds.get("dbname")))
    conn = psycopg2.connect(**creds)
    cur = conn.cursor()
    cur.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema='public' AND table_name LIKE 'marketplace%%' ORDER BY table_name"
    )
    out.append("== marketplace_* tables ==")
    for r in cur.fetchall():
        out.append("  " + r[0])
    cur.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema='public' "
        "AND table_name IN ('marketplace_orders','marketplace_order_items',"
        "'marketplace_purchase_financing','marketplace_payments',"
        "'marketplace_order_status_history')"
    )
    out.append("stage4 tables present: %s/5" % cur.fetchone()[0])
    conn.close()
except Exception:
    out.append("ERROR")
    out.append(traceback.format_exc())

with open("_s4_tables.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(out))
print("done")
