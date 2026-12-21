"""
verify_sandbox.py - Verify local PostgreSQL sandbox isolation, schema integrity,
and core application queries/endpoints without touching the live database.

Usage:
    python verify_sandbox.py
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def main() -> int:
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
    else:
        load_dotenv(override=True)

    engine = os.getenv("DB_ENGINE", "").strip().lower()
    if engine not in ("local_sandbox", "sandbox", "local"):
        print(f"[FAIL] DB_ENGINE is '{engine}', expected 'local_sandbox'. Refusing to run.")
        return 1

    from wbmf_db import WealthbridgeDB

    creds = WealthbridgeDB._parse_pg_creds()
    print(f"[CHECK] Resolved host={creds['host']} port={creds['port']} dbname={creds['dbname']} sslmode={creds.get('sslmode')}")
    if creds["host"] not in ("127.0.0.1", "localhost", "::1"):
        print(f"[FAIL] Resolved host '{creds['host']}' is NOT local! Aborting.")
        return 1

    db = WealthbridgeDB()
    assert db.is_postgres, "Expected is_postgres=True"

    # 1. Verify live connection to local wealthbridge_sandbox
    conn = db.get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT current_database(), inet_server_addr();")
        row = cur.fetchone()
        db_name = row["current_database"] if isinstance(row, dict) else row[0]
        srv_addr = row["inet_server_addr"] if isinstance(row, dict) else row[1]
        print(f"[PASS] Connected to local PostgreSQL database='{db_name}' server_addr='{srv_addr}'")
        assert db_name == creds["dbname"], f"Database mismatch: {db_name} != {creds['dbname']}"

        # 2. Verify key table counts
        for tbl in (
            "members",
            "transactions",
            "payment_advices",
            "payment_advice_distributions",
            "chart_of_accounts",
            "journal_entries",
        ):
            cur.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}")
            r = cur.fetchone()
            cnt = r["cnt"] if isinstance(r, dict) else r[0]
            print(f"[PASS] Table {tbl}: {cnt} rows")
            assert cnt > 0, f"Expected non-zero rows in {tbl}"
    finally:
        conn.close()

    # 3. Verify FastAPI app boots and serves health/root against sandbox
    from fastapi.testclient import TestClient
    import wbmf_api

    client = TestClient(wbmf_api.app)
    resp = client.get("/")
    assert resp.status_code == 200, f"GET / returned {resp.status_code}"
    print(f"[PASS] FastAPI GET / -> {resp.status_code}")

    # Check /api/health if available
    health = client.get("/api/health")
    if health.status_code == 200:
        print(f"[PASS] FastAPI GET /api/health -> {health.json()}")

    print("[SUCCESS] All local sandbox verification checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
