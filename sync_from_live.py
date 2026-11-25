"""
sync_from_live.py - Refresh the local PostgreSQL sandbox (`wealthbridge_sandbox`)
from the live Supabase PostgreSQL database.

Usage:
    python sync_from_live.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
import psycopg2


def find_pg_tool(tool_name: str) -> str:
    """Locate pg_dump / psql on Windows or PATH."""
    in_path = shutil.which(tool_name)
    if in_path:
        return in_path
    for ver in ("18", "17", "16", "15", "14"):
        candidate = Path(rf"C:\Program Files\PostgreSQL\{ver}\bin\{tool_name}.exe")
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError(
        f"Could not locate {tool_name}. Ensure PostgreSQL bin directory is installed or on PATH."
    )


def main() -> int:
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
    else:
        load_dotenv(override=True)

    supabase_url = os.getenv("SUPABASE_DB_URL")
    local_url = os.getenv("LOCAL_DB_URL")

    if not supabase_url:
        print("[ERROR] SUPABASE_DB_URL is not set in .env")
        return 1
    if not local_url:
        print("[ERROR] LOCAL_DB_URL is not set in .env")
        return 1

    parsed_local = urllib.parse.urlparse(local_url)
    if parsed_local.hostname not in ("127.0.0.1", "localhost", "::1"):
        print(f"[ABORT] LOCAL_DB_URL host '{parsed_local.hostname}' is not local! Refusing to overwrite.")
        return 1

    pg_dump = find_pg_tool("pg_dump")
    psql = find_pg_tool("psql")
    print(f"[SYNC] Using pg_dump: {pg_dump}")
    print(f"[SYNC] Using psql:    {psql}")

    with tempfile.NamedTemporaryFile(
        prefix="wb_live_sync_", suffix=".sql", delete=False
    ) as tmp:
        dump_file = tmp.name

    try:
        print("[SYNC] Dumping public schema & data from live Supabase...")
        dump_cmd = [
            pg_dump,
            "--schema=public",
            "--no-owner",
            "--no-acl",
            f"--dbname={supabase_url}",
            "-f",
            dump_file,
        ]
        res = None
        for attempt in range(1, 4):
            res = subprocess.run(dump_cmd, capture_output=True, text=True)
            if res.returncode == 0:
                break
            print(f"[WARN] pg_dump attempt {attempt}/3 failed: {res.stderr.strip()}")
        if res is None or res.returncode != 0:
            print(f"[ERROR] pg_dump failed after 3 attempts (code {res.returncode if res else -1})")
            return res.returncode if res else 1

        size_mb = Path(dump_file).stat().st_size / (1024 * 1024)
        print(f"[SYNC] Dump complete ({size_mb:.2f} MB). Resetting local public schema...")

        local_dbname = parsed_local.path.lstrip("/") or "wealthbridge_sandbox"
        conn = psycopg2.connect(
            host=parsed_local.hostname,
            port=parsed_local.port or 5432,
            user=urllib.parse.unquote(parsed_local.username or "postgres"),
            password=urllib.parse.unquote(parsed_local.password or ""),
            dbname=local_dbname,
            sslmode="prefer",
        )
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS public CASCADE;")
            cur.execute("CREATE SCHEMA public;")
        conn.close()

        print(f"[SYNC] Restoring dump into local database '{local_dbname}'...")
        restore_cmd = [
            psql,
            f"--dbname={local_url}",
            "-v",
            "ON_ERROR_STOP=1",
            "-q",
            "-f",
            dump_file,
        ]
        res = subprocess.run(restore_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"[ERROR] psql restore failed (code {res.returncode}):\n{res.stderr}")
            return res.returncode

        print("[SYNC] Verifying restored row counts in local sandbox:")
        conn = psycopg2.connect(
            host=parsed_local.hostname,
            port=parsed_local.port or 5432,
            user=urllib.parse.unquote(parsed_local.username or "postgres"),
            password=urllib.parse.unquote(parsed_local.password or ""),
            dbname=local_dbname,
            sslmode="prefer",
        )
        tables = [
            "members",
            "transactions",
            "payment_advices",
            "payment_advice_distributions",
            "chart_of_accounts",
            "journal_entries",
        ]
        with conn.cursor() as cur:
            for tbl in tables:
                cur.execute(f"SELECT COUNT(*) FROM {tbl};")
                cnt = cur.fetchone()[0]
                print(f"   - {tbl}: {cnt} rows")
        conn.close()
        print("[SUCCESS] Local sandbox is now an exact replica of live Supabase.")
        return 0
    finally:
        try:
            Path(dump_file).unlink(missing_ok=True)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
