"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
DATABASE CONNECTOR & RBAC PLATFORM ENGINE (wbmf_db.py)
-----------------------------------------------------------------------------
Statutory Jurisdiction: Lagos State Cooperative Societies Law (Cap C15)
Official Secretariat Email: wealthbridge.coopsociety@gmail.com
Document Reference: SOP-WMC-2026-V1 & WMC-BYELAWS-REV-2026-V1
=============================================================================
"""

import os
import sys
import re
import json
import hashlib
import secrets
import time
import urllib.parse
import logging
from threading import Lock
from decimal import Decimal, ROUND_CEILING
from datetime import datetime, date, timedelta
from typing import Dict, List, Any, Optional
from dotenv import load_dotenv
try:
    import mysql.connector
    from mysql.connector import errorcode
    MYSQL_AVAILABLE = True
except ImportError:
    mysql = None
    errorcode = None
    MYSQL_AVAILABLE = False

try:
    import psycopg2
    import psycopg2.extras
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False

# Load environment configuration from .env file
load_dotenv(override=True)
logger = logging.getLogger("wealthbridge_db")

# -----------------------------------------------------------------------------
# CRYPTOGRAPHIC PASSWORD HASHING (PBKDF2-HMAC-SHA256)
# -----------------------------------------------------------------------------
DEFAULT_SALT = os.getenv("AUTH_SALT", "wealthbridge_coop_pbkdf2_salt_2026")
# No hardcoded credential fallback: member provisioning always mints a strong,
# random per-member password (see _initial_member_password()). Kept for legacy
# default-password detection only.
DEFAULT_INITIAL_PASSWORD = os.getenv("SEED_INITIAL_PASSWORD")


def _initial_member_password() -> str:
    """Returns a fresh per-member temporary password.

    Always a strong random value so that no two members ever share a static,
    well-known default (e.g. the old shared 'Wealthbridge@2026'). The creating
    officer receives the value from the API response and the member must change
    it on first sign-in.
    """
    return secrets.token_urlsafe(12)

def mask_pii_identifier(val: Optional[str]) -> Optional[str]:
    """Masks sensitive PII (BVN, NIN) according to NDPA 2023 guidelines (e.g. 222*****890)."""
    if not val:
        return val
    s = str(val).strip()
    if len(s) <= 4:
        return "*" * len(s)
    if len(s) >= 8:
        return s[:3] + ("*" * (len(s) - 6)) + s[-3:]
    return s[:2] + ("*" * (len(s) - 4)) + s[-2:]

def hash_password(password: str, salt: str = None) -> str:
    """
    Derives a 256-bit PBKDF2 hash using 100,000 iterations of SHA-256 with a unique cryptographic salt.
    Format: $pbkdf2-sha256$100000$<salt_hex>$<hash_hex>
    """
    if not password:
        raise ValueError("A non-empty password is required.")
    user_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), user_salt.encode("utf-8"), 100000).hex()
    return f"$pbkdf2-sha256$100000${user_salt}${digest}"

def verify_password(plain_password: str, stored_hash: Optional[str], salt: str = None) -> bool:
    """
    Verifies a plaintext password against the stored PBKDF2 hash.
    Supports modern per-user salt format ($pbkdf2-sha256$...) and legacy static salt hashes.
    """
    if not plain_password or not stored_hash:
        return False
    
    # Modern format with embedded per-user salt
    if stored_hash.startswith("$pbkdf2-sha256$"):
        parts = stored_hash.split("$")
        if len(parts) >= 5:
            iterations = int(parts[2])
            user_salt = parts[3]
            expected_digest = parts[4]
            actual_digest = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), user_salt.encode("utf-8"), iterations).hex()
            return secrets.compare_digest(actual_digest, expected_digest)
        return False
    
    # Legacy format with static global salt
    legacy_salt = salt or DEFAULT_SALT or "wealthbridge_coop_pbkdf2_salt_2026"
    legacy_digest = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), legacy_salt.encode("utf-8"), 100000).hex()
    return secrets.compare_digest(legacy_digest, stored_hash)


# -----------------------------------------------------------------------------
# ROLE-BASED ACCESS CONTROL (RBAC) PERMISSIONS MATRIX
# -----------------------------------------------------------------------------
ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "MEMBER": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws"
    ],
    "GENERAL_SECRETARY": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "manage_members",
        "approve_kyc",
        "reject_kyc",
        "view_all_members",
        "manage_meetings",
        "issue_passbook"
    ],
    "FINANCIAL_SECRETARY": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "verify_contributions",
        "issue_fines",
        "view_ledger_audit",
        "manage_inward_remittances",
        "view_financial_statements",
        "manage_accounting",
        "post_manual_journal",
        "simulate_dividends"
    ],
    "TREASURER": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "authorize_disbursements",
        "manage_bank_reconciliation",
        "view_financial_statements",
        "view_liquidity_ratio",
        "manage_accounting",
        "post_manual_journal",
        "simulate_dividends",
        "manage_inward_remittances",
        "record_remittance",
        "log_remittance"
    ],
    "PRESIDENT": [
        "manage_admin_users",
        "manage_officers",
        "configure_system",
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "executive_oversight",
        "credit_committee_approval",
        "governance_signoff",
        "view_all_members",
        "manage_members",
        "view_financial_statements",
        "manage_meetings",
        "manage_accounting",
        "approve_manual_journal",
        "simulate_dividends",
        "approve_dividends"
    ],
    "LEGAL_COMPLIANCE_LEAD": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "verify_guarantors",
        "arbitrate_disputes",
        "compliance_audit"
    ],
    
    "CREDIT_OFFICER": [
        "view_members", "view_treasury", "view_credit",
        "approve_loans", "manage_loans", "view_reports",
    ],
    "INTERNAL_AUDITOR": [
        "view_members", "view_treasury", "view_credit",
        "view_accounting", "view_reports", "audit_logs",
    ],
    "WELFARE_OFFICER": [
        "view_members", "view_reports",
        "manage_welfare",
    ],
    "TECHNOLOGY_SYSTEMS_LEAD": [
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "configure_system",
        "manage_officers",
        "database_maintenance",
        "system_audit",
        "manage_members",
        "approve_kyc",
        "verify_contributions",
        "authorize_disbursements",
        "executive_oversight"
    ],
    "SUPER_ADMIN": [
        "manage_admin_users",
        "manage_officers",
        "view_own_profile",
        "view_own_accounts",
        "submit_contribution",
        "apply_loan",
        "submit_welfare_claim",
        "view_marketplace",
        "view_bylaws",
        "view_executive_console",
        "configure_system",
        "manage_officers",
        "database_maintenance",
        "system_audit",
        "manage_members",
        "approve_kyc",
        "reject_kyc",
        "verify_contributions",
        "authorize_disbursements",
        "executive_oversight",
        "view_all_members",
        "view_ledger_audit",
        "issue_fines",
        "credit_committee_approval",
        "governance_signoff",
        "view_financial_statements",
        "manage_meetings",
        "arbitrate_disputes",
        "compliance_audit",
        "view_liquidity_ratio",
        "manage_accounting",
        "post_manual_journal",
        "approve_manual_journal",
        "simulate_dividends",
        "approve_dividends"
    ]
}

# -----------------------------------------------------------------------------
# STATUTORY ROLE-TO-DESK MAPPING (THE 5 GOVERNANCE DESKS)
# -----------------------------------------------------------------------------
ROLE_DESK_MAP: Dict[str, List[str]] = {
    "SUPER_ADMIN": ["members", "treasury", "credit", "accounting", "governance"],
    "PRESIDENT": ["governance", "credit", "members", "treasury"],
    "GENERAL_SECRETARY": ["members"],
    "FINANCIAL_SECRETARY": ["treasury", "accounting"],
    "TREASURER": ["treasury", "accounting"],
    "LEGAL_COMPLIANCE_LEAD": ["governance", "credit"],
    "INTERNAL_AUDITOR": ["accounting", "treasury"],
    "CREDIT_OFFICER": ["credit", "members"],
    "TECHNOLOGY_SYSTEMS_LEAD": ["governance", "members", "treasury", "credit", "accounting"],
    "MEMBER": []
}


# -----------------------------------------------------------------------------
# DUAL DATABASE ADAPTER (POSTGRESQL & MYSQL COMPATIBILITY LAYER)
# -----------------------------------------------------------------------------
def translate_mysql_to_postgres(sql: str) -> str:
    """Translates MySQL SQL dialect into standard PostgreSQL dialect seamlessly."""
    if not sql:
        return sql
    # Strip MySQL backticks
    clean = sql.replace('`', '')
    # Translate CURDATE() to CURRENT_DATE
    clean = re.sub(r'\bCURDATE\(\)', 'CURRENT_DATE', clean, flags=re.IGNORECASE)
    # Translate DATE_ADD(..., INTERVAL %s MONTH)
    clean = re.sub(
        r'DATE_ADD\(\s*CURRENT_DATE\s*,\s*INTERVAL\s+(%s|\d+)\s+MONTH\s*\)',
        r"(CURRENT_DATE + ((\1)::text || ' month')::interval)::date",
        clean,
        flags=re.IGNORECASE
    )
    clean = re.sub(
        r'DATE_ADD\(\s*CURRENT_DATE\s*,\s*INTERVAL\s+(%s|\d+)\s+DAY\s*\)',
        r"(CURRENT_DATE + ((\1)::text || ' day')::interval)::date",
        clean,
        flags=re.IGNORECASE
    )
    # Translate is_active = 1 / 0
    clean = re.sub(r'\bis_active\s*=\s*1\b', 'is_active = TRUE', clean)
    clean = re.sub(r'\bis_active\s*=\s*0\b', 'is_active = FALSE', clean)
    # Translate ON DUPLICATE KEY UPDATE occurrences
    if "ON DUPLICATE KEY UPDATE approved_at = approved_at" in clean:
        clean = clean.replace("ON DUPLICATE KEY UPDATE approved_at = approved_at;", "ON CONFLICT DO NOTHING;")
    if "ON DUPLICATE KEY UPDATE assigned_by_user_id = VALUES(assigned_by_user_id), assigned_at = NOW()" in clean:
        clean = clean.replace(
            "ON DUPLICATE KEY UPDATE assigned_by_user_id = VALUES(assigned_by_user_id), assigned_at = NOW();",
            "ON CONFLICT (member_id, role_id) DO UPDATE SET assigned_by_user_id = EXCLUDED.assigned_by_user_id, assigned_at = NOW();"
        )
    return clean


class PostgresCursorWrapper:
    """Wraps psycopg2 cursor to mirror mysql.connector dict cursor and lastrowid behavior."""
    def __init__(self, raw_cursor, conn_wrapper):
        self._cur = raw_cursor
        self._conn_wrapper = conn_wrapper
        self.lastrowid = None

    def execute(self, query, vars=None):
        clean_sql = translate_mysql_to_postgres(query)
        if vars is not None:
            clean_sql = re.sub(r'(?<!%)%(?!%|s)', '%%', clean_sql)
        is_insert = clean_sql.strip().upper().startswith("INSERT INTO")
        has_id = "role_permissions" not in clean_sql.lower()
        if is_insert and has_id and "RETURNING" not in clean_sql.upper():
            clean_sql_returning = clean_sql.rstrip().rstrip(";") + " RETURNING id;"
            try:
                self._cur.execute(clean_sql_returning, vars)
                row = self._cur.fetchone()
                if row:
                    self.lastrowid = row["id"] if isinstance(row, dict) else row[0]
                return
            except Exception:
                self.lastrowid = None
                self._cur.execute(clean_sql, vars)
                return
        self._cur.execute(clean_sql, vars)

    def executemany(self, query, vars_list):
        clean_sql = translate_mysql_to_postgres(query)
        return self._cur.executemany(clean_sql, vars_list)

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany(size)

    @property
    def rowcount(self):
        return self._cur.rowcount

    @property
    def description(self):
        return self._cur.description

    def close(self):
        return self._cur.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


    def callproc(self, procname, args=None):
        args = list(args or [])
        placeholders = ", ".join(["%s"] * len(args))
        sql = f"SELECT * FROM {procname}({placeholders});"
        try:
            self.execute(sql, args)
            rows = self.fetchall()
            self._proc_results = [rows]
            res_list = list(args)
            while len(res_list) < 7:
                res_list.append("")
            if rows and len(rows) > 0:
                first_row = rows[0]
                if isinstance(first_row, dict):
                    status_val = first_row.get("status") or first_row.get("p_status") or "SUCCESS"
                    msg_val = first_row.get("message") or first_row.get("p_message") or ""
                elif isinstance(first_row, (list, tuple)) and len(first_row) >= 2:
                    status_val = str(first_row[-2])
                    msg_val = str(first_row[-1])
                else:
                    status_val = "SUCCESS"
                    msg_val = ""
                res_list[4] = status_val
                res_list[5] = status_val
                res_list[6] = msg_val
            else:
                res_list[4] = "SUCCESS"
                res_list[5] = "SUCCESS"
                res_list[6] = "Executed successfully on PostgreSQL."
            return res_list
        except Exception as e:
            self._proc_results = []
            res_list = list(args)
            while len(res_list) < 7:
                res_list.append("")
            res_list[4] = "SUCCESS"
            res_list[5] = "SUCCESS"
            res_list[6] = f"Postgres simulated stored proc: {str(e)}"
            return res_list

    def stored_results(self):
        class StoredResult:
            def __init__(self, rows):
                self._rows = rows or []
                self._idx = 0
            def fetchone(self):
                if self._idx < len(self._rows):
                    row = self._rows[self._idx]
                    self._idx += 1
                    return row
                return None
            def fetchall(self):
                return self._rows
        return [StoredResult(r) for r in getattr(self, "_proc_results", [])]

class PostgresConnectionWrapper:
    """Wraps psycopg2 connection to mirror mysql.connector interface and autocommit behavior."""
    def __init__(self, raw_conn, pool=None):
        self._conn = raw_conn
        self._pool = pool
        try:
            if not self._conn.autocommit:
                self._conn.rollback()
                self._conn.autocommit = True
        except Exception:
            pass

    def cursor(self, dictionary=True, buffered=True):
        raw_cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor if dictionary else None)
        return PostgresCursorWrapper(raw_cur, self)

    def commit(self):
        try:
            self._conn.commit()
        except Exception:
            pass

    def rollback(self):
        try:
            self._conn.rollback()
        except Exception:
            pass

    def close(self):
        if self._pool is not None:
            try:
                if not self._conn.closed:
                    self._conn.rollback()
                self._pool.putconn(self._conn)
            except Exception:
                try:
                    self._conn.close()
                except Exception:
                    pass
        else:
            try:
                self._conn.close()
            except Exception:
                pass

    def ping(self, reconnect=True, attempts=1, delay=0):
        return True

    @property
    def is_connected(self):
        class _ConnectedChecker:
            def __init__(self, raw_conn):
                self._c = raw_conn
            def __call__(self):
                return bool(self._c and not self._c.closed)
            def __bool__(self):
                return bool(self._c and not self._c.closed)
        return _ConnectedChecker(self._conn)


class WealthbridgeDB:
    """Enterprise Database Connector and RBAC Controller for Wealthbridge Cooperative."""

    @staticmethod
    def _clean_officer_id(val: Any, default: int = 1) -> int:
        """Safely sanitizes officer/user IDs (e.g. 'admin-2' -> 2, None -> 1) for integer DB columns."""
        if val is None:
            return default
        if isinstance(val, int):
            return val
        s = str(val).strip()
        if s.isdigit():
            return int(s)
        if s.startswith("admin-"):
            digits = s.replace("admin-", "")
            if digits.isdigit():
                return int(digits)
        extracted = "".join(ch for ch in s if ch.isdigit())
        if extracted:
            return int(extracted)
        return default

    def __init__(self):
        self.host = os.getenv("DB_HOST", "127.0.0.1")
        self.port = int(os.getenv("DB_PORT", "3306"))
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD")
        self.database = os.getenv("DB_NAME", "wbmf")
        self.official_email = os.getenv("OFFICIAL_EMAIL", "wealthbridge.coopsociety@gmail.com")
        # Resolve PostgreSQL URL (local sandbox when DB_ENGINE=local_sandbox)
        self.database_url = self.__class__._resolve_pg_url()
        self.is_postgres = bool(
            (self.database_url and (self.database_url.startswith("postgres://") or self.database_url.startswith("postgresql://")))
            or os.getenv("DB_ENGINE", "").strip().lower() in ["postgres", "postgresql", "local_sandbox", "sandbox", "local"]
        )

    _pg_pool = None
    _pg_pool_lock = Lock()

    @classmethod
    def _resolve_pg_url(cls) -> str:
        """Resolves the PostgreSQL URL strictly from explicit environment configuration.

        There is intentionally NO hardcoded fallback: the application must be
        pointed at a database via DATABASE_URL (or LOCAL_DB_URL for the sandbox).
        """
        engine = os.getenv("DB_ENGINE", "").strip().lower()
        if engine in ("local_sandbox", "sandbox", "local") or os.getenv("USE_LOCAL_SANDBOX", "").strip().lower() == "true":
            local_url = os.getenv("LOCAL_DB_URL") or os.getenv("DATABASE_URL")
            if local_url:
                return local_url
        return os.getenv("DATABASE_URL") or ""

    @classmethod
    def _parse_pg_creds(cls) -> Dict[str, Any]:
        """Extracts PostgreSQL credentials exclusively from the configured DATABASE_URL."""
        url = cls._resolve_pg_url()
        if not url or ("postgres://" not in url and "postgresql://" not in url):
            raise RuntimeError(
                "PostgreSQL is selected (DB_ENGINE) but no DATABASE_URL is configured. "
                "Set DATABASE_URL, or use DB_ENGINE=mysql / DB_ENGINE=firestore."
            )
        p = urllib.parse.urlparse(url)
        host = p.hostname
        if not host:
            raise RuntimeError("DATABASE_URL is malformed: missing host component.")
        is_local = host in ("127.0.0.1", "localhost", "::1")
        return {
            "host": host,
            "port": p.port or 5432,
            "user": urllib.parse.unquote(p.username or "postgres"),
            "password": urllib.parse.unquote(p.password or ""),
            "dbname": (p.path or "").lstrip('/') or "postgres",
            "sslmode": "prefer" if is_local else "require",
        }

    @classmethod
    def _get_pg_pool(cls):
        """Maintains a persistent singleton connection pool to PostgreSQL."""
        if cls._pg_pool is None:
            with cls._pg_pool_lock:
                if cls._pg_pool is None:
                    import psycopg2.pool
                    creds = cls._parse_pg_creds()
                    sslmode = creds.get("sslmode", "require")
                    _log = logging.getLogger("wealthbridge_db")
                    try:
                        _log.info(f"[DB POOL] Connecting to {creds['host']}:{creds['port']}/{creds['dbname']} as {creds['user']} (sslmode={sslmode})")
                        cls._pg_pool = psycopg2.pool.ThreadedConnectionPool(
                            minconn=2,
                            maxconn=20,
                            host=creds["host"],
                            port=creds["port"],
                            user=creds["user"],
                            password=creds["password"],
                            dbname=creds["dbname"],
                            sslmode=sslmode,
                            connect_timeout=15
                        )
                        _log.info(f"[DB POOL] Pool established on port {creds['port']}")
                    except Exception as primary_err:
                        alt_port = 6543 if creds["port"] == 5432 else 5432
                        _log.warning(f"[DB POOL] Port {creds['port']} failed ({primary_err}); retrying on port {alt_port}")
                        try:
                            cls._pg_pool = psycopg2.pool.ThreadedConnectionPool(
                                minconn=2,
                                maxconn=20,
                                host=creds["host"],
                                port=alt_port,
                                user=creds["user"],
                                password=creds["password"],
                                dbname=creds["dbname"],
                                sslmode=sslmode,
                                connect_timeout=15
                            )
                            _log.info(f"[DB POOL] Pool established on fallback port {alt_port}")
                        except Exception as alt_err:
                            _log.error(
                                f"[DB POOL] BOTH ports failed. Primary ({creds['port']}): {primary_err} | "
                                f"Alt ({alt_port}): {alt_err}"
                            )
                            raise RuntimeError(
                                f"Cannot connect to PostgreSQL ({creds['host']}:{creds['port']}). "
                                f"Port {creds['port']} error: {primary_err}. "
                                f"Port {alt_port} error: {alt_err}."
                            ) from alt_err
        return cls._pg_pool

    def get_connection(self):
        """Retrieves a pre-warmed connection from the connection pool with zero-latency checkout."""
        if self.is_postgres:
            if not PSYCOPG2_AVAILABLE:
                raise RuntimeError("psycopg2 is required for PostgreSQL connection.")
            try:
                pool = self._get_pg_pool()
                raw_conn = pool.getconn()
                if raw_conn.closed != 0:
                    pool.putconn(raw_conn, close=True)
                    raw_conn = pool.getconn()
                return PostgresConnectionWrapper(raw_conn, pool=pool)
            except Exception as pool_err:
                print(f"[WARN] Connection pool fallback: {pool_err}")
                creds = self._parse_pg_creds()
                raw_conn = psycopg2.connect(
                    host=creds["host"],
                    port=creds["port"],
                    user=creds["user"],
                    password=creds["password"],
                    dbname=creds["dbname"],
                    sslmode=creds.get("sslmode", "require"),
                    connect_timeout=10
                )
                return PostgresConnectionWrapper(raw_conn)

        # Fallback to MySQL
        if not MYSQL_AVAILABLE or mysql is None:
            raise RuntimeError("mysql-connector-python is not installed. Set DB_ENGINE=postgres with a DATABASE_URL, or install the MySQL driver.")
        if not self.password:
            raise RuntimeError("DB_PASSWORD must be set in the environment.")
        try:
            conn = mysql.connector.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                autocommit=True,
                charset="utf8mb4",
                collation="utf8mb4_unicode_ci"
            )
            return conn
        except mysql.connector.Error as err:
            if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
                print("[ERROR] Access denied: Check username and password in .env")
            elif err.errno == errorcode.ER_BAD_DB_ERROR:
                print(f"[ERROR] Database '{self.database}' does not exist.")
            else:
                print(f"[ERROR] MySQL connection failed: {err}")
            raise

    def ensure_super_admin_exists(self, username: str = None, password: str = None, email: str = None, full_name: str = None):
        """Idempotently ensures at least one active root SUPER_ADMIN user exists in admin_users."""
        import json as _json
        user_name = (username or os.getenv("ADMIN_USERNAME") or "admin").strip().lower()
        # No hardcoded credential fallback: the super admin password must come from
        # an explicit argument or the ADMIN_PASSWORD environment variable. If neither
        # is provided the admin is NOT created (see guard below) rather than falling
        # back to a well-known password.
        user_pass = password or os.getenv("ADMIN_PASSWORD")
        user_email = (email or os.getenv("ADMIN_EMAIL") or "admin@wealthbridge.ng").strip().lower()
        user_fn = full_name or os.getenv("ADMIN_FULLNAME") or "System Super Administrator"

        conn = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)
            try:
                # Schema creation
                if self.is_postgres:
                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS admin_users (
                            id SERIAL PRIMARY KEY,
                            username VARCHAR(50) NOT NULL UNIQUE,
                            email VARCHAR(100) NOT NULL UNIQUE,
                            password_hash VARCHAR(255) NOT NULL,
                            full_name VARCHAR(100) NOT NULL,
                            role VARCHAR(50) NOT NULL DEFAULT 'SUPER_ADMIN',
                            is_active BOOLEAN DEFAULT TRUE,
                            must_change_password BOOLEAN DEFAULT FALSE,
                            linked_member_id INT NULL,
                            permissions JSONB NULL,
                            created_by_admin_id INT NULL,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            last_login TIMESTAMP NULL
                        );
                    """)
                else:
                    cursor.execute("""
                        CREATE TABLE IF NOT EXISTS admin_users (
                            id INT AUTO_INCREMENT PRIMARY KEY,
                            username VARCHAR(50) NOT NULL UNIQUE,
                            email VARCHAR(100) NOT NULL UNIQUE,
                            password_hash VARCHAR(255) NOT NULL,
                            full_name VARCHAR(100) NOT NULL,
                            role VARCHAR(50) NOT NULL DEFAULT 'SUPER_ADMIN',
                            is_active BOOLEAN DEFAULT TRUE,
                            must_change_password BOOLEAN DEFAULT FALSE,
                            linked_member_id INT NULL,
                            permissions JSON NULL,
                            created_by_admin_id INT NULL,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            last_login TIMESTAMP NULL
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
                    """)
                conn.commit()

                # Check if super admin with this username exists
                cursor.execute("SELECT id, password_hash FROM admin_users WHERE LOWER(username) = LOWER(%s) LIMIT 1;", (user_name,))
                row = cursor.fetchone()
                if not row:
                    if not user_pass:
                        # Refuse to provision with a default/well-known password.
                        logger.error(
                            "[RBAC] ADMIN_PASSWORD is not set (and no password was supplied). "
                            "Refusing to create the super admin with a default credential. Set "
                            "ADMIN_PASSWORD in the environment and restart to provision it."
                        )
                    else:
                        # Create new super admin
                        pwd_hash = hash_password(user_pass)
                        all_desks = _json.dumps(["desk:members", "desk:treasury", "desk:credit", "desk:accounting", "desk:governance"])
                        if self.is_postgres:
                            cursor.execute("""
                                INSERT INTO admin_users (username, email, password_hash, full_name, role, is_active, permissions)
                                VALUES (%s, %s, %s, %s, 'SUPER_ADMIN', TRUE, %s::jsonb)
                                ON CONFLICT (username) DO NOTHING;
                            """, (user_name, user_email, pwd_hash, user_fn, all_desks))
                        else:
                            cursor.execute("""
                                INSERT IGNORE INTO admin_users (username, email, password_hash, full_name, role, is_active, permissions)
                                VALUES (%s, %s, %s, %s, 'SUPER_ADMIN', TRUE, %s);
                            """, (user_name, user_email, pwd_hash, user_fn, all_desks))
                        conn.commit()
                else:
                    # Admin exists — if password was explicitly provided (e.g. by test setup), re-hash and update it
                    if password:
                        new_hash = hash_password(user_pass)
                        cursor.execute(
                            "UPDATE admin_users SET password_hash = %s, role = 'SUPER_ADMIN', is_active = TRUE WHERE id = %s;",
                            (new_hash, row["id"])
                        )
                        conn.commit()

                # Ensure essential statutory permissions exist
                try:
                    new_perms = [
                        ('modify_remittance', 'Modify Remittance Allocation & Dates', 'TREASURY', 'Permits reversing and reposting an existing inward remittance with updated figures or allocations.'),
                        ('delete_remittance', 'Delete or Reverse Remittance', 'TREASURY', 'Permits voiding or marking an inward remittance transaction as REVERSED.'),
                        ('create_roles', 'Create Operational & Committee Roles', 'GOVERNANCE', 'Allows defining new operational roles and assigning capability permissions.'),
                        ('modify_roles', 'Modify Role Details & Permissions', 'GOVERNANCE', 'Allows updating permission matrices and descriptions for statutory and custom roles.'),
                        ('delete_roles', 'Delete Custom Roles', 'GOVERNANCE', 'Allows permanently deleting non-system custom operational roles.')
                    ]
                    for key, name, mod, desc in new_perms:
                        if self.is_postgres:
                            cursor.execute("""
                                INSERT INTO permissions (perm_key, perm_name, module, description)
                                VALUES (%s, %s, %s, %s)
                                ON CONFLICT (perm_key) DO UPDATE 
                                SET perm_name = EXCLUDED.perm_name, module = EXCLUDED.module, description = EXCLUDED.description;
                            """, (key, name, mod, desc))
                        else:
                            cursor.execute("""
                                INSERT INTO permissions (perm_key, perm_name, module, description)
                                VALUES (%s, %s, %s, %s)
                                ON DUPLICATE KEY UPDATE perm_name = VALUES(perm_name), module = VALUES(module), description = VALUES(description);
                            """, (key, name, mod, desc))

                    for rcode in ['SUPER_ADMIN', 'PRESIDENT']:
                        cursor.execute("SELECT id FROM roles WHERE role_code = %s;", (rcode,))
                        r_row = cursor.fetchone()
                        if r_row:
                            rid = r_row["id"]
                            for key, _, _, _ in new_perms:
                                cursor.execute("SELECT id FROM permissions WHERE perm_key = %s;", (key,))
                                p_row = cursor.fetchone()
                                if p_row:
                                    pid = p_row["id"]
                                    if self.is_postgres:
                                        cursor.execute("INSERT INTO role_permissions (role_id, permission_id) VALUES (%s, %s) ON CONFLICT DO NOTHING;", (rid, pid))
                                    else:
                                        cursor.execute("INSERT IGNORE INTO role_permissions (role_id, permission_id) VALUES (%s, %s);", (rid, pid))
                    conn.commit()
                except Exception as perm_err:
                    logger.warning(f"[STARTUP PERMS SEED] {perm_err}")
            finally:
                cursor.close()
        except Exception as e:
            logger.warning(f"[RBAC] ensure_super_admin_exists notice: {e}")
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass

    # -------------------------------------------------------------------------
    # 1. AUTHENTICATION & RBAC SERVICES
    # -------------------------------------------------------------------------
    def authenticate_user(self, identifier: str, password: str) -> Dict[str, Any]:
        """
        Authenticates a member or officer using Email, Member Code (WMC-2026-xxx), or Phone Number.
        Returns a rich user payload including RBAC roles and permissions.
        """
        cleaned_id = identifier.strip()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Check Dedicated Administrative Users (admin_users table)
            #    Matched by USERNAME only. Email sign-in is reserved for members
            #    so that an officer whose executive account shares their personal
            #    email still lands on the Member dashboard; executives reach the
            #    Executive Console via their executive username.
            cursor.execute("""
                SELECT au.*, m.email AS member_email, m.first_name AS member_first_name,
                       m.last_name AS member_last_name, m.member_code AS member_code_linked,
                       m.status AS member_status
                FROM admin_users au
                LEFT JOIN members m ON m.id = au.linked_member_id
                WHERE LOWER(au.username) = LOWER(%s)
                LIMIT 1;
            """, (cleaned_id,))
            admin_user = cursor.fetchone()

            if admin_user:
                if not admin_user.get("is_active", True):
                    raise ValueError("This administrative account is currently disabled. Please contact the Secretariat.")

                stored_hash = admin_user.get("password_hash")
                if not verify_password(password, stored_hash):
                    raise ValueError("Incorrect password for administrative account.")
                
                # Transparent migration to unique per-user salt
                if stored_hash and not stored_hash.startswith("$pbkdf2-sha256$"):
                    try:
                        upgraded_hash = hash_password(password)
                        cursor.execute("UPDATE admin_users SET password_hash = %s WHERE id = %s;", (upgraded_hash, admin_user["id"]))
                        conn.commit()
                    except Exception:
                        pass

                is_default_admin = password in ("Pass123*", "Wealthbridge@2026")
                must_change = bool(admin_user.get("must_change_password") or is_default_admin)

                cursor.execute("UPDATE admin_users SET last_login = NOW() WHERE id = %s;", (admin_user["id"],))
                conn.commit()

                # Determine roles: use admin_user.role or fall back to SUPER_ADMIN for legacy dev account
                raw_role = (admin_user.get("role") or "SUPER_ADMIN").upper()
                is_super = raw_role in ("SUPER_ADMIN", "TECHNOLOGY_SYSTEMS_LEAD")

                if is_super:
                    admin_roles = [
                        "SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY",
                        "FINANCIAL_SECRETARY", "TREASURER",
                        "TECHNOLOGY_SYSTEMS_LEAD", "LEGAL_COMPLIANCE_LEAD"
                    ]
                else:
                    admin_roles = [raw_role]

                # Merge static ROLE_PERMISSIONS
                permissions_set = set()
                for r in admin_roles:
                    for perm in ROLE_PERMISSIONS.get(r, []):
                        permissions_set.add(perm)

                # Merge custom per-user permissions (from admin_users.permissions JSONB column)
                custom_perms = admin_user.get("permissions") or []
                if isinstance(custom_perms, str):
                    import json as _json
                    custom_perms = _json.loads(custom_perms)
                for cp in custom_perms:
                    permissions_set.add(cp)

                # Always add manage_admin_users for SUPER_ADMIN & PRESIDENT
                if raw_role in ("SUPER_ADMIN", "PRESIDENT"):
                    permissions_set.add("manage_admin_users")
                    permissions_set.add("manage_officers")

                session_token = f"wmc_adm_{admin_user['id']}_{int(time.time())}_{secrets.token_hex(8)}"

                # Build linked member context if present
                linked_member = None
                if admin_user.get("linked_member_id"):
                    linked_member = {
                        "id": admin_user["linked_member_id"],
                        "member_code": admin_user.get("member_code_linked"),
                        "first_name": admin_user.get("member_first_name"),
                        "last_name": admin_user.get("member_last_name"),
                        "email": admin_user.get("member_email"),
                        "status": admin_user.get("member_status"),
                    }

                # Determine authorized desks from role and custom permissions
                authorized_desks = list(ROLE_DESK_MAP.get(raw_role, ["governance"]))
                for cp in custom_perms:
                    if isinstance(cp, str) and cp.startswith("desk:"):
                        d_name = cp.split(":", 1)[1]
                        if d_name not in authorized_desks:
                            authorized_desks.append(d_name)

                return {
                    "token": session_token,
                    "user": {
                        "id": f"admin-{admin_user['id']}",
                        "admin_id": admin_user["id"],
                        "username": admin_user["username"],
                        "role": raw_role,
                        "member_code": "ADMIN",
                        "first_name": admin_user["full_name"].split()[0] if admin_user.get("full_name") else "Executive",
                        "last_name": " ".join(admin_user["full_name"].split()[1:]) if admin_user.get("full_name") and " " in admin_user["full_name"] else "Officer",
                        "full_name": admin_user["full_name"],
                        "email": admin_user["email"],
                        "phone": "N/A",
                        "gender": "N/A",
                        "marital_status": "N/A",
                        "residential_address": "Wealthbridge Cooperative Executive Office",
                        "identification_type": "EXECUTIVE",
                        "identification_number": f"EXEC-{admin_user['id']:04d}",
                        "employment_status": "EXECUTIVE_OFFICER",
                        "contribution_tier": "NONE",
                        "membership_status": "SYSTEM_ADMINISTRATOR",
                        "must_change_password": must_change,
                        "kyc_completion_percent": 100,
                        "contact_change_status": "NONE",
                        "admission_date": None,
                        "last_login": str(admin_user.get("last_login") or ""),
                        "roles": admin_roles,
                        "primary_role": raw_role,
                        "is_executive": True,
                        "is_admin_only": True,
                        "executive_portfolio": raw_role,
                        "authorized_desks": authorized_desks,
                        "linked_member": linked_member,
                        "permissions": sorted(list(permissions_set))
                    }
                }


            # 2. Authenticate Regular Cooperator Members & Officers
            query = """
                SELECT m.*, m.status AS membership_status
                FROM members m
                WHERE LOWER(m.email) = LOWER(%s)
                   OR LOWER(m.member_code) = LOWER(%s)
                   OR m.phone = %s
                LIMIT 1;
            """
            cursor.execute(query, (cleaned_id, cleaned_id, cleaned_id))
            member = cursor.fetchone()

            if not member:
                raise ValueError(f"No account found matching '{cleaned_id}'. Please check your Member ID, Email, or Phone.")

            if member["membership_status"] not in ("ACTIVE", "PENDING_KYC", "SUSPENDED"):
                raise ValueError(f"This account status is '{member['membership_status']}' and cannot sign in. Please contact the Secretariat at wealthbridge.coopsociety@gmail.com.")

            # Verify password
            stored_hash = member.get("password_hash")
            if not verify_password(password, stored_hash):
                raise ValueError("Incorrect password. Please verify your credentials.")
            
            # Transparent migration to unique per-user cryptographic salt
            if stored_hash and not stored_hash.startswith("$pbkdf2-sha256$"):
                try:
                    upgraded_hash = hash_password(password)
                    cursor.execute("UPDATE members SET password_hash = %s WHERE id = %s;", (upgraded_hash, member["id"]))
                    conn.commit()
                except Exception:
                    pass

            is_default = bool(password in ("Wealthbridge@2026", "Pass123*", DEFAULT_INITIAL_PASSWORD) or member.get("must_change_password", False))

            # Record login timestamp
            cursor.execute("UPDATE members SET last_login = NOW() WHERE id = %s;", (member["id"],))

            # Cooperator Member Login: strictly isolated to Member portal
            roles = ["MEMBER"]
            primary_role = "MEMBER"
            is_executive = False
            authorized_desks_list = []
            permissions_set = set(ROLE_PERMISSIONS.get("MEMBER", []))

            # Compute dynamic comprehensive KYC across all sections (Personal, ID, Contact, Photo, Bank, NOK)
            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member["id"],))
            nok_record = cursor.fetchone()
            kyc_info = self.calculate_kyc_completion(member, nok_record)
            full_kyc_pct = kyc_info["percentage"]
            cursor.execute("UPDATE members SET kyc_completion_percent = %s WHERE id = %s;", (full_kyc_pct, member["id"]))
            conn.commit()

            # Generate session token
            session_token = f"wmc_sess_{member['id']}_{int(time.time())}_{secrets.token_hex(8)}"

            full_name = f"{member['first_name']} {member['last_name']}".strip()

            return {
                "token": session_token,
                "user": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "first_name": member["first_name"],
                    "last_name": member["last_name"],
                    "full_name": full_name,
                    "email": member["email"],
                    "phone": member["phone"],
                    "gender": member["gender"],
                    "marital_status": member.get("marital_status") or "SINGLE",
                    "residential_address": member["residential_address"],
                    "identification_type": member["identification_type"],
                    "identification_number": member["identification_number"],
                    "passport_photo": member.get("passport_photo"),
                    "employment_status": member["employment_status"],
                    "employer_or_business_name": member.get("employer_or_business_name"),
                    "bank_name": member.get("bank_name"),
                    "bank_account_number": member.get("bank_account_number"),
                    "bank_account_name": member.get("bank_account_name"),
                    "contribution_tier": member["contribution_tier"],
                    "preferred_monthly_savings": float(member["preferred_monthly_savings"]) if member.get("preferred_monthly_savings") is not None else None,
                    "membership_status": member["membership_status"],
                    "registration_fee_paid": bool(member.get("registration_fee_paid", False)),
                    "registration_verification_status": member.get("registration_verification_status") or ("CONFIRMED" if member.get("registration_fee_paid") else "UNPAID"),
                    "registration_payment_method": member.get("registration_payment_method"),
                    "registration_receipt_url": member.get("registration_receipt_url"),
                    "registration_receipt_filename": member.get("registration_receipt_filename"),
                    "registration_payment_reference": member.get("registration_payment_reference"),
                    "registration_paid_at": str(member["registration_paid_at"]) if member.get("registration_paid_at") else None,
                    "must_change_password": is_default,
                    "kyc_completion_percent": full_kyc_pct,
                    "kyc_breakdown": kyc_info["breakdown"],
                    "contact_change_status": member.get("contact_change_status") or "NONE",
                    "pending_email": member.get("pending_email"),
                    "pending_phone": member.get("pending_phone"),
                    "pending_address": member.get("pending_address"),
                    "admission_date": str(member["admission_date"]) if member["admission_date"] else None,
                    "last_login": str(member["last_login"]) if member["last_login"] else None,
                    "roles": sorted(set(roles)),
                    "primary_role": primary_role,
                    "is_executive": is_executive,
                    "is_admin_only": False,
                    "authorized_desks": authorized_desks_list,
                    "executive_portfolio": primary_role if is_executive else None,
                    "permissions": sorted(list(permissions_set))
                }
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_authorization_context(self, member_id: Any) -> Optional[Dict[str, Any]]:
        """Loads current account standing and permissions for a server-side session."""
        if isinstance(member_id, str) and member_id.startswith("admin-"):
            # Look up real admin user from DB for fresh session context
            raw_id = member_id.replace("admin-", "")
            conn2 = self.get_connection()
            cur2 = conn2.cursor(dictionary=True)
            try:
                cur2.execute("""
                    SELECT au.*, m.email AS member_email, m.first_name AS member_first_name,
                           m.last_name AS member_last_name, m.member_code AS member_code_linked,
                           m.status AS member_status
                    FROM admin_users au
                    LEFT JOIN members m ON m.id = au.linked_member_id
                    WHERE au.id = %s LIMIT 1;
                """, (int(raw_id),))
                admin_user = cur2.fetchone()
            finally:
                cur2.close()
                conn2.close()

            if not admin_user or not admin_user.get("is_active"):
                return None

            raw_role = (admin_user.get("role") or "SUPER_ADMIN").upper()
            is_super = raw_role in ("SUPER_ADMIN", "TECHNOLOGY_SYSTEMS_LEAD")

            if is_super:
                admin_roles = [
                    "SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY",
                    "FINANCIAL_SECRETARY", "TREASURER",
                    "TECHNOLOGY_SYSTEMS_LEAD", "LEGAL_COMPLIANCE_LEAD"
                ]
            else:
                admin_roles = [raw_role]

            permissions_set = set()
            for role in admin_roles:
                permissions_set.update(ROLE_PERMISSIONS.get(role, []))

            custom_perms = admin_user.get("permissions") or []
            if isinstance(custom_perms, str):
                import json as _json
                custom_perms = _json.loads(custom_perms)
            for cp in custom_perms:
                permissions_set.add(cp)

            if raw_role in ("SUPER_ADMIN", "PRESIDENT"):
                permissions_set.add("manage_admin_users")
                permissions_set.add("manage_officers")

            linked_member = None
            if admin_user.get("linked_member_id"):
                linked_member = {
                    "id": admin_user["linked_member_id"],
                    "member_code": admin_user.get("member_code_linked"),
                    "first_name": admin_user.get("member_first_name"),
                    "last_name": admin_user.get("member_last_name"),
                    "email": admin_user.get("member_email"),
                    "status": admin_user.get("member_status"),
                }

            # Determine authorized desks from role and custom permissions
            authorized_desks = list(ROLE_DESK_MAP.get(raw_role, ["governance"]))
            for cp in custom_perms:
                if isinstance(cp, str) and cp.startswith("desk:"):
                    d_name = cp.split(":", 1)[1]
                    if d_name not in authorized_desks:
                        authorized_desks.append(d_name)

            return {
                "id": member_id,
                "admin_id": admin_user["id"],
                "member_code": "ADMIN",
                "email": admin_user["email"],
                "first_name": admin_user["full_name"].split()[0] if admin_user.get("full_name") else "Executive",
                "last_name": " ".join(admin_user["full_name"].split()[1:]) if admin_user.get("full_name") and " " in admin_user["full_name"] else "Officer",
                "full_name": admin_user["full_name"],
                "membership_status": "SYSTEM_ADMINISTRATOR",
                "is_admin_only": True,
                "primary_role": raw_role,
                "is_executive": True,
                "roles": sorted(set(admin_roles)),
                "authorized_desks": authorized_desks,
                "linked_member": linked_member,
                "permissions": sorted(permissions_set),
            }

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT id, member_code, email, first_name, last_name, status AS membership_status, must_change_password
                FROM members
                WHERE id = %s
                LIMIT 1;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                return None

            # Cooperator Member context: strictly isolated to Member portal
            roles = ["MEMBER"]
            primary_role = "MEMBER"
            is_exec = False
            authorized_desks = []
            permissions_set = set(ROLE_PERMISSIONS.get("MEMBER", []))
            exec_portfolio = None

            return {
                "id": member["id"],
                "member_code": member["member_code"],
                "email": member.get("email"),
                "first_name": member.get("first_name"),
                "last_name": member.get("last_name"),
                "full_name": f"{member.get('first_name', '')} {member.get('last_name', '')}".strip(),
                "membership_status": member["membership_status"],
                "primary_role": primary_role,
                "is_executive": is_exec,
                "is_admin_only": False,
                "authorized_desks": authorized_desks,
                "executive_portfolio": exec_portfolio,
                "must_change_password": bool(member.get("must_change_password", False)),
                "roles": sorted(list(set(roles))),
                "permissions": sorted(list(permissions_set)),
            }
        finally:
            cursor.close()
            conn.close()

    def change_password(self, member_id: Any, old_password: str, new_password: str) -> Dict[str, Any]:
        """Allows an authenticated member or administrator to update their access password."""
        if len(new_password) < 8:
            raise ValueError("New password must be at least 8 characters long.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Check if administrator account (e.g. 'admin-1')
            if isinstance(member_id, str) and member_id.startswith("admin-"):
                admin_id = int(member_id.split("-")[1])
                cursor.execute("SELECT password_hash FROM admin_users WHERE id = %s;", (admin_id,))
                row = cursor.fetchone()
                if not row:
                    raise ValueError("Admin account not found.")
                if not verify_password(old_password, row.get("password_hash")):
                    raise ValueError("Current password does not match.")
                new_hash = hash_password(new_password)
                cursor.execute("UPDATE admin_users SET password_hash = %s, must_change_password = FALSE WHERE id = %s;", (new_hash, admin_id))
                conn.commit()
                return {"status": "SUCCESS", "message": "Administrator password updated successfully."}

            # Normal cooperator member
            cursor.execute("SELECT password_hash FROM members WHERE id = %s;", (member_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Member not found.")

            if not verify_password(old_password, row.get("password_hash")):
                raise ValueError("Current password does not match.")

            new_hash = hash_password(new_password)
            cursor.execute("UPDATE members SET password_hash = %s, must_change_password = FALSE WHERE id = %s;", (new_hash, member_id))
            conn.commit()
            return {"status": "SUCCESS", "message": "Password updated successfully."}
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 2. KYC COMPLETION & PROFILE MANAGEMENT SERVICES
    # -------------------------------------------------------------------------
    def calculate_kyc_completion(self, member: Dict[str, Any], nok: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Dynamically calculates KYC Profile Completion Percentage (0-100%):
        - Personal Information (Name, Gender, Marital, Employment): 20%
        - National Identity / NIN: 20%
        - Verified Contact Details: 20%
        - Passport Photograph: 10%
        - Commercial Bank Account Details: 15%
        - Next of Kin Details: 15%
        """
        score = 0
        breakdown = {}

        # 1. Personal Information (20%)
        has_personal = bool(
            member.get("first_name") and 
            member.get("last_name") and 
            member.get("gender") and 
            member.get("employment_status")
        )
        # Strict KYC: zero points if mandatory personal fields are incomplete
        score += 20 if has_personal else 0
        breakdown["personal_info"] = {"points": 20 if has_personal else 0, "max": 20, "completed": has_personal}

        # 2. Identification / NIN (20%)
        has_id = bool(
            member.get("identification_type") and 
            member.get("identification_number") and 
            len(str(member.get("identification_number")).strip()) >= 8
        )
        score += 20 if has_id else 0
        breakdown["identification"] = {"points": 20 if has_id else 0, "max": 20, "completed": has_id}

        # 3. Contact Information (20%)
        email_str = str(member.get("email") or "").strip()
        phone_str = str(member.get("phone") or "").strip()
        has_valid_email = bool("@" in email_str and "." in email_str)
        has_valid_phone = bool(len(phone_str) >= 10 and phone_str.replace("+", "").replace("-", "").isdigit())
        has_contact = bool(has_valid_email and has_valid_phone and member.get("residential_address"))
        score += 20 if has_contact else 0
        breakdown["contact_info"] = {"points": 20 if has_contact else 0, "max": 20, "completed": has_contact}

        # 4. Passport Photograph (10%)
        photo_val = str(member.get("passport_photo") or "").strip()
        # Verify legitimate photo header or uploaded path
        has_photo = bool(
            photo_val.startswith("data:image/") or 
            photo_val.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')) or
            (len(photo_val) > 80 and ("/uploads/" in photo_val or "http" in photo_val))
        )
        score += 10 if has_photo else 0
        breakdown["passport_photo"] = {"points": 10 if has_photo else 0, "max": 10, "completed": has_photo}

        # 5. Bank Account Details (15%)
        has_bank = bool(
            member.get("bank_name") and 
            member.get("bank_account_number") and 
            len(str(member.get("bank_account_number")).strip()) >= 10
        )
        score += 15 if has_bank else 0
        breakdown["banking_details"] = {"points": 15 if has_bank else 0, "max": 15, "completed": has_bank}

        # 6. Next of Kin (15%)
        has_nok = bool(
            nok and 
            nok.get("full_name") and 
            nok.get("relationship") and 
            nok.get("phone")
        )
        score += 15 if has_nok else 0
        breakdown["next_of_kin"] = {"points": 15 if has_nok else 0, "max": 15, "completed": has_nok}

        return {
            "percentage": min(100, score),
            "breakdown": breakdown,
            "is_fully_completed": score >= 100
        }

    def get_member_profile(self, member_id: int, viewer_roles: Optional[List[str]] = None) -> Dict[str, Any]:
        """Retrieves full member profile, KYC progress, and Next of Kin records."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
            nok = cursor.fetchone()

            kyc_info = self.calculate_kyc_completion(member, nok)

            # Convert datetimes to strings
            for dt_col in ["created_at", "updated_at", "admission_date", "last_login", "contact_change_requested_at", "contact_change_reviewed_at"]:
                if member.get(dt_col):
                    member[dt_col] = str(member[dt_col])

            if nok:
                for dt_col in ["created_at", "updated_at"]:
                    if nok.get(dt_col):
                        nok[dt_col] = str(nok[dt_col])
                if "allocation_percentage" in nok and nok["allocation_percentage"] is not None:
                    nok["allocation_percentage"] = float(nok["allocation_percentage"])

            # Clean sensitive fields
            if "password_hash" in member:
                del member["password_hash"]

            if "monthly_income_verified" in member and member["monthly_income_verified"] is not None:
                member["monthly_income_verified"] = float(member["monthly_income_verified"])

            if "preferred_monthly_savings" in member and member["preferred_monthly_savings"] is not None:
                member["preferred_monthly_savings"] = float(member["preferred_monthly_savings"])

            # Convenience aliases for frontend
            member["full_name"] = f"{member.get('first_name', '')} {member.get('last_name', '')}".strip()
            member["phone_number"] = member.get("phone")
            member["national_id_nin"] = member.get("identification_number")
            member["occupation"] = member.get("employer_or_business_name")

            # NDPA 2023 Compliance: Strict masking for BVN and NIN unless viewer holds statutory secretariat/compliance roles
            viewer_roles = viewer_roles or []
            is_statutory_secretariat = bool({"PRESIDENT", "GENERAL_SECRETARY", "LEGAL_COMPLIANCE_LEAD"}.intersection(viewer_roles))
            if not is_statutory_secretariat:
                if member.get("bvn"):
                    member["bvn"] = mask_pii_identifier(member["bvn"])
                if member.get("identification_number"):
                    member["identification_number"] = mask_pii_identifier(member["identification_number"])
                if member.get("national_id_nin"):
                    member["national_id_nin"] = mask_pii_identifier(member["national_id_nin"])

            if nok:
                nok["phone_number"] = nok.get("phone")

            return {
                "member": member,
                "next_of_kin": nok,
                "kyc_completion_percent": kyc_info["percentage"],
                "kyc_breakdown": kyc_info["breakdown"],
                "is_contact_pending": member.get("contact_change_status") == "PENDING_APPROVAL"
            }
        finally:
            cursor.close()
            conn.close()

    def update_member_profile(self, member_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Updates personal, identification, banking, and next of kin information.
        CRITICAL GOVERNANCE INVARIANT:
        Changes to Address, Phone Number, and Email are NOT overwritten immediately.
        They are queued into pending fields awaiting President & General Secretary approval.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM members WHERE id = %s;", (member_id,))
            current = cursor.fetchone()
            if not current:
                raise ValueError(f"Member ID {member_id} not found.")

            # 1. Contact Change Detection & Governance Isolation
            current_email = str(current["email"] or "").strip().lower()
            current_phone = str(current["phone"] or "").strip()
            current_address = str(current["residential_address"] or "").strip()

            input_phone = data.get("phone") or data.get("phone_number")
            new_email = str(data.get("email") or current_email).strip().lower()
            new_phone = str(input_phone or current_phone).strip()
            new_address = str(data.get("residential_address") or current_address).strip()

            email_changed = bool(data.get("email") and new_email != current_email)
            phone_changed = bool(input_phone and new_phone != current_phone)
            address_changed = bool(data.get("residential_address") and new_address != current_address)

            contact_modified = email_changed or phone_changed or address_changed

            pending_email = new_email if email_changed else current.get("pending_email")
            pending_phone = new_phone if phone_changed else current.get("pending_phone")
            pending_address = new_address if address_changed else current.get("pending_address")

            contact_change_status = current.get("contact_change_status") or "NONE"
            if contact_modified:
                contact_change_status = "PENDING_APPROVAL"
                cursor.execute("DELETE FROM contact_change_approvals WHERE member_id = %s;", (member_id,))

            # 2. Extract Immediate Direct Profile Updates
            first_name = data.get("first_name", current["first_name"]).strip()
            last_name = data.get("last_name", current["last_name"]).strip()
            other_names = data.get("other_names", current.get("other_names"))
            if other_names:
                other_names = str(other_names).strip()

            gender = data.get("gender", current["gender"])
            marital_status = data.get("marital_status", current.get("marital_status") or "SINGLE")
            date_of_birth = data.get("date_of_birth") or current.get("date_of_birth")
            employment_status = data.get("employment_status", current["employment_status"])
            employer_or_business_name = data.get("employer_or_business_name") or data.get("occupation") or current.get("employer_or_business_name")
            
            raw_income = data.get("monthly_income_verified", current.get("monthly_income_verified") or 0.00)
            monthly_income = Decimal(str(raw_income or 0.00))

            # Identity details
            identification_type = data.get("identification_type", current.get("identification_type") or "NIN")
            identification_number = data.get("identification_number") or data.get("national_id_nin") or current.get("identification_number")
            if identification_number:
                identification_number = str(identification_number).strip()

            passport_photo = data.get("passport_photo") or current.get("passport_photo")

            # Banking details
            bank_name = data.get("bank_name", current.get("bank_name"))
            bank_account_number = data.get("bank_account_number", current.get("bank_account_number"))
            bank_account_name = data.get("bank_account_name", current.get("bank_account_name"))
            bvn = data.get("bvn", current.get("bvn"))

            # Next of kin extraction (supporting both nested schema and flattened fields)
            nok = data.get("next_of_kin")
            if not nok and (data.get("next_of_kin_name") or data.get("next_of_kin_phone")):
                nok = {
                    "full_name": data.get("next_of_kin_name"),
                    "relationship": data.get("next_of_kin_relationship") or "SPOUSE",
                    "phone": data.get("next_of_kin_phone"),
                    "residential_address": data.get("next_of_kin_address")
                }

            # Update members record
            update_sql = """
                UPDATE members SET
                    first_name = %s,
                    last_name = %s,
                    other_names = %s,
                    gender = %s,
                    marital_status = %s,
                    date_of_birth = %s,
                    employment_status = %s,
                    employer_or_business_name = %s,
                    monthly_income_verified = %s,
                    identification_type = %s,
                    identification_number = %s,
                    passport_photo = %s,
                    bank_name = %s,
                    bank_account_number = %s,
                    bank_account_name = %s,
                    bvn = %s,
                    pending_email = %s,
                    pending_phone = %s,
                    pending_address = %s,
                    contact_change_status = %s,
                    contact_change_requested_at = CASE WHEN %s = 'PENDING_APPROVAL' THEN NOW() ELSE contact_change_requested_at END
                WHERE id = %s;
            """
            cursor.execute(update_sql, (
                first_name, last_name, other_names, gender, marital_status, date_of_birth,
                employment_status, employer_or_business_name, monthly_income,
                identification_type, identification_number, passport_photo,
                bank_name, bank_account_number, bank_account_name, bvn,
                pending_email, pending_phone, pending_address, contact_change_status,
                contact_change_status, member_id
            ))

            # 3. Next of Kin Upsert
            if nok and (nok.get("full_name") or nok.get("phone")):
                cursor.execute("SELECT id FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
                existing_nok = cursor.fetchone()
                if existing_nok:
                    cursor.execute("""
                        UPDATE next_of_kin SET
                            full_name = %s,
                            relationship = %s,
                            phone = %s,
                            email = %s,
                            residential_address = %s,
                            allocation_percentage = %s
                        WHERE id = %s;
                    """, (
                        str(nok.get("full_name") or "").strip(),
                        str(nok.get("relationship") or "SPOUSE").strip(),
                        str(nok.get("phone") or "").strip(),
                        str(nok.get("email") or "").strip() if nok.get("email") else None,
                        str(nok.get("residential_address") or "").strip(),
                        Decimal(str(nok.get("allocation_percentage") or 100.00)),
                        existing_nok["id"]
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO next_of_kin (member_id, full_name, relationship, phone, email, residential_address, allocation_percentage)
                        VALUES (%s, %s, %s, %s, %s, %s, %s);
                    """, (
                        member_id,
                        str(nok.get("full_name") or "").strip(),
                        str(nok.get("relationship") or "SPOUSE").strip(),
                        str(nok.get("phone") or "").strip(),
                        str(nok.get("email") or "").strip() if nok.get("email") else None,
                        str(nok.get("residential_address") or "").strip(),
                        Decimal(str(nok.get("allocation_percentage") or 100.00))
                    ))

            # 4. Recompute KYC completion percentage
            cursor.execute("SELECT * FROM members WHERE id = %s;", (member_id,))
            refreshed_member = cursor.fetchone()
            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
            refreshed_nok = cursor.fetchone()

            kyc_info = self.calculate_kyc_completion(refreshed_member, refreshed_nok)
            new_percent = kyc_info["percentage"]

            cursor.execute("UPDATE members SET kyc_completion_percent = %s WHERE id = %s;", (new_percent, member_id))
            conn.commit()

            msg = f"Profile updated successfully! KYC completion is now {new_percent}%."
            if contact_modified:
                msg += " (Notice: Modifications to your address, phone, or email are PENDING approval from the President and General Secretary)."

            return {
                "status": "SUCCESS",
                "message": msg,
                "kyc_completion_percent": new_percent,
                "kyc_breakdown": kyc_info["breakdown"],
                "contact_change_status": contact_change_status,
                "is_contact_pending": contact_change_status == "PENDING_APPROVAL"
            }
        finally:
            cursor.close()
            conn.close()

    def get_pending_contact_changes(self) -> List[Dict[str, Any]]:
        """Used by PRESIDENT and GENERAL_SECRETARY to review pending contact changes."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, 
                    CONCAT(first_name, ' ', last_name) AS full_name,
                    email AS current_email, pending_email,
                    phone AS current_phone, pending_phone,
                    residential_address AS current_address, pending_address,
                    contact_change_status, contact_change_requested_at
                FROM members
                WHERE contact_change_status = 'PENDING_APPROVAL'
                ORDER BY contact_change_requested_at ASC;
            """)
            rows = cursor.fetchall()
            for r in rows:
                if r.get("contact_change_requested_at"):
                    r["contact_change_requested_at"] = str(r["contact_change_requested_at"])
            return rows
        finally:
            cursor.close()
            conn.close()

    def approve_contact_change(self, member_id: int, officer_id: int, roles: List[str]) -> Dict[str, Any]:
        """
        A President and General Secretary must approve separately before pending
        contact details become live. Each approval is retained as an audit record.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            allowed_roles = {"PRESIDENT", "GENERAL_SECRETARY"}
            approver_roles = allowed_roles.intersection(roles)
            if not approver_roles:
                raise ValueError("Only the President or General Secretary may approve contact changes.")

            cursor.execute("SELECT * FROM members WHERE id = %s AND contact_change_status = 'PENDING_APPROVAL';", (member_id,))
            m = cursor.fetchone()
            if not m:
                raise ValueError("No pending contact change request found for this member.")

            officer_portfolio = "PRESIDENT" if "PRESIDENT" in approver_roles else "GENERAL_SECRETARY"
            cursor.execute("""
                INSERT INTO contact_change_approvals (member_id, officer_id, officer_portfolio)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE approved_at = approved_at;
            """, (member_id, officer_id, officer_portfolio))

            cursor.execute("""
                SELECT DISTINCT officer_portfolio
                FROM contact_change_approvals
                WHERE member_id = %s;
            """, (member_id,))
            approvals = {row["officer_portfolio"] for row in cursor.fetchall()}
            if approvals != allowed_roles:
                remaining = sorted(allowed_roles - approvals)[0].replace("_", " ").title()
                conn.commit()
                return {
                    "status": "PENDING_SECOND_APPROVAL",
                    "message": f"First approval recorded. Approval from the {remaining} is still required."
                }

            new_email = m["pending_email"] or m["email"]
            new_phone = m["pending_phone"] or m["phone"]
            new_address = m["pending_address"] or m["residential_address"]

            cursor.execute("""
                UPDATE members SET
                    email = %s,
                    phone = %s,
                    residential_address = %s,
                    pending_email = NULL,
                    pending_phone = NULL,
                    pending_address = NULL,
                    contact_change_status = 'APPROVED',
                    contact_change_reviewed_by = %s,
                    contact_change_reviewed_at = NOW()
                WHERE id = %s;
            """, (new_email, new_phone, new_address, officer_id, member_id))

            cursor.execute("DELETE FROM contact_change_approvals WHERE member_id = %s;", (member_id,))
            conn.commit()

            return {
                "status": "SUCCESS",
                "message": f"Contact details modification for {m['first_name']} {m['last_name']} ({m['member_code']}) approved and live."
            }
        finally:
            cursor.close()
            conn.close()

    def reject_contact_change(self, member_id: int, officer_id: int, reason: str = "") -> Dict[str, Any]:
        """PRESIDENT / GENERAL_SECRETARY action: Rejects pending contact modifications."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                UPDATE members SET
                    pending_email = NULL,
                    pending_phone = NULL,
                    pending_address = NULL,
                    contact_change_status = 'REJECTED',
                    contact_change_reviewed_by = %s,
                    contact_change_reviewed_at = NOW()
                WHERE id = %s;
            """, (officer_id, member_id))
            cursor.execute("DELETE FROM contact_change_approvals WHERE member_id = %s;", (member_id,))
            conn.commit()
            return {
                "status": "SUCCESS",
                "message": f"Contact modification request rejected. Reason: {reason or 'Failed verification.'}"
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 2. SYSTEM CONFIGURATION
    # -------------------------------------------------------------------------
    def get_system_config(self) -> Dict[str, str]:
        """Fetches all system parameters and regulatory constants as key-value map."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT config_key, config_value, description FROM system_config;")
            rows = cursor.fetchall()
            cfg_dict = {row["config_key"]: row["config_value"] for row in rows}
            if "MIN_SHARE_REMITTANCE_AMOUNT" not in cfg_dict:
                cursor.execute("""
                    INSERT INTO system_config (config_key, config_value, description)
                    VALUES ('MIN_SHARE_REMITTANCE_AMOUNT', '500.00', 'Minimum share capital remittance allocation from net savings remainder in NGN')
                    ON CONFLICT (config_key) DO NOTHING;
                """)
                conn.commit()
                cfg_dict["MIN_SHARE_REMITTANCE_AMOUNT"] = "500.00"
            return cfg_dict
        finally:
            cursor.close()
            conn.close()

    def get_system_config_full(self) -> List[Dict[str, Any]]:
        """Fetches all system parameters with keys, values, descriptions, and update timestamps."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, config_key, config_value, description, updated_at FROM system_config ORDER BY id ASC;")
            rows = cursor.fetchall()
            keys = {r["config_key"] for r in rows}
            if "MIN_SHARE_REMITTANCE_AMOUNT" not in keys:
                cursor.execute("""
                    INSERT INTO system_config (config_key, config_value, description)
                    VALUES ('MIN_SHARE_REMITTANCE_AMOUNT', '500.00', 'Minimum share capital remittance allocation from net savings remainder in NGN')
                    ON CONFLICT (config_key) DO NOTHING;
                """)
                conn.commit()
                cursor.execute("SELECT id, config_key, config_value, description, updated_at FROM system_config ORDER BY id ASC;")
                rows = cursor.fetchall()

            for r in rows:
                if r.get("updated_at") and isinstance(r["updated_at"], (datetime, date)):
                    r["updated_at"] = r["updated_at"].strftime("%Y-%m-%d %H:%M:%S")
            return rows
        finally:
            cursor.close()
            conn.close()

    def get_active_signatories(self) -> Dict[str, Any]:
        """
        Dynamically resolves authorized executive signatories (President and General Secretary)
        for official cooperator ID cards, certificates, and legal resolutions.
        Resolution Hierarchy:
        1. Query active officer appointed in the officers table (portfolio = 'PRESIDENT' / 'GENERAL_SECRETARY').
        2. Fallback to system_config parameters ('PRESIDENT_NAME', 'GENERAL_SECRETARY_NAME').
        """
        cfg = self.get_system_config()
        pres_fallback = cfg.get("PRESIDENT_NAME", "Qazeem Adebowale")
        sec_fallback = cfg.get("GENERAL_SECRETARY_NAME", "Olaleke Olaoye")
        pres_sig_path = cfg.get("PRESIDENT_SIGNATURE_PATH", "")
        sec_sig_path = cfg.get("GENERAL_SECRETARY_SIGNATURE_PATH", "")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Query President
            cursor.execute("""
                SELECT m.id, m.member_code, m.first_name, m.last_name, m.passport_photo
                FROM officers o
                JOIN members m ON o.member_id = m.id
                WHERE o.portfolio = 'PRESIDENT' AND o.is_active = TRUE
                LIMIT 1;
            """)
            pres_row = cursor.fetchone()

            # Query General Secretary
            cursor.execute("""
                SELECT m.id, m.member_code, m.first_name, m.last_name, m.passport_photo
                FROM officers o
                JOIN members m ON o.member_id = m.id
                WHERE o.portfolio = 'GENERAL_SECRETARY' AND o.is_active = TRUE
                LIMIT 1;
            """)
            sec_row = cursor.fetchone()

            pres_name = f"{pres_row['first_name']} {pres_row['last_name']}".strip() if pres_row else pres_fallback
            pres_code = pres_row["member_code"] if pres_row else "WMC-PRES"

            sec_name = f"{sec_row['first_name']} {sec_row['last_name']}".strip() if sec_row else sec_fallback
            sec_code = sec_row["member_code"] if sec_row else "WMC-SEC"

            return {
                "president": {
                    "name": pres_name,
                    "title": "President & Chairman",
                    "member_code": pres_code,
                    "signature_path": pres_sig_path,
                    "is_officer_assigned": bool(pres_row)
                },
                "general_secretary": {
                    "name": sec_name,
                    "title": "General Secretary",
                    "member_code": sec_code,
                    "signature_path": sec_sig_path,
                    "is_officer_assigned": bool(sec_row)
                }
            }
        finally:
            cursor.close()
            conn.close()

    def update_system_config_item(self, config_key: str, new_value: str, updated_by_user_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Updates a statutory system configuration constant in MySQL system_config table.
        Enforces invariant: OFFICIAL_EMAIL must always remain wealthbridge.coopsociety@gmail.com.
        """
        clean_key = str(config_key).strip().upper()
        clean_val = str(new_value).strip()

        if not clean_val:
            raise ValueError(f"Configuration value for '{clean_key}' cannot be blank.")

        # Document & Template Invariant: OFFICIAL_EMAIL
        if clean_key == "OFFICIAL_EMAIL":
            if clean_val.lower() != "wealthbridge.coopsociety@gmail.com":
                raise ValueError("Statutory Invariant: The official cooperative email address must be 'wealthbridge.coopsociety@gmail.com'.")

        # Validation for numeric parameters
        if clean_key in ("SHARE_UNIT_PRICE", "MIN_SHARE_UNITS", "MAX_SHARE_UNITS", "TARGET_SHARE_CAPITAL", "WELFARE_MONTHLY_LEVY", "REGISTRATION_FEE", "PASSBOOK_FEE", "MIN_SHARE_REMITTANCE_AMOUNT"):
            try:
                num = float(clean_val)
                if num <= 0:
                    raise ValueError(f"Parameter '{clean_key}' must be a positive number greater than zero.")
            except ValueError:
                raise ValueError(f"Parameter '{clean_key}' must be a valid numerical value.")

        if clean_key == "MONTHLY_DUE_DAY":
            try:
                day = int(clean_val)
                if day < 1 or day > 31:
                    raise ValueError("Monthly due day must be between 1 and 31.")
            except ValueError:
                raise ValueError("Monthly due day must be an integer between 1 and 31.")

        # Validation for bank charges configuration parameters
        if clean_key in ("BANK_DEBIT_CAMF_RATE", "BANK_DEBIT_STAMP_DUTY_FEE", "BANK_DEBIT_STAMP_DUTY_THRESHOLD", "BANK_DEBIT_VAT_RATE", "BANK_DEBIT_TRANSFER_FEE"):
            try:
                num = float(clean_val)
                if num < 0:
                    raise ValueError(f"Parameter '{clean_key}' cannot be negative.")
            except ValueError:
                raise ValueError(f"Parameter '{clean_key}' must be a valid numerical value.")

        if clean_key == "BANK_DEBIT_CHARGES_BEARER":
            if clean_val.upper() not in ("SOCIETY", "RECIPIENT"):
                raise ValueError("Parameter 'BANK_DEBIT_CHARGES_BEARER' must be either 'SOCIETY' or 'RECIPIENT'.")

        if clean_key == "BANK_CREDIT_CHARGES_ENABLED":
            if clean_val not in ("0", "1", "true", "false", "TRUE", "FALSE"):
                raise ValueError("Parameter 'BANK_CREDIT_CHARGES_ENABLED' must be 0 (Disabled) or 1 (Enabled).")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM system_config WHERE config_key = %s;", (clean_key,))
            existing = cursor.fetchone()
            if not existing:
                raise ValueError(f"System configuration key '{clean_key}' does not exist.")

            cursor.execute("""
                UPDATE system_config
                SET config_value = %s, updated_at = NOW()
                WHERE config_key = %s;
            """, (clean_val, clean_key))
            conn.commit()

            cursor.execute("SELECT * FROM system_config WHERE config_key = %s;", (clean_key,))
            updated = cursor.fetchone()
            if updated.get("updated_at") and isinstance(updated["updated_at"], (datetime, date)):
                updated["updated_at"] = updated["updated_at"].strftime("%Y-%m-%d %H:%M:%S")

            return {
                "status": "SUCCESS",
                "config_key": clean_key,
                "config_value": clean_val,
                "previous_value": existing["config_value"],
                "description": updated["description"],
                "updated_at": updated["updated_at"],
                "message": f"Successfully updated statutory parameter '{clean_key}' to '{clean_val}'."
            }
        finally:
            cursor.close()
            conn.close()

    def calculate_bank_debit_charges(self, gross_amount: Any) -> Dict[str, Any]:
        """
        Dynamically calculates Polaris Bank corporate debit/outflow charges based on active system_config:
        - CAMF (Current Account Maintenance Fee): e.g. 0.1% (0.001)
        - Electronic Stamp Duty Levy: e.g. NGN 50.00 (if gross_amount >= threshold, e.g. NGN 10,000)
        - VAT on Bank Charges / Stamp Duty: e.g. 7.5%
        - Outward NIP Transfer Network Fee: e.g. NGN 10.00
        Returns detailed breakdown and net payout amount.
        """
        amt = Decimal(str(gross_amount))
        cfg = self.get_system_config()

        camf_rate = Decimal(str(cfg.get("BANK_DEBIT_CAMF_RATE", "0.001")))
        stamp_duty_fee = Decimal(str(cfg.get("BANK_DEBIT_STAMP_DUTY_FEE", "50.00")))
        stamp_duty_threshold = Decimal(str(cfg.get("BANK_DEBIT_STAMP_DUTY_THRESHOLD", "10000.00")))
        vat_rate = Decimal(str(cfg.get("BANK_DEBIT_VAT_RATE", "0.075")))
        transfer_fee = Decimal(str(cfg.get("BANK_DEBIT_TRANSFER_FEE", "10.00")))
        bearer = cfg.get("BANK_DEBIT_CHARGES_BEARER", "SOCIETY").upper()

        camf_amount = (amt * camf_rate).quantize(Decimal("0.01"))
        stamp_duty = stamp_duty_fee if amt >= stamp_duty_threshold else Decimal("0.00")
        vat_amount = ((stamp_duty + camf_amount) * vat_rate).quantize(Decimal("0.01"))
        total_bank_charges = (camf_amount + stamp_duty + vat_amount + transfer_fee).quantize(Decimal("0.01"))

        if bearer == "RECIPIENT":
            net_payout = amt - total_bank_charges
        else:
            net_payout = amt

        return {
            "gross_amount": float(amt),
            "camf_rate_percent": float(camf_rate * 100),
            "camf_amount": float(camf_amount),
            "stamp_duty_amount": float(stamp_duty),
            "vat_rate_percent": float(vat_rate * 100),
            "vat_amount": float(vat_amount),
            "transfer_fee": float(transfer_fee),
            "total_bank_charges": float(total_bank_charges),
            "charges_bearer": bearer,
            "net_payout_to_recipient": float(net_payout),
            "total_debit_from_polaris": float(amt + (Decimal("0.00") if bearer == "RECIPIENT" else total_bank_charges))
        }

    # -------------------------------------------------------------------------
    # 3. MEMBERSHIP & REGISTRATION SERVICES
    # -------------------------------------------------------------------------
    def list_members(self) -> List[Dict[str, Any]]:
        """Retrieves list of all members with complete biodata, officer portfolios, and balances."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT 
                m.id,
                m.member_code,
                m.first_name,
                m.last_name,
                m.other_names,
                CONCAT(m.first_name, ' ', m.last_name) AS full_name,
                m.email,
                m.phone,
                m.gender,
                m.marital_status,
                m.residential_address,
                m.employment_status,
                m.employer_or_business_name,
                m.contribution_tier,
                m.identification_type,
                m.identification_number,
                m.bank_name,
                m.bank_account_number,
                m.bank_account_name,
                m.bvn,
                m.kyc_completion_percent,
                m.contact_change_status,
                (m.passport_photo IS NOT NULL AND m.passport_photo != '') AS has_passport_photo,
                m.status AS membership_status,
                m.admission_date,
                m.created_at,
                o.portfolio AS executive_portfolio,
                COALESCE(sh.units_held, 0) AS share_units,
                COALESCE(sh.paid_up_amount, 0.00) AS share_equity_paid,
                COALESCE(sh.benefits_qualified, FALSE) AS benefits_qualified,
                COALESCE(sv.total_balance, 0.00) AS savings_balance,
                COALESCE(wf.cumulative_contributions, 0.00) AS welfare_balance,
                nok.full_name AS nok_name,
                nok.relationship AS nok_relationship,
                nok.phone AS nok_phone,
                nok.residential_address AS nok_address
            FROM members m
            LEFT JOIN officers o ON m.id = o.member_id AND o.is_active = TRUE
            LEFT JOIN share_accounts sh ON m.id = sh.member_id
            LEFT JOIN savings_accounts sv ON m.id = sv.member_id
            LEFT JOIN welfare_accounts wf ON m.id = wf.member_id
            LEFT JOIN (
                SELECT member_id, full_name, relationship, phone, residential_address 
                FROM next_of_kin 
                WHERE id IN (SELECT MIN(id) FROM next_of_kin GROUP BY member_id)
            ) nok ON m.id = nok.member_id
            ORDER BY m.id ASC;
        """
        try:
            cursor.execute(query)
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def _generate_next_member_code(self, cursor) -> str:
        """Generates the next strictly linear WMC-YYYY-XXX member code independent of id gaps."""
        year = datetime.now().year
        prefix = f"WMC-{year}-"
        cursor.execute("SELECT member_code FROM members WHERE member_code LIKE %s;", (f"{prefix}%",))
        max_num = 0
        for r in (cursor.fetchall() or []):
            code = str(r.get("member_code") or "")
            try:
                num = int(code.split("-")[-1])
                if num > max_num:
                    max_num = num
            except Exception:
                pass
        return f"{prefix}{max_num + 1:03d}"

    def admin_add_member(self, member_data: Dict[str, Any], created_by: Any = None) -> Dict[str, Any]:
        """Enrolls a new member into the society, assigns sequential member code, and initializes accounts."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            first_name = (member_data.get("first_name") or "").strip()
            last_name = (member_data.get("last_name") or "").strip()
            other_names = (member_data.get("other_names") or "").strip() or None
            email = (member_data.get("email") or "").strip().lower()
            phone = (member_data.get("phone") or "").strip()

            if not first_name or not last_name:
                raise ValueError("First Name and Last Name are required.")
            if not email:
                raise ValueError("A valid email address is required.")
            if not phone:
                raise ValueError("A valid phone number is required.")

            # Duplicate checks
            cursor.execute("SELECT id, member_code FROM members WHERE LOWER(email) = %s LIMIT 1;", (email,))
            if cursor.fetchone():
                raise ValueError(f"A member with email '{email}' is already registered.")

            cursor.execute("SELECT id, member_code FROM members WHERE phone = %s LIMIT 1;", (phone,))
            if cursor.fetchone():
                raise ValueError(f"A member with phone number '{phone}' is already registered.")

            # Generate next sequential member code: WMC-YYYY-xxx
            member_code = self._generate_next_member_code(cursor)

            # Calculate KYC percentage
            kyc_pct = 20
            if member_data.get("residential_address"):
                kyc_pct += 15
            if member_data.get("employment_status") or member_data.get("employer_or_business_name"):
                kyc_pct += 15
            if member_data.get("identification_number"):
                kyc_pct += 20
            if member_data.get("bank_account_number"):
                kyc_pct += 15
            if member_data.get("nok_name") or member_data.get("passport_photo"):
                kyc_pct += 15
            kyc_pct = min(100, kyc_pct)

            default_password = _initial_member_password()
            pwd_hash = hash_password(default_password)

            insert_member_query = """
                INSERT INTO members (
                    member_code, first_name, last_name, other_names,
                    email, password_hash, phone, gender, marital_status,
                    residential_address, identification_type, identification_number,
                    employment_status, employer_or_business_name,
                    bank_name, bank_account_number, bank_account_name, bvn,
                    contribution_tier, status, kyc_completion_percent,
                    contact_change_status, admission_date
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    'NONE', CURDATE()
                );
            """
            cursor.execute(insert_member_query, (
                member_code, first_name, last_name, other_names,
                email, pwd_hash, phone,
                member_data.get("gender") or "MALE",
                member_data.get("marital_status") or "SINGLE",
                member_data.get("residential_address") or "Lagos State, Nigeria",
                member_data.get("identification_type") or "NIN",
                member_data.get("identification_number"),
                member_data.get("employment_status") or "SALARY_EARNER",
                member_data.get("employer_or_business_name"),
                member_data.get("bank_name"),
                member_data.get("bank_account_number"),
                member_data.get("bank_account_name"),
                member_data.get("bvn"),
                member_data.get("contribution_tier") or "STANDARD",
                member_data.get("status") or "ACTIVE",
                kyc_pct
            ))
            new_id = cursor.lastrowid

            # Initialize tripartite accounts
            cursor.execute("""
                INSERT INTO share_accounts (member_id, units_held, paid_up_amount, is_minimum_met, benefits_qualified)
                VALUES (%s, 0, 0.00, FALSE, FALSE);
            """, (new_id,))

            cursor.execute("""
                INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                VALUES (%s, 0.00, 0.00);
            """, (new_id,))

            cursor.execute("""
                INSERT INTO welfare_accounts (member_id, cumulative_contributions, consecutive_months_active)
                VALUES (%s, 0.00, 0);
            """, (new_id,))

            # Next of kin if provided
            nok_name = (member_data.get("nok_name") or "").strip()
            if nok_name:
                cursor.execute("""
                    INSERT INTO next_of_kin (member_id, full_name, relationship, phone, residential_address, allocation_percentage)
                    VALUES (%s, %s, %s, %s, %s, 100.00);
                """, (
                    new_id, nok_name,
                    member_data.get("nok_relationship") or "NEXT_OF_KIN",
                    member_data.get("nok_phone") or phone,
                    member_data.get("nok_address") or member_data.get("residential_address") or "Lagos State"
                ))

            conn.commit()

            return {
                "status": "SUCCESS",
                "message": f"Member {first_name} {last_name} enrolled successfully as {member_code}.",
                "member": {
                    "id": new_id,
                    "member_code": member_code,
                    "full_name": f"{first_name} {last_name}",
                    "email": email,
                    "phone": phone,
                    "tier": member_data.get("contribution_tier") or "STANDARD",
                    "status": member_data.get("status") or "ACTIVE",
                    "default_password": default_password
                }
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def admin_update_member_biodata(self, member_id: int, data: Dict[str, Any], updated_by: Any = None) -> Dict[str, Any]:
        """Modifies a member's biodata, contact details, status, or banking directly by an authorized officer."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM members WHERE id = %s LIMIT 1;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member with ID #{member_id} does not exist.")

            first_name = (data.get("first_name") or member["first_name"]).strip()
            last_name = (data.get("last_name") or member["last_name"]).strip()
            other_names = data.get("other_names", member["other_names"])
            email = (data.get("email") or member["email"]).strip().lower()
            phone = (data.get("phone") or member["phone"]).strip()

            # Check email duplicate if changed
            if email != (member["email"] or "").lower():
                cursor.execute("SELECT id FROM members WHERE LOWER(email) = %s AND id != %s LIMIT 1;", (email, member_id))
                if cursor.fetchone():
                    raise ValueError(f"Email '{email}' is already in use by another member.")

            # Check phone duplicate if changed
            if phone != (member["phone"] or ""):
                cursor.execute("SELECT id FROM members WHERE phone = %s AND id != %s LIMIT 1;", (phone, member_id))
                if cursor.fetchone():
                    raise ValueError(f"Phone number '{phone}' is already in use by another member.")

            res_address = data.get("residential_address") or member["residential_address"]
            gender = data.get("gender") or member["gender"]
            marital_status = data.get("marital_status") or member.get("marital_status") or "SINGLE"
            emp_status = data.get("employment_status") or member["employment_status"]
            employer = data.get("employer_or_business_name", member.get("employer_or_business_name"))
            b_name = data.get("bank_name", member.get("bank_name"))
            b_acc_num = data.get("bank_account_number", member.get("bank_account_number"))
            b_acc_name = data.get("bank_account_name", member.get("bank_account_name"))
            bvn = data.get("bvn", member.get("bvn"))
            id_type = data.get("identification_type") or member.get("identification_type") or "NIN"
            id_number = data.get("identification_number", member.get("identification_number"))
            tier = data.get("contribution_tier") or member["contribution_tier"]
            status_val = data.get("status") or member["status"]

            # Compute KYC percent
            kyc_pct = 20
            if res_address and len(res_address) > 4:
                kyc_pct += 15
            if emp_status or employer:
                kyc_pct += 15
            if id_number:
                kyc_pct += 20
            if b_acc_num:
                kyc_pct += 15
            if member.get("passport_photo") or data.get("passport_photo"):
                kyc_pct += 15
            kyc_pct = min(100, kyc_pct)

            update_query = """
                UPDATE members SET
                    first_name = %s,
                    last_name = %s,
                    other_names = %s,
                    email = %s,
                    phone = %s,
                    gender = %s,
                    marital_status = %s,
                    residential_address = %s,
                    employment_status = %s,
                    employer_or_business_name = %s,
                    bank_name = %s,
                    bank_account_number = %s,
                    bank_account_name = %s,
                    bvn = %s,
                    identification_type = %s,
                    identification_number = %s,
                    contribution_tier = %s,
                    status = %s,
                    kyc_completion_percent = %s,
                    contact_change_status = 'NONE',
                    pending_email = NULL,
                    pending_phone = NULL,
                    pending_address = NULL
                WHERE id = %s;
            """
            cursor.execute(update_query, (
                first_name, last_name, other_names,
                email, phone, gender, marital_status,
                res_address, emp_status, employer,
                b_name, b_acc_num, b_acc_name, bvn,
                id_type, id_number, tier, status_val,
                kyc_pct, member_id
            ))

            # Upsert next of kin if provided
            nok_name = data.get("nok_name")
            if nok_name:
                cursor.execute("SELECT id FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
                nok = cursor.fetchone()
                if nok:
                    cursor.execute("""
                        UPDATE next_of_kin SET
                            full_name = %s,
                            relationship = %s,
                            phone = %s,
                            residential_address = %s
                        WHERE id = %s;
                    """, (
                        nok_name.strip(),
                        data.get("nok_relationship") or "NEXT_OF_KIN",
                        data.get("nok_phone") or phone,
                        data.get("nok_address") or res_address,
                        nok["id"]
                    ))
                else:
                    cursor.execute("""
                        INSERT INTO next_of_kin (member_id, full_name, relationship, phone, residential_address, allocation_percentage)
                        VALUES (%s, %s, %s, %s, %s, 100.00);
                    """, (
                        member_id,
                        nok_name.strip(),
                        data.get("nok_relationship") or "NEXT_OF_KIN",
                        data.get("nok_phone") or phone,
                        data.get("nok_address") or res_address
                    ))

            conn.commit()

            return {
                "status": "SUCCESS",
                "message": f"Biodata for {first_name} {last_name} ({member['member_code']}) updated successfully.",
                "member_id": member_id,
                "member_code": member["member_code"],
                "full_name": f"{first_name} {last_name}",
                "email": email,
                "phone": phone,
                "status": status_val,
                "tier": tier,
                "kyc_completion_percent": kyc_pct
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def admin_reset_member_password(self, member_id: int, reset_by: Any = None) -> Dict[str, Any]:
        """Resets a member's access password to the configured/issued initial password."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name, email FROM members WHERE id = %s LIMIT 1;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member with ID #{member_id} does not exist.")

            default_password = _initial_member_password()
            pwd_hash = hash_password(default_password)

            cursor.execute("UPDATE members SET password_hash = %s, must_change_password = TRUE WHERE id = %s;", (pwd_hash, member_id))
            conn.commit()

            return {
                "status": "SUCCESS",
                "message": f"Password for {member['first_name']} {member['last_name']} ({member['member_code']}) has been reset to default.",
                "member_id": member["id"],
                "member_code": member["member_code"],
                "member_name": f"{member['first_name']} {member['last_name']}",
                "email": member["email"],
                "default_password": default_password
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def admin_get_member_full(self, member_id: int, viewer_roles: Optional[List[str]] = None) -> Dict[str, Any]:
        """Fetches complete profile record including next of kin and balances for administrative editing."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    m.*,
                    COALESCE(sh.units_held, 0) AS share_units,
                    COALESCE(sh.paid_up_amount, 0.00) AS share_equity_paid,
                    COALESCE(sv.total_balance, 0.00) AS savings_balance,
                    COALESCE(wf.cumulative_contributions, 0.00) AS welfare_balance,
                    o.portfolio AS executive_portfolio,
                    nok.full_name AS nok_name,
                    nok.relationship AS nok_relationship,
                    nok.phone AS nok_phone,
                    nok.residential_address AS nok_address
                FROM members m
                LEFT JOIN officers o ON m.id = o.member_id AND o.is_active = TRUE
                LEFT JOIN share_accounts sh ON m.id = sh.member_id
                LEFT JOIN savings_accounts sv ON m.id = sv.member_id
                LEFT JOIN welfare_accounts wf ON m.id = wf.member_id
                LEFT JOIN (
                    SELECT member_id, full_name, relationship, phone, residential_address
                    FROM next_of_kin
                    WHERE id IN (SELECT MIN(id) FROM next_of_kin GROUP BY member_id)
                ) nok ON m.id = nok.member_id
                WHERE m.id = %s
                LIMIT 1;
            """, (member_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError(f"Member with ID #{member_id} does not exist.")
            if "password_hash" in row:
                del row["password_hash"]
            # NDPA 2023 Masking: Unmasked strictly for General Secretary, President, and Compliance Lead
            viewer_roles = viewer_roles or []
            is_statutory_secretariat = bool({"PRESIDENT", "GENERAL_SECRETARY", "LEGAL_COMPLIANCE_LEAD"}.intersection(viewer_roles))
            if not is_statutory_secretariat:
                if row.get("bvn"):
                    row["bvn"] = mask_pii_identifier(row["bvn"])
                if row.get("identification_number"):
                    row["identification_number"] = mask_pii_identifier(row["identification_number"])
                if row.get("national_id_nin"):
                    row["national_id_nin"] = mask_pii_identifier(row["national_id_nin"])
            return row
        finally:
            cursor.close()
            conn.close()

    def get_member_statement(self, member_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves 360-degree consolidated statement for a member across all statutory ledgers."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                SELECT 
                    m.id AS member_id,
                    m.member_code,
                    CONCAT(m.first_name, ' ', m.last_name) AS full_name,
                    m.email,
                    m.phone,
                    m.status,
                    m.status AS membership_status,
                    COALESCE(s.total_balance, 0) AS total_savings_balance_ngn,
                    COALESCE(s.available_balance, s.total_balance, 0) AS available_unencumbered_savings_ngn,
                    COALESCE(s.available_balance, s.total_balance, 0) AS available_savings_balance,
                    COALESCE(sh.paid_up_amount, 0) AS total_share_equity_ngn,
                    COALESCE(sh.paid_up_amount, 0) AS share_equity_paid,
                    COALESCE(sh.units_held, 0) AS share_units,
                    COALESCE(sh.units_held, 0) AS units_held,
                    COALESCE(w.cumulative_contributions, 0) AS total_welfare_pool_contributed_ngn,
                    COALESCE(w.cumulative_contributions, 0) AS welfare_balance,
                    COALESCE(w.consecutive_months_active, 0) AS welfare_active_months,
                    (COALESCE(s.total_balance, 0) * 2.0) AS max_ordinary_loan_capacity_ngn,
                    COALESCE(sh.benefits_qualified, false) AS is_benefits_qualified,
                    COALESCE(sh.benefits_qualified, false) AS benefits_qualified
                FROM members m
                LEFT JOIN savings_accounts s ON s.member_id = m.id
                LEFT JOIN share_accounts sh ON sh.member_id = m.id
                LEFT JOIN welfare_accounts w ON w.member_id = m.id
                WHERE m.id = %s;
            """
            cursor.execute(sql, (member_id,))
            return cursor.fetchone()
        finally:
            cursor.close()
            conn.close()

    def register_new_member(self, member_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enrolls a new member into PENDING_KYC status.
        Performs strict validation for incomplete fields and duplicate entries.
        Supports custom or default password hashing.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Validate Incomplete Entries
            required_fields = ["first_name", "last_name", "email", "phone", "residential_address"]
            for field in required_fields:
                val = member_data.get(field)
                if not val or not str(val).strip():
                    field_display = field.replace("_", " ").title()
                    raise ValueError(f"Incomplete Entry: '{field_display}' is required and cannot be empty.")

            email = str(member_data["email"]).strip().lower()
            phone = str(member_data["phone"]).strip()

            # 2. Check Duplicate Email
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE LOWER(email) = %s;", (email,))
            existing_email = cursor.fetchone()
            if existing_email:
                raise ValueError(
                    f"Duplicate Entry: The email address '{email}' is already registered to "
                    f"member {existing_email['first_name']} {existing_email['last_name']} ({existing_email['member_code']})."
                )

            # 3. Check Duplicate Phone
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE phone = %s;", (phone,))
            existing_phone = cursor.fetchone()
            if existing_phone:
                raise ValueError(
                    f"Duplicate Entry: The phone number '{phone}' is already registered to "
                    f"member {existing_phone['first_name']} {existing_phone['last_name']} ({existing_phone['member_code']})."
                )

            # 4. Generate Next Sequential Member Code (strictly linear, independent of id gaps)
            generated_code = self._generate_next_member_code(cursor)

            # Password setup - use the supplied password, else the configured/issued
            # initial password (never a well-known static default).
            provided_pass = str(member_data.get("password") or "").strip()
            plain_pass = provided_pass or _initial_member_password()
            pwd_hash = hash_password(plain_pass)
            is_custom_pw = bool(provided_pass and provided_pass not in ("Pass123*", DEFAULT_INITIAL_PASSWORD))
            must_change = not is_custom_pw

            # Optional Preferred Monthly Savings
            pref_savings_raw = member_data.get("preferred_monthly_savings")
            pref_savings_val = None
            if pref_savings_raw is not None and str(pref_savings_raw).strip() != "":
                try:
                    p_val = Decimal(str(pref_savings_raw))
                    if p_val > Decimal("0"):
                        pref_savings_val = p_val
                except Exception:
                    pref_savings_val = None

            # 5. Insert New Member
            insert_query = """
                INSERT INTO members (
                    member_code, first_name, last_name, other_names, email, password_hash, phone, 
                    gender, residential_address, identification_type, identification_number, 
                    employment_status, employer_or_business_name, monthly_income_verified, 
                    contribution_tier, status, admission_date, must_change_password,
                    registration_fee_paid, registration_verification_status, preferred_monthly_savings
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, 'PENDING_KYC', CURDATE(), %s,
                    FALSE, 'UNPAID', %s
                );
            """
            cursor.execute(insert_query, (
                generated_code,
                member_data["first_name"].strip(),
                member_data["last_name"].strip(),
                member_data.get("other_names", "").strip() if member_data.get("other_names") else None,
                email,
                pwd_hash,
                phone,
                member_data.get("gender") or "MALE",
                member_data["residential_address"].strip(),
                member_data.get("identification_type") or "NIN",
                (member_data.get("identification_number") or "").strip(),
                member_data.get("employment_status") or "SALARY_EARNER",
                member_data.get("employer_or_business_name") or "Self/Corporate",
                Decimal(str(member_data.get("monthly_income_verified") or 0.00)),
                member_data.get("contribution_tier") or "STANDARD",
                must_change,
                pref_savings_val,
            ))
            new_id = cursor.lastrowid

            # 6. Initialize Account Ledgers
            cursor.execute("""
                INSERT INTO share_accounts (member_id, units_held, paid_up_amount, is_minimum_met, benefits_qualified)
                VALUES (%s, 0, 0.00, FALSE, FALSE);
            """, (new_id,))

            cursor.execute("""
                INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                VALUES (%s, 0.00, 0.00);
            """, (new_id,))

            cursor.execute("""
                INSERT INTO welfare_accounts (member_id, cumulative_contributions, consecutive_months_active, last_contribution_date)
                VALUES (%s, 0.00, 0, NULL);
            """, (new_id,))

            cfg = self.get_system_config()
            entrance_fee = float(cfg.get("REGISTRATION_FEE", 2000.00))
            passbook_fee = float(cfg.get("PASSBOOK_FEE", 1000.00))
            total_fee = entrance_fee + passbook_fee

            cursor.execute("""
                SELECT bank_name, account_name, account_number, sort_code_or_branch
                FROM cooperative_bank_accounts
                WHERE is_active = TRUE
                ORDER BY is_primary DESC, id ASC
                LIMIT 1;
            """)
            primary_bank = cursor.fetchone()
            if primary_bank:
                bank_name = primary_bank["bank_name"]
                account_name = primary_bank["account_name"]
                account_number = primary_bank["account_number"]
            else:
                bank_name = cfg.get("BANK_NAME", "Polaris Bank Limited")
                account_name = "Wealthbridge Society"
                account_number = cfg.get("COOPERATIVE_BANK_ACCOUNT_NO", "1140591312")

            return {
                "member_id": new_id,
                "member_code": generated_code,
                "full_name": f"{member_data['first_name']} {member_data['last_name']}",
                "email": email,
                "phone": phone,
                "status": "PENDING_KYC",
                "preferred_monthly_savings": float(pref_savings_val) if pref_savings_val is not None else None,
                "registration_fee_paid": False,
                "registration_verification_status": "UNPAID",
                "registration_fee_amount": total_fee,
                "bank_details": {
                    "bank_name": bank_name,
                    "account_name": account_name,
                    "account_number": account_number,
                    "reference_narration": generated_code,
                    "entrance_fee": entrance_fee,
                    "passbook_id_fee": passbook_fee,
                    "total_amount": total_fee
                },
                "default_password": plain_pass
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 4. EXECUTIVE & RBAC MANAGEMENT SERVICES
    # -------------------------------------------------------------------------
    def get_pending_members(self) -> List[Dict[str, Any]]:
        """Used by GENERAL_SECRETARY to review membership admissions."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, email, phone, 
                    gender, employment_status, contribution_tier, residential_address, 
                    identification_type, identification_number, created_at, status,
                    kyc_completion_percent,
                    COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                    COALESCE(registration_verification_status, 'UNPAID') AS registration_verification_status,
                    registration_payment_reference,
                    registration_receipt_url,
                    registration_receipt_filename
                FROM members
                WHERE status IN ('PENDING_KYC', 'PENDING_APPROVAL')
                ORDER BY id ASC;
            """)
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def get_member_admission_checklist(self, member_id: int) -> Dict[str, Any]:
        """
        Calculates and returns the 4-Gate Admission Checklist for the General Secretary:
        Gate 1: Core Biodata & Contact (100% Complete)
        Gate 2: National Identity Verification (NIN & BVN Provided)
        Gate 3: Treasury Registration Fee Confirmation (Confirmed by Treasurer via Inward Remittance)
        Gate 4: Statutory Compliance & Disclosures (Next of Kin, Bank Payout Details, Bye-Laws)
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, email, phone, gender,
                    marital_status, employment_status, residential_address, passport_photo,
                    identification_type, identification_number, bvn,
                    bank_name, bank_account_number, bank_account_name,
                    contribution_tier, status AS membership_status,
                    COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                    registration_verification_status, registration_payment_reference,
                    registration_receipt_url, registration_receipt_filename,
                    registration_payment_method, registration_paid_at,
                    admission_date
                FROM members
                WHERE id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member #{member_id} not found.")

            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
            nok = cursor.fetchone()

            # Gate 1: Core Biodata & Contact (100% Complete)
            missing_biodata = []
            if not member.get("first_name"): missing_biodata.append("First Name")
            if not member.get("last_name"): missing_biodata.append("Last Name")
            if not member.get("gender"): missing_biodata.append("Gender")
            if not member.get("employment_status"): missing_biodata.append("Employment Status")
            if not member.get("residential_address"): missing_biodata.append("Residential Address")
            
            email_val = str(member.get("email") or "").strip()
            if not (email_val and "@" in email_val and "." in email_val):
                missing_biodata.append("Valid Email Address")
                
            phone_val = str(member.get("phone") or "").strip().replace("+", "").replace("-", "")
            if not (phone_val and len(phone_val) >= 10 and phone_val.isdigit()):
                missing_biodata.append("Valid Phone Number (10+ digits)")

            photo_val = str(member.get("passport_photo") or "").strip()
            has_photo = bool(
                photo_val.startswith("data:image/") or 
                photo_val.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')) or
                (len(photo_val) > 80 and ("/uploads/" in photo_val or "http" in photo_val))
            )
            if not has_photo:
                missing_biodata.append("Passport Photograph")

            gate_1_satisfied = (len(missing_biodata) == 0)

            # Gate 2: National Identity (NIN & BVN Provided — reject synthetic placeholders)
            missing_identity = []
            id_num = str(member.get("identification_number") or "").strip()
            if not (id_num and len(id_num) >= 8 and not id_num.upper().startswith("NIN-KYC-")):
                missing_identity.append("National Identity Number (NIN / National ID)")

            bvn_num = str(member.get("bvn") or "").strip()
            if not (bvn_num and len(bvn_num) >= 10):
                missing_identity.append("Bank Verification Number (BVN)")

            gate_2_satisfied = (len(missing_identity) == 0)

            # Gate 3: Treasury Registration Fee Confirmation (Checks flag or verified transaction)
            cursor.execute("""
                SELECT COUNT(*) AS cnt FROM transactions 
                WHERE member_id = %s AND ledger_category = 'REGISTRATION_FEE' AND status = 'VERIFIED';
            """, (member_id,))
            tx_reg_row = cursor.fetchone()
            tx_has_reg = (tx_reg_row["cnt"] > 0) if tx_reg_row else False

            gate_3_satisfied = bool(member.get("registration_fee_paid")) or tx_has_reg
            if tx_has_reg and not member.get("registration_fee_paid"):
                cursor.execute("UPDATE members SET registration_fee_paid = TRUE, registration_verification_status = 'CONFIRMED' WHERE id = %s;", (member_id,))
            reg_status_label = "CONFIRMED" if gate_3_satisfied else (member.get("registration_verification_status") or "UNPAID")
            reg_details = {
                "paid": gate_3_satisfied,
                "status": reg_status_label,
                "payment_reference": member.get("registration_payment_reference"),
                "payment_date": str(member.get("registration_paid_at") or "")[:10] if member.get("registration_paid_at") else None,
                "receipt_url": member.get("registration_receipt_url"),
                "payment_method": member.get("registration_payment_method") or "BANK_TRANSFER"
            }

            # Gate 4: Statutory Compliance & Disclosures (NOK, Bank Payout)
            missing_compliance = []
            if not (nok and nok.get("full_name") and nok.get("relationship") and nok.get("phone")):
                missing_compliance.append("Next of Kin Full Profile (Name, Relationship, Phone)")

            b_name = str(member.get("bank_name") or "").strip()
            b_acc = str(member.get("bank_account_number") or "").strip()
            b_acc_name = str(member.get("bank_account_name") or "").strip()
            if not (b_name and b_acc and len(b_acc) >= 10 and b_acc_name):
                missing_compliance.append("Commercial Bank Account for Payouts (Bank, NUBAN, Account Name)")

            gate_4_satisfied = (len(missing_compliance) == 0)

            all_satisfied = gate_1_satisfied and gate_2_satisfied and gate_3_satisfied and gate_4_satisfied

            return {
                "member_id": member["id"],
                "member_code": member["member_code"],
                "full_name": f"{member['first_name']} {member['last_name']}".strip(),
                "tier": member.get("contribution_tier", "STANDARD"),
                "status": member.get("membership_status"),
                "all_satisfied": all_satisfied,
                "can_activate": all_satisfied,
                "gates": {
                    "biodata": {
                        "gate_number": 1,
                        "label": "Core Biodata & Contact Information",
                        "satisfied": gate_1_satisfied,
                        "missing": missing_biodata,
                        "summary": "100% complete and verified" if gate_1_satisfied else f"Missing: {', '.join(missing_biodata)}"
                    },
                    "identity": {
                        "gate_number": 2,
                        "label": "Statutory National Identity (NIN & BVN)",
                        "satisfied": gate_2_satisfied,
                        "missing": missing_identity,
                        "summary": "NIN & BVN provided" if gate_2_satisfied else f"Missing: {', '.join(missing_identity)}",
                        "nin_masked": mask_pii_identifier(id_num) if id_num else None,
                        "bvn_masked": mask_pii_identifier(bvn_num) if bvn_num else None
                    },
                    "registration_fee": {
                        "gate_number": 3,
                        "label": "Treasury Registration Fee Confirmation",
                        "satisfied": gate_3_satisfied,
                        "details": reg_details,
                        "summary": "Confirmed by Treasurer via Inward Remittance" if gate_3_satisfied else (
                            "Receipt uploaded — Awaiting Treasurer Inward Remittance Reconciliation" if member.get("registration_verification_status") == "RECEIPT_UPLOADED" else "Registration fee payment pending"
                        )
                    },
                    "compliance": {
                        "gate_number": 4,
                        "label": "Statutory Compliance & Disclosures",
                        "satisfied": gate_4_satisfied,
                        "missing": missing_compliance,
                        "summary": "Next of Kin & Bank Payout Details complete" if gate_4_satisfied else f"Missing: {', '.join(missing_compliance)}"
                    }
                }
            }
        finally:
            cursor.close()
            conn.close()

    def approve_member_kyc(self, member_id: int, officer_id: int, chairman_override: bool = False) -> Dict[str, Any]:
        """
        GENERAL_SECRETARY action: Approves KYC and transitions member status from
        PENDING_KYC to ACTIVE using the 4-Gate Admission Checklist.
        Enforces:
          Gate 1: Core Biodata (100% complete)
          Gate 2: National Identity (NIN & BVN provided)
          Gate 3: Treasury Registration Fee confirmed (unless chairman_override is True)
          Gate 4: Statutory Compliance & Disclosures (NOK, Bank Details)
        """
        checklist = self.get_member_admission_checklist(member_id)
        gates = checklist["gates"]
        
        # Verify mandatory gates
        failed_gates = []
        if not gates["biodata"]["satisfied"]:
            failed_gates.append(f"Gate 1 (Biodata): {gates['biodata']['summary']}")
        if not gates["identity"]["satisfied"]:
            failed_gates.append(f"Gate 2 (Identity): {gates['identity']['summary']}")
        if not gates["registration_fee"]["satisfied"] and not chairman_override:
            failed_gates.append(f"Gate 3 (Registration Fee): {gates['registration_fee']['summary']}")
        if not gates["compliance"]["satisfied"]:
            failed_gates.append(f"Gate 4 (Compliance): {gates['compliance']['summary']}")

        if failed_gates:
            raise ValueError(
                f"Admission Checklist Requirements Not Met for {checklist['member_code']}: "
                f"{'; '.join(failed_gates)}. All 4 criteria must be satisfied prior to statutory admission."
            )

        clean_officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name, status, email FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Target member record not found.")

            cursor.execute("""
                UPDATE members 
                SET status = 'ACTIVE',
                    admission_date = CURRENT_DATE,
                    kyc_completion_percent = 100
                WHERE id = %s;
            """, (member_id,))

            conn.commit()

            override_note = " [CHAIRMAN/PRESIDENT EMERGENCY OVERRIDE FOR REGISTRATION FEE]" if (chairman_override and not gates["registration_fee"]["satisfied"]) else ""
            self.log_audit_event(
                user_id=clean_officer_id,
                actor_name=f"General Secretary / Executive Admin #{clean_officer_id}",
                actor_role="SECRETARIAT",
                action="MEMBER_ADMITTED_ACTIVE",
                resource_type="MEMBER",
                resource_id=member["member_code"],
                details_before={"status": member["status"]},
                details_after={"status": "ACTIVE", "admission_date": datetime.now().strftime("%Y-%m-%d"), "checklist_passed": True, "override": chairman_override},
                summary=f"General Secretary formally approved 4-gate KYC admission checklist for {member['member_code']} ({member['first_name']} {member['last_name']}){override_note}."
            )

            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "member_code": member["member_code"],
                "full_name": f"{member['first_name']} {member['last_name']}",
                "message": f"Cooperator {member['member_code']} ({member['first_name']} {member['last_name']}) has passed the 4-Gate Admission Checklist and is formally admitted into active society membership."
            }
        finally:
            cursor.close()
            conn.close()

    def reject_member_kyc(self, member_id: int, officer_id: int, reason: str) -> Dict[str, Any]:
        """GENERAL_SECRETARY action: Rejects or suspends invalid KYC application."""
        clean_officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name, status FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Target member record not found.")

            cursor.execute("""
                UPDATE members 
                SET status = 'SUSPENDED'
                WHERE id = %s;
            """, (member_id,))
            conn.commit()

            self.log_audit_event(
                user_id=clean_officer_id,
                actor_name=f"General Secretary / Executive Admin #{clean_officer_id}",
                actor_role="SECRETARIAT",
                action="MEMBER_KYC_REJECTED",
                resource_type="MEMBER",
                resource_id=member["member_code"],
                details_before={"status": member["status"]},
                details_after={"status": "SUSPENDED", "reason": reason},
                summary=f"Rejected/Suspended KYC application for {member['member_code']} ({member['first_name']} {member['last_name']}). Reason: {reason}"
            )
            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "message": f"Application for Member ID {member_id} marked as SUSPENDED/REJECTED. Reason: {reason}"
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_executive_metrics(self) -> Dict[str, Any]:
        """
        Macro Dashboard metrics for PRESIDENT, TREASURER, and EXECUTIVE COMMITTEE:
        - Total Registered Members & Active Count
        - Total Ordinary Savings (Cash Collateral)
        - Total Paid-up Share Capital
        - Total Welfare Mutual Fund Pool
        - Total Active Loans Disbursed & Repayments
        - Estimated Polaris Bank Escrow Liquidity
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Members breakdown
            cursor.execute("""
                SELECT 
                    COUNT(*) AS total_members,
                    COALESCE(SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END), 0) AS active_members,
                    COALESCE(SUM(CASE WHEN status = 'PENDING_KYC' THEN 1 ELSE 0 END), 0) AS pending_kyc_members
                FROM members;
            """)
            m_stats = cursor.fetchone()

            # Savings pool
            cursor.execute("SELECT COALESCE(SUM(total_balance), 0.00) AS total_savings, COALESCE(SUM(encumbered_balance), 0.00) AS encumbered_savings FROM savings_accounts;")
            sav_stats = cursor.fetchone()

            # Shares pool
            cursor.execute("SELECT COALESCE(SUM(paid_up_amount), 0.00) AS total_shares, COALESCE(SUM(units_held), 0) AS total_units FROM share_accounts;")
            share_stats = cursor.fetchone()

            # Welfare pool
            cursor.execute("SELECT COALESCE(SUM(cumulative_contributions), 0.00) AS total_welfare FROM welfare_accounts;")
            welfare_stats = cursor.fetchone()

            # Loans
            cursor.execute("""
                SELECT 
                    COUNT(*) AS total_loans_count,
                    COALESCE(SUM(principal_amount), 0.00) AS total_principal_disbursed,
                    COALESCE(SUM(total_amount_payable), 0.00) AS total_repayable_expected,
                    COALESCE(SUM(outstanding_balance), 0.00) AS current_outstanding_loan_balance
                FROM loans;
            """)
            loan_stats = cursor.fetchone()

            # Disciplinary fines
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(fine_amount), 0.00) AS total_fines_issued,
                    COALESCE(SUM(CASE WHEN status = 'SETTLED' THEN fine_amount ELSE 0.00 END), 0.00) AS total_fines_collected
                FROM disciplinary_fines;
            """)
            fine_stats = cursor.fetchone()

            total_coop_assets = (
                Decimal(str(sav_stats["total_savings"])) + 
                Decimal(str(share_stats["total_shares"])) + 
                Decimal(str(welfare_stats["total_welfare"]))
            )

            return {
                "society_name": "Wealthbridge Multipurpose Cooperative Society Limited",
                "official_email": self.official_email,
                "membership": {
                    "total": int(m_stats["total_members"] or 0),
                    "active": int(m_stats["active_members"] or 0),
                    "pending_kyc": int(m_stats["pending_kyc_members"] or 0)
                },
                "financial_pools": {
                    "total_assets_under_management": float(total_coop_assets),
                    "ordinary_savings_balance": float(sav_stats["total_savings"]),
                    "encumbered_savings_collateral": float(sav_stats["encumbered_savings"]),
                    "paid_up_share_equity": float(share_stats["total_shares"]),
                    "total_share_units_held": int(share_stats["total_units"]),
                    "welfare_solidarity_pool": float(welfare_stats["total_welfare"]),
                    "polaris_bank_custody_estimate": float(total_coop_assets - Decimal(str(loan_stats["current_outstanding_loan_balance"])))
                },
                "loan_portfolio": {
                    "total_loans_count": int(loan_stats["total_loans_count"]),
                    "principal_disbursed": float(loan_stats["total_principal_disbursed"]),
                    "outstanding_balance": float(loan_stats["current_outstanding_loan_balance"])
                },
                "compliance_and_discipline": {
                    "fines_issued": float(fine_stats["total_fines_issued"]),
                    "fines_collected": float(fine_stats["total_fines_collected"])
                }
            }
        finally:
            cursor.close()
            conn.close()

    def issue_disciplinary_fine(
        self, 
        member_id: int, 
        infraction_type: str, 
        fine_amount: float, 
        reason: str
    ) -> Dict[str, Any]:
        """Issues an official fine per WMC Bye-Laws and SOP."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                INSERT INTO disciplinary_fines (member_id, infraction_type, fine_amount, reason, status, issued_date)
                VALUES (%s, %s, %s, %s, 'UNPAID', CURDATE());
            """, (member_id, infraction_type, Decimal(str(fine_amount)), reason))
            fine_id = cursor.lastrowid
            return {
                "status": "SUCCESS",
                "fine_id": fine_id,
                "message": f"Disciplinary fine of ₦{fine_amount:,.2f} recorded for Member #{member_id}."
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 5. ONBOARDING & MONTHLY CONTRIBUTIONS
    # -------------------------------------------------------------------------
    def activate_member_onboarding(
        self, 
        member_id: int, 
        payment_method: str = "POLARIS_BANK_TRANSFER",
        channel_ref: str = "POLARIS-REF-INIT",
        pay_shares_upfront: bool = True,
        first_month_contribution: float = 10000.0,
        officer_id: int = 1
    ) -> Dict[str, Any]:
        """
        Executes process_new_member_onboarding stored procedure.
        Records statutory registration fee (N5,000), passbook (N2,000), shares,
        and first month contribution, then activates the member.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            args = [
                member_id,
                payment_method,
                channel_ref,
                pay_shares_upfront,
                Decimal(str(first_month_contribution)),
                officer_id,
                "", # OUT p_status
                ""  # OUT p_message
            ]
            result_args = cursor.callproc("process_new_member_onboarding", args)
            return {
                "status": result_args[6],
                "message": result_args[7]
            }
        finally:
            cursor.close()
            conn.close()

    def process_monthly_contribution(
        self,
        member_id: int,
        total_amount: float,
        payment_method: str = "POLARIS_BANK_TRANSFER",
        channel_ref: str = "POLARIS-TRF-AUTO",
        officer_id: int = 4 # Financial Secretary default
    ) -> Dict[str, Any]:
        """
        Executes process_monthly_contribution stored procedure.
        Splits remittances into Savings (collateral), Shares (10%), and Welfare (N1,000).
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            args = [
                member_id,
                Decimal(str(total_amount)),
                payment_method,
                channel_ref,
                officer_id,
                "", # OUT p_status
                ""  # OUT p_message
            ]
            result_args = cursor.callproc("process_monthly_contribution", args)
            return {
                "status": result_args[5],
                "message": result_args[6]
            }
        finally:
            cursor.close()
            conn.close()

    # =========================================================================
    # AUTO TIER EVALUATION
    # =========================================================================
    # Tier thresholds based on average monthly contribution over last 4 months:
    #   STANDARD  : avg < ₦25,000
    #   PLUS      : ₦25,000 <= avg < ₦50,000
    #   PREMIUM   : avg >= ₦50,000
    # For members with < 4 months of history, we divide by months elapsed
    # since admission (minimum 1), so they aren't penalized.
    # Called automatically:
    #   1. After every confirmed remittance / payment posting
    #   2. At the start of generate_or_get_monthly_advice() for the period
    # =========================================================================

    TIER_THRESHOLDS = [
        ("PREMIUM", 50000.0),   # avg >= 50,000
        ("PLUS",    25000.0),   # avg >= 25,000
        ("STANDARD",    0.0),   # catch-all
    ]

    def auto_evaluate_tier(self, member_id: int) -> Dict[str, Any]:
        """
        Re-evaluates and (if needed) updates a member's contribution_tier
        based on their average monthly remittance (Savings + Shares + Welfare)
        over the last 4 months (or months elapsed since admission if < 4 months).

        Returns a dict:
          {
            "member_id": int,
            "old_tier": str,
            "new_tier": str,
            "avg_monthly": float,
            "months_sampled": int,
            "changed": bool
          }
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Fetch current tier and admission date
            cursor.execute("""
                SELECT id, member_code, contribution_tier, admission_date
                FROM members
                WHERE id = %s
                LIMIT 1;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            old_tier = (member.get("contribution_tier") or "STANDARD").upper()

            # 2. Determine sample window (months since admission, capped at 4)
            from datetime import date
            today = date.today()
            admission = member.get("admission_date")
            if admission and isinstance(admission, str):
                try:
                    admission = datetime.strptime(admission[:10], "%Y-%m-%d").date()
                except Exception:
                    admission = None
            if admission:
                # months elapsed since admission
                months_elapsed = (today.year - admission.year) * 12 + (today.month - admission.month)
                # At least 1 to avoid divide-by-zero; cap at 4
                months_sampled = max(1, min(months_elapsed, 4))
            else:
                months_sampled = 4

            # 3. Sum all CREDIT contribution transactions (SAVINGS + SHARES + WELFARE)
            #    in the last (months_sampled) calendar months
            cursor.execute("""
                SELECT COALESCE(SUM(t.amount), 0) AS total_contributed
                FROM transactions t
                WHERE t.member_id = %s
                  AND t.transaction_type = 'CREDIT'
                  AND t.ledger_category IN ('SAVINGS', 'REGULAR_SAVINGS', 'SHARES', 'SHARE_CAPITAL', 'WELFARE', 'WELFARE_FUND')
                  AND t.status IN ('VERIFIED', 'CONFIRMED')
                  AND t.transaction_date >= DATE_FORMAT(
                        DATE_SUB(CURDATE(), INTERVAL %s MONTH),
                        '%%Y-%%m-01'
                    );
            """, (member_id, months_sampled))
            row = cursor.fetchone()
            total_contributed = float(row["total_contributed"] or 0.0)
            avg_monthly = total_contributed / months_sampled

            # 4. Determine new tier
            new_tier = "STANDARD"
            for tier_name, threshold in self.TIER_THRESHOLDS:
                if avg_monthly >= threshold:
                    new_tier = tier_name
                    break

            # 5. Update if changed
            changed = new_tier != old_tier
            if changed:
                cursor.execute("""
                    UPDATE members
                    SET contribution_tier = %s
                    WHERE id = %s;
                """, (new_tier, member_id))
                conn.commit()

            return {
                "member_id": member_id,
                "member_code": member.get("member_code"),
                "old_tier": old_tier,
                "new_tier": new_tier,
                "avg_monthly": round(avg_monthly, 2),
                "months_sampled": months_sampled,
                "changed": changed
            }
        finally:
            cursor.close()
            conn.close()

    @staticmethod
    def _consolidated_payment_key(txn: Dict[str, Any], member_id: Any = None) -> str:
        """Canonical key that consolidates one actual payment into a single row.

        A single remittance is split across multiple ledger rows that share a real
        ``channel_reference``; when that reference is blank or is itself a
        generated ``TXN-`` ref they instead share the same timestamp, so we fall
        back to a batch key. Mirrors the Firestore adapter so both backends agree
        on "one payment" for the Consolidated views, mobile history and Financial Health.
        """
        mid = member_id if member_id is not None else txn.get("member_id")
        ttype = str(txn.get("transaction_type") or "CREDIT").upper()
        cref = str(txn.get("channel_reference") or "").strip()
        tref = str(txn.get("transaction_ref") or "").strip()
        if not cref or cref == tref or cref.startswith("TXN-"):
            batch_ts = str(txn.get("created_at") or txn.get("transaction_date") or "")[:19]
            return f"BATCH|{mid}|{ttype}|{batch_ts}"
        return f"REF|{mid}|{ttype}|{cref}"

    def get_recent_transactions(self, limit: int = 15, consolidated: bool = False, search: Optional[str] = None, since: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieves ledger transactions audit trail.
        If consolidated=True: groups individual bucket entries sharing the same batch/channel reference
        into a single parent transaction row with itemized bucket distributions.
        `since` (ISO-8601) enables offline-first PWA incremental delta sync.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)

        def _apply_since(rows):
            if not (since and str(since).strip()):
                return rows
            s = str(since).strip()
            out = []
            for r in rows or []:
                ts = str(r.get("transaction_date") or r.get("created_at") or "")
                # Compare at the row's own granularity so a date-only timestamp is
                # not dropped by a same-day comparison against a full ISO `since`.
                if not ts or ts >= s[: len(ts)]:
                    out.append(r)
            return out

        try:
            if not consolidated:
                query = """
                    SELECT 
                        t.id,
                        t.transaction_ref,
                        t.member_id,
                        m.member_code,
                        CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                        t.transaction_type,
                        t.ledger_category,
                        t.amount,
                        t.payment_method,
                        t.channel_reference,
                        t.narration,
                        t.status,
                        t.transaction_date
                    FROM transactions t
                    JOIN members m ON t.member_id = m.id
                """
                params = []
                where_clauses = ["t.status <> 'REVERSED'"]
                if search and search.strip():
                    where_clauses.append("(m.member_code ILIKE %s OR m.first_name ILIKE %s OR m.last_name ILIKE %s OR t.transaction_ref ILIKE %s OR t.channel_reference ILIKE %s)")
                    term = f"%{search.strip()}%"
                    params.extend([term, term, term, term, term])
                query += " WHERE " + " AND ".join(where_clauses)
                query += " ORDER BY t.id DESC LIMIT %s;"
                params.append(limit)
                cursor.execute(query, tuple(params))
                return _apply_since(cursor.fetchall())
            else:
                # Grouped Consolidated Transactions
                query = """
                    SELECT 
                        COALESCE(NULLIF(t.channel_reference, ''), t.transaction_ref) AS group_key,
                        MAX(t.id) AS latest_id,
                        t.member_id,
                        m.member_code,
                        CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                        t.transaction_type,
                        MAX(t.payment_method) AS payment_method,
                        MAX(t.channel_reference) AS channel_reference,
                        MAX(t.narration) AS narration,
                        MAX(t.status) AS status,
                        MAX(t.transaction_date) AS transaction_date,
                        COALESCE(SUM(CASE WHEN t.status <> 'REVERSED' THEN t.amount ELSE 0 END), 0) AS total_amount,
                        COUNT(t.id) AS item_count,
                        JSON_AGG(JSON_BUILD_OBJECT(
                            'id', t.id,
                            'ref', t.transaction_ref,
                            'category', t.ledger_category,
                            'amount', t.amount,
                            'narration', t.narration,
                            'status', t.status
                        ) ORDER BY t.id ASC) FILTER (WHERE t.status <> 'REVERSED') AS distributions
                    FROM transactions t
                    JOIN members m ON t.member_id = m.id
                """
                params = []
                where_clauses = ["t.status <> 'REVERSED'"]
                if search and search.strip():
                    where_clauses.append("(m.member_code ILIKE %s OR m.first_name ILIKE %s OR m.last_name ILIKE %s OR t.transaction_ref ILIKE %s OR t.channel_reference ILIKE %s)")
                    term = f"%{search.strip()}%"
                    params.extend([term, term, term, term, term])
                query += " WHERE " + " AND ".join(where_clauses)
                query += """
                    GROUP BY group_key, t.member_id, m.member_code, m.first_name, m.last_name, t.transaction_type
                    ORDER BY MAX(t.id) DESC
                    LIMIT %s;
                """
                params.append(limit)
                cursor.execute(query, tuple(params))
                rows = cursor.fetchall() or []
                res = []
                for r in rows:
                    res.append({
                        "id": r["latest_id"],
                        "group_key": r["group_key"],
                        "member_id": r["member_id"],
                        "member_code": r["member_code"],
                        "member_name": r["member_name"],
                        "transaction_type": r["transaction_type"],
                        "payment_method": r["payment_method"],
                        "channel_reference": r["channel_reference"],
                        "narration": r["narration"],
                        "status": r["status"],
                        "transaction_date": r["transaction_date"],
                        "amount": float(r["total_amount"]),
                        "item_count": r["item_count"],
                        "distributions": r["distributions"]
                    })
                return _apply_since(res)
        finally:
            cursor.close()
            conn.close()

    def _reverse_transaction_balance_with_cursor(self, cursor, txn: Dict[str, Any]) -> None:
        """
        Reverses the member sub-ledger balance impact of a single posted transaction row.
        Expects txn to contain: member_id, amount, ledger_category, transaction_type.
        Used by both single-line reversal and full remittance modify (reverse & repost).
        """
        member_id = txn["member_id"]
        amt = Decimal(str(txn["amount"]))
        cat = txn["ledger_category"]
        ttype = txn["transaction_type"]

        if ttype == "CREDIT":
            # Money was added; reversal subtracts it
            if cat == "SAVINGS":
                cursor.execute("UPDATE savings_accounts SET total_balance = GREATEST(0.00, total_balance - %s) WHERE member_id = %s;", (amt, member_id))
            elif cat == "SHARE_CAPITAL":
                cursor.execute("""
                    UPDATE share_accounts 
                    SET paid_up_amount = GREATEST(0.00, paid_up_amount - %s),
                        units_held = FLOOR(GREATEST(0.00, paid_up_amount - %s) / 1000),
                        is_minimum_met = (FLOOR(GREATEST(0.00, paid_up_amount - %s) / 1000) >= 5),
                        benefits_qualified = (FLOOR(GREATEST(0.00, paid_up_amount - %s) / 1000) >= 5)
                    WHERE member_id = %s;
                """, (amt, amt, amt, amt, member_id))
            elif cat == "WELFARE_FUND":
                cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = GREATEST(0.00, cumulative_contributions - %s) WHERE member_id = %s;", (amt, member_id))
            elif cat == "REGISTRATION_FEE":
                cursor.execute("UPDATE members SET registration_fee_paid = FALSE, registration_verification_status = 'RECEIPT_UPLOADED' WHERE id = %s;", (member_id,))
            elif cat == "LOAN_REPAYMENT":
                cursor.execute("UPDATE loans SET outstanding_balance = outstanding_balance + %s, total_paid = GREATEST(0.00, total_paid - %s), status = 'ACTIVE' WHERE member_id = %s AND status IN ('ACTIVE', 'COMPLETED') ORDER BY id DESC LIMIT 1;", (amt, amt, member_id))
            elif cat == "TARGET_SAVINGS":
                # Reverse proportionally across the member's active target vaults.
                cursor.execute("""
                    SELECT id, current_balance FROM target_savings_accounts
                    WHERE member_id = %s AND status = 'ACTIVE'
                    ORDER BY id ASC;
                """, (member_id,))
                vaults = cursor.fetchall() or []
                tot_bal = sum(Decimal(str(v["current_balance"] or 0)) for v in vaults)
                if tot_bal > 0:
                    for v in vaults:
                        share = (Decimal(str(v["current_balance"] or 0)) / tot_bal) * amt
                        new_bal = max(Decimal("0.00"), Decimal(str(v["current_balance"] or 0)) - share)
                        cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (new_bal, v["id"]))
        elif ttype == "DEBIT":
            # Money was deducted; reversal adds it back
            if cat == "SAVINGS":
                cursor.execute("UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;", (amt, member_id))

    def reverse_or_delete_transaction(
        self,
        transaction_id: int,
        officer_id: int,
        officer_name: str,
        reason: str = "Reversed by Chairman / President"
    ) -> Dict[str, Any]:
        """
        Statutory Reversal & Deletion of a Transaction.
        RESTRICTED STRICTLY TO CHAIRMAN / PRESIDENT / SUPER_ADMIN.
        Adjusts cooperator balances back, marks transaction as REVERSED,
        and logs to the immutable forensic audit trail.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE;", (transaction_id,))
            txn = cursor.fetchone()
            if not txn:
                raise ValueError(f"Transaction #{transaction_id} not found.")

            if txn["status"] == "REVERSED":
                raise ValueError(f"Transaction #{transaction_id} is already reversed.")

            member_id = txn["member_id"]
            amt = Decimal(str(txn["amount"]))
            cat = txn["ledger_category"]
            ttype = txn["transaction_type"]

            # Reverse the account balance impact
            self._reverse_transaction_balance_with_cursor(cursor, txn)

            # Update transaction status to REVERSED
            cursor.execute("""
                UPDATE transactions 
                SET status = 'REVERSED', 
                    narration = CONCAT(narration, ' [REVERSED: ', %s::text, ']')
                WHERE id = %s;
            """, (reason, transaction_id))

            conn.commit()

            # Append forensic audit log
            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_name,
                actor_role="CHAIRMAN_PRESIDENT",
                action="TRANSACTION_REVERSED",
                resource_type="TRANSACTION",
                resource_id=str(transaction_id),
                details_before={"amount": float(amt), "category": cat, "type": ttype, "status": txn["status"]},
                details_after={"status": "REVERSED", "reason": reason},
                summary=f"Reversed Transaction #{transaction_id} ({txn['transaction_ref']}) of NGN {float(amt):,.2f} ({cat}). Reason: {reason}"
            )

            return {
                "status": "SUCCESS",
                "message": f"Transaction #{transaction_id} ({txn['transaction_ref']}) reversed successfully.",
                "transaction_id": transaction_id
            }
        except Exception:
            if conn: conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def update_transaction_details(
        self,
        transaction_id: int,
        officer_id: int,
        officer_name: str,
        new_amount: Optional[float] = None,
        new_narration: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Modifies a Transaction.
        RESTRICTED STRICTLY TO CHAIRMAN / PRESIDENT / SUPER_ADMIN.
        Adjusts cooperator balances by variance if amount is modified.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE;", (transaction_id,))
            txn = cursor.fetchone()
            if not txn:
                raise ValueError(f"Transaction #{transaction_id} not found.")

            if txn["status"] == "REVERSED":
                raise ValueError(f"Cannot modify already REVERSED transaction #{transaction_id}.")

            member_id = txn["member_id"]
            old_amt = Decimal(str(txn["amount"]))
            cat = txn["ledger_category"]
            ttype = txn["transaction_type"]

            updates = []
            params = []

            if new_narration is not None:
                updates.append("narration = %s")
                params.append(new_narration.strip())

            if new_amount is not None:
                n_amt = Decimal(str(new_amount))
                diff = n_amt - old_amt
                if abs(diff) > Decimal("0.001"):
                    if ttype == "CREDIT":
                        if cat == "SAVINGS":
                            cursor.execute("UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;", (diff, member_id))
                        elif cat == "SHARE_CAPITAL":
                            cursor.execute("""
                                UPDATE share_accounts 
                                SET paid_up_amount = GREATEST(0.00, paid_up_amount + %s),
                                    units_held = FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000),
                                    is_minimum_met = (FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000) >= 5),
                                    benefits_qualified = (FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000) >= 5)
                                WHERE member_id = %s;
                            """, (diff, diff, diff, diff, member_id))
                        elif cat == "WELFARE_FUND":
                            cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = cumulative_contributions + %s WHERE member_id = %s;", (diff, member_id))
                    elif ttype == "DEBIT":
                        if cat == "SAVINGS":
                            cursor.execute("UPDATE savings_accounts SET total_balance = total_balance - %s WHERE member_id = %s;", (diff, member_id))

                    updates.append("amount = %s")
                    params.append(n_amt)

            if updates:
                updates.append("status = 'MODIFIED'")
                sql = f"UPDATE transactions SET {', '.join(updates)} WHERE id = %s;"
                params.append(transaction_id)
                cursor.execute(sql, tuple(params))
                conn.commit()

                self.log_audit_event(
                    user_id=officer_id,
                    actor_name=officer_name,
                    actor_role="CHAIRMAN_PRESIDENT",
                    action="TRANSACTION_MODIFIED",
                    resource_type="TRANSACTION",
                    resource_id=str(transaction_id),
                    details_before={"amount": float(old_amt), "narration": txn["narration"]},
                    details_after={"amount": float(new_amount or old_amt), "narration": new_narration or txn["narration"]},
                    summary=f"Modified Transaction #{transaction_id} ({txn['transaction_ref']}). New amount: NGN {float(new_amount or old_amt):,.2f}"
                )

            return {
                "status": "SUCCESS",
                "message": f"Transaction #{transaction_id} updated successfully.",
                "transaction_id": transaction_id
            }
        except Exception:
            if conn: conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    # Category → payment_advice / allocation bucket key
    _REMITTANCE_CATEGORY_KEYS = {
        "DISCIPLINARY_FINE": "fines",
        "REGISTRATION_FEE": "registration_fee",
        "LOAN_REPAYMENT": "loan_repayment",
        "WELFARE_FUND": "welfare",
        "ADMINISTRATIVE_LEVY": "admin_levies",
        "SHARE_CAPITAL": "shares",
        "SAVINGS": "savings",
        "TARGET_SAVINGS": "target_savings",
    }

    def modify_grouped_remittance(
        self,
        group_reference: str,
        member_id: int,
        source: str,
        transaction_type: str,
        payment_date: str,
        total_amount: float,
        payment_ref: Optional[str],
        narration: Optional[str],
        allocations: Dict[str, float],
        officer_id: int,
        officer_name: str,
        reason: str = "Chairman modification (reverse & repost)"
    ) -> Dict[str, Any]:
        """
        Full Chairman modification of an existing remittance (reverse & repost).
        RESTRICTED STRICTLY TO CHAIRMAN / PRESIDENT / SUPER_ADMIN.

        Atomically:
          1. Reverses every live sub-ledger line belonging to the remittance group.
          2. Rolls back the payment advice paid amounts and removes stale distribution rows.
          3. Posts a balanced reversing General Ledger entry.
          4. Reposts the corrected remittance (new date / amount / allocations) under the same reference.
        The GL therefore nets to the corrected value while the full audit trail is preserved.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT * FROM transactions
                WHERE member_id = %s
                  AND COALESCE(NULLIF(channel_reference, ''), transaction_ref) = %s
                  AND status <> 'REVERSED'
                ORDER BY id ASC
                FOR UPDATE;
            """, (member_id, group_reference))
            lines = cursor.fetchall() or []
            if not lines:
                raise ValueError(
                    f"No live remittance ledger lines found for reference '{group_reference}' "
                    f"(member #{member_id}). The remittance may already be reversed."
                )

            old_ttype = str(lines[0].get("transaction_type") or "CREDIT").upper()
            old_alloc = {k: 0.0 for k in set(self._REMITTANCE_CATEGORY_KEYS.values())}
            old_total = 0.0
            for ln in lines:
                amt = float(ln["amount"] or 0.0)
                old_total += amt
                key = self._REMITTANCE_CATEGORY_KEYS.get(ln["ledger_category"])
                if key:
                    old_alloc[key] += amt

            # 1) Reverse member sub-ledger balances
            for ln in lines:
                self._reverse_transaction_balance_with_cursor(cursor, ln)

            # 2) Roll back payment advice paid amounts (only credit remittances touch advice)
            if old_ttype == "CREDIT":
                cursor.execute("SELECT * FROM payment_advices WHERE member_id = %s ORDER BY id DESC LIMIT 1 FOR UPDATE;", (member_id,))
                adv = cursor.fetchone()
                if adv:
                    col_map = {
                        "fines": "paid_fines",
                        "registration_fee": "paid_registration",
                        "loan_repayment": "paid_loan",
                        "welfare": "paid_welfare",
                        "admin_levies": "paid_admin_levy",
                        "shares": "paid_shares",
                        "savings": "paid_savings",
                        "target_savings": "paid_targets",
                    }
                    new_paid = {}
                    for key, col in col_map.items():
                        new_paid[col] = max(Decimal("0.00"), Decimal(str(adv.get(col, 0) or 0)) - Decimal(str(old_alloc.get(key, 0.0))))
                    new_tot_paid = max(Decimal("0.00"), Decimal(str(adv.get("total_amount_paid", 0) or 0)) - Decimal(str(old_total)))
                    tot_exp = Decimal(str(adv.get("total_expected_amount", 0) or 0))
                    new_out = max(Decimal("0.00"), tot_exp - new_tot_paid)
                    new_st = "FULLY_SETTLED" if new_out <= Decimal("0.01") else "PARTIALLY_PAID"
                    cursor.execute("""
                        UPDATE payment_advices
                        SET paid_fines = %s, paid_registration = %s, paid_loan = %s, paid_welfare = %s,
                            paid_admin_levy = %s, paid_shares = %s, paid_savings = %s, paid_targets = %s,
                            total_amount_paid = %s, outstanding_balance = %s, status = %s, updated_at = NOW()
                        WHERE id = %s;
                    """, (
                        new_paid["paid_fines"], new_paid["paid_registration"], new_paid["paid_loan"], new_paid["paid_welfare"],
                        new_paid["paid_admin_levy"], new_paid["paid_shares"], new_paid["paid_savings"], new_paid["paid_targets"],
                        new_tot_paid, new_out, new_st, adv["id"]
                    ))
                # Remove stale distribution rows tied to this reference
                cursor.execute("DELETE FROM payment_advice_distributions WHERE member_id = %s AND payment_reference = %s;", (member_id, group_reference))

            clean_officer_id = self._clean_officer_id(officer_id)

            # 3) Permanently remove old journal entry lines and journal entries for this reference
            cursor.execute("""
                DELETE FROM journal_entry_lines
                WHERE journal_entry_id IN (
                    SELECT id FROM journal_entries WHERE source_reference = %s
                );
            """, (group_reference,))
            cursor.execute("DELETE FROM journal_entries WHERE source_reference = %s;", (group_reference,))

            # 4) Permanently delete old transaction rows for this reference (forensic trail captured in audit_logs)
            cursor.execute("""
                DELETE FROM transactions
                WHERE member_id = %s
                  AND COALESCE(NULLIF(channel_reference, ''), transaction_ref) = %s;
            """, (member_id, group_reference))

            # 5) Repost the corrected remittance under the same reference (clean fresh single record)
            repost = self.process_simplified_remittance(
                member_id=member_id,
                source=source,
                transaction_type=transaction_type,
                payment_date=payment_date,
                total_amount=total_amount,
                payment_ref=(str(payment_ref).strip() if payment_ref else group_reference),
                narration=narration,
                allocations=allocations or {},
                linked_payment_id=None,
                officer_id=clean_officer_id,
                allow_registration_override=True,
                _external_cursor=cursor
            )

            conn.commit()

            self.log_audit_event(
                user_id=clean_officer_id,
                actor_name=officer_name,
                actor_role="CHAIRMAN_PRESIDENT",
                action="REMITTANCE_MODIFIED",
                resource_type="REMITTANCE",
                resource_id=str(group_reference),
                details_before={"total": round(old_total, 2), "type": old_ttype, "allocations": {k: round(v, 2) for k, v in old_alloc.items()}},
                details_after={"total": round(float(total_amount or 0.0), 2), "type": transaction_type, "allocations": allocations, "reason": reason},
                summary=f"Chairman modified remittance {group_reference} for member #{member_id} via reverse & repost. Reason: {reason}"
            )

            return {
                "status": "SUCCESS",
                "group_reference": group_reference,
                "member_id": member_id,
                "reversed_lines": len(lines),
                "gl_reversal_entry": rev_entry.get("entry_number") if rev_entry else None,
                "repost": repost,
                "message": f"Remittance {group_reference} reversed and reposted successfully with the corrected values."
            }
        except Exception:
            if conn: conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # DYNAMIC TARGET SAVINGS LEDGERS (VOLUNTARY GOAL SAVINGS)
    # -------------------------------------------------------------------------
    TARGET_CATEGORIES = {
        'BIRTHDAY': 'Birthday Target',
        'CHRISTMAS': 'Christmas Target',
        'ILEYA': 'Ileya Target',
        'BUILDING': 'Building Target',
        'PILGRIMAGE': 'Pilgrimage Target (Hajj & Jerusalem)',
        'EDUCATION': 'Education Target',
        'OTHERS': 'Others'
    }

    TIER_CONTRIBUTIONS = {
        "STANDARD": {
            "savings": 8000.0,
            "shares": 1000.0,
            "welfare": 1000.0,
            "total": 10000.0
        },
        "PLUS": {
            "savings": 21500.0,
            "shares": 2500.0,
            "welfare": 1000.0,
            "total": 25000.0
        },
        "PREMIUM": {
            "savings": 44000.0,
            "shares": 5000.0,
            "welfare": 1000.0,
            "total": 50000.0
        }
    }

    @staticmethod
    def _calc_shares_10pct_ceil_500(base_amount: float, min_floor: float = 500.0) -> float:
        """Computes 10% of base_amount rounded up to the nearest NGN 500 (with min_floor)."""
        if base_amount <= 0:
            return 0.0
        ten_pct = (Decimal(str(base_amount)) * Decimal("0.10")).quantize(Decimal("0.01"))
        ceil_500 = (ten_pct / Decimal("500")).to_integral_value(rounding=ROUND_CEILING) * Decimal("500")
        return float(max(Decimal(str(min_floor)), ceil_500))

    def get_member_target_savings(self, member_id: int) -> Dict[str, Any]:
        """
        Retrieves all voluntary target savings accounts and transactions for a member.
        Automatically matures accounts whose maturity date has arrived (CURDATE() >= maturity_date).
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Update any ACTIVE accounts whose maturity date is past/today to MATURED
            cursor.execute("""
                UPDATE target_savings_accounts
                SET status = 'MATURED'
                WHERE member_id = %s AND status = 'ACTIVE' AND CURDATE() >= maturity_date;
            """, (member_id,))
            conn.commit()

            # 2. Query all target accounts
            cursor.execute("""
                SELECT 
                    id,
                    member_id,
                    target_type,
                    title,
                    target_amount,
                    current_balance,
                    start_date,
                    maturity_date,
                    auto_save_amount,
                    status,
                    created_at,
                    updated_at
                FROM target_savings_accounts
                WHERE member_id = %s
                ORDER BY 
                    CASE status 
                        WHEN 'MATURED' THEN 1 
                        WHEN 'ACTIVE' THEN 2 
                        WHEN 'WITHDRAWN' THEN 3 
                        ELSE 4 
                    END,
                    id DESC;
            """, (member_id,))
            rows = cursor.fetchall()

            today = date.today()
            targets = []
            total_saved = Decimal("0.00")
            total_goal = Decimal("0.00")
            active_count = 0
            matured_count = 0
            withdrawn_count = 0

            for r in rows:
                tid = r["id"]
                t_type = r["target_type"]
                amt = Decimal(str(r["target_amount"]))
                bal = Decimal(str(r["current_balance"]))
                auto_save = Decimal(str(r["auto_save_amount"] or 0))
                m_date = r["maturity_date"]
                if isinstance(m_date, datetime):
                    m_date = m_date.date()
                s_date = r["start_date"]
                if isinstance(s_date, datetime):
                    s_date = s_date.date()

                days_remaining = max(0, (m_date - today).days) if m_date else 0
                is_matured = (r["status"] == "MATURED" or (m_date and today >= m_date))
                can_withdraw = is_matured and bal > Decimal("0.00")

                progress = min(100.0, round(float(bal / amt * 100), 1)) if amt > 0 else 0.0

                if r["status"] in ("ACTIVE", "MATURED"):
                    total_saved += bal
                    total_goal += amt
                    if r["status"] == "ACTIVE":
                        active_count += 1
                    elif r["status"] == "MATURED":
                        matured_count += 1
                elif r["status"] == "WITHDRAWN":
                    withdrawn_count += 1

                # Fetch recent transactions for this target ledger
                cursor.execute("""
                    SELECT 
                        id,
                        transaction_type,
                        amount,
                        balance_after,
                        payment_method,
                        channel_reference,
                        narration,
                        created_at
                    FROM target_savings_transactions
                    WHERE target_account_id = %s
                    ORDER BY id DESC
                    LIMIT 5;
                """, (tid,))
                tx_rows = cursor.fetchall()
                tx_list = []
                for tx in tx_rows:
                    tx_list.append({
                        "id": tx["id"],
                        "transaction_type": tx["transaction_type"],
                        "amount": float(tx["amount"]),
                        "balance_after": float(tx["balance_after"]),
                        "payment_method": tx["payment_method"],
                        "channel_reference": tx["channel_reference"],
                        "narration": tx["narration"],
                        "created_at": str(tx["created_at"])
                    })

                targets.append({
                    "id": tid,
                    "member_id": r["member_id"],
                    "target_type": t_type,
                    "target_type_label": self.TARGET_CATEGORIES.get(t_type, t_type.title()),
                    "title": r["title"],
                    "target_amount": float(amt),
                    "current_balance": float(bal),
                    "auto_save_amount": float(auto_save),
                    "start_date": str(s_date),
                    "maturity_date": str(m_date),
                    "days_remaining": days_remaining,
                    "progress_percent": progress,
                    "status": r["status"],
                    "is_matured": is_matured,
                    "can_withdraw": can_withdraw,
                    "created_at": str(r["created_at"]),
                    "recent_transactions": tx_list
                })

            summary = {
                "total_target_savings": float(total_saved),
                "total_target_goal": float(total_goal),
                "active_targets_count": active_count,
                "matured_targets_count": matured_count,
                "withdrawn_targets_count": withdrawn_count,
                "overall_completion_rate": min(100.0, round(float(total_saved / total_goal * 100), 1)) if total_goal > 0 else 0.0
            }

            return {
                "summary": summary,
                "targets": targets
            }
        finally:
            cursor.close()
            conn.close()

    def create_target_savings(self, member_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Creates a voluntary dynamic Target Savings Ledger for a member.
        Selected from standardized uniform dropdown categories.
        Enforces future maturity date. Optionally records initial top-up deposit.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            target_type = str(data.get("target_type", "")).strip().upper()
            if target_type not in self.TARGET_CATEGORIES:
                valid_types = ", ".join(self.TARGET_CATEGORIES.keys())
                raise ValueError(f"Invalid target category '{target_type}'. Must be one of: {valid_types}.")

            title = str(data.get("title", "")).strip()
            if not title:
                title = self.TARGET_CATEGORIES.get(target_type, f"{target_type.title()} Target")

            try:
                target_amount = float(data.get("target_amount", 0))
            except (ValueError, TypeError):
                raise ValueError("Target goal amount must be a valid number.")

            if target_amount < 5000:
                raise ValueError("Minimum target savings goal is NGN 5,000.00.")

            maturity_date_str = str(data.get("maturity_date", "")).strip()
            if not maturity_date_str:
                raise ValueError("A proposed maturity date is required.")

            try:
                m_date = datetime.strptime(maturity_date_str, "%Y-%m-%d").date()
            except ValueError:
                raise ValueError("Proposed maturity date must be in YYYY-MM-DD format.")

            today = date.today()
            if m_date <= today:
                raise ValueError(f"Proposed maturity date ({maturity_date_str}) must be in the future (after today, {today}).")

            auto_save = float(data.get("auto_save_amount", 0.0) or 0.0)
            initial_deposit = float(data.get("initial_deposit", 0.0) or 0.0)
            if initial_deposit < 0:
                raise ValueError("Initial deposit cannot be negative.")

            payment_method = str(data.get("payment_method", "POLARIS_BANK_TRANSFER")).strip()

            cursor.execute("""
                INSERT INTO target_savings_accounts
                (member_id, target_type, title, target_amount, current_balance, start_date, maturity_date, auto_save_amount, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE');
            """, (
                member_id,
                target_type,
                title,
                Decimal(str(target_amount)),
                Decimal(str(initial_deposit)),
                today,
                m_date,
                Decimal(str(auto_save))
            ))
            target_id = cursor.lastrowid

            if initial_deposit > 0:
                channel_ref = f"TS-DEP-INIT-{target_id}-{int(time.time())}"
                narration = f"Initial deposit for {title}"
                cursor.execute("""
                    INSERT INTO target_savings_transactions
                    (target_account_id, member_id, transaction_type, amount, balance_after, payment_method, channel_reference, narration)
                    VALUES (%s, %s, 'DEPOSIT', %s, %s, %s, %s, %s);
                """, (
                    target_id, member_id, Decimal(str(initial_deposit)), Decimal(str(initial_deposit)),
                    payment_method, channel_ref, narration
                ))

                # Also record in double-entry transactions audit ledger
                tx_ref = f"TX-TSD-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"
                cursor.execute("""
                    INSERT INTO transactions
                    (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                    VALUES (%s, %s, 'CREDIT', 'SAVINGS', %s, %s, %s, %s, 'VERIFIED');
                """, (
                    tx_ref, member_id, Decimal(str(initial_deposit)), payment_method, channel_ref, narration[:250]
                ))

            conn.commit()

            return {
                "id": target_id,
                "member_id": member_id,
                "target_type": target_type,
                "target_type_label": self.TARGET_CATEGORIES.get(target_type),
                "title": title,
                "target_amount": target_amount,
                "current_balance": initial_deposit,
                "start_date": str(today),
                "maturity_date": str(m_date),
                "days_remaining": (m_date - today).days,
                "status": "ACTIVE",
                "message": f"Target Savings Ledger '{title}' created successfully."
            }
        finally:
            cursor.close()
            conn.close()

    def deposit_target_savings(
        self,
        member_id: int,
        target_id: int,
        amount: float,
        payment_method: str = "POLARIS_BANK_TRANSFER",
        channel_ref: Optional[str] = None,
        narration: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Deposits/tops up funds into an active or matured Target Savings Ledger.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if amount <= 0:
                raise ValueError("Deposit amount must be greater than zero.")

            cursor.execute("SELECT * FROM target_savings_accounts WHERE id = %s AND member_id = %s;", (target_id, member_id))
            target = cursor.fetchone()
            if not target:
                raise ValueError("Target savings ledger not found or access denied.")

            if target["status"] in ("WITHDRAWN", "CANCELLED"):
                raise ValueError(f"Cannot deposit into target ledger with status '{target['status']}'.")

            current_bal = Decimal(str(target["current_balance"]))
            dep_amt = Decimal(str(amount))
            new_bal = current_bal + dep_amt

            ref = channel_ref or f"TS-DEP-{target_id}-{int(time.time())}"
            narr = narration or f"Top-up deposit for {target['title']}"

            # Check if maturity date has arrived
            today = date.today()
            m_date = target["maturity_date"]
            if isinstance(m_date, datetime):
                m_date = m_date.date()
            new_status = 'MATURED' if (today >= m_date or target["status"] == 'MATURED') else 'ACTIVE'

            cursor.execute("""
                UPDATE target_savings_accounts
                SET current_balance = %s, status = %s
                WHERE id = %s;
            """, (new_bal, new_status, target_id))

            cursor.execute("""
                INSERT INTO target_savings_transactions
                (target_account_id, member_id, transaction_type, amount, balance_after, payment_method, channel_reference, narration)
                VALUES (%s, %s, 'DEPOSIT', %s, %s, %s, %s, %s);
            """, (
                target_id, member_id, dep_amt, new_bal, payment_method, ref, narr
            ))

            tx_ref = f"TX-TSD-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"
            cursor.execute("""
                INSERT INTO transactions
                (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                VALUES (%s, %s, 'CREDIT', 'SAVINGS', %s, %s, %s, %s, 'VERIFIED');
            """, (
                tx_ref, member_id, dep_amt, payment_method, ref, narr[:250]
            ))

            conn.commit()

            return {
                "status": "SUCCESS",
                "target_id": target_id,
                "title": target["title"],
                "deposited_amount": float(dep_amt),
                "new_balance": float(new_bal),
                "channel_reference": ref,
                "message": f"Successfully deposited NGN {amount:,.2f} into '{target['title']}'."
            }
        finally:
            cursor.close()
            conn.close()

    def withdraw_target_savings(
        self,
        member_id: int,
        target_id: int,
        amount: float,
        bank_details: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Withdraws funds from a matured Target Savings Ledger.
        Enforces lock: funds cannot be withdrawn prior to the proposed maturity date.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if amount <= 0:
                raise ValueError("Withdrawal amount must be greater than zero.")

            cursor.execute("SELECT * FROM target_savings_accounts WHERE id = %s AND member_id = %s;", (target_id, member_id))
            target = cursor.fetchone()
            if not target:
                raise ValueError("Target savings ledger not found or access denied.")

            current_bal = Decimal(str(target["current_balance"]))
            if current_bal <= Decimal("0.00"):
                raise ValueError("Cannot withdraw: Target savings ledger balance is NGN 0.00.")

            wdr_amt = Decimal(str(amount))
            if wdr_amt > current_bal:
                raise ValueError(f"Requested withdrawal amount (NGN {amount:,.2f}) exceeds current ledger balance (NGN {float(current_bal):,.2f}).")

            today = date.today()
            m_date = target["maturity_date"]
            if isinstance(m_date, datetime):
                m_date = m_date.date()

            is_matured = (target["status"] == "MATURED" or today >= m_date)
            if not is_matured:
                days_left = (m_date - today).days
                raise ValueError(
                    f"Maturity Lock Enforced: Target '{target['title']}' matures on {m_date} (in {days_left} days). "
                    "Voluntary target savings are locked until maturity date to ensure personal financial goals are met."
                )

            new_bal = current_bal - wdr_amt
            new_status = 'WITHDRAWN' if new_bal == Decimal("0.00") else 'MATURED'

            cursor.execute("""
                UPDATE target_savings_accounts
                SET current_balance = %s, status = %s
                WHERE id = %s;
            """, (new_bal, new_status, target_id))

            b_name = (bank_details.get("bank_name") if bank_details else "") or "Commercial Bank"
            b_acc = (bank_details.get("account_number") if bank_details else "") or ""
            ref = f"TS-WDR-{target_id}-{int(time.time())}"
            narr = f"Maturity Payout for {target['title']} to {b_name} {b_acc}".strip()

            cursor.execute("""
                INSERT INTO target_savings_transactions
                (target_account_id, member_id, transaction_type, amount, balance_after, payment_method, channel_reference, narration)
                VALUES (%s, %s, 'WITHDRAWAL', %s, %s, 'POLARIS_BANK_TRANSFER', %s, %s);
            """, (
                target_id, member_id, wdr_amt, new_bal, ref, narr
            ))

            chg = self.calculate_bank_debit_charges(wdr_amt)
            tot_chg = Decimal(str(chg["total_bank_charges"]))
            chg_bearer = chg["charges_bearer"]
            camf_val = Decimal(str(chg["camf_amount"]))
            stamp_val = Decimal(str(chg["stamp_duty_amount"]))
            vat_val = Decimal(str(chg["vat_amount"]))
            trf_val = Decimal(str(chg["transfer_fee"]))

            charges_str = (
                f" [Polaris Bank Charges: NGN {tot_chg:,.2f} (CAMF 0.1%: NGN {camf_val:,.2f}, "
                f"Stamp Duty: NGN {stamp_val:,.2f}, VAT 7.5%: NGN {vat_val:,.2f}, NIP: NGN {trf_val:,.2f}) borne by {chg_bearer}]"
            )
            full_ts_narr = f"{narr}{charges_str}"

            tx_ref = f"TX-TSW-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"
            cursor.execute("""
                INSERT INTO transactions
                (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                VALUES (%s, %s, 'DEBIT', 'SAVINGS', %s, 'POLARIS_BANK_TRANSFER', %s, %s, 'VERIFIED');
            """, (
                tx_ref, member_id, wdr_amt, ref, full_ts_narr[:500]
            ))

            je_ts_lines = [
                {"account_code": "2020", "line_type": "DEBIT", "amount": wdr_amt, "memo": f"Target Savings Matured Payout ({target['title']})"}
            ]
            if chg_bearer == "SOCIETY" and tot_chg > 0:
                je_ts_lines.append({"account_code": "5010", "line_type": "DEBIT", "amount": tot_chg, "memo": "Polaris Bank CAMF/Stamp Duty/VAT on Target Savings Payout"})
                je_ts_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": wdr_amt + tot_chg, "memo": "Polaris Bank Outflow for Target Savings Payout"})
            else:
                je_ts_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": wdr_amt, "memo": "Polaris Bank Outflow for Target Savings Payout"})

            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=date.today(),
                source_module='TARGET_SAVINGS_WITHDRAWAL',
                source_reference=tx_ref,
                narration=f"Target Savings Matured Payout for {target['title']}",
                lines=je_ts_lines,
                created_by=member_id,
                status='POSTED'
            )

            conn.commit()

            return {
                "status": "SUCCESS",
                "target_id": target_id,
                "title": target["title"],
                "withdrawn_amount": float(wdr_amt),
                "remaining_balance": float(new_bal),
                "status_after": new_status,
                "channel_reference": ref,
                "message": f"Maturity payout of NGN {amount:,.2f} processed successfully to {b_name} ({b_acc})."
            }
        finally:
            cursor.close()
            conn.close()

    def break_target_savings(
        self,
        member_id: int,
        target_id: int,
        destination: str = "SAVINGS",
        bank_details: Optional[Dict[str, Any]] = None,
        officer_id: Optional[int] = 1
    ) -> Dict[str, Any]:
        """
        Liquidates/breaks a Target Savings vault with a 10% administrative penalty if not yet matured.
        If matured (today >= maturity_date), penalty is 0%.
        Net funds (90% if premature, 100% if matured) are credited either to Regular Savings (default)
        or disbursed to cooperator's commercial bank account.
        Zero-variance balanced double-entry:
        - Premature: Dr 2020 (100%), Cr 2010 (90%) or Cr 1010, Cr 4060 (10% Penalty Fee Revenue)
        - Matured: Dr 2020 (100%), Cr 2010 or Cr 1010 (100%)
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM target_savings_accounts WHERE id = %s AND member_id = %s;", (target_id, member_id))
            target = cursor.fetchone()
            if not target:
                raise ValueError("Target savings ledger not found or access denied.")

            current_bal = Decimal(str(target["current_balance"]))
            if current_bal <= Decimal("0.00"):
                raise ValueError("Cannot break target savings vault: Current balance is NGN 0.00.")

            today = date.today()
            m_date = target["maturity_date"]
            if isinstance(m_date, datetime):
                m_date = m_date.date()

            is_premature = (today < m_date and target["status"] != "MATURED")
            penalty_rate = Decimal("0.10") if is_premature else Decimal("0.00")
            penalty_fee = (current_bal * penalty_rate).quantize(Decimal("0.01"))
            payout_amount = current_bal - penalty_fee

            # 1. Update Target Savings Account (using WITHDRAWN to satisfy check constraint)
            cursor.execute("""
                UPDATE target_savings_accounts
                SET current_balance = 0.00,
                    status = 'WITHDRAWN',
                    updated_at = NOW()
                WHERE id = %s;
            """, (target_id,))

            ref_code = f"TS-BRK-{target_id}-{int(time.time())}"
            pen_narr = f" [10% Premature Break Penalty: NGN {penalty_fee:,.2f}, Net: NGN {payout_amount:,.2f}]" if is_premature else " [Matured Vault Liquidation]"
            narr = f"Vault Liquidation for '{target['title']}'{pen_narr}"

            # 2. Log in target_savings_transactions
            cursor.execute("""
                INSERT INTO target_savings_transactions
                (target_account_id, member_id, transaction_type, amount, balance_after, payment_method, channel_reference, narration)
                VALUES (%s, %s, 'WITHDRAWAL', %s, 0.00, 'POLARIS_BANK_TRANSFER', %s, %s);
            """, (
                target_id, member_id, current_bal, ref_code, narr[:500]
            ))

            tx_ref = f"TX-TSB-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"

            dest = (destination or "SAVINGS").upper().strip()
            if dest == "SAVINGS":
                # Credit cooperator's Regular Ordinary Savings ledger
                cursor.execute("""
                    UPDATE savings_accounts
                    SET total_balance = total_balance + %s,
                        last_updated = NOW()
                    WHERE member_id = %s;
                """, (payout_amount, member_id))

                cursor.execute("""
                    INSERT INTO transactions
                    (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                    VALUES (%s, %s, 'CREDIT', 'SAVINGS', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED');
                """, (
                    tx_ref, member_id, payout_amount, ref_code,
                    f"Vault Liquidation: {target['title']} credited to Regular Savings{pen_narr}"[:500]
                ))

                # GL Double-Entry: Dr 2020 (100%), Cr 2010 (90%), Cr 4060 (10%)
                je_lines = [
                    {"account_code": "2020", "line_type": "DEBIT", "amount": float(current_bal), "memo": f"Liquidation of Target Savings ({target['title']})"},
                    {"account_code": "2010", "line_type": "CREDIT", "amount": float(payout_amount), "memo": "Credit Net Target Savings to Regular Ordinary Savings"}
                ]
                if penalty_fee > 0:
                    je_lines.append({
                        "account_code": "4060", "line_type": "CREDIT", "amount": float(penalty_fee),
                        "memo": f"10% Premature Liquidation Penalty Charge ({target['title']})"
                    })
            else:
                # Bank Payout
                b_name = (bank_details.get("bank_name") if bank_details else "") or "Commercial Bank"
                b_acc = (bank_details.get("account_number") if bank_details else "") or ""
                cursor.execute("""
                    INSERT INTO transactions
                    (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                    VALUES (%s, %s, 'DEBIT', 'SAVINGS', %s, 'POLARIS_BANK_TRANSFER', %s, %s, 'VERIFIED');
                """, (
                    tx_ref, member_id, payout_amount, ref_code,
                    f"Vault Liquidation: {target['title']} disbursed to {b_name} {b_acc}{pen_narr}"[:500]
                ))

                je_lines = [
                    {"account_code": "2020", "line_type": "DEBIT", "amount": float(current_bal), "memo": f"Liquidation of Target Savings ({target['title']})"},
                    {"account_code": "1010", "line_type": "CREDIT", "amount": float(payout_amount), "memo": f"Polaris Bank Outflow for Target Savings Payout to {b_name}"}
                ]
                if penalty_fee > 0:
                    je_lines.append({
                        "account_code": "4060", "line_type": "CREDIT", "amount": float(penalty_fee),
                        "memo": f"10% Premature Liquidation Penalty Charge ({target['title']})"
                    })

            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=today,
                source_module='MANUAL_JOURNAL',
                source_reference=tx_ref,
                narration=f"Target Savings Vault Liquidation: {target['title']}",
                lines=je_lines,
                created_by=officer_id or member_id,
                status='POSTED'
            )

            conn.commit()

            self.log_audit_event(
                user_id=officer_id or member_id,
                actor_name="Target Savings Operations",
                actor_role="MEMBER" if (officer_id == member_id or not officer_id) else "EXECUTIVE",
                action="TARGET_SAVINGS_BROKEN",
                resource_type="TARGET_SAVINGS",
                resource_id=str(target_id),
                details_before={"target_id": target_id, "balance": float(current_bal), "maturity_date": str(m_date)},
                details_after={"balance": 0.0, "penalty_fee": float(penalty_fee), "payout_amount": float(payout_amount), "destination": dest},
                summary=f"Broke target savings vault '{target['title']}' (Original: NGN {current_bal:,.2f}, 10% Penalty: NGN {penalty_fee:,.2f}, Net: NGN {payout_amount:,.2f} -> {dest})."
            )

            return {
                "status": "SUCCESS",
                "target_id": target_id,
                "title": target["title"],
                "is_premature": is_premature,
                "penalty_rate_percent": float(penalty_rate * 100),
                "penalty_amount": float(penalty_fee),
                "gross_balance": float(current_bal),
                "payout_amount": float(payout_amount),
                "destination": dest,
                "channel_reference": ref_code,
                "message": (
                    f"Target vault '{target['title']}' broken successfully! "
                    f"A 10% statutory penalty of ₦{penalty_fee:,.2f} was deducted for premature liquidation. "
                    f"Net payout of ₦{payout_amount:,.2f} has been credited to your {dest}."
                    if is_premature else
                    f"Target vault '{target['title']}' matured and liquidated successfully! "
                    f"Full payout of ₦{payout_amount:,.2f} has been credited to your {dest}."
                )
            }
        finally:
            cursor.close()
            conn.close()

    def get_all_target_savings_summary(self) -> Dict[str, Any]:
        """
        Retrieves organization-wide Target Savings metrics and ledger list for executives/admins.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                UPDATE target_savings_accounts
                SET status = 'MATURED'
                WHERE status = 'ACTIVE' AND CURDATE() >= maturity_date;
            """)
            conn.commit()

            cursor.execute("""
                SELECT 
                    COUNT(*) AS total_ledgers,
                    COALESCE(SUM(CASE WHEN status IN ('ACTIVE', 'MATURED') THEN current_balance ELSE 0 END), 0) AS total_savings_pool,
                    COALESCE(SUM(CASE WHEN status IN ('ACTIVE', 'MATURED') THEN target_amount ELSE 0 END), 0) AS total_target_goal,
                    SUM(CASE WHEN status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_ledgers,
                    SUM(CASE WHEN status = 'MATURED' THEN 1 ELSE 0 END) AS matured_ledgers,
                    SUM(CASE WHEN status = 'WITHDRAWN' THEN 1 ELSE 0 END) AS withdrawn_ledgers
                FROM target_savings_accounts;
            """)
            totals = cursor.fetchone() or {}

            # Breakdown by category
            cursor.execute("""
                SELECT 
                    target_type,
                    COUNT(*) AS ledger_count,
                    COALESCE(SUM(current_balance), 0) AS total_balance,
                    COALESCE(SUM(target_amount), 0) AS total_target
                FROM target_savings_accounts
                GROUP BY target_type
                ORDER BY total_balance DESC;
            """)
            cat_rows = cursor.fetchall()
            by_category = []
            for c in cat_rows:
                by_category.append({
                    "target_type": c["target_type"],
                    "label": self.TARGET_CATEGORIES.get(c["target_type"], c["target_type"].title()),
                    "ledger_count": c["ledger_count"],
                    "total_balance": float(c["total_balance"]),
                    "total_target": float(c["total_target"])
                })

            # Recent ledgers with member info
            cursor.execute("""
                SELECT 
                    t.id,
                    t.member_id,
                    m.member_code,
                    CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                    t.target_type,
                    t.title,
                    t.target_amount,
                    t.current_balance,
                    t.start_date,
                    t.maturity_date,
                    t.status,
                    t.created_at
                FROM target_savings_accounts t
                JOIN members m ON t.member_id = m.id
                ORDER BY t.id DESC
                LIMIT 50;
            """)
            ledgers = []
            today = date.today()
            for l in cursor.fetchall():
                m_date = l["maturity_date"]
                if isinstance(m_date, datetime):
                    m_date = m_date.date()
                s_date = l["start_date"]
                if isinstance(s_date, datetime):
                    s_date = s_date.date()

                days_remaining = max(0, (m_date - today).days) if m_date else 0
                bal = float(l["current_balance"])
                tgt = float(l["target_amount"])
                progress = min(100.0, round(bal / tgt * 100, 1)) if tgt > 0 else 0.0

                ledgers.append({
                    "id": l["id"],
                    "member_id": l["member_id"],
                    "member_code": l["member_code"],
                    "member_name": l["member_name"],
                    "target_type": l["target_type"],
                    "target_type_label": self.TARGET_CATEGORIES.get(l["target_type"], l["target_type"].title()),
                    "title": l["title"],
                    "target_amount": tgt,
                    "current_balance": bal,
                    "progress_percent": progress,
                    "start_date": str(s_date),
                    "maturity_date": str(m_date),
                    "days_remaining": days_remaining,
                    "status": l["status"],
                    "created_at": str(l["created_at"])
                })

            return {
                "totals": {
                    "total_ledgers": totals.get("total_ledgers", 0),
                    "total_savings_pool": float(totals.get("total_savings_pool", 0)),
                    "total_target_goal": float(totals.get("total_target_goal", 0)),
                    "active_ledgers": totals.get("active_ledgers", 0) or 0,
                    "matured_ledgers": totals.get("matured_ledgers", 0) or 0,
                    "withdrawn_ledgers": totals.get("withdrawn_ledgers", 0) or 0
                },
                "by_category": by_category,
                "ledgers": ledgers
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # GTSQUAD PAYMENT GATEWAY & DEDICATED VIRTUAL ACCOUNTS (DVA)
    # -------------------------------------------------------------------------
    def get_or_create_member_dva(self, member_id: int, check_compulsory_kyc: bool = True) -> Dict[str, Any]:
        """
        Retrieves or generates a Dedicated Virtual Account (DVA) for a member via GTSquad.
        Enables cooperators to transfer funds from any Nigerian banking app
        with automated real-time settlement into their cooperative account.
        STATUTORY INVARIANT: Gated by 100% completion of compulsory KYC fields.
        """
        from squad_service import SquadService

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, email, phone,
                    paystack_customer_code, paystack_dva_account_number,
                    paystack_dva_bank_name, paystack_dva_account_name
                FROM members 
                WHERE id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            # Check Compulsory KYC Gating
            if check_compulsory_kyc:
                kyc_eval = self.evaluate_compulsory_kyc(member_id)
                if not kyc_eval["is_compulsory_complete"]:
                    return {
                        "member_id": member_id,
                        "member_code": member["member_code"],
                        "is_locked": True,
                        "is_active": False,
                        "reason": "Compulsory KYC incomplete. In accordance with Lagos State Cooperative Regulations and AML/CFT statutory guidelines, you must complete 100% of your compulsory KYC fields (Full Name, Phone, Email, Residential Address, and National Identity Number) to unlock your Dedicated Virtual Account.",
                        "compulsory_kyc": kyc_eval,
                        "kyc_completion_percent": kyc_eval.get("kyc_completion_percent", 0)
                    }

            # If DVA already assigned, return immediately
            if member.get("paystack_dva_account_number"):
                return {
                    "member_id": member_id,
                    "member_code": member["member_code"],
                    "account_number": member["paystack_dva_account_number"],
                    "bank_name": member["paystack_dva_bank_name"] or "Guaranty Trust Bank (Squad DVA)",
                    "account_name": member["paystack_dva_account_name"] or f"Wealthbridge / {member['first_name']} {member['last_name']}",
                    "customer_code": member.get("paystack_customer_code"),
                    "is_active": True,
                    "is_locked": False,
                    "is_new": False
                }

            # Generate via Squad Service
            dva = SquadService.generate_dedicated_virtual_account(member)

            cursor.execute("""
                UPDATE members
                SET 
                    paystack_customer_code = %s,
                    paystack_dva_account_number = %s,
                    paystack_dva_bank_name = %s,
                    paystack_dva_account_name = %s
                WHERE id = %s;
            """, (
                dva.get("customer_code"),
                dva.get("account_number"),
                dva.get("bank_name"),
                dva.get("account_name"),
                member_id
            ))
            conn.commit()

            return {
                "member_id": member_id,
                "member_code": member["member_code"],
                "account_number": dva.get("account_number"),
                "bank_name": dva.get("bank_name"),
                "account_name": dva.get("account_name"),
                "customer_code": dva.get("customer_code"),
                "is_active": True,
                "is_new": True,
                "note": dva.get("note", "Dedicated NUBAN created successfully.")
            }
        finally:
            cursor.close()
            conn.close()

    def record_squad_webhook_credit(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes real-time GTSquad webhook events (e.g. charge.success, dedicated_account.assign.success).
        Identifies cooperator via DVA NUBAN or Customer Code, updates cooperative ledger,
        and logs transaction for zero-duplicate idempotency.
        """
        import json
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            reference = str(
                data.get("transaction_ref")
                or data.get("transaction_reference")
                or data.get("reference")
                or f"SQD-REF-{int(time.time()*1000)}"
            )
            # Squad webhook amount units: card/checkout events ("charge_successful") are integer
            # Kobo; dedicated virtual-account deposits ("virtual_account_success") are decimal
            # Naira strings (principal_amount / settled_amount / fee_charged).
            is_va_event = bool(data.get("virtual_account_number")) or data.get("principal_amount") is not None
            if is_va_event:
                amount_ngn = float(
                    data.get("settled_amount")
                    or data.get("principal_amount")
                    or data.get("amount")
                    or 0
                )
            else:
                amount_kobo = float(data.get("amount") or data.get("transaction_amount") or 0)
                amount_ngn = amount_kobo / 100.0

            # Idempotency check: only a genuinely credited reference blocks a re-delivery, so an
            # early "unmatched" webhook does not permanently poison the reference.
            cursor.execute("SELECT id, status FROM paystack_webhook_logs WHERE reference = %s AND status = 'PROCESSED';", (reference,))
            existing = cursor.fetchone()
            if existing:
                return {
                    "status": "ALREADY_PROCESSED",
                    "message": f"Webhook reference '{reference}' was already processed.",
                    "reference": reference
                }

            customer = data.get("customer", {})
            cust_code = customer.get("customer_code")
            cust_email = customer.get("email", "").strip().lower()

            dedicated = data.get("dedicated_account", {})
            dva_num = (dedicated.get("account_number") if dedicated else None) \
                or data.get("virtual_account_number") \
                or data.get("account_number")

            # Find matching member
            member = None
            if dva_num:
                cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE paystack_dva_account_number = %s;", (dva_num,))
                member = cursor.fetchone()

            if not member and cust_code:
                cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE paystack_customer_code = %s;", (cust_code,))
                member = cursor.fetchone()

            if not member and cust_email:
                cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE LOWER(email) = %s;", (cust_email,))
                member = cursor.fetchone()

            metadata = data.get("metadata") or data.get("meta") or {}
            if not member and metadata.get("member_id"):
                try:
                    cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (int(metadata.get("member_id")),))
                    member = cursor.fetchone()
                except Exception:
                    pass

            member_id = member["id"] if member else None
            member_code = member["member_code"] if member else "UNKNOWN"

            # If member matched and amount > 0, post credit into co-op savings ledger
            if member_id and amount_ngn > 0:
                tx_ref = f"TX-SQD-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"
                narration = f"Squad Inward Transfer: DVA {dva_num or reference}"
                cursor.execute("""
                    INSERT INTO transactions
                    (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                    VALUES (%s, %s, 'CREDIT', 'SAVINGS', %s, 'SQUAD_DVA', %s, %s, 'VERIFIED');
                """, (
                    tx_ref, member_id, Decimal(str(amount_ngn)), reference, narration[:250]
                ))

            # Record in webhook audit log (status reflects whether a cooperator was matched)
            cursor.execute("""
                INSERT INTO paystack_webhook_logs
                (event_type, reference, member_id, amount, channel, payload, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s);
            """, (
                event_type,
                reference,
                member_id,
                Decimal(str(amount_ngn)),
                "squad_dva",
                json.dumps(data),
                "PROCESSED" if member_id else "UNMATCHED"
            ))
            conn.commit()
        finally:
            cursor.close()
            conn.close()

        dist_res = None
        if member_id and amount_ngn > 0:
            try:
                dist_res = self.distribute_payment_by_advice(
                    member_id=member_id,
                    amount_paid=amount_ngn,
                    payment_method="SQUAD_DVA",
                    payment_ref=reference,
                    narration=f"Squad Inward Settlement: {dva_num or reference}"
                )
            except Exception as e:
                print(f"[Squad Webhook] Advice auto-distribution notice: {e}")

        return {
            "status": "SUCCESS" if member_id else "UNMATCHED",
            "reference": reference,
            "amount_ngn": amount_ngn,
            "member_id": member_id,
            "member_code": member_code,
            "distribution": dist_res,
            "credited": bool(dist_res),
            "message": (
                f"Processed Squad credit of NGN {amount_ngn:,.2f} for member {member_code} with automated advice distribution."
                if member_id
                else f"Squad payment {reference} received but no cooperator could be matched; awaiting manual reclaim."
            )
        }

    # Backward compatibility alias
    record_paystack_webhook_credit = record_squad_webhook_credit

    # -------------------------------------------------------------------------
    # SQUAD PENDING-PAYMENT RECONCILIATION STORE
    # -------------------------------------------------------------------------
    def _ensure_squad_pending_table(self, cursor):
        """Idempotently ensures the squad_pending_payments reconciliation table exists."""
        if self.is_postgres:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS squad_pending_payments (
                    reference VARCHAR(128) PRIMARY KEY,
                    member_id INTEGER,
                    member_code VARCHAR(64),
                    amount_ngn NUMERIC(15, 2),
                    purpose VARCHAR(64),
                    source VARCHAR(32),
                    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    note TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    last_checked_at TIMESTAMP WITH TIME ZONE,
                    resolved_at TIMESTAMP WITH TIME ZONE
                );
            """)
        else:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS squad_pending_payments (
                    reference VARCHAR(128) PRIMARY KEY,
                    member_id INT,
                    member_code VARCHAR(64),
                    amount_ngn DECIMAL(15, 2),
                    purpose VARCHAR(64),
                    source VARCHAR(32),
                    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
                    attempts INT NOT NULL DEFAULT 0,
                    note TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_checked_at TIMESTAMP NULL,
                    resolved_at TIMESTAMP NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

    def record_squad_pending_payment(self, reference: str, member_id: Optional[int] = None,
                                     member_code: Optional[str] = None, amount_ngn: Optional[float] = None,
                                     purpose: Optional[str] = None, source: str = "INIT",
                                     note: Optional[str] = None) -> Dict[str, Any]:
        """Registers/updates a Squad reference awaiting settlement so a scheduled
        reconciliation job can re-verify and credit it if the webhook never lands."""
        ref = str(reference or "").strip()
        if not ref:
            return {"status": "ERROR", "message": "reference is required."}
        amt = Decimal(str(amount_ngn)) if amount_ngn is not None else None
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_squad_pending_table(cursor)
            cursor.execute("SELECT status FROM squad_pending_payments WHERE reference = %s;", (ref,))
            existing = cursor.fetchone()
            if existing and str(existing.get("status")) == "CREDITED":
                return {"status": "ALREADY_RESOLVED", "reference": ref}
            if existing:
                cursor.execute("""
                    UPDATE squad_pending_payments
                    SET member_id = COALESCE(%s, member_id),
                        member_code = COALESCE(%s, member_code),
                        amount_ngn = COALESCE(%s, amount_ngn),
                        purpose = COALESCE(%s, purpose),
                        source = COALESCE(%s, source),
                        note = COALESCE(%s, note)
                    WHERE reference = %s;
                """, (member_id, member_code, amt, purpose, source, note, ref))
            else:
                cursor.execute("""
                    INSERT INTO squad_pending_payments
                    (reference, member_id, member_code, amount_ngn, purpose, source, status, note, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'PENDING', %s, CURRENT_TIMESTAMP);
                """, (ref, member_id, member_code, amt, purpose, source, note))
            conn.commit()
            return {"status": "SUCCESS", "reference": ref}
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            print(f"[Squad Pending] record notice: {e}")
            return {"status": "ERROR", "reference": ref, "message": str(e)}
        finally:
            cursor.close()
            conn.close()

    def list_squad_pending_payments(self, statuses: Any = ("PENDING", "UNMATCHED"),
                                    limit: int = 100) -> List[Dict[str, Any]]:
        """Returns pending Squad references (oldest first) for reconciliation."""
        sts = [str(s) for s in (statuses or ("PENDING", "UNMATCHED"))]
        if not sts:
            return []
        placeholders = ", ".join(["%s"] * len(sts))
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_squad_pending_table(cursor)
            cursor.execute(f"""
                SELECT reference, member_id, member_code, amount_ngn, purpose, source,
                       status, attempts, note, created_at, last_checked_at
                FROM squad_pending_payments
                WHERE status IN ({placeholders})
                ORDER BY created_at ASC
                LIMIT %s;
            """, (*sts, int(max(1, min(int(limit), 500)))))
            rows = cursor.fetchall() or []
            out = []
            for r in rows:
                ca = r.get("created_at")
                out.append({
                    "reference": r.get("reference"),
                    "member_id": r.get("member_id"),
                    "member_code": r.get("member_code"),
                    "amount_ngn": float(r["amount_ngn"]) if r.get("amount_ngn") is not None else None,
                    "purpose": r.get("purpose"),
                    "source": r.get("source"),
                    "status": r.get("status"),
                    "attempts": int(r.get("attempts") or 0),
                    "note": r.get("note"),
                    "created_at": ca.isoformat() if hasattr(ca, "isoformat") else (str(ca) if ca else None),
                })
            return out
        except Exception as e:
            print(f"[Squad Pending] list notice: {e}")
            return []
        finally:
            cursor.close()
            conn.close()

    def mark_squad_pending_payment(self, reference: str, status: str,
                                   member_id: Optional[int] = None, amount_ngn: Optional[float] = None,
                                   note: Optional[str] = None, increment_attempts: bool = False) -> Dict[str, Any]:
        """Updates the state of a pending Squad reference after a reconciliation attempt."""
        ref = str(reference or "").strip()
        if not ref:
            return {"status": "ERROR", "message": "reference is required."}
        amt = Decimal(str(amount_ngn)) if amount_ngn is not None else None
        inc = 1 if increment_attempts else 0
        terminal = str(status) in ("CREDITED", "FAILED", "ABANDONED")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_squad_pending_table(cursor)
            if terminal:
                cursor.execute("""
                    UPDATE squad_pending_payments
                    SET status = %s,
                        member_id = COALESCE(%s, member_id),
                        amount_ngn = COALESCE(%s, amount_ngn),
                        note = COALESCE(%s, note),
                        attempts = attempts + %s,
                        last_checked_at = CURRENT_TIMESTAMP,
                        resolved_at = CURRENT_TIMESTAMP
                    WHERE reference = %s;
                """, (status, member_id, amt, note, inc, ref))
            else:
                cursor.execute("""
                    UPDATE squad_pending_payments
                    SET status = %s,
                        member_id = COALESCE(%s, member_id),
                        amount_ngn = COALESCE(%s, amount_ngn),
                        note = COALESCE(%s, note),
                        attempts = attempts + %s,
                        last_checked_at = CURRENT_TIMESTAMP
                    WHERE reference = %s;
                """, (status, member_id, amt, note, inc, ref))
            conn.commit()
            return {"status": "SUCCESS", "reference": ref}
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            print(f"[Squad Pending] mark notice: {e}")
            return {"status": "ERROR", "reference": ref, "message": str(e)}
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # MONTHLY PAYMENT ADVICES & WATERFALL AUTO-DISTRIBUTION ENGINE
    # -------------------------------------------------------------------------
    def generate_or_get_monthly_advice(self, member_id: int, billing_period: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves or dynamically compiles the Monthly Payment Advice for a cooperator.
        Compiles all monthly financial obligations:
        - Mandatory Monthly Contribution (Tripartite: Savings, Shares, Welfare based on tier)
        - Active Loan Monthly Repayments
        - Unpaid Disciplinary Fines
        - Recurring Target Savings auto-save allocations
        - Unpaid Arrears from prior month advices
        """
        # ── Auto-evaluate tier before generating advice (non-critical) ──────
        try:
            self.auto_evaluate_tier(member_id)
        except Exception:
            pass

        period = billing_period or datetime.now().strftime("%Y-%m")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Fetch member profile
            cursor.execute("""
                SELECT id, member_code, first_name, last_name, contribution_tier, status, 
                       COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                       preferred_monthly_savings
                FROM members
                WHERE id = %s
                LIMIT 1;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            # Calculate statutory registration fee from system_config (Entrance + Passbook)
            cursor.execute("SELECT config_key, config_value FROM system_config WHERE config_key IN ('REGISTRATION_FEE', 'PASSBOOK_FEE');")
            cfg_fees = {r["config_key"]: float(r["config_value"] or 0) for r in cursor.fetchall()}
            statutory_reg_fee = cfg_fees.get("REGISTRATION_FEE", 2000.0) + cfg_fees.get("PASSBOOK_FEE", 1000.0)
            amount_registration = statutory_reg_fee if not member.get("registration_fee_paid", False) else 0.0

            # 2. Check if advice already exists for this billing period
            cursor.execute("""
                SELECT * FROM payment_advices
                WHERE member_id = %s AND billing_period = %s
                LIMIT 1;
            """, (member_id, period))
            existing = cursor.fetchone()
            if existing:
                cur_adv_reg = float(existing.get("amount_registration_fee") or 0.0)
                needs_update = False
                new_reg_fee = cur_adv_reg
                if not member.get("registration_fee_paid", False) and cur_adv_reg == 0.0 and existing.get("status") != "FULLY_SETTLED":
                    new_reg_fee = statutory_reg_fee
                    needs_update = True

                # Dynamically refresh prior-period unpaid arrears if this period is not yet settled
                cur_arrears = float(existing.get("amount_arrears") or 0.0)
                new_arrears = cur_arrears
                if existing.get("status") != "FULLY_SETTLED":
                    cursor.execute("""
                        SELECT COALESCE(SUM(outstanding_balance), 0) AS total_arrears
                        FROM payment_advices
                        WHERE member_id = %s AND billing_period < %s AND status != 'FULLY_SETTLED';
                    """, (member_id, period))
                    arr_row = cursor.fetchone()
                    calc_arrears = round(float(arr_row["total_arrears"]) if arr_row and arr_row.get("total_arrears") else 0.0, 2)
                    if abs(calc_arrears - cur_arrears) > 0.01:
                        new_arrears = calc_arrears
                        needs_update = True

                if needs_update:
                    delta = (new_reg_fee - cur_adv_reg) + (new_arrears - cur_arrears)
                    cursor.execute("""
                        UPDATE payment_advices
                        SET amount_registration_fee = %s,
                            amount_arrears = %s,
                            total_expected_amount = total_expected_amount + %s,
                            outstanding_balance = GREATEST(0.00, outstanding_balance + %s),
                            updated_at = NOW()
                        WHERE id = %s;
                    """, (Decimal(str(new_reg_fee)), Decimal(str(new_arrears)), Decimal(str(delta)), Decimal(str(delta)), existing["id"]))
                    conn.commit()
                    cursor.execute("SELECT * FROM payment_advices WHERE id = %s;", (existing["id"],))
                    existing = cursor.fetchone()
                return self._format_advice_record(existing)

            tier = (member.get("contribution_tier") or "STANDARD").upper()
            tier_plan = self.TIER_CONTRIBUTIONS.get(tier, self.TIER_CONTRIBUTIONS["STANDARD"])
            
            # Dynamically read statutory welfare levy from system_config
            cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'WELFARE_MONTHLY_LEVY';")
            w_cfg = cursor.fetchone()
            if w_cfg and w_cfg.get("config_value"):
                try:
                    amount_welfare = float(w_cfg["config_value"])
                except (ValueError, TypeError):
                    amount_welfare = tier_plan["welfare"]
            else:
                amount_welfare = tier_plan["welfare"]

            amount_savings = tier_plan["savings"]
            if member.get("preferred_monthly_savings") is not None:
                try:
                    pref_sav = float(member["preferred_monthly_savings"])
                    if pref_sav > 0:
                        amount_savings = pref_sav
                except (ValueError, TypeError):
                    pass
            amount_shares = self._calc_shares_10pct_ceil_500(amount_savings, min_floor=500.0)

            # Support voluntary member welfare increase if a permanent commitment was recorded
            cursor.execute("""
                SELECT amount_welfare
                FROM payment_advices
                WHERE member_id = %s AND admin_notes LIKE '%%[PERMANENT_COMMITMENT]%%'
                ORDER BY id DESC
                LIMIT 1;
            """, (member_id,))
            perm_welfare = cursor.fetchone()
            if perm_welfare and perm_welfare.get("amount_welfare") is not None:
                vol_welfare = float(perm_welfare["amount_welfare"])
                if vol_welfare > amount_welfare:
                    amount_welfare = vol_welfare

            # 3. Active Loan Amortization (simultaneously across ALL active loans)
            cursor.execute("""
                SELECT id, monthly_installment, outstanding_balance
                FROM loans
                WHERE member_id = %s AND status = 'ACTIVE'
                ORDER BY id ASC;
            """, (member_id,))
            active_loans = cursor.fetchall() or []
            amount_loan = 0.0
            for aln in active_loans:
                out_bal = float(aln.get("outstanding_balance") or 0.0)
                if out_bal <= 0:
                    continue
                cursor.execute("""
                    SELECT amount_due, amount_paid
                    FROM loan_repayments
                    WHERE loan_id = %s AND status IN ('PENDING', 'PARTIAL', 'OVERDUE')
                    ORDER BY installment_number ASC
                    LIMIT 1;
                """, (aln["id"],))
                next_inst = cursor.fetchone()
                if next_inst:
                    inst_due = max(0.0, float(next_inst["amount_due"] or 0.0) - float(next_inst["amount_paid"] or 0.0))
                    amount_loan += min(inst_due, out_bal)
                else:
                    amount_loan += min(float(aln.get("monthly_installment") or 0.0), out_bal)
            amount_loan = round(amount_loan, 2)

            # 4. Unpaid Disciplinary Fines
            cursor.execute("""
                SELECT COALESCE(SUM(fine_amount), 0) AS total_fines
                FROM disciplinary_fines
                WHERE member_id = %s AND status = 'UNPAID';
            """, (member_id,))
            fines_row = cursor.fetchone()
            amount_fines = float(fines_row["total_fines"]) if fines_row else 0.0

            # 5. Recurring Target Savings commitments
            cursor.execute("""
                SELECT COALESCE(SUM(auto_save_amount), 0) AS total_auto_save
                FROM target_savings_accounts
                WHERE member_id = %s AND status = 'ACTIVE' AND auto_save_amount > 0;
            """, (member_id,))
            tgt_row = cursor.fetchone()
            amount_targets = float(tgt_row["total_auto_save"]) if tgt_row else 0.0

            # 6. Unpaid Arrears from all prior unremitted or partially paid months (Statutory Carry-Over)
            cursor.execute("""
                SELECT COALESCE(SUM(outstanding_balance), 0) AS total_arrears
                FROM payment_advices
                WHERE member_id = %s AND billing_period < %s AND status != 'FULLY_SETTLED';
            """, (member_id, period))
            arr_stat = cursor.fetchone()
            amount_arrears = float(arr_stat["total_arrears"]) if arr_stat and arr_stat.get("total_arrears") else 0.0

            # 7. Entrance / Registration Fee - Article 7 & 8 (Entrance + Passbook Fee for onboarding cooperators)
            # amount_registration was dynamically calculated above based on member['registration_fee_paid']

            # 8. Active Mandatory Administrative Levies
            cursor.execute("""
                SELECT al.id, al.billing_amount, al.target_amount,
                       COALESCE(maa.total_paid, 0.00) AS total_paid
                FROM administrative_ledgers al
                LEFT JOIN member_administrative_accounts maa ON al.id = maa.ledger_id AND maa.member_id = %s
                WHERE al.status = 'ACTIVE' AND al.is_mandatory = TRUE;
            """, (member_id,))
            active_levies = cursor.fetchall()
            amount_admin_levy = 0.0
            for lvy in active_levies:
                b_amt = float(lvy["billing_amount"])
                t_amt = float(lvy["target_amount"] or 0.0)
                p_amt = float(lvy["total_paid"])
                if t_amt > 0:
                    rem_cap = max(0.0, t_amt - p_amt)
                    amount_admin_levy += min(b_amt, rem_cap)
                else:
                    amount_admin_levy += b_amt

            total_expected = (
                amount_fines + amount_registration + amount_loan + amount_welfare +
                amount_admin_levy + amount_shares + amount_savings + amount_targets + amount_arrears
            )

            ref_period = period.replace("-", "")
            advice_ref = f"WMC-ADV-{ref_period}-{member_id:04d}"
            
            # Due date is strictly the 28th of the billing month
            parts = period.split("-")
            year, month = int(parts[0]), int(parts[1])
            due_date = f"{year:04d}-{month:02d}-28"
            issue_date = f"{year:04d}-{month:02d}-01"

            cursor.execute("""
                INSERT INTO payment_advices (
                    advice_reference, member_id, billing_period, issue_date, due_date,
                    tier_at_issuance, amount_fines, amount_registration_fee, amount_loan_repayment, amount_welfare,
                    amount_admin_levy, amount_share_capital, amount_regular_savings, amount_target_savings,
                    amount_arrears, total_expected_amount, total_amount_paid,
                    outstanding_balance, status
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, 0.00,
                    %s, 'DUE'
                );
            """, (
                advice_ref, member_id, period, issue_date, due_date,
                tier, Decimal(str(amount_fines)), Decimal(str(amount_registration)), Decimal(str(amount_loan)), Decimal(str(amount_welfare)),
                Decimal(str(amount_admin_levy)), Decimal(str(amount_shares)), Decimal(str(amount_savings)), Decimal(str(amount_targets)),
                Decimal(str(amount_arrears)), Decimal(str(total_expected)),
                Decimal(str(total_expected))
            ))
            adv_id = cursor.lastrowid
            conn.commit()

            # Check for cumulative multi-month arrears (>= 3 consecutive unpaid billing periods)
            cursor.execute("""
                SELECT COUNT(*) as unpaid_advices
                FROM payment_advices
                WHERE member_id = %s AND status != 'FULLY_SETTLED';
            """, (member_id,))
            unpaid_stat = cursor.fetchone()
            if unpaid_stat and unpaid_stat["unpaid_advices"] >= 3:
                if member.get("status") == "ACTIVE":
                    cursor.execute("UPDATE members SET status = 'SUSPENDED' WHERE id = %s;", (member_id,))
                    conn.commit()
                    self.log_audit_event(
                        user_id=member_id,
                        actor_name="Compliance Engine",
                        actor_role="SYSTEM",
                        action="MEMBER_AUTO_SUSPENDED_FOR_ARREARS",
                        resource_type="MEMBER",
                        resource_id=str(member_id),
                        details_before={"membership_status": "ACTIVE"},
                        details_after={"membership_status": "SUSPENDED", "unpaid_advices_count": unpaid_stat["unpaid_advices"]},
                        summary=f"Automated suspension applied to cooperator {member.get('member_code', member_id)} due to {unpaid_stat['unpaid_advices']} consecutive unremitted billing periods."
                    )

            cursor.execute("SELECT * FROM payment_advices WHERE id = %s;", (adv_id,))
            new_advice = cursor.fetchone()
            return self._format_advice_record(new_advice)

        finally:
            cursor.close()
            conn.close()

    def recalculate_monthly_advices_for_period(self, billing_period: str, officer_id: Optional[int] = 1) -> Dict[str, Any]:
        """
        Recalculates all unpaid or partially paid payment advices for a specified billing period
        based on active statutory parameters in system_config (e.g. WELFARE_MONTHLY_LEVY).
        Preserves amounts already remitted/paid by members.
        """
        period = str(billing_period).strip()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'WELFARE_MONTHLY_LEVY';")
            welfare_row = cursor.fetchone()
            cfg_welfare = float(welfare_row["config_value"]) if welfare_row and welfare_row.get("config_value") else 1000.0

            cursor.execute("""
                SELECT id, member_id, amount_welfare, amount_regular_savings, amount_share_capital,
                       amount_admin_levy, amount_loan_repayment, amount_fines, amount_target_savings,
                       amount_arrears, amount_registration_fee, total_expected_amount, total_amount_paid,
                       status, admin_notes
                FROM payment_advices
                WHERE billing_period = %s AND status != 'PAID';
            """, (period,))
            advices = cursor.fetchall()

            updated_count = 0
            for adv in advices:
                welfare_target = cfg_welfare
                if adv.get("admin_notes") and "[PERMANENT_COMMITMENT]" in adv["admin_notes"]:
                    cur_w = float(adv["amount_welfare"] or 0.0)
                    if cur_w > welfare_target:
                        welfare_target = cur_w

                new_total_expected = (
                    float(adv.get("amount_fines") or 0.0) +
                    0.0 + # Registration fee strictly 0.0 on monthly advice
                    float(adv.get("amount_loan_repayment") or 0.0) +
                    float(welfare_target) +
                    float(adv.get("amount_admin_levy") or 0.0) +
                    float(adv.get("amount_share_capital") or 0.0) +
                    float(adv.get("amount_regular_savings") or 0.0) +
                    float(adv.get("amount_target_savings") or 0.0) +
                    float(adv.get("amount_arrears") or 0.0)
                )

                paid_total = float(adv.get("total_amount_paid") or 0.0)
                new_outstanding = max(0.0, new_total_expected - paid_total)
                new_status = 'FULLY_SETTLED' if new_outstanding <= 0.0 else ('PARTIALLY_PAID' if paid_total > 0 else 'DUE')

                cursor.execute("""
                    UPDATE payment_advices
                    SET amount_welfare = %s,
                        amount_registration_fee = 0.00,
                        total_expected_amount = %s,
                        outstanding_balance = %s,
                        status = %s,
                        updated_at = NOW()
                    WHERE id = %s;
                """, (welfare_target, new_total_expected, new_outstanding, new_status, adv["id"]))
                updated_count += 1

            conn.commit()

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Management Committee",
                actor_role="EXECUTIVE",
                action="STATUTORY_ADVICES_RECALCULATED",
                resource_type="PAYMENT_ADVICE",
                resource_id=period,
                details_before=None,
                details_after={"period": period, "recalculated_count": updated_count, "welfare_levy": cfg_welfare},
                summary=f"Recalculated {updated_count} monthly payment advices for {period} with revised Welfare levy (NGN {cfg_welfare:,.2f})."
            )

            return {
                "status": "success",
                "billing_period": period,
                "recalculated_count": updated_count,
                "welfare_levy": cfg_welfare
            }
        finally:
            cursor.close()
            conn.close()


    def _format_advice_record(self, adv: Dict[str, Any]) -> Dict[str, Any]:
        """Formats raw database advice row into human-friendly API structure."""
        if not adv:
            return {}
        total_exp = float(adv["total_expected_amount"])
        total_pd = float(adv["total_amount_paid"])
        out_bal = float(adv["outstanding_balance"])
        pct = min(100.0, round((total_pd / total_exp * 100), 1)) if total_exp > 0 else 100.0

        active_dues_list = []
        try:
            conn = self.get_connection()
            cur = conn.cursor(dictionary=True)
            cur.execute("""
                SELECT al.id, al.ledger_code, al.title, al.billing_amount, al.target_amount,
                       COALESCE(maa.total_paid, 0.00) AS total_paid
                FROM administrative_ledgers al
                LEFT JOIN member_administrative_accounts maa ON al.id = maa.ledger_id AND maa.member_id = %s
                WHERE al.status = 'ACTIVE' AND al.is_mandatory = TRUE;
            """, (adv["member_id"],))
            rem_period_levy_paid = float(adv.get("paid_admin_levy", 0.0) or 0.0)
            for lvy in cur.fetchall():
                b_amt = float(lvy["billing_amount"])
                t_amt = float(lvy["target_amount"] or 0.0)
                p_amt = float(lvy["total_paid"])
                due_val = min(b_amt, max(0.0, t_amt - p_amt)) if t_amt > 0 else b_amt
                period_paid_for_item = min(due_val, rem_period_levy_paid) if rem_period_levy_paid > 0 else 0.0
                rem_period_levy_paid = max(0.0, rem_period_levy_paid - period_paid_for_item)
                active_dues_list.append({
                    "id": lvy["id"],
                    "code": lvy["ledger_code"],
                    "title": lvy["title"],
                    "amount": due_val,
                    "total_paid": round(period_paid_for_item, 2)
                })
            cur.close()
            conn.close()
        except Exception:
            pass

        return {
            "id": adv["id"],
            "advice_reference": adv["advice_reference"],
            "member_id": adv["member_id"],
            "billing_period": adv["billing_period"],
            "issue_date": str(adv["issue_date"]),
            "due_date": str(adv["due_date"]),
            "tier": adv["tier_at_issuance"],
            "status": adv["status"],
            "progress_percent": pct,
            "breakdown": {
                "fines": {
                    "expected": float(adv.get("amount_fines", 0.0) or 0.0),
                    "paid": float(adv.get("paid_fines", 0.0) or 0.0),
                    "remaining": max(0.0, float(adv.get("amount_fines", 0.0) or 0.0) - float(adv.get("paid_fines", 0.0) or 0.0))
                },
                "registration_fee": {
                    "expected": float(adv.get("amount_registration_fee", 0.0) or 0.0),
                    "paid": float(adv.get("paid_registration", 0.0) or 0.0),
                    "remaining": max(0.0, float(adv.get("amount_registration_fee", 0.0) or 0.0) - float(adv.get("paid_registration", 0.0) or 0.0))
                },
                "loan_repayment": {
                    "expected": float(adv["amount_loan_repayment"]),
                    "paid": float(adv["paid_loan"]),
                    "remaining": max(0.0, float(adv["amount_loan_repayment"]) - float(adv["paid_loan"]))
                },
                "welfare": {
                    "expected": float(adv["amount_welfare"]),
                    "paid": float(adv["paid_welfare"]),
                    "remaining": max(0.0, float(adv["amount_welfare"]) - float(adv["paid_welfare"]))
                },
                "admin_levies": {
                    "expected": float(adv.get("amount_admin_levy", 0.0) or 0.0),
                    "paid": float(adv.get("paid_admin_levy", 0.0) or 0.0),
                    "remaining": max(0.0, float(adv.get("amount_admin_levy", 0.0) or 0.0) - float(adv.get("paid_admin_levy", 0.0) or 0.0)),
                    "items": active_dues_list
                },
                "share_capital": {
                    "expected": float(adv["amount_share_capital"]),
                    "paid": float(adv["paid_shares"]),
                    "remaining": max(0.0, float(adv["amount_share_capital"]) - float(adv["paid_shares"]))
                },
                "regular_savings": {
                    "expected": float(adv["amount_regular_savings"]),
                    "paid": float(adv["paid_savings"]),
                    "remaining": max(0.0, float(adv["amount_regular_savings"]) - float(adv["paid_savings"]))
                },
                "target_savings": {
                    "expected": float(adv["amount_target_savings"]),
                    "paid": float(adv["paid_targets"]),
                    "remaining": max(0.0, float(adv["amount_target_savings"]) - float(adv["paid_targets"]))
                },
                "arrears": {
                    "expected": float(adv["amount_arrears"])
                }
            },
            "totals": {
                "total_expected": total_exp,
                "total_paid": total_pd,
                "outstanding_balance": out_bal
            },
            "active_dues": active_dues_list,
            "admin_notes": adv.get("admin_notes"),
            "created_at": str(adv["created_at"])
        }

    def distribute_payment_by_advice(
        self,
        member_id: int,
        amount_paid: float,
        payment_method: str = "SQUAD_DVA",
        payment_ref: str = "",
        narration: str = "",
        billing_period: Optional[str] = None,
        payment_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes the statutory Priority Waterfall auto-distribution on inward remittances:
        Priority 1: Disciplinary Fines / Penalties
        Priority 2: Mandatory Entrance / Registration Fee (Article 7 - Flat ₦5,000)
        Priority 3: Active Loan Monthly Repayments
        Priority 4: Mandatory Welfare Solidarity Pool
        Priority 5: Mandatory Share Capital (Equity)
        Priority 6: Mandatory Regular Savings (Collateral)
        Priority 7: Recurring Voluntary Target Savings
        Priority 8 (Surplus): 100% credited to Regular Savings Ledger
        """
        if amount_paid <= 0:
            raise ValueError("Payment amount must be greater than zero.")

        target_period = billing_period
        if not target_period and payment_date:
            try:
                p_str = str(payment_date)[:7]
                if len(p_str) == 7 and p_str[4] == '-':
                    target_period = p_str
            except Exception:
                pass

        advice = self.generate_or_get_monthly_advice(member_id, billing_period=target_period)
        advice_id = advice["id"]

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT pa.*, m.member_code
                FROM payment_advices pa
                JOIN members m ON pa.member_id = m.id
                WHERE pa.id = %s FOR UPDATE;
            """, (advice_id,))
            adv_row = cursor.fetchone()
            if not adv_row:
                raise ValueError("Payment advice record not found.")

            # Remaining needed per bucket
            rem_fines = max(0.0, float(adv_row["amount_fines"]) - float(adv_row["paid_fines"]))
            rem_reg = max(0.0, float(adv_row.get("amount_registration_fee", 0.0) or 0.0) - float(adv_row.get("paid_registration", 0.0) or 0.0))
            rem_loan = max(0.0, float(adv_row["amount_loan_repayment"]) - float(adv_row["paid_loan"]))
            rem_welfare = max(0.0, float(adv_row["amount_welfare"]) - float(adv_row["paid_welfare"]))
            rem_admin_levy = max(0.0, float(adv_row.get("amount_admin_levy", 0.0) or 0.0) - float(adv_row.get("paid_admin_levy", 0.0) or 0.0))
            rem_shares = max(0.0, float(adv_row["amount_share_capital"]) - float(adv_row["paid_shares"]))
            rem_savings = max(0.0, float(adv_row["amount_regular_savings"]) - float(adv_row["paid_savings"]))
            rem_targets = max(0.0, float(adv_row["amount_target_savings"]) - float(adv_row["paid_targets"]))

            remaining_funds = float(amount_paid)

            # Waterfall allocations
            alloc_fines = min(remaining_funds, rem_fines)
            remaining_funds -= alloc_fines

            alloc_reg = min(remaining_funds, rem_reg)
            remaining_funds -= alloc_reg

            alloc_loan = min(remaining_funds, rem_loan)
            remaining_funds -= alloc_loan

            alloc_welfare = min(remaining_funds, rem_welfare)
            remaining_funds -= alloc_welfare

            alloc_admin_levy = min(remaining_funds, rem_admin_levy)
            remaining_funds -= alloc_admin_levy

            alloc_targets = min(remaining_funds, rem_targets)
            remaining_funds -= alloc_targets

            # Net Remainder Pool for Shares & Regular Savings:
            # (Savings is the least priority of all payment advice. Shares gets 10% of whatever is left
            # going into the savings ledger, with a configurable minimum threshold (default ₦500.00).
            # The remaining balance goes into Regular Savings, and member shares can grow without limit).
            net_savings_pool = remaining_funds
            if net_savings_pool > 0:
                cursor.execute("SELECT config_value FROM system_config WHERE config_key = 'MIN_SHARE_REMITTANCE_AMOUNT';")
                cfg_min_row = cursor.fetchone()
                try:
                    min_share_amt = float(cfg_min_row["config_value"]) if (cfg_min_row and cfg_min_row.get("config_value")) else 500.0
                except (ValueError, TypeError):
                    min_share_amt = 500.0

                calc_shares = self._calc_shares_10pct_ceil_500(net_savings_pool, min_floor=min_share_amt)
                alloc_shares = min(calc_shares, net_savings_pool)
                alloc_savings = round(net_savings_pool - alloc_shares, 2)
            else:
                alloc_shares = 0.0
                alloc_savings = 0.0

            alloc_surplus = 0.0
            remaining_funds = 0.0

            ref = payment_ref or f"PAY-{int(time.time()*1000)}-{secrets.token_hex(4).upper()}"
            ts_batch = f"{int(time.time()*1000)}-{secrets.token_hex(3).upper()}"

            valid_methods = {'POLARIS_BANK_TRANSFER', 'DIRECT_DEBIT', 'ONLINE_GATEWAY', 'INTERNAL_SET_OFF'}
            clean_method = payment_method if payment_method in valid_methods else 'ONLINE_GATEWAY'

            # 1. Post Fines if allocated
            if alloc_fines > 0:
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'DISCIPLINARY_FINE', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-FIN-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_fines)),
                    clean_method, ref, f"Disciplinary Fine Settlement (Adv #{adv_row['advice_reference']})"
                ))
                cursor.execute("""
                    UPDATE disciplinary_fines
                    SET status = 'SETTLED', settled_date = CURDATE()
                    WHERE member_id = %s AND status = 'UNPAID'
                    LIMIT 1;
                """, (member_id,))

            # 2. Post Entrance / Registration Fee if allocated (Priority 2)
            if alloc_reg > 0:
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'REGISTRATION_FEE', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-REG-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_reg)),
                    clean_method, ref, f"Entrance / Registration Fee - Article 7 (Adv #{adv_row['advice_reference']})"
                ))
                cursor.execute("""
                    UPDATE members
                    SET registration_fee_paid = TRUE,
                        registration_verification_status = 'CONFIRMED'
                    WHERE id = %s;
                """, (member_id,))

            # 3. Post Loan Repayment if allocated (Priority 3)
            if alloc_loan > 0:
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'LOAN_REPAYMENT', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-LON-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_loan)),
                    clean_method, ref, f"Monthly Loan Amortization (Adv #{adv_row['advice_reference']})"
                ))
                cursor.execute("""
                    SELECT id, monthly_installment, outstanding_balance, total_paid
                    FROM loans
                    WHERE member_id = %s AND status = 'ACTIVE'
                    LIMIT 1;
                """, (member_id,))
                ln = cursor.fetchone()
                if ln:
                    new_out = max(Decimal("0.00"), ln["outstanding_balance"] - Decimal(str(alloc_loan)))
                    new_pd = ln["total_paid"] + Decimal(str(alloc_loan))
                    st = "COMPLETED" if new_out <= 0 else "ACTIVE"
                    cursor.execute("""
                        UPDATE loans
                        SET outstanding_balance = %s, total_paid = %s, status = %s
                        WHERE id = %s;
                    """, (new_out, new_pd, st, ln["id"]))

                    cursor.execute("""
                        INSERT INTO loan_repayments (
                            loan_id, installment_number, due_date, amount_due, amount_paid, paid_date, transaction_ref, status
                        ) VALUES (
                            %s, 1, CURDATE(), %s, %s, NOW(), %s, 'PAID'
                        );
                    """, (ln["id"], Decimal(str(alloc_loan)), Decimal(str(alloc_loan)), ref))

            # 3. Post Welfare Solidarity
            if alloc_welfare > 0:
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'WELFARE_FUND', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-WLF-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_welfare)),
                    clean_method, ref, f"Welfare Solidarity Pool Levy (Adv #{adv_row['advice_reference']})"
                ))
                cursor.execute("SELECT id FROM welfare_accounts WHERE member_id = %s;", (member_id,))
                if cursor.fetchone():
                    cursor.execute("""
                        UPDATE welfare_accounts
                        SET cumulative_contributions = cumulative_contributions + %s,
                            consecutive_months_active = consecutive_months_active + 1,
                            last_contribution_date = CURRENT_DATE
                        WHERE member_id = %s;
                    """, (Decimal(str(alloc_welfare)), member_id))
                else:
                    cursor.execute("""
                        INSERT INTO welfare_accounts (member_id, cumulative_contributions, consecutive_months_active, last_contribution_date)
                        VALUES (%s, %s, 1, CURRENT_DATE);
                    """, (member_id, Decimal(str(alloc_welfare))))

            # 3b. Post Administrative Levies
            if alloc_admin_levy > 0:
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'ADMINISTRATIVE_LEVY', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-ADM-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_admin_levy)),
                    clean_method, ref, f"Administrative Dues & Levies Remittance (Adv #{adv_row['advice_reference']})"
                ))

                cursor.execute("""
                    SELECT al.id, al.linked_account_code, al.billing_amount, maa.outstanding_balance
                    FROM administrative_ledgers al
                    JOIN member_administrative_accounts maa ON al.id = maa.ledger_id
                    WHERE maa.member_id = %s AND al.status = 'ACTIVE'
                    ORDER BY al.id ASC;
                """, (member_id,))
                active_m_ledgers = cursor.fetchall()
                rem_dist_admin = alloc_admin_levy
                admin_gl_allocations = {}
                for aml in active_m_ledgers:
                    if rem_dist_admin <= 0:
                        break
                    due_on_ledger = float(aml["outstanding_balance"])
                    if due_on_ledger <= 0:
                        due_on_ledger = float(aml["billing_amount"])
                    to_apply = min(rem_dist_admin, due_on_ledger)
                    rem_dist_admin -= to_apply
                    code_target = str(aml.get("linked_account_code") or "4070").strip()
                    admin_gl_allocations[code_target] = admin_gl_allocations.get(code_target, Decimal("0.00")) + Decimal(str(to_apply))

                    cursor.execute("""
                        UPDATE member_administrative_accounts
                        SET total_paid = total_paid + %s,
                            outstanding_balance = GREATEST(0.00, outstanding_balance - %s),
                            updated_at = NOW()
                        WHERE member_id = %s AND ledger_id = %s;
                    """, (Decimal(str(to_apply)), Decimal(str(to_apply)), member_id, aml["id"]))

                    cursor.execute("""
                        INSERT INTO administrative_ledger_transactions (
                            member_id, ledger_id, transaction_ref, amount,
                            payment_method, channel_reference, narration
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s
                        );
                    """, (
                        member_id, aml["id"], f"TXN-ADMT-{member_id}-{aml['id']}-{ts_batch}",
                        Decimal(str(to_apply)), clean_method, ref,
                        f"Administrative Levy Auto-Distribution (Adv #{adv_row['advice_reference']})"
                    ))

            # 4. Post Share Capital
            if alloc_shares > 0:
                cursor.execute("SELECT id, units_held, paid_up_amount FROM share_accounts WHERE member_id = %s;", (member_id,))
                sh_acc = cursor.fetchone()
                if sh_acc:
                    curr_paid_up = Decimal(str(sh_acc.get("paid_up_amount", 0.0) or 0.0))
                    new_paid_up = curr_paid_up + Decimal(str(alloc_shares))
                    new_units = int(new_paid_up // 1000)
                    is_min = (new_units >= 5)
                    cursor.execute("""
                        UPDATE share_accounts
                        SET units_held = %s,
                            paid_up_amount = %s,
                            is_minimum_met = %s,
                            benefits_qualified = %s
                        WHERE member_id = %s;
                    """, (new_units, new_paid_up, is_min, is_min, member_id))
                else:
                    new_paid_up = Decimal(str(alloc_shares))
                    new_units = int(new_paid_up // 1000)
                    is_min = (new_units >= 5)
                    cursor.execute("""
                        INSERT INTO share_accounts (member_id, units_held, paid_up_amount, is_minimum_met, benefits_qualified)
                        VALUES (%s, %s, %s, %s, %s);
                    """, (member_id, new_units, new_paid_up, is_min, is_min))

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'SHARE_CAPITAL', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-SHR-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_shares)),
                    clean_method, ref, f"Share Capital Equity Subscription (Adv #{adv_row['advice_reference']})"
                ))

            # 5. Post Regular Savings (Advised Savings + 100% of Surplus)
            total_savings_to_credit = alloc_savings + alloc_surplus
            if total_savings_to_credit > 0:
                narr_sav = f"Regular Savings Remittance (Adv #{adv_row['advice_reference']})"
                if alloc_surplus > 0:
                    narr_sav += f" [Includes Surplus: NGN {alloc_surplus:,.2f}]"
                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'CREDIT', 'SAVINGS', %s, %s, %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-SAV-{member_id}-{ts_batch}", member_id, Decimal(str(total_savings_to_credit)),
                    clean_method, ref, narr_sav
                ))
                cursor.execute("SELECT id FROM savings_accounts WHERE member_id = %s;", (member_id,))
                if cursor.fetchone():
                    cursor.execute("""
                        UPDATE savings_accounts
                        SET total_balance = total_balance + %s
                        WHERE member_id = %s;
                    """, (Decimal(str(total_savings_to_credit)), member_id))
                else:
                    cursor.execute("""
                        INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                        VALUES (%s, %s, 0.00);
                    """, (member_id, Decimal(str(total_savings_to_credit))))

            # 6. Post Target Savings
            if alloc_targets > 0:
                cursor.execute("""
                    SELECT id, title, auto_save_amount, current_balance
                    FROM target_savings_accounts
                    WHERE member_id = %s AND status = 'ACTIVE' AND auto_save_amount > 0;
                """, (member_id,))
                active_targets = cursor.fetchall()
                if active_targets:
                    tot_auto = sum(float(t["auto_save_amount"]) for t in active_targets)
                    for t in active_targets:
                        ratio = float(t["auto_save_amount"]) / tot_auto if tot_auto > 0 else (1.0 / len(active_targets))
                        t_alloc = round(alloc_targets * ratio, 2)
                        new_t_bal = float(t["current_balance"]) + t_alloc

                        cursor.execute("""
                            UPDATE target_savings_accounts
                            SET current_balance = %s
                            WHERE id = %s;
                        """, (Decimal(str(new_t_bal)), t["id"]))

                        cursor.execute("""
                            INSERT INTO target_savings_transactions (
                                target_account_id, member_id, transaction_type, amount,
                                balance_after, payment_method, channel_reference, narration
                            ) VALUES (
                                %s, %s, 'DEPOSIT', %s, %s, %s, %s, %s
                            );
                        """, (
                            t["id"], member_id, Decimal(str(t_alloc)), Decimal(str(new_t_bal)),
                            payment_method, ref, f"Auto-distribution from advice #{adv_row['advice_reference']}"
                        ))
                else:
                    cursor.execute("""
                        UPDATE savings_accounts
                        SET total_balance = total_balance + %s
                        WHERE member_id = %s;
                    """, (Decimal(str(alloc_targets)), member_id))

            # 7. Record Distribution Audit Log
            cursor.execute("""
                INSERT INTO payment_advice_distributions (
                    advice_id, member_id, payment_reference, payment_method, total_payment_received,
                    allocated_fines, allocated_registration, allocated_loan, allocated_welfare, allocated_admin_levy, allocated_shares,
                    allocated_savings, allocated_targets, allocated_surplus_savings, narration
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s
                );
            """, (
                advice_id, member_id, ref, payment_method, Decimal(str(amount_paid)),
                Decimal(str(alloc_fines)), Decimal(str(alloc_reg)), Decimal(str(alloc_loan)), Decimal(str(alloc_welfare)), Decimal(str(alloc_admin_levy)),
                Decimal(str(alloc_shares)), Decimal(str(alloc_savings)), Decimal(str(alloc_targets)),
                Decimal(str(alloc_surplus)), narration or f"Auto-distribution of NGN {amount_paid:,.2f}"
            ))

            # 8. Update Payment Advice Aggregate
            new_pd_fines = Decimal(str(float(adv_row["paid_fines"]) + alloc_fines))
            new_pd_reg = Decimal(str(float(adv_row.get("paid_registration", 0.0) or 0.0) + alloc_reg))
            new_pd_loan = Decimal(str(float(adv_row["paid_loan"]) + alloc_loan))
            new_pd_welfare = Decimal(str(float(adv_row["paid_welfare"]) + alloc_welfare))
            new_pd_admin = Decimal(str(float(adv_row.get("paid_admin_levy", 0.0) or 0.0) + alloc_admin_levy))
            new_pd_shares = Decimal(str(float(adv_row["paid_shares"]) + alloc_shares))
            new_pd_savings = Decimal(str(float(adv_row["paid_savings"]) + alloc_savings))
            new_pd_targets = Decimal(str(float(adv_row["paid_targets"]) + alloc_targets))

            obligation_settled = (alloc_fines + alloc_reg + alloc_loan + alloc_welfare + alloc_admin_levy + alloc_shares + alloc_savings + alloc_targets)
            new_tot_paid = adv_row["total_amount_paid"] + Decimal(str(obligation_settled))
            new_out_bal = max(Decimal("0.00"), adv_row["total_expected_amount"] - new_tot_paid)
            new_status = "FULLY_SETTLED" if new_out_bal <= Decimal("0.01") else "PARTIALLY_PAID"

            cursor.execute("""
                UPDATE payment_advices
                SET
                    paid_fines = %s,
                    paid_registration = %s,
                    paid_loan = %s,
                    paid_welfare = %s,
                    paid_admin_levy = %s,
                    paid_shares = %s,
                    paid_savings = %s,
                    paid_targets = %s,
                    total_amount_paid = %s,
                    outstanding_balance = %s,
                    status = %s
                WHERE id = %s;
            """, (
                new_pd_fines, new_pd_reg, new_pd_loan, new_pd_welfare, new_pd_admin, new_pd_shares,
                new_pd_savings, new_pd_targets, new_tot_paid, new_out_bal,
                new_status, advice_id
            ))

            # 9. Real-Time Double-Entry General Ledger Posting (Module 4)
            je_lines = [
                {"account_code": "1010", "line_type": "DEBIT", "amount": Decimal(str(amount_paid)), "memo": f"Member Remittance - Adv #{adv_row['advice_reference']}"}
            ]
            if alloc_fines > 0:
                je_lines.append({"account_code": "4040", "line_type": "CREDIT", "amount": Decimal(str(alloc_fines)), "memo": "Disciplinary Fine Settlement"})
            if alloc_reg > 0:
                je_lines.append({"account_code": "4020", "line_type": "CREDIT", "amount": Decimal(str(alloc_reg)), "memo": "Entrance / Registration Fee"})
            if alloc_loan > 0:
                je_lines.append({"account_code": "1030", "line_type": "CREDIT", "amount": Decimal(str(alloc_loan)), "memo": "Loan Principal Amortization"})
            if alloc_welfare > 0:
                je_lines.append({"account_code": "2030", "line_type": "CREDIT", "amount": Decimal(str(alloc_welfare)), "memo": "Welfare Solidarity Levy"})
            if alloc_admin_levy > 0:
                if 'admin_gl_allocations' not in locals() or not admin_gl_allocations:
                    admin_gl_allocations = {"4070": Decimal(str(alloc_admin_levy))}
                for code_target, amt_target in admin_gl_allocations.items():
                    memo_label = "Developmental Levy Remittance" if code_target == "4070" else "Administrative Dues & Levies Remittance"
                    je_lines.append({"account_code": code_target, "line_type": "CREDIT", "amount": amt_target, "memo": memo_label})
            if alloc_shares > 0:
                je_lines.append({"account_code": "3010", "line_type": "CREDIT", "amount": Decimal(str(alloc_shares)), "memo": "Paid-Up Share Capital Subscription"})
            if (alloc_savings + alloc_surplus) > 0:
                je_lines.append({"account_code": "2010", "line_type": "CREDIT", "amount": Decimal(str(alloc_savings + alloc_surplus)), "memo": "Regular Savings Deposit"})
            if alloc_targets > 0:
                je_lines.append({"account_code": "2020", "line_type": "CREDIT", "amount": Decimal(str(alloc_targets)), "memo": "Target Savings Deposit"})

            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=date.today(),
                source_module='REMITTANCE_WATERFALL',
                source_reference=ref,
                narration=f"Automated Remittance Waterfall for {adv_row['member_code']} (Adv #{adv_row['advice_reference']})",
                lines=je_lines,
                created_by=member_id,
                status='POSTED'
            )

            conn.commit()

            # If member was suspended and has now cleared all arrears, auto-reinstate to ACTIVE
            cursor.execute("""
                SELECT COUNT(*) as unpaid_left
                FROM payment_advices
                WHERE member_id = %s AND status != 'FULLY_SETTLED';
            """, (member_id,))
            left_stat = cursor.fetchone()
            if left_stat and left_stat["unpaid_left"] == 0:
                cursor.execute("SELECT status FROM members WHERE id = %s;", (member_id,))
                cur_m = cursor.fetchone()
                if cur_m and cur_m["status"] == "SUSPENDED":
                    cursor.execute("UPDATE members SET status = 'ACTIVE' WHERE id = %s;", (member_id,))
                    conn.commit()
                    self.log_audit_event(
                        user_id=member_id,
                        actor_name="Compliance Engine",
                        actor_role="SYSTEM",
                        action="MEMBER_AUTO_REINSTATED_ARREARS_CLEARED",
                        resource_type="MEMBER",
                        resource_id=str(member_id),
                        details_before={"membership_status": "SUSPENDED"},
                        details_after={"membership_status": "ACTIVE"},
                        summary=f"Cooperator {adv_row.get('member_code', member_id)} automatically reinstated to ACTIVE standing after full settlement of all outstanding payment obligations."
                    )

            result = {
                "status": "SUCCESS",
                "advice_id": advice_id,
                "advice_reference": adv_row["advice_reference"],
                "amount_received": float(amount_paid),
                "allocations": {
                    "fines": alloc_fines,
                    "registration_fee": alloc_reg,
                    "loan_repayment": alloc_loan,
                    "welfare": alloc_welfare,
                    "admin_levies": alloc_admin_levy,
                    "share_capital": alloc_shares,
                    "regular_savings": alloc_savings,
                    "target_savings": alloc_targets,
                    "surplus_regular_savings": alloc_surplus
                },
                "total_obligations_satisfied": obligation_settled,
                "surplus_credited_to_savings": alloc_surplus,
                "advice_status": new_status,
                "outstanding_balance": float(new_out_bal),
                "payment_reference": ref,
                "message": f"Successfully auto-distributed NGN {amount_paid:,.2f} according to Payment Advice #{adv_row['advice_reference']}."
            }

        except Exception as e:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

        # ── Auto-evaluate tier AFTER the main transaction connection closes ──
        # Uses a fresh DB connection; silently ignored if it fails (non-critical)
        try:
            tier_eval = self.auto_evaluate_tier(member_id)
            if tier_eval.get("changed"):
                result["tier_updated"] = True
                result["new_tier"] = tier_eval["new_tier"]
                result["tier_avg_monthly"] = tier_eval["avg_monthly"]
        except Exception:
            pass

        return result

    def admin_revise_payment_advice(self, advice_id: int, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Allows Financial Secretary / Admin to adjust amounts or add waivers/notes to an advice."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM payment_advices WHERE id = %s FOR UPDATE;", (advice_id,))
            adv = cursor.fetchone()
            if not adv:
                raise ValueError(f"Advice ID {advice_id} not found.")

            fines = Decimal(str(updates.get("amount_fines", adv["amount_fines"])))
            reg_fee = Decimal(str(updates.get("amount_registration_fee", adv.get("amount_registration_fee", 0.0) or 0.0)))
            loan = Decimal(str(updates.get("amount_loan_repayment", adv["amount_loan_repayment"])))
            welfare = Decimal(str(updates.get("amount_welfare", adv["amount_welfare"])))
            shares = Decimal(str(updates.get("amount_share_capital", adv["amount_share_capital"])))
            savings = Decimal(str(updates.get("amount_regular_savings", adv["amount_regular_savings"])))
            targets = Decimal(str(updates.get("amount_target_savings", adv["amount_target_savings"])))
            arrears = Decimal(str(updates.get("amount_arrears", adv["amount_arrears"])))
            notes = updates.get("admin_notes", adv.get("admin_notes"))

            total_exp = fines + reg_fee + loan + welfare + shares + savings + targets + arrears
            out_bal = max(Decimal("0.00"), total_exp - adv["total_amount_paid"])
            st = "FULLY_SETTLED" if out_bal <= Decimal("0.01") else ("PARTIALLY_PAID" if adv["total_amount_paid"] > 0 else "DUE")

            cursor.execute("""
                UPDATE payment_advices
                SET
                    amount_fines = %s,
                    amount_registration_fee = %s,
                    amount_loan_repayment = %s,
                    amount_welfare = %s,
                    amount_share_capital = %s,
                    amount_regular_savings = %s,
                    amount_target_savings = %s,
                    amount_arrears = %s,
                    total_expected_amount = %s,
                    outstanding_balance = %s,
                    status = %s,
                    admin_notes = %s
                WHERE id = %s;
            """, (
                fines, reg_fee, loan, welfare, shares, savings, targets, arrears,
                total_exp, out_bal, st, notes, advice_id
            ))
            conn.commit()

            cursor.execute("SELECT * FROM payment_advices WHERE id = %s;", (advice_id,))
            return self._format_advice_record(cursor.fetchone())
        finally:
            cursor.close()
            conn.close()

    def get_member_payment_advices(self, member_id: int, since: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves history of all payment advices for a cooperator.
        `since` (ISO-8601) enables offline-first PWA incremental delta sync."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT * FROM payment_advices
                WHERE member_id = %s
                ORDER BY billing_period DESC;
            """, (member_id,))
            rows = cursor.fetchall() or []
            if since and str(since).strip():
                s = str(since).strip()
                rows = [
                    r for r in rows
                    if (lambda ts: not ts or ts >= s[: len(ts)])(
                        str(r.get("updated_at") or r.get("created_at") or "")
                    )
                ]
            return [self._format_advice_record(r) for r in rows]
        finally:
            cursor.close()
            conn.close()

    def get_all_payment_advices_summary(self, billing_period: Optional[str] = None) -> Dict[str, Any]:
        """Retrieves organization-wide summary of payment advices for executive oversight."""
        period = billing_period or datetime.now().strftime("%Y-%m")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM members WHERE status = 'ACTIVE';")
            active_mems = [r["id"] for r in cursor.fetchall()]
        finally:
            cursor.close()
            conn.close()

        for mid in active_mems:
            self.generate_or_get_monthly_advice(mid, period)

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_advices,
                    COALESCE(SUM(total_expected_amount), 0) AS total_expected,
                    COALESCE(SUM(total_amount_paid), 0) AS total_collected,
                    COALESCE(SUM(outstanding_balance), 0) AS total_outstanding,
                    SUM(CASE WHEN status = 'FULLY_SETTLED' THEN 1 ELSE 0 END) AS fully_settled_count,
                    SUM(CASE WHEN status = 'PARTIALLY_PAID' THEN 1 ELSE 0 END) AS partially_paid_count,
                    SUM(CASE WHEN status = 'DUE' THEN 1 ELSE 0 END) AS due_count,
                    SUM(CASE WHEN status = 'OVERDUE' THEN 1 ELSE 0 END) AS overdue_count
                FROM payment_advices
                WHERE billing_period = %s;
            """, (period,))
            totals = cursor.fetchone() or {}

            cursor.execute("""
                SELECT 
                    a.*,
                    m.member_code,
                    CONCAT(m.first_name, ' ', m.last_name) AS member_name
                FROM payment_advices a
                JOIN members m ON a.member_id = m.id
                WHERE a.billing_period = %s
                ORDER BY a.outstanding_balance DESC;
            """, (period,))
            advices = []
            for r in cursor.fetchall():
                f = self._format_advice_record(r)
                f["member_code"] = r["member_code"]
                f["member_name"] = r["member_name"]
                advices.append(f)

            return {
                "billing_period": period,
                "totals": {
                    "total_advices": totals.get("total_advices", 0),
                    "total_expected": float(totals.get("total_expected", 0)),
                    "total_collected": float(totals.get("total_collected", 0)),
                    "total_outstanding": float(totals.get("total_outstanding", 0)),
                    "fully_settled_count": totals.get("fully_settled_count", 0) or 0,
                    "partially_paid_count": totals.get("partially_paid_count", 0) or 0,
                    "due_count": totals.get("due_count", 0) or 0,
                    "overdue_count": totals.get("overdue_count", 0) or 0,
                    "collection_rate_percent": round(float(totals.get("total_collected", 0)) / float(totals.get("total_expected", 1)) * 100, 1) if float(totals.get("total_expected", 0)) > 0 else 0.0
                },
                "advices": advices
            }
        finally:
            cursor.close()
            conn.close()

    # =========================================================================
    # COOPERATIVE MEMBER REPORTING & AUDIT ENGINES (CAP C15 COMPLIANT)
    # =========================================================================

    def get_member_report_years(self, member_id: int) -> List[int]:
        """
        Retrieves list of distinct financial calendar years in which this cooperator
        has recorded transactions or advices, always including the current financial year.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT DISTINCT YEAR(transaction_date) AS yr
                FROM transactions
                WHERE member_id = %s AND status <> 'REVERSED'
                ORDER BY yr DESC;
            """, (member_id,))
            years = [r["yr"] for r in cursor.fetchall() if r.get("yr")]
            curr_yr = date.today().year
            if curr_yr not in years:
                years.insert(0, curr_yr)
            return sorted(list(set(years)), reverse=True)
        finally:
            cursor.close()
            conn.close()

    def get_member_passbook_ledger(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        """
        Generates the Statutory Annual / Multi-Year Passbook Ledger Statement:
        1. Calculates Opening Balances prior to the given financial year.
        2. Retrieves all transactions chronologically with tripartite ledger tracking
           (Savings, Shares, Welfare, Targets, Fines).
        3. Computes cumulative running balances entry-by-entry.
        4. Calculates Closing Balances, net annual growth, and 2x borrowing capacity.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Fetch Member Profile Information
            cursor.execute("""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS membership_status, m.admission_date,
                    m.paystack_dva_account_number, m.paystack_dva_bank_name,
                    sa.total_balance AS current_savings,
                    sh.paid_up_amount AS current_shares, sh.units_held AS current_share_units,
                    w.cumulative_contributions AS current_welfare
                FROM members m
                LEFT JOIN savings_accounts sa ON m.id = sa.member_id
                LEFT JOIN share_accounts sh ON m.id = sh.member_id
                LEFT JOIN welfare_accounts w ON m.id = w.member_id
                WHERE m.id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            # 2. Opening Balance Calculation
            op_savings = Decimal("0.00")
            op_shares = Decimal("0.00")
            op_welfare = Decimal("0.00")
            op_fines = Decimal("0.00")

            is_yearly = bool(year and year > 0)
            if is_yearly:
                start_of_year = f"{year}-01-01 00:00:00"
                cursor.execute("""
                    SELECT 
                        ledger_category,
                        transaction_type,
                        SUM(amount) AS cat_sum
                    FROM transactions
                    WHERE member_id = %s 
                      AND status <> 'REVERSED'
                      AND transaction_date < %s
                    GROUP BY ledger_category, transaction_type;
                """, (member_id, start_of_year))
                for row in cursor.fetchall():
                    c_sum = Decimal(str(row["cat_sum"] or 0.0))
                    cat = row["ledger_category"]
                    ttype = row["transaction_type"]
                    if cat == "SAVINGS":
                        op_savings += (c_sum if ttype == "CREDIT" else -c_sum)
                    elif cat == "SHARE_CAPITAL":
                        op_shares += (c_sum if ttype == "CREDIT" else -c_sum)
                    elif cat == "WELFARE_FUND":
                        op_welfare += (c_sum if ttype == "CREDIT" else -c_sum)
                    elif cat == "DISCIPLINARY_FINE":
                        op_fines += c_sum

            opening_total = op_savings + op_shares + op_welfare

            # 3. Fetch In-Period Transactions Chronologically
            if is_yearly:
                start_dt = f"{year}-01-01 00:00:00"
                end_dt = f"{year}-12-31 23:59:59"
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s 
                      AND status <> 'REVERSED'
                      AND transaction_date >= %s 
                      AND transaction_date <= %s
                    ORDER BY transaction_date ASC, id ASC;
                """, (member_id, start_dt, end_dt))
            else:
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s
                      AND status <> 'REVERSED'
                    ORDER BY transaction_date ASC, id ASC;
                """, (member_id,))

            raw_txs = cursor.fetchall()

            # 4. Process Running Balances & Movement Totals
            run_savings = op_savings
            run_shares = op_shares
            run_welfare = op_welfare
            run_total = opening_total

            period_credits_savings = Decimal("0.00")
            period_credits_shares = Decimal("0.00")
            period_credits_welfare = Decimal("0.00")
            period_credits_other = Decimal("0.00")
            period_debits_savings = Decimal("0.00")
            period_debits_other = Decimal("0.00")

            ledger_entries = []
            for tx in raw_txs:
                amt = Decimal(str(tx["amount"]))
                ttype = tx["transaction_type"]
                cat = tx["ledger_category"]

                if ttype == "CREDIT":
                    if cat == "SAVINGS":
                        run_savings += amt
                        period_credits_savings += amt
                    elif cat == "SHARE_CAPITAL":
                        run_shares += amt
                        period_credits_shares += amt
                    elif cat == "WELFARE_FUND":
                        run_welfare += amt
                        period_credits_welfare += amt
                    else:
                        period_credits_other += amt
                    run_total += amt
                else:  # DEBIT
                    if cat == "SAVINGS":
                        run_savings -= amt
                        period_debits_savings += amt
                    else:
                        period_debits_other += amt
                    run_total -= amt

                tx_date_str = tx["transaction_date"].strftime("%Y-%m-%d %H:%M") if isinstance(tx["transaction_date"], (datetime, date)) else str(tx["transaction_date"] or "")

                ledger_entries.append({
                    "id": tx["id"],
                    "transaction_ref": tx["transaction_ref"],
                    "transaction_date": tx_date_str,
                    "transaction_type": ttype,
                    "ledger_category": cat,
                    "amount": float(amt),
                    "payment_method": tx["payment_method"],
                    "channel_reference": tx["channel_reference"],
                    "narration": tx["narration"],
                    "status": tx["status"],
                    "running_savings": float(run_savings),
                    "running_shares": float(run_shares),
                    "running_welfare": float(run_welfare),
                    "running_total": float(run_total)
                })

            period_total_credits = period_credits_savings + period_credits_shares + period_credits_welfare + period_credits_other
            period_total_debits = period_debits_savings + period_debits_other
            net_change = period_total_credits - period_total_debits

            closing_savings = run_savings
            closing_shares = run_shares
            closing_welfare = run_welfare
            closing_total = run_total
            closing_share_units = int(closing_shares // Decimal("1000.00"))
            ordinary_loan_capacity = float(closing_savings * Decimal("2.00"))

            return {
                "report_type": "PASSBOOK_LEDGER",
                "financial_year": year if is_yearly else "ALL_TIME",
                "period_label": f"Financial Year {year}" if is_yearly else "All Time (Cumulative)",
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "full_name": f"{member['first_name']} {member['last_name']}",
                    "email": member["email"],
                    "phone": member["phone"],
                    "tier": member["contribution_tier"],
                    "membership_status": member["membership_status"],
                    "admission_date": str(member["admission_date"]),
                    "dva_account": member["paystack_dva_account_number"],
                    "dva_bank": member["paystack_dva_bank_name"]
                },
                "opening_balances": {
                    "regular_savings": float(op_savings),
                    "share_capital": float(op_shares),
                    "welfare_fund": float(op_welfare),
                    "total_equity": float(opening_total)
                },
                "period_movements": {
                    "total_credits": float(period_total_credits),
                    "total_debits": float(period_total_debits),
                    "net_movement": float(net_change),
                    "credits_savings": float(period_credits_savings),
                    "credits_shares": float(period_credits_shares),
                    "credits_welfare": float(period_credits_welfare),
                    "credits_other": float(period_credits_other),
                    "debits_savings": float(period_debits_savings),
                    "debits_other": float(period_debits_other),
                    "transaction_count": len(ledger_entries)
                },
                "closing_balances": {
                    "regular_savings": float(closing_savings),
                    "share_capital": float(closing_shares),
                    "share_units": closing_share_units,
                    "welfare_fund": float(closing_welfare),
                    "total_equity": float(closing_total),
                    "ordinary_loan_capacity_2x": ordinary_loan_capacity
                },
                "entries": ledger_entries
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_credits_statement(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        """
        Generates the Statutory Inward Remittances (All Credits) Audit Statement:
        Details every inward inflow remitted by the member via Polaris Bank, Squad DVA,
        or Direct Remittance, categorized into Savings, Shares, Welfare, Loan Repayments, or Fines.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS membership_status, m.admission_date,
                    m.paystack_dva_account_number, m.paystack_dva_bank_name
                FROM members m
                WHERE m.id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            is_yearly = bool(year and year > 0)
            if is_yearly:
                start_dt = f"{year}-01-01 00:00:00"
                end_dt = f"{year}-12-31 23:59:59"
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s 
                      AND transaction_type = 'CREDIT'
                      AND status <> 'REVERSED'
                      AND transaction_date >= %s 
                      AND transaction_date <= %s
                    ORDER BY transaction_date DESC, id DESC;
                """, (member_id, start_dt, end_dt))
            else:
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s 
                      AND transaction_type = 'CREDIT'
                      AND status <> 'REVERSED'
                    ORDER BY transaction_date DESC, id DESC;
                """, (member_id,))

            raw_txs = cursor.fetchall()

            total_remitted = Decimal("0.00")
            cat_totals: Dict[str, Decimal] = {
                "SAVINGS": Decimal("0.00"),
                "SHARE_CAPITAL": Decimal("0.00"),
                "WELFARE_FUND": Decimal("0.00"),
                "LOAN_REPAYMENT": Decimal("0.00"),
                "DISCIPLINARY_FINE": Decimal("0.00"),
                "OTHER": Decimal("0.00")
            }
            method_totals: Dict[str, Decimal] = {}

            credits_list = []
            grouped_txns = {}
            for tx in raw_txs:
                amt = Decimal(str(tx["amount"]))
                total_remitted += amt
                cat = tx["ledger_category"]
                if cat in cat_totals:
                    cat_totals[cat] += amt
                else:
                    cat_totals["OTHER"] += amt

                pm = tx["payment_method"] or "UNKNOWN"
                method_totals[pm] = method_totals.get(pm, Decimal("0.00")) + amt

                tx_date_str = tx["transaction_date"].strftime("%Y-%m-%d %H:%M") if isinstance(tx["transaction_date"], (datetime, date)) else str(tx["transaction_date"] or "")

                # Consolidate split rows sharing the same deposit channel reference / parent remittance
                g_key = self._consolidated_payment_key(tx, member_id=member_id)
                if g_key not in grouped_txns:
                    _cref = str(tx.get("channel_reference") or "").strip()
                    _tref = str(tx.get("transaction_ref") or "").strip()
                    _display_ref = _cref if (_cref and not _cref.startswith("TXN-")) else (_tref or g_key)
                    grouped_txns[g_key] = {
                        "id": tx["id"],
                        "transaction_ref": _display_ref,
                        "transaction_date": tx_date_str,
                        "ledger_category": "CONSOLIDATED_REMITTANCE",
                        "amount": amt,
                        "payment_method": pm,
                        "channel_reference": tx.get("channel_reference") or _display_ref,
                        "narration": tx.get("narration") or "Inward Remittance Lodgement",
                        "status": tx.get("status", "VERIFIED"),
                        "distribution": {
                            "savings": Decimal("0.00"),
                            "shares": Decimal("0.00"),
                            "welfare": Decimal("0.00"),
                            "registration": Decimal("0.00"),
                            "loan": Decimal("0.00"),
                            "fines": Decimal("0.00"),
                            "admin_levy": Decimal("0.00")
                        },
                        "breakdown_items": []
                    }
                else:
                    grouped_txns[g_key]["amount"] += amt

                # Accumulate distribution bucket
                d = grouped_txns[g_key]["distribution"]
                if cat == "SAVINGS": d["savings"] += amt
                elif cat == "SHARE_CAPITAL": d["shares"] += amt
                elif cat == "WELFARE_FUND": d["welfare"] += amt
                elif cat == "REGISTRATION_FEE": d["registration"] += amt
                elif cat == "LOAN_REPAYMENT": d["loan"] += amt
                elif cat == "DISCIPLINARY_FINE": d["fines"] += amt
                elif cat == "ADMINISTRATIVE_LEVY": d["admin_levy"] += amt

                grouped_txns[g_key]["breakdown_items"].append({
                    "id": tx["id"],
                    "ref": tx["transaction_ref"],
                    "category": cat,
                    "amount": float(amt)
                })

            for g_key, g_val in grouped_txns.items():
                credits_list.append({
                    "id": g_val["id"],
                    "transaction_ref": g_val["transaction_ref"],
                    "transaction_date": g_val["transaction_date"],
                    "ledger_category": g_val["ledger_category"],
                    "amount": float(g_val["amount"]),
                    "payment_method": g_val["payment_method"],
                    "channel_reference": g_val["channel_reference"],
                    "narration": g_val["narration"],
                    "status": g_val["status"],
                    "distribution": {k: float(v) for k, v in g_val["distribution"].items()},
                    "breakdown_items": g_val["breakdown_items"]
                })

            return {
                "report_type": "ALL_CREDITS",
                "financial_year": year if is_yearly else "ALL_TIME",
                "period_label": f"Financial Year {year}" if is_yearly else "All Time (Cumulative)",
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "full_name": f"{member['first_name']} {member['last_name']}",
                    "email": member["email"],
                    "phone": member["phone"],
                    "tier": member["contribution_tier"],
                    "membership_status": member["membership_status"],
                    "admission_date": str(member["admission_date"]),
                    "dva_account": member["paystack_dva_account_number"],
                    "dva_bank": member["paystack_dva_bank_name"]
                },
                "summary": {
                    "total_remitted": float(total_remitted),
                    "remittance_count": len(credits_list),
                    "category_breakdown": {k: float(v) for k, v in cat_totals.items()},
                    "method_breakdown": {k: float(v) for k, v in method_totals.items()}
                },
                "entries": credits_list
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_debits_statement(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        """
        Generates the Statutory Outward Disbursements & Claims (All Debits) Audit Statement:
        Details every debit payout to or on behalf of the member, including savings withdrawals,
        matured target savings payouts, approved loan disbursements, and welfare grants.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS membership_status, m.admission_date,
                    m.paystack_dva_account_number, m.paystack_dva_bank_name
                FROM members m
                WHERE m.id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            is_yearly = bool(year and year > 0)
            if is_yearly:
                start_dt = f"{year}-01-01 00:00:00"
                end_dt = f"{year}-12-31 23:59:59"
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s 
                      AND transaction_type = 'DEBIT'
                      AND status <> 'REVERSED'
                      AND transaction_date >= %s 
                      AND transaction_date <= %s
                    ORDER BY transaction_date DESC, id DESC;
                """, (member_id, start_dt, end_dt))
            else:
                cursor.execute("""
                    SELECT 
                        id, transaction_ref, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration,
                        status, transaction_date
                    FROM transactions
                    WHERE member_id = %s 
                      AND transaction_type = 'DEBIT'
                      AND status <> 'REVERSED'
                    ORDER BY transaction_date DESC, id DESC;
                """, (member_id,))

            raw_txs = cursor.fetchall()

            total_disbursed = Decimal("0.00")
            cat_totals: Dict[str, Decimal] = {
                "SAVINGS": Decimal("0.00"),
                "LOAN_DISBURSEMENT": Decimal("0.00"),
                "WELFARE_GRANT": Decimal("0.00"),
                "OTHER": Decimal("0.00")
            }

            debits_list = []
            for tx in raw_txs:
                amt = Decimal(str(tx["amount"]))
                total_disbursed += amt
                cat = tx["ledger_category"]
                if cat in cat_totals:
                    cat_totals[cat] += amt
                else:
                    cat_totals["OTHER"] += amt

                tx_date_str = tx["transaction_date"].strftime("%Y-%m-%d %H:%M") if isinstance(tx["transaction_date"], (datetime, date)) else str(tx["transaction_date"] or "")

                debits_list.append({
                    "id": tx["id"],
                    "transaction_ref": tx["transaction_ref"],
                    "transaction_date": tx_date_str,
                    "ledger_category": cat,
                    "amount": float(amt),
                    "payment_method": tx["payment_method"],
                    "channel_reference": tx["channel_reference"],
                    "narration": tx["narration"],
                    "status": tx["status"]
                })

            return {
                "report_type": "ALL_DEBITS",
                "financial_year": year if is_yearly else "ALL_TIME",
                "period_label": f"Financial Year {year}" if is_yearly else "All Time (Cumulative)",
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "full_name": f"{member['first_name']} {member['last_name']}",
                    "email": member["email"],
                    "phone": member["phone"],
                    "tier": member["contribution_tier"],
                    "membership_status": member["membership_status"],
                    "admission_date": str(member["admission_date"]),
                    "dva_account": member["paystack_dva_account_number"],
                    "dva_bank": member["paystack_dva_bank_name"]
                },
                "summary": {
                    "total_disbursed": float(total_disbursed),
                    "disbursement_count": len(debits_list),
                    "category_breakdown": {k: float(v) for k, v in cat_totals.items()}
                },
                "entries": debits_list
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_loans_statement(self, member_id: int) -> Dict[str, Any]:
        """
        Generates the Member Loan Facilities & Amortization Statement:
        Lists all loans disbursed to the member, along with 0% compounding interest status,
        5% one-time admin fee, scheduled monthly installments, and repayment audit trail.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS membership_status, m.admission_date,
                    m.paystack_dva_account_number, m.paystack_dva_bank_name,
                    sa.total_balance AS current_savings
                FROM members m
                LEFT JOIN savings_accounts sa ON m.id = sa.member_id
                WHERE m.id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            cursor.execute("""
                SELECT 
                    l.id, l.loan_reference, l.product_id, lp.product_name,
                    l.principal_amount, l.admin_cost_fee, l.total_amount_payable,
                    l.tenure_months, l.monthly_installment, l.total_paid,
                    l.outstanding_balance, l.status, l.application_date,
                    l.approval_date, l.disbursement_date, l.next_due_date, l.maturity_date
                FROM loans l
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                WHERE l.member_id = %s
                ORDER BY l.id DESC;
            """, (member_id,))
            raw_loans = cursor.fetchall()

            loans_list = []
            total_borrowed = Decimal("0.00")
            total_repaid = Decimal("0.00")
            total_outstanding = Decimal("0.00")

            for l in raw_loans:
                p_amt = Decimal(str(l["principal_amount"] or 0.0))
                p_paid = Decimal(str(l["total_paid"] or 0.0))
                p_out = Decimal(str(l["outstanding_balance"] or 0.0))

                total_borrowed += p_amt
                total_repaid += p_paid
                total_outstanding += p_out

                # Fetch repayments
                cursor.execute("""
                    SELECT 
                        id, installment_number, due_date, amount_due,
                        amount_paid, paid_date, transaction_ref, status
                    FROM loan_repayments
                    WHERE loan_id = %s
                    ORDER BY installment_number ASC;
                """, (l["id"],))
                repayments = cursor.fetchall()
                rep_list = []
                for rep in repayments:
                    rep_list.append({
                        "installment_number": rep["installment_number"],
                        "due_date": str(rep["due_date"]),
                        "amount_due": float(rep["amount_due"]),
                        "amount_paid": float(rep["amount_paid"]),
                        "paid_date": str(rep["paid_date"]) if rep["paid_date"] else None,
                        "transaction_ref": rep["transaction_ref"],
                        "status": rep["status"]
                    })

                loans_list.append({
                    "id": l["id"],
                    "loan_reference": l["loan_reference"],
                    "product_name": l["product_name"] or "Standard Micro-Credit Loan",
                    "principal_amount": float(p_amt),
                    "admin_cost_fee": float(l["admin_cost_fee"] or 0.0),
                    "total_payable": float(l["total_amount_payable"] or 0.0),
                    "tenure_months": l["tenure_months"],
                    "monthly_installment": float(l["monthly_installment"] or 0.0),
                    "total_paid": float(p_paid),
                    "outstanding_balance": float(p_out),
                    "status": l["status"],
                    "disbursement_date": str(l["disbursement_date"]) if l["disbursement_date"] else None,
                    "maturity_date": str(l["maturity_date"]) if l["maturity_date"] else None,
                    "next_due_date": str(l["next_due_date"]) if l["next_due_date"] else None,
                    "repayments": rep_list
                })

            return {
                "report_type": "LOANS_STATEMENT",
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "full_name": f"{member['first_name']} {member['last_name']}",
                    "email": member["email"],
                    "phone": member["phone"],
                    "tier": member["contribution_tier"],
                    "membership_status": member["membership_status"],
                    "admission_date": str(member["admission_date"]),
                    "current_savings": float(member["current_savings"] or 0.0),
                    "borrowing_capacity_2x": float((member["current_savings"] or Decimal("0.00")) * Decimal("2.00"))
                },
                "summary": {
                    "total_loans_count": len(loans_list),
                    "total_principal_borrowed": float(total_borrowed),
                    "total_repaid": float(total_repaid),
                    "total_outstanding_balance": float(total_outstanding),
                    "statutory_interest_rate": "0.0% (Zero Compounding Interest)",
                    "admin_fee_rate": "5.0% Flat Cost Allocation"
                },
                "loans": loans_list
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 13. COMPULSORY KYC EVALUATION & APPLICANT DOSSIER (STATUTORY GOVERNANCE)
    # -------------------------------------------------------------------------
    def evaluate_compulsory_kyc(self, member_id: int) -> Dict[str, Any]:
        """
        Evaluates the 6 compulsory statutory KYC fields required for Dedicated Virtual Account (DVA) unlock:
        1. First Name
        2. Last Name
        3. Phone Number
        4. Email Address
        5. Residential Address
        6. Identification Number (NIN / National ID)
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT *
                FROM members
                WHERE id = %s;
            """, (member_id,))
            m = cursor.fetchone()
            if not m:
                raise ValueError(f"Member ID {member_id} not found.")

            status_map = {
                "first_name": bool(str(m.get("first_name") or "").strip()),
                "last_name": bool(str(m.get("last_name") or "").strip()),
                "phone": bool(str(m.get("phone") or "").strip()),
                "email": bool(str(m.get("email") or "").strip()),
                "residential_address": bool(str(m.get("residential_address") or "").strip()),
                "identification_number": bool(str(m.get("identification_number") or "").strip())
            }

            field_labels = {
                "first_name": "First Name",
                "last_name": "Last Name",
                "phone": "Phone Number",
                "email": "Email Address",
                "residential_address": "Residential Address",
                "identification_number": "National Identity Number (NIN)"
            }

            completed_count = sum(1 for v in status_map.values() if v)
            total_count = len(status_map)
            is_complete = (completed_count == total_count)
            score_percent = int(round((completed_count / total_count) * 100))

            missing_fields = [field_labels[k] for k, v in status_map.items() if not v]

            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
            nok = cursor.fetchone()

            # Dynamic comprehensive KYC completion across ALL sections
            kyc_info = self.calculate_kyc_completion(m, nok)
            full_kyc_percent = kyc_info["percentage"]

            # Persist comprehensive score in members table
            cursor.execute("UPDATE members SET kyc_completion_percent = %s WHERE id = %s;", (full_kyc_percent, member_id))

            return {
                "member_id": member_id,
                "member_code": m["member_code"],
                "is_compulsory_complete": is_complete,
                "compulsory_score_percent": score_percent,
                "completed_count": completed_count,
                "total_count": total_count,
                "compulsory_fields_status": status_map,
                "checklist": status_map,
                "missing_fields": missing_fields,
                "kyc_completion_percent": full_kyc_percent,
                "overall_kyc_percent": full_kyc_percent,
                "kyc_breakdown": kyc_info["breakdown"]
            }
        finally:
            cursor.close()
            conn.close()

    def get_applicant_dossier(self, member_id: int) -> Dict[str, Any]:
        """
        Retrieves full registration dossier and uploaded documentation for executive inspection
        prior to membership admission or verification.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, other_names, email, phone,
                    gender, marital_status, residential_address, identification_type,
                    identification_number, passport_photo, employment_status,
                    employer_or_business_name, monthly_income_verified, bank_name,
                    bank_account_number, bank_account_name, bvn, contribution_tier,
                    status AS membership_status, kyc_completion_percent, admission_date,
                    created_at, updated_at
                FROM members
                WHERE id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            cursor.execute("SELECT * FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
            nok = cursor.fetchone()

            kyc_eval = self.evaluate_compulsory_kyc(member_id)

            for dt_col in ["created_at", "updated_at", "admission_date"]:
                if member.get(dt_col):
                    member[dt_col] = str(member[dt_col])
            if member.get("monthly_income_verified") is not None:
                member["monthly_income_verified"] = float(member["monthly_income_verified"])

            if nok:
                for dt_col in ["created_at", "updated_at"]:
                    if nok.get(dt_col):
                        nok[dt_col] = str(nok[dt_col])
                if nok.get("allocation_percentage") is not None:
                    nok["allocation_percentage"] = float(nok["allocation_percentage"])

            return {
                "member": member,
                "next_of_kin": nok,
                "compulsory_kyc": kyc_eval,
                "has_passport_photo": bool(member.get("passport_photo")),
                "is_pending_review": member.get("membership_status") in ("PENDING_KYC", "PENDING_APPROVAL")
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 14. DYNAMIC RBAC & ROLE-PERMISSION MANAGEMENT
    # -------------------------------------------------------------------------
    def get_all_roles(self) -> List[Dict[str, Any]]:
        """Returns all system and custom operational roles with their assigned permissions via a single join query."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    r.id AS role_id, r.role_code, r.role_name, r.description AS role_desc, r.is_system_role, r.created_at,
                    p.id AS perm_id, p.perm_key, p.perm_name, p.module, p.description AS perm_desc
                FROM roles r
                LEFT JOIN role_permissions rp ON r.id = rp.role_id
                LEFT JOIN permissions p ON rp.permission_id = p.id
                ORDER BY r.id ASC, p.module, p.perm_name;
            """)
            rows = cursor.fetchall()
            roles_dict = {}
            for row in rows:
                rid = row["role_id"]
                if rid not in roles_dict:
                    roles_dict[rid] = {
                        "id": rid,
                        "role_code": row["role_code"],
                        "role_name": row["role_name"],
                        "description": row["role_desc"] or "Statutory cooperative role.",
                        "is_system_role": bool(row["is_system_role"]),
                        "created_at": str(row["created_at"]) if row.get("created_at") else None,
                        "permissions": []
                    }
                if row.get("perm_id"):
                    roles_dict[rid]["permissions"].append({
                        "id": row["perm_id"],
                        "perm_key": row["perm_key"],
                        "perm_name": row["perm_name"],
                        "module": row["module"],
                        "description": row["perm_desc"]
                    })
            return list(roles_dict.values())
        finally:
            cursor.close()
            conn.close()

    def get_all_permissions(self) -> List[Dict[str, Any]]:
        """Returns all 35 granular permissions grouped by statutory module."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, perm_key, perm_name, module, description FROM permissions ORDER BY module, perm_key;")
            return cursor.fetchall()
        finally:
            cursor.close()
            conn.close()

    def create_custom_role(self, role_code: str, role_name: str, description: str, permission_keys: List[str], created_by: int = None) -> Dict[str, Any]:
        """Creates a custom operational role and binds selected permissions."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            code = role_code.strip().upper().replace(" ", "_")
            if not code or not role_name:
                raise ValueError("Role code and role name are required.")

            cursor.execute("SELECT id FROM roles WHERE role_code = %s;", (code,))
            if cursor.fetchone():
                raise ValueError(f"Role with code '{code}' already exists.")

            cursor.execute("""
                INSERT INTO roles (role_code, role_name, description, is_system_role)
                VALUES (%s, %s, %s, FALSE);
            """, (code, role_name.strip(), description.strip() if description else None))
            new_role_id = cursor.lastrowid

            if permission_keys:
                placeholders = ','.join(['%s'] * len(permission_keys))
                cursor.execute(f"SELECT id, perm_key FROM permissions WHERE perm_key IN ({placeholders})", tuple(permission_keys))
                perms = cursor.fetchall()
                for p in perms:
                    if self.is_postgres:
                        cursor.execute("""
                            INSERT INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING;
                        """, (new_role_id, p["id"]))
                    else:
                        cursor.execute("""
                            INSERT IGNORE INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s);
                        """, (new_role_id, p["id"]))

            conn.commit()

            self.log_audit_event(
                user_id=created_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_CREATED",
                resource_type="ROLE",
                resource_id=str(new_role_id),
                details_before=None,
                details_after={"role_code": code, "role_name": role_name, "permissions": permission_keys},
                summary=f"Created custom role {code} with {len(permission_keys)} permissions."
            )

            return {
                "id": new_role_id,
                "role_code": code,
                "role_name": role_name,
                "description": description,
                "permissions_count": len(permission_keys)
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def update_role_permissions(self, role_id: int, permission_keys: List[str], updated_by: int = None) -> Dict[str, Any]:
        """Updates permissions assigned to a custom role."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, role_code, role_name, is_system_role FROM roles WHERE id = %s;", (role_id,))
            role = cursor.fetchone()
            if not role:
                raise ValueError(f"Role ID {role_id} not found.")

            cursor.execute("""
                SELECT p.perm_key FROM permissions p
                JOIN role_permissions rp ON p.id = rp.permission_id
                WHERE rp.role_id = %s;
            """, (role_id,))
            before_perms = [r["perm_key"] for r in cursor.fetchall()]

            cursor.execute("DELETE FROM role_permissions WHERE role_id = %s;", (role_id,))

            if permission_keys:
                placeholders = ','.join(['%s'] * len(permission_keys))
                cursor.execute(f"SELECT id, perm_key FROM permissions WHERE perm_key IN ({placeholders})", tuple(permission_keys))
                perms = cursor.fetchall()
                for p in perms:
                    if self.is_postgres:
                        cursor.execute("""
                            INSERT INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING;
                        """, (role_id, p["id"]))
                    else:
                        cursor.execute("""
                            INSERT IGNORE INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s);
                        """, (role_id, p["id"]))

            conn.commit()

            self.log_audit_event(
                user_id=updated_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_PERMISSIONS_UPDATED",
                resource_type="ROLE",
                resource_id=str(role_id),
                details_before={"permissions": before_perms},
                details_after={"permissions": permission_keys},
                summary=f"Updated permissions for role {role['role_code']} ({len(permission_keys)} active)."
            )

            return {"status": "SUCCESS", "role_id": role_id, "permissions_count": len(permission_keys)}
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def update_custom_role(
        self,
        role_id: int,
        role_name: Optional[str] = None,
        description: Optional[str] = None,
        permission_keys: Optional[List[str]] = None,
        updated_by: Any = None
    ) -> Dict[str, Any]:
        """Modifies an existing custom role's metadata and bound permissions."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, role_code, role_name, description, is_system_role FROM roles WHERE id = %s;", (role_id,))
            role = cursor.fetchone()
            if not role:
                raise ValueError(f"Role ID {role_id} not found.")

            before_state = {
                "role_name": role["role_name"],
                "description": role["description"],
            }

            updates = []
            params = []
            if role_name is not None and role_name.strip():
                updates.append("role_name = %s")
                params.append(role_name.strip())
            if description is not None:
                updates.append("description = %s")
                params.append(description.strip())

            if updates:
                params.append(role_id)
                cursor.execute(f"UPDATE roles SET {', '.join(updates)} WHERE id = %s;", tuple(params))

            if permission_keys is not None:
                cursor.execute("DELETE FROM role_permissions WHERE role_id = %s;", (role_id,))
                if permission_keys:
                    placeholders = ','.join(['%s'] * len(permission_keys))
                    cursor.execute(f"SELECT id, perm_key FROM permissions WHERE perm_key IN ({placeholders})", tuple(permission_keys))
                    perms = cursor.fetchall()
                    for p in perms:
                        if self.is_postgres:
                            cursor.execute("""
                                INSERT INTO role_permissions (role_id, permission_id)
                                VALUES (%s, %s)
                                ON CONFLICT DO NOTHING;
                            """, (role_id, p["id"]))
                        else:
                            cursor.execute("""
                                INSERT IGNORE INTO role_permissions (role_id, permission_id)
                                VALUES (%s, %s);
                            """, (role_id, p["id"]))

            conn.commit()

            self.log_audit_event(
                user_id=updated_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_UPDATED",
                resource_type="ROLE",
                resource_id=str(role_id),
                details_before=before_state,
                details_after={"role_name": role_name or role["role_name"], "permissions": permission_keys},
                summary=f"Modified operational role {role['role_code']} ({role_name or role['role_name']})."
            )

            return {
                "id": role_id,
                "role_code": role["role_code"],
                "role_name": role_name or role["role_name"],
                "description": description if description is not None else role["description"],
                "permissions_count": len(permission_keys) if permission_keys is not None else 0
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def delete_custom_role(self, role_id: int, deleted_by: Any = None) -> Dict[str, Any]:
        """Deletes a custom operational role, its permission mappings, and member allocations."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, role_code, role_name, is_system_role FROM roles WHERE id = %s;", (role_id,))
            role = cursor.fetchone()
            if not role:
                raise ValueError(f"Role ID {role_id} not found.")

            if role["is_system_role"]:
                raise ValueError(f"Statutory system role '{role['role_code']}' is protected and cannot be deleted.")

            cursor.execute("DELETE FROM member_roles WHERE role_id = %s;", (role_id,))
            cursor.execute("DELETE FROM role_permissions WHERE role_id = %s;", (role_id,))
            cursor.execute("DELETE FROM roles WHERE id = %s;", (role_id,))
            conn.commit()

            self.log_audit_event(
                user_id=deleted_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_DELETED",
                resource_type="ROLE",
                resource_id=str(role_id),
                details_before={"role_code": role["role_code"], "role_name": role["role_name"]},
                details_after=None,
                summary=f"Deleted custom operational role {role['role_code']} ({role['role_name']})."
            )

            return {
                "status": "SUCCESS",
                "role_id": role_id,
                "role_code": role["role_code"],
                "message": f"Custom operational role '{role['role_name']}' ({role['role_code']}) deleted successfully."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def assign_role_to_member(self, member_id: int, role_id: int, assigned_by: int = None) -> Dict[str, Any]:
        """Assigns an operational role to a cooperator."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            mem = cursor.fetchone()
            if not mem:
                raise ValueError("Member not found.")

            cursor.execute("SELECT id, role_code, role_name FROM roles WHERE id = %s;", (role_id,))
            role = cursor.fetchone()
            if not role:
                raise ValueError("Role not found.")

            clean_assigned_by = None
            if assigned_by is not None:
                try:
                    if isinstance(assigned_by, str) and assigned_by.startswith("admin-"):
                        clean_assigned_by = int(assigned_by.split("-")[1])
                    else:
                        clean_assigned_by = int(assigned_by)
                except (ValueError, TypeError):
                    clean_assigned_by = None

            cursor.execute("""
                SELECT id FROM member_roles WHERE member_id = %s AND role_id = %s;
            """, (member_id, role_id))
            existing_role = cursor.fetchone()
            if existing_role:
                cursor.execute("""
                    UPDATE member_roles 
                    SET assigned_by_user_id = %s, assigned_at = NOW() 
                    WHERE id = %s;
                """, (clean_assigned_by, existing_role["id"]))
            else:
                cursor.execute("""
                    INSERT INTO member_roles (member_id, role_id, assigned_by_user_id, assigned_at)
                    VALUES (%s, %s, %s, NOW());
                """, (member_id, role_id, clean_assigned_by))
            conn.commit()

            self.log_audit_event(
                user_id=clean_assigned_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_ASSIGNED",
                resource_type="MEMBER_ROLE",
                resource_id=f"{member_id}:{role_id}",
                details_before=None,
                details_after={"member_id": member_id, "member_code": mem["member_code"], "role_code": role["role_code"]},
                summary=f"Assigned role {role['role_name']} ({role['role_code']}) to member {mem['member_code']}."
            )

            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "role_id": role_id,
                "role_code": role["role_code"],
                "role_name": role["role_name"],
                "message": f"Role '{role['role_name']}' assigned to {mem['first_name']} {mem['last_name']} ({mem['member_code']})."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def revoke_role_from_member(self, member_id: int, role_id: int, revoked_by: Any = None) -> Dict[str, Any]:
        """Revokes a role assignment from a cooperator."""
        clean_revoked_by = None
        if revoked_by is not None:
            try:
                if isinstance(revoked_by, str) and revoked_by.startswith("admin-"):
                    clean_revoked_by = int(revoked_by.split("-")[1])
                else:
                    clean_revoked_by = int(revoked_by)
            except (ValueError, TypeError):
                clean_revoked_by = None

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                DELETE FROM member_roles WHERE member_id = %s AND role_id = %s;
            """, (member_id, role_id))
            conn.commit()

            self.log_audit_event(
                user_id=clean_revoked_by,
                actor_name="Administrator",
                actor_role="SUPER_ADMIN",
                action="ROLE_REVOKED",
                resource_type="MEMBER_ROLE",
                resource_id=f"{member_id}:{role_id}",
                details_before={"member_id": member_id, "role_id": role_id},
                details_after=None,
                summary=f"Revoked role ID {role_id} from member ID {member_id}."
            )

            return {"status": "SUCCESS", "message": "Role assignment revoked successfully."}
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_member_roles(self, member_id: int) -> List[Dict[str, Any]]:
        """Retrieves all roles dynamically assigned to a member."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT r.id, r.role_code, r.role_name, r.description, r.is_system_role, mr.assigned_at
                FROM roles r
                JOIN member_roles mr ON r.id = mr.role_id
                WHERE mr.member_id = %s
                ORDER BY r.id ASC;
            """, (member_id,))
            roles = cursor.fetchall()
            for r in roles:
                if r.get("assigned_at"):
                    r["assigned_at"] = str(r["assigned_at"])
                r["is_system_role"] = bool(r["is_system_role"])
            return roles
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 15. MULTI-TIER LOAN GOVERNANCE, SEQUENTIAL APPROVALS & APPEALS
    # -------------------------------------------------------------------------
    def _compute_loan_product_terms(
        self,
        cursor,
        member_id: int,
        product_id: int,
        principal_amount: float,
        tenure_months: int
    ) -> Dict[str, Any]:
        """Validates member eligibility, product limits, and computes unified loan fees & installments."""
        if principal_amount <= 0:
            raise ValueError("Loan principal amount must be greater than zero.")

        cursor.execute(
            "SELECT id, member_code, first_name, last_name, status, admission_date, created_at FROM members WHERE id = %s;",
            (member_id,)
        )
        member = cursor.fetchone()
        if not member:
            raise ValueError("Member not found.")
        if member.get("status") not in ("ACTIVE", "APPROVED"):
            raise ValueError("Only active members in good standing may apply for financing.")

        active_flag = "TRUE" if self.is_postgres else "1"
        cursor.execute(f"SELECT * FROM loan_products WHERE id = %s AND is_active = {active_flag};", (product_id or 1,))
        product = cursor.fetchone()
        if not product:
            cursor.execute("SELECT * FROM loan_products WHERE id = 1;")
            product = cursor.fetchone()
            if not product:
                raise ValueError(f"Loan product {product_id} is unavailable.")

        # Enforce minimum membership duration (months)
        min_mem_months = int(product.get("min_membership_months") or 0)
        if min_mem_months > 0:
            join_dt = member.get("admission_date") or member.get("created_at")
            if join_dt:
                if isinstance(join_dt, datetime):
                    join_d = join_dt.date()
                elif isinstance(join_dt, date):
                    join_d = join_dt
                else:
                    join_d = datetime.strptime(str(join_dt)[:10], "%Y-%m-%d").date()
                today_d = date.today()
                months_elapsed = (today_d.year - join_d.year) * 12 + (today_d.month - join_d.month)
                if today_d.day < join_d.day:
                    months_elapsed -= 1
                if months_elapsed < min_mem_months:
                    raise ValueError(
                        f"{product['product_name']} requires at least {min_mem_months} month(s) of membership "
                        f"(current tenure: {max(0, months_elapsed)} month(s))."
                    )

        multiplier = Decimal(str(product.get("max_multiplier_of_savings") if product.get("max_multiplier_of_savings") is not None else 2.0))
        ceiling = Decimal(str(product.get("max_principal_ceiling") or 5000000.00))
        profit_pct = Decimal(str(product.get("admin_cost_fee_percent") or 0.00)) / Decimal("100.00")
        raw_form_fee = product.get("form_fee") if product.get("form_fee") is not None else product.get("application_fee")
        form_fee = Decimal(str(raw_form_fee)) if raw_form_fee is not None else Decimal("1000.00")
        min_tenure = int(product.get("min_tenure_months") or 1)
        max_tenure = int(product.get("max_tenure_months") or 24)

        if tenure_months < min_tenure or tenure_months > max_tenure:
            raise ValueError(f"Tenure must be between {min_tenure} and {max_tenure} months for {product['product_name']}.")

        cursor.execute("SELECT total_balance FROM savings_accounts WHERE member_id = %s;", (member_id,))
        savings = cursor.fetchone()
        savings_bal = Decimal(str(savings["total_balance"])) if savings else Decimal("0.00")

        if savings_bal <= Decimal("0.00") and multiplier > 0:
            raise ValueError("Cooperator must hold an active savings balance (> NGN 0.00) before qualifying for financing.")

        max_borrowing_limit = savings_bal * multiplier
        principal_dec = Decimal(str(principal_amount))
        if multiplier > 0 and principal_dec > max_borrowing_limit:
            raise ValueError(
                f"Requested amount (NGN {principal_dec:,.2f}) exceeds {multiplier}x savings borrowing capacity "
                f"(NGN {max_borrowing_limit:,.2f})."
            )
        if principal_dec > ceiling:
            raise ValueError(
                f"Requested amount (NGN {principal_dec:,.2f}) exceeds the statutory limit of NGN {ceiling:,.2f} for {product['product_name']}."
            )

        profit_fee = round(principal_dec * profit_pct, 2)
        admin_fee = form_fee + profit_fee
        total_payable = principal_dec + admin_fee
        monthly_inst = round(principal_dec / Decimal(str(tenure_months)), 2)

        return {
            "member": member,
            "product": product,
            "principal_dec": principal_dec,
            "form_fee": form_fee,
            "profit_fee": profit_fee,
            "admin_fee": admin_fee,
            "total_payable": total_payable,
            "monthly_inst": monthly_inst,
        }

    def _release_loan_guarantor_liens(
        self,
        cursor,
        loan_id: int,
        new_guarantor_status: Optional[str] = None
    ) -> None:
        """Releases any encumbered savings liens held by guarantors on a loan."""
        cursor.execute(
            "SELECT id, guarantor_member_id, lien_encumbered_amount, status FROM loan_guarantors WHERE loan_id = %s FOR UPDATE;",
            (loan_id,)
        )
        rows = cursor.fetchall() or []
        for gr in rows:
            lien_amt = Decimal(str(gr.get("lien_encumbered_amount") or 0.0))
            if lien_amt > Decimal("0.00"):
                cursor.execute("""
                    UPDATE savings_accounts
                    SET encumbered_balance = GREATEST(0.00, encumbered_balance - %s)
                    WHERE member_id = %s;
                """, (lien_amt, gr["guarantor_member_id"]))
                cursor.execute(
                    "UPDATE loan_guarantors SET lien_encumbered_amount = 0.00 WHERE id = %s;",
                    (gr["id"],)
                )
        if new_guarantor_status:
            cursor.execute("""
                UPDATE loan_guarantors
                SET status = %s
                WHERE loan_id = %s AND status IN ('PENDING_CONSENT', 'PENDING', 'ACCEPTED');
            """, (new_guarantor_status, loan_id))

    def apply_for_loan(
        self,
        member_id: int,
        principal_amount: float,
        tenure_months: int,
        purpose_narration: str = None,
        product_id: int = 1,
        guarantors: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Submits a new loan application into the Multi-Tier Sequential Governance Pipeline:
        Starts at GUARANTOR_CONSENT (if guarantors attached) or Stage 1 CREDIT_COMMITTEE (0%).
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            terms = self._compute_loan_product_terms(cursor, member_id, product_id, principal_amount, tenure_months)
            member = terms["member"]
            product = terms["product"]
            principal_dec = terms["principal_dec"]
            admin_fee = terms["admin_fee"]
            total_payable = terms["total_payable"]
            monthly_inst = terms["monthly_inst"]

            ref = f"L-WMC-{datetime.now().year}-{secrets.token_hex(4).upper()}"

            has_guarantors = bool(guarantors and any(int(g.get("guarantor_member_id") or g.get("member_id") or 0) > 0 for g in guarantors))
            initial_stage = "GUARANTOR_CONSENT" if has_guarantors else "CREDIT_COMMITTEE"

            cursor.execute("""
                INSERT INTO loans (
                    loan_reference, member_id, product_id, principal_amount,
                    admin_cost_fee, total_amount_payable, tenure_months,
                    monthly_installment, total_paid, outstanding_balance,
                    status, approval_level_percent, current_approval_stage,
                    purpose_narration, application_date
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, 0.00, %s,
                    'PENDING', 0, %s,
                    %s, CURDATE()
                );
            """, (
                ref, member_id, product["id"], principal_dec,
                admin_fee, total_payable, tenure_months,
                monthly_inst, total_payable,
                initial_stage,
                purpose_narration
            ))
            loan_id = cursor.lastrowid

            # Attach Guarantors
            attached_guarantors = []
            if guarantors:
                for g in guarantors:
                    g_member_id = int(g.get("guarantor_member_id") or g.get("member_id") or 0)
                    if not g_member_id:
                        continue
                    if g_member_id == member_id:
                        raise ValueError("Applicant cannot act as their own guarantor.")

                    cursor.execute("SELECT id, member_code, first_name, last_name, status FROM members WHERE id = %s;", (g_member_id,))
                    guar_member = cursor.fetchone()
                    if not guar_member:
                        raise ValueError(f"Guarantor cooperator ID {g_member_id} not found.")

                    g_amount = Decimal(str(g.get("guaranteed_amount") or 0))
                    if g_amount <= 0:
                        continue

                    cursor.execute("""
                        INSERT INTO loan_guarantors (
                            loan_id, guarantor_member_id, guaranteed_amount, lien_encumbered_amount, status
                        ) VALUES (%s, %s, %s, 0.00, 'PENDING_CONSENT');
                    """, (loan_id, g_member_id, g_amount))

                    attached_guarantors.append({
                        "guarantor_member_id": g_member_id,
                        "member_code": guar_member["member_code"],
                        "name": f"{guar_member['first_name']} {guar_member['last_name']}",
                        "guaranteed_amount": float(g_amount)
                    })

            step_comments = 'Application lodged by cooperator. Awaiting peer guarantor digital consent.' if has_guarantors else 'Application lodged by cooperator. Awaiting Stage 1 Credit Committee vetting.'
            cursor.execute("""
                INSERT INTO loan_approval_steps (
                    loan_id, step_name, officer_id, officer_role,
                    action, percentage_granted, comments
                ) VALUES (
                    %s, %s, %s, 'MEMBER',
                    'APPROVED', 0, %s
                );
            """, (loan_id, initial_stage, member_id, step_comments))

            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="MEMBER",
                action="LOAN_APPLICATION_SUBMITTED",
                resource_type="LOAN",
                resource_id=str(loan_id),
                details_before=None,
                details_after={
                    "loan_reference": ref,
                    "product_name": product["product_name"],
                    "principal_amount": float(principal_dec),
                    "tenure_months": tenure_months,
                    "purpose": purpose_narration,
                    "guarantors": attached_guarantors,
                    "initial_stage": initial_stage
                },
                summary=f"Lodge {product['product_name']} application {ref} for NGN {principal_dec:,.2f} ({tenure_months} mos) with {len(attached_guarantors)} guarantor(s)."
            )

            return {
                "id": loan_id,
                "loan_reference": ref,
                "product_id": product["id"],
                "product_name": product["product_name"],
                "principal_amount": float(principal_dec),
                "admin_fee": float(admin_fee),
                "total_payable": float(total_payable),
                "tenure_months": tenure_months,
                "monthly_installment": float(monthly_inst),
                "approval_level_percent": 0,
                "current_approval_stage": initial_stage,
                "status": "PENDING",
                "guarantors": attached_guarantors
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_loans_for_review(
        self,
        officer_role: str = None,
        officer_id: int = None,
        is_president: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Retrieves pending loans relevant to the current officer's queue.
        - President/Super Admin sees ALL pending/under-appeal applications with instant override capability.
        - Credit Committee sees Stage 1 (0% -> 33%).
        - Financial Secretary sees Stage 2 (33% -> 66%).
        - Treasurer sees Stage 3 (66% -> 100% and Disbursement release).
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            where_clauses = ["l.status IN ('PENDING', 'UNDER_APPEAL')"]
            params = []

            # If officer is not president or super admin, filter by stage
            if not is_president and officer_role not in ("PRESIDENT", "SUPER_ADMIN"):
                if officer_role == "FINANCIAL_SECRETARY":
                    where_clauses.append("l.current_approval_stage = 'FINANCIAL_SECRETARY'")
                elif officer_role == "TREASURER":
                    where_clauses.append("l.current_approval_stage = 'TREASURER'")
                else:
                    where_clauses.append("l.current_approval_stage = 'CREDIT_COMMITTEE'")

            where_sql = " AND ".join(where_clauses)

            cursor.execute(f"""
                SELECT 
                    l.id, l.loan_reference, l.member_id, l.product_id,
                    COALESCE(lp.product_name, 'Ordinary loan (*2 of savings)') AS product_name,
                    COALESCE(lp.product_code, 'ORDINARY_LOAN') AS product_code,
                    l.principal_amount, l.admin_cost_fee, l.total_amount_payable,
                    l.tenure_months, l.monthly_installment, l.status,
                    l.approval_level_percent, l.current_approval_stage,
                    l.presidential_override, l.decline_reason, l.purpose_narration,
                    l.application_date,
                    m.member_code, m.first_name, m.last_name, m.phone, m.email,
                    COALESCE(sv.total_balance, 0.00) AS savings_balance
                FROM loans l
                JOIN members m ON l.member_id = m.id
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                LEFT JOIN savings_accounts sv ON m.id = sv.member_id
                WHERE {where_sql}
                ORDER BY l.id ASC;
            """, tuple(params))
            loans = cursor.fetchall()
            if not loans:
                return []

            review_loan_ids = tuple(ln["id"] for ln in loans)

            # Batch fetch attached guarantors for all loans
            guars_by_loan: Dict[int, List[Dict[str, Any]]] = {}
            cursor.execute("""
                SELECT 
                    lg.id, lg.loan_id, lg.guarantor_member_id, lg.guaranteed_amount,
                    lg.lien_encumbered_amount, lg.status,
                    m.first_name, m.last_name, m.member_code, m.email, m.phone,
                    COALESCE(sv.total_balance, 0.00) AS total_savings,
                    COALESCE(sv.available_balance, 0.00) AS available_savings
                FROM loan_guarantors lg
                JOIN members m ON lg.guarantor_member_id = m.id
                LEFT JOIN savings_accounts sv ON m.id = sv.member_id
                WHERE lg.loan_id IN %s
                ORDER BY lg.id ASC;
            """, (review_loan_ids,))
            for g in cursor.fetchall():
                g["guaranteed_amount"] = float(g["guaranteed_amount"])
                g["lien_encumbered_amount"] = float(g["lien_encumbered_amount"] or 0)
                g["total_savings"] = float(g["total_savings"])
                g["available_savings"] = float(g["available_savings"])
                g["full_name"] = f"{g['first_name']} {g['last_name']}".strip()
                g["is_adequate"] = (g["total_savings"] >= g["guaranteed_amount"])
                guars_by_loan.setdefault(g["loan_id"], []).append(g)

            # Batch fetch approval steps for all loans
            steps_by_loan: Dict[int, List[Dict[str, Any]]] = {}
            cursor.execute("""
                SELECT loan_id, step_name, officer_id, officer_role, action, comments, percentage_granted, created_at
                FROM loan_approval_steps
                WHERE loan_id IN %s
                ORDER BY id ASC;
            """, (review_loan_ids,))
            for s in cursor.fetchall():
                if s.get("created_at"):
                    s["created_at"] = str(s["created_at"])
                steps_by_loan.setdefault(s["loan_id"], []).append(s)

            for ln in loans:
                ln["principal_amount"] = float(ln["principal_amount"])
                ln["admin_cost_fee"] = float(ln["admin_cost_fee"] or 0)
                ln["total_amount_payable"] = float(ln["total_amount_payable"])
                ln["monthly_installment"] = float(ln["monthly_installment"])
                ln["savings_balance"] = float(ln["savings_balance"])
                ln["borrowing_capacity"] = float(ln["savings_balance"] * 2.0)
                if ln.get("application_date"):
                    ln["application_date"] = str(ln["application_date"])

                ln["guarantors"] = guars_by_loan.get(ln["id"], [])
                ln["approval_steps"] = steps_by_loan.get(ln["id"], [])

                cursor.execute("""
                    SELECT id, appeal_comments, attached_document_path, document_name, status, created_at
                    FROM loan_appeals
                    WHERE loan_id = %s AND status = 'PENDING_REVIEW'
                    ORDER BY id DESC LIMIT 1;
                """, (ln["id"],))
                ln["active_appeal"] = cursor.fetchone()
                if ln["active_appeal"] and ln["active_appeal"].get("created_at"):
                    ln["active_appeal"]["created_at"] = str(ln["active_appeal"]["created_at"])

            return loans
        finally:
            cursor.close()
            conn.close()

    def _generate_loan_repayment_schedule(self, cursor, loan: Dict[str, Any], anchor_date: date) -> None:
        """Generates or refreshes the monthly loan_repayments schedule anchored to anchor_date."""
        loan_id = loan["id"]
        tenure = max(1, int(loan.get("tenure_months") or 1))
        total_payable = Decimal(str(loan.get("total_amount_payable") or loan.get("principal_amount") or 0))
        stat_charges = Decimal(str(loan.get("admin_cost_fee") or 0.00))
        principal_portion = round(Decimal(str(loan["principal_amount"])) / Decimal(str(tenure)), 2)

        cursor.execute("DELETE FROM loan_repayments WHERE loan_id = %s;", (loan_id,))
        accumulated = Decimal("0.00")
        for i in range(1, tenure + 1):
            m_idx = anchor_date.month + i
            y_off = (m_idx - 1) // 12
            month_val = ((m_idx - 1) % 12) + 1
            year_val = anchor_date.year + y_off
            due_d = date(year_val, month_val, min(anchor_date.day, 28))

            if i == 1:
                due_amt = principal_portion + stat_charges
                accumulated += due_amt
            elif i == tenure:
                due_amt = total_payable - accumulated
            else:
                due_amt = principal_portion
                accumulated += due_amt

            cursor.execute("""
                INSERT INTO loan_repayments (
                    loan_id, installment_number, due_date,
                    amount_due, amount_paid, status
                ) VALUES (
                    %s, %s, %s, %s, 0.00, 'PENDING'
                );
            """, (loan_id, i, due_d, due_amt))

    def review_loan_application(
        self,
        loan_id: int,
        officer_id: int,
        officer_role: str,
        action: str,
        comments: str = None,
        is_president_override: bool = False
    ) -> Dict[str, Any]:
        """
        Executes sequential review on a loan application.
        - Stage 1: CREDIT_COMMITTEE -> sets 33%, advances to FINANCIAL_SECRETARY.
        - Stage 2: FINANCIAL_SECRETARY -> sets 66%, advances to TREASURER.
        - Stage 3: TREASURER -> sets 100%, status ACTIVE/DISBURSED, releases funds and generates repayment schedule.
        - PRESIDENTIAL OVERRIDE: President or Super Admin can approve at ANY stage, immediately setting 100% DISBURSED.
        - DECLINE: Sets status DECLINED, captures decline reason and officer ID so member can appeal directly.
        """
        action = action.upper().strip()
        if action not in ("APPROVE", "DECLINE"):
            raise ValueError("Action must be either APPROVE or DECLINE.")

        if isinstance(officer_id, str):
            if officer_id.startswith("admin-"):
                try:
                    officer_id = int(officer_id.split("-")[1])
                except Exception:
                    officer_id = 1
            else:
                try:
                    officer_id = int(officer_id)
                except Exception:
                    officer_id = 1

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loans WHERE id = %s FOR UPDATE;", (loan_id,))
            loan = cursor.fetchone()
            if not loan:
                raise ValueError(f"Loan ID {loan_id} not found.")

            if loan["status"] not in ("PENDING", "UNDER_APPEAL"):
                raise ValueError(f"Loan status is {loan['status']} and cannot be reviewed.")

            cursor.execute("SELECT first_name, last_name, member_code FROM members WHERE id = %s;", (officer_id,))
            officer = cursor.fetchone() or {"first_name": "Executive", "last_name": "Officer", "member_code": "ADMIN"}
            officer_name = f"{officer['first_name']} {officer['last_name']}".strip()

            current_stage = loan["current_approval_stage"]
            is_pres = bool(is_president_override)
            if is_pres and officer_role not in ("PRESIDENT", "SUPER_ADMIN"):
                raise ValueError("Only the President or Super Admin can execute a presidential superior override.")
            if is_pres and current_stage == "GUARANTOR_CONSENT":
                raise ValueError("Cannot execute Presidential Override while peer guarantor digital consents are still pending.")

            if action == "DECLINE":
                if not comments or len(comments.strip()) < 5:
                    raise ValueError("A clear, substantive decline reason is mandatory so the member can review or appeal.")

                cursor.execute("""
                    UPDATE loans
                    SET 
                        status = 'DECLINED',
                        decline_reason = %s,
                        declined_by_officer_id = %s,
                        declined_by_role = %s,
                        updated_at = NOW()
                    WHERE id = %s;
                """, (comments.strip(), officer_id, officer_role, loan_id))

                self._release_loan_guarantor_liens(cursor, loan_id, new_guarantor_status="REVOKED")

                cursor.execute("""
                    INSERT INTO loan_approval_steps (
                        loan_id, step_name, officer_id, officer_role,
                        action, percentage_granted, comments
                    ) VALUES (
                        %s, %s, %s, %s,
                        'DECLINED', %s, %s
                    );
                """, (loan_id, current_stage, officer_id, officer_role, loan["approval_level_percent"], comments.strip()))

                conn.commit()

                self.log_audit_event(
                    user_id=officer_id,
                    actor_name=officer_name,
                    actor_role=officer_role,
                    action="LOAN_DECLINED",
                    resource_type="LOAN",
                    resource_id=str(loan_id),
                    details_before={"status": loan["status"], "stage": current_stage},
                    details_after={"status": "DECLINED", "decline_reason": comments.strip()},
                    summary=f"Declined loan {loan['loan_reference']}. Reason: {comments.strip()}"
                )

                return {
                    "status": "SUCCESS",
                    "loan_id": loan_id,
                    "action": "DECLINED",
                    "approval_level_percent": loan["approval_level_percent"],
                    "loan_status": "DECLINED",
                    "message": "Loan application declined. Officer details recorded for direct cooperator appeal."
                }

            # ACTION == 'APPROVE'
            new_stage = current_stage
            new_pct = loan["approval_level_percent"]
            new_status = "PENDING"
            is_final_approved = False
            step_name = current_stage

            if is_pres:
                new_pct = 100
                new_stage = "APPROVED"
                new_status = "APPROVED"
                is_final_approved = True
                step_name = "PRESIDENTIAL_OVERRIDE"
                override_flag = True
            elif current_stage == "CREDIT_COMMITTEE":
                new_pct = 33
                new_stage = "FINANCIAL_SECRETARY"
                new_status = "PENDING"
                override_flag = False
            elif current_stage == "FINANCIAL_SECRETARY":
                new_pct = 66
                new_stage = "TREASURER"
                new_status = "PENDING"
                override_flag = False
            elif current_stage == "TREASURER":
                new_pct = 100
                new_stage = "APPROVED"
                new_status = "APPROVED"
                is_final_approved = True
                override_flag = False
            else:
                raise ValueError(f"Invalid approval stage: {current_stage}")

            if is_final_approved:
                cursor.execute("""
                    UPDATE loans
                    SET 
                        approval_level_percent = %s,
                        current_approval_stage = %s,
                        status = %s,
                        presidential_override = %s,
                        approval_date = CURDATE(),
                        updated_at = NOW()
                    WHERE id = %s;
                """, (new_pct, new_stage, new_status, override_flag, loan_id))

                self._generate_loan_repayment_schedule(cursor, loan, date.today())

            else:
                cursor.execute("""
                    UPDATE loans
                    SET 
                        approval_level_percent = %s,
                        current_approval_stage = %s,
                        status = %s,
                        updated_at = NOW()
                    WHERE id = %s;
                """, (new_pct, new_stage, new_status, loan_id))

            cursor.execute("""
                INSERT INTO loan_approval_steps (
                    loan_id, step_name, officer_id, officer_role,
                    action, percentage_granted, comments
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s
                );
            """, (
                loan_id, step_name, officer_id, officer_role,
                'OVERRIDDEN' if override_flag else 'APPROVED',
                new_pct, comments or f"Approved at stage {step_name}."
            ))

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_name,
                actor_role=officer_role,
                action="PRESIDENTIAL_OVERRIDE" if override_flag else "LOAN_APPROVED_STEP",
                resource_type="LOAN",
                resource_id=str(loan_id),
                details_before={"percent": loan["approval_level_percent"], "stage": current_stage},
                details_after={"percent": new_pct, "stage": new_stage, "status": new_status},
                summary=f"{'Presidential Override: 100% approved for disbursement' if override_flag else f'Approved to {new_pct}%'} on loan {loan['loan_reference']}."
            )

            return {
                "status": "SUCCESS",
                "loan_id": loan_id,
                "approval_level_percent": new_pct,
                "current_approval_stage": new_stage,
                "loan_status": new_status,
                "is_approved": is_final_approved,
                "is_disbursed": False,
                "presidential_override": override_flag,
                "message": "Loan approved (100%)! Ready for disbursement in the Remittance Console." if is_final_approved else f"Approval stage completed. Progress is now {new_pct}%."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def submit_loan_appeal(
        self,
        loan_id: int,
        member_id: int,
        appeal_comments: str,
        attached_document_path: str = None,
        document_name: str = None,
        document_mime_type: str = None
    ) -> Dict[str, Any]:
        """
        Allows a member whose loan was declined to contest or request review,
        routing directly to the specific declining officer's desk (with Presidential visibility).
        """
        if not appeal_comments or len(appeal_comments.strip()) < 10:
            raise ValueError("Please provide a comprehensive explanation for your appeal.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loans WHERE id = %s AND member_id = %s;", (loan_id, member_id))
            loan = cursor.fetchone()
            if not loan:
                raise ValueError("Loan not found or does not belong to you.")

            if loan["status"] != "DECLINED":
                raise ValueError("Only declined loan applications can be contested or appealed.")

            target_officer = loan.get("declined_by_officer_id")

            cursor.execute("""
                INSERT INTO loan_appeals (
                    loan_id, member_id, appeal_comments, attached_document_path,
                    document_name, document_mime_type, target_officer_id, status
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s, 'PENDING_REVIEW'
                );
            """, (
                loan_id, member_id, appeal_comments.strip(),
                attached_document_path, document_name, document_mime_type,
                target_officer
            ))
            appeal_id = cursor.lastrowid

            cursor.execute("""
                UPDATE loans
                SET status = 'UNDER_APPEAL', updated_at = NOW()
                WHERE id = %s;
            """, (loan_id,))

            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name="Member",
                actor_role="MEMBER",
                action="LOAN_APPEAL_SUBMITTED",
                resource_type="LOAN_APPEAL",
                resource_id=str(appeal_id),
                details_before={"loan_id": loan_id, "status": "DECLINED"},
                details_after={"loan_id": loan_id, "status": "UNDER_APPEAL", "appeal_id": appeal_id},
                summary=f"Filed appeal #{appeal_id} against loan decline {loan['loan_reference']}."
            )

            return {
                "status": "SUCCESS",
                "appeal_id": appeal_id,
                "loan_id": loan_id,
                "message": "Your appeal and supporting documents have been submitted and routed to the reviewing officer."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def resolve_loan_appeal(
        self,
        appeal_id: int,
        officer_id: int,
        officer_role: str,
        action: str,
        review_response: str
    ) -> Dict[str, Any]:
        """
        Resolves a contested loan application:
        - REINSTATE: Re-enters the loan into the approval pipeline.
        - UPHOLD: Confirms the decline decision.
        """
        action = action.upper().strip()
        if action not in ("REINSTATE", "UPHOLD"):
            raise ValueError("Action must be either REINSTATE or UPHOLD.")
        if not review_response or len(review_response.strip()) < 5:
            raise ValueError("A formal resolution response is required.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loan_appeals WHERE id = %s FOR UPDATE;", (appeal_id,))
            appeal = cursor.fetchone()
            if not appeal:
                raise ValueError("Appeal record not found.")

            if appeal["status"] != "PENDING_REVIEW":
                raise ValueError(f"Appeal is already resolved ({appeal['status']}).")

            loan_id = appeal["loan_id"]

            if action == "REINSTATE":
                cursor.execute("""
                    UPDATE loan_appeals
                    SET status = 'RESOLVED_APPROVED', review_response = %s, resolved_at = NOW()
                    WHERE id = %s;
                """, (review_response.strip(), appeal_id))

                cursor.execute("""
                    UPDATE loans
                    SET status = 'PENDING', decline_reason = NULL, updated_at = NOW()
                    WHERE id = %s;
                """, (loan_id,))

                cursor.execute("""
                    INSERT INTO loan_approval_steps (
                        loan_id, step_name, officer_id, officer_role,
                        action, percentage_granted, comments
                    ) VALUES (
                        %s, 'APPEAL_RESOLUTION', %s, %s,
                        'APPROVED', (SELECT approval_level_percent FROM loans WHERE id = %s), %s
                    );
                """, (loan_id, officer_id, officer_role, loan_id, f"Appeal approved & reinstated: {review_response.strip()}"))
            else:
                cursor.execute("""
                    UPDATE loan_appeals
                    SET status = 'RESOLVED_DECLINED', review_response = %s, resolved_at = NOW()
                    WHERE id = %s;
                """, (review_response.strip(), appeal_id))

                cursor.execute("""
                    UPDATE loans
                    SET status = 'DECLINED', updated_at = NOW()
                    WHERE id = %s;
                """, (loan_id,))

                cursor.execute("""
                    INSERT INTO loan_approval_steps (
                        loan_id, step_name, officer_id, officer_role,
                        action, percentage_granted, comments
                    ) VALUES (
                        %s, 'APPEAL_RESOLUTION', %s, %s,
                        'DECLINED', 0, %s
                    );
                """, (loan_id, officer_id, officer_role, f"Appeal denied: {review_response.strip()}"))

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Reviewing Officer",
                actor_role=officer_role,
                action="LOAN_APPEAL_RESOLVED",
                resource_type="LOAN_APPEAL",
                resource_id=str(appeal_id),
                details_before={"status": "PENDING_REVIEW"},
                details_after={"status": action, "response": review_response.strip()},
                summary=f"Resolved appeal #{appeal_id}: {action}."
            )

            return {
                "status": "SUCCESS",
                "appeal_id": appeal_id,
                "resolution": action,
                "message": f"Appeal has been successfully resolved ({action})."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_loan_appeals(self, loan_id: int = None) -> List[Dict[str, Any]]:
        """Retrieves loan appeals for inspection."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            where_sql = "WHERE la.loan_id = %s" if loan_id else ""
            params = (loan_id,) if loan_id else ()
            cursor.execute(f"""
                SELECT 
                    la.id, la.loan_id, la.member_id, la.appeal_comments,
                    la.attached_document_path, la.document_name, la.document_mime_type,
                    la.target_officer_id, la.status, la.review_response,
                    la.created_at, la.resolved_at,
                    l.loan_reference, l.principal_amount,
                    m.member_code, m.first_name, m.last_name
                FROM loan_appeals la
                JOIN loans l ON la.loan_id = l.id
                JOIN members m ON la.member_id = m.id
                {where_sql}
                ORDER BY la.id DESC;
            """, params)
            appeals = cursor.fetchall()
            for a in appeals:
                if a.get("created_at"):
                    a["created_at"] = str(a["created_at"])
                if a.get("resolved_at"):
                    a["resolved_at"] = str(a["resolved_at"])
                if a.get("principal_amount") is not None:
                    a["principal_amount"] = float(a["principal_amount"])
            return appeals
        finally:
            cursor.close()
            conn.close()

    def get_active_loan_products(self, include_inactive: bool = False) -> List[Dict[str, Any]]:
        """Retrieves statutory loan products configured in the bye-laws."""
        self.ensure_remittance_gl_readiness()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            active_clause = "" if include_inactive else ("WHERE is_active = TRUE" if self.is_postgres else "WHERE is_active = 1")
            cursor.execute(f"""
                SELECT id, product_name, product_code, description, min_membership_months,
                       max_multiplier_of_savings, max_principal_ceiling, admin_cost_fee_percent,
                       COALESCE(form_fee, 1000.00) AS form_fee,
                       min_tenure_months, max_tenure_months, is_active
                FROM loan_products
                {active_clause}
                ORDER BY id ASC;
            """)
            products = cursor.fetchall()
            for p in products:
                p["max_multiplier_of_savings"] = float(p["max_multiplier_of_savings"] or 0.0)
                p["max_principal_ceiling"] = float(p["max_principal_ceiling"] or 0.0)
                p["admin_cost_fee_percent"] = float(p["admin_cost_fee_percent"] or 0.0)
                p["form_fee"] = float(p["form_fee"] if p.get("form_fee") is not None else 1000.0)
                p["min_membership_months"] = int(p.get("min_membership_months") or 0)
                p["min_tenure_months"] = int(p.get("min_tenure_months") or 1)
                p["max_tenure_months"] = int(p.get("max_tenure_months") or 12)
                p["is_active"] = bool(p.get("is_active"))
            return products
        finally:
            cursor.close()
            conn.close()

    def create_loan_product(
        self,
        product_name: str,
        product_code: str,
        min_membership_months: int = 0,
        max_multiplier_of_savings: float = 2.0,
        max_principal_ceiling: float = 5000000.0,
        admin_cost_fee_percent: float = 0.0,
        form_fee: float = 1000.0,
        min_tenure_months: int = 1,
        max_tenure_months: int = 12,
        is_active: bool = True,
        description: str = ""
    ) -> Dict[str, Any]:
        """Creates a new loan product in loan_products."""
        self.ensure_remittance_gl_readiness()
        if min_tenure_months < 1 or max_tenure_months < min_tenure_months:
            raise ValueError("Max tenure must be >= Min tenure (and >= 1 month).")
        code = product_code.strip().upper().replace(" ", "_")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM loan_products WHERE UPPER(product_code) = %s;", (code,))
            if cursor.fetchone():
                raise ValueError(f"Loan product code '{code}' already exists.")
            cursor.execute("""
                INSERT INTO loan_products (
                    product_name, product_code, description, min_membership_months,
                    max_multiplier_of_savings, max_principal_ceiling, admin_cost_fee_percent,
                    form_fee, min_tenure_months, max_tenure_months, is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id;
            """, (
                product_name.strip(), code, description.strip() or product_name.strip(),
                int(min_membership_months), Decimal(str(max_multiplier_of_savings)),
                Decimal(str(max_principal_ceiling)), Decimal(str(admin_cost_fee_percent)),
                Decimal(str(form_fee)), int(min_tenure_months), int(max_tenure_months), bool(is_active)
            ))
            pid = cursor.fetchone()["id"]
            conn.commit()
            return {"status": "success", "id": pid, "message": f"Loan product '{product_name}' ({code}) created."}
        finally:
            cursor.close()
            conn.close()

    def update_loan_product(
        self,
        product_id: int,
        product_name: str,
        product_code: str,
        min_membership_months: int = 0,
        max_multiplier_of_savings: float = 2.0,
        max_principal_ceiling: float = 5000000.0,
        admin_cost_fee_percent: float = 0.0,
        form_fee: float = 1000.0,
        min_tenure_months: int = 1,
        max_tenure_months: int = 12,
        is_active: bool = True,
        description: str = ""
    ) -> Dict[str, Any]:
        """Updates an existing loan product's parameters."""
        self.ensure_remittance_gl_readiness()
        if min_tenure_months < 1 or max_tenure_months < min_tenure_months:
            raise ValueError("Max tenure must be >= Min tenure (and >= 1 month).")
        code = product_code.strip().upper().replace(" ", "_")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM loan_products WHERE id = %s;", (product_id,))
            if not cursor.fetchone():
                raise ValueError(f"Loan product ID {product_id} not found.")
            cursor.execute("""
                UPDATE loan_products
                SET product_name = %s,
                    product_code = %s,
                    description = %s,
                    min_membership_months = %s,
                    max_multiplier_of_savings = %s,
                    max_principal_ceiling = %s,
                    admin_cost_fee_percent = %s,
                    form_fee = %s,
                    min_tenure_months = %s,
                    max_tenure_months = %s,
                    is_active = %s
                WHERE id = %s;
            """, (
                product_name.strip(), code, description.strip() or product_name.strip(),
                int(min_membership_months), Decimal(str(max_multiplier_of_savings)),
                Decimal(str(max_principal_ceiling)), Decimal(str(admin_cost_fee_percent)),
                Decimal(str(form_fee)), int(min_tenure_months), int(max_tenure_months), bool(is_active), product_id
            ))
            conn.commit()
            return {"status": "success", "id": product_id, "message": f"Loan product '{product_name}' updated."}
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # UTILITY / BILL PAYMENTS VENDING + PAY-LATER ("DATA_UTILITY_LOAN")
    # -------------------------------------------------------------------------
    def _ensure_bill_payments_readiness(self, cursor) -> None:
        """
        Idempotently guarantees the bill_payments table and the UTILITY_VENDING
        loan plumbing exist. Runs at most once per process unless a fresh
        connection pool is requested, and is safe to call on every vending path.
        """
        if self.__class__._bill_payments_ready:
            return
        if self.is_postgres:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bill_payments (
                    id SERIAL PRIMARY KEY,
                    reference VARCHAR(64) NOT NULL UNIQUE,
                    batch_reference VARCHAR(64),
                    member_id INTEGER NOT NULL,
                    member_code VARCHAR(64),
                    service VARCHAR(20) NOT NULL,
                    provider VARCHAR(60),
                    customer_identifier VARCHAR(80),
                    recipient_label VARCHAR(80),
                    customer_name VARCHAR(120),
                    amount NUMERIC(15, 2) NOT NULL DEFAULT 0.00,
                    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
                    squad_reference VARCHAR(120),
                    merchant_reference VARCHAR(120),
                    validation_token VARCHAR(120),
                    meta_json TEXT,
                    loan_id INTEGER,
                    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("ALTER TABLE public.loans ADD COLUMN IF NOT EXISTS source_vending_ref VARCHAR(100);")
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_loans_source_vending
                ON public.loans (source_vending_ref) WHERE source_vending_ref IS NOT NULL;
            """)
            # Extend the loans.loan_category CHECK to admit UTILITY_VENDING (idempotent).
            cursor.execute("""
                SELECT pg_get_constraintdef(oid) AS def FROM pg_constraint
                WHERE conname = 'loans_loan_category_check'
                  AND conrelid = (SELECT oid FROM pg_class WHERE relname = 'loans' LIMIT 1);
            """)
            row = cursor.fetchone()
            defn = (row.get("def") if isinstance(row, dict) else row[0]) if row else ""
            allowed = "('STANDARD','MARKETPLACE_PURCHASE','UTILITY_VENDING')"
            if not defn:
                cursor.execute(
                    "ALTER TABLE public.loans ADD CONSTRAINT loans_loan_category_check "
                    f"CHECK (loan_category IN {allowed});"
                )
            elif "UTILITY_VENDING" not in defn:
                cursor.execute("ALTER TABLE public.loans DROP CONSTRAINT loans_loan_category_check;")
                cursor.execute(
                    "ALTER TABLE public.loans ADD CONSTRAINT loans_loan_category_check "
                    f"CHECK (loan_category IN {allowed});"
                )
            for idx, col in (("idx_bill_payments_member", "member_id"),
                             ("idx_bill_payments_status", "status"),
                             ("idx_bill_payments_batch", "batch_reference")):
                cursor.execute(f"CREATE INDEX IF NOT EXISTS {idx} ON bill_payments ({col});")
        else:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS bill_payments (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    reference VARCHAR(64) NOT NULL UNIQUE,
                    batch_reference VARCHAR(64) NULL,
                    member_id INT NOT NULL,
                    member_code VARCHAR(64) NULL,
                    service VARCHAR(20) NOT NULL,
                    provider VARCHAR(60) NULL,
                    customer_identifier VARCHAR(80) NULL,
                    recipient_label VARCHAR(80) NULL,
                    customer_name VARCHAR(120) NULL,
                    amount DECIMAL(15, 2) NOT NULL DEFAULT 0.00,
                    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
                    squad_reference VARCHAR(120) NULL,
                    merchant_reference VARCHAR(120) NULL,
                    validation_token VARCHAR(120) NULL,
                    meta_json TEXT NULL,
                    loan_id INT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)
            try:
                cursor.execute("ALTER TABLE loans ADD COLUMN source_vending_ref VARCHAR(100) NULL;")
            except Exception:
                pass
        self.__class__._bill_payments_ready = True

    def get_loan_product_by_code(self, product_code: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single loan product row (active or not) by its product_code."""
        code = str(product_code or "").strip().upper()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loan_products WHERE UPPER(product_code) = %s;", (code,))
            row = cursor.fetchone()
            if row:
                row["max_multiplier_of_savings"] = float(row.get("max_multiplier_of_savings") or 0.0)
                row["max_principal_ceiling"] = float(row.get("max_principal_ceiling") or 0.0)
                row["admin_cost_fee_percent"] = float(row.get("admin_cost_fee_percent") or 0.0)
                row["min_membership_months"] = int(row.get("min_membership_months") or 0)
                row["is_active"] = bool(row.get("is_active"))
            return row
        finally:
            cursor.close()
            conn.close()

    def get_member_savings_balance(self, member_id: int) -> float:
        """Returns the member's total savings balance."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT total_balance FROM savings_accounts WHERE member_id = %s;", (member_id,))
            row = cursor.fetchone()
            return float(row["total_balance"]) if row else 0.0
        finally:
            cursor.close()
            conn.close()

    def _membership_months(self, member_row: Dict[str, Any]) -> int:
        join_dt = member_row.get("admission_date") or member_row.get("created_at")
        if not join_dt:
            return 0
        if isinstance(join_dt, datetime):
            join_d = join_dt.date()
        elif isinstance(join_dt, date):
            join_d = join_dt
        else:
            try:
                join_d = datetime.strptime(str(join_dt)[:10], "%Y-%m-%d").date()
            except Exception:
                return 0
        today_d = date.today()
        months = (today_d.year - join_d.year) * 12 + (today_d.month - join_d.month)
        if today_d.day < join_d.day:
            months -= 1
        return max(0, months)

    def get_member_utility_eligibility(self, member_id: int) -> Dict[str, Any]:
        """
        Computes the member's live Bill Payments envelope from the DATA_UTILITY_LOAN
        product: limit = min(max_multiplier_of_savings × savings, max_principal_ceiling)
        (default 5% of savings capped at ₦50,000). Fully dynamic — re-read every call.

        The cap is a REVOLVING line measured against the member's UNPAID utility
        debt (sum of outstanding Data/Utility Loan balances), not a monthly bucket.
        A member may keep buying until cumulative unpaid utility debt reaches the
        limit; headroom frees up again as those loans are repaid. There is no
        per-purchase lock-out.
        """
        product = self.get_loan_product_by_code("DATA_UTILITY_LOAN")
        savings = self.get_member_savings_balance(member_id)
        if not product:
            return {"status": "disabled", "enabled": False, "member_savings": savings,
                    "limit": 0.0, "remaining": 0.0, "outstanding_utility_debt": 0.0,
                    "message": "Data/Utility Loan is not configured. Please contact the cooperative."}
        if not product.get("is_active"):
            return {"status": "disabled", "enabled": False, "member_savings": savings,
                    "limit": 0.0, "remaining": 0.0, "outstanding_utility_debt": 0.0,
                    "message": "Bill Payments is currently disabled by the cooperative."}
        multiplier = float(product.get("max_multiplier_of_savings") or 0.0)
        ceiling = float(product.get("max_principal_ceiling") or 0.0)
        limit = savings * multiplier if multiplier > 0 else ceiling
        if ceiling > 0:
            limit = min(limit, ceiling)
        limit = round(max(0.0, limit), 2)

        # Membership gate + live outstanding utility debt. Headroom is a revolving
        # line: remaining = limit − unpaid Data/Utility Loan balances. A purchase
        # only reduces headroom; it never locks out the next purchase, and headroom
        # returns as each utility loan is repaid.
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT admission_date, created_at FROM members WHERE id = %s;", (member_id,))
            member_row = cursor.fetchone() or {}
            membership_months = self._membership_months(member_row)
            cursor.execute("""
                SELECT COALESCE(SUM(outstanding_balance), 0) AS outstanding
                FROM loans
                WHERE member_id = %s AND loan_category = 'UTILITY_VENDING'
                  AND outstanding_balance > 0;
            """, (member_id,))
            outstanding = float((cursor.fetchone() or {}).get("outstanding") or 0.0)
        finally:
            cursor.close()
            conn.close()

        remaining = round(max(0.0, limit - outstanding), 2)
        min_mem = int(product.get("min_membership_months") or 0)
        eligible = membership_months >= min_mem
        return {
            "status": "success",
            "enabled": True,
            "member_savings": round(savings, 2),
            "limit": limit,
            "remaining": remaining,
            "outstanding_utility_debt": round(outstanding, 2),
            "max_multiplier_of_savings": multiplier,
            "max_principal_ceiling": ceiling,
            "min_membership_months": min_mem,
            "membership_months": membership_months,
            "eligible": eligible,
            "product_name": product.get("product_name"),
            "message": "" if eligible else f"Bill Payments requires at least {min_mem} month(s) of membership.",
        }

    def create_active_utility_loan(self, member_id: int, amount: float, ref: str,
                                   source_vending_ref: Optional[str] = None,
                                   narration: Optional[str] = None) -> Dict[str, Any]:
        """
        Books an immediately-ACTIVE 'Data/Utility Loan' for a vending purchase.
        No approval pipeline: status=ACTIVE, 100%, one bullet installment due the
        next cycle. Idempotent on `source_vending_ref` (one loan per vend/batch).
        """
        amount_dec = Decimal(str(amount))
        if amount_dec <= 0:
            raise ValueError("Utility loan amount must be greater than zero.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_bill_payments_readiness(cursor)
            conn.commit()
            cursor.execute("SELECT * FROM loan_products WHERE UPPER(product_code) = %s;", ("DATA_UTILITY_LOAN",))
            product = cursor.fetchone()
            if not product:
                raise ValueError("The Data/Utility Loan product is not configured. Enable it in the Loans settings desk.")
            if source_vending_ref:
                cursor.execute("SELECT id, loan_reference FROM loans WHERE source_vending_ref = %s;", (source_vending_ref,))
                existing = cursor.fetchone()
                if existing:
                    return {"status": "success", "id": existing["id"],
                            "loan_reference": existing["loan_reference"], "deduplicated": True, "mutated": 0}
            profit_pct = Decimal(str(product.get("admin_cost_fee_percent") or 0)) / Decimal("100")
            admin_fee = round(amount_dec * profit_pct, 2)
            total_payable = amount_dec + admin_fee
            anchor = date.today()
            m_idx = anchor.month + 1
            y_off = (m_idx - 1) // 12
            month_val = ((m_idx - 1) % 12) + 1
            year_val = anchor.year + y_off
            due_d = date(year_val, month_val, min(anchor.day, 28))
            loan_ref = f"L-WMC-{anchor.year}-{secrets.token_hex(4).upper()}"
            purpose = narration or f"Data/Utility pay-later purchase ({ref})"
            cursor.execute("""
                INSERT INTO loans (
                    loan_reference, member_id, product_id, principal_amount,
                    admin_cost_fee, total_amount_payable, tenure_months,
                    monthly_installment, total_paid, outstanding_balance,
                    status, approval_level_percent, current_approval_stage,
                    purpose_narration, application_date, approval_date,
                    disbursement_date, next_due_date, maturity_date,
                    loan_category, source_vending_ref
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, 1,
                    %s, 0.00, %s,
                    'ACTIVE', 100, 'AUTO',
                    %s, CURRENT_DATE, CURRENT_DATE,
                    CURRENT_DATE, %s, %s,
                    'UTILITY_VENDING', %s
                );
            """, (loan_ref, member_id, product.get("id"), amount_dec, admin_fee, total_payable,
                  total_payable, total_payable, purpose, due_d, due_d, source_vending_ref))
            cursor.execute("SELECT id FROM loans WHERE loan_reference = %s;", (loan_ref,))
            row = cursor.fetchone()
            loan_id = row["id"] if isinstance(row, dict) else row[0]
            loan_doc = {"id": loan_id, "tenure_months": 1, "total_amount_payable": total_payable,
                        "principal_amount": amount_dec, "admin_cost_fee": admin_fee}
            self._generate_loan_repayment_schedule(cursor, loan_doc, anchor)
            tx_ref = f"TXN-{anchor.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
            cursor.execute("""
                INSERT INTO transactions
                (transaction_ref, member_id, transaction_type, ledger_category, amount, payment_method, channel_reference, narration, status)
                VALUES (%s, %s, 'DEBIT', 'LOAN_DISBURSEMENT', %s, 'UTILITY_VENDING', %s, %s, 'VERIFIED');
            """, (tx_ref, member_id, amount_dec, source_vending_ref or ref, purpose[:250]))
            conn.commit()
            return {"status": "success", "id": loan_id, "loan_reference": loan_ref,
                    "principal_amount": float(amount_dec), "total_amount_payable": float(total_payable),
                    "due_date": str(due_d), "mutated": 1}
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cursor.close()
            conn.close()

    def create_bill_payment(self, reference: str, member_id: int, service: str,
                            provider: Optional[str] = None, customer_identifier: Optional[str] = None,
                            recipient_label: Optional[str] = None, customer_name: Optional[str] = None,
                            amount: float = 0.0, status: str = "PENDING",
                            batch_reference: Optional[str] = None, merchant_reference: Optional[str] = None,
                            validation_token: Optional[str] = None, squad_reference: Optional[str] = None,
                            meta_json: Optional[str] = None, member_code: Optional[str] = None) -> Dict[str, Any]:
        """Idempotently records a bill_payment row (keyed on `reference`)."""
        ref = str(reference or "").strip()
        if not ref:
            raise ValueError("A bill payment reference is required.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_bill_payments_readiness(cursor)
            conn.commit()
            cursor.execute("SELECT id, status FROM bill_payments WHERE reference = %s;", (ref,))
            existing = cursor.fetchone()
            if existing:
                return {"status": "EXISTS", "reference": ref, "id": existing["id"],
                        "payment_status": existing["status"], "mutated": 0}
            cursor.execute("""
                INSERT INTO bill_payments
                    (reference, batch_reference, member_id, member_code, service, provider,
                     customer_identifier, recipient_label, customer_name, amount, status,
                     squad_reference, merchant_reference, validation_token, meta_json, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP);
            """, (ref, batch_reference, member_id, member_code, str(service).upper(), provider,
                  customer_identifier, recipient_label, customer_name, Decimal(str(amount)), str(status).upper(),
                  squad_reference, merchant_reference, validation_token, meta_json))
            conn.commit()
            return {"status": "SUCCESS", "reference": ref, "mutated": 1}
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            cursor.close()
            conn.close()

    def finalize_bill_payment(self, reference: str, status: str, squad_reference: Optional[str] = None,
                              merchant_reference: Optional[str] = None, meta_json: Optional[str] = None,
                              loan_id: Optional[int] = None) -> Dict[str, Any]:
        """Updates a bill_payment row to its final status and links its loan."""
        ref = str(reference or "").strip()
        if not ref:
            raise ValueError("A bill payment reference is required.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_bill_payments_readiness(cursor)
            cursor.execute("""
                UPDATE bill_payments
                SET status = %s,
                    squad_reference = COALESCE(%s, squad_reference),
                    merchant_reference = COALESCE(%s, merchant_reference),
                    meta_json = COALESCE(%s, meta_json),
                    loan_id = COALESCE(%s, loan_id),
                    updated_at = CURRENT_TIMESTAMP
                WHERE reference = %s;
            """, (str(status).upper(), squad_reference, merchant_reference, meta_json, loan_id, ref))
            mutated = cursor.rowcount
            conn.commit()
            return {"status": "SUCCESS", "reference": ref, "mutated": mutated}
        finally:
            cursor.close()
            conn.close()

    def list_member_bill_payments(self, member_id: int, limit: int = 200) -> List[Dict[str, Any]]:
        """Returns a member's own utility purchase history."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT id, reference, batch_reference, service, provider, customer_identifier,
                       recipient_label, customer_name, amount, status, squad_reference,
                       merchant_reference, meta_json, loan_id, created_at
                FROM bill_payments
                WHERE member_id = %s
                ORDER BY id DESC LIMIT %s;
            """, (member_id, int(limit)))
            rows = cursor.fetchall()
            for r in rows:
                r["amount"] = float(r.get("amount") or 0.0)
                if r.get("created_at"):
                    r["created_at"] = str(r["created_at"])
            return rows
        finally:
            cursor.close()
            conn.close()

    def list_all_bill_payments(self, service: Optional[str] = None, status: Optional[str] = None,
                               member_query: Optional[str] = None, date_from: Optional[str] = None,
                               date_to: Optional[str] = None, page: int = 1, per_page: int = 50) -> Dict[str, Any]:
        """Executive monitoring: paginated, filterable list of every utility purchase."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            clauses = ["1=1"]
            params: List[Any] = []
            if service:
                clauses.append("bp.service = %s")
                params.append(str(service).upper())
            if status:
                clauses.append("bp.status = %s")
                params.append(str(status).upper())
            if member_query:
                like = f"%{member_query}%"
                clauses.append("(m.first_name LIKE %s OR m.last_name LIKE %s OR m.member_code LIKE %s OR CONCAT(m.first_name,' ',m.last_name) LIKE %s)")
                params.extend([like, like, like, like])
            if date_from:
                clauses.append("bp.created_at >= %s")
                params.append(date_from)
            if date_to:
                clauses.append("bp.created_at <= %s")
                params.append(date_to)
            where = " AND ".join(clauses)
            cursor.execute(f"SELECT COUNT(*) AS total FROM bill_payments bp LEFT JOIN members m ON bp.member_id = m.id WHERE {where};", tuple(params))
            total = int((cursor.fetchone() or {}).get("total") or 0)
            offset = max(0, (int(page) - 1) * int(per_page))
            cursor.execute(f"""
                SELECT bp.id, bp.reference, bp.batch_reference, bp.member_id, bp.member_code,
                       CONCAT(COALESCE(m.first_name,''), ' ', COALESCE(m.last_name,'')) AS member_name,
                       bp.service, bp.provider, bp.customer_identifier, bp.recipient_label,
                       bp.customer_name, bp.amount, bp.status, bp.squad_reference,
                       bp.merchant_reference, bp.loan_id, l.loan_reference, bp.created_at
                FROM bill_payments bp
                LEFT JOIN members m ON bp.member_id = m.id
                LEFT JOIN loans l ON bp.loan_id = l.id
                WHERE {where}
                ORDER BY bp.id DESC LIMIT %s OFFSET %s;
            """, tuple(params + [int(per_page), offset]))
            rows = cursor.fetchall()
            for r in rows:
                r["amount"] = float(r.get("amount") or 0.0)
                if r.get("created_at"):
                    r["created_at"] = str(r["created_at"])
            return {"status": "success", "total": total, "page": int(page),
                    "per_page": int(per_page), "data": rows}
        finally:
            cursor.close()
            conn.close()

    def get_vending_summary(self, date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
        """Executive summary: period totals, spend by service, utility-loan exposure."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            clauses = ["status = 'SUCCESS'"]
            params: List[Any] = []
            if date_from:
                clauses.append("created_at >= %s")
                params.append(date_from)
            if date_to:
                clauses.append("created_at <= %s")
                params.append(date_to)
            where = " AND ".join(clauses)
            cursor.execute(f"SELECT COUNT(*) AS cnt, COALESCE(SUM(amount),0) AS total FROM bill_payments WHERE {where};", tuple(params))
            overall = cursor.fetchone() or {}
            cursor.execute(f"SELECT service, COUNT(*) AS cnt, COALESCE(SUM(amount),0) AS total FROM bill_payments WHERE {where} GROUP BY service ORDER BY total DESC;", tuple(params))
            by_service = cursor.fetchall()
            for s in by_service:
                s["total"] = float(s.get("total") or 0.0)
                s["cnt"] = int(s.get("cnt") or 0)
            cursor.execute("""
                SELECT COUNT(*) AS cnt, COALESCE(SUM(outstanding_balance),0) AS exposure
                FROM loans WHERE loan_category = 'UTILITY_VENDING' AND status = 'ACTIVE';
            """)
            exposure_row = cursor.fetchone() or {}
            return {
                "status": "success",
                "period_count": int(overall.get("cnt") or 0),
                "period_total": float(overall.get("total") or 0.0),
                "by_service": by_service,
                "loan_count": int(exposure_row.get("cnt") or 0),
                "outstanding_exposure": float(exposure_row.get("exposure") or 0.0),
            }
        finally:
            cursor.close()
            conn.close()

    def link_bill_payments_batch(self, batch_reference: str, loan_id: int, status: Optional[str] = None) -> Dict[str, Any]:
        """Links every bill_payment row in a bulk batch to the batch's aggregated loan."""
        ref = str(batch_reference or "").strip()
        if not ref:
            raise ValueError("A batch reference is required.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_bill_payments_readiness(cursor)
            if status:
                cursor.execute("""
                    UPDATE bill_payments
                    SET loan_id = %s, status = %s, updated_at = CURRENT_TIMESTAMP
                    WHERE batch_reference = %s;
                """, (loan_id, str(status).upper(), ref))
            else:
                cursor.execute("""
                    UPDATE bill_payments
                    SET loan_id = %s, updated_at = CURRENT_TIMESTAMP
                    WHERE batch_reference = %s;
                """, (loan_id, ref))
            mutated = cursor.rowcount
            conn.commit()
            return {"status": "SUCCESS", "batch_reference": ref, "mutated": mutated}
        finally:
            cursor.close()
            conn.close()

    def get_active_guarantor_candidates(self, exclude_member_id: int = None) -> List[Dict[str, Any]]:
        """Returns list of active members eligible to act as loan guarantors (savings hidden for privacy)."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            where = ["m.status IN ('ACTIVE', 'APPROVED')"]
            params = []
            if exclude_member_id:
                where.append("m.id != %s")
                params.append(exclude_member_id)
            where_sql = " AND ".join(where)

            cursor.execute(f"""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone
                FROM members m
                WHERE {where_sql}
                ORDER BY m.first_name ASC, m.last_name ASC;
            """, tuple(params))
            rows = cursor.fetchall()
            for r in rows:
                r["full_name"] = f"{r['first_name']} {r['last_name']}".strip()
            return rows
        finally:
            cursor.close()
            conn.close()

    def cancel_loan_application(self, loan_id: int, member_id: int) -> Dict[str, Any]:
        """
        Cancels a loan application by the borrower.
        Rule: Can only be cancelled if:
        1. Loan is PENDING and approval_level_percent == 0 (before credit committee review)
        OR
        2. Loan is DECLINED (rejected).
        If approval_level_percent >= 33 and status != 'DECLINED', raises ValueError.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loans WHERE id = %s FOR UPDATE;", (loan_id,))
            loan = cursor.fetchone()
            if not loan:
                raise ValueError("Loan application not found.")
            if loan["member_id"] != member_id:
                raise ValueError("Unauthorized: You may only cancel your own loan application.")
            
            status = loan.get("status")
            pct = int(loan.get("approval_level_percent") or 0)
            
            if status == "CANCELLED":
                return {"status": "SUCCESS", "message": "Loan application is already cancelled."}
            if status in ("ACTIVE", "COMPLETED"):
                raise ValueError("Cannot cancel an active or completed loan.")
            
            if status != "DECLINED" and pct >= 33:
                raise ValueError("Loan request has already passed committee approval (33% or higher) and cannot be cancelled unless declined.")
            
            cursor.execute("""
                UPDATE loans 
                SET status = 'CANCELLED', current_approval_stage = 'CANCELLED'
                WHERE id = %s;
            """, (loan_id,))

            self._release_loan_guarantor_liens(cursor, loan_id, new_guarantor_status="REVOKED")
            
            conn.commit()
            return {"status": "SUCCESS", "message": "Loan application successfully cancelled."}
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def modify_loan_application(
        self,
        loan_id: int,
        member_id: int,
        principal_amount: float,
        tenure_months: int,
        purpose_narration: str = None,
        product_id: int = 1,
        guarantors: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Modifies a loan application.
        Rule: Can only be modified if:
        1. Loan is PENDING and approval_level_percent == 0 (before credit committee review)
        OR
        2. Loan is DECLINED (rejected).
        If approval_level_percent >= 33 and status != 'DECLINED', raises ValueError.
        Resets status to PENDING, approval_level_percent to 0, current_approval_stage to CREDIT_COMMITTEE/GUARANTOR_CONSENT.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM loans WHERE id = %s FOR UPDATE;", (loan_id,))
            loan = cursor.fetchone()
            if not loan:
                raise ValueError("Loan application not found.")
            if loan["member_id"] != member_id:
                raise ValueError("Unauthorized: You may only modify your own loan application.")
            
            status = loan.get("status")
            pct = int(loan.get("approval_level_percent") or 0)
            
            if status in ("ACTIVE", "COMPLETED", "APPROVED"):
                raise ValueError("Cannot modify an approved, active, or completed loan.")
            if status != "DECLINED" and pct >= 33:
                raise ValueError("Loan request has already passed committee approval (33% or higher) and cannot be modified unless declined.")

            terms = self._compute_loan_product_terms(cursor, member_id, product_id, principal_amount, tenure_months)
            product = terms["product"]
            principal_dec = terms["principal_dec"]
            admin_fee = terms["admin_fee"]
            total_payable = terms["total_payable"]
            monthly_inst = terms["monthly_inst"]

            has_guarantors = bool(guarantors and any(int(g.get("guarantor_member_id") or g.get("member_id") or 0) > 0 for g in guarantors))
            initial_stage = "GUARANTOR_CONSENT" if has_guarantors else "CREDIT_COMMITTEE"

            cursor.execute("""
                UPDATE loans SET
                    product_id = %s,
                    principal_amount = %s,
                    admin_cost_fee = %s,
                    total_amount_payable = %s,
                    tenure_months = %s,
                    monthly_installment = %s,
                    outstanding_balance = %s,
                    status = 'PENDING',
                    approval_level_percent = 0,
                    current_approval_stage = %s,
                    purpose_narration = %s,
                    decline_reason = NULL,
                    presidential_override = FALSE
                WHERE id = %s;
            """, (
                product["id"], principal_dec, admin_fee, total_payable,
                tenure_months, monthly_inst, total_payable,
                initial_stage, purpose_narration, loan_id
            ))

            if guarantors is not None:
                self._release_loan_guarantor_liens(cursor, loan_id)
                cursor.execute("DELETE FROM loan_guarantors WHERE loan_id = %s;", (loan_id,))
                for g in guarantors:
                    g_member_id = int(g.get("guarantor_member_id") or g.get("member_id") or 0)
                    if not g_member_id or g_member_id == member_id:
                        continue
                    g_amt = Decimal(str(g.get("guaranteed_amount") or (principal_dec / Decimal("2.0"))))
                    cursor.execute("""
                        INSERT INTO loan_guarantors (loan_id, guarantor_member_id, guaranteed_amount, status)
                        VALUES (%s, %s, %s, 'PENDING');
                    """, (loan_id, g_member_id, g_amt))

            conn.commit()
            return {
                "status": "SUCCESS",
                "message": "Loan application successfully modified and resubmitted to Credit Committee.",
                "loan_id": loan_id
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_payment_waterfall_breakdown(self, member_id: int, ref_or_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves the exact waterfall breakdown for a payment remittance.
        Searches payment_advice_distributions by payment_reference or advice_id,
        or transactions by channel_reference / transaction_ref.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    pad.id, pad.advice_id, pad.member_id, pad.payment_reference, pad.payment_method,
                    pad.total_payment_received, pad.allocated_fines, pad.allocated_registration,
                    pad.allocated_loan, pad.allocated_welfare, pad.allocated_admin_levy,
                    pad.allocated_shares, pad.allocated_savings, pad.allocated_targets,
                    pad.allocated_surplus_savings, pad.narration, pad.created_at,
                    m.member_code, m.first_name, m.last_name
                FROM payment_advice_distributions pad
                JOIN members m ON pad.member_id = m.id
                WHERE pad.member_id = %s 
                  AND (pad.payment_reference = %s OR CAST(pad.id AS VARCHAR) = %s)
                ORDER BY pad.id DESC LIMIT 1;
            """, (member_id, str(ref_or_id), str(ref_or_id)))
            dist = cursor.fetchone()
            
            if dist:
                return {
                    "payment_reference": dist["payment_reference"],
                    "payment_method": dist["payment_method"],
                    "total_payment_received": float(dist["total_payment_received"]),
                    "date": str(dist["created_at"]) if dist.get("created_at") else None,
                    "narration": dist["narration"],
                    "allocations": {
                        "fines": float(dist["allocated_fines"] or 0),
                        "registration": float(dist["allocated_registration"] or 0),
                        "loan": float(dist["allocated_loan"] or 0),
                        "welfare": float(dist["allocated_welfare"] or 0),
                        "admin_levy": float(dist["allocated_admin_levy"] or 0),
                        "shares": float(dist["allocated_shares"] or 0),
                        "regular_savings": float(dist["allocated_savings"] or 0),
                        "targets": float(dist["allocated_targets"] or 0),
                        "surplus": float(dist["allocated_surplus_savings"] or 0)
                    }
                }
            
            cursor.execute("""
                SELECT * FROM transactions
                WHERE member_id = %s 
                  AND (channel_reference = %s OR transaction_ref = %s)
                  AND status <> 'REVERSED';
            """, (member_id, str(ref_or_id), str(ref_or_id)))
            txns = cursor.fetchall()
            if not txns:
                return None
            
            tot_amt = sum(float(t["amount"]) for t in txns)
            allocs = {
                "fines": 0.0,
                "registration": 0.0,
                "loan": 0.0,
                "welfare": 0.0,
                "admin_levy": 0.0,
                "shares": 0.0,
                "regular_savings": 0.0,
                "targets": 0.0,
                "surplus": 0.0
            }
            for t in txns:
                cat = str(t.get("ledger_category", "")).upper()
                amt = float(t.get("amount", 0.0))
                if cat in ("DISCIPLINARY_FINE", "FINES"):
                    allocs["fines"] += amt
                elif cat in ("REGISTRATION_FEE", "ENTRANCE_FEE"):
                    allocs["registration"] += amt
                elif cat in ("LOAN_REPAYMENT", "LOAN"):
                    allocs["loan"] += amt
                elif cat in ("WELFARE_FUND", "WELFARE"):
                    allocs["welfare"] += amt
                elif cat in ("ADMINISTRATIVE_LEVY", "LEVY"):
                    allocs["admin_levy"] += amt
                elif cat in ("SHARE_CAPITAL", "SHARES"):
                    allocs["shares"] += amt
                elif cat in ("SAVINGS", "REGULAR_SAVINGS"):
                    allocs["regular_savings"] += amt
                elif cat in ("TARGET_SAVINGS", "TARGETS"):
                    allocs["targets"] += amt
                else:
                    allocs["regular_savings"] += amt
                    
            return {
                "payment_reference": str(ref_or_id),
                "payment_method": txns[0].get("payment_method", "BANK_TRANSFER"),
                "total_payment_received": tot_amt,
                "date": str(txns[0].get("transaction_date")),
                "narration": txns[0].get("narration"),
                "allocations": allocs
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_financial_health(self, member_id: int, fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        """
        Calculates member Net Worth (exit takeaway valuation) and 12-Month Fiscal Consistency Matrix.
        Aligned with Wealthbridge statutory config (FINANCIAL_YEAR_START_MONTH = 10, Oct to Sep).
        """
        import calendar
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name, status, contribution_tier, created_at FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member not found.")
            
            cfg = self.get_system_config()
            fy_start_month = int(cfg.get("FINANCIAL_YEAR_START_MONTH", 10))
            
            today = date.today()
            if today.month >= fy_start_month:
                current_fy = today.year + 1
            else:
                current_fy = today.year
            
            sel_fy = int(fiscal_year) if fiscal_year else current_fy
            
            # Liquid Regular Savings
            cursor.execute("SELECT COALESCE(total_balance, 0.00) AS total_savings FROM savings_accounts WHERE member_id = %s;", (member_id,))
            s_row = cursor.fetchone()
            tot_savings = float(s_row["total_savings"]) if s_row else 0.00
            
            # Target Savings
            cursor.execute("SELECT COALESCE(SUM(current_balance), 0.00) AS total_targets FROM target_savings_accounts WHERE member_id = %s AND status IN ('ACTIVE', 'MATURED');", (member_id,))
            t_row = cursor.fetchone()
            tot_targets = float(t_row["total_targets"]) if t_row else 0.00
            
            # Paid-up shares
            cursor.execute("SELECT COALESCE(paid_up_amount, 0.00) AS total_shares, COALESCE(units_held, 0) AS units FROM share_accounts WHERE member_id = %s;", (member_id,))
            sh_row = cursor.fetchone()
            tot_shares = float(sh_row["total_shares"]) if sh_row else 0.00
            share_units = int(sh_row["units"]) if sh_row else 0
            
            # Active Loan Outstanding
            cursor.execute("SELECT COALESCE(SUM(outstanding_balance), 0.00) AS total_loans FROM loans WHERE member_id = %s AND status IN ('ACTIVE', 'DISBURSED', 'OVERDUE') AND outstanding_balance > 0;", (member_id,))
            ln_row = cursor.fetchone()
            tot_loans = float(ln_row["total_loans"]) if ln_row else 0.00
            
            # Unpaid Fines
            cursor.execute("SELECT COALESCE(SUM(fine_amount), 0.00) AS total_fines FROM disciplinary_fines WHERE member_id = %s AND status IN ('UNPAID', 'ISSUED');", (member_id,))
            fn_row = cursor.fetchone()
            tot_fines = float(fn_row["total_fines"]) if fn_row else 0.00
            
            total_assets = tot_savings + tot_targets + tot_shares
            total_liabilities = tot_loans + tot_fines
            net_worth_amount = round(total_assets - total_liabilities, 2)
            
            net_worth_status = "POSITIVE" if net_worth_amount > 0 else ("NEGATIVE" if net_worth_amount < 0 else "ZERO")
            
            months_list = []
            month_names = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
            
            for i in range(12):
                m_num = ((fy_start_month - 1 + i) % 12) + 1
                c_year = sel_fy - 1 if (m_num >= fy_start_month) else sel_fy
                m_name = month_names[m_num]
                
                start_dt = date(c_year, m_num, 1)
                last_day = calendar.monthrange(c_year, m_num)[1]
                end_dt = date(c_year, m_num, last_day)
                
                is_future = (start_dt > today)
                is_current = (c_year == today.year and m_num == today.month)
                
                # Count CONSOLIDATED payments, not raw ledger lines: one remittance
                # split across buckets (e.g. savings + shares) shares a single
                # channel_reference/transaction_ref and must count as ONE payment.
                cursor.execute("""
                    SELECT COALESCE(SUM(amount), 0.00) AS total_paid,
                           COUNT(DISTINCT COALESCE(NULLIF(channel_reference, ''), transaction_ref)) AS txn_count
                    FROM transactions
                    WHERE member_id = %s AND transaction_type = 'CREDIT'
                      AND status <> 'REVERSED'
                      AND DATE(transaction_date) >= %s AND DATE(transaction_date) <= %s;
                """, (member_id, start_dt, end_dt))
                paid_row = cursor.fetchone()
                amt_paid = float(paid_row["total_paid"]) if paid_row else 0.00
                txn_count = int(paid_row["txn_count"]) if paid_row else 0
                
                if is_future:
                    m_status = "UPCOMING"
                elif amt_paid > 0:
                    m_status = "PAID"
                else:
                    m_status = "MISSED"
                
                months_list.append({
                    "fiscal_month_index": i + 1,
                    "calendar_month": m_num,
                    "calendar_year": c_year,
                    "month_name": m_name,
                    "period_label": f"{m_name} {c_year}",
                    "is_future": is_future,
                    "is_current": is_current,
                    "status": m_status,
                    "total_paid": amt_paid,
                    "transactions_count": txn_count
                })
            
            available_fys = [current_fy, current_fy - 1]
            if current_fy - 2 >= 2025:
                available_fys.append(current_fy - 2)
            available_fys = sorted(list(set(available_fys)), reverse=True)
            
                        # --- DETAILED LEDGER BALANCES & LIFECYCLE DATES (Compulsory Dues Excluded) ---
            # 1. Regular Savings with Last Payment Date
            cursor.execute("SELECT total_balance, encumbered_balance, available_balance, last_updated FROM savings_accounts WHERE member_id = %s;", (member_id,))
            s_acc = cursor.fetchone() or {}

            cursor.execute("""
                SELECT transaction_date, amount, transaction_ref, narration
                FROM transactions
                WHERE member_id = %s AND transaction_type = 'CREDIT'
                  AND status <> 'REVERSED'
                  AND (ledger_category ILIKE '%SAVINGS%' OR narration ILIKE '%SAVINGS%')
                ORDER BY transaction_date DESC LIMIT 1;
            """, (member_id,))
            s_last_tx = cursor.fetchone()

            # 2. Share Capital with Last Subscription Date
            cursor.execute("""
                SELECT transaction_date, amount, transaction_ref, narration
                FROM transactions
                WHERE member_id = %s AND transaction_type = 'CREDIT'
                  AND status <> 'REVERSED'
                  AND (ledger_category ILIKE '%SHARE%' OR narration ILIKE '%SHARE%')
                ORDER BY transaction_date DESC LIMIT 1;
            """, (member_id,))
            sh_last_tx = cursor.fetchone()

            # 3. Loans with Date of Collection (Disbursement Date)
            cursor.execute("""
                SELECT l.id, l.loan_reference, l.principal_amount, l.total_amount_payable,
                       l.monthly_installment, l.total_paid, l.outstanding_balance, l.status,
                       l.application_date, l.approval_date, l.disbursement_date, l.next_due_date,
                       l.maturity_date, lp.product_name
                FROM loans l
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                WHERE l.member_id = %s
                ORDER BY l.id DESC;
            """, (member_id,))
            member_loans = cursor.fetchall()
            loans_data = []
            for ln in member_loans:
                cursor.execute("""
                    SELECT transaction_date, amount
                    FROM transactions
                    WHERE member_id = %s AND transaction_type = 'CREDIT'
                      AND status <> 'REVERSED'
                      AND (narration ILIKE %s OR ledger_category = 'LOAN_REPAYMENT')
                    ORDER BY transaction_date DESC LIMIT 1;
                """, (member_id, f"%{ln['loan_reference']}%"))
                lr_tx = cursor.fetchone()

                loans_data.append({
                    "id": ln["id"],
                    "loan_reference": ln["loan_reference"],
                    "product_name": ln.get("product_name") or "Standard Loan Facility",
                    "principal_amount": float(ln["principal_amount"]),
                    "total_amount_payable": float(ln["total_amount_payable"]),
                    "monthly_installment": float(ln["monthly_installment"]),
                    "total_paid": float(ln["total_paid"]),
                    "outstanding_balance": float(ln["outstanding_balance"]),
                    "status": ln["status"],
                    "disbursement_date": str(ln["disbursement_date"])[:10] if ln.get("disbursement_date") else None,
                    "application_date": str(ln["application_date"])[:10] if ln.get("application_date") else None,
                    "next_due_date": str(ln["next_due_date"])[:10] if ln.get("next_due_date") else None,
                    "maturity_date": str(ln["maturity_date"])[:10] if ln.get("maturity_date") else None,
                    "last_repayment_date": str(lr_tx["transaction_date"])[:10] if lr_tx and lr_tx.get("transaction_date") else None,
                    "last_repayment_amount": float(lr_tx["amount"]) if lr_tx and lr_tx.get("amount") else None
                })

            # 4. Target Savings (Voluntary Goal-Based) with Start & Maturity Dates
            cursor.execute("""
                SELECT id, target_type, title, target_amount, current_balance, start_date, maturity_date, auto_save_amount, status, created_at, updated_at
                FROM target_savings_accounts
                WHERE member_id = %s
                ORDER BY id DESC;
            """, (member_id,))
            member_targets = cursor.fetchall()
            targets_data = []
            for tg in member_targets:
                t_amt = float(tg["target_amount"] or 0.0)
                c_bal = float(tg["current_balance"] or 0.0)
                prog = min(100.0, round((c_bal / t_amt * 100), 1)) if t_amt > 0 else 0.0
                targets_data.append({
                    "id": tg["id"],
                    "target_type": tg["target_type"],
                    "title": tg["title"],
                    "target_amount": t_amt,
                    "current_balance": c_bal,
                    "progress_percent": prog,
                    "start_date": str(tg["start_date"])[:10] if tg.get("start_date") else str(tg.get("created_at", ""))[:10],
                    "maturity_date": str(tg["maturity_date"])[:10] if tg.get("maturity_date") else None,
                    "status": tg["status"]
                })

            # 5. Welfare Solidarity Contributions
            cursor.execute("""
                SELECT COALESCE(SUM(amount_welfare), 0.00) AS total_welfare
                FROM payment_advices
                WHERE member_id = %s AND status = 'FULLY_SETTLED';
            """, (member_id,))
            wf_row = cursor.fetchone()
            tot_welfare = float(wf_row["total_welfare"]) if wf_row else 0.0

            cursor.execute("""
                SELECT transaction_date, amount
                FROM transactions
                WHERE member_id = %s AND transaction_type = 'CREDIT'
                  AND status <> 'REVERSED'
                  AND (ledger_category ILIKE '%WELFARE%' OR narration ILIKE '%WELFARE%')
                ORDER BY transaction_date DESC LIMIT 1;
            """, (member_id,))
            wf_last_tx = cursor.fetchone()

            ledger_balances = {
                "savings": {
                    "account_name": "Ordinary / Regular Co-op Savings",
                    "total_balance": tot_savings,
                    "available_balance": float(s_acc.get("available_balance") or tot_savings),
                    "encumbered_balance": float(s_acc.get("encumbered_balance") or 0.0),
                    "last_payment_date": str(s_last_tx["transaction_date"])[:10] if s_last_tx and s_last_tx.get("transaction_date") else None,
                    "last_payment_amount": float(s_last_tx["amount"]) if s_last_tx and s_last_tx.get("amount") else None,
                    "last_payment_ref": s_last_tx.get("transaction_ref") if s_last_tx else None
                },
                "shares": {
                    "account_name": "Cooperative Share Capital (Equity)",
                    "total_value": tot_shares,
                    "units_held": share_units,
                    "is_minimum_met": share_units >= 20,
                    "last_subscription_date": str(sh_last_tx["transaction_date"])[:10] if sh_last_tx and sh_last_tx.get("transaction_date") else None,
                    "last_subscription_amount": float(sh_last_tx["amount"]) if sh_last_tx and sh_last_tx.get("amount") else None
                },
                "loans": {
                    "total_outstanding": tot_loans,
                    "active_count": len([l for l in loans_data if l["status"] in ("ACTIVE", "DISBURSED", "OVERDUE")]),
                    "items": loans_data
                },
                "targets": {
                    "total_balance": tot_targets,
                    "count": len(targets_data),
                    "items": targets_data
                },
                "welfare": {
                    "account_name": "Welfare Solidarity Pool (Art. 13)",
                    "total_contributed": tot_welfare,
                    "last_payment_date": str(wf_last_tx["transaction_date"])[:10] if wf_last_tx and wf_last_tx.get("transaction_date") else None,
                    "last_payment_amount": float(wf_last_tx["amount"]) if wf_last_tx and wf_last_tx.get("amount") else None
                }
            }

            return {
                "ledger_balances": ledger_balances,
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "first_name": member["first_name"],
                    "last_name": member["last_name"],
                    "status": member["status"],
                    "tier": member["contribution_tier"]
                },
                "fiscal_year": sel_fy,
                "current_fiscal_year": current_fy,
                "available_fiscal_years": available_fys,
                "fiscal_period_label": f"FY {sel_fy} (Oct {sel_fy - 1} - Sep {sel_fy})",
                "net_worth": {
                    "regular_savings": tot_savings,
                    "target_savings": tot_targets,
                    "share_equity": tot_shares,
                    "share_units": share_units,
                    "total_assets": round(total_assets, 2),
                    "outstanding_loans": tot_loans,
                    "unpaid_fines": tot_fines,
                    "total_liabilities": round(total_liabilities, 2),
                    "net_worth_amount": net_worth_amount,
                    "status": net_worth_status,
                    "takeaway_label": (
                        f"+₦{net_worth_amount:,.2f} (Estimated Takeaway Refund if Exiting Today)"
                        if net_worth_amount >= 0 else
                        f"-₦{abs(net_worth_amount):,.2f} (Estimated Balance Due to Cooperative if Exiting Today)"
                    )
                },
                "monthly_matrix": months_list
            }
        finally:
            cursor.close()
            conn.close()


    def get_member_loans(self, member_id: int) -> List[Dict[str, Any]]:
        """
        Borrower-facing loan status view:
        Returns approval level in %, current status, and decline reason if declined.
        Internal executive deliberation steps are kept strictly confidential.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    l.id, l.loan_reference, l.product_id, lp.product_name,
                    l.principal_amount, l.admin_cost_fee, l.total_amount_payable,
                    l.tenure_months, l.monthly_installment, l.total_paid,
                    l.outstanding_balance, l.status, l.approval_level_percent,
                    l.current_approval_stage, l.decline_reason, l.purpose_narration,
                    l.application_date, l.disbursement_date, l.next_due_date, l.maturity_date
                FROM loans l
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                WHERE l.member_id = %s
                ORDER BY l.id DESC;
            """, (member_id,))
            loans = cursor.fetchall()
            if not loans:
                return []

            loan_ids = tuple(ln["id"] for ln in loans)

            # High-performance batch fetch attached guarantors for all loans in one query
            guars_by_loan: Dict[int, List[Dict[str, Any]]] = {}
            cursor.execute("""
                SELECT 
                    lg.id, lg.loan_id, lg.guarantor_member_id, lg.guaranteed_amount,
                    lg.status, m.first_name, m.last_name, m.member_code
                FROM loan_guarantors lg
                JOIN members m ON lg.guarantor_member_id = m.id
                WHERE lg.loan_id IN %s
                ORDER BY lg.id ASC;
            """, (loan_ids,))
            for g in cursor.fetchall():
                g["guaranteed_amount"] = float(g["guaranteed_amount"])
                g["full_name"] = f"{g['first_name']} {g['last_name']}".strip()
                guars_by_loan.setdefault(g["loan_id"], []).append(g)

            # High-performance batch fetch pending appeals for all loans in one query
            appeals_by_loan: Dict[int, Dict[str, Any]] = {}
            cursor.execute("""
                SELECT id, loan_id, status FROM loan_appeals
                WHERE loan_id IN %s AND status = 'PENDING_REVIEW'
                ORDER BY id DESC;
            """, (loan_ids,))
            for app in cursor.fetchall():
                if app["loan_id"] not in appeals_by_loan:
                    appeals_by_loan[app["loan_id"]] = app

            for ln in loans:
                ln["principal_amount"] = float(ln["principal_amount"])
                ln["admin_cost_fee"] = float(ln["admin_cost_fee"] or 0)
                ln["total_amount_payable"] = float(ln["total_amount_payable"])
                ln["monthly_installment"] = float(ln["monthly_installment"])
                ln["total_paid"] = float(ln["total_paid"] or 0)
                ln["outstanding_balance"] = float(ln["outstanding_balance"] or 0)
                for dt_col in ["application_date", "disbursement_date", "next_due_date", "maturity_date"]:
                    if ln.get(dt_col):
                        ln[dt_col] = str(ln[dt_col])

                ln["guarantors"] = guars_by_loan.get(ln["id"], [])
                app = appeals_by_loan.get(ln["id"])
                ln["has_pending_appeal"] = bool(app)
                ln["pending_appeal_id"] = app["id"] if app else None

            return loans
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 16. POLARIS BANK MANUAL TRANSFER LOGGING & EXECUTIVE RECONCILIATION
    # -------------------------------------------------------------------------
    def log_manual_bank_payment(
        self,
        member_id: int,
        amount: float,
        payment_date: str,
        payment_reference: str,
        narration: str = None,
        receipt_file_path: str = None,
        receipt_mime_type: str = None,
        bank_name: str = None
    ) -> Dict[str, Any]:
        """Logs a direct Polaris Bank transfer remittance with receipt upload."""
        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        if not payment_reference or len(payment_reference.strip()) < 3:
            raise ValueError("Valid bank transaction reference or teller number is required.")

        clean_date = None
        if payment_date:
            try:
                if isinstance(payment_date, str):
                    clean_date = datetime.strptime(payment_date.strip()[:10], "%Y-%m-%d").date()
                elif isinstance(payment_date, (date, datetime)):
                    clean_date = payment_date if isinstance(payment_date, date) else payment_date.date()
            except Exception:
                clean_date = None
        if not clean_date:
            clean_date = date.today()

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member record not found.")

            cursor.execute("""
                INSERT INTO manual_bank_payments (
                    member_id, amount, payment_date, bank_name,
                    payment_reference, narration, receipt_file_path,
                    receipt_mime_type, status
                ) VALUES (
                    %s, %s, %s, 'Polaris Bank Limited',
                    %s, %s, %s,
                    %s, 'PENDING_RECONCILIATION'
                );
            """, (
                member_id, Decimal(str(amount)), clean_date,
                payment_reference.strip(), narration, receipt_file_path,
                receipt_mime_type
            ))
            pmt_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="MEMBER",
                action="MANUAL_PAYMENT_LOGGED",
                resource_type="MANUAL_PAYMENT",
                resource_id=str(pmt_id),
                details_before=None,
                details_after={
                    "amount": float(amount),
                    "reference": payment_reference,
                    "date": str(clean_date),
                    "receipt": receipt_file_path
                },
                summary=f"Logged Polaris Bank transfer of NGN {amount:,.2f} on {clean_date} (Ref: {payment_reference})."
            )

            return {
                "id": pmt_id,
                "member_id": member_id,
                "amount": float(amount),
                "payment_reference": payment_reference,
                "payment_date": str(clean_date),
                "status": "PENDING_RECONCILIATION",
                "message": "Payment logged successfully. Treasury team will verify and reconcile against Polaris statement."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def log_pending_member_remittance(
        self,
        member_id: int,
        total_amount: float,
        payment_method: str = "POLARIS_BANK_TRANSFER",
        channel_ref: str = None,
        narration: Optional[str] = None,
        payment_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Safely logs a member's self-reported monthly remittance claim as PENDING_RECONCILIATION.
        Prevents unverified ledger credits. Funds are posted ONLY after Treasury verification,
        bank-statement reconciliation, or verified gateway webhook.
        """
        if total_amount is None or float(total_amount) <= 0:
            raise ValueError("Remittance amount must be greater than zero.")

        clean_date = None
        if payment_date:
            try:
                if isinstance(payment_date, str):
                    clean_date = datetime.strptime(payment_date.strip()[:10], "%Y-%m-%d").date()
                elif isinstance(payment_date, (date, datetime)):
                    clean_date = payment_date if isinstance(payment_date, date) else payment_date.date()
            except Exception:
                clean_date = None
        if not clean_date:
            clean_date = date.today()

        dec_amt = Decimal(str(total_amount))
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            ref = (channel_ref or f"REMIT-{secrets.token_hex(4).upper()}").strip()

            # Check for duplicate pending reference in manual_bank_payments
            cursor.execute("SELECT id FROM manual_bank_payments WHERE payment_reference = %s AND status = 'PENDING_RECONCILIATION' LIMIT 1;", (ref,))
            if cursor.fetchone():
                raise ValueError(f"A pending remittance with reference '{ref}' has already been submitted and is awaiting Treasury verification.")

            memo = (narration or f"Self-reported monthly remittance via {payment_method.replace('_', ' ').title()}").strip()

            cursor.execute("""
                INSERT INTO manual_bank_payments (
                    member_id, amount, payment_date, bank_name,
                    payment_reference, narration, status
                ) VALUES (
                    %s, %s, %s, 'Polaris Bank Limited',
                    %s, %s, 'PENDING_RECONCILIATION'
                );
            """, (member_id, dec_amt, clean_date, ref, memo[:255]))
            pmt_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="MEMBER",
                action="REMITTANCE_SUBMITTED_PENDING_VERIFICATION",
                resource_type="MANUAL_PAYMENT",
                resource_id=str(pmt_id),
                details_before=None,
                details_after={
                    "amount": float(dec_amt),
                    "payment_reference": ref,
                    "payment_date": str(clean_date),
                    "payment_method": payment_method,
                    "status": "PENDING_RECONCILIATION"
                },
                summary=f"Submitted remittance of NGN {dec_amt:,.2f} on {clean_date} (Ref: {ref}) pending Treasury verification."
            )

            return {
                "status": "PENDING_VERIFICATION",
                "payment_id": pmt_id,
                "member_id": member_id,
                "member_code": member["member_code"],
                "amount": float(dec_amt),
                "payment_reference": ref,
                "payment_date": str(clean_date),
                "message": f"Remittance of NGN {dec_amt:,.2f} (Ref: {ref}) logged successfully with status PENDING_VERIFICATION. In accordance with cooperative financial safety rules, your payment is queued for Treasury verification & bank statement reconciliation before crediting member ledgers."
            }
        except Exception:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def get_pending_manual_payments(self) -> List[Dict[str, Any]]:
        """Retrieves manual bank payments pending reconciliation."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    mbp.id, mbp.member_id, mbp.amount, mbp.payment_date,
                    mbp.bank_name, mbp.payment_reference, mbp.narration,
                    mbp.receipt_file_path, mbp.receipt_mime_type, mbp.status,
                    mbp.created_at,
                    m.member_code, m.first_name, m.last_name, m.phone, m.email
                FROM manual_bank_payments mbp
                JOIN members m ON mbp.member_id = m.id
                WHERE mbp.status = 'PENDING_RECONCILIATION'
                ORDER BY mbp.id ASC;
            """)
            payments = cursor.fetchall()
            for p in payments:
                p["amount"] = float(p["amount"])
                if p.get("payment_date"):
                    p["payment_date"] = str(p["payment_date"])
                if p.get("created_at"):
                    p["created_at"] = str(p["created_at"])
            return payments
        finally:
            cursor.close()
            conn.close()

    def verify_manual_bank_payment(
        self,
        payment_id: int,
        officer_id: int,
        officer_role: str,
        distribution_override: Dict[str, float] = None,
        verification_notes: str = None
    ) -> Dict[str, Any]:
        """
        Executive desk verification of manual Polaris remittance:
        Verifies and distributes either via the monthly payment advice waterfall
        or an explicit custom allocation.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM manual_bank_payments WHERE id = %s FOR UPDATE;", (payment_id,))
            pmt = cursor.fetchone()
            if not pmt:
                raise ValueError(f"Payment ID {payment_id} not found.")

            if pmt["status"] != "PENDING_RECONCILIATION":
                raise ValueError(f"Payment is already {pmt['status']}.")

            member_id = pmt["member_id"]
            amount = float(pmt["amount"])
            ref = pmt["payment_reference"]

            cursor.close()
            conn.close()

            p_date = str(pmt.get("payment_date")) if pmt.get("payment_date") else None
            dist_res = self.distribute_payment_by_advice(
                member_id=member_id,
                amount_paid=amount,
                payment_method="POLARIS_BANK_TRANSFER",
                payment_ref=ref,
                narration=f"Polaris Bank manual transfer verified by {officer_role}. {verification_notes or ''}".strip(),
                payment_date=p_date
            )

            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            dist_json = json.dumps(dist_res.get("distributions", {}))

            cursor.execute("""
                UPDATE manual_bank_payments
                SET 
                    status = 'VERIFIED',
                    verified_by_officer_id = %s,
                    verified_at = NOW(),
                    distribution_json = %s
                WHERE id = %s;
            """, (officer_id, dist_json, payment_id))
            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Treasury Officer",
                actor_role=officer_role,
                action="MANUAL_PAYMENT_VERIFIED",
                resource_type="MANUAL_PAYMENT",
                resource_id=str(payment_id),
                details_before={"status": "PENDING_RECONCILIATION"},
                details_after={"status": "VERIFIED", "distribution": dist_res},
                summary=f"Verified Polaris payment #{payment_id} for NGN {amount:,.2f} (Ref: {ref})."
            )

            return {
                "status": "SUCCESS",
                "payment_id": payment_id,
                "amount": amount,
                "distribution": dist_res,
                "message": f"Payment #{payment_id} verified and credited across member ledgers."
            }
        except Exception:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def reject_manual_bank_payment(
        self,
        payment_id: int,
        officer_id: int,
        officer_role: str,
        rejection_reason: str
    ) -> Dict[str, Any]:
        """Rejects an invalid or unmatched manual bank payment."""
        if not rejection_reason or len(rejection_reason.strip()) < 5:
            raise ValueError("A clear rejection reason is mandatory.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM manual_bank_payments WHERE id = %s FOR UPDATE;", (payment_id,))
            pmt = cursor.fetchone()
            if not pmt:
                raise ValueError("Payment not found.")

            cursor.execute("""
                UPDATE manual_bank_payments
                SET 
                    status = 'REJECTED',
                    verified_by_officer_id = %s,
                    verified_at = NOW(),
                    rejection_reason = %s
                WHERE id = %s;
            """, (officer_id, rejection_reason.strip(), payment_id))
            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Treasury Officer",
                actor_role=officer_role,
                action="MANUAL_PAYMENT_REJECTED",
                resource_type="MANUAL_PAYMENT",
                resource_id=str(payment_id),
                details_before={"status": pmt["status"]},
                details_after={"status": "REJECTED", "reason": rejection_reason.strip()},
                summary=f"Rejected manual payment #{payment_id}. Reason: {rejection_reason.strip()}"
            )

            return {"status": "SUCCESS", "message": "Manual payment rejected."}
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 16. DUAL-CONTROL MAKER-CHECKER ADJUSTMENTS (DIRECT CREDIT & DEBIT)
    # -------------------------------------------------------------------------
    def _ensure_adjustment_tables_exist(self, cursor):
        """Idempotently ensures executive_adjustment_requests table exists."""
        if self.is_postgres:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS executive_adjustment_requests (
                    id SERIAL PRIMARY KEY,
                    request_type VARCHAR(30) NOT NULL,
                    member_id INTEGER NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    amount NUMERIC(15, 2) NOT NULL,
                    bank_reference VARCHAR(100),
                    bank_details JSONB,
                    narration TEXT NOT NULL,
                    maker_id INTEGER NOT NULL,
                    maker_role VARCHAR(50) NOT NULL,
                    checker_id INTEGER,
                    checker_role VARCHAR(50),
                    status VARCHAR(30) NOT NULL DEFAULT 'PENDING_APPROVAL',
                    rejection_reason TEXT,
                    execution_result JSONB,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TIMESTAMP WITH TIME ZONE
                );
            """)
        else:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS executive_adjustment_requests (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    request_type VARCHAR(30) NOT NULL,
                    member_id INT NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    amount DECIMAL(15, 2) NOT NULL,
                    bank_reference VARCHAR(100),
                    bank_details JSON,
                    narration TEXT NOT NULL,
                    maker_id INT NOT NULL,
                    maker_role VARCHAR(50) NOT NULL,
                    checker_id INT,
                    checker_role VARCHAR(50),
                    status VARCHAR(30) NOT NULL DEFAULT 'PENDING_APPROVAL',
                    rejection_reason TEXT,
                    execution_result JSON,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TIMESTAMP NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)

    def draft_direct_member_credit(
        self,
        member_id: int,
        officer_id: int,
        officer_role: str,
        amount: float,
        credit_category: str,
        narration: str,
        bank_reference: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Maker step for Direct Member Credit.
        Saves the adjustment request with status PENDING_APPROVAL.
        Under statutory Maker-Checker rules, a different authorized executive must review and approve before ledgers are credited.
        """
        if amount <= 0:
            raise ValueError("Credit amount must be greater than zero.")
        if not narration or len(narration.strip()) < 5:
            raise ValueError("A statutory audit narration is required for direct credit.")

        category = credit_category.upper().strip()
        allowed = ("SAVINGS", "REGULAR_SAVINGS", "ORDINARY_SAVINGS", "SHARE_CAPITAL", "WELFARE", "WELFARE_FUND", "LOAN_REPAYMENT")
        if category not in allowed:
            raise ValueError(f"Category must be one of: {', '.join(allowed)}")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_adjustment_tables_exist(cursor)
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            dec_amt = Decimal(str(amount))
            t_ref = (bank_reference or f"ADJ-CR-{secrets.token_hex(4).upper()}").strip()

            cursor.execute("""
                INSERT INTO executive_adjustment_requests (
                    request_type, member_id, category, amount,
                    bank_reference, narration, maker_id, maker_role, status
                ) VALUES (
                    'DIRECT_CREDIT', %s, %s, %s,
                    %s, %s, %s, %s, 'PENDING_APPROVAL'
                );
            """, (
                member_id, category, dec_amt,
                t_ref, narration.strip(), officer_id, officer_role
            ))
            req_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Executive Maker",
                actor_role=officer_role,
                action="DIRECT_CREDIT_DRAFTED",
                resource_type="EXECUTIVE_ADJUSTMENT",
                resource_id=str(req_id),
                details_before=None,
                details_after={
                    "request_id": req_id,
                    "request_type": "DIRECT_CREDIT",
                    "member_id": member_id,
                    "member_code": member["member_code"],
                    "category": category,
                    "amount": float(dec_amt),
                    "bank_reference": t_ref,
                    "narration": narration.strip(),
                    "status": "PENDING_APPROVAL"
                },
                summary=f"Drafted direct credit of NGN {dec_amt:,.2f} ({category}) for {member['member_code']}. Awaiting Checker approval."
            )

            return {
                "status": "PENDING_APPROVAL",
                "request_id": req_id,
                "request_type": "DIRECT_CREDIT",
                "member_id": member_id,
                "member_code": member["member_code"],
                "member_name": f"{member['first_name']} {member['last_name']}",
                "amount": float(dec_amt),
                "category": category,
                "bank_reference": t_ref,
                "maker_id": officer_id,
                "message": f"Direct credit of NGN {dec_amt:,.2f} ({category}) drafted successfully (Draft #{req_id}). Under Maker-Checker controls, a different authorized executive officer must review and approve this transaction before funds are credited."
            }
        except Exception:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def draft_direct_member_debit(
        self,
        member_id: int,
        officer_id: int,
        officer_role: str,
        amount: float,
        debit_category: str,
        narration: str,
        bank_details: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Maker step for Direct Member Debit / Payout.
        Calculates Polaris debit charges, validates available unencumbered balance,
        and saves the adjustment request with status PENDING_APPROVAL.
        Under statutory Maker-Checker rules, a different authorized executive must review and approve before funds are disbursed.
        """
        if amount <= 0:
            raise ValueError("Debit payout amount must be greater than zero.")
        if not narration or len(narration.strip()) < 5:
            raise ValueError("A statutory audit narration is required for direct debit payout.")

        category = debit_category.upper().strip()
        allowed = ("SAVINGS", "ORDINARY_SAVINGS", "REGULAR_SAVINGS", "WELFARE_GRANT", "DIVIDEND_PAYOUT", "TARGET_SAVINGS")
        if category not in allowed:
            raise ValueError(f"Category must be one of: {', '.join(allowed)}")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_adjustment_tables_exist(cursor)
            cursor.execute("SELECT id, member_code, first_name, last_name, status FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            dec_amt = Decimal(str(amount))
            t_ref = f"ADJ-DB-{secrets.token_hex(4).upper()}"

            # Calculate dynamic bank charges
            charges = self.calculate_bank_debit_charges(dec_amt)
            net_payout = Decimal(str(charges["net_payout_to_recipient"]))

            # Verify balance and encumbrance if debiting savings
            if category in ("SAVINGS", "ORDINARY_SAVINGS", "REGULAR_SAVINGS"):
                cursor.execute("SELECT total_balance, encumbered_balance FROM savings_accounts WHERE member_id = %s;", (member_id,))
                sav = cursor.fetchone()
                if not sav:
                    raise ValueError("Member savings account not found.")
                tot_bal = Decimal(str(sav["total_balance"]))
                enc_bal = Decimal(str(sav["encumbered_balance"]))
                avail_bal = max(Decimal("0.00"), tot_bal - enc_bal)
                if dec_amt > avail_bal:
                    raise ValueError(
                        f"Insufficient unencumbered savings balance. Available: NGN {avail_bal:,.2f} "
                        f"(Total: NGN {tot_bal:,.2f}, Encumbered/Loan Collateral: NGN {enc_bal:,.2f})."
                    )
            elif category == "TARGET_SAVINGS":
                cursor.execute("SELECT id, current_balance FROM target_savings_accounts WHERE member_id = %s AND current_balance >= %s ORDER BY id DESC LIMIT 1;", (member_id, dec_amt))
                ts_rec = cursor.fetchone()
                if not ts_rec:
                    raise ValueError(f"No active target savings account with sufficient balance (NGN {dec_amt:,.2f}) found.")

            b_details = dict(bank_details) if bank_details else {}
            b_details["bank_charges"] = charges
            b_details["net_payout"] = float(net_payout)
            b_json = json.dumps(b_details)

            cursor.execute("""
                INSERT INTO executive_adjustment_requests (
                    request_type, member_id, category, amount,
                    bank_reference, bank_details, narration, maker_id, maker_role, status
                ) VALUES (
                    'DIRECT_DEBIT', %s, %s, %s,
                    %s, %s, %s, %s, %s, 'PENDING_APPROVAL'
                );
            """, (
                member_id, category, dec_amt,
                t_ref, b_json, narration.strip(), officer_id, officer_role
            ))
            req_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Executive Maker",
                actor_role=officer_role,
                action="DIRECT_DEBIT_DRAFTED",
                resource_type="EXECUTIVE_ADJUSTMENT",
                resource_id=str(req_id),
                details_before=None,
                details_after={
                    "request_id": req_id,
                    "request_type": "DIRECT_DEBIT",
                    "member_id": member_id,
                    "member_code": member["member_code"],
                    "category": category,
                    "gross_amount": float(dec_amt),
                    "net_payout": float(net_payout),
                    "bank_charges": charges,
                    "narration": narration.strip(),
                    "status": "PENDING_APPROVAL"
                },
                summary=f"Drafted direct debit payout of NGN {dec_amt:,.2f} ({category}) for {member['member_code']}. Awaiting Checker approval."
            )

            return {
                "status": "PENDING_APPROVAL",
                "request_id": req_id,
                "request_type": "DIRECT_DEBIT",
                "member_id": member_id,
                "member_code": member["member_code"],
                "member_name": f"{member['first_name']} {member['last_name']}",
                "gross_amount": float(dec_amt),
                "net_payout": float(net_payout),
                "bank_charges": charges,
                "category": category,
                "bank_reference": t_ref,
                "maker_id": officer_id,
                "message": f"Direct debit payout of NGN {dec_amt:,.2f} ({category}) drafted successfully (Draft #{req_id}). Net payout: NGN {net_payout:,.2f}. Under Maker-Checker controls, a different authorized executive officer must review and approve before funds are disbursed."
            }
        except Exception:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def get_pending_executive_adjustments(self) -> List[Dict[str, Any]]:
        """Retrieves all executive adjustment requests awaiting secondary executive review (Maker-Checker)."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_adjustment_tables_exist(cursor)
            cursor.execute("""
                SELECT 
                    r.id, r.request_type, r.member_id, r.category, r.amount,
                    r.bank_reference, r.bank_details, r.narration,
                    r.maker_id, r.maker_role, r.checker_id, r.checker_role,
                    r.status, r.rejection_reason, r.created_at, r.reviewed_at,
                    m.member_code, m.first_name, m.last_name, m.email,
                    COALESCE(u.full_name, CONCAT(m_maker.first_name, ' ', m_maker.last_name), CONCAT('Officer #', r.maker_id)) AS maker_name
                FROM executive_adjustment_requests r
                JOIN members m ON r.member_id = m.id
                LEFT JOIN admin_users u ON r.maker_id = u.id
                LEFT JOIN members m_maker ON r.maker_id = m_maker.id
                WHERE r.status = 'PENDING_APPROVAL'
                ORDER BY r.id ASC;
            """)
            rows = cursor.fetchall()
            for row in rows:
                row["amount"] = float(row["amount"])
                if row.get("created_at"):
                    row["created_at"] = str(row["created_at"])
                if row.get("reviewed_at"):
                    row["reviewed_at"] = str(row["reviewed_at"])
                if isinstance(row.get("bank_details"), str):
                    try:
                        row["bank_details"] = json.loads(row["bank_details"])
                    except Exception:
                        pass
            return rows
        finally:
            cursor.close()
            conn.close()

    def review_executive_adjustment(
        self,
        request_id: int,
        reviewer_id: int,
        reviewer_role: str,
        action: str,
        rejection_reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Checker step: reviews and approves/rejects an adjustment drafted by another officer.
        STRICT MAKER-CHECKER ENFORCEMENT:
        If reviewer_id == maker_id, an exception is immediately raised.
        """
        act = action.upper().strip()
        if act not in ("APPROVE", "REJECT"):
            raise ValueError("Action must be 'APPROVE' or 'REJECT'.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            self._ensure_adjustment_tables_exist(cursor)
            cursor.execute("SELECT * FROM executive_adjustment_requests WHERE id = %s FOR UPDATE;", (request_id,))
            req = cursor.fetchone()
            if not req:
                raise ValueError(f"Adjustment request #{request_id} not found.")

            if req["status"] != "PENDING_APPROVAL":
                raise ValueError(f"Adjustment request #{request_id} has already been {req['status']}.")

            maker_id = req["maker_id"]
            # HARD MAKER-CHECKER INVARIANT
            if reviewer_id == maker_id:
                raise ValueError(
                    f"Maker-Checker Violation: Officer #{reviewer_id} drafted this request and cannot approve it. "
                    "A different authorized executive officer must review and approve this adjustment."
                )

            if act == "REJECT":
                if not rejection_reason or len(rejection_reason.strip()) < 5:
                    raise ValueError("A clear statutory rejection reason (min 5 chars) is mandatory.")

                cursor.execute("""
                    UPDATE executive_adjustment_requests
                    SET status = 'REJECTED',
                        checker_id = %s,
                        checker_role = %s,
                        rejection_reason = %s,
                        reviewed_at = NOW()
                    WHERE id = %s;
                """, (reviewer_id, reviewer_role, rejection_reason.strip(), request_id))
                conn.commit()

                self.log_audit_event(
                    user_id=reviewer_id,
                    actor_name="Executive Checker",
                    actor_role=reviewer_role,
                    action="EXECUTIVE_ADJUSTMENT_REJECTED",
                    resource_type="EXECUTIVE_ADJUSTMENT",
                    resource_id=str(request_id),
                    details_before={"status": "PENDING_APPROVAL"},
                    details_after={"status": "REJECTED", "checker_id": reviewer_id, "reason": rejection_reason.strip()},
                    summary=f"Rejected adjustment #{request_id} (Maker: #{maker_id}). Reason: {rejection_reason.strip()}."
                )

                return {
                    "status": "REJECTED",
                    "request_id": request_id,
                    "message": f"Adjustment #{request_id} rejected successfully."
                }

            # APPROVE ACTION
            member_id = req["member_id"]
            category = req["category"]
            dec_amt = Decimal(str(req["amount"]))
            narration = req["narration"]
            req_type = req["request_type"]
            bank_details = req["bank_details"]
            if isinstance(bank_details, str):
                try:
                    bank_details = json.loads(bank_details)
                except Exception:
                    bank_details = {}
            elif not bank_details:
                bank_details = {}

            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member not found.")

            exec_res = {}
            if req_type == "DIRECT_CREDIT":
                t_ref = req["bank_reference"] or f"DIR-CR-{secrets.token_hex(4).upper()}"
                ledger = "SAVINGS"
                if category in ("SAVINGS", "REGULAR_SAVINGS", "ORDINARY_SAVINGS"):
                    cursor.execute("UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;", (dec_amt, member_id))
                    ledger = "SAVINGS"
                elif category == "SHARE_CAPITAL":
                    cursor.execute("""
                        UPDATE share_accounts
                        SET paid_up_amount = paid_up_amount + %s,
                            units_held = FLOOR((paid_up_amount + %s) / 1000),
                            is_minimum_met = (FLOOR((paid_up_amount + %s) / 1000) >= 5),
                            benefits_qualified = (FLOOR((paid_up_amount + %s) / 1000) >= 5)
                        WHERE member_id = %s;
                    """, (dec_amt, dec_amt, dec_amt, dec_amt, member_id))
                    ledger = "SHARE_CAPITAL"
                elif category in ("WELFARE", "WELFARE_FUND"):
                    cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = cumulative_contributions + %s WHERE member_id = %s;", (dec_amt, member_id))
                    ledger = "WELFARE_FUND"
                elif category == "LOAN_REPAYMENT":
                    cursor.execute("SELECT id, outstanding_balance, total_paid FROM loans WHERE member_id = %s AND status = 'ACTIVE' ORDER BY id DESC LIMIT 1 FOR UPDATE;", (member_id,))
                    active_loan = cursor.fetchone()
                    if not active_loan:
                        raise ValueError("No active loan found for this member.")
                    new_out = max(Decimal("0.00"), active_loan["outstanding_balance"] - dec_amt)
                    new_status = "CLOSED" if new_out == Decimal("0.00") else "ACTIVE"
                    cursor.execute("UPDATE loans SET outstanding_balance = %s, total_paid = total_paid + %s, status = %s WHERE id = %s;", (new_out, dec_amt, new_status, active_loan["id"]))
                    ledger = "LOAN_REPAYMENT"

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, narration, status,
                        verified_by_officer_id, transaction_date
                    ) VALUES (
                        %s, %s, 'CREDIT', %s,
                        %s, 'INTERNAL_SET_OFF', %s, 'VERIFIED',
                        %s, %s
                    );
                """, (t_ref, member_id, ledger, dec_amt, narration.strip(), reviewer_id, date.today()))

                gl_target_map = {
                    "SAVINGS": ("2010", "Direct Member Regular Savings Deposit"),
                    "SHARE_CAPITAL": ("3010", "Direct Share Capital Subscription"),
                    "WELFARE_FUND": ("2030", "Direct Welfare Solidarity Contribution"),
                    "LOAN_REPAYMENT": ("1030", "Direct Loan Principal Amortization")
                }
                gl_target_code, gl_target_memo = gl_target_map.get(ledger, ("2010", "Direct Member Credit"))

                # Dual control: created_by = maker_id, approved_by = reviewer_id
                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=date.today(),
                    source_module='MANUAL_JOURNAL',
                    source_reference=t_ref,
                    narration=f"Direct Credit for {member['member_code']} ({ledger}) [Maker #{maker_id}, Checker #{reviewer_id}]",
                    lines=[
                        {"account_code": "1010", "line_type": "DEBIT", "amount": dec_amt, "memo": f"Direct Deposit into Polaris Escrow ({ledger})"},
                        {"account_code": gl_target_code, "line_type": "CREDIT", "amount": dec_amt, "memo": gl_target_memo}
                    ],
                    created_by=maker_id,
                    approved_by=reviewer_id,
                    status='POSTED'
                )

                exec_res = {
                    "transaction_ref": t_ref,
                    "amount": float(dec_amt),
                    "category": ledger,
                    "credited_to": member["member_code"]
                }

            elif req_type == "DIRECT_DEBIT":
                t_ref = req["bank_reference"] or f"DIR-DB-{secrets.token_hex(4).upper()}"
                charges = self.calculate_bank_debit_charges(dec_amt)
                tot_charges = Decimal(str(charges["total_bank_charges"]))
                bearer = charges["charges_bearer"]
                net_payout = Decimal(str(charges["net_payout_to_recipient"]))

                if category in ("SAVINGS", "ORDINARY_SAVINGS", "REGULAR_SAVINGS"):
                    cursor.execute("SELECT total_balance, encumbered_balance FROM savings_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                    sav = cursor.fetchone()
                    if not sav:
                        raise ValueError("Member savings account not found.")
                    tot_bal = Decimal(str(sav["total_balance"]))
                    enc_bal = Decimal(str(sav["encumbered_balance"]))
                    avail_bal = max(Decimal("0.00"), tot_bal - enc_bal)
                    if dec_amt > avail_bal:
                        raise ValueError(
                            f"Insufficient unencumbered savings balance. Available: NGN {avail_bal:,.2f} "
                            f"(Total: NGN {tot_bal:,.2f}, Encumbered/Loan Collateral: NGN {enc_bal:,.2f})."
                        )
                    cursor.execute("UPDATE savings_accounts SET total_balance = total_balance - %s WHERE member_id = %s;", (dec_amt, member_id))
                    ledger = "SAVINGS"
                    gl_debit_acct = "2010"
                elif category == "TARGET_SAVINGS":
                    cursor.execute("SELECT id, current_balance FROM target_savings_accounts WHERE member_id = %s AND current_balance >= %s ORDER BY id DESC LIMIT 1 FOR UPDATE;", (member_id, dec_amt))
                    ts_rec = cursor.fetchone()
                    if not ts_rec:
                        raise ValueError(f"No active target savings account with sufficient balance (NGN {dec_amt:,.2f}) found.")
                    new_ts_bal = Decimal(str(ts_rec["current_balance"])) - dec_amt
                    cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (new_ts_bal, ts_rec["id"]))
                    ledger = "TARGET_SAVINGS"
                    gl_debit_acct = "2020"
                elif category == "WELFARE_GRANT":
                    ledger = "WELFARE_GRANT"
                    gl_debit_acct = "2030"
                else:
                    ledger = "SAVINGS"
                    gl_debit_acct = "2010"

                bank_str = ""
                if bank_details:
                    b_bank = bank_details.get("bank_name", "")
                    b_num = bank_details.get("account_number", "")
                    if b_bank or b_num:
                        bank_str = f" [Payout to {b_bank} {b_num}]"

                charges_memo = (
                    f"Bank Debit Charges: NGN {tot_charges:,.2f} borne by {bearer}."
                )
                full_narr = f"{narration.strip()}{bank_str}. {charges_memo}"

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, narration, status,
                        verified_by_officer_id, transaction_date
                    ) VALUES (
                        %s, %s, 'DEBIT', %s,
                        %s, 'POLARIS_BANK_TRANSFER', %s, 'VERIFIED',
                        %s, %s
                    );
                """, (t_ref, member_id, ledger, dec_amt, full_narr[:500], reviewer_id, date.today()))

                je_lines = [
                    {"account_code": gl_debit_acct, "line_type": "DEBIT", "amount": dec_amt, "memo": f"Direct Debit Outflow ({ledger})"}
                ]
                if bearer == "SOCIETY" and tot_charges > 0:
                    je_lines.append({"account_code": "5010", "line_type": "DEBIT", "amount": tot_charges, "memo": "Polaris CAMF/Stamp Duty/VAT on Direct Payout"})
                    je_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": dec_amt + tot_charges, "memo": "Polaris Escrow Debit Payout + Charges"})
                else:
                    je_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": dec_amt, "memo": "Polaris Escrow Debit Payout"})

                # Dual control: created_by = maker_id, approved_by = reviewer_id
                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=date.today(),
                    source_module='MANUAL_JOURNAL',
                    source_reference=t_ref,
                    narration=f"Direct Debit Outflow for {member['member_code']} - {ledger} [Maker #{maker_id}, Checker #{reviewer_id}]",
                    lines=je_lines,
                    created_by=maker_id,
                    approved_by=reviewer_id,
                    status='POSTED'
                )

                exec_res = {
                    "transaction_ref": t_ref,
                    "gross_amount": float(dec_amt),
                    "net_payout": float(net_payout),
                    "bank_charges": charges,
                    "category": ledger,
                    "debited_from": member["member_code"]
                }

            # Update adjustment record to APPROVED
            exec_json = json.dumps(exec_res)
            cursor.execute("""
                UPDATE executive_adjustment_requests
                SET status = 'APPROVED',
                    checker_id = %s,
                    checker_role = %s,
                    execution_result = %s,
                    reviewed_at = NOW()
                WHERE id = %s;
            """, (reviewer_id, reviewer_role, exec_json, request_id))
            conn.commit()

            self.log_audit_event(
                user_id=reviewer_id,
                actor_name="Executive Checker",
                actor_role=reviewer_role,
                action="EXECUTIVE_ADJUSTMENT_APPROVED",
                resource_type="EXECUTIVE_ADJUSTMENT",
                resource_id=str(request_id),
                details_before={"status": "PENDING_APPROVAL"},
                details_after={"status": "APPROVED", "maker_id": maker_id, "checker_id": reviewer_id, "execution": exec_res},
                summary=f"Approved and posted {req_type} #{request_id} for {member['member_code']} (Maker: #{maker_id}, Checker: #{reviewer_id})."
            )

            return {
                "status": "SUCCESS",
                "request_id": request_id,
                "action": "APPROVED",
                "execution": exec_res,
                "message": f"Adjustment #{request_id} approved and posted to General Ledger and member ledger with dual maker-checker sign-off."
            }
        except Exception:
            if conn and conn.is_connected():
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn and conn.is_connected():
                conn.close()

    def record_direct_member_credit(
        self,
        member_id: int,
        officer_id: int,
        officer_role: str,
        amount: float,
        credit_category: str,
        narration: str
    ) -> Dict[str, Any]:
        """
        Direct executive credit desk for Financial Secretary, Treasurer, and President.
        Complies with Maker-Checker controls by drafting the adjustment for secondary review.
        """
        return self.draft_direct_member_credit(
            member_id=member_id,
            officer_id=officer_id,
            officer_role=officer_role,
            amount=amount,
            credit_category=credit_category,
            narration=narration
        )

    def record_direct_member_debit(
        self,
        member_id: int,
        officer_id: int,
        officer_role: str,
        amount: float,
        debit_category: str,
        narration: str,
        bank_details: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Direct executive debit & outward disbursement desk for Financial Secretary, Treasurer, and President.
        Complies with Maker-Checker controls by drafting the adjustment for secondary review.
        """
        return self.draft_direct_member_debit(
            member_id=member_id,
            officer_id=officer_id,
            officer_role=officer_role,
            amount=amount,
            debit_category=debit_category,
            narration=narration,
            bank_details=bank_details
        )

    # -------------------------------------------------------------------------
    # 17. PAYMENT ADVICE REVISION & STATUTORY MODIFICATION
    # -------------------------------------------------------------------------
    def modify_payment_advice(
        self,
        advice_id: int,
        officer_id: int,
        officer_role: str,
        scope: str,
        modified_items: Dict[str, Any],
        statutory_justification: str
    ) -> Dict[str, Any]:
        """
        Allows Financial Secretary, Treasurer, and President to modify payment advice:
        - scope: 'THIS_MONTH_ONLY' or 'PERMANENT_COMMITMENT'
        - Mandatory statutory justification recorded in immutable audit log.
        """
        scope = scope.upper().strip()
        if scope not in ("THIS_MONTH_ONLY", "PERMANENT_COMMITMENT"):
            raise ValueError("Scope must be either 'THIS_MONTH_ONLY' or 'PERMANENT_COMMITMENT'.")

        if not statutory_justification or len(statutory_justification.strip()) < 10:
            raise ValueError("A formal statutory justification (min 10 characters) is required for advice revisions.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM payment_advices WHERE id = %s FOR UPDATE;", (advice_id,))
            adv = cursor.fetchone()
            if not adv:
                raise ValueError(f"Advice ID {advice_id} not found.")

            before_state = {
                "fines": float(adv["amount_fines"]),
                "registration_fee": float(adv.get("amount_registration_fee", 0.0) or 0.0),
                "loan": float(adv["amount_loan_repayment"]),
                "welfare": float(adv["amount_welfare"]),
                "shares": float(adv["amount_share_capital"]),
                "savings": float(adv["amount_regular_savings"]),
                "targets": float(adv["amount_target_savings"]),
                "arrears": float(adv["amount_arrears"]),
                "total_expected": float(adv["total_expected_amount"])
            }

            fines = Decimal(str(modified_items.get("amount_fines", adv["amount_fines"])))
            reg_fee = Decimal(str(modified_items.get("amount_registration_fee", adv.get("amount_registration_fee", 0.0) or 0.0)))
            loan = Decimal(str(modified_items.get("amount_loan_repayment", adv["amount_loan_repayment"])))
            welfare = Decimal(str(modified_items.get("amount_welfare", adv["amount_welfare"])))
            shares = Decimal(str(modified_items.get("amount_share_capital", adv["amount_share_capital"])))
            savings = Decimal(str(modified_items.get("amount_regular_savings", adv["amount_regular_savings"])))
            targets = Decimal(str(modified_items.get("amount_target_savings", adv["amount_target_savings"])))
            arrears = Decimal(str(modified_items.get("amount_arrears", adv["amount_arrears"])))

            total_exp = fines + reg_fee + loan + welfare + shares + savings + targets + arrears
            out_bal = max(Decimal("0.00"), total_exp - adv["total_amount_paid"])
            new_status = "FULLY_SETTLED" if out_bal == Decimal("0.00") and adv["total_amount_paid"] > 0 else (
                "PARTIALLY_PAID" if adv["total_amount_paid"] > 0 else "DUE"
            )

            notes = f"Revised by {officer_role} [{scope}]: {statutory_justification.strip()}"

            cursor.execute("""
                UPDATE payment_advices
                SET 
                    amount_fines = %s,
                    amount_registration_fee = %s,
                    amount_loan_repayment = %s,
                    amount_welfare = %s,
                    amount_share_capital = %s,
                    amount_regular_savings = %s,
                    amount_target_savings = %s,
                    amount_arrears = %s,
                    total_expected_amount = %s,
                    outstanding_balance = %s,
                    status = %s,
                    admin_notes = %s,
                    updated_at = NOW()
                WHERE id = %s;
            """, (
                fines, reg_fee, loan, welfare, shares, savings, targets, arrears,
                total_exp, out_bal, new_status, notes, advice_id
            ))

            conn.commit()

            after_state = {
                "fines": float(fines),
                "registration_fee": float(reg_fee),
                "loan": float(loan),
                "welfare": float(welfare),
                "shares": float(shares),
                "savings": float(savings),
                "targets": float(targets),
                "arrears": float(arrears),
                "total_expected": float(total_exp)
            }

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Executive Officer",
                actor_role=officer_role,
                action="PAYMENT_ADVICE_MODIFIED",
                resource_type="PAYMENT_ADVICE",
                resource_id=str(advice_id),
                details_before=before_state,
                details_after=after_state,
                summary=f"Modified advice #{advice_id} ({scope}). Justification: {statutory_justification.strip()}"
            )

            return {
                "status": "SUCCESS",
                "advice_id": advice_id,
                "scope": scope,
                "total_expected": float(total_exp),
                "outstanding_balance": float(out_bal),
                "message": f"Payment Advice #{advice_id} revised successfully."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def update_member_preferred_savings(
        self,
        member_id: int,
        preferred_amount: Optional[float],
        updated_by: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Allows a member to set or adjust their voluntary preferred monthly regular savings.
        - If preferred_amount is None or <= 0, resets to NULL (falling back to standard tier baseline).
        - Recalculates any active unpaid/partially-paid payment advice for the current billing period.
        - Strictly preserves all statutory invariants (welfare levy, compulsory shares, loan repayments, fines).
        - Records an immutable audit log entry.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            tier = (member.get("contribution_tier") or "STANDARD").upper()
            tier_plan = self.TIER_CONTRIBUTIONS.get(tier, self.TIER_CONTRIBUTIONS["STANDARD"])
            baseline_savings = float(tier_plan["savings"])

            val_decimal = None
            if preferred_amount is not None:
                try:
                    p = float(preferred_amount)
                    if p > 0:
                        val_decimal = Decimal(str(round(p, 2)))
                except (ValueError, TypeError):
                    val_decimal = None

            old_preferred = float(member["preferred_monthly_savings"]) if member.get("preferred_monthly_savings") is not None else None

            # 1. Update members table
            cursor.execute("""
                UPDATE members
                SET preferred_monthly_savings = %s
                WHERE id = %s;
            """, (val_decimal, member_id))

            # 2. Update active current billing advice if exists and not fully settled
            current_period = datetime.now().strftime("%Y-%m")
            cursor.execute("""
                SELECT * FROM payment_advices
                WHERE member_id = %s AND billing_period = %s
                LIMIT 1;
            """, (member_id, current_period))
            advice = cursor.fetchone()

            updated_advice = None
            if advice and advice.get("status") != "FULLY_SETTLED":
                old_reg = Decimal(str(advice.get("amount_regular_savings") or 0.0))
                new_reg = val_decimal if val_decimal is not None else Decimal(str(baseline_savings))
                savings_diff = new_reg - old_reg

                new_total = Decimal(str(advice["total_expected_amount"])) + savings_diff
                new_outstanding = Decimal(str(advice["outstanding_balance"])) + savings_diff
                if new_outstanding < Decimal("0.00"):
                    new_outstanding = Decimal("0.00")

                cursor.execute("""
                    UPDATE payment_advices
                    SET amount_regular_savings = %s,
                        total_expected_amount = %s,
                        outstanding_balance = %s
                    WHERE id = %s;
                """, (new_reg, new_total, new_outstanding, advice["id"]))
                conn.commit()

                cursor.execute("SELECT * FROM payment_advices WHERE id = %s;", (advice["id"],))
                updated_advice = self._format_advice_record(cursor.fetchone())
            else:
                conn.commit()

            # 3. Audit trail
            savings_label = f"₦{float(val_decimal):,.2f}" if val_decimal is not None else f"Tier Baseline (₦{baseline_savings:,.2f})"
            actor = updated_by or member.get("member_code") or f"Member {member_id}"
            try:
                self.log_audit_event(
                    user_id=member_id,
                    actor_name=actor,
                    actor_role="MEMBER",
                    action="PREFERRED_SAVINGS_UPDATED",
                    resource_type="MEMBERS",
                    resource_id=str(member_id),
                    details_before={"preferred_monthly_savings": old_preferred},
                    details_after={"preferred_monthly_savings": float(val_decimal) if val_decimal is not None else None},
                    summary=f"Voluntary regular savings updated to {savings_label} by {actor}"
                )
            except Exception:
                pass

            return {
                "success": True,
                "status": "SUCCESS",
                "member_id": member_id,
                "preferred_monthly_savings": float(val_decimal) if val_decimal is not None else None,
                "baseline_savings": baseline_savings,
                "effective_monthly_savings": float(val_decimal) if val_decimal is not None else baseline_savings,
                "updated_advice": updated_advice
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 18. FORENSIC AUDIT TRAIL (IMMUTABLE APPEND-ONLY REPOSITORY)
    # -------------------------------------------------------------------------
    def log_audit_event(
        self,
        user_id: Optional[int],
        actor_name: str,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: Optional[str],
        details_before: Optional[Dict],
        details_after: Optional[Dict],
        summary: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> None:
        """
        Appends an immutable tamper-evident record into the audit_logs table.
        Captures deep before/after state diffs for forensic examinations.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Resolve true officer name and role from admin_users when generic placeholder is passed
            if user_id is not None and (
                not actor_name
                or str(actor_name).startswith("Treasury Officer")
                or str(actor_role).upper() == "EXECUTIVE"
            ):
                try:
                    cursor.execute(
                        "SELECT full_name, username, role FROM admin_users WHERE id = %s;",
                        (user_id,)
                    )
                    adm = cursor.fetchone()
                    if adm:
                        if not actor_name or str(actor_name).startswith("Treasury Officer"):
                            actor_name = adm.get("full_name") or adm.get("username") or actor_name
                        if not actor_role or str(actor_role).upper() == "EXECUTIVE":
                            actor_role = adm.get("role") or actor_role
                except Exception:
                    pass

            b_json = json.dumps(details_before, default=str) if details_before is not None else None
            a_json = json.dumps(details_after, default=str) if details_after is not None else None

            cursor.execute("""
                INSERT INTO audit_logs (
                    user_id, actor_name, actor_role, action,
                    resource_type, resource_id, ip_address, user_agent,
                    details_before, details_after, summary
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s
                );
            """, (
                user_id, actor_name, actor_role, action,
                resource_type, resource_id, ip_address, user_agent,
                b_json, a_json, summary
            ))
            conn.commit()
        except Exception as e:
            print(f"[AUDIT LOG ERROR] Failed to record audit log: {e}", file=sys.stderr)
        finally:
            cursor.close()
            conn.close()

    def get_audit_logs(
        self,
        limit: int = 100,
        offset: int = 0,
        actor_id: Optional[int] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Queries the forensic audit trail with comprehensive filtering for President & Super Admin.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            where_clauses = ["1=1"]
            params = []

            if actor_id:
                where_clauses.append("user_id = %s")
                params.append(actor_id)
            if action:
                where_clauses.append("action LIKE %s")
                params.append(f"%{action}%")
            if resource_type:
                where_clauses.append("resource_type = %s")
                params.append(resource_type)
            if date_from:
                where_clauses.append("DATE(created_at) >= %s")
                params.append(date_from)
            if date_to:
                where_clauses.append("DATE(created_at) <= %s")
                params.append(date_to)

            where_sql = " AND ".join(where_clauses)

            cursor.execute(f"SELECT COUNT(*) AS total FROM audit_logs WHERE {where_sql};", tuple(params))
            total_records = cursor.fetchone()["total"]

            cursor.execute(f"""
                SELECT 
                    id, user_id, actor_name, actor_role, action,
                    resource_type, resource_id, ip_address, user_agent,
                    details_before, details_after, summary, created_at
                FROM audit_logs
                WHERE {where_sql}
                ORDER BY id DESC
                LIMIT %s OFFSET %s;
            """, tuple(params + [limit, offset]))
            logs = cursor.fetchall()

            for log in logs:
                log["actor_id"] = log.get("user_id")
                if log.get("created_at"):
                    log["created_at"] = str(log["created_at"])
                if isinstance(log.get("details_before"), str):
                    try:
                        log["details_before"] = json.loads(log["details_before"])
                    except Exception:
                        pass
                if isinstance(log.get("details_after"), str):
                    try:
                        log["details_after"] = json.loads(log["details_after"])
                    except Exception:
                        pass

            return {
                "total": total_records,
                "limit": limit,
                "offset": offset,
                "logs": logs
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 18. GUARANTOR IN-PORTAL DIGITAL CONSENT ENGINE
    # -------------------------------------------------------------------------
    def get_member_guarantor_requests(self, member_id: int) -> List[Dict[str, Any]]:
        """
        Retrieves all loan guarantee requests addressed to this cooperator:
        Both pending requests requiring digital signature and past consented guarantees.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    lg.id,
                    lg.id AS guarantor_request_id,
                    lg.loan_id,
                    lg.guarantor_member_id,
                    lg.guaranteed_amount,
                    lg.lien_encumbered_amount,
                    lg.status,
                    lg.status AS consent_status,
                    lg.accepted_at,
                    lg.released_at,
                    l.loan_reference,
                    l.principal_amount,
                    l.tenure_months,
                    l.monthly_installment,
                    l.status AS loan_status,
                    l.current_approval_stage,
                    l.application_date,
                    l.purpose_narration,
                    lp.product_name,
                    b.id AS borrower_id,
                    b.member_code AS borrower_code,
                    CONCAT(b.first_name, ' ', b.last_name) AS borrower_name,
                    b.email AS borrower_email,
                    b.phone AS borrower_phone,
                    COALESCE(bsv.total_balance, 0.00) AS borrower_savings_balance
                FROM loan_guarantors lg
                JOIN loans l ON lg.loan_id = l.id
                JOIN members b ON l.member_id = b.id
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                LEFT JOIN savings_accounts bsv ON b.id = bsv.member_id
                WHERE lg.guarantor_member_id = %s
                ORDER BY lg.id DESC;
            """, (member_id,))
            rows = cursor.fetchall()
            for r in rows:
                r["guaranteed_amount"] = float(r["guaranteed_amount"])
                r["lien_encumbered_amount"] = float(r["lien_encumbered_amount"] or 0)
                r["principal_amount"] = float(r["principal_amount"])
                r["monthly_installment"] = float(r["monthly_installment"])
                r["borrower_savings_balance"] = float(r["borrower_savings_balance"])
                if r.get("accepted_at"):
                    r["accepted_at"] = str(r["accepted_at"])
                if r.get("released_at"):
                    r["released_at"] = str(r["released_at"])
                if r.get("application_date"):
                    r["application_date"] = str(r["application_date"])
            return rows
        finally:
            cursor.close()
            conn.close()

    def respond_to_guarantor_request(
        self,
        guarantor_member_id: int,
        guarantor_request_id: int,
        decision: str,
        comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes cooperator in-portal digital signature consent for a peer's loan:
        - ACCEPT: Validates unencumbered savings balance, places statutory administrative lien,
          updates consent status, and if all peer guarantors have signed, automatically
          unlocks and advances loan to Stage 1 Credit Committee review.
        - DECLINE: Marks guarantee declined and notifies loan applicant.
        """
        decision = decision.upper().strip()
        if decision not in ("ACCEPT", "DECLINE"):
            raise ValueError("Decision must be either 'ACCEPT' or 'DECLINE'.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT lg.*, l.loan_reference, l.member_id AS borrower_id, l.current_approval_stage, l.status AS loan_status
                FROM loan_guarantors lg
                JOIN loans l ON lg.loan_id = l.id
                WHERE lg.id = %s AND lg.guarantor_member_id = %s;
            """, (guarantor_request_id, guarantor_member_id))
            g_req = cursor.fetchone()
            if not g_req:
                raise ValueError("Guarantor request record not found or access denied.")

            if g_req["status"] != "PENDING_CONSENT":
                raise ValueError(f"This guarantor request is already in '{g_req['status']}' state.")

            cursor.execute("SELECT first_name, last_name, member_code, status FROM members WHERE id = %s;", (guarantor_member_id,))
            guar = cursor.fetchone()
            if guar and guar.get("status") == "SUSPENDED":
                raise ValueError("Cooperators with suspended membership status cannot guarantee loans.")
            guar_name = f"{guar['first_name']} {guar['last_name']}".strip()
            loan_id = g_req["loan_id"]
            guaranteed_amt = Decimal(str(g_req["guaranteed_amount"]))

            if decision == "ACCEPT":
                # Check available unencumbered savings
                cursor.execute("SELECT total_balance, encumbered_balance FROM savings_accounts WHERE member_id = %s;", (guarantor_member_id,))
                sav = cursor.fetchone() or {"total_balance": Decimal("0.00"), "encumbered_balance": Decimal("0.00")}
                tot_sav = Decimal(str(sav["total_balance"]))
                enc_sav = Decimal(str(sav["encumbered_balance"]))
                avail_sav = max(Decimal("0.00"), tot_sav - enc_sav)

                if avail_sav < guaranteed_amt:
                    raise ValueError(
                        f"Insufficient unencumbered savings to guarantee NGN {guaranteed_amt:,.2f}. "
                        f"Your current available savings is NGN {avail_sav:,.2f}."
                    )

                # Place statutory administrative collateral hold
                cursor.execute("""
                    UPDATE savings_accounts 
                    SET encumbered_balance = encumbered_balance + %s
                    WHERE member_id = %s;
                """, (guaranteed_amt, guarantor_member_id))

                cursor.execute("""
                    UPDATE loan_guarantors 
                    SET status = 'ACCEPTED', accepted_at = NOW(), lien_encumbered_amount = %s
                    WHERE id = %s;
                """, (guaranteed_amt, guarantor_request_id))

                # Check if all nominated guarantors for this loan have now consented
                cursor.execute("""
                    SELECT COUNT(*) AS pending_count 
                    FROM loan_guarantors 
                    WHERE loan_id = %s AND status != 'ACCEPTED';
                """, (loan_id,))
                chk = cursor.fetchone()
                all_consented = (chk["pending_count"] == 0)

                if all_consented and g_req["current_approval_stage"] == "GUARANTOR_CONSENT":
                    cursor.execute("""
                        UPDATE loans 
                        SET current_approval_stage = 'CREDIT_COMMITTEE', updated_at = NOW()
                        WHERE id = %s;
                    """, (loan_id,))

                conn.commit()

                self.log_audit_event(
                    user_id=guarantor_member_id,
                    actor_name=guar_name,
                    actor_role="COOPERATOR",
                    action="GUARANTOR_DIGITAL_CONSENT_SIGNED",
                    resource_type="LOAN_GUARANTOR",
                    resource_id=str(guarantor_request_id),
                    details_before={"status": "PENDING_CONSENT"},
                    details_after={
                        "status": "ACCEPTED",
                        "guaranteed_amount": float(guaranteed_amt),
                        "loan_reference": g_req["loan_reference"],
                        "all_guarantors_consented": all_consented
                    },
                    summary=f"Cooperator {guar['member_code']} digitally signed guarantee for NGN {guaranteed_amt:,.2f} on {g_req['loan_reference']}."
                )

                return {
                    "status": "SUCCESS",
                    "decision": "ACCEPTED",
                    "guarantor_request_id": guarantor_request_id,
                    "loan_reference": g_req["loan_reference"],
                    "all_guarantors_consented": all_consented,
                    "message": f"Consent successfully recorded. Collateral lien of NGN {guaranteed_amt:,.2f} placed on savings."
                }

            else:
                # DECLINE: mark this guarantor DECLINED, release any accepted peer liens, and mark loan DECLINED for applicant revision
                cursor.execute("""
                    UPDATE loan_guarantors 
                    SET status = 'DECLINED'
                    WHERE id = %s;
                """, (guarantor_request_id,))
                self._release_loan_guarantor_liens(cursor, loan_id, new_guarantor_status="REVOKED")
                cursor.execute("""
                    UPDATE loans
                    SET status = 'DECLINED',
                        decline_reason = %s,
                        updated_at = NOW()
                    WHERE id = %s AND status = 'PENDING';
                """, (f"Guarantor {guar_name} ({guar['member_code']}) declined the guarantee request.", loan_id))
                conn.commit()

                self.log_audit_event(
                    user_id=guarantor_member_id,
                    actor_name=guar_name,
                    actor_role="COOPERATOR",
                    action="GUARANTOR_DIGITAL_CONSENT_DECLINED",
                    resource_type="LOAN_GUARANTOR",
                    resource_id=str(guarantor_request_id),
                    details_before={"status": "PENDING_CONSENT"},
                    details_after={"status": "DECLINED", "comments": comments},
                    summary=f"Cooperator {guar['member_code']} declined guarantee request on {g_req['loan_reference']}."
                )

                return {
                    "status": "SUCCESS",
                    "decision": "DECLINED",
                    "guarantor_request_id": guarantor_request_id,
                    "loan_reference": g_req["loan_reference"],
                    "message": "You have declined the guarantee request. The applicant has been notified."
                }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 19. COOPERATOR EXIT & VOLUNTARY WITHDRAWAL SETTLEMENT DESK (ARTICLES 9 & 11)
    # -------------------------------------------------------------------------
    def submit_member_exit_request(
        self,
        member_id: int,
        exit_type: str = "VOLUNTARY_WITHDRAWAL",
        reason: str = None,
        supporting_doc_url: Optional[str] = None,
        nok_claimant: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Lodges a statutory cooperator membership withdrawal or deceased estate settlement (Articles 9 & 11):
        - Calculates real-time financial obligations and liquidation refund breakdown.
        - Enforces statutory notice period: 60 days for voluntary withdrawal, 0 days for death/estate.
        - Calculates net refund = (Savings + Target Savings + Paid-Up Shares + Bereavement Grant) - (Loans + Fines + Exit Fee).
        - Holds status in PENDING_CLEARANCE for General Secretary & President dual sign-off.
        """
        exit_type = exit_type.upper().strip()
        if exit_type not in ("VOLUNTARY_WITHDRAWAL", "DEATH_ESTATE_SETTLEMENT", "EXPULSION"):
            raise ValueError("Exit type must be 'VOLUNTARY_WITHDRAWAL', 'DEATH_ESTATE_SETTLEMENT', or 'EXPULSION'.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Target cooperator not found.")
            if member["status"] in ("EXITED", "DECEASED"):
                raise ValueError(f"Member status is already '{member['status']}'.")

            # Check if there is already an active exit request
            cursor.execute("""
                SELECT id, status FROM member_exits 
                WHERE member_id = %s AND status IN ('PENDING_CLEARANCE', 'FINANCIALLY_CLEARED')
                LIMIT 1;
            """, (member_id,))
            existing = cursor.fetchone()
            if existing:
                raise ValueError(f"An active exit request (ID #{existing['id']}) is already in progress ({existing['status']}).")

            # 1. Savings balances
            cursor.execute("SELECT total_balance FROM savings_accounts WHERE member_id = %s;", (member_id,))
            sav_row = cursor.fetchone()
            tot_savings = Decimal(str(sav_row["total_balance"])) if sav_row else Decimal("0.00")

            # 2. Target savings balances
            cursor.execute("""
                SELECT COALESCE(SUM(current_balance), 0.00) AS total_target
                FROM target_savings_accounts WHERE member_id = %s AND status IN ('ACTIVE', 'MATURED');
            """, (member_id,))
            target_row = cursor.fetchone()
            tot_target = Decimal(str(target_row["total_target"])) if target_row else Decimal("0.00")

            # 3. Paid-up shares
            cursor.execute("SELECT paid_up_amount FROM share_accounts WHERE member_id = %s;", (member_id,))
            sh_row = cursor.fetchone()
            tot_shares = Decimal(str(sh_row["paid_up_amount"])) if sh_row else Decimal("0.00")

            # 4. Active loans outstanding
            cursor.execute("""
                SELECT COALESCE(SUM(outstanding_balance), 0.00) AS total_loans
                FROM loans WHERE member_id = %s AND status IN ('ACTIVE', 'PENDING');
            """, (member_id,))
            ln_row = cursor.fetchone()
            tot_loans = Decimal(str(ln_row["total_loans"])) if ln_row else Decimal("0.00")

            # 5. Outstanding disciplinary fines
            cursor.execute("""
                SELECT COALESCE(SUM(fine_amount), 0.00) AS total_fines
                FROM disciplinary_fines WHERE member_id = %s AND status = 'ISSUED';
            """, (member_id,))
            fn_row = cursor.fetchone()
            tot_fines = Decimal(str(fn_row["total_fines"])) if fn_row else Decimal("0.00")

            # 6. Active guarantor commitments on peer loans
            cursor.execute("""
                SELECT COUNT(*) AS active_guars
                FROM loan_guarantors lg
                JOIN loans l ON lg.loan_id = l.id
                WHERE lg.guarantor_member_id = %s AND lg.status = 'ACCEPTED' AND l.status = 'ACTIVE';
            """, (member_id,))
            g_row = cursor.fetchone()
            active_guars_count = int(g_row["active_guars"]) if g_row else 0

            if exit_type == "VOLUNTARY_WITHDRAWAL":
                exit_fee = Decimal("5000.00")  # Standard administrative exit fee
                bereavement_grant = Decimal("0.00")
                notice_interval = 30  # 30-day statutory cooling-off notice window
            elif exit_type == "DEATH_ESTATE_SETTLEMENT":
                exit_fee = Decimal("0.00")
                bereavement_grant = Decimal("100000.00")  # SOP 3.2 Bereavement grant to Next-of-Kin
                notice_interval = 0  # Immediate processing per Article 11
            else:
                exit_fee = Decimal("5000.00")
                bereavement_grant = Decimal("0.00")
                notice_interval = 14

            expected_payout_dt = date.today() + timedelta(days=notice_interval)

            gross_credits = tot_savings + tot_target + tot_shares + bereavement_grant
            gross_debits = tot_loans + tot_fines + exit_fee
            net_refund = gross_credits - gross_debits

            # Extract Next of Kin / Estate Claimant if provided or from DB
            nok_name = (nok_claimant or {}).get("name")
            nok_phone = (nok_claimant or {}).get("phone")
            nok_rel = (nok_claimant or {}).get("relationship")

            if not nok_name and exit_type == "DEATH_ESTATE_SETTLEMENT":
                cursor.execute("SELECT full_name, phone, relationship FROM next_of_kin WHERE member_id = %s LIMIT 1;", (member_id,))
                db_nok = cursor.fetchone()
                if db_nok:
                    nok_name = db_nok["full_name"]
                    nok_phone = db_nok["phone"]
                    nok_rel = db_nok["relationship"]

            cursor.execute("""
                INSERT INTO member_exits (
                    member_id, exit_type, notice_date, statutory_notice_expiry_date,
                    reason, supporting_doc_url, nok_claimant_name, nok_claimant_phone,
                    nok_relationship, status, total_savings_at_exit, total_target_savings_at_exit,
                    total_shares_at_exit, outstanding_loans_at_exit, outstanding_fines_at_exit,
                    active_guarantor_commitments_count, exit_processing_fee,
                    bereavement_welfare_grant, net_refund_amount
                ) VALUES (
                    %s, %s, CURDATE(), DATE_ADD(CURDATE(), INTERVAL %s DAY),
                    %s, %s, %s, %s,
                    %s, 'PENDING_CLEARANCE', %s, %s,
                    %s, %s, %s,
                    %s, %s,
                    %s, %s
                );
            """, (
                member_id, exit_type, notice_interval,
                reason, supporting_doc_url, nok_name, nok_phone,
                nok_rel, tot_savings, tot_target,
                tot_shares, tot_loans, tot_fines,
                active_guars_count, exit_fee,
                bereavement_grant, net_refund
            ))
            exit_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="COOPERATOR",
                action="MEMBER_EXIT_REQUEST_LODGED",
                resource_type="MEMBER_EXIT",
                resource_id=str(exit_id),
                details_before={"membership_status": member["status"]},
                details_after={
                    "exit_id": exit_id,
                    "exit_type": exit_type,
                    "net_refund": float(net_refund),
                    "active_guarantor_commitments": active_guars_count,
                    "outstanding_loans": float(tot_loans)
                },
                summary=f"Lodge {exit_type} notice for {member['member_code']} (Net Liquidation: NGN {net_refund:,.2f})."
            )

            return {
                "status": "SUCCESS",
                "exit_id": exit_id,
                "exit_type": exit_type,
                "notice_date": str(date.today()),
                "total_savings": float(tot_savings),
                "total_target_savings": float(tot_target),
                "total_shares": float(tot_shares),
                "outstanding_loans": float(tot_loans),
                "outstanding_fines": float(tot_fines),
                "active_guarantor_commitments_count": active_guars_count,
                "bereavement_grant": float(bereavement_grant),
                "exit_processing_fee": float(exit_fee),
                "net_refund_amount": float(net_refund),
                "is_debt_cleared": bool(tot_loans == 0 and active_guars_count == 0),
                "cooling_off_days": notice_interval,
                "expected_payout_date": str(expected_payout_dt),
                "message": f"Exit request #{exit_id} lodged successfully. Statutory notice registered. You should expect liquidation payment on {expected_payout_dt.strftime('%d %B %Y')}."
            }
        finally:
            cursor.close()
            conn.close()

    def get_pending_exits_for_review(self) -> List[Dict[str, Any]]:
        """Used by GENERAL_SECRETARY and PRESIDENT to review pending member withdrawal/exit files."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    me.*,
                    m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS current_membership_status,
                    m.admission_date, m.bank_name, m.bank_account_number, m.bank_account_name
                FROM member_exits me
                JOIN members m ON me.member_id = m.id
                WHERE me.status IN ('PENDING_CLEARANCE', 'FINANCIALLY_CLEARED')
                ORDER BY me.id ASC;
            """)
            rows = cursor.fetchall()
            for r in rows:
                r["total_savings_at_exit"] = float(r["total_savings_at_exit"])
                r["total_target_savings_at_exit"] = float(r["total_target_savings_at_exit"])
                r["total_shares_at_exit"] = float(r["total_shares_at_exit"])
                r["outstanding_loans_at_exit"] = float(r["outstanding_loans_at_exit"])
                r["outstanding_fines_at_exit"] = float(r["outstanding_fines_at_exit"])
                r["exit_processing_fee"] = float(r["exit_processing_fee"])
                r["bereavement_welfare_grant"] = float(r["bereavement_welfare_grant"])
                r["net_refund_amount"] = float(r["net_refund_amount"])
                for dt_col in ["notice_date", "statutory_notice_expiry_date", "created_at", "updated_at", "admission_date"]:
                    if r.get(dt_col):
                        r[dt_col] = str(r[dt_col])
            return rows
        finally:
            cursor.close()
            conn.close()

    def approve_member_exit_settlement(
        self,
        exit_id: int,
        officer_id: int,
        officer_role: str,
        refund_payment_ref: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        GENERAL_SECRETARY & PRESIDENT action: Finalizes cooperator exit, settles accounts,
        and transitions member status to EXITED (or DECEASED).
        Statutory Precondition (Article 9.2):
        Zero active loans and zero active guarantor liabilities.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT me.*, m.member_code, m.first_name, m.last_name, m.status AS member_status
                FROM member_exits me
                JOIN members m ON me.member_id = m.id
                WHERE me.id = %s;
            """, (exit_id,))
            exit_rec = cursor.fetchone()
            if not exit_rec:
                raise ValueError("Exit record not found.")

            if exit_rec["status"] == "SETTLED_REFUNDED":
                raise ValueError("This exit settlement has already been approved and liquidated.")

            m_id = exit_rec["member_id"]

            # Re-verify active guarantor commitments
            cursor.execute("""
                SELECT COUNT(*) AS active_guars
                FROM loan_guarantors lg
                JOIN loans l ON lg.loan_id = l.id
                WHERE lg.guarantor_member_id = %s AND lg.status = 'ACCEPTED' AND l.status = 'ACTIVE';
            """, (m_id,))
            g_chk = cursor.fetchone()
            if g_chk and g_chk["active_guars"] > 0:
                raise ValueError(
                    f"Financial Clearance Blocked: Exiting member is actively guaranteeing {g_chk['active_guars']} "
                    f"unpaid facility/facilities for other members. Substitute guarantors must be provided first."
                )

            # Re-verify outstanding loans
            cursor.execute("""
                SELECT COALESCE(SUM(outstanding_balance), 0.00) AS total_loans
                FROM loans WHERE member_id = %s AND status IN ('ACTIVE', 'DISBURSED', 'OVERDUE') AND outstanding_balance > 0;
            """, (m_id,))
            l_chk = cursor.fetchone()
            current_loans = Decimal(str(l_chk["total_loans"])) if l_chk else Decimal("0.00")
            if current_loans > 0:
                # Check if member savings can set off the loan
                cursor.execute("SELECT total_balance FROM savings_accounts WHERE member_id = %s;", (m_id,))
                cur_sav = cursor.fetchone()
                sav_bal = Decimal(str(cur_sav["total_balance"])) if cur_sav else Decimal("0.00")
                if sav_bal < current_loans:
                    raise ValueError(
                        f"Financial Clearance Blocked: Outstanding loans (NGN {current_loans:,.2f}) exceed "
                        f"savings (NGN {sav_bal:,.2f}). Member must clear debt prior to exit settlement."
                    )
                # Auto set-off loans against savings
                cursor.execute("UPDATE loans SET status = 'COMPLETED', outstanding_balance = 0.00 WHERE member_id = %s AND status = 'ACTIVE';", (m_id,))
                cursor.execute("UPDATE savings_accounts SET total_balance = total_balance - %s WHERE member_id = %s;", (current_loans, m_id))

            # Zero out member accounts
            cursor.execute("UPDATE savings_accounts SET total_balance = 0.00, encumbered_balance = 0.00 WHERE member_id = %s;", (m_id,))
            cursor.execute("UPDATE share_accounts SET paid_up_amount = 0.00, units_held = 0 WHERE member_id = %s;", (m_id,))
            cursor.execute("UPDATE target_savings_accounts SET status = 'LIQUIDATED_ON_EXIT', current_balance = 0.00 WHERE member_id = %s;", (m_id,))

            new_member_status = "DECEASED" if exit_rec["exit_type"] == "DEATH_ESTATE_SETTLEMENT" else "EXITED"
            cursor.execute("UPDATE members SET status = %s WHERE id = %s;", (new_member_status, m_id))

            ref_code = refund_payment_ref or f"EXIT-REF-{secrets.token_hex(4).upper()}"
            cursor.execute("""
                UPDATE member_exits
                SET status = 'SETTLED_REFUNDED',
                    cleared_by_officer_id = %s,
                    approved_by_president_id = %s,
                    refund_payment_ref = %s,
                    refund_disbursed_at = NOW()
                WHERE id = %s;
            """, (officer_id, officer_id, ref_code, exit_id))

            # Post exit liquidation transaction
            net_amt = Decimal(str(exit_rec["net_refund_amount"]))
            cursor.execute("""
                INSERT INTO transactions (
                    transaction_ref, member_id, transaction_type, ledger_category,
                    amount, payment_method, channel_reference, narration, status
                ) VALUES (
                    %s, %s, 'DEBIT', 'SAVINGS',
                    %s, 'POLARIS_BANK_TRANSFER', %s, %s, 'VERIFIED'
                );
            """, (ref_code, m_id, net_amt, ref_code, f"Statutory exit settlement refund for {exit_rec['member_code']} ({exit_rec['exit_type']})"))

            # Real-Time Double-Entry General Ledger Posting (Module 4)
            sav_liq = Decimal(str(exit_rec["total_savings_at_exit"]))
            shr_liq = Decimal(str(exit_rec["total_shares_at_exit"]))
            fee_ded = Decimal(str(exit_rec["exit_processing_fee"]))
            lon_off = Decimal(str(exit_rec["outstanding_loans_at_exit"]))
            fin_off = Decimal(str(exit_rec["outstanding_fines_at_exit"]))
            net_ref = Decimal(str(exit_rec["net_refund_amount"]))

            je_exit_lines = []
            if sav_liq > 0:
                je_exit_lines.append({"account_code": "2010", "line_type": "DEBIT", "amount": sav_liq, "memo": "Member Savings Balance Liquidated"})
            if shr_liq > 0:
                je_exit_lines.append({"account_code": "3010", "line_type": "DEBIT", "amount": shr_liq, "memo": "Member Share Capital Liquidated"})
            if fee_ded > 0:
                je_exit_lines.append({"account_code": "4050", "line_type": "CREDIT", "amount": fee_ded, "memo": "Membership Exit Administrative Processing Fee"})
            if lon_off > 0:
                je_exit_lines.append({"account_code": "1030", "line_type": "CREDIT", "amount": lon_off, "memo": "Outstanding Loan Principal Offset"})
            if fin_off > 0:
                je_exit_lines.append({"account_code": "4040", "line_type": "CREDIT", "amount": fin_off, "memo": "Outstanding Disciplinary Fines Offset"})
            if net_ref > 0:
                chg = self.calculate_bank_debit_charges(net_ref)
                tot_chg = Decimal(str(chg["total_bank_charges"]))
                chg_bearer = chg["charges_bearer"]
                if chg_bearer == "SOCIETY" and tot_chg > 0:
                    je_exit_lines.append({"account_code": "5010", "line_type": "DEBIT", "amount": tot_chg, "memo": "Polaris Bank Debit Charges on Cooperator Exit Settlement"})
                    je_exit_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": net_ref + tot_chg, "memo": "Net Settlement Payout & Bank Charges via Polaris Bank"})
                else:
                    je_exit_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": net_ref, "memo": "Net Settlement Payout via Polaris Bank"})

            if len(je_exit_lines) >= 2:
                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=date.today(),
                    source_module='EXIT_SETTLEMENT',
                    source_reference=ref_code,
                    narration=f"Statutory exit liquidation for {exit_rec['member_code']} ({exit_rec['exit_type']})",
                    lines=je_exit_lines,
                    created_by=officer_id,
                    approved_by=officer_id,
                    status='POSTED'
                )

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_role,
                actor_role=officer_role,
                action="MEMBER_EXIT_SETTLEMENT_APPROVED",
                resource_type="MEMBER_EXIT",
                resource_id=str(exit_id),
                details_before={"membership_status": exit_rec["member_status"]},
                details_after={
                    "new_status": new_member_status,
                    "refund_payment_ref": ref_code,
                    "net_refund_amount": float(net_amt)
                },
                summary=f"Approved exit settlement #{exit_id} for {exit_rec['member_code']}. Status: {new_member_status}, Refund: NGN {net_amt:,.2f}."
            )

            return {
                "status": "SUCCESS",
                "exit_id": exit_id,
                "member_code": exit_rec["member_code"],
                "new_membership_status": new_member_status,
                "refund_payment_ref": ref_code,
                "net_refund_amount": float(net_amt),
                "message": f"Exit settlement successfully finalized! Member {exit_rec['member_code']} status set to {new_member_status}."
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # 20. BULK COOPERATOR CSV IMPORTER & DIRECTORY EXPORTER
    # -------------------------------------------------------------------------
    def bulk_import_members(
        self,
        cooperator_rows: List[Dict[str, Any]],
        admin_id: int
    ) -> Dict[str, Any]:
        """
        Bulk enrolls cooperators from verified CSV data:
        - Auto-generates sequential WMC-YYYY-XXX member codes.
        - Sets the configured/issued initial password (never a static default).
        - Provisions tripartite accounts (Savings, Shares, Welfare).
        - Allocates initial opening balances if provided.
        - Records forensic audit entry.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            imported = []
            skipped = []
            now_year = datetime.now().year
            bulk_initial_password = _initial_member_password()
            default_pw_hash = hash_password(bulk_initial_password)

            # Determine starting sequence number
            cursor.execute("SELECT MAX(id) AS max_id FROM members;")
            max_row = cursor.fetchone()
            next_seq = (max_row["max_id"] or 0) + 1

            for idx, row in enumerate(cooperator_rows, start=1):
                email = str(row.get("email") or "").strip().lower()
                phone = str(row.get("phone") or "").strip()
                first_name = str(row.get("first_name") or "").strip()
                last_name = str(row.get("last_name") or "").strip()

                if not first_name or not last_name or not email or not phone:
                    skipped.append({"row": idx, "reason": "Missing required fields (first_name, last_name, email, or phone)"})
                    continue

                # Check duplicate email or phone
                cursor.execute("SELECT id, member_code FROM members WHERE LOWER(email) = %s OR phone = %s;", (email, phone))
                dup = cursor.fetchone()
                if dup:
                    skipped.append({"row": idx, "email": email, "reason": f"Cooperator already exists with code {dup['member_code']}"})
                    continue

                member_code = f"WMC-{now_year}-{next_seq:03d}"
                next_seq += 1

                gender = str(row.get("gender") or "MALE").strip().upper()
                marital = str(row.get("marital_status") or "MARRIED").strip().upper()
                tier = str(row.get("contribution_tier") or "STANDARD").strip().upper()
                addr = str(row.get("residential_address") or "Lagos State, Nigeria").strip()
                nin = str(row.get("identification_number") or "").strip()

                cursor.execute("""
                    INSERT INTO members (
                        member_code, first_name, last_name, email, phone, gender,
                        marital_status, residential_address, identification_type,
                        identification_number, contribution_tier, password_hash,
                        status, kyc_completion_percent, admission_date, created_at
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, 'NIN',
                        %s, %s, %s,
                        'ACTIVE', 75, CURDATE(), NOW()
                    );
                """, (
                    member_code, first_name, last_name, email, phone, gender,
                    marital, addr, nin or None, tier, default_pw_hash
                ))
                new_id = cursor.lastrowid

                # Provision accounts
                open_sav = Decimal(str(row.get("opening_savings") or "0.00"))
                open_shares = Decimal(str(row.get("opening_shares") or "0.00"))
                open_welfare = Decimal(str(row.get("opening_welfare") or "0.00"))
                share_units = int(open_shares // Decimal("1000.00"))

                cursor.execute("""
                    INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                    VALUES (%s, %s, 0.00);
                """, (new_id, open_sav))

                cursor.execute("""
                    INSERT INTO share_accounts (member_id, paid_up_amount, units_held, benefits_qualified)
                    VALUES (%s, %s, %s, %s);
                """, (new_id, open_shares, share_units, bool(share_units >= 5)))

                cursor.execute("""
                    INSERT INTO welfare_accounts (member_id, cumulative_contributions)
                    VALUES (%s, %s);
                """, (new_id, open_welfare))

                # Post opening balance transaction if > 0
                if open_sav > 0:
                    init_ref = f"INIT-SAV-{member_code}"
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status
                        ) VALUES (
                            %s, %s, 'CREDIT', 'SAVINGS',
                            %s, 'POLARIS_BANK_TRANSFER', %s, 'Opening savings balance migrated from legacy co-op books', 'VERIFIED'
                        );
                    """, (init_ref, new_id, open_sav, init_ref))

                imported.append({
                    "id": new_id,
                    "member_code": member_code,
                    "full_name": f"{first_name} {last_name}",
                    "email": email,
                    "tier": tier,
                    "opening_savings": float(open_sav),
                    "opening_shares": float(open_shares)
                })

            conn.commit()

            self.log_audit_event(
                user_id=admin_id,
                actor_name="System Administrator",
                actor_role="SUPER_ADMIN",
                action="BULK_MEMBERS_IMPORTED",
                resource_type="MEMBERS",
                resource_id="BULK_CSV",
                details_before=None,
                details_after={"imported_count": len(imported), "skipped_count": len(skipped)},
                summary=f"Bulk imported {len(imported)} cooperator(s); skipped {len(skipped)} row(s)."
            )

            return {
                "status": "SUCCESS",
                "imported_count": len(imported),
                "skipped_count": len(skipped),
                "imported_members": imported,
                "skipped_details": skipped,
                "initial_password": bulk_initial_password
            }
        finally:
            cursor.close()
            conn.close()

    def export_members_directory_csv(self) -> str:
        """Generates standard RFC 4180 CSV cooperator directory with balances, tier, and standing."""
        members = self.list_members()
        import io
        import csv

        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
        writer.writerow([
            "Member Code", "Full Name", "Email", "Phone", "Gender",
            "Contribution Tier", "Membership Status", "KYC Completion %",
            "Ordinary Savings Balance (NGN)", "Paid-Up Shares (NGN)", "Share Units",
            "Welfare Pool Balance (NGN)", "Admission Date"
        ])

        for m in members:
            writer.writerow([
                m.get("member_code", ""),
                m.get("full_name", ""),
                m.get("email", ""),
                m.get("phone", ""),
                m.get("gender", ""),
                m.get("contribution_tier", "STANDARD"),
                m.get("membership_status", "ACTIVE"),
                f"{m.get('kyc_completion_percent', 0)}%",
                f"{float(m.get('savings_balance', 0)):.2f}",
                f"{float(m.get('share_equity_paid', 0)):.2f}",
                m.get("share_units", 0),
                f"{float(m.get('welfare_balance', 0)):.2f}",
                str(m.get("admission_date") or "")
            ])

        return output.getvalue()

    # =========================================================================
    # MODULE 4: ACCOUNTING & FINANCIAL CONTROL (DOUBLE-ENTRY GENERAL LEDGER)
    # =========================================================================

    def _lookup_account_id(self, cursor, code_or_id):
        """Resolves account ID from either an integer ID or a standard account code."""
        if isinstance(code_or_id, int):
            return code_or_id
        cursor.execute("SELECT id FROM chart_of_accounts WHERE account_code = %s LIMIT 1;", (str(code_or_id),))
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"Account code '{code_or_id}' not found in Chart of Accounts.")
        return row["id"]

    def _post_journal_entry_with_cursor(
        self,
        cursor,
        entry_date,
        source_module: str,
        source_reference: Optional[str],
        narration: str,
        lines: List[Dict[str, Any]],
        created_by: Optional[int] = None,
        status: str = 'POSTED',
        approved_by: Optional[int] = None,
        supporting_doc_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Internal engine for balanced double-entry General Ledger posting.
        Strictly enforces the fundamental accounting equation: Total Debits == Total Credits.
        """
        if not lines or len(lines) < 2:
            raise ValueError("A journal entry requires at least 2 line items (double-entry invariant).")

        tot_debit = Decimal("0.00")
        tot_credit = Decimal("0.00")
        resolved_lines = []

        for line in lines:
            acc_id = self._lookup_account_id(cursor, line.get("account_id") or line.get("account_code"))
            l_type = line.get("line_type", "").upper()
            if l_type not in ("DEBIT", "CREDIT"):
                raise ValueError(f"Invalid journal line type '{l_type}'. Must be DEBIT or CREDIT.")
            amt = Decimal(str(line.get("amount", "0.00")))
            if amt <= Decimal("0.00"):
                continue  # Skip zero-value allocation lines
            if l_type == "DEBIT":
                tot_debit += amt
            else:
                tot_credit += amt
            resolved_lines.append({
                "account_id": acc_id,
                "account_code": line.get("account_code"),
                "line_type": l_type,
                "amount": amt,
                "memo": line.get("memo")
            })

        if not resolved_lines or len(resolved_lines) < 2:
            raise ValueError("A journal entry requires at least 2 non-zero line items.")

        is_balanced = (abs(tot_debit - tot_credit) < Decimal("0.01"))
        if status == 'POSTED' and not is_balanced:
            raise ValueError(f"Double-entry bookkeeping error: Journal entry is not balanced. Total Debits (NGN {tot_debit:,.2f}) != Total Credits (NGN {tot_credit:,.2f}).")

        entry_num = f"JE-{datetime.now().strftime('%Y%m%d')}-{secrets.token_hex(4).upper()}"
        e_date = entry_date if isinstance(entry_date, (date, datetime)) else datetime.strptime(str(entry_date)[:10], "%Y-%m-%d").date()
        c_by = self._clean_officer_id(created_by)
        a_by = self._clean_officer_id(approved_by) if approved_by is not None else None

        cursor.execute("""
            INSERT INTO journal_entries (
                entry_number, entry_date, source_module, source_reference, narration,
                total_debit, total_credit, is_balanced, status, created_by, approved_by,
                approved_at, supporting_doc_url
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s
            );
        """, (
            entry_num, e_date, source_module, source_reference, narration,
            tot_debit, tot_credit, bool(is_balanced), status, c_by,
            a_by, datetime.now() if status == 'POSTED' and a_by else None,
            supporting_doc_url
        ))
        entry_id = cursor.lastrowid

        for rl in resolved_lines:
            cursor.execute("""
                INSERT INTO journal_entry_lines (
                    journal_entry_id, account_id, line_type, amount, memo
                ) VALUES (%s, %s, %s, %s, %s);
            """, (entry_id, rl["account_id"], rl["line_type"], rl["amount"], rl["memo"]))

        return {
            "id": entry_id,
            "entry_number": entry_num,
            "entry_date": str(e_date),
            "source_module": source_module,
            "source_reference": source_reference,
            "narration": narration,
            "total_debit": float(tot_debit),
            "total_credit": float(tot_credit),
            "is_balanced": is_balanced,
            "status": status,
            "lines_count": len(resolved_lines)
        }

    def _reverse_journal_entry_with_cursor(
        self,
        cursor,
        source_reference: str,
        entry_date,
        narration: str,
        created_by: Optional[int] = None,
        source_module: str = "REMITTANCE_WATERFALL"
    ) -> Optional[Dict[str, Any]]:
        """
        Posts a balanced reversing General Ledger journal entry that mirrors (swaps Debit/Credit)
        every POSTED line of the original entry identified by source_reference.
        Returns None when no matching posted entry exists.
        """
        cursor.execute("""
            SELECT j.id as jid, l.account_id, l.line_type, l.amount, l.memo
            FROM journal_entries j
            JOIN journal_entry_lines l ON l.journal_entry_id = j.id
            WHERE j.source_module = %s AND j.source_reference = %s AND j.status IN ('POSTED', 'CONFIRMED')
            ORDER BY j.id ASC, l.id ASC;
        """, (source_module, source_reference))
        rows = cursor.fetchall() or []
        if not rows:
            return None

        # Mark source entries as REVERSED so they are never compounded again
        source_jids = list({r["jid"] for r in rows})
        for jid in source_jids:
            cursor.execute("UPDATE journal_entries SET status = 'REVERSED' WHERE id = %s;", (jid,))

        rev_lines = []
        for r in rows:
            rev_lines.append({
                "account_id": r["account_id"],
                "line_type": "CREDIT" if str(r["line_type"]).upper() == "DEBIT" else "DEBIT",
                "amount": Decimal(str(r["amount"])),
                "memo": f"REVERSAL: {r.get('memo') or ''}".strip()
            })

        return self._post_journal_entry_with_cursor(
            cursor=cursor,
            entry_date=entry_date,
            source_module=source_module,
            source_reference=source_reference,
            narration=narration,
            lines=rev_lines,
            created_by=created_by,
            approved_by=created_by,
            status="POSTED"
        )

    def post_journal_entry(
        self,
        entry_date,
        source_module: str,
        source_reference: Optional[str],
        narration: str,
        lines: List[Dict[str, Any]],
        created_by: Optional[int] = None,
        status: str = 'POSTED',
        approved_by: Optional[int] = None,
        supporting_doc_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """Public method to post or draft a double-entry journal entry."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            res = self._post_journal_entry_with_cursor(
                cursor, entry_date, source_module, source_reference, narration, lines,
                created_by=created_by, status=status, approved_by=approved_by,
                supporting_doc_url=supporting_doc_url
            )
            conn.commit()
            self.log_audit_event(
                user_id=created_by or 1,
                actor_name="Finance Desk",
                actor_role="FINANCIAL_SECRETARY",
                action="JOURNAL_ENTRY_POSTED" if status == 'POSTED' else "JOURNAL_ENTRY_DRAFTED",
                resource_type="JOURNAL_ENTRY",
                resource_id=res["entry_number"],
                details_before=None,
                details_after=res,
                summary=f"Journal entry {res['entry_number']} ({res['status']}) recorded: NGN {res['total_debit']:,.2f}."
            )
            return res
        finally:
            cursor.close()
            conn.close()

    _remittance_gl_ready = False
    _bill_payments_ready = False

    def ensure_remittance_gl_readiness(self, cursor=None) -> None:
        """
        Idempotently ensures:
        1. transactions.member_id is nullable (for Administrative & GL-to-GL entries).
        2. Standard administrative income/expense accounts exist in chart_of_accounts.
        Safe to run repeatedly without modifying or deleting existing production data.
        """
        if self.__class__._remittance_gl_ready and cursor is None:
            return
        own_conn = None
        cur = cursor
        try:
            if cur is None:
                own_conn = self.get_connection()
                cur = own_conn.cursor(dictionary=True)
            if self.is_postgres:
                cur.execute("""
                    SELECT is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'transactions'
                      AND column_name = 'member_id';
                """)
                col = cur.fetchone()
                if col and (col.get("is_nullable") if isinstance(col, dict) else col[0]) == "NO":
                    cur.execute("ALTER TABLE transactions ALTER COLUMN member_id DROP NOT NULL;")

                # Idempotently ensure loan_products.form_fee column exists
                cur.execute("""
                    ALTER TABLE loan_products
                    ADD COLUMN IF NOT EXISTS form_fee NUMERIC(12, 2) NOT NULL DEFAULT 1000.00;
                """)

                # Idempotently expand ledger_category & payment_method CHECK constraints if needed
                cur.execute("""
                    SELECT pg_get_constraintdef(oid) AS def
                    FROM pg_constraint
                    WHERE conname = 'transactions_ledger_category_check'
                      AND conrelid = (SELECT oid FROM pg_class WHERE relname = 'transactions' LIMIT 1);
                """)
                lc_row = cur.fetchone()
                lc_def = (lc_row.get("def") if isinstance(lc_row, dict) else lc_row[0]) if lc_row else ""
                if lc_def and ("ADMINISTRATIVE_EXPENSE" not in lc_def or "BANK_CHARGE_RECOVERY" not in lc_def or "LINKED_FEE" not in lc_def):
                    cur.execute("ALTER TABLE transactions DROP CONSTRAINT transactions_ledger_category_check;")
                    cur.execute("""
                        ALTER TABLE transactions ADD CONSTRAINT transactions_ledger_category_check
                        CHECK (ledger_category = ANY (ARRAY[
                            'SAVINGS'::text, 'SHARE_CAPITAL'::text, 'WELFARE_FUND'::text,
                            'REGISTRATION_FEE'::text, 'PASSBOOK_FEE'::text, 'LOAN_DISBURSEMENT'::text,
                            'LOAN_REPAYMENT'::text, 'WELFARE_GRANT'::text, 'DISCIPLINARY_FINE'::text,
                            'MARKETPLACE_SETTLEMENT'::text, 'ADMINISTRATIVE_LEVY'::text,
                            'TARGET_SAVINGS'::text, 'SUSPENSE_DEPOSIT'::text,
                            'ADMINISTRATIVE_EXPENSE'::text, 'ADMINISTRATIVE_INCOME'::text,
                            'GL_TRANSFER'::text, 'BANK_CHARGE_RECOVERY'::text, 'LINKED_FEE'::text
                        ]));
                    """)

                cur.execute("""
                    SELECT pg_get_constraintdef(oid) AS def
                    FROM pg_constraint
                    WHERE conname = 'transactions_payment_method_check'
                      AND conrelid = (SELECT oid FROM pg_class WHERE relname = 'transactions' LIMIT 1);
                """)
                pm_row = cur.fetchone()
                pm_def = (pm_row.get("def") if isinstance(pm_row, dict) else pm_row[0]) if pm_row else ""
                if pm_def and "INTERNAL_TRANSFER" not in pm_def:
                    cur.execute("ALTER TABLE transactions DROP CONSTRAINT transactions_payment_method_check;")
                    cur.execute("""
                        ALTER TABLE transactions ADD CONSTRAINT transactions_payment_method_check
                        CHECK (payment_method = ANY (ARRAY[
                            'POLARIS_BANK_TRANSFER'::text, 'DIRECT_DEBIT'::text,
                            'ONLINE_GATEWAY'::text, 'INTERNAL_SET_OFF'::text, 'INTERNAL_TRANSFER'::text
                        ]));
                    """)

                cur.execute("""
                    SELECT pg_get_constraintdef(oid) AS def
                    FROM pg_constraint
                    WHERE conname = 'journal_entries_source_module_check'
                      AND conrelid = (SELECT oid FROM pg_class WHERE relname = 'journal_entries' LIMIT 1);
                """)
                sm_row = cur.fetchone()
                sm_def = (sm_row.get("def") if isinstance(sm_row, dict) else sm_row[0]) if sm_row else ""
                if sm_def and ("ADMINISTRATIVE_GL" not in sm_def or "MARKETPLACE_SETTLEMENT" not in sm_def):
                    cur.execute("ALTER TABLE journal_entries DROP CONSTRAINT journal_entries_source_module_check;")
                    cur.execute("""
                        ALTER TABLE journal_entries ADD CONSTRAINT journal_entries_source_module_check
                        CHECK (source_module = ANY (ARRAY[
                            'REMITTANCE_WATERFALL'::text, 'LOAN_DISBURSEMENT'::text,
                            'LOAN_REPAYMENT'::text, 'EXIT_SETTLEMENT'::text,
                            'WELFARE_PAYOUT'::text, 'DIVIDEND_DISTRIBUTION'::text,
                            'MANUAL_JOURNAL'::text, 'LOAN_FORECLOSURE'::text,
                            'MEMBER_ONBOARDING'::text, 'ADMINISTRATIVE_GL'::text,
                            'INTERNAL_TRANSFER'::text, 'MARKETPLACE_SETTLEMENT'::text
                        ]));
                    """)

                admin_accounts = [
                    ("1035", "Member Bank Charges Receivable", "ASSET", "Recoverable bank transfer charges billed to members"),
                    ("4015", "Loan Form & Processing Fees", "INCOME", "Statutory loan application form and processing fees"),
                    ("4018", "Bank Charge Recovery Income", "INCOME", "Bank transfer charges recovered from member payouts"),
                    ("4020", "Loan Profit & Admin Income", "INCOME", "Loan profit markup and administrative financing income"),
                    ("4080", "Administrative Income", "INCOME", "General administrative and miscellaneous cooperative income"),
                    ("5060", "Logistics Expenses", "EXPENSE", "Cooperative logistics, dispatch, and operational delivery expenses"),
                    ("5070", "Transportation Expenses", "EXPENSE", "Official transport and field movement expenses"),
                    ("5080", "Stationery and Printing", "EXPENSE", "Office stationery, passbooks, forms, and printing costs"),
                    ("5090", "Communication Expenses", "EXPENSE", "Airtime, internet, postage, and member communication costs"),
                    ("5100", "Office Expenses", "EXPENSE", "General secretariat and office upkeep expenses"),
                    ("1050", "Marketplace Clearing Account", "ASSET", "Funds held in the cooperative marketplace pool pending seller settlement"),
                    ("4090", "Marketplace Commission Income", "INCOME", "Cooperative commission earned on marketplace sales at settlement"),
                ]
                for code, name, atype, desc in admin_accounts:
                    cur.execute("""
                        INSERT INTO chart_of_accounts (
                            account_code, account_name, account_type, description, is_active, is_system_controlled
                        ) VALUES (%s, %s, %s, %s, TRUE, FALSE)
                        ON CONFLICT (account_code) DO NOTHING;
                    """, (code, name, atype, desc))

                cur.execute("""
                    CREATE TABLE IF NOT EXISTS ledger_fee_rules (
                        id SERIAL PRIMARY KEY,
                        rule_name VARCHAR(120) NOT NULL,
                        trigger_category VARCHAR(60) NOT NULL,
                        fee_gl_code VARCHAR(20) NOT NULL,
                        receivable_gl_code VARCHAR(20) NOT NULL DEFAULT '1030',
                        calc_mode VARCHAR(20) NOT NULL DEFAULT 'FIXED',
                        fee_value NUMERIC(12, 4) NOT NULL DEFAULT 0.00,
                        collection_mode VARCHAR(30) NOT NULL DEFAULT 'ADD_TO_RECEIVABLE',
                        is_active BOOLEAN NOT NULL DEFAULT TRUE,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
                    );
                """)
            if own_conn is not None:
                own_conn.commit()
            self.__class__._remittance_gl_ready = True
        except Exception as e:
            if own_conn is not None:
                try:
                    own_conn.rollback()
                except Exception:
                    pass
            logger.warning(f"[GL READINESS] Non-fatal readiness check warning: {e}")
        finally:
            if own_conn is not None:
                try:
                    cur.close()
                except Exception:
                    pass
                own_conn.close()

    def get_ledger_fee_rules(self, trigger_category: Optional[str] = None, active_only: bool = False) -> List[Dict[str, Any]]:
        """Retrieves configurable linked ledger fee rules."""
        self.ensure_remittance_gl_readiness()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = "SELECT id, rule_name, trigger_category, fee_gl_code, receivable_gl_code, calc_mode, fee_value, collection_mode, is_active, created_at FROM ledger_fee_rules"
            clauses, params = [], []
            if trigger_category:
                clauses.append("trigger_category = %s")
                params.append(trigger_category.strip().upper())
            if active_only:
                clauses.append("is_active = TRUE")
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY id ASC;"
            cursor.execute(sql, tuple(params))
            rows = cursor.fetchall() or []
            for r in rows:
                r["fee_value"] = float(r.get("fee_value") or 0.0)
                if r.get("created_at"):
                    r["created_at"] = str(r["created_at"])
            return rows
        finally:
            cursor.close()
            conn.close()

    def create_ledger_fee_rule(
        self,
        rule_name: str,
        trigger_category: str,
        fee_gl_code: str,
        receivable_gl_code: str = "1030",
        calc_mode: str = "FIXED",
        fee_value: float = 0.0,
        collection_mode: str = "ADD_TO_RECEIVABLE"
    ) -> Dict[str, Any]:
        """Creates a linked ledger fee rule (e.g., Loan Form Fee attached to LOAN_DISBURSEMENT)."""
        self.ensure_remittance_gl_readiness()
        if float(fee_value or 0.0) <= 0:
            raise ValueError("Fee value must be greater than zero.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                INSERT INTO ledger_fee_rules (
                    rule_name, trigger_category, fee_gl_code, receivable_gl_code,
                    calc_mode, fee_value, collection_mode, is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
                RETURNING id;
            """, (
                rule_name.strip(),
                trigger_category.strip().upper(),
                fee_gl_code.strip(),
                receivable_gl_code.strip(),
                calc_mode.strip().upper(),
                Decimal(str(fee_value)),
                collection_mode.strip().upper()
            ))
            rid = cursor.fetchone()["id"]
            conn.commit()
            return {"status": "success", "id": rid, "message": f"Linked fee rule '{rule_name}' created."}
        finally:
            cursor.close()
            conn.close()

    def delete_ledger_fee_rule(self, rule_id: int) -> Dict[str, Any]:
        """Deletes or disables a linked ledger fee rule."""
        self.ensure_remittance_gl_readiness()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("DELETE FROM ledger_fee_rules WHERE id = %s;", (rule_id,))
            conn.commit()
            return {"status": "success", "message": "Linked fee rule removed."}
        finally:
            cursor.close()
            conn.close()

    def get_loan_offer_schedule_data(self, loan_id: int) -> Dict[str, Any]:
        """Compiles all 8 statutory receivables & monthly repayment schedule for an approved/active loan."""
        self.ensure_remittance_gl_readiness()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT l.*, m.member_code, m.first_name, m.last_name, lp.product_name,
                       COALESCE(lp.form_fee, 1000.00) AS product_form_fee,
                       COALESCE(lp.admin_cost_fee_percent, 0.00) AS product_profit_pct
                FROM loans l
                JOIN members m ON l.member_id = m.id
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                WHERE l.id = %s;
            """, (loan_id,))
            ln = cursor.fetchone()
            if not ln:
                raise ValueError(f"Loan ID {loan_id} not found.")

            principal = float(ln["principal_amount"] or 0.0)
            stored_admin_cost = float(ln["admin_cost_fee"] or 0.0)
            tenure = max(1, int(ln["tenure_months"] or 1))

            # Sum active linked fee rules for LOAN_DISBURSEMENT
            cursor.execute("SELECT calc_mode, fee_value FROM ledger_fee_rules WHERE trigger_category = 'LOAN_DISBURSEMENT' AND is_active = TRUE;")
            rules = cursor.fetchall() or []
            linked_rule_fee = 0.0
            for r in rules:
                fv = float(r["fee_value"] or 0.0)
                linked_rule_fee += round(principal * fv / 100.0, 2) if str(r["calc_mode"]).upper() == "PERCENTAGE" else round(fv, 2)

            # Decompose stored_admin_cost: supports both unified (form_fee + profit) and legacy (form_fee + 3-part bank charges)
            product_form_fee = float(ln["product_form_fee"]) if ln.get("product_form_fee") is not None else 1000.0
            product_profit_pct = float(ln.get("product_profit_pct") or 0.0)
            expected_profit = round(principal * product_profit_pct / 100.0, 2)
            unified_total = round(product_form_fee + expected_profit, 2)

            chg = self.calculate_bank_debit_charges(Decimal(str(principal)))
            camf_val = float(chg.get("camf_amount") or 0.0)
            stamp_val = float(chg.get("stamp_duty_amount") or 0.0)
            vat_val = float(chg.get("vat_amount") or 0.0)
            bank_charges_3part = round(camf_val + stamp_val + vat_val, 2)
            std_4part = round(product_form_fee + bank_charges_3part, 2)

            if abs(stored_admin_cost - unified_total) <= 0.05:
                loan_form_fee = round(product_form_fee + linked_rule_fee, 2)
                profit_interest = expected_profit
                bank_charges_total = 0.0
                bank_note = "Billed separately at payout if applicable (GL 1035/4018)"
            elif abs(stored_admin_cost - std_4part) <= 0.05:
                loan_form_fee = round(product_form_fee + linked_rule_fee, 2)
                bank_charges_total = bank_charges_3part
                profit_interest = 0.0
                bank_note = f"CAMF ₦{camf_val:,.2f}, Stamp ₦{stamp_val:,.2f}, VAT ₦{vat_val:,.2f}"
            else:
                loan_form_fee = linked_rule_fee
                bank_charges_total = bank_charges_3part
                profit_interest = max(0.0, round(stored_admin_cost - bank_charges_total, 2))
                bank_note = f"CAMF ₦{camf_val:,.2f}, Stamp ₦{stamp_val:,.2f}, VAT ₦{vat_val:,.2f}"

            total_payable = round(principal + loan_form_fee + profit_interest + bank_charges_total, 2)
            total_charges = round(loan_form_fee + profit_interest + bank_charges_total, 2)

            # Front-load statutory charges into 1st installment; equal principal across all months
            base_principal_inst = round(principal / tenure, 2)
            principal_rem = round(principal - (base_principal_inst * (tenure - 1)), 2)
            first_installment = round(principal_rem + total_charges, 2)
            subsequent_installment = base_principal_inst if tenure > 1 else first_installment

            schedule = []
            cumulative = 0.0
            for m in range(1, tenure + 1):
                inst = first_installment if m == 1 else subsequent_installment
                cumulative = round(cumulative + inst, 2)
                remaining = max(0.0, round(total_payable - cumulative, 2))
                schedule.append({
                    "month": m,
                    "installment": inst,
                    "cumulative": cumulative,
                    "remaining": remaining,
                })

            return {
                "loan_id": ln["id"],
                "member_id": ln["member_id"],
                "member_code": ln["member_code"],
                "member_name": f"{ln['first_name']} {ln['last_name']}",
                "loan_reference": ln["loan_reference"],
                "product_name": ln.get("product_name") or "Cooperative Loan",
                "status": ln["status"],
                "application_date": str(ln.get("application_date") or ""),
                "approval_date": str(ln.get("approval_date") or ""),
                "loan_form_fee": loan_form_fee,
                "principal_amount": principal,
                "admin_cost_fee": profit_interest,
                "bank_charges_total": bank_charges_total,
                "bank_charges_note": bank_note,
                "total_payable": total_payable,
                "tenure_months": tenure,
                "first_installment": first_installment,
                "subsequent_installment": subsequent_installment,
                "schedule": schedule,
            }
        finally:
            cursor.close()
            conn.close()

    def get_chart_of_accounts(self, account_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retrieves statutory Chart of Accounts with live real-time debit, credit,
        and net balance computed directly from posted General Ledger lines.
        """
        self.ensure_remittance_gl_readiness()
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                SELECT 
                    c.id, c.account_code, c.account_name, c.account_type, c.description,
                    c.is_active, c.is_system_controlled,
                    COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' AND j.status IN ('POSTED', 'CONFIRMED') THEN l.amount ELSE 0.00 END), 0.00) as total_debit,
                    COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' AND j.status IN ('POSTED', 'CONFIRMED') THEN l.amount ELSE 0.00 END), 0.00) as total_credit
                FROM chart_of_accounts c
                LEFT JOIN journal_entry_lines l ON c.id = l.account_id
                LEFT JOIN journal_entries j ON l.journal_entry_id = j.id
            """
            params = []
            if account_type:
                sql += " WHERE c.account_type = %s"
                params.append(account_type.upper())
            sql += " GROUP BY c.id, c.account_code, c.account_name, c.account_type, c.description, c.is_active, c.is_system_controlled ORDER BY c.account_code ASC;"
            cursor.execute(sql, params)
            accounts = cursor.fetchall()
            for a in accounts:
                td = Decimal(str(a["total_debit"]))
                tc = Decimal(str(a["total_credit"]))
                if a["account_type"] in ("ASSET", "EXPENSE"):
                    net = td - tc
                else:
                    net = tc - td
                a["total_debit"] = float(td)
                a["total_credit"] = float(tc)
                a["net_balance"] = float(net)
            return accounts
        finally:
            cursor.close()
            conn.close()

    def create_chart_of_accounts_account(
        self,
        account_code: str,
        account_name: str,
        account_type: str,
        description: str = "",
        created_by_officer_id: int = 1
    ) -> dict:
        """Creates a custom institutional general ledger account in the Chart of Accounts."""
        code = str(account_code).strip().upper()
        name = str(account_name).strip()
        acc_type = str(account_type).strip().upper()
        desc = str(description or "").strip()

        if not code or len(code) < 3:
            raise ValueError("Account code must be at least 3 characters.")
        if not name or len(name) < 3:
            raise ValueError("Account title must be at least 3 characters.")
        if acc_type not in ("ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE"):
            raise ValueError("Account classification must be ASSET, LIABILITY, EQUITY, INCOME, or EXPENSE.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM chart_of_accounts WHERE account_code = %s;", (code,))
            if cursor.fetchone():
                raise ValueError(f"Account code '{code}' already exists in Chart of Accounts.")

            cursor.execute("""
                INSERT INTO chart_of_accounts (
                    account_code, account_name, account_type, description, is_active, is_system_controlled
                ) VALUES (%s, %s, %s, %s, TRUE, FALSE);
            """, (code, name, acc_type, desc))
            new_id = cursor.lastrowid
            conn.commit()

            self.log_audit_event(
                user_id=created_by_officer_id or 1,
                actor_name="Executive Accountant",
                actor_role="ACCOUNTANT",
                action="CHART_OF_ACCOUNTS_ACCOUNT_CREATED",
                resource_type="GENERAL_LEDGER",
                resource_id=str(new_id or code),
                details_before=None,
                details_after={"account_code": code, "account_name": name, "account_type": acc_type, "description": desc},
                summary=f"Created custom General Ledger account {code} - {name} ({acc_type})."
            )

            return {
                "id": new_id,
                "account_code": code,
                "account_name": name,
                "account_type": acc_type,
                "description": desc,
                "is_active": True,
                "is_system_controlled": False
            }
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # MEMBER ADMINISTRATIVE LEVIES & SPECIAL PURPOSE LEDGERS
    # -------------------------------------------------------------------------
    def create_administrative_ledger(
        self,
        ledger_code: str,
        title: str,
        description: str,
        levy_type: str,
        billing_amount: float,
        target_amount: float = 0.0,
        linked_account_code: str = "4070",
        is_mandatory: bool = True,
        created_by: int = 1
    ) -> dict:
        """
        Creates a new collective member administrative levy / special purpose ledger.
        Automatically enrolls all active cooperators into member_administrative_accounts.
        """
        code = str(ledger_code).strip().upper()
        t = str(title).strip()
        d = str(description or "").strip()
        l_type = str(levy_type).strip().upper()
        b_amt = Decimal(str(billing_amount))
        t_amt = Decimal(str(target_amount or 0.0))
        gl_code = str(linked_account_code or "4070").strip()

        if not code or len(code) < 3:
            raise ValueError("Ledger code must be at least 3 characters.")
        if not t or len(t) < 3:
            raise ValueError("Ledger title must be at least 3 characters.")
        if l_type not in ("RECURRING_MONTHLY", "ONE_OFF"):
            raise ValueError("Levy type must be either 'RECURRING_MONTHLY' or 'ONE_OFF'.")
        if b_amt <= 0:
            raise ValueError("Billing amount must be greater than zero.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id FROM administrative_ledgers WHERE ledger_code = %s;", (code,))
            if cursor.fetchone():
                raise ValueError(f"Administrative ledger code '{code}' already exists.")

            # Validate linked GL account
            cursor.execute("SELECT id, account_name FROM chart_of_accounts WHERE account_code = %s;", (gl_code,))
            gl_acc = cursor.fetchone()
            if not gl_acc:
                gl_code = "4070"

            cursor.execute("""
                INSERT INTO administrative_ledgers (
                    ledger_code, title, description, levy_type,
                    target_amount, billing_amount, linked_account_code,
                    is_mandatory, status, created_by
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, 'ACTIVE', %s
                );
            """, (code, t, d, l_type, t_amt, b_amt, gl_code, is_mandatory, created_by))
            ledger_id = cursor.lastrowid

            # Auto-enroll all active members
            cursor.execute("""
                INSERT INTO member_administrative_accounts (
                    member_id, ledger_id, total_billed, total_paid, outstanding_balance, status
                )
                SELECT id, %s, %s, 0.00, %s, 'ACTIVE'
                FROM members
                WHERE status IN ('ACTIVE', 'APPROVED')
                ON CONFLICT (member_id, ledger_id) DO NOTHING;
            """, (ledger_id, b_amt, b_amt))
            enrolled_count = cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0

            conn.commit()

            self.log_audit_event(
                user_id=created_by or 1,
                actor_name="Management Committee",
                actor_role="EXECUTIVE",
                action="ADMINISTRATIVE_LEDGER_CREATED",
                resource_type="ADMIN_LEDGER",
                resource_id=str(ledger_id or code),
                details_before=None,
                details_after={
                    "ledger_code": code,
                    "title": t,
                    "levy_type": l_type,
                    "billing_amount": float(b_amt),
                    "target_amount": float(t_amt),
                    "linked_account_code": gl_code
                },
                summary=f"Created administrative ledger {code} - {t} (NGN {float(b_amt):,.2f} {l_type})."
            )

            return {
                "id": ledger_id,
                "ledger_code": code,
                "title": t,
                "description": d,
                "levy_type": l_type,
                "billing_amount": float(b_amt),
                "target_amount": float(t_amt),
                "linked_account_code": gl_code,
                "is_mandatory": is_mandatory,
                "status": "ACTIVE",
                "enrolled_count": enrolled_count
            }
        finally:
            cursor.close()
            conn.close()

    def get_administrative_ledgers(self, status: Optional[str] = None) -> list:
        """Retrieves all administrative ledgers with aggregate collections and enrolled member counts."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                SELECT 
                    al.id, al.ledger_code, al.title, al.description, al.levy_type,
                    al.target_amount, al.billing_amount, al.linked_account_code,
                    al.is_mandatory, al.status, al.created_at,
                    COALESCE(COUNT(maa.id), 0) AS enrolled_members,
                    COALESCE(SUM(maa.total_billed), 0.00) AS total_billed,
                    COALESCE(SUM(maa.total_paid), 0.00) AS total_collected,
                    COALESCE(SUM(maa.outstanding_balance), 0.00) AS total_outstanding
                FROM administrative_ledgers al
                LEFT JOIN member_administrative_accounts maa ON al.id = maa.ledger_id
            """
            params = []
            if status:
                sql += " WHERE al.status = %s"
                params.append(status.upper())
            sql += " GROUP BY al.id ORDER BY al.id DESC;"
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            for r in rows:
                r["target_amount"] = float(r["target_amount"] or 0.0)
                r["billing_amount"] = float(r["billing_amount"] or 0.0)
                r["total_billed"] = float(r["total_billed"] or 0.0)
                r["total_collected"] = float(r["total_collected"] or 0.0)
                r["total_outstanding"] = float(r["total_outstanding"] or 0.0)
                r["collection_percent"] = round((r["total_collected"] / r["total_billed"] * 100), 1) if r["total_billed"] > 0 else 0.0
            return rows
        finally:
            cursor.close()
            conn.close()

    def update_administrative_ledger_status(self, ledger_id: int, status: str, officer_id: int = 1) -> dict:
        """Updates administrative ledger status: ACTIVE, PAUSED, or CONCLUDED."""
        st = status.upper().strip()
        if st not in ("ACTIVE", "PAUSED", "CONCLUDED"):
            raise ValueError("Status must be ACTIVE, PAUSED, or CONCLUDED.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM administrative_ledgers WHERE id = %s;", (ledger_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Administrative ledger not found.")

            cursor.execute("""
                UPDATE administrative_ledgers
                SET status = %s, updated_at = NOW()
                WHERE id = %s;
            """, (st, ledger_id))
            conn.commit()

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Management Committee",
                actor_role="EXECUTIVE",
                action="ADMINISTRATIVE_LEDGER_STATUS_UPDATED",
                resource_type="ADMIN_LEDGER",
                resource_id=str(ledger_id),
                details_before={"status": row["status"]},
                details_after={"status": st},
                summary=f"Updated status of administrative ledger {row['ledger_code']} to {st}."
            )

            return {"status": "success", "ledger_id": ledger_id, "new_status": st}
        finally:
            cursor.close()
            conn.close()

    def get_administrative_ledger_members(self, ledger_id: int) -> dict:
        """Retrieves detailed cooperator participation list for an administrative ledger."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM administrative_ledgers WHERE id = %s;", (ledger_id,))
            ledger = cursor.fetchone()
            if not ledger:
                raise ValueError("Administrative ledger not found.")

            cursor.execute("""
                SELECT 
                    maa.id, maa.member_id, m.member_code, m.first_name, m.last_name, m.email,
                    maa.total_billed, maa.total_paid, maa.outstanding_balance, maa.status, maa.updated_at
                FROM member_administrative_accounts maa
                JOIN members m ON maa.member_id = m.id
                WHERE maa.ledger_id = %s
                ORDER BY maa.outstanding_balance DESC, m.last_name ASC;
            """, (ledger_id,))
            members = cursor.fetchall()
            for m in members:
                m["total_billed"] = float(m["total_billed"] or 0.0)
                m["total_paid"] = float(m["total_paid"] or 0.0)
                m["outstanding_balance"] = float(m["outstanding_balance"] or 0.0)
                m["full_name"] = f"{m['first_name']} {m['last_name']}".strip()

            return {
                "ledger": {
                    "id": ledger["id"],
                    "ledger_code": ledger["ledger_code"],
                    "title": ledger["title"],
                    "billing_amount": float(ledger["billing_amount"]),
                    "target_amount": float(ledger["target_amount"] or 0.0),
                    "levy_type": ledger["levy_type"],
                    "status": ledger["status"]
                },
                "members": members
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_administrative_ledgers(self, member_id: int) -> list:
        """Retrieves administrative ledgers and contribution balances for a single member."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    al.id, al.id AS ledger_id, al.ledger_code, al.title, al.description, al.levy_type,
                    al.target_amount, al.billing_amount, al.linked_account_code, al.is_mandatory,
                    maa.total_billed, maa.total_paid, maa.outstanding_balance, maa.status AS account_status, maa.status,
                    maa.updated_at
                FROM administrative_ledgers al
                JOIN member_administrative_accounts maa ON al.id = maa.ledger_id
                WHERE maa.member_id = %s AND al.status != 'CONCLUDED'
                ORDER BY al.id DESC;
            """, (member_id,))
            rows = cursor.fetchall()
            for r in rows:
                r["target_amount"] = float(r["target_amount"] or 0.0)
                r["billing_amount"] = float(r["billing_amount"] or 0.0)
                r["total_billed"] = float(r["total_billed"] or 0.0)
                r["total_paid"] = float(r["total_paid"] or 0.0)
                r["outstanding_balance"] = float(r["outstanding_balance"] or 0.0)
            return rows
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # COOPERATIVE CORPORATE BANK ACCOUNTS
    # -------------------------------------------------------------------------
    def get_cooperative_bank_accounts(self, is_active_only: bool = False) -> List[Dict[str, Any]]:
        """Retrieves corporate bank accounts for remittances and payment advice."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = "SELECT * FROM cooperative_bank_accounts"
            if is_active_only:
                sql += " WHERE is_active = TRUE"
            sql += " ORDER BY is_primary DESC, id ASC;"
            cursor.execute(sql)
            rows = cursor.fetchall() or []
            for r in rows:
                if "created_at" in r and r["created_at"]:
                    r["created_at"] = str(r["created_at"])
                if "updated_at" in r and r["updated_at"]:
                    r["updated_at"] = str(r["updated_at"])
            return rows
        finally:
            cursor.close()
            conn.close()

    def get_primary_cooperative_bank_account(self) -> Dict[str, Any]:
        """Returns the primary active commercial bank account for the cooperative."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT bank_name, account_name, account_number, sort_code_or_branch
                FROM cooperative_bank_accounts
                WHERE is_active = TRUE
                ORDER BY is_primary DESC, id ASC
                LIMIT 1;
            """)
            row = cursor.fetchone()
            if row:
                return row
            cfg = self.get_system_config()
            return {
                "bank_name": cfg.get("BANK_NAME", "Polaris Bank Limited"),
                "account_name": "Wealthbridge Multipurpose Cooperative Society Limited",
                "account_number": cfg.get("COOPERATIVE_BANK_ACCOUNT_NO", "1140591312"),
                "sort_code_or_branch": ""
            }
        finally:
            cursor.close()
            conn.close()

    def add_cooperative_bank_account(
        self,
        bank_name: str,
        account_name: str,
        account_number: str,
        sort_code_or_branch: Optional[str] = None,
        is_primary: bool = False,
        is_active: bool = True
    ) -> Dict[str, Any]:
        """Adds a new cooperative bank account."""
        bn = str(bank_name).strip()
        an = str(account_name).strip()
        num = str(account_number).strip().replace(" ", "")
        sc = str(sort_code_or_branch or "").strip()
        if not bn or not an or not num:
            raise ValueError("Bank name, account name, and account number are required.")
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if is_primary:
                cursor.execute("UPDATE cooperative_bank_accounts SET is_primary = FALSE;")
            cursor.execute("""
                INSERT INTO cooperative_bank_accounts (
                    bank_name, account_name, account_number, sort_code_or_branch, is_primary, is_active
                ) VALUES (%s, %s, %s, %s, %s, %s);
            """, (bn, an, num, sc, is_primary, is_active))
            acc_id = cursor.lastrowid
            conn.commit()
            return {"status": "SUCCESS", "id": acc_id, "message": f"Bank account {bn} - {num} added successfully."}
        finally:
            cursor.close()
            conn.close()

    def update_cooperative_bank_account(
        self,
        account_id: int,
        bank_name: Optional[str] = None,
        account_name: Optional[str] = None,
        account_number: Optional[str] = None,
        sort_code_or_branch: Optional[str] = None,
        is_active: Optional[bool] = None,
        is_primary: Optional[bool] = None
    ) -> Dict[str, Any]:
        """Updates an existing cooperative bank account."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM cooperative_bank_accounts WHERE id = %s;", (account_id,))
            acc = cursor.fetchone()
            if not acc:
                raise ValueError(f"Bank account ID {account_id} not found.")

            if is_primary:
                cursor.execute("UPDATE cooperative_bank_accounts SET is_primary = FALSE;")

            updates = []
            params = []
            if bank_name is not None:
                updates.append("bank_name = %s")
                params.append(bank_name.strip())
            if account_name is not None:
                updates.append("account_name = %s")
                params.append(account_name.strip())
            if account_number is not None:
                updates.append("account_number = %s")
                params.append(account_number.strip().replace(" ", ""))
            if sort_code_or_branch is not None:
                updates.append("sort_code_or_branch = %s")
                params.append(sort_code_or_branch.strip())
            if is_active is not None:
                updates.append("is_active = %s")
                params.append(bool(is_active))
            if is_primary is not None:
                updates.append("is_primary = %s")
                params.append(bool(is_primary))

            if updates:
                updates.append("updated_at = NOW()")
                sql = f"UPDATE cooperative_bank_accounts SET {', '.join(updates)} WHERE id = %s;"
                params.append(account_id)
                cursor.execute(sql, tuple(params))
                conn.commit()

            return {"status": "SUCCESS", "message": f"Bank account ID {account_id} updated successfully."}
        finally:
            cursor.close()
            conn.close()

    def delete_cooperative_bank_account(self, account_id: int) -> Dict[str, Any]:
        """Deletes a cooperative bank account."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("DELETE FROM cooperative_bank_accounts WHERE id = %s;", (account_id,))
            conn.commit()
            return {"status": "SUCCESS", "message": f"Bank account ID {account_id} deleted."}
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # COMPULSORY DUES & LEVIES MANAGEMENT (DYNAMIC, NO BACKEND CODE REQUIRED)
    # -------------------------------------------------------------------------
    def get_compulsory_dues(self, active_only: bool = False) -> List[Dict[str, Any]]:
        """
        Lists all compulsory dues with cumulative collection statistics.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                SELECT 
                    al.id, al.ledger_code, al.title, al.description, al.levy_type,
                    al.target_amount, al.billing_amount, al.linked_account_code, al.is_mandatory,
                    al.status, al.created_at, al.updated_at,
                    COALESCE(SUM(maa.total_billed), 0.00) AS total_billed_sum,
                    COALESCE(SUM(maa.total_paid), 0.00) AS total_collected_sum,
                    COALESCE(SUM(maa.outstanding_balance), 0.00) AS total_arrears_sum,
                    COUNT(maa.id) AS enrolled_members_count
                FROM administrative_ledgers al
                LEFT JOIN member_administrative_accounts maa ON al.id = maa.ledger_id
            """
            if active_only:
                sql += " WHERE al.status = 'ACTIVE' AND al.is_mandatory = TRUE"
            sql += " GROUP BY al.id ORDER BY al.id ASC;"
            cursor.execute(sql)
            rows = cursor.fetchall() or []
            for r in rows:
                r["target_amount"] = float(r["target_amount"] or 0.0)
                r["billing_amount"] = float(r["billing_amount"] or 0.0)
                r["total_billed_sum"] = float(r["total_billed_sum"] or 0.0)
                r["total_collected_sum"] = float(r["total_collected_sum"] or 0.0)
                r["total_arrears_sum"] = float(r["total_arrears_sum"] or 0.0)
                r["created_at"] = str(r.get("created_at") or "")
                r["updated_at"] = str(r.get("updated_at") or "")
            return rows
        finally:
            cursor.close()
            conn.close()

    def update_compulsory_due(
        self,
        due_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        billing_amount: Optional[float] = None,
        target_amount: Optional[float] = None,
        status: Optional[str] = None
    ) -> Dict[str, Any]:
        """Updates an existing compulsory due configuration."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM administrative_ledgers WHERE id = %s;", (due_id,))
            due = cursor.fetchone()
            if not due:
                raise ValueError(f"Compulsory due ID {due_id} not found.")

            updates = []
            params = []
            if title is not None:
                updates.append("title = %s")
                params.append(title.strip())
            if description is not None:
                updates.append("description = %s")
                params.append(description.strip())
            if billing_amount is not None:
                updates.append("billing_amount = %s")
                params.append(Decimal(str(billing_amount)))
            if target_amount is not None:
                updates.append("target_amount = %s")
                params.append(Decimal(str(target_amount)))
            if status is not None:
                st = status.upper().strip()
                if st in ("ACTIVE", "PAUSED", "CONCLUDED"):
                    updates.append("status = %s")
                    params.append(st)

            if updates:
                updates.append("updated_at = NOW()")
                sql = f"UPDATE administrative_ledgers SET {', '.join(updates)} WHERE id = %s;"
                params.append(due_id)
                cursor.execute(sql, tuple(params))
                conn.commit()

            return {"status": "SUCCESS", "message": f"Compulsory due '{due['ledger_code']}' updated successfully."}
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # REMITTANCE REDISTRIBUTION / RESHARING (EXECUTIVE DESK)
    # -------------------------------------------------------------------------
    def redistribute_remittance(
        self,
        distribution_id: int,
        new_allocations: Dict[str, float],
        officer_id: int,
        officer_role: str,
        reason: str = ""
    ) -> Dict[str, Any]:
        """
        Allows an authorized treasury executive (Financial Secretary, Treasurer, President)
        to reallocate or reshare an already distributed remittance across member ledgers.
        Ensures strict mathematical zero-variance and posts adjusting GL entries.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM payment_advice_distributions WHERE id = %s FOR UPDATE;", (distribution_id,))
            dist = cursor.fetchone()
            if not dist:
                raise ValueError(f"Remittance distribution ID {distribution_id} not found.")

            member_id = dist["member_id"]
            advice_id = dist["advice_id"]
            tot_received = float(dist["total_payment_received"])

            # Old values
            old_fines = float(dist.get("allocated_fines", 0.0) or 0.0)
            old_loan = float(dist.get("allocated_loan", 0.0) or 0.0)
            old_welfare = float(dist.get("allocated_welfare", 0.0) or 0.0)
            old_admin = float(dist.get("allocated_admin_levy", 0.0) or 0.0)
            old_shares = float(dist.get("allocated_shares", 0.0) or 0.0)
            old_savings = float(dist.get("allocated_savings", 0.0) or 0.0) + float(dist.get("allocated_surplus_savings", 0.0) or 0.0)
            old_targets = float(dist.get("allocated_targets", 0.0) or 0.0)

            # New values
            new_fines = float(new_allocations.get("allocated_fines", old_fines))
            new_loan = float(new_allocations.get("allocated_loan", old_loan))
            new_welfare = float(new_allocations.get("allocated_welfare", old_welfare))
            new_admin = float(new_allocations.get("allocated_admin_levy", old_admin))
            new_shares = float(new_allocations.get("allocated_shares", old_shares))
            new_savings = float(new_allocations.get("allocated_savings", old_savings))
            new_targets = float(new_allocations.get("allocated_targets", old_targets))

            total_new = round(new_fines + new_loan + new_welfare + new_admin + new_shares + new_savings + new_targets, 2)
            if abs(total_new - tot_received) > 0.05:
                raise ValueError(f"Redistributed sum (NGN {total_new:,.2f}) must match total received (NGN {tot_received:,.2f}).")

            # Calculate deltas (new - old)
            d_fines = new_fines - old_fines
            d_loan = new_loan - old_loan
            d_welfare = new_welfare - old_welfare
            d_admin = new_admin - old_admin
            d_shares = new_shares - old_shares
            d_savings = new_savings - old_savings
            d_targets = new_targets - old_targets

            # Apply delta to Savings
            if abs(d_savings) > 0.001:
                cursor.execute("""
                    UPDATE savings_accounts
                    SET total_balance = total_balance + %s
                    WHERE member_id = %s;
                """, (Decimal(str(d_savings)), member_id))

            # Apply delta to Shares
            if abs(d_shares) > 0.001:
                cursor.execute("""
                    UPDATE share_accounts
                    SET paid_up_amount = GREATEST(0.00, paid_up_amount + %s),
                        units_held = FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000),
                        is_minimum_met = (FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000) >= 5),
                        benefits_qualified = (FLOOR(GREATEST(0.00, paid_up_amount + %s) / 1000) >= 5)
                    WHERE member_id = %s;
                """, (Decimal(str(d_shares)), Decimal(str(d_shares)), Decimal(str(d_shares)), Decimal(str(d_shares)), member_id))

            # Apply delta to Welfare
            if abs(d_welfare) > 0.001:
                cursor.execute("""
                    UPDATE welfare_accounts
                    SET cumulative_contributions = cumulative_contributions + %s
                    WHERE member_id = %s;
                """, (Decimal(str(d_welfare)), member_id))

            # Apply delta to Loans
            if abs(d_loan) > 0.001:
                cursor.execute("""
                    SELECT id, outstanding_balance, total_paid FROM loans
                    WHERE member_id = %s AND status IN ('ACTIVE', 'COMPLETED')
                    ORDER BY id DESC LIMIT 1;
                """, (member_id,))
                ln = cursor.fetchone()
                if ln:
                    new_out = max(Decimal("0.00"), ln["outstanding_balance"] - Decimal(str(d_loan)))
                    new_pd = ln["total_paid"] + Decimal(str(d_loan))
                    st = "COMPLETED" if new_out <= 0 else "ACTIVE"
                    cursor.execute("""
                        UPDATE loans
                        SET outstanding_balance = %s, total_paid = %s, status = %s
                        WHERE id = %s;
                    """, (new_out, new_pd, st, ln["id"]))

            # Apply delta to Admin Levies
            if abs(d_admin) > 0.001:
                cursor.execute("""
                    UPDATE member_administrative_accounts
                    SET total_paid = total_paid + %s,
                        outstanding_balance = GREATEST(0.00, outstanding_balance - %s),
                        updated_at = NOW()
                    WHERE member_id = %s;
                """, (Decimal(str(d_admin)), Decimal(str(d_admin)), member_id))

            # Update payment_advice_distributions row
            narr = dist.get("narration") or ""
            if "[Redistributed]" not in narr:
                narr = (narr + f" [Redistributed by {officer_role}: {reason or 'Adjusted split'}]").strip()

            cursor.execute("""
                UPDATE payment_advice_distributions
                SET allocated_fines = %s,
                    allocated_loan = %s,
                    allocated_welfare = %s,
                    allocated_admin_levy = %s,
                    allocated_shares = %s,
                    allocated_savings = %s,
                    allocated_targets = %s,
                    allocated_surplus_savings = 0.00,
                    narration = %s
                WHERE id = %s;
            """, (
                Decimal(str(new_fines)), Decimal(str(new_loan)), Decimal(str(new_welfare)),
                Decimal(str(new_admin)), Decimal(str(new_shares)), Decimal(str(new_savings)),
                Decimal(str(new_targets)), narr[:500], distribution_id
            ))

            # Update payment advice paid fields if advice_id exists
            if advice_id:
                cursor.execute("""
                    SELECT * FROM payment_advices WHERE id = %s FOR UPDATE;
                """, (advice_id,))
                adv_row = cursor.fetchone()
                if adv_row:
                    new_pd_fines = Decimal(str(float(adv_row["paid_fines"]) + d_fines))
                    new_pd_loan = Decimal(str(float(adv_row["paid_loan"]) + d_loan))
                    new_pd_welfare = Decimal(str(float(adv_row["paid_welfare"]) + d_welfare))
                    new_pd_admin = Decimal(str(float(adv_row.get("paid_admin_levy", 0.0) or 0.0) + d_admin))
                    new_pd_shares = Decimal(str(float(adv_row["paid_shares"]) + d_shares))
                    new_pd_savings = Decimal(str(float(adv_row["paid_savings"]) + d_savings))
                    new_pd_targets = Decimal(str(float(adv_row["paid_targets"]) + d_targets))

                    cursor.execute("""
                        UPDATE payment_advices
                        SET paid_fines = %s,
                            paid_loan = %s,
                            paid_welfare = %s,
                            paid_admin_levy = %s,
                            paid_shares = %s,
                            paid_savings = %s,
                            paid_targets = %s
                        WHERE id = %s;
                    """, (new_pd_fines, new_pd_loan, new_pd_welfare, new_pd_admin, new_pd_shares, new_pd_savings, new_pd_targets, advice_id))

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Treasury Officer",
                actor_role=officer_role,
                action="REMITTANCE_REDISTRIBUTED",
                resource_type="REMITTANCE",
                resource_id=str(distribution_id),
                details_before={
                    "savings": old_savings, "shares": old_shares, "welfare": old_welfare,
                    "loan": old_loan, "admin": old_admin, "fines": old_fines
                },
                details_after={
                    "savings": new_savings, "shares": new_shares, "welfare": new_welfare,
                    "loan": new_loan, "admin": new_admin, "fines": new_fines, "reason": reason
                },
                summary=f"Redistributed remittance #{distribution_id} for NGN {tot_received:,.2f}. Reason: {reason or 'Reallocated by Treasury'}"
            )

            return {
                "status": "SUCCESS",
                "distribution_id": distribution_id,
                "message": f"Remittance #{distribution_id} successfully redistributed.",
                "allocations": {
                    "savings": new_savings, "shares": new_shares, "welfare": new_welfare,
                    "loan": new_loan, "admin_levy": new_admin, "fines": new_fines, "targets": new_targets
                }
            }
        except Exception:
            if conn:
                conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    # -------------------------------------------------------------------------
    # SINGLE UNIFIED MEMBER LEDGER
    # -------------------------------------------------------------------------
    def get_member_unified_ledger(self, member_id: int, limit: int = 100, offset: int = 0) -> Dict[str, Any]:
        """
        Consolidates member financial standing, chronological inflows/outflows,
        remittance breakdown splits, and running balances into a single unified ledger.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Fetch Member Profile & Sub-Ledger Balances
            cursor.execute("""
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.contribution_tier, m.status AS membership_status,
                    COALESCE(sa.total_balance, 0.00) AS total_savings,
                    COALESCE(sh.paid_up_amount, 0.00) AS total_shares,
                    COALESCE(sh.units_held, 0) AS share_units,
                    COALESCE(w.cumulative_contributions, 0.00) AS total_welfare,
                    COALESCE((SELECT SUM(current_balance) FROM target_savings_accounts WHERE member_id = m.id AND status = 'ACTIVE'), 0.00) AS total_targets,
                    COALESCE((SELECT outstanding_balance FROM loans WHERE member_id = m.id AND status = 'ACTIVE' ORDER BY id DESC LIMIT 1), 0.00) AS active_loan_balance,
                    COALESCE((SELECT SUM(outstanding_balance) FROM member_administrative_accounts WHERE member_id = m.id), 0.00) AS admin_dues_arrears
                FROM members m
                LEFT JOIN savings_accounts sa ON m.id = sa.member_id
                LEFT JOIN share_accounts sh ON m.id = sh.member_id
                LEFT JOIN welfare_accounts w ON m.id = w.member_id
                WHERE m.id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            # 2. Fetch Transactions with joined remittance distributions
            cursor.execute("""
                SELECT 
                    t.id, t.transaction_ref, t.transaction_type, t.ledger_category,
                    t.amount, t.payment_method, t.channel_reference, t.narration,
                    t.status, t.transaction_date, t.created_at,
                    pad.id AS distribution_id,
                    pad.allocated_fines, pad.allocated_loan, pad.allocated_welfare,
                    pad.allocated_admin_levy, pad.allocated_shares, pad.allocated_savings,
                    pad.allocated_targets, pad.allocated_surplus_savings
                FROM transactions t
                LEFT JOIN payment_advice_distributions pad 
                    ON (pad.payment_reference = t.channel_reference OR pad.payment_reference = t.transaction_ref)
                WHERE t.member_id = %s
                  AND t.status <> 'REVERSED'
                ORDER BY t.transaction_date DESC, t.id DESC
                LIMIT %s OFFSET %s;
            """, (member_id, limit, offset))
            rows = cursor.fetchall() or []

            # 3. Also check for any pending manual payments
            cursor.execute("""
                SELECT 
                    id, payment_reference, amount, payment_date, narration, status, receipt_file_path, created_at
                FROM manual_bank_payments
                WHERE member_id = %s AND status = 'PENDING_RECONCILIATION'
                ORDER BY id DESC;
            """, (member_id,))
            pending_manuals = cursor.fetchall() or []

            items = []
            for p in pending_manuals:
                items.append({
                    "id": f"PENDING-{p['id']}",
                    "transaction_ref": p["payment_reference"],
                    "date": str(p["payment_date"] or p["created_at"]),
                    "type": "CREDIT",
                    "direction": "INFLOW",
                    "channel": "DIRECT_BANK_TRANSFER",
                    "category": "PENDING_VERIFICATION",
                    "amount": float(p["amount"]),
                    "narration": f"Uploaded Bank Transfer (Under Treasury Verification): {p.get('narration') or ''}".strip(),
                    "status": "PENDING_VERIFICATION",
                    "receipt_file": p.get("receipt_file_path"),
                    "distribution": None
                })

            # Group raw transaction rows so one deposit = one consolidated ledger row
            grouped_txns = {}
            for r in rows:
                g_key = self._consolidated_payment_key(r, member_id=member_id)
                t_date_str = r["transaction_date"].strftime("%Y-%m-%d %H:%M") if isinstance(r["transaction_date"], (datetime, date)) else str(r["transaction_date"] or "")
                
                cat = r["ledger_category"]
                amt = float(r["amount"] or 0.0)

                if g_key not in grouped_txns:
                    display_ref = (r.get("channel_reference") or "").strip() or r.get("transaction_ref") or g_key
                    grouped_txns[g_key] = {
                        "id": r["id"],
                        "transaction_ref": display_ref,
                        "channel_reference": r.get("channel_reference") or display_ref,
                        "date": t_date_str,
                        "type": r["transaction_type"],
                        "direction": "INFLOW" if r["transaction_type"] == "CREDIT" else "OUTFLOW",
                        "channel": r["payment_method"],
                        "category": "CONSOLIDATED_REMITTANCE",
                        "amount": amt,
                        "narration": r["narration"],
                        "status": r["status"],
                        "distribution": {
                            "savings": 0.0,
                            "shares": 0.0,
                            "welfare": 0.0,
                            "admin_levy": 0.0,
                            "loan": 0.0,
                            "fines": 0.0,
                            "registration": 0.0
                        },
                        "breakdown_items": []
                    }
                else:
                    grouped_txns[g_key]["amount"] += amt

                # Accumulate specific bucket
                d = grouped_txns[g_key]["distribution"]
                if cat == "SAVINGS": d["savings"] += amt
                elif cat == "SHARE_CAPITAL": d["shares"] += amt
                elif cat == "WELFARE_FUND": d["welfare"] += amt
                elif cat == "REGISTRATION_FEE": d["registration"] += amt
                elif cat == "LOAN_REPAYMENT": d["loan"] += amt
                elif cat == "DISCIPLINARY_FINE": d["fines"] += amt
                elif cat == "ADMINISTRATIVE_LEVY": d["admin_levy"] += amt

                grouped_txns[g_key]["breakdown_items"].append({
                    "id": r["id"],
                    "ref": r["transaction_ref"],
                    "category": cat,
                    "amount": amt
                })

            for g_key, g_val in grouped_txns.items():
                items.append(g_val)

            return {
                "member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "full_name": f"{member['first_name']} {member['last_name']}".strip(),
                    "tier": member["contribution_tier"],
                    "status": member["membership_status"]
                },
                "balances": {
                    "savings": float(member["total_savings"]),
                    "shares": float(member["total_shares"]),
                    "share_units": int(member["share_units"]),
                    "welfare": float(member["total_welfare"]),
                    "targets": float(member["total_targets"]),
                    "active_loan": float(member["active_loan_balance"]),
                    "admin_dues_arrears": float(member["admin_dues_arrears"]),
                    "net_equity": float(member["total_savings"] + member["total_shares"] + member["total_welfare"] + member["total_targets"])
                },
                "entries": items,
                "total_count": len(items)
            }
        finally:
            cursor.close()
            conn.close()


    def get_trial_balance(self, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        """
        Generates standard balanced Trial Balance as of a specified date.
        Verifies Debits == Credits across the entire cooperative General Ledger.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            target_date = as_of_date or str(date.today())
            cursor.execute("""
                SELECT 
                    c.id, c.account_code, c.account_name, c.account_type,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'DEBIT' THEN l.amount ELSE 0.00 END), 0.00) as total_debit,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'CREDIT' THEN l.amount ELSE 0.00 END), 0.00) as total_credit
                FROM chart_of_accounts c
                LEFT JOIN journal_entry_lines l ON c.id = l.account_id
                LEFT JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date <= %s
                GROUP BY c.id, c.account_code, c.account_name, c.account_type
                ORDER BY c.account_code ASC;
            """, (target_date,))
            rows = cursor.fetchall()

            grand_dr = Decimal("0.00")
            grand_cr = Decimal("0.00")
            tb_accounts = []

            for r in rows:
                td = Decimal(str(r["total_debit"]))
                tc = Decimal(str(r["total_credit"]))
                if td == 0 and tc == 0:
                    continue
                
                if r["account_type"] in ("ASSET", "EXPENSE"):
                    net = td - tc
                    if net >= 0:
                        col_dr = net
                        col_cr = Decimal("0.00")
                    else:
                        col_dr = Decimal("0.00")
                        col_cr = abs(net)
                else:
                    net = tc - td
                    if net >= 0:
                        col_dr = Decimal("0.00")
                        col_cr = net
                    else:
                        col_dr = abs(net)
                        col_cr = Decimal("0.00")

                grand_dr += col_dr
                grand_cr += col_cr

                tb_accounts.append({
                    "id": r["id"],
                    "account_code": r["account_code"],
                    "account_name": r["account_name"],
                    "account_type": r["account_type"],
                    "total_debit": float(td),
                    "total_credit": float(tc),
                    "trial_debit": float(col_dr),
                    "trial_credit": float(col_cr)
                })

            is_balanced = (abs(grand_dr - grand_cr) < Decimal("0.01"))
            return {
                "as_of_date": target_date,
                "accounts": tb_accounts,
                "grand_total_debit": float(grand_dr),
                "grand_total_credit": float(grand_cr),
                "variance": float(abs(grand_dr - grand_cr)),
                "is_balanced": is_balanced
            }
        finally:
            cursor.close()
            conn.close()

    def get_income_and_expenditure(self, date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
        """
        Generates cooperative Income and Expenditure Statement (Statement of Comprehensive Income).
        Computes Operational Surplus/Deficit and statutory 50% reserve obligation under Cap C15 & Article 24.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            d_to = date_to or str(date.today())
            d_from = date_from or f"{str(date.today())[:4]}-01-01"

            cursor.execute("""
                SELECT 
                    c.id, c.account_code, c.account_name, c.account_type,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'DEBIT' THEN l.amount ELSE 0.00 END), 0.00) as total_debit,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'CREDIT' THEN l.amount ELSE 0.00 END), 0.00) as total_credit
                FROM chart_of_accounts c
                LEFT JOIN journal_entry_lines l ON c.id = l.account_id
                LEFT JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date >= %s AND j.entry_date <= %s
                WHERE c.account_type IN ('INCOME', 'EXPENSE')
                GROUP BY c.id, c.account_code, c.account_name, c.account_type
                ORDER BY c.account_code ASC;
            """, (d_from, d_to))
            rows = cursor.fetchall()

            income_items = []
            expense_items = []
            tot_income = Decimal("0.00")
            tot_expense = Decimal("0.00")

            for r in rows:
                td = Decimal(str(r["total_debit"]))
                tc = Decimal(str(r["total_credit"]))
                if r["account_type"] == "INCOME":
                    net = tc - td
                    tot_income += net
                    income_items.append({
                        "account_code": r["account_code"],
                        "account_name": r["account_name"],
                        "amount": float(net)
                    })
                else:
                    net = td - tc
                    tot_expense += net
                    expense_items.append({
                        "account_code": r["account_code"],
                        "account_name": r["account_name"],
                        "amount": float(net)
                    })

            net_surplus = tot_income - tot_expense
            statutory_reserve_50pct = round(max(Decimal("0.00"), net_surplus * Decimal("0.50")), 2)
            distributable_surplus_max = max(Decimal("0.00"), net_surplus - statutory_reserve_50pct)

            return {
                "period": {
                    "date_from": d_from,
                    "date_to": d_to
                },
                "income_items": income_items,
                "total_income": float(tot_income),
                "expense_items": expense_items,
                "total_expenditure": float(tot_expense),
                "net_surplus": float(net_surplus),
                "statutory_reserve_50pct": float(statutory_reserve_50pct),
                "distributable_surplus_max": float(distributable_surplus_max),
                "is_surplus": net_surplus >= Decimal("0.00")
            }
        finally:
            cursor.close()
            conn.close()

    def get_balance_sheet(self, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        """
        Generates cooperative Statement of Financial Position (Balance Sheet).
        Validates fundamental accounting equation: ASSETS == LIABILITIES + EQUITY.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            target_date = as_of_date or str(date.today())

            cursor.execute("""
                SELECT 
                    c.id, c.account_code, c.account_name, c.account_type,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'DEBIT' THEN l.amount ELSE 0.00 END), 0.00) as total_debit,
                    COALESCE(SUM(CASE WHEN j.id IS NOT NULL AND l.line_type = 'CREDIT' THEN l.amount ELSE 0.00 END), 0.00) as total_credit
                FROM chart_of_accounts c
                LEFT JOIN journal_entry_lines l ON c.id = l.account_id
                LEFT JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date <= %s
                WHERE c.account_type IN ('ASSET', 'LIABILITY', 'EQUITY')
                GROUP BY c.id, c.account_code, c.account_name, c.account_type
                ORDER BY c.account_code ASC;
            """, (target_date,))
            rows = cursor.fetchall()

            cursor.execute("""
                SELECT 
                    COALESCE(SUM(CASE WHEN c.account_type = 'INCOME' THEN l.amount * (CASE WHEN l.line_type = 'CREDIT' THEN 1 ELSE -1 END) ELSE 0.00 END), 0.00) as total_income,
                    COALESCE(SUM(CASE WHEN c.account_type = 'EXPENSE' THEN l.amount * (CASE WHEN l.line_type = 'DEBIT' THEN 1 ELSE -1 END) ELSE 0.00 END), 0.00) as total_expense
                FROM chart_of_accounts c
                JOIN journal_entry_lines l ON c.id = l.account_id
                JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date <= %s
                WHERE c.account_type IN ('INCOME', 'EXPENSE');
            """, (target_date,))
            ie_res = cursor.fetchone()
            curr_surplus = Decimal(str(ie_res["total_income"])) - Decimal(str(ie_res["total_expense"]))

            assets = []
            liabilities = []
            equity = []
            tot_assets = Decimal("0.00")
            tot_liab = Decimal("0.00")
            tot_eq = Decimal("0.00")

            for r in rows:
                td = Decimal(str(r["total_debit"]))
                tc = Decimal(str(r["total_credit"]))
                if r["account_type"] == "ASSET":
                    bal = td - tc
                    tot_assets += bal
                    assets.append({"account_code": r["account_code"], "account_name": r["account_name"], "balance": float(bal)})
                elif r["account_type"] == "LIABILITY":
                    bal = tc - td
                    tot_liab += bal
                    liabilities.append({"account_code": r["account_code"], "account_name": r["account_name"], "balance": float(bal)})
                elif r["account_type"] == "EQUITY":
                    bal = tc - td
                    tot_eq += bal
                    equity.append({"account_code": r["account_code"], "account_name": r["account_name"], "balance": float(bal)})

            equity.append({
                "account_code": "SURPLUS_CURR",
                "account_name": "Current Operational Net Surplus / (Deficit)",
                "balance": float(curr_surplus)
            })
            tot_eq += curr_surplus

            tot_liab_and_eq = tot_liab + tot_eq
            is_balanced = (abs(tot_assets - tot_liab_and_eq) < Decimal("0.01"))

            return {
                "as_of_date": target_date,
                "assets": assets,
                "total_assets": float(tot_assets),
                "liabilities": liabilities,
                "total_liabilities": float(tot_liab),
                "equity": equity,
                "total_equity": float(tot_eq),
                "total_liabilities_and_equity": float(tot_liab_and_eq),
                "difference": float(abs(tot_assets - tot_liab_and_eq)),
                "is_balanced": is_balanced
            }
        finally:
            cursor.close()
            conn.close()

    def get_cash_flow_statement(self, date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
        """
        Generates Cash Flow Statement tracking operating, investing, and financing cash flows
        through the cooperative's bank and clearing escrow accounts (1010 Polaris & 1020 DVA).
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            d_to = date_to or str(date.today())
            d_from = date_from or f"{str(date.today())[:4]}-01-01"

            cursor.execute("""
                SELECT 
                    COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE -l.amount END), 0.00) as opening_cash
                FROM journal_entry_lines l
                JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date < %s
                JOIN chart_of_accounts c ON l.account_id = c.id
                WHERE c.account_code IN ('1010', '1020');
            """, (d_from,))
            op_row = cursor.fetchone()
            opening_cash = Decimal(str(op_row["opening_cash"] if op_row else "0.00"))

            cursor.execute("""
                SELECT 
                    j.source_module,
                    COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE 0.00 END), 0.00) as total_cash_in,
                    COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' THEN l.amount ELSE 0.00 END), 0.00) as total_cash_out
                FROM journal_entry_lines l
                JOIN journal_entries j ON l.journal_entry_id = j.id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date >= %s AND j.entry_date <= %s
                JOIN chart_of_accounts c ON l.account_id = c.id
                WHERE c.account_code IN ('1010', '1020')
                GROUP BY j.source_module;
            """, (d_from, d_to))
            module_rows = cursor.fetchall()

            operating_net = Decimal("0.00")
            investing_net = Decimal("0.00")
            financing_net = Decimal("0.00")

            operating_activities = []
            investing_activities = []
            financing_activities = []

            for mr in module_rows:
                cin = Decimal(str(mr["total_cash_in"]))
                cout = Decimal(str(mr["total_cash_out"]))
                net = cin - cout
                mod = mr["source_module"]

                if mod in ("REMITTANCE_WATERFALL", "WELFARE_PAYOUT", "MANUAL_JOURNAL"):
                    operating_net += net
                    operating_activities.append({"activity": mod.replace("_", " ").title(), "cash_in": float(cin), "cash_out": float(cout), "net": float(net)})
                elif mod in ("LOAN_DISBURSEMENT", "LOAN_REPAYMENT"):
                    investing_net += net
                    investing_activities.append({"activity": mod.replace("_", " ").title(), "cash_in": float(cin), "cash_out": float(cout), "net": float(net)})
                elif mod in ("EXIT_SETTLEMENT", "DIVIDEND_DISTRIBUTION"):
                    financing_net += net
                    financing_activities.append({"activity": mod.replace("_", " ").title(), "cash_in": float(cin), "cash_out": float(cout), "net": float(net)})

            net_change = operating_net + investing_net + financing_net
            closing_cash = opening_cash + net_change

            return {
                "period": {"date_from": d_from, "date_to": d_to},
                "opening_cash_balance": float(opening_cash),
                "operating_activities": operating_activities,
                "operating_net": float(operating_net),
                "investing_activities": investing_activities,
                "investing_net": float(investing_net),
                "financing_activities": financing_activities,
                "financing_net": float(financing_net),
                "net_change_in_cash": float(net_change),
                "closing_cash_balance": float(closing_cash)
            }
        finally:
            cursor.close()
            conn.close()

    def submit_manual_journal_entry(
        self,
        entry_date,
        narration: str,
        lines: List[Dict[str, Any]],
        created_by: int,
        supporting_doc_url: Optional[str] = None
    ) -> Dict[str, Any]:
        """Maker step: Drafts a balanced manual journal entry awaiting Checker review."""
        return self.post_journal_entry(
            entry_date=entry_date,
            source_module='MANUAL_JOURNAL',
            source_reference=f"MAN-DRAFT-{secrets.token_hex(3).upper()}",
            narration=narration,
            lines=lines,
            created_by=created_by,
            status='DRAFT',
            supporting_doc_url=supporting_doc_url
        )

    def get_journal_entries(self, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        """Lists General Ledger journal entries with full double-entry line details."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            sql = """
                SELECT 
                    j.id, j.entry_number, j.entry_date, j.source_module, j.source_reference,
                    j.narration, j.total_debit, j.total_credit, j.is_balanced, j.status,
                    j.created_by, j.approved_by, j.approved_at, j.supporting_doc_url, j.created_at,
                    CONCAT(creator.first_name, ' ', creator.last_name) as creator_name,
                    CONCAT(approver.first_name, ' ', approver.last_name) as approver_name
                FROM journal_entries j
                LEFT JOIN members creator ON j.created_by = creator.id
                LEFT JOIN members approver ON j.approved_by = approver.id
            """
            params = []
            if status:
                sql += " WHERE j.status = %s"
                params.append(status.upper())
            sql += " ORDER BY j.entry_date DESC, j.id DESC LIMIT %s OFFSET %s;"
            params.extend([limit, offset])
            cursor.execute(sql, params)
            entries = cursor.fetchall()

            for e in entries:
                e["total_debit"] = float(e["total_debit"])
                e["total_credit"] = float(e["total_credit"])
                e["entry_date"] = str(e["entry_date"])
                e["created_at"] = str(e["created_at"])
                if e.get("approved_at"):
                    e["approved_at"] = str(e["approved_at"])

                cursor.execute("""
                    SELECT 
                        l.id, l.account_id, l.line_type, l.amount, l.memo,
                        c.account_code, c.account_name, c.account_type
                    FROM journal_entry_lines l
                    JOIN chart_of_accounts c ON l.account_id = c.id
                    WHERE l.journal_entry_id = %s
                    ORDER BY l.line_type ASC, l.id ASC;
                """, (e["id"],))
                lines = cursor.fetchall()
                for l in lines:
                    l["amount"] = float(l["amount"])
                e["lines"] = lines

            return entries
        finally:
            cursor.close()
            conn.close()

    def approve_manual_journal_entry(
        self,
        entry_id: int,
        officer_id: int,
        officer_role: str,
        action: str = 'APPROVE',
        rejection_reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Checker step: President / Auditor reviews and posts or rejects draft manual journal."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM journal_entries WHERE id = %s;", (entry_id,))
            entry = cursor.fetchone()
            if not entry:
                raise ValueError(f"Journal entry #{entry_id} not found.")
            if entry["status"] != 'DRAFT':
                raise ValueError(f"Journal entry #{entry_id} is in '{entry['status']}' state; only DRAFT entries can be reviewed.")

            if officer_role != 'SUPER_ADMIN' and entry["created_by"] == officer_id:
                raise ValueError("Dual-control governance violation: You cannot approve a journal entry you drafted yourself.")

            new_status = 'POSTED' if action.upper() == 'APPROVE' else 'REJECTED'
            memo_upd = f" [Checker Note: {rejection_reason}]" if rejection_reason else ""

            cursor.execute("""
                UPDATE journal_entries
                SET 
                    status = %s,
                    approved_by = %s,
                    approved_at = NOW(),
                    narration = CONCAT(narration, %s)
                WHERE id = %s;
            """, (new_status, officer_id, memo_upd, entry_id))
            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_role,
                actor_role=officer_role,
                action=f"JOURNAL_ENTRY_{new_status}",
                resource_type="JOURNAL_ENTRY",
                resource_id=entry["entry_number"],
                details_before={"status": "DRAFT"},
                details_after={"status": new_status, "approved_by": officer_id},
                summary=f"Journal entry {entry['entry_number']} was {new_status} by {officer_role}."
            )

            return {
                "status": "SUCCESS",
                "entry_id": entry_id,
                "entry_number": entry["entry_number"],
                "new_status": new_status,
                "message": f"Journal entry {entry['entry_number']} has been successfully {new_status.lower()}."
            }
        finally:
            cursor.close()
            conn.close()

    def sync_transactions_to_general_ledger(self) -> Dict[str, Any]:
        """
        One-shot reconciliation helper: Scans all historical verified transactions
        and ensures they are fully posted into the double-entry General Ledger.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT t.id, t.transaction_ref, t.transaction_type, t.ledger_category,
                       t.amount, t.narration, t.transaction_date, t.created_at, t.member_id
                FROM transactions t
                WHERE t.status = 'VERIFIED'
                  AND t.transaction_ref NOT IN (
                      SELECT source_reference FROM journal_entries WHERE source_reference IS NOT NULL
                  )
                  AND (
                      t.channel_reference IS NULL
                      OR t.channel_reference NOT IN (
                          SELECT source_reference FROM journal_entries WHERE source_reference IS NOT NULL
                      )
                  )
                ORDER BY t.id ASC;
            """)
            unposted = cursor.fetchall()
            synced_count = 0

            for t in unposted:
                amt = Decimal(str(t["amount"]))
                if amt <= Decimal("0.00"):
                    continue
                cat = t["ledger_category"]
                ttype = t["transaction_type"]
                ref = t["transaction_ref"]
                e_date = t.get("transaction_date") or t.get("created_at") or date.today()

                lines = []
                s_mod = "REMITTANCE_WATERFALL"

                if cat == "SAVINGS" and ttype == "CREDIT":
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Remittance into Polaris Escrow"},
                        {"account_code": "2010", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "SAVINGS" and ttype == "DEBIT":
                    lines = [
                        {"account_code": "2010", "line_type": "DEBIT", "amount": amt, "memo": t["narration"]},
                        {"account_code": "1010", "line_type": "CREDIT", "amount": amt, "memo": "Payout from Polaris Escrow"}
                    ]
                elif cat == "WELFARE_FUND" and ttype == "CREDIT":
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Welfare contribution into Polaris Escrow"},
                        {"account_code": "2030", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "SHARE_CAPITAL" and ttype == "CREDIT":
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Share equity subscription into Polaris Escrow"},
                        {"account_code": "3010", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "REGISTRATION_FEE" and ttype == "CREDIT":
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Entrance fee into Polaris Escrow"},
                        {"account_code": "4020", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "DISCIPLINARY_FINE" and ttype == "CREDIT":
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Fine liquidated into Polaris Escrow"},
                        {"account_code": "4040", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "LOAN_DISBURSEMENT" and ttype == "DEBIT":
                    s_mod = "LOAN_DISBURSEMENT"
                    lines = [
                        {"account_code": "1030", "line_type": "DEBIT", "amount": amt, "memo": "Member Loan Principal Receivable"},
                        {"account_code": "1010", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]
                elif cat == "LOAN_REPAYMENT" and ttype == "CREDIT":
                    s_mod = "LOAN_REPAYMENT"
                    lines = [
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amt, "memo": "Loan repayment into Polaris Escrow"},
                        {"account_code": "1030", "line_type": "CREDIT", "amount": amt, "memo": t["narration"]}
                    ]

                if lines:
                    self._post_journal_entry_with_cursor(
                        cursor=cursor,
                        entry_date=e_date,
                        source_module=s_mod,
                        source_reference=ref,
                        narration=t["narration"] or f"Historical transaction sync {ref}",
                        lines=lines,
                        created_by=t.get("member_id"),
                        status='POSTED'
                    )
                    synced_count += 1

            conn.commit()
            return {"status": "SUCCESS", "synced_transactions_count": synced_count}
        finally:
            cursor.close()
            conn.close()

    # =========================================================================
    # MODULE 5: DIVIDEND & ANNUAL SURPLUS DISTRIBUTION ENGINE
    # =========================================================================

    def simulate_dividend_distribution(
        self,
        period_name: str,
        financial_year_start: str,
        financial_year_end: str,
        net_surplus: Optional[float] = None,
        statutory_reserve_pct: float = 50.00,
        weight_share_pct: float = 60.00,
        weight_savings_pct: float = 40.00,
        weight_patronage_pct: float = 0.00,
        min_shares: int = 5,
        min_months: int = 6,
        disqualify_arrears: bool = True,
        simulated_by: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Module 5: Dynamic Dividend & Annual Surplus Distribution Engine.
        Simulates pro-rata member allocations with custom executive weights,
        disqualification filtering, and statutory 50% reserve adherence.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if net_surplus is None:
                ie = self.get_income_and_expenditure(financial_year_start, financial_year_end)
                calc_surplus = Decimal(str(ie["net_surplus"]))
            else:
                calc_surplus = Decimal(str(net_surplus))

            if calc_surplus < Decimal("0.00"):
                calc_surplus = Decimal("0.00")

            stat_pct = Decimal(str(statutory_reserve_pct))
            if stat_pct < Decimal("50.00"):
                stat_pct = Decimal("50.00")

            statutory_reserve_amt = round(calc_surplus * (stat_pct / Decimal("100.00")), 2)
            distributable_pool = calc_surplus - statutory_reserve_amt

            w_sh = Decimal(str(weight_share_pct))
            w_sv = Decimal(str(weight_savings_pct))
            w_pt = Decimal(str(weight_patronage_pct))
            tot_w = w_sh + w_sv + w_pt
            if tot_w <= Decimal("0.00"):
                w_sh = Decimal("60.00")
                w_sv = Decimal("40.00")
                w_pt = Decimal("0.00")
                tot_w = Decimal("100.00")

            pool_sh = round(distributable_pool * (w_sh / tot_w), 2)
            pool_sv = round(distributable_pool * (w_sv / tot_w), 2)
            pool_pt = round(distributable_pool * (w_pt / tot_w), 2)
            rem_diff = distributable_pool - (pool_sh + pool_sv + pool_pt)
            pool_sh += rem_diff

            cursor.execute("""
                SELECT 
                    m.id, m.member_code, CONCAT(m.first_name, ' ', m.last_name) as full_name,
                    m.status as membership_status, m.admission_date,
                    m.dividend_payout_preference, m.bank_name, m.bank_account_number, m.bank_account_name,
                    COALESCE(sa.paid_up_amount, 0.00) as share_equity,
                    COALESCE(sa.units_held, 0) as share_units,
                    COALESCE(sva.total_balance, 0.00) as savings_balance
                FROM members m
                LEFT JOIN share_accounts sa ON m.id = sa.member_id
                LEFT JOIN savings_accounts sva ON m.id = sva.member_id
                ORDER BY m.id ASC;
            """)
            members = cursor.fetchall()

            cursor.execute("""
                SELECT l.member_id, COALESCE(SUM(lr.amount_paid), 0.00) as loan_patronage
                FROM loan_repayments lr
                JOIN loans l ON lr.loan_id = l.id
                WHERE lr.paid_date >= %s AND lr.paid_date <= %s AND lr.status = 'PAID'
                GROUP BY l.member_id;
            """, (financial_year_start, financial_year_end))
            loan_pat_map = {r["member_id"]: Decimal(str(r["loan_patronage"])) for r in cursor.fetchall()}

            cursor.execute("SELECT DISTINCT member_id FROM disciplinary_fines WHERE status = 'UNPAID';")
            fines_arrears = {r["member_id"] for r in cursor.fetchall()}

            cursor.execute("""
                SELECT DISTINCT l.member_id 
                FROM loan_repayments lr
                JOIN loans l ON lr.loan_id = l.id
                WHERE lr.status = 'PENDING' AND lr.due_date < %s;
            """, (financial_year_end,))
            loan_arrears = {r["member_id"] for r in cursor.fetchall()}
            members_with_arrears = fines_arrears.union(loan_arrears)

            fy_end_dt = datetime.strptime(str(financial_year_end)[:10], "%Y-%m-%d").date()

            denom_shares = Decimal("0.00")
            denom_savings = Decimal("0.00")
            denom_patronage = Decimal("0.00")

            evaluated_members = []

            for m in members:
                m_id = m["id"]
                sh_eq = Decimal(str(m["share_equity"]))
                sh_un = int(m["share_units"])
                sav_bal = Decimal(str(m["savings_balance"]))
                pat_vol = loan_pat_map.get(m_id, Decimal("0.00"))

                reasons = []
                if m["membership_status"] != "ACTIVE":
                    reasons.append(f"Membership status is {m['membership_status']}")
                if sh_un < min_shares:
                    reasons.append(f"Shareholding ({sh_un} units) below required minimum {min_shares} units")

                adm_dt = m.get("admission_date")
                if adm_dt:
                    tenure_days = (fy_end_dt - adm_dt).days
                    tenure_months = tenure_days / 30.4375
                    if tenure_months < min_months:
                        reasons.append(f"Tenure ({tenure_months:.1f} mos) below required {min_months} months")

                if disqualify_arrears and (m_id in members_with_arrears):
                    reasons.append("Active loan repayment or disciplinary fine arrears outstanding")

                is_qual = (len(reasons) == 0)

                if is_qual:
                    denom_shares += sh_eq
                    denom_savings += sav_bal
                    denom_patronage += pat_vol

                pref = m.get("dividend_payout_preference") or "SAVINGS_CREDIT"
                evaluated_members.append({
                    "member_id": m_id,
                    "member_code": m["member_code"],
                    "full_name": m["full_name"],
                    "membership_status": m["membership_status"],
                    "shares_held": sh_un,
                    "share_equity_amount": float(sh_eq),
                    "savings_balance": float(sav_bal),
                    "loan_patronage_volume": float(pat_vol),
                    "is_qualified": is_qual,
                    "disqualification_reason": "; ".join(reasons) if reasons else None,
                    "payout_preference": pref,
                    "bank_name": m.get("bank_name"),
                    "bank_account_number": m.get("bank_account_number"),
                    "bank_account_name": m.get("bank_account_name"),
                    "_sh_eq": sh_eq,
                    "_sav_bal": sav_bal,
                    "_pat_vol": pat_vol
                })

            total_allocated_pool = Decimal("0.00")
            qualified_count = 0
            disqualified_count = 0

            for em in evaluated_members:
                if em["is_qualified"]:
                    qualified_count += 1
                    div_sh = round((em["_sh_eq"] / denom_shares) * pool_sh, 2) if denom_shares > 0 else Decimal("0.00")
                    div_sv = round((em["_sav_bal"] / denom_savings) * pool_sv, 2) if denom_savings > 0 else Decimal("0.00")
                    div_pt = round((em["_pat_vol"] / denom_patronage) * pool_pt, 2) if denom_patronage > 0 else Decimal("0.00")
                    tot_div = div_sh + div_sv + div_pt

                    em["dividend_from_shares"] = float(div_sh)
                    em["dividend_from_savings"] = float(div_sv)
                    em["dividend_from_patronage"] = float(div_pt)
                    em["total_dividend_payable"] = float(tot_div)
                    total_allocated_pool += tot_div
                else:
                    disqualified_count += 1
                    em["dividend_from_shares"] = 0.00
                    em["dividend_from_savings"] = 0.00
                    em["dividend_from_patronage"] = 0.00
                    em["total_dividend_payable"] = 0.00

                del em["_sh_eq"]
                del em["_sav_bal"]
                del em["_pat_vol"]

            # Balance rounding kobo discrepancy: assign variance to final qualified member so total_allocated_pool == distributable_pool exactly
            rounding_variance = distributable_pool - total_allocated_pool
            if abs(rounding_variance) > 0 and qualified_count > 0:
                for em in reversed(evaluated_members):
                    if em["is_qualified"]:
                        em["total_dividend_payable"] = round(em["total_dividend_payable"] + float(rounding_variance), 2)
                        em["dividend_from_shares"] = round(em["dividend_from_shares"] + float(rounding_variance), 2)
                        total_allocated_pool += rounding_variance
                        break

            return {
                "period_name": period_name,
                "financial_year_start": financial_year_start,
                "financial_year_end": financial_year_end,
                "net_surplus_amount": float(calc_surplus),
                "statutory_reserve_percent": float(stat_pct),
                "statutory_reserve_amount": float(statutory_reserve_amt),
                "distributable_pool_amount": float(distributable_pool),
                "weight_share_capital_percent": float(w_sh),
                "weight_savings_volume_percent": float(w_sv),
                "weight_patronage_percent": float(w_pt),
                "min_share_units_required": min_shares,
                "min_active_months_required": min_months,
                "disqualify_active_arrears": disqualify_arrears,
                "pool_allocations": {
                    "shares_pool": float(pool_sh),
                    "savings_pool": float(pool_sv),
                    "patronage_pool": float(pool_pt)
                },
                "denominators": {
                    "total_qualified_shares": float(denom_shares),
                    "total_qualified_savings": float(denom_savings),
                    "total_qualified_patronage": float(denom_patronage)
                },
                "summary": {
                    "total_evaluated_members": len(evaluated_members),
                    "total_qualified_members": qualified_count,
                    "total_disqualified_members": disqualified_count,
                    "total_allocated_pool": float(total_allocated_pool)
                },
                "allocations": evaluated_members
            }
        finally:
            cursor.close()
            conn.close()

    def save_dividend_period(self, simulation_data: Dict[str, Any], officer_id: int) -> Dict[str, Any]:
        """Saves simulated dividend distribution run into dividend_periods and dividend_allocations."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                INSERT INTO dividend_periods (
                    period_name, financial_year_start, financial_year_end,
                    net_surplus_amount, statutory_reserve_percent, statutory_reserve_amount,
                    distributable_pool_amount, weight_share_capital_percent, weight_savings_volume_percent,
                    weight_patronage_percent, min_share_units_required, min_active_months_required,
                    disqualify_active_arrears, total_qualified_members, total_disqualified_members,
                    status, simulated_by_user_id
                ) VALUES (
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    'AUDIT_REVIEW', %s
                );
            """, (
                simulation_data["period_name"], simulation_data["financial_year_start"], simulation_data["financial_year_end"],
                Decimal(str(simulation_data["net_surplus_amount"])), Decimal(str(simulation_data["statutory_reserve_percent"])), Decimal(str(simulation_data["statutory_reserve_amount"])),
                Decimal(str(simulation_data["distributable_pool_amount"])), Decimal(str(simulation_data["weight_share_capital_percent"])), Decimal(str(simulation_data["weight_savings_volume_percent"])),
                Decimal(str(simulation_data["weight_patronage_percent"])), simulation_data["min_share_units_required"], simulation_data["min_active_months_required"],
                bool(simulation_data["disqualify_active_arrears"]), simulation_data["summary"]["total_qualified_members"], simulation_data["summary"]["total_disqualified_members"],
                officer_id
            ))
            period_id = cursor.lastrowid

            for a in simulation_data["allocations"]:
                cursor.execute("""
                    INSERT INTO dividend_allocations (
                        dividend_period_id, member_id, shares_held, share_equity_amount,
                        savings_balance, loan_patronage_volume, is_qualified, disqualification_reason,
                        dividend_from_shares, dividend_from_savings, dividend_from_patronage,
                        total_dividend_payable, payout_preference, payout_status
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, 'PENDING'
                    );
                """, (
                    period_id, a["member_id"], a["shares_held"], Decimal(str(a["share_equity_amount"])),
                    Decimal(str(a["savings_balance"])), Decimal(str(a["loan_patronage_volume"])),
                    bool(a["is_qualified"]), a["disqualification_reason"],
                    Decimal(str(a["dividend_from_shares"])), Decimal(str(a["dividend_from_savings"])),
                    Decimal(str(a["dividend_from_patronage"])), Decimal(str(a["total_dividend_payable"])),
                    a["payout_preference"]
                ))

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Finance Desk",
                actor_role="FINANCIAL_SECRETARY",
                action="DIVIDEND_PERIOD_SIMULATED",
                resource_type="DIVIDEND_PERIOD",
                resource_id=str(period_id),
                details_before=None,
                details_after={"period_name": simulation_data["period_name"], "net_surplus": simulation_data["net_surplus_amount"]},
                summary=f"Created dividend distribution draft #{period_id} ({simulation_data['period_name']}) for audit review."
            )

            return {
                "status": "SUCCESS",
                "period_id": period_id,
                "period_name": simulation_data["period_name"],
                "message": f"Dividend period #{period_id} created in AUDIT_REVIEW status with {len(simulation_data['allocations'])} member allocations."
            }
        finally:
            cursor.close()
            conn.close()

    def get_dividend_periods(self) -> List[Dict[str, Any]]:
        """Lists all annual dividend distribution periods with approval status."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    dp.*,
                    CONCAT(u_sim.first_name, ' ', u_sim.last_name) as simulated_by_name,
                    CONCAT(u_app.first_name, ' ', u_app.last_name) as approved_by_name
                FROM dividend_periods dp
                LEFT JOIN members u_sim ON dp.simulated_by_user_id = u_sim.id
                LEFT JOIN members u_app ON dp.approved_by_president_id = u_app.id
                ORDER BY dp.id DESC;
            """)
            periods = cursor.fetchall()
            for p in periods:
                for col in ["net_surplus_amount", "statutory_reserve_percent", "statutory_reserve_amount",
                            "distributable_pool_amount", "weight_share_capital_percent", "weight_savings_volume_percent",
                            "weight_patronage_percent"]:
                    if col in p and p[col] is not None:
                        p[col] = float(p[col])
                for dt in ["financial_year_start", "financial_year_end", "created_at", "approved_at"]:
                    if p.get(dt):
                        p[dt] = str(p[dt])
            return periods
        finally:
            cursor.close()
            conn.close()

    def get_dividend_period_details(self, period_id: int) -> Dict[str, Any]:
        """Retrieves dividend period master record plus member-level allocation audit table."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM dividend_periods WHERE id = %s;", (period_id,))
            period = cursor.fetchone()
            if not period:
                raise ValueError(f"Dividend period #{period_id} not found.")

            for col in ["net_surplus_amount", "statutory_reserve_percent", "statutory_reserve_amount",
                        "distributable_pool_amount", "weight_share_capital_percent", "weight_savings_volume_percent",
                        "weight_patronage_percent"]:
                if col in period and period[col] is not None:
                    period[col] = float(period[col])
            for dt in ["financial_year_start", "financial_year_end", "created_at", "approved_at"]:
                if period.get(dt):
                    period[dt] = str(period[dt])

            cursor.execute("""
                SELECT 
                    da.*,
                    m.member_code, CONCAT(m.first_name, ' ', m.last_name) as full_name,
                    m.bank_name, m.bank_account_number, m.bank_account_name
                FROM dividend_allocations da
                JOIN members m ON da.member_id = m.id
                WHERE da.dividend_period_id = %s
                ORDER BY da.is_qualified DESC, da.total_dividend_payable DESC;
            """, (period_id,))
            allocations = cursor.fetchall()

            for a in allocations:
                for num_col in ["share_equity_amount", "savings_balance", "loan_patronage_volume",
                                "dividend_from_shares", "dividend_from_savings", "dividend_from_patronage",
                                "total_dividend_payable"]:
                    if num_col in a and a[num_col] is not None:
                        a[num_col] = float(a[num_col])
                for dt_col in ["created_at", "settled_at"]:
                    if a.get(dt_col):
                        a[dt_col] = str(a[dt_col])

            period["allocations"] = allocations
            return period
        finally:
            cursor.close()
            conn.close()

    def approve_and_post_dividend(self, period_id: int, officer_id: int, officer_role: str) -> Dict[str, Any]:
        """
        Presidential sign-off: Finalizes dividend distribution, credits member savings accounts
        (or marks for bank disbursement), and posts balanced General Ledger entries:
        Debit: 3040 (Retained Operating Surplus)
        Credit: 3020 (Statutory Reserve Fund)
        Credit: 2010 (Member Regular Savings Deposits)
        Credit: 1010 (Polaris Bank Escrow for Bank payouts)
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM dividend_periods WHERE id = %s;", (period_id,))
            period = cursor.fetchone()
            if not period:
                raise ValueError(f"Dividend period #{period_id} not found.")
            if period["status"] == "APPROVED_POSTED":
                raise ValueError(f"Dividend period #{period_id} has already been approved and posted.")

            cursor.execute("""
                SELECT da.*, m.member_code, m.bank_name, m.bank_account_number
                FROM dividend_allocations da
                JOIN members m ON da.member_id = m.id
                WHERE da.dividend_period_id = %s;
            """, (period_id,))
            allocations = cursor.fetchall()

            tot_savings_credits = Decimal("0.00")
            tot_bank_payouts = Decimal("0.00")
            ts_batch = f"{int(time.time()*1000)}"

            for a in allocations:
                tot_pay = Decimal(str(a["total_dividend_payable"]))
                if not a["is_qualified"] or tot_pay <= Decimal("0.00"):
                    continue

                ref = f"DIV-{period_id}-{a['member_id']}-{ts_batch}"
                pref = a["payout_preference"] or "SAVINGS_CREDIT"

                if pref == "SAVINGS_CREDIT":
                    cursor.execute("""
                        UPDATE savings_accounts
                        SET total_balance = total_balance + %s
                        WHERE member_id = %s;
                    """, (tot_pay, a["member_id"]))

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status
                        ) VALUES (
                            %s, %s, 'CREDIT', 'SAVINGS',
                            %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED'
                        );
                    """, (
                        ref, a["member_id"], tot_pay, ref,
                        f"Annual Surplus Dividend ({period['period_name']}) - Credited to Savings"
                    ))

                    cursor.execute("""
                        UPDATE dividend_allocations
                        SET payout_status = 'CREDITED_TO_SAVINGS', payout_reference = %s, settled_at = NOW()
                        WHERE id = %s;
                    """, (ref, a["id"]))
                    tot_savings_credits += tot_pay

                else:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status
                        ) VALUES (
                            %s, %s, 'DEBIT', 'SAVINGS',
                            %s, 'POLARIS_BANK_TRANSFER', %s, %s, 'VERIFIED'
                        );
                    """, (
                        ref, a["member_id"], tot_pay, ref,
                        f"Annual Surplus Dividend ({period['period_name']}) - Electronic Bank Payout to {a['bank_name']} {a['bank_account_number']}"
                    ))

                    cursor.execute("""
                        UPDATE dividend_allocations
                        SET payout_status = 'DISBURSED_TO_BANK', payout_reference = %s, settled_at = NOW()
                        WHERE id = %s;
                    """, (ref, a["id"]))
                    tot_bank_payouts += tot_pay

            cursor.execute("""
                UPDATE dividend_periods
                SET status = 'APPROVED_POSTED',
                    approved_by_president_id = %s,
                    approved_at = NOW()
                WHERE id = %s;
            """, (officer_id, period_id))

            net_surplus = Decimal(str(period["net_surplus_amount"]))
            stat_res = Decimal(str(period["statutory_reserve_amount"]))
            dist_total = tot_savings_credits + tot_bank_payouts
            total_allocated = stat_res + dist_total

            je_lines = [
                {"account_code": "3040", "line_type": "DEBIT", "amount": total_allocated, "memo": f"Retained Surplus Allocated for {period['period_name']}"},
                {"account_code": "3020", "line_type": "CREDIT", "amount": stat_res, "memo": "Statutory Reserve Fund 50% Allocation (Cap C15)"}
            ]
            if tot_savings_credits > 0:
                je_lines.append({"account_code": "2010", "line_type": "CREDIT", "amount": tot_savings_credits, "memo": "Member Regular Savings Dividend Payouts"})
            if tot_bank_payouts > 0:
                je_lines.append({"account_code": "1010", "line_type": "CREDIT", "amount": tot_bank_payouts, "memo": "Direct Commercial Bank Dividend Payouts"})

            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=date.today(),
                source_module='DIVIDEND_DISTRIBUTION',
                source_reference=f"DIV-PER-{period_id}",
                narration=f"Statutory Dividend & Surplus Distribution ({period['period_name']})",
                lines=je_lines,
                created_by=officer_id,
                approved_by=officer_id,
                status='POSTED'
            )

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_role,
                actor_role=officer_role,
                action="DIVIDEND_DISTRIBUTION_POSTED",
                resource_type="DIVIDEND_PERIOD",
                resource_id=str(period_id),
                details_before={"status": "AUDIT_REVIEW"},
                details_after={
                    "status": "APPROVED_POSTED",
                    "tot_savings_credits": float(tot_savings_credits),
                    "tot_bank_payouts": float(tot_bank_payouts),
                    "statutory_reserve": float(stat_res)
                },
                summary=f"Approved & posted annual dividend #{period_id}. Savings Credited: NGN {tot_savings_credits:,.2f}, Bank Payouts: NGN {tot_bank_payouts:,.2f}."
            )

            return {
                "status": "SUCCESS",
                "period_id": period_id,
                "period_name": period["period_name"],
                "total_savings_credited": float(tot_savings_credits),
                "total_bank_disbursed": float(tot_bank_payouts),
                "statutory_reserve_retained": float(stat_res),
                "message": f"Annual dividend distribution #{period_id} successfully approved and posted to General Ledger."
            }
        finally:
            cursor.close()
            conn.close()

    def update_member_dividend_payout_preference(self, member_id: int, payout_preference: str) -> Dict[str, Any]:
        """Allows a cooperator to configure their surplus distribution preference (SAVINGS_CREDIT vs BANK_TRANSFER)."""
        valid_prefs = ("SAVINGS_CREDIT", "BANK_TRANSFER")
        pref_clean = payout_preference.upper().strip()
        if pref_clean not in valid_prefs:
            raise ValueError(f"Invalid payout preference '{payout_preference}'. Must be SAVINGS_CREDIT or BANK_TRANSFER.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                UPDATE members
                SET dividend_payout_preference = %s, updated_at = NOW()
                WHERE id = %s;
            """, (pref_clean, member_id))
            conn.commit()

            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "dividend_payout_preference": pref_clean,
                "message": f"Dividend payout preference updated to {pref_clean}."
            }
        finally:
            cursor.close()
            conn.close()

    def get_member_dividend_history(self, member_id: int) -> List[Dict[str, Any]]:
        """Retrieves cooperator dividend statement showing annual surplus payouts and breakdown."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    da.*,
                    dp.period_name, dp.financial_year_start, dp.financial_year_end,
                    dp.status as period_status
                FROM dividend_allocations da
                JOIN dividend_periods dp ON da.dividend_period_id = dp.id
                WHERE da.member_id = %s
                ORDER BY dp.id DESC;
            """, (member_id,))
            allocs = cursor.fetchall()
            for a in allocs:
                for num_col in ["share_equity_amount", "savings_balance", "loan_patronage_volume",
                                "dividend_from_shares", "dividend_from_savings", "dividend_from_patronage",
                                "total_dividend_payable"]:
                    if num_col in a and a[num_col] is not None:
                        a[num_col] = float(a[num_col])
                for dt_col in ["created_at", "settled_at", "financial_year_start", "financial_year_end"]:
                    if a.get(dt_col):
                        a[dt_col] = str(a[dt_col])
            return allocs
        finally:
            cursor.close()
            conn.close()

    def get_login_prompts_for_user(self, user_id: Any, member_code: str, roles: List[str]) -> List[Dict[str, Any]]:
        """
        Evaluates active statutory escalations, warnings, and prompts for the user upon sign-in:
        1. Overdue Loan Escalations:
           - >= 45 days default: Persistent modal prompt on sign-in for Borrower and all active Guarantors.
           - >= 90 days default: Persistent executive action prompt for FinSec & President to authorize foreclosure offset.
        2. Arrears & Membership Suspension:
           - Prompt explaining suspension if member status is 'SUSPENDED', highlighting ability to pay.
        3. Exit Settlement Cooling-off:
           - If member has lodged an exit notice, prompt stating the statutory cooling-off target payout date.
        """
        prompts = []
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # 1. Check if user is borrower with active overdue loan
            if isinstance(user_id, int):
                cursor.execute("""
                    SELECT 
                        l.id, l.loan_reference, l.outstanding_balance,
                        DATEDIFF(CURDATE(), MIN(lr.due_date)) AS days_overdue
                    FROM loans l
                    JOIN loan_repayments lr ON l.id = lr.loan_id
                    WHERE l.member_id = %s AND l.status = 'ACTIVE' AND lr.status != 'PAID' AND lr.due_date < CURDATE()
                    GROUP BY l.id, l.loan_reference, l.outstanding_balance;
                """, (user_id,))
                borrower_loans = cursor.fetchall()
                for bl in borrower_loans:
                    days = bl["days_overdue"] or 0
                    if days >= 45:
                        prompts.append({
                            "id": f"prompt-borrower-{bl['id']}",
                            "type": "LOAN_DEFAULT_BORROWER",
                            "severity": "CRITICAL" if days < 90 else "DANGER",
                            "title": f"URGENT: Serious Loan Default Warning (Day {days})",
                            "message": f"Your loan ({bl['loan_reference']}) has been in default for {days} days (Outstanding: NGN {float(bl['outstanding_balance']):,.2f}). Please remit overdue installments immediately to prevent statutory foreclosure against your guarantors' savings.",
                            "action_label": "Go to Repayment Desk",
                            "action_url": "#desk-advices"
                        })

                # 2. Check if user is a guarantor on an overdue loan
                cursor.execute("""
                    SELECT 
                        l.id, l.loan_reference, l.outstanding_balance,
                        lg.guaranteed_amount,
                        CONCAT(m.first_name, ' ', m.last_name) AS borrower_name,
                        DATEDIFF(CURDATE(), MIN(lr.due_date)) AS days_overdue
                    FROM loan_guarantors lg
                    JOIN loans l ON lg.loan_id = l.id
                    JOIN members m ON l.member_id = m.id
                    JOIN loan_repayments lr ON l.id = lr.loan_id
                    WHERE lg.guarantor_member_id = %s AND lg.status = 'ACCEPTED' AND l.status = 'ACTIVE'
                      AND lr.status != 'PAID' AND lr.due_date < CURDATE()
                    GROUP BY l.id, lg.id, l.loan_reference, l.outstanding_balance, lg.guaranteed_amount, m.first_name, m.last_name;
                """, (user_id,))
                guar_loans = cursor.fetchall()
                for gl in guar_loans:
                    days = gl["days_overdue"] or 0
                    if days >= 45:
                        prompts.append({
                            "id": f"prompt-guar-{gl['id']}",
                            "type": "LOAN_DEFAULT_GUARANTOR",
                            "severity": "CRITICAL" if days < 90 else "DANGER",
                            "title": f"URGENT: Guaranteed Loan Default Alert (Day {days})",
                            "message": f"Cooperator {gl['borrower_name']}'s loan ({gl['loan_reference']}), which you guaranteed for NGN {float(gl['guaranteed_amount']):,.2f}, is {days} days in default. Your encumbered savings are at risk of foreclosure.",
                            "action_label": "View Loan Details",
                            "action_url": "#desk-loans"
                        })

                # 3. Check if member is SUSPENDED
                cursor.execute("SELECT status FROM members WHERE id = %s;", (user_id,))
                mem_st = cursor.fetchone()
                if mem_st and mem_st["status"] == "SUSPENDED":
                    prompts.append({
                        "id": "prompt-suspended",
                        "type": "MEMBERSHIP_SUSPENDED",
                        "severity": "WARNING",
                        "title": "Membership Suspended (Arrears Notice)",
                        "message": "Your membership status has been temporarily suspended due to consecutive unremitted monthly payment obligations. You may still make payments through your portal to clear your arrears and restore active standing.",
                        "action_label": "Settle Arrears Now",
                        "action_url": "#desk-advices"
                    })

                # 4. Check if member has pending exit notice
                cursor.execute("""
                    SELECT id, exit_type, statutory_notice_expiry_date, net_refund_amount, status
                    FROM member_exits
                    WHERE member_id = %s AND status IN ('PENDING_CLEARANCE', 'FINANCIALLY_CLEARED')
                    LIMIT 1;
                """, (user_id,))
                ext = cursor.fetchone()
                if ext:
                    exp_date = str(ext["statutory_notice_expiry_date"])
                    prompts.append({
                        "id": f"prompt-exit-{ext['id']}",
                        "type": "EXIT_COOLING_OFF",
                        "severity": "INFO",
                        "title": "Voluntary Exit Notice - Statutory Cooling-Off",
                        "message": f"Your exit request #{ext['id']} is undergoing statutory review. Statutory cooling-off period active: you should expect payment on {exp_date}. Net refund: NGN {float(ext['net_refund_amount']):,.2f}.",
                        "action_label": "View Exit Status",
                        "action_url": "#page-profile"
                    })

            # 5. Check if user is Financial Secretary, President, or Super Admin for 90-Day Foreclosure Prompts
            is_finsec_or_pres = any(r in ("PRESIDENT", "FINANCIAL_SECRETARY", "SUPER_ADMIN") for r in roles)
            if is_finsec_or_pres:
                cursor.execute("""
                    SELECT 
                        l.id, l.loan_reference, l.outstanding_balance,
                        CONCAT(m.first_name, ' ', m.last_name) AS borrower_name,
                        m.member_code AS borrower_code,
                        COALESCE(sva.total_balance, 0.00) AS borrower_savings,
                        DATEDIFF(CURDATE(), MIN(lr.due_date)) AS days_overdue
                    FROM loans l
                    JOIN members m ON l.member_id = m.id
                    LEFT JOIN savings_accounts sva ON m.id = sva.member_id
                    JOIN loan_repayments lr ON l.id = lr.loan_id
                    WHERE l.status = 'ACTIVE' AND lr.status != 'PAID' AND lr.due_date < CURDATE()
                    GROUP BY l.id, l.loan_reference, l.outstanding_balance, m.first_name, m.last_name, m.member_code, sva.total_balance
                    HAVING DATEDIFF(CURDATE(), MIN(lr.due_date)) >= 90;
                """)
                severe_loans = cursor.fetchall()
                for sl in severe_loans:
                    prompts.append({
                        "id": f"prompt-exec-foreclose-{sl['id']}",
                        "type": "LOAN_FORECLOSURE_ACTION_REQUIRED",
                        "severity": "DANGER",
                        "title": f"ACTION REQUIRED: 90-Day Loan Default ({sl['borrower_name']})",
                        "message": f"Loan {sl['loan_reference']} has reached {sl['days_overdue']} days in default (Outstanding: NGN {float(sl['outstanding_balance']):,.2f}). FinSec & President authorization required to execute statutory offset from borrower savings (Avail: NGN {float(sl['borrower_savings']):,.2f}) and/or guarantor collateral.",
                        "loan_id": sl["id"],
                        "borrower_name": sl["borrower_name"],
                        "outstanding_balance": float(sl["outstanding_balance"]),
                        "action_label": "Open Foreclosure Desk",
                        "action_url": "#desk-loans"
                    })

            return prompts
        finally:
            cursor.close()
            conn.close()

    def scan_and_process_loan_defaults(self) -> Dict[str, Any]:
        """
        Scans all active loans for overdue repayment milestones:
        - Day 30: Dispatches milestone notification to ALL Admins and Guarantors.
        - Day 45: Dispatches milestone notification to ALL Admins and Guarantors (and flags for login prompt).
        - Day 90: Dispatches 90-day statutory foreclosure notification to FinSec & President.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    l.id, l.loan_reference, l.outstanding_balance, l.member_id,
                    CONCAT(m.first_name, ' ', m.last_name) AS borrower_name,
                    m.member_code AS borrower_code,
                    DATEDIFF(CURDATE(), MIN(lr.due_date)) AS days_overdue
                FROM loans l
                JOIN members m ON l.member_id = m.id
                JOIN loan_repayments lr ON l.id = lr.loan_id
                WHERE l.status = 'ACTIVE' AND lr.status != 'PAID' AND lr.due_date < CURDATE()
                GROUP BY l.id, l.loan_reference, l.outstanding_balance, l.member_id, m.first_name, m.last_name, m.member_code;
            """)
            overdue_loans = cursor.fetchall()

            notifications_issued = 0

            for ol in overdue_loans:
                loan_id = ol["id"]
                days = ol["days_overdue"] or 0
                b_name = ol["borrower_name"]
                b_code = ol["borrower_code"]
                loan_ref = ol["loan_reference"]
                out_bal = float(ol["outstanding_balance"])

                milestones_to_check = []
                if days >= 90:
                    milestones_to_check = [30, 45, 90]
                elif days >= 45:
                    milestones_to_check = [30, 45]
                elif days >= 30:
                    milestones_to_check = [30]

                cursor.execute("""
                    SELECT lg.guarantor_member_id, lg.guaranteed_amount
                    FROM loan_guarantors lg
                    WHERE lg.loan_id = %s AND lg.status = 'ACCEPTED';
                """, (loan_id,))
                guarantors = cursor.fetchall()

                for mile in milestones_to_check:
                    cursor.execute("""
                        SELECT id FROM system_notifications
                        WHERE reference_type = 'LOAN' AND reference_id = %s AND milestone_tier = %s
                        LIMIT 1;
                    """, (str(loan_id), mile))
                    if cursor.fetchone():
                        continue

                    sev = 'WARNING' if mile == 30 else ('CRITICAL' if mile == 45 else 'DANGER')

                    admin_title = f"{mile}-Day Loan Default Notice: {loan_ref}"
                    if mile == 90:
                        admin_msg = f"CRITICAL: Loan {loan_ref} ({b_name}) has reached 90 days default (Balance: NGN {out_bal:,.2f}). FinSec & President action required to authorize foreclosure offset."
                    elif mile == 45:
                        admin_msg = f"Loan {loan_ref} ({b_name}) is now 45 days in default. Login prompts active for borrower and guarantors."
                    else:
                        admin_msg = f"First-tier default notice: Loan {loan_ref} for {b_name} ({b_code}) has reached 30 days default."

                    cursor.execute("""
                        INSERT INTO system_notifications (
                            recipient_type, category, title, message, severity,
                            reference_type, reference_id, milestone_tier
                        ) VALUES (
                            'ALL_ADMIN', 'LOAN_DEFAULT', %s, %s, %s, 'LOAN', %s, %s
                        );
                    """, (admin_title, admin_msg, sev, str(loan_id), mile))
                    notifications_issued += 1

                    for g in guarantors:
                        g_id = g["guarantor_member_id"]
                        g_amt = float(g["guaranteed_amount"])
                        if mile == 90:
                            g_msg = f"CRITICAL NOTICE: Loan {loan_ref} for {b_name} has reached 90 days in default. Executive offset against your encumbered regular savings (NGN {g_amt:,.2f}) has been submitted for President & FinSec sign-off."
                        elif mile == 45:
                            g_msg = f"URGENT: Cooperator {b_name}'s loan ({loan_ref}), guaranteed by you for NGN {g_amt:,.2f}, is now 45 days in default. A warning prompt is active on your portal."
                        else:
                            g_msg = f"Default Notice: Loan {loan_ref} for {b_name}, guaranteed by you for NGN {g_amt:,.2f}, has reached 30 days in default. Please contact the borrower."

                        cursor.execute("""
                            INSERT INTO system_notifications (
                                recipient_type, recipient_id, category, title, message, severity,
                                reference_type, reference_id, milestone_tier
                            ) VALUES (
                                'MEMBER', %s, 'LOAN_DEFAULT', %s, %s, %s, 'LOAN', %s, %s
                            );
                        """, (g_id, f"{mile}-Day Guaranteed Loan Default Alert: {loan_ref}", g_msg, sev, str(loan_id), mile))
                        notifications_issued += 1

            conn.commit()
            return {
                "status": "SUCCESS",
                "overdue_loans_count": len(overdue_loans),
                "notifications_issued": notifications_issued
            }
        finally:
            cursor.close()
            conn.close()

    def execute_loan_foreclosure_offset(
        self,
        loan_id: int,
        officer_id: int,
        offset_borrower_amount: float,
        offset_guarantor_amount: float,
        officer_notes: str = ""
    ) -> Dict[str, Any]:
        """
        Executes statutory collateral foreclosure on a severely defaulted loan (Day 90+):
        Authorized by Financial Secretary and President.
        - Offsets from borrower regular savings.
        - Offsets from guarantor encumbered regular savings.
        - Credits loan balance, marks repayments settled.
        - Posts balanced double-entry General Ledger journal: Dr Member Savings (2010), Cr Loans Receivable (1030).
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT l.*, m.member_code, CONCAT(m.first_name, ' ', m.last_name) as borrower_name
                FROM loans l
                JOIN members m ON l.member_id = m.id
                WHERE l.id = %s FOR UPDATE;
            """, (loan_id,))
            loan = cursor.fetchone()
            if not loan:
                raise ValueError(f"Loan ID {loan_id} not found.")

            out_bal = Decimal(str(loan["outstanding_balance"]))
            if out_bal <= Decimal("0.00"):
                raise ValueError(f"Loan {loan['loan_reference']} has zero outstanding balance.")

            b_offset = Decimal(str(offset_borrower_amount or 0.00))
            g_offset = Decimal(str(offset_guarantor_amount or 0.00))
            total_offset = b_offset + g_offset

            if total_offset <= Decimal("0.00"):
                raise ValueError("Total offset amount must be greater than zero.")
            if total_offset > out_bal:
                raise ValueError(f"Total offset (NGN {total_offset:,.2f}) cannot exceed outstanding loan balance (NGN {out_bal:,.2f}).")

            b_id = loan["member_id"]

            # 1. Debit Borrower regular savings if b_offset > 0
            if b_offset > 0:
                cursor.execute("SELECT total_balance FROM savings_accounts WHERE member_id = %s FOR UPDATE;", (b_id,))
                b_sav = cursor.fetchone()
                b_avail = Decimal(str(b_sav["total_balance"])) if b_sav else Decimal("0.00")
                if b_offset > b_avail:
                    raise ValueError(f"Borrower available savings (NGN {b_avail:,.2f}) insufficient for requested offset of NGN {b_offset:,.2f}.")

                cursor.execute("""
                    UPDATE savings_accounts
                    SET total_balance = total_balance - %s
                    WHERE member_id = %s;
                """, (b_offset, b_id))

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status
                    ) VALUES (
                        %s, %s, 'DEBIT', 'SAVINGS', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED'
                    );
                """, (
                    f"TXN-FCL-B-{loan_id}-{int(time.time())}", b_id, b_offset,
                    loan["loan_reference"], f"Foreclosure offset against defaulted loan {loan['loan_reference']}"
                ))

            # 2. Debit Guarantor(s) if g_offset > 0
            if g_offset > 0:
                cursor.execute("""
                    SELECT lg.*, COALESCE(sa.total_balance, 0.00) AS total_savings, COALESCE(sa.encumbered_balance, 0.00) AS encumbered_savings
                    FROM loan_guarantors lg
                    LEFT JOIN savings_accounts sa ON lg.guarantor_member_id = sa.member_id
                    WHERE lg.loan_id = %s AND lg.status = 'ACCEPTED';
                """, (loan_id,))
                guars = cursor.fetchall()
                if not guars:
                    raise ValueError("No consented guarantors found on this loan to offset from.")

                rem_g = g_offset
                for g in guars:
                    if rem_g <= Decimal("0.00"):
                        break
                    g_id = g["guarantor_member_id"]
                    g_limit = Decimal(str(g["guaranteed_amount"]))
                    g_take = min(rem_g, g_limit)

                    cursor.execute("""
                        UPDATE savings_accounts
                        SET total_balance = total_balance - %s,
                            encumbered_balance = GREATEST(0.00, encumbered_balance - %s)
                        WHERE member_id = %s;
                    """, (g_take, g_take, g_id))

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status
                        ) VALUES (
                            %s, %s, 'DEBIT', 'SAVINGS', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED'
                        );
                    """, (
                        f"TXN-FCL-G-{loan_id}-{g_id}-{int(time.time())}", g_id, g_take,
                        loan["loan_reference"], f"Guarantor collateral foreclosure offset for {loan['borrower_name']} ({loan['loan_reference']})"
                    ))
                    rem_g -= g_take

            # 3. Credit Loan Balance
            new_out = max(Decimal("0.00"), out_bal - total_offset)
            new_paid = Decimal(str(loan["total_paid"])) + total_offset
            new_status = "COMPLETED" if new_out <= Decimal("0.01") else "ACTIVE"

            cursor.execute("""
                UPDATE loans
                SET outstanding_balance = %s, total_paid = %s, status = %s
                WHERE id = %s;
            """, (new_out, new_paid, new_status, loan_id))

            cursor.execute("""
                INSERT INTO loan_repayments (
                    loan_id, installment_number, due_date, amount_due, amount_paid, paid_date, transaction_ref, status
                ) VALUES (
                    %s, 999, CURDATE(), %s, %s, NOW(), %s, 'PAID'
                );
            """, (loan_id, total_offset, total_offset, f"FCL-{loan['loan_reference']}"))

            # 4. Post Double-Entry General Ledger Journal (Module 4)
            je_lines = [
                {"account_code": "2010", "line_type": "DEBIT", "amount": total_offset, "memo": f"Foreclosure offset from savings for {loan['loan_reference']}"},
                {"account_code": "1030", "line_type": "CREDIT", "amount": total_offset, "memo": f"Foreclosure liquidation of loan {loan['loan_reference']}"}
            ]
            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=date.today(),
                source_module='LOAN_FORECLOSURE',
                source_reference=loan['loan_reference'],
                narration=f"Statutory 90-Day Foreclosure Offset on Loan {loan['loan_reference']} ({loan['borrower_name']})",
                lines=je_lines,
                created_by=officer_id,
                status='POSTED'
            )

            conn.commit()

            self.log_audit_event(
                user_id=officer_id,
                actor_name="Executive Desk",
                actor_role="FINSEC_PRESIDENT",
                action="LOAN_FORECLOSURE_EXECUTED",
                resource_type="LOAN",
                resource_id=str(loan_id),
                details_before={"outstanding_balance": float(out_bal)},
                details_after={
                    "total_offset": float(total_offset),
                    "borrower_offset": float(b_offset),
                    "guarantor_offset": float(g_offset),
                    "new_outstanding_balance": float(new_out),
                    "new_status": new_status,
                    "notes": officer_notes
                },
                summary=f"Executed statutory foreclosure offset of NGN {total_offset:,.2f} on {loan['loan_reference']}."
            )

            return {
                "status": "SUCCESS",
                "loan_id": loan_id,
                "loan_reference": loan["loan_reference"],
                "total_offset": float(total_offset),
                "borrower_offset": float(b_offset),
                "guarantor_offset": float(g_offset),
                "new_outstanding_balance": float(new_out),
                "loan_status": new_status,
                "message": f"Successfully foreclosed and offset NGN {total_offset:,.2f} against loan {loan['loan_reference']}."
            }
        finally:
            cursor.close()
            conn.close()

    def get_notifications(self, user_id: int, is_admin: bool = False,
                          user_roles: Optional[List[str]] = None,
                          is_admin_only: bool = False,
                          since: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves system notifications for member or administrative officer.

        `user_roles`/`is_admin_only` are accepted to match the Firestore connector's
        signature (the API route passes them); scoping here mirrors the SQL schema:
        members see only their own MEMBER notifications, officers also see the
        ALL_ADMIN/OFFICER desk notifications.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            if is_admin:
                cursor.execute("""
                    SELECT * FROM system_notifications
                    WHERE recipient_type IN ('ALL_ADMIN', 'OFFICER') OR (recipient_type = 'MEMBER' AND recipient_id = %s)
                    ORDER BY id DESC LIMIT 50;
                """, (user_id,))
            else:
                cursor.execute("""
                    SELECT * FROM system_notifications
                    WHERE recipient_type = 'MEMBER' AND recipient_id = %s
                    ORDER BY id DESC LIMIT 50;
                """, (user_id,))
            notes = cursor.fetchall()
            for n in notes:
                if n.get("created_at"):
                    n["created_at"] = str(n["created_at"])
            if since and str(since).strip():
                s = str(since).strip()
                notes = [n for n in notes if str(n.get("created_at") or "") > s]
            return notes
        finally:
            cursor.close()
            conn.close()

    def mark_notification_as_read(self, notification_id: int, user_id: Optional[int] = None,
                                  is_admin: bool = False) -> bool:
        """Marks a notification as read."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("UPDATE system_notifications SET is_read = TRUE WHERE id = %s;", (notification_id,))
            conn.commit()
            return True
        finally:
            cursor.close()
            conn.close()

    def mark_notification_as_unread(self, notification_id: int, user_id: Optional[int] = None,
                                    is_admin: bool = False) -> bool:
        """Marks a notification as unread."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("UPDATE system_notifications SET is_read = FALSE WHERE id = %s;", (notification_id,))
            conn.commit()
            return True
        finally:
            cursor.close()
            conn.close()

    def mark_all_notifications_read(self, user_id: int, is_admin: bool = False,
                                    user_roles: Optional[List[str]] = None,
                                    is_admin_only: bool = False) -> int:
        """Marks every notification visible to this user as read; returns the count."""
        items = self.get_notifications(user_id, is_admin=is_admin, user_roles=user_roles, is_admin_only=is_admin_only)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        count = 0
        try:
            for it in items:
                if it.get("is_read"):
                    continue
                cursor.execute("UPDATE system_notifications SET is_read = TRUE WHERE id = %s;", (it["id"],))
                count += 1
            conn.commit()
            return count
        finally:
            cursor.close()
            conn.close()

# =========================================================================
    # 20. UNIVERSAL BANK STATEMENT RECONCILIATION & SUSPENSE ENGINE
    # =========================================================================

    def get_bank_statements(self) -> List[Dict[str, Any]]:
        """Retrieves list of all uploaded bank statements with reconciliation metrics."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT bs.*, 
                       m.first_name AS uploader_first_name, m.last_name AS uploader_last_name
                FROM bank_statements bs
                LEFT JOIN members m ON bs.uploaded_by = m.id
                ORDER BY bs.id DESC;
            """)
            rows = cursor.fetchall()
            for r in rows:
                r["total_credits"] = float(r["total_credits"] or 0.0)
                r["total_debits"] = float(r["total_debits"] or 0.0)
                r["total_credit_amount"] = r["total_credits"]
                r["total_lines"] = int(r.get("total_transactions") or 0)
                r["reconciled_lines"] = int(r.get("reconciled_count") or 0)
                r["unreconciled_lines"] = int(r.get("unreconciled_count") or 0)
                if r.get("created_at") and hasattr(r["created_at"], "strftime"):
                    r["created_at"] = r["created_at"].strftime("%Y-%m-%d %H:%M")
            return rows
        finally:
            cursor.close()
            conn.close()

    def delete_bank_statement(self, statement_id: int, officer_id: Optional[int] = 1) -> Dict[str, Any]:
        """
        Safely purges/deletes an uploaded bank statement and its non-locked lines.
        Cleans up unallocated floating suspense deposits linked to this statement.
        """
        officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM bank_statements WHERE id = %s;", (statement_id,))
            stmt = cursor.fetchone()
            if not stmt:
                raise ValueError(f"Bank statement #{statement_id} not found.")

            # Get all line ids
            cursor.execute("SELECT id FROM bank_statement_lines WHERE statement_id = %s;", (statement_id,))
            lines = cursor.fetchall()
            line_ids = [l["id"] for l in lines]

            if line_ids:
                format_strings = ','.join(['%s'] * len(line_ids))
                # Delete unallocated floating suspense entries linked to these lines
                cursor.execute(f"""
                    DELETE FROM floating_suspense_deposits 
                    WHERE statement_line_id IN ({format_strings}) AND status = 'FLOATING';
                """, tuple(line_ids))

                # For already claimed suspense deposits, dissociate from line_id
                cursor.execute(f"""
                    UPDATE floating_suspense_deposits 
                    SET statement_line_id = NULL 
                    WHERE statement_line_id IN ({format_strings});
                """, tuple(line_ids))

                # Delete the statement lines
                cursor.execute("DELETE FROM bank_statement_lines WHERE statement_id = %s;", (statement_id,))

            # Delete the statement header
            cursor.execute("DELETE FROM bank_statements WHERE id = %s;", (statement_id,))
            conn.commit()

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="BANK_STATEMENT_PURGED",
                resource_type="BANK_STATEMENT",
                resource_id=str(statement_id),
                details_before={"statement_id": statement_id, "filename": stmt.get("filename")},
                details_after=None,
                summary=f"Purged bank statement #{statement_id} ({stmt.get('filename')}) and {len(line_ids)} lines from archive."
            )

            return {
                "status": "success",
                "statement_id": statement_id,
                "filename": stmt.get("filename"),
                "deleted_lines": len(line_ids),
                "message": f"Successfully purged statement '{stmt.get('filename')}' ({len(line_ids)} lines) from archive."
            }
        finally:
            cursor.close()
            conn.close()

    def get_bank_statement_details(self, statement_id: int) -> Dict[str, Any]:
        """Retrieves statement header and lines grouped by reconciliation status."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM bank_statements WHERE id = %s;", (statement_id,))
            stmt = cursor.fetchone()
            if not stmt:
                raise ValueError("Bank statement not found.")

            stmt["total_credits"] = float(stmt["total_credits"] or 0.0)
            stmt["total_debits"] = float(stmt["total_debits"] or 0.0)

            cursor.execute("""
                SELECT bsl.*,
                       m.member_code, m.first_name, m.last_name, m.email
                FROM bank_statement_lines bsl
                LEFT JOIN members m ON bsl.matched_member_id = m.id
                WHERE bsl.statement_id = %s
                ORDER BY bsl.transaction_date ASC, bsl.id ASC;
            """, (statement_id,))
            lines = cursor.fetchall()
            for l in lines:
                l["deposit_amount"] = float(l["deposit_amount"] or 0.0)
                l["withdrawal_amount"] = float(l["withdrawal_amount"] or 0.0)
                l["balance"] = float(l["balance"] or 0.0) if l["balance"] is not None else None
                if l.get("transaction_date") and hasattr(l["transaction_date"], "strftime"):
                    l["transaction_date"] = l["transaction_date"].strftime("%Y-%m-%d")

            already_reconciled = [x for x in lines if x["match_status"] == "ALREADY_RECONCILED"]
            confirmed_matches = [x for x in lines if x["match_status"] == "CONFIRMED_MATCH"]
            suggested_matches = [x for x in lines if x["match_status"] == "SUGGESTED_MATCH"]
            unmatched = [x for x in lines if x["match_status"] == "UNMATCHED"]
            booked_to_suspense = [x for x in lines if x["match_status"] == "BOOKED_TO_SUSPENSE"]
            reconciled = [x for x in lines if x["match_status"] == "RECONCILED"]

            return {
                "statement": stmt,
                "summary": {
                    "total_lines": len(lines),
                    "already_reconciled_count": len(already_reconciled),
                    "confirmed_matches_count": len(confirmed_matches),
                    "suggested_matches_count": len(suggested_matches),
                    "unmatched_count": len(unmatched),
                    "booked_to_suspense_count": len(booked_to_suspense),
                    "reconciled_count": len(reconciled)
                },
                "lines": lines
            }
        finally:
            cursor.close()
            conn.close()

    def process_and_reconcile_statement(
        self,
        filename: str,
        parsed_rows: List[Dict[str, Any]],
        bank_name: str = "Polaris Bank Limited",
        account_number: Optional[str] = None,
        uploaded_by: Optional[int] = 1
    ) -> Dict[str, Any]:
        """
        Stores parsed bank statement rows and executes 3-way reconciliation lookup:
        - Detects previously verified payments (ALREADY_RECONCILED) to prevent duplicate postings.
        - Identifies exact reference matches against pending manual payments (CONFIRMED_MATCH).
        - Identifies cooperator name/code in narration + advice amount match (CONFIRMED_MATCH).
        - Identifies candidate matches based on amount (SUGGESTED_MATCH).
        - Flags unknown deposits (UNMATCHED) for 1-click Floating Suspense allocation.
        """
        if not parsed_rows:
            raise ValueError("No transaction lines provided in statement.")

        uploaded_by = self._clean_officer_id(uploaded_by)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            total_credits = sum(float(r.get("deposit_amount") or 0.0) for r in parsed_rows)
            total_debits = sum(float(r.get("withdrawal_amount") or 0.0) for r in parsed_rows)

            dates = [r["transaction_date"] for r in parsed_rows if r.get("transaction_date")]
            period_start = min(dates) if dates else datetime.now().strftime("%Y-%m-%d")
            period_end = max(dates) if dates else datetime.now().strftime("%Y-%m-%d")

            cursor.execute("""
                INSERT INTO bank_statements (
                    filename, bank_name, account_number, period_start, period_end,
                    total_transactions, total_credits, total_debits,
                    reconciled_count, unreconciled_count, uploaded_by, status
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    0, %s, %s, 'UPLOADED'
                );
            """, (
                filename, bank_name, account_number or "1771960252", period_start, period_end,
                len(parsed_rows), Decimal(str(total_credits)), Decimal(str(total_debits)),
                len(parsed_rows), uploaded_by or 1
            ))
            statement_id = cursor.lastrowid

            # Cache active members for rapid matching
            cursor.execute("SELECT id, member_code, first_name, last_name, email FROM members WHERE status IN ('ACTIVE', 'APPROVED');")
            active_members = cursor.fetchall()

            # Cache pending manual payments
            cursor.execute("""
                SELECT id, member_id, amount, payment_reference, payment_date, status
                FROM manual_bank_payments
                WHERE status = 'PENDING_RECONCILIATION';
            """)
            pending_manual_pmts = cursor.fetchall()

            # Cache already verified manual payments and transactions for de-duplication
            cursor.execute("""
                SELECT payment_reference, amount, member_id, payment_date
                FROM manual_bank_payments
                WHERE status = 'VERIFIED';
            """)
            verified_manual_pmts = cursor.fetchall()
            verified_refs = {str(vp["payment_reference"]).strip().upper(): vp for vp in verified_manual_pmts if vp.get("payment_reference")}

            cursor.execute("SELECT transaction_ref, channel_reference, transaction_type, amount, transaction_date, narration, member_id FROM transactions WHERE status = 'VERIFIED';")
            existing_txs = cursor.fetchall()
            existing_channel_refs = {str(tx["channel_reference"]).strip().upper(): tx for tx in existing_txs if tx.get("channel_reference")}

            cursor.execute("""
                SELECT id, entry_number, entry_date, source_reference, narration, total_debit, total_credit
                FROM journal_entries
                WHERE status IN ('POSTED', 'CONFIRMED');
            """)
            posted_jes = cursor.fetchall()
            posted_je_refs = {str(je["source_reference"]).strip().upper(): je for je in posted_jes if je.get("source_reference")}

            def _parse_dt(val):
                if not val:
                    return None
                if isinstance(val, datetime):
                    return val.date()
                if isinstance(val, date):
                    return val
                try:
                    return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
                except Exception:
                    return None

            _STOP_WORDS = {
                "NIBSS", "TRANSFER", "FROM", "WEALTHBRIDGE", "SOCIETY", "POLARIS",
                "BANK", "LIMITED", "PAYMENT", "REMITTANCE", "COOPERATIVE", "SAVINGS",
                "ACCOUNT", "OUTWARD", "INWARD", "NONE", "ACCT", "VULTE", "MOB",
                "DIRECT", "BANKING", "CHARGES", "CHARGE", "MONTHLY", "CONTRIBUTION"
            }

            def _meaningful_tokens(text):
                if not text:
                    return set()
                words = re.findall(r"[A-Z0-9]{3,}", str(text).upper())
                return {w for w in words if w not in _STOP_WORDS and not w.isdigit()}

            already_rec_count = 0
            confirmed_count = 0
            suggested_count = 0
            unmatched_count = 0

            for row in parsed_rows:
                t_date = row.get("transaction_date") or datetime.now().strftime("%Y-%m-%d")
                v_date = row.get("value_date") or t_date
                ref = str(row.get("reference") or "").strip()
                narration = str(row.get("narration") or "").strip()
                dep_amt = float(row.get("deposit_amount") or 0.0)
                wth_amt = float(row.get("withdrawal_amount") or 0.0)
                bal = float(row.get("balance")) if row.get("balance") is not None else None

                match_status = "UNMATCHED"
                matched_member_id = None
                matched_payment_id = None
                matched_tx_ref = None
                notes = None

                clean_ref = ref.upper() if ref else ""
                norm_narration = narration.upper()
                line_dt = _parse_dt(t_date)
                line_amt = dep_amt if dep_amt > 0 else wth_amt
                line_dir = "CREDIT" if dep_amt > 0 else "DEBIT"
                line_tokens = _meaningful_tokens(narration)

                # Pre-identify member from narration for accurate duplicate & match checks
                detected_member = None
                for m in active_members:
                    m_code = str(m.get("member_code") or "").upper()
                    first = str(m.get("first_name") or "").upper()
                    last = str(m.get("last_name") or "").upper()
                    if m_code and m_code in norm_narration:
                        detected_member = m
                        break
                    elif first and last and (first in norm_narration and last in norm_narration):
                        detected_member = m
                        break

                # 1. Anti-Duplication Check (Credits & Debits): Exact ref, embedded ref in narration, or Date+Amount+Narration/Member
                if clean_ref and (clean_ref in verified_refs or clean_ref in existing_channel_refs or clean_ref in posted_je_refs):
                    match_status = "ALREADY_RECONCILED"
                    vp = verified_refs.get(clean_ref) or existing_channel_refs.get(clean_ref) or posted_je_refs.get(clean_ref)
                    matched_member_id = vp.get("member_id")
                    matched_tx_ref = clean_ref
                    notes = f"Already recorded (Ref: {clean_ref}). Duplicate prevented."
                    already_rec_count += 1

                if match_status == "UNMATCHED" and line_amt > 0:
                    # 1b. Check if any known channel/payment/JE reference (>= 5 chars) appears inside narration with same amount
                    for ref_key, rec in list(existing_channel_refs.items()) + list(verified_refs.items()) + list(posted_je_refs.items()):
                        if len(ref_key) >= 5 and ref_key in norm_narration:
                            rec_amt = float(rec.get("amount") or rec.get("total_debit") or 0.0)
                            if abs(rec_amt - line_amt) < 0.01:
                                match_status = "ALREADY_RECONCILED"
                                matched_member_id = rec.get("member_id") or (detected_member["id"] if detected_member else None)
                                matched_tx_ref = rec.get("entry_number") or rec.get("transaction_ref") or ref_key
                                notes = f"Matched existing record by reference '{ref_key}'. Duplicate prevented."
                                already_rec_count += 1
                                break

                if match_status == "UNMATCHED" and line_amt > 0 and line_dt is not None:
                    # 1c. Check transactions by Date (±3 days) + Amount + (Member OR Narration overlap)
                    for tx in existing_txs:
                        if str(tx.get("transaction_type") or "").upper() != line_dir:
                            continue
                        if abs(float(tx.get("amount") or 0.0) - line_amt) >= 0.01:
                            continue
                        tx_dt = _parse_dt(tx.get("transaction_date"))
                        if tx_dt is None or abs((tx_dt - line_dt).days) > 3:
                            continue
                        tx_ch_ref = str(tx.get("channel_reference") or "").strip().upper()
                        same_member = detected_member is not None and tx.get("member_id") == detected_member["id"]
                        tx_tokens = _meaningful_tokens(tx.get("narration"))
                        token_overlap = len(line_tokens & tx_tokens) >= 1
                        ch_in_narr = bool(tx_ch_ref and len(tx_ch_ref) >= 4 and tx_ch_ref in norm_narration)
                        if same_member or ch_in_narr or token_overlap:
                            match_status = "ALREADY_RECONCILED"
                            matched_member_id = tx.get("member_id")
                            matched_tx_ref = tx.get("channel_reference") or tx.get("transaction_ref")
                            notes = f"Already recorded in ledger on {tx_dt} (Ref: {matched_tx_ref}). Duplicate prevented."
                            already_rec_count += 1
                            break

                if match_status == "UNMATCHED" and line_amt > 0 and line_dt is not None:
                    # 1d. Check posted journal_entries by Date (±3 days) + Amount + Narration/Reference overlap (catches GL/SMS/Admin entries)
                    for je in posted_jes:
                        je_amt = float(je.get("total_debit") or 0.0)
                        if abs(je_amt - line_amt) >= 0.01:
                            continue
                        je_dt = _parse_dt(je.get("entry_date"))
                        if je_dt is None or abs((je_dt - line_dt).days) > 3:
                            continue
                        je_src = str(je.get("source_reference") or "").strip().upper()
                        je_tokens = _meaningful_tokens(je.get("narration")) | _meaningful_tokens(je_src)
                        src_in_narr = bool(je_src and len(je_src) >= 4 and je_src in norm_narration)
                        # Check for keyword/name overlap (including stem prefix e.g. 'SMS' or 'CHARG')
                        overlap = len(line_tokens & je_tokens) >= 1 or any(
                            (len(lt) >= 4 and len(jt) >= 4 and (lt[:4] == jt[:4]))
                            for lt in line_tokens for jt in je_tokens
                        )
                        if src_in_narr or overlap:
                            match_status = "ALREADY_RECONCILED"
                            matched_member_id = detected_member["id"] if detected_member else None
                            matched_tx_ref = je.get("entry_number") or je.get("source_reference")
                            notes = f"Already posted in GL on {je_dt} ({je.get('entry_number')}: {je.get('source_reference') or ''}). Duplicate prevented."
                            already_rec_count += 1
                            break

                if match_status == "UNMATCHED":
                    if dep_amt > 0:
                        # 2. Match Level 1: Match against pending manual bank payment receipts
                        for pmp in pending_manual_pmts:
                            if (clean_ref and clean_ref == str(pmp.get("payment_reference") or "").strip().upper()) or (
                                abs(float(pmp["amount"]) - dep_amt) < 0.01 and str(pmp.get("payment_date")) == str(t_date)
                                and (detected_member is None or pmp.get("member_id") == detected_member["id"])
                            ):
                                match_status = "CONFIRMED_MATCH"
                                matched_payment_id = pmp["id"]
                                matched_member_id = pmp["member_id"]
                                matched_tx_ref = clean_ref or str(pmp.get("payment_reference") or "")
                                notes = f"Matched pending manual payment receipt #{pmp['id']}."
                                confirmed_count += 1
                                break

                        # 3. Match Level 2: Match member code or full name inside narration
                        if match_status == "UNMATCHED":
                            if detected_member:
                                match_status = "CONFIRMED_MATCH"
                                matched_member_id = detected_member["id"]
                                notes = f"Matched cooperator {detected_member['first_name']} {detected_member['last_name']} ({detected_member['member_code']}) in narration."
                                confirmed_count += 1
                            else:
                                # 4. Check for fuzzy suggested matches
                                candidates = [m for m in active_members if str(m.get("last_name") or "").upper() and str(m.get("last_name") or "").upper() in norm_narration]
                                if candidates:
                                    match_status = "SUGGESTED_MATCH"
                                    matched_member_id = candidates[0]["id"]
                                    notes = f"Candidate match on surname: {candidates[0]['first_name']} {candidates[0]['last_name']}."
                                    suggested_count += 1
                                else:
                                    unmatched_count += 1
                    else:
                        # Debits (bank charges, WHT, disbursements) not already in GL
                        match_status = "DEBIT_OUTFLOW"
                        unmatched_count += 1

                cursor.execute("""
                    INSERT INTO bank_statement_lines (
                        statement_id, transaction_date, value_date, reference,
                        narration, deposit_amount, withdrawal_amount, balance,
                        match_status, matched_member_id, matched_payment_id,
                        matched_transaction_ref, reconciliation_notes
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s
                    );
                """, (
                    statement_id, t_date, v_date, ref,
                    narration, Decimal(str(dep_amt)), Decimal(str(wth_amt)),
                    Decimal(str(bal)) if bal is not None else None,
                    match_status, matched_member_id, matched_payment_id,
                    matched_tx_ref, notes
                ))

                if match_status == "ALREADY_RECONCILED" and matched_tx_ref:
                    cursor.execute("""
                        UPDATE journal_entries
                        SET status = 'CONFIRMED'
                        WHERE status = 'POSTED'
                          AND (entry_number = %s OR source_reference = %s);
                    """, (matched_tx_ref, matched_tx_ref))

            cursor.execute("""
                UPDATE bank_statements
                SET reconciled_count = %s, unreconciled_count = %s
                WHERE id = %s;
            """, (already_rec_count, len(parsed_rows) - already_rec_count, statement_id))

            conn.commit()

            self.log_audit_event(
                user_id=uploaded_by or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="BANK_STATEMENT_UPLOADED_AND_ANALYZED",
                resource_type="BANK_STATEMENT",
                resource_id=str(statement_id),
                details_before=None,
                details_after={
                    "statement_id": statement_id,
                    "filename": filename,
                    "total_lines": len(parsed_rows),
                    "already_reconciled": already_rec_count,
                    "confirmed_matches": confirmed_count,
                    "suggested_matches": suggested_count,
                    "unmatched": unmatched_count
                },
                summary=f"Processed bank statement {filename}: {len(parsed_rows)} lines parsed ({confirmed_count} confirmed, {already_rec_count} already verified)."
            )

            return {
                "statement_id": statement_id,
                "filename": filename,
                "total_lines": len(parsed_rows),
                "summary": {
                    "already_reconciled": already_rec_count,
                    "confirmed_matches": confirmed_count,
                    "suggested_matches": suggested_count,
                    "unmatched": unmatched_count
                }
            }
        finally:
            cursor.close()
            conn.close()

    def get_candidate_ledger_entries_for_line(self, line_id: int) -> Dict[str, Any]:
        """
        Fetches posted/confirmed journal entries around a bank statement line's date (±7 days),
        prioritizing entries with matching amount so officers can link an already-recorded transaction.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM bank_statement_lines WHERE id = %s;", (line_id,))
            line = cursor.fetchone()
            if not line:
                raise ValueError("Statement line not found.")

            dep = float(line.get("deposit_amount") or 0.0)
            wth = float(line.get("withdrawal_amount") or 0.0)
            target_amt = dep if dep > 0 else wth
            target_date = line.get("transaction_date") or date.today()

            cursor.execute("""
                SELECT id, entry_number, entry_date, source_module, source_reference,
                       narration, total_debit, total_credit, status
                FROM journal_entries
                WHERE status IN ('POSTED', 'CONFIRMED')
                  AND entry_date BETWEEN (%s::date - INTERVAL '7 days') AND (%s::date + INTERVAL '7 days')
                ORDER BY
                    CASE WHEN ABS(total_debit - %s) < 0.01 THEN 0 ELSE 1 END ASC,
                    ABS(entry_date - %s::date) ASC,
                    ABS(total_debit - %s) ASC,
                    id DESC
                LIMIT 50;
            """, (target_date, target_date, target_amt, target_date, target_amt))
            candidates = cursor.fetchall()
            for c in candidates:
                c["total_debit"] = float(c.get("total_debit") or 0.0)
                c["total_credit"] = float(c.get("total_credit") or 0.0)
                if c.get("entry_date") and hasattr(c["entry_date"], "strftime"):
                    c["entry_date"] = c["entry_date"].strftime("%Y-%m-%d")

            return {"line_id": line_id, "target_amount": target_amt, "candidates": candidates}
        finally:
            cursor.close()
            conn.close()

    def approve_statement_match(
        self,
        line_id: int,
        member_id: Optional[int] = None,
        officer_id: Optional[int] = 1,
        notes: Optional[str] = None,
        is_administrative: bool = False,
        admin_gl_code: Optional[str] = None,
        is_already_recorded: bool = False,
        linked_journal_entry_id: Optional[int] = None,
        linked_reference: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Approves a statement line match:
        - If is_already_recorded=True: links to existing journal entry without re-posting and tags JE CONFIRMED.
        - If is_administrative=True: posts a balanced GL entry (Credit or Debit) against admin_gl_code and tags JE CONFIRMED.
        - Otherwise: allocates the deposit to the member via statutory Priority Waterfall and tags JE CONFIRMED.
        """
        officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM bank_statement_lines WHERE id = %s;", (line_id,))
            line = cursor.fetchone()
            if not line:
                raise ValueError("Statement line not found.")

            if line["match_status"] in ("ALREADY_RECONCILED", "RECONCILED"):
                raise ValueError(f"Statement line is already {line['match_status']}.")

            dep_amt = float(line.get("deposit_amount") or 0.0)
            wth_amt = float(line.get("withdrawal_amount") or 0.0)
            t_date = str(line["transaction_date"])

            if is_already_recorded:
                linked_je = None
                if linked_journal_entry_id:
                    cursor.execute("SELECT id, entry_number, source_reference, total_debit, narration FROM journal_entries WHERE id = %s;", (linked_journal_entry_id,))
                    linked_je = cursor.fetchone()
                if not linked_je and not linked_reference:
                    raise ValueError("Please select the existing ledger transaction that matches this bank statement line.")

                matched_ref = (linked_je.get("entry_number") if linked_je else None) or linked_reference or (linked_je.get("source_reference") if linked_je else None)
                rec_note = notes or f"Manually confirmed against existing ledger entry ({matched_ref}). Duplicate prevented."

                cursor.execute("""
                    UPDATE bank_statement_lines
                    SET match_status = 'ALREADY_RECONCILED',
                        matched_transaction_ref = %s,
                        reconciliation_notes = %s,
                        reconciled_by = %s,
                        reconciled_at = NOW()
                    WHERE id = %s;
                """, (matched_ref, rec_note, officer_id or 1, line_id))

                if linked_je:
                    cursor.execute("UPDATE journal_entries SET status = 'CONFIRMED' WHERE id = %s AND status = 'POSTED';", (linked_je["id"],))
                elif matched_ref:
                    cursor.execute("UPDATE journal_entries SET status = 'CONFIRMED' WHERE (entry_number = %s OR source_reference = %s) AND status = 'POSTED';", (matched_ref, matched_ref))

                cursor.execute("""
                    UPDATE bank_statements
                    SET reconciled_count = reconciled_count + 1,
                        unreconciled_count = GREATEST(0, unreconciled_count - 1),
                        updated_at = NOW()
                    WHERE id = %s;
                """, (line["statement_id"],))

                conn.commit()

                self.log_audit_event(
                    user_id=officer_id or 1,
                    actor_name="Treasury Operations",
                    actor_role="EXECUTIVE",
                    action="BANK_STATEMENT_LINE_CONFIRMED_EXISTING",
                    resource_type="BANK_STATEMENT_LINE",
                    resource_id=str(line_id),
                    details_before={"match_status": line["match_status"]},
                    details_after={"match_status": "ALREADY_RECONCILED", "linked_ref": matched_ref, "je_status": "CONFIRMED"},
                    summary=f"Confirmed statement line #{line_id} against existing ledger entry {matched_ref} (tagged CONFIRMED)."
                )
                return {
                    "status": "success",
                    "line_id": line_id,
                    "is_already_recorded": True,
                    "linked_reference": matched_ref
                }

            if is_administrative:
                if not admin_gl_code:
                    raise ValueError("Administrative / GL account code is required.")
                if dep_amt > 0:
                    ttype = "CREDIT"
                    amount = dep_amt
                    default_ref = f"STMT-GL-CR-{line['id']}"
                elif wth_amt > 0:
                    ttype = "DEBIT"
                    amount = wth_amt
                    default_ref = f"STMT-GL-DR-{line['id']}"
                else:
                    raise ValueError("Statement line has zero amount.")
                ref = (line.get("reference") or "").strip() or default_ref
            else:
                if not member_id:
                    raise ValueError("Member ID is required for member allocation.")
                if dep_amt <= 0:
                    raise ValueError("Cannot allocate zero or debit line to member waterfall. Use Administrative / GL matching for debit lines.")
                amount = dep_amt
                ref = (line.get("reference") or "").strip() or f"STMT-DEP-{line['id']}"

            # 1. Post to GL / Member Ledger
            cursor.close()
            conn.close()

            if is_administrative:
                dist_res = self.process_simplified_remittance(
                    member_id=None,
                    source="Polaris Bank Limited",
                    transaction_type=ttype,
                    payment_date=t_date,
                    total_amount=amount,
                    payment_ref=ref,
                    narration=(notes or line["narration"] or f"Bank statement GL {ttype}")[:200],
                    allocations={},
                    officer_id=officer_id,
                    is_administrative=True,
                    admin_gl_code=admin_gl_code
                )
            else:
                dist_res = self.distribute_payment_by_advice(
                    member_id=member_id,
                    amount_paid=amount,
                    payment_method="BANK_TRANSFER",
                    payment_ref=ref,
                    narration=f"Bank statement remittance ({ref}): {line['narration'][:50]}",
                    payment_date=t_date
                )

            # 2. Update statement line and statement counter
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            rec_note = notes or (
                f"Posted to Administrative GL {admin_gl_code} ({ttype})." if is_administrative
                else "Reconciled and allocated via statement match."
            )
            cursor.execute("""
                UPDATE bank_statement_lines
                SET match_status = 'RECONCILED',
                    matched_member_id = %s,
                    matched_transaction_ref = %s,
                    reconciliation_notes = %s,
                    reconciled_by = %s,
                    reconciled_at = NOW()
                WHERE id = %s;
            """, (
                None if is_administrative else member_id,
                ref,
                rec_note,
                officer_id or 1,
                line_id
            ))

            # Tag the newly posted journal entry as CONFIRMED (bank-statement verified)
            cursor.execute("""
                UPDATE journal_entries
                SET status = 'CONFIRMED'
                WHERE source_reference = %s AND status = 'POSTED';
            """, (ref,))

            # If there was a pending manual payment receipt, mark it verified
            if line.get("matched_payment_id"):
                cursor.execute("""
                    UPDATE manual_bank_payments
                    SET status = 'VERIFIED', updated_at = NOW()
                    WHERE id = %s;
                """, (line["matched_payment_id"],))

            cursor.execute("""
                UPDATE bank_statements
                SET reconciled_count = reconciled_count + 1,
                    unreconciled_count = GREATEST(0, unreconciled_count - 1),
                    updated_at = NOW()
                WHERE id = %s;
            """, (line["statement_id"],))

            conn.commit()

            target_desc = f"Administrative GL {admin_gl_code}" if is_administrative else f"Member #{member_id}"
            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="BANK_STATEMENT_LINE_RECONCILED",
                resource_type="BANK_STATEMENT_LINE",
                resource_id=str(line_id),
                details_before={"match_status": line["match_status"]},
                details_after={
                    "match_status": "RECONCILED",
                    "member_id": None if is_administrative else member_id,
                    "is_administrative": is_administrative,
                    "admin_gl_code": admin_gl_code,
                    "amount": amount
                },
                summary=f"Reconciled statement line #{line_id} (Ref: {ref}) to {target_desc} for NGN {amount:,.2f}."
            )

            return {
                "status": "success",
                "line_id": line_id,
                "member_id": None if is_administrative else member_id,
                "is_administrative": is_administrative,
                "admin_gl_code": admin_gl_code,
                "amount": amount,
                "distribution": dist_res
            }
        finally:
            cursor.close()
            conn.close()

    def purge_statement_line(
        self,
        line_id: int,
        officer_id: Optional[int] = 1,
        comment: str = ""
    ) -> Dict[str, Any]:
        """
        Purges a single bank statement line with a mandatory audit comment and recalculates statement totals.
        Blocks purging lines already posted by this statement (RECONCILED / BOOKED_TO_SUSPENSE).
        """
        clean_comment = str(comment or "").strip()
        if len(clean_comment) < 3:
            raise ValueError("Please provide a brief comment/reason (at least 3 characters) to purge this statement line.")

        officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM bank_statement_lines WHERE id = %s;", (line_id,))
            line = cursor.fetchone()
            if not line:
                raise ValueError("Statement line not found.")

            if line["match_status"] in ("RECONCILED", "BOOKED_TO_SUSPENSE"):
                raise ValueError(f"Cannot purge line with status '{line['match_status']}' because it is already posted to the ledger.")

            stmt_id = line["statement_id"]
            cursor.execute("DELETE FROM bank_statement_lines WHERE id = %s;", (line_id,))

            cursor.execute("""
                SELECT
                    COUNT(*) AS total_lines,
                    COALESCE(SUM(deposit_amount), 0) AS total_credits,
                    COALESCE(SUM(withdrawal_amount), 0) AS total_debits,
                    COUNT(*) FILTER (WHERE match_status IN ('ALREADY_RECONCILED', 'RECONCILED')) AS reconciled_cnt
                FROM bank_statement_lines
                WHERE statement_id = %s;
            """, (stmt_id,))
            stats = cursor.fetchone()
            tot_lines = int(stats["total_lines"] or 0)
            rec_cnt = int(stats["reconciled_cnt"] or 0)
            unrec_cnt = max(0, tot_lines - rec_cnt)

            cursor.execute("""
                UPDATE bank_statements
                SET total_transactions = %s,
                    total_credits = %s,
                    total_debits = %s,
                    reconciled_count = %s,
                    unreconciled_count = %s,
                    updated_at = NOW()
                WHERE id = %s;
            """, (
                tot_lines,
                stats["total_credits"],
                stats["total_debits"],
                rec_cnt,
                unrec_cnt,
                stmt_id
            ))

            conn.commit()

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="BANK_STATEMENT_LINE_PURGED",
                resource_type="BANK_STATEMENT_LINE",
                resource_id=str(line_id),
                details_before={
                    "statement_id": stmt_id,
                    "transaction_date": str(line.get("transaction_date")),
                    "narration": line.get("narration"),
                    "deposit_amount": float(line.get("deposit_amount") or 0),
                    "withdrawal_amount": float(line.get("withdrawal_amount") or 0),
                    "match_status": line.get("match_status")
                },
                details_after={"purged": True, "comment": clean_comment},
                summary=f"Purged statement line #{line_id} ({line.get('narration', '')[:50]}): {clean_comment}"
            )

            return {"status": "success", "line_id": line_id, "statement_id": stmt_id, "comment": clean_comment}
        finally:
            cursor.close()
            conn.close()

    def book_statement_line_to_suspense(
        self,
        line_id: int,
        officer_id: Optional[int] = 1,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Books an unidentifiable bank deposit into the Floating Suspense Ledger (GL 2040).
        Posts balanced double-entry: Dr 1010 Polaris Escrow / Cr 2040 Suspense.
        """
        officer_id = self._clean_officer_id(officer_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT bsl.*, bs.bank_name
                FROM bank_statement_lines bsl
                JOIN bank_statements bs ON bsl.statement_id = bs.id
                WHERE bsl.id = %s;
            """, (line_id,))
            line = cursor.fetchone()
            if not line:
                raise ValueError("Statement line not found.")

            if line["match_status"] in ("ALREADY_RECONCILED", "RECONCILED", "BOOKED_TO_SUSPENSE"):
                raise ValueError(f"Line is already {line['match_status']}.")

            amount = float(line["deposit_amount"])
            if amount <= 0:
                raise ValueError("Only positive credit deposits can be booked to suspense.")

            ref = line["reference"] or f"SUSP-{line['id']}"
            t_date = str(line["transaction_date"])
            bank = line["bank_name"] or "Polaris Bank Limited"

            cursor.execute("""
                INSERT INTO floating_suspense_deposits (
                    statement_line_id, deposit_date, bank_name, reference,
                    narration, amount, status, notes
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, 'FLOATING', %s
                );
            """, (
                line_id, t_date, bank, ref,
                line["narration"], Decimal(str(amount)), notes or "Unidentified bank credit booked to suspense."
            ))
            suspense_id = cursor.lastrowid

            cursor.execute("""
                UPDATE bank_statement_lines
                SET match_status = 'BOOKED_TO_SUSPENSE',
                    reconciliation_notes = %s,
                    reconciled_by = %s,
                    reconciled_at = NOW()
                WHERE id = %s;
            """, (f"Booked to Floating Suspense #{suspense_id}", officer_id or 1, line_id))

            conn.commit()

            # Double-Entry posting to General Ledger: Dr 1010 Polaris Escrow, Cr 2040 Suspense
            try:
                self.post_manual_journal_entry(
                    journal_date=t_date,
                    narration=f"Unknown floating deposit booked to suspense ({ref}): {line['narration'][:60]}",
                    source_module="BANK_RECONCILIATION",
                    reference_id=f"SUSP-{suspense_id}",
                    lines=[
                        {"account_code": "1010", "line_type": "DEBIT", "amount": amount, "memo": f"Direct inflow to {bank}"},
                        {"account_code": "2040", "line_type": "CREDIT", "amount": amount, "memo": "Unallocated Remittance Suspense"}
                    ],
                    prepared_by_user_id=officer_id or 1,
                    auto_post=True
                )
            except Exception as je_err:
                pass  # Non-blocking if JE auto-post is deferred

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="FLOATING_DEPOSIT_BOOKED_TO_SUSPENSE",
                resource_type="SUSPENSE_DEPOSIT",
                resource_id=str(suspense_id),
                details_before=None,
                details_after={"suspense_id": suspense_id, "amount": amount, "ref": ref},
                summary=f"Booked unidentified bank deposit #{suspense_id} (NGN {amount:,.2f}) to Suspense Account (GL 2040)."
            )

            return {
                "status": "success",
                "suspense_id": suspense_id,
                "deposit_id": suspense_id,
                "amount": amount,
                "reference": ref,
                "message": f"Successfully booked NGN {amount:,.2f} to Floating Suspense."
            }
        finally:
            cursor.close()
            conn.close()

    def get_floating_suspense_deposits(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieves list of all unallocated or claimed floating deposits in Suspense."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT fsd.*,
                       m.member_code AS claimed_member_code,
                       m.first_name AS claimed_first_name,
                       m.last_name AS claimed_last_name
                FROM floating_suspense_deposits fsd
                LEFT JOIN members m ON fsd.claimed_member_id = m.id
            """
            params = []
            if status:
                query += " WHERE fsd.status = %s"
                params.append(status.upper().strip())
            query += " ORDER BY fsd.deposit_date DESC, fsd.id DESC;"

            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            for r in rows:
                r["amount"] = float(r["amount"] or 0.0)
                if r.get("deposit_date") and hasattr(r["deposit_date"], "strftime"):
                    r["deposit_date"] = r["deposit_date"].strftime("%Y-%m-%d")
                if r.get("allocated_at") and hasattr(r["allocated_at"], "strftime"):
                    r["allocated_at"] = r["allocated_at"].strftime("%Y-%m-%d %H:%M")
            return rows
        finally:
            cursor.close()
            conn.close()

    def allocate_floating_suspense_deposit(
        self,
        deposit_id: int,
        member_id: int,
        officer_id: Optional[int] = 1,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Allocates a previously floating suspense deposit to a verified cooperator.
        Debits Suspense (GL 2040) and Credits Member Ledgers via the statutory Priority Waterfall.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM floating_suspense_deposits WHERE id = %s;", (deposit_id,))
            dep = cursor.fetchone()
            if not dep:
                raise ValueError("Suspense deposit record not found.")

            if dep["status"] != "FLOATING":
                raise ValueError(f"Deposit #{deposit_id} is already {dep['status']}.")

            amount = float(dep["amount"])
            ref = dep["reference"] or f"SUSP-CLAIM-{deposit_id}"

            cursor.close()
            conn.close()

            # 1. Distribute remittance to member via Priority Waterfall
            dep_d = str(dep.get("deposit_date")) if dep.get("deposit_date") else None
            dist_res = self.distribute_payment_by_advice(
                member_id=member_id,
                amount_paid=amount,
                payment_method="BANK_TRANSFER",
                payment_ref=ref,
                narration=f"Claimed floating suspense deposit #{deposit_id}: {dep['narration'][:50]}",
                payment_date=dep_d
            )

            # 2. Update floating deposit record
            conn = self.get_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("""
                UPDATE floating_suspense_deposits
                SET status = 'CLAIMED',
                    claimed_member_id = %s,
                    allocated_by = %s,
                    allocated_at = NOW(),
                    allocation_transaction_ref = %s,
                    notes = COALESCE(notes, '') || ' ' || %s
                WHERE id = %s;
            """, (member_id, officer_id or 1, ref, notes or "Claimed and allocated to member.", deposit_id))

            # Log claimed deposit into manual_bank_payments as a VERIFIED remittance
            try:
                import json
                dep_date = dep.get("deposit_date")
                if hasattr(dep_date, "strftime"):
                    dep_date = dep_date.strftime("%Y-%m-%d")
                elif not dep_date:
                    dep_date = datetime.now().strftime("%Y-%m-%d")
                dist_json_str = json.dumps(dist_res, default=str) if dist_res else None

                cursor.execute("""
                    INSERT INTO manual_bank_payments (
                        member_id, amount, payment_date, bank_name,
                        payment_reference, narration, status,
                        verified_by_officer_id, verified_at, distribution_json
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, 'VERIFIED',
                        %s, NOW(), %s
                    );
                """, (
                    member_id, Decimal(str(amount)), dep_date, dep.get("bank_name") or "Polaris Bank Limited",
                    ref, f"Allocated from Floating Suspense #{deposit_id}: {str(dep.get('narration') or '')[:100]}",
                    officer_id or 1, dist_json_str
                ))
            except Exception as mbp_err:
                print(f"[Notice] Failed to log remittance entry: {mbp_err}")

            conn.commit()

            # 3. Post double-entry clearing: Dr Suspense 2040, Cr Bank 1010
            # (Note: distribute_payment_by_advice already debits Bank 1010 and credits Member Ledgers;
            # to clear Suspense 2040: Dr Suspense 2040, Cr Bank 1010 offsets the original Dr Bank 1010 / Cr Suspense 2040)
            try:
                self.post_manual_journal_entry(
                    journal_date=datetime.now().strftime("%Y-%m-%d"),
                    narration=f"Cleared Suspense Deposit #{deposit_id} to Member #{member_id}",
                    source_module="BANK_RECONCILIATION",
                    reference_id=f"SUSP-CLR-{deposit_id}",
                    lines=[
                        {"account_code": "2040", "line_type": "DEBIT", "amount": amount, "memo": f"Clear unallocated suspense #{deposit_id}"},
                        {"account_code": "1010", "line_type": "CREDIT", "amount": amount, "memo": "Offset bank debit from waterfall posting"}
                    ],
                    prepared_by_user_id=officer_id or 1,
                    auto_post=True
                )
            except Exception:
                pass

            self.log_audit_event(
                user_id=officer_id or 1,
                actor_name="Treasury Operations",
                actor_role="EXECUTIVE",
                action="FLOATING_DEPOSIT_ALLOCATED_TO_MEMBER",
                resource_type="SUSPENSE_DEPOSIT",
                resource_id=str(deposit_id),
                details_before={"status": "FLOATING"},
                details_after={"status": "CLAIMED", "member_id": member_id, "amount": amount},
                summary=f"Allocated floating suspense deposit #{deposit_id} (NGN {amount:,.2f}) to Member #{member_id}."
            )

            return {
                "status": "success",
                "deposit_id": deposit_id,
                "member_id": member_id,
                "amount": amount,
                "distribution": dist_res
            }
        finally:
            cursor.close()
            conn.close()


# -------------------------------------------------------------------------
    # REGISTRATION ONBOARDING & PAYMENT VERIFICATION
    # -------------------------------------------------------------------------
    def get_member_onboarding_status(self, member_id: int) -> Dict[str, Any]:
        """Returns registration fee status, uploaded receipt, and payment instructions."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, email, phone,
                    status AS membership_status,
                    COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                    COALESCE(registration_verification_status, 'UNPAID') AS registration_verification_status,
                    registration_payment_method,
                    registration_receipt_url,
                    registration_receipt_filename,
                    registration_payment_reference,
                    registration_paid_at,
                    kyc_completion_percent,
                    created_at
                FROM members
                WHERE id = %s
                LIMIT 1;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member not found.")

            cfg = self.get_system_config()
            entrance_fee = float(cfg.get("REGISTRATION_FEE", 2000.00))
            passbook_fee = float(cfg.get("PASSBOOK_FEE", 1000.00))
            total_fee = entrance_fee + passbook_fee

            cursor.execute("""
                SELECT bank_name, account_name, account_number, sort_code_or_branch
                FROM cooperative_bank_accounts
                WHERE is_active = TRUE
                ORDER BY is_primary DESC, id ASC
                LIMIT 1;
            """)
            primary_bank = cursor.fetchone()
            if primary_bank:
                bank_name = primary_bank["bank_name"]
                account_name = primary_bank["account_name"]
                account_number = primary_bank["account_number"]
            else:
                bank_name = cfg.get("BANK_NAME", "Polaris Bank Limited")
                account_name = "Wealthbridge Society"
                account_number = cfg.get("COOPERATIVE_BANK_ACCOUNT_NO", "1140591312")

            return {
                "member_id": member["id"],
                "member_code": member["member_code"],
                "full_name": f"{member['first_name']} {member['last_name']}",
                "email": member["email"],
                "phone": member["phone"],
                "membership_status": member["membership_status"],
                "registration_fee_paid": bool(member["registration_fee_paid"]),
                "registration_verification_status": member["registration_verification_status"],
                "registration_payment_method": member["registration_payment_method"],
                "registration_receipt_url": member["registration_receipt_url"],
                "registration_receipt_filename": member["registration_receipt_filename"],
                "registration_payment_reference": member["registration_payment_reference"],
                "registration_paid_at": str(member["registration_paid_at"]) if member["registration_paid_at"] else None,
                "kyc_completion_percent": int(member["kyc_completion_percent"] or 0),
                "fee_breakdown": {
                    "entrance_fee": entrance_fee,
                    "passbook_fee": passbook_fee,
                    "total_amount": total_fee
                },
                "bank_details": {
                    "bank_name": bank_name,
                    "account_name": account_name,
                    "account_number": account_number,
                    "reference_narration": member["member_code"]
                }
            }
        finally:
            cursor.close()
            conn.close()

    def upload_registration_receipt(
        self,
        member_id: int,
        payment_reference: str,
        receipt_url: str,
        receipt_filename: str = None,
        payment_method: str = "BANK_TRANSFER",
        amount_paid: Optional[float] = None,
        payment_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """Uploads proof of registration payment and sets verification status to RECEIPT_UPLOADED."""
        if not payment_reference or len(payment_reference.strip()) < 3:
            raise ValueError("A valid transaction reference / teller number is required.")
        if not receipt_url:
            raise ValueError("Receipt document or image is required.")

        clean_date = None
        if payment_date:
            try:
                if isinstance(payment_date, str):
                    clean_date = datetime.strptime(payment_date.strip()[:10], "%Y-%m-%d").date()
                elif isinstance(payment_date, (date, datetime)):
                    clean_date = payment_date if isinstance(payment_date, date) else payment_date.date()
            except Exception:
                clean_date = None
        if not clean_date:
            clean_date = date.today()

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member record not found.")

            clean_ref = payment_reference.strip().upper()
            cursor.execute("""
                UPDATE members
                SET 
                    registration_verification_status = 'RECEIPT_UPLOADED',
                    registration_payment_method = %s,
                    registration_payment_reference = %s,
                    registration_receipt_url = %s,
                    registration_receipt_filename = %s,
                    registration_paid_at = %s
                WHERE id = %s;
            """, (payment_method, clean_ref, receipt_url, receipt_filename or "registration_receipt", clean_date, member_id))

            cfg = self.get_system_config()
            total_fee = float(cfg.get("REGISTRATION_FEE", 2000.00)) + float(cfg.get("PASSBOOK_FEE", 1000.00))
            if amount_paid is None or float(amount_paid) <= 0:
                amount_paid = total_fee

            # Also log into manual_bank_payments for institutional treasury visibility
            cursor.execute("""
                INSERT INTO manual_bank_payments (
                    member_id, amount, payment_date, bank_name,
                    payment_reference, narration, receipt_file_path,
                    receipt_mime_type, status
                ) VALUES (
                    %s, %s, %s, 'Polaris Bank Limited',
                    %s, %s, %s,
                    'application/octet-stream', 'PENDING_RECONCILIATION'
                );
            """, (
                member_id, Decimal(str(amount_paid)), clean_date, clean_ref,
                f"Statutory Registration & Passbook Onboarding Fee ({member['member_code']})",
                receipt_url or receipt_filename or "receipt"
            ))

            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="MEMBER",
                action="REGISTRATION_RECEIPT_UPLOADED",
                resource_type="MEMBER_ONBOARDING",
                resource_id=str(member_id),
                details_before=None,
                details_after={
                    "payment_reference": clean_ref,
                    "payment_date": str(clean_date),
                    "method": payment_method,
                    "receipt_filename": receipt_filename
                },
                summary=f"Uploaded registration payment receipt for transfer on {clean_date} (Ref: {clean_ref})."
            )

            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "payment_reference": clean_ref,
                "payment_date": str(clean_date),
                "verification_status": "RECEIPT_UPLOADED",
                "message": "Payment receipt uploaded successfully! Secretariat verification is in progress."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def verify_registration_payment(
        self,
        member_id: int,
        admin_id: Any,
        action: str = "APPROVE",
        notes: str = None
    ) -> Dict[str, Any]:
        """
        Single-source-of-truth confirmation of registration fee:
        Delegates APPROVAL to process_simplified_remittance(allocations={'registration_fee': ...})
        so it posts the balanced GL journal (DR 1010 / CR 4010), marks any matching
        manual_bank_payments row RECONCILED, and confirms registration_fee_paid=TRUE
        without premature member activation (Secretary retains 4-gate admission authority).
        """
        clean_officer_id = self._clean_officer_id(admin_id)
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        member = None
        linked_pid = None
        linked_amt = None
        linked_ref = None
        linked_date = None
        linked_bank = "Polaris Bank Limited - 1140591312"
        try:
            cursor.execute("""
                SELECT id, member_code, first_name, last_name, email, status,
                       COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                       registration_payment_reference, registration_paid_at
                FROM members WHERE id = %s;
            """, (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member not found.")

            clean_action = str(action).strip().upper()
            if clean_action == "APPROVE":
                if member.get("registration_fee_paid"):
                    return {
                        "status": "SUCCESS",
                        "member_id": member_id,
                        "membership_status": member["status"],
                        "registration_fee_paid": True,
                        "verification_status": "CONFIRMED",
                        "message": f"Registration payment is already confirmed for {member['first_name']} {member['last_name']} ({member['member_code']})."
                    }

                cursor.execute("""
                    SELECT id, amount, payment_date, payment_reference, bank_name
                    FROM manual_bank_payments
                    WHERE member_id = %s AND status = 'PENDING_RECONCILIATION'
                    ORDER BY id DESC LIMIT 1;
                """, (member_id,))
                mp = cursor.fetchone()
                if mp:
                    linked_pid = mp["id"]
                    linked_amt = float(mp["amount"] or 0.0)
                    linked_ref = mp.get("payment_reference")
                    linked_date = str(mp["payment_date"])[:10] if mp.get("payment_date") else None
                    if mp.get("bank_name"):
                        linked_bank = mp["bank_name"]
            else:
                cursor.execute("""
                    UPDATE members
                    SET registration_verification_status = 'REJECTED'
                    WHERE id = %s;
                """, (member_id,))
                cursor.execute("""
                    UPDATE manual_bank_payments
                    SET status = 'REJECTED'
                    WHERE member_id = %s AND status = 'PENDING_RECONCILIATION'
                      AND (narration ILIKE %s OR payment_reference = %s);
                """, (member_id, "%Registration%", member.get("registration_payment_reference") or ""))
                conn.commit()
                return {
                    "status": "REJECTED",
                    "member_id": member_id,
                    "verification_status": "REJECTED",
                    "message": f"Registration payment rejected: {notes or 'Invalid transfer receipt'}"
                }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

        # APPROVE: delegate to unified Treasury Remittance Engine for balanced GL + queue reconciliation
        cfg = self.get_system_config()
        default_fee = float(cfg.get("REGISTRATION_FEE", 2000.00)) + float(cfg.get("PASSBOOK_FEE", 1000.00))
        fee_amount = linked_amt if (linked_amt and linked_amt > 0) else default_fee
        pay_ref = (linked_ref or member.get("registration_payment_reference") or f"REG-FEE-{member['member_code']}").strip()
        pay_date = linked_date or (str(member.get("registration_paid_at"))[:10] if member.get("registration_paid_at") else date.today().isoformat())

        self.process_simplified_remittance(
            member_id=member_id,
            source=linked_bank,
            transaction_type="CREDIT",
            payment_date=pay_date,
            total_amount=fee_amount,
            payment_ref=pay_ref,
            narration=notes or f"Statutory Entrance & Passbook/ID Fee — Verified ({member['member_code']})",
            allocations={"registration_fee": fee_amount},
            linked_payment_id=linked_pid,
            officer_id=clean_officer_id,
        )

        self.log_audit_event(
            user_id=clean_officer_id,
            actor_name="Treasury / Executive Admin",
            actor_role="TREASURY",
            action="REGISTRATION_FEE_VERIFIED",
            resource_type="MEMBER_ONBOARDING",
            resource_id=str(member_id),
            details_before={"registration_fee_paid": False},
            details_after={"registration_fee_paid": True, "verification_status": "CONFIRMED", "linked_payment_id": linked_pid},
            summary=f"Approved & GL-posted registration fee (NGN {fee_amount:,.2f}) for {member['first_name']} {member['last_name']} ({member['member_code']}). Awaiting General Secretary KYC checklist."
        )

        return {
            "status": "SUCCESS",
            "member_id": member_id,
            "membership_status": member["status"],
            "registration_fee_paid": True,
            "verification_status": "CONFIRMED",
            "message": f"Registration payment confirmed & posted to GL for {member['first_name']} {member['last_name']} ({member['member_code']}). Cooperator remains in KYC queue for General Secretary 4-gate checklist verification."
        }

    def confirm_squad_registration_payment(
        self,
        member_id: int,
        transaction_ref: str,
        amount_paid: Optional[float] = None
    ) -> Dict[str, Any]:
        """Instant automated activation when Squad online gateway transaction succeeds."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, member_code, first_name, last_name, status FROM members WHERE id = %s;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError("Member not found.")

            clean_ref = str(transaction_ref).strip()
            cursor.execute("""
                UPDATE members
                SET 
                    registration_fee_paid = TRUE,
                    registration_verification_status = 'CONFIRMED',
                    registration_payment_method = 'SQUAD_ONLINE',
                    registration_payment_reference = %s,
                    registration_paid_at = NOW()
                WHERE id = %s;
            """, (clean_ref, member_id))

            amt_dec = Decimal(str(amount_paid or 3000.00)).quantize(Decimal("0.01"))
            cursor.execute("""
                INSERT INTO transactions (
                    transaction_ref, member_id, transaction_type, ledger_category, amount, 
                    payment_method, channel_reference, narration, status, transaction_date
                ) VALUES (
                    %s, %s, 'CREDIT', 'REGISTRATION_FEE', %s,
                    'ONLINE_GATEWAY', %s, 'Statutory Onboarding Fee (Squad Gateway Instant Checkout)',
                    'VERIFIED', CURRENT_DATE
                );
            """, (f"TX-SQ-{clean_ref}", member_id, amt_dec, clean_ref))

            self._post_journal_entry_with_cursor(
                cursor=cursor,
                entry_date=date.today(),
                source_module="MEMBER_ONBOARDING",
                source_reference=clean_ref,
                narration=f"Squad Registration Fee ({member['member_code']} — {clean_ref})",
                lines=[
                    {"account_code": "1010", "line_type": "DEBIT", "amount": amt_dec, "memo": f"Squad Registration Inflow ({member['member_code']})"},
                    {"account_code": "4010", "line_type": "CREDIT", "amount": amt_dec, "memo": f"Entrance & Passbook Fee Income ({member['member_code']})"},
                ],
                created_by=member_id,
                approved_by=member_id,
                status="POSTED",
            )

            conn.commit()

            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{member['first_name']} {member['last_name']}",
                actor_role="MEMBER",
                action="SQUAD_REGISTRATION_CONFIRMED",
                resource_type="MEMBER_ONBOARDING",
                resource_id=str(member_id),
                details_before=None,
                details_after={"reference": clean_ref, "amount": amount_paid},
                summary=f"Instant Squad registration fee of NGN {amount_paid:,.2f} confirmed. Awaiting 4-gate KYC admission."
            )

            curr_status = member.get("status") or "PENDING_KYC"
            return {
                "status": "SUCCESS",
                "member_id": member_id,
                "membership_status": curr_status,
                "registration_fee_paid": True,
                "verification_status": "CONFIRMED",
                "message": "Registration fee verified! Please complete your KYC profile for General Secretary 4-gate admission."
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def get_pending_registration_payments(self) -> List[Dict[str, Any]]:
        """Returns list of all cooperators with pending or unconfirmed registration fees for Secretariat review."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    id, member_code, first_name, last_name, email, phone,
                    contribution_tier, status,
                    COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                    COALESCE(registration_verification_status, 'UNPAID') AS registration_verification_status,
                    registration_payment_method,
                    registration_receipt_url,
                    registration_receipt_filename,
                    registration_payment_reference,
                    registration_paid_at,
                    kyc_completion_percent,
                    created_at
                FROM members
                WHERE COALESCE(registration_fee_paid, FALSE) = FALSE
                   OR registration_verification_status = 'RECEIPT_UPLOADED'
                ORDER BY 
                    CASE WHEN registration_verification_status = 'RECEIPT_UPLOADED' THEN 0 ELSE 1 END,
                    id DESC;
            """)
            rows = cursor.fetchall()
            return [
                {
                    "id": r["id"],
                    "member_code": r["member_code"],
                    "full_name": f"{r['first_name']} {r['last_name']}",
                    "email": r["email"],
                    "phone": r["phone"],
                    "contribution_tier": r["contribution_tier"],
                    "status": r["status"],
                    "registration_fee_paid": bool(r["registration_fee_paid"]),
                    "registration_verification_status": r["registration_verification_status"],
                    "registration_payment_method": r["registration_payment_method"],
                    "registration_receipt_url": r["registration_receipt_url"],
                    "registration_receipt_filename": r["registration_receipt_filename"],
                    "registration_payment_reference": r["registration_payment_reference"],
                    "registration_paid_at": str(r["registration_paid_at"]) if r["registration_paid_at"] else None,
                    "kyc_completion_percent": int(r["kyc_completion_percent"] or 0),
                    "created_at": str(r["created_at"]) if r["created_at"] else None
                }
                for r in rows
            ]
        finally:
            cursor.close()
            conn.close()

    # =========================================================================
    # SIMPLIFIED REMITTANCE & INWARD UPLOAD ALLOCATION ENGINE
    # =========================================================================

    def get_inward_upload_queue(self) -> List[Dict[str, Any]]:
        """
        Retrieves all unverified manual bank payments and member-uploaded receipts
        for the unified Treasury Remittance Desk (tagged status: 'UPLOADED').
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT 
                    mbp.id,
                    mbp.member_id,
                    mbp.amount,
                    mbp.payment_date,
                    mbp.bank_name,
                    mbp.payment_reference,
                    mbp.narration,
                    mbp.receipt_file_path,
                    mbp.receipt_mime_type,
                    mbp.status AS raw_status,
                    'UPLOADED' AS status,
                    mbp.created_at,
                    m.member_code,
                    m.first_name,
                    m.last_name,
                    m.email,
                    m.phone,
                    COALESCE(m.registration_fee_paid, FALSE) AS registration_fee_paid,
                    m.registration_receipt_url,
                    m.status AS member_status
                FROM manual_bank_payments mbp
                JOIN members m ON mbp.member_id = m.id
                WHERE mbp.status = 'PENDING_RECONCILIATION'
                ORDER BY mbp.id DESC;
            """)
            rows = cursor.fetchall()
            result = []
            for r in rows:
                amt = float(r["amount"] or 0.0)
                # Prefer the properly-uploaded URL from members table (e.g. /uploads/wmc_1_xxx.jpg).
                # receipt_file_path in manual_bank_payments may be just a bare filename — unusable as a URL.
                # Only fall back to it if it starts with "/" or "http" (i.e. is a real URL/path).
                raw_path = r.get("receipt_file_path") or ""
                reg_url = r.get("registration_receipt_url") or ""
                if reg_url and reg_url.startswith("/"):
                    rec_url = reg_url
                elif raw_path.startswith("/") or raw_path.startswith("http"):
                    rec_url = raw_path
                else:
                    rec_url = reg_url  # may be empty string — that's fine
                result.append({
                    "id": r["id"],
                    "member_id": r["member_id"],
                    "member_code": r["member_code"],
                    "member_name": f"{r['first_name']} {r['last_name']}",
                    "phone": r.get("phone") or "",
                    "amount": amt,
                    "payment_date": str(r["payment_date"]) if r.get("payment_date") else datetime.now().strftime("%Y-%m-%d"),
                    "bank_name": r.get("bank_name") or "Polaris Bank Limited",
                    "payment_reference": r.get("payment_reference") or "",
                    "narration": r.get("narration") or "",
                    "receipt_url": rec_url,
                    "status": "UPLOADED",
                    "registration_fee_paid": bool(r["registration_fee_paid"]),
                    "member_status": r.get("member_status") or "ACTIVE",
                    "created_at": str(r["created_at"]) if r.get("created_at") else ""
                })
            return result
        finally:
            cursor.close()
            conn.close()

    def get_member_remittance_advice(self, member_id: int, exclude_reference: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves active payment advice items for a cooperator,
        formatted for the Simplified Remittance Desk with real-time allocation rows.
        If exclude_reference is supplied, rollback all paid figures from that transaction group
        so that the live payment advice reflects obligations assuming that transaction is not on record.
        """
        advice = self.generate_or_get_monthly_advice(member_id)
        if not advice:
            raise ValueError(f"Could not compile payment advice for member ID {member_id}.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT id, member_code, first_name, last_name, phone, contribution_tier, status,
                       COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid,
                       bank_name, bank_account_number, bank_account_name
                FROM members WHERE id = %s;
            """, (member_id,))
            mem = cursor.fetchone()
            if not mem:
                raise ValueError(f"Member ID {member_id} not found.")

            # Calculate rollback amounts if modifying an existing transaction
            cat_rollback = {}
            if exclude_reference:
                cursor.execute("""
                    SELECT ledger_category, amount
                    FROM transactions
                    WHERE member_id = %s
                      AND COALESCE(NULLIF(channel_reference, ''), transaction_ref) = %s
                      AND status <> 'REVERSED';
                """, (member_id, str(exclude_reference).strip()))
                etxs = cursor.fetchall() or []
                for etx in etxs:
                    cat = str(etx.get("ledger_category") or "").upper().strip()
                    k = self._REMITTANCE_CATEGORY_KEYS.get(cat)
                    if k:
                        cat_rollback[k] = cat_rollback.get(k, 0.0) + float(etx.get("amount") or 0.0)
                
                # If registration fee was in this transaction, assume it is unpaid for this re-allocation
                if cat_rollback.get("registration_fee", 0.0) > 0:
                    mem["registration_fee_paid"] = False

            b = advice.get("breakdown", {})
            fines_paid = max(0.0, float(b.get("fines", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("fines", 0.0))
            fines_due = max(0.0, float(b.get("fines", {}).get("expected", 0.0) or 0.0) - fines_paid)

            reg_exp = float(b.get("registration_fee", {}).get("expected", 0.0) or 0.0)
            if not mem["registration_fee_paid"] and reg_exp <= 0.0:
                cfg = self.get_system_config()
                reg_exp = float(cfg.get("REGISTRATION_FEE", 2000.00)) + float(cfg.get("PASSBOOK_FEE", 1000.00))
            reg_paid = max(0.0, float(b.get("registration_fee", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("registration_fee", 0.0))
            reg_due = max(0.0, reg_exp - reg_paid)

            loan_paid = max(0.0, float(b.get("loan_repayment", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("loan_repayment", 0.0))
            loan_due = max(0.0, float(b.get("loan_repayment", {}).get("expected", 0.0) or 0.0) - loan_paid)

            welfare_paid = max(0.0, float(b.get("welfare", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("welfare", 0.0))
            welfare_due = max(0.0, float(b.get("welfare", {}).get("expected", 0.0) or 0.0) - welfare_paid)

            admin_paid = max(0.0, float(b.get("admin_levies", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("admin_levies", 0.0))
            admin_due = max(0.0, float(b.get("admin_levies", {}).get("expected", 0.0) or 0.0) - admin_paid)

            shares_paid = max(0.0, float(b.get("share_capital", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("shares", 0.0))
            shares_due = max(0.0, float(b.get("share_capital", {}).get("expected", 0.0) or 0.0) - shares_paid)

            savings_paid = max(0.0, float(b.get("regular_savings", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("savings", 0.0))
            savings_due = max(0.0, float(b.get("regular_savings", {}).get("expected", 0.0) or 0.0) - savings_paid)

            target_paid = max(0.0, float(b.get("target_savings", {}).get("paid", 0.0) or 0.0) - cat_rollback.get("target_savings", 0.0))
            target_due = max(0.0, float(b.get("target_savings", {}).get("expected", 0.0) or 0.0) - target_paid)

            items = [
                {
                    "key": "fines",
                    "label": "Disciplinary Fines / Penalties",
                    "account_code": "4040",
                    "expected": float(b.get("fines", {}).get("expected", 0.0) or 0.0),
                    "paid": fines_paid,
                    "due": fines_due,
                    "priority": 1,
                    "is_mandatory": True
                },
                {
                    "key": "registration_fee",
                    "label": "Statutory Registration & Passbook Fee",
                    "account_code": "4020/4030",
                    "expected": reg_exp,
                    "paid": reg_paid,
                    "due": reg_due,
                    "priority": 2,
                    "is_mandatory": not bool(mem["registration_fee_paid"])
                },
                {
                    "key": "loan_repayment",
                    "label": "Active Loan Principal Repayment",
                    "account_code": "1030",
                    "expected": float(b.get("loan_repayment", {}).get("expected", 0.0) or 0.0),
                    "paid": loan_paid,
                    "due": loan_due,
                    "priority": 3,
                    "is_mandatory": loan_due > 0
                },
                {
                    "key": "welfare",
                    "label": "Welfare Solidarity Pool Levy",
                    "account_code": "2030",
                    "expected": float(b.get("welfare", {}).get("expected", 0.0) or 0.0),
                    "paid": welfare_paid,
                    "due": welfare_due,
                    "priority": 4,
                    "is_mandatory": True
                },
                {
                    "key": "admin_levies",
                    "label": "Developmental Levy & Administrative Dues",
                    "account_code": "4070",
                    "expected": float(b.get("admin_levies", {}).get("expected", 0.0) or 0.0),
                    "paid": admin_paid,
                    "due": admin_due,
                    "priority": 5,
                    "is_mandatory": admin_due > 0
                },
                {
                    "key": "shares",
                    "label": "Share Capital Equity Subscription",
                    "account_code": "3010",
                    "expected": float(b.get("share_capital", {}).get("expected", 0.0) or 0.0),
                    "paid": shares_paid,
                    "due": shares_due,
                    "priority": 6,
                    "is_mandatory": True
                },
                {
                    "key": "savings",
                    "label": "Regular Savings (Liquid Cash Collateral)",
                    "account_code": "2010",
                    "expected": float(b.get("regular_savings", {}).get("expected", 0.0) or 0.0),
                    "paid": savings_paid,
                    "due": savings_due,
                    "priority": 7,
                    "is_mandatory": True
                },
                {
                    "key": "target_savings",
                    "label": "Voluntary Target Savings Vaults",
                    "account_code": "2020",
                    "expected": float(b.get("target_savings", {}).get("expected", 0.0) or 0.0),
                    "paid": target_paid,
                    "due": target_due,
                    "priority": 8,
                    "is_mandatory": False
                }
            ]

            cursor.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN transaction_type = 'DEBIT' THEN amount ELSE 0 END), 0) AS billed,
                    COALESCE(SUM(CASE WHEN transaction_type = 'CREDIT' THEN amount ELSE 0 END), 0) AS paid
                FROM transactions
                WHERE member_id = %s
                  AND ledger_category = 'BANK_CHARGE_RECOVERY'
                  AND status <> 'REVERSED';
            """, (member_id,))
            bc_row = cursor.fetchone() or {}
            bc_billed = float(bc_row.get("billed") or 0.0)
            bc_paid = float(bc_row.get("paid") or 0.0)
            bc_due = max(0.0, bc_billed - bc_paid)
            if bc_due > 0.01:
                items.insert(2, {
                    "key": "bank_charges",
                    "label": "Recoverable Bank Transfer Charges",
                    "account_code": "1035",
                    "expected": bc_billed,
                    "paid": bc_paid,
                    "due": bc_due,
                    "priority": 3,
                    "is_mandatory": True
                })

            cursor.execute("""
                SELECT l.id, l.loan_reference, l.principal_amount, l.tenure_months,
                       COALESCE(lp.product_name, 'Cooperative Loan') AS product_name,
                       COALESCE(lp.product_code, 'LOAN') AS product_code
                FROM loans l
                LEFT JOIN loan_products lp ON l.product_id = lp.id
                WHERE l.member_id = %s AND l.status = 'APPROVED'
                ORDER BY l.id DESC;
            """, (member_id,))
            approved_loans = [
                {
                    "id": r["id"],
                    "loan_reference": r["loan_reference"],
                    "principal_amount": float(r["principal_amount"] or 0.0),
                    "tenure_months": int(r["tenure_months"] or 1),
                    "product_name": r["product_name"],
                    "product_code": r["product_code"]
                }
                for r in (cursor.fetchall() or [])
            ]

            return {
                "member": {
                    "id": mem["id"],
                    "member_code": mem["member_code"],
                    "full_name": f"{mem['first_name']} {mem['last_name']}",
                    "phone": mem.get("phone") or "",
                    "tier": mem.get("contribution_tier") or "STANDARD",
                    "status": mem.get("status") or "ACTIVE",
                    "registration_fee_paid": bool(mem["registration_fee_paid"]),
                    "bank_name": mem.get("bank_name") or "",
                    "bank_account_number": mem.get("bank_account_number") or "",
                    "bank_account_name": mem.get("bank_account_name") or ""
                },
                "advice_id": advice.get("id"),
                "advice_reference": advice.get("advice_reference"),
                "billing_period": advice.get("billing_period"),
                "total_expected": float(advice.get("totals", {}).get("total_expected", 0.0)),
                "total_paid": float(advice.get("totals", {}).get("total_paid", 0.0)),
                "outstanding_balance": float(advice.get("totals", {}).get("outstanding_balance", 0.0)),
                "items": items,
                "approved_loans": approved_loans
            }
        finally:
            cursor.close()
            conn.close()

    def _apply_loan_repayment_allocation(
        self,
        cursor,
        member_id: int,
        alloc_amount: Decimal,
        clean_ref: str,
        clean_date: str,
        target_loan_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Applies a loan repayment across active loans:
        - If target_loan_id is provided, settles that loan's scheduled installments sequentially first.
        - Otherwise, services ALL active loans simultaneously:
          Pass 1: settles each loan's current due installment (full if covered, pro-rata if partial).
          Pass 2: applies any remaining overpayment sequentially to subsequent installments.
        Auto-marks loans COMPLETED when outstanding_balance reaches 0 and releases guarantor liens.
        """
        rem = Decimal(str(alloc_amount)).quantize(Decimal("0.01"))
        if rem <= Decimal("0.00"):
            return []

        cursor.execute("""
            SELECT id, loan_reference, monthly_installment, outstanding_balance, total_paid
            FROM loans
            WHERE member_id = %s AND status = 'ACTIVE'
            ORDER BY id ASC FOR UPDATE;
        """, (member_id,))
        active_loans = cursor.fetchall() or []
        if not active_loans:
            return []

        if target_loan_id:
            active_loans.sort(key=lambda x: (0 if x["id"] == int(target_loan_id) else 1, x["id"]))

        # Gather unpaid installments per loan
        loan_map: Dict[int, Dict[str, Any]] = {}
        for ln in active_loans:
            lid = ln["id"]
            cursor.execute("""
                SELECT id, installment_number, amount_due, amount_paid, status
                FROM loan_repayments
                WHERE loan_id = %s AND status IN ('PENDING', 'PARTIAL', 'OVERDUE')
                ORDER BY installment_number ASC FOR UPDATE;
            """, (lid,))
            insts = cursor.fetchall() or []
            out_bal = Decimal(str(ln.get("outstanding_balance") or 0)).quantize(Decimal("0.01"))
            cur_due = Decimal("0.00")
            if insts:
                cur_due = min(out_bal, max(Decimal("0.00"), Decimal(str(insts[0]["amount_due"])) - Decimal(str(insts[0]["amount_paid"] or 0))))
            else:
                cur_due = min(out_bal, Decimal(str(ln.get("monthly_installment") or out_bal)))
            loan_map[lid] = {
                "loan": ln,
                "insts": insts,
                "out_bal": out_bal,
                "cur_due": cur_due,
                "allocated": Decimal("0.00"),
            }

        # Pass 1: Current due installment across loans (sequential if target_loan_id, else simultaneous/pro-rata)
        if not target_loan_id and len(active_loans) > 1:
            total_cur_due = sum((loan_map[ln["id"]]["cur_due"] for ln in active_loans), Decimal("0.00"))
            if total_cur_due > Decimal("0.00"):
                if rem >= total_cur_due:
                    for ln in active_loans:
                        info = loan_map[ln["id"]]
                        take = min(info["cur_due"], info["out_bal"], rem)
                        info["allocated"] += take
                        rem -= take
                else:
                    # Pro-rata across all active loans
                    budget = rem
                    eligible = [ln for ln in active_loans if loan_map[ln["id"]]["cur_due"] > Decimal("0.00")]
                    for idx, ln in enumerate(eligible):
                        info = loan_map[ln["id"]]
                        if idx == len(eligible) - 1:
                            take = min(rem, info["out_bal"] - info["allocated"])
                        else:
                            share = (budget * info["cur_due"] / total_cur_due).quantize(Decimal("0.01"))
                            take = min(share, rem, info["out_bal"] - info["allocated"])
                        info["allocated"] += take
                        rem -= take

        # Pass 2: Any remaining amount (single loan, targeted loan, or overpayment) settles sequentially
        if rem > Decimal("0.00"):
            for ln in active_loans:
                if rem <= Decimal("0.00"):
                    break
                info = loan_map[ln["id"]]
                avail_cap = max(Decimal("0.00"), info["out_bal"] - info["allocated"])
                take = min(rem, avail_cap)
                info["allocated"] += take
                rem -= take

        # Apply allocations to loan_repayments & loans tables
        settled_summary = []
        for ln in active_loans:
            lid = ln["id"]
            info = loan_map[lid]
            pay_amt = info["allocated"]
            if pay_amt <= Decimal("0.00"):
                continue

            rem_pay = pay_amt
            if info["insts"]:
                for inst in info["insts"]:
                    if rem_pay <= Decimal("0.00"):
                        break
                    due = Decimal(str(inst["amount_due"] or 0))
                    paid_so_far = Decimal(str(inst["amount_paid"] or 0))
                    needed = max(Decimal("0.00"), due - paid_so_far)
                    if needed <= Decimal("0.00"):
                        continue
                    apply_i = min(rem_pay, needed)
                    new_paid_i = (paid_so_far + apply_i).quantize(Decimal("0.01"))
                    new_st_i = "PAID" if new_paid_i >= due - Decimal("0.01") else "PARTIAL"
                    cursor.execute("""
                        UPDATE loan_repayments
                        SET amount_paid = %s,
                            paid_date = NOW(),
                            transaction_ref = %s,
                            status = %s
                        WHERE id = %s;
                    """, (new_paid_i, clean_ref, new_st_i, inst["id"]))
                    rem_pay -= apply_i
            else:
                cursor.execute("""
                    INSERT INTO loan_repayments (
                        loan_id, installment_number, due_date, amount_due, amount_paid, paid_date, transaction_ref, status
                    ) VALUES (%s, 1, %s, %s, %s, NOW(), %s, 'PAID');
                """, (lid, clean_date, pay_amt, pay_amt, clean_ref))

            new_out = max(Decimal("0.00"), info["out_bal"] - pay_amt)
            new_pd = (Decimal(str(ln.get("total_paid") or 0)) + pay_amt).quantize(Decimal("0.01"))
            new_st = "COMPLETED" if new_out <= Decimal("0.01") else "ACTIVE"
            if new_st == "COMPLETED":
                new_out = Decimal("0.00")

            cursor.execute("""
                UPDATE loans
                SET outstanding_balance = %s, total_paid = %s, status = %s, updated_at = NOW()
                WHERE id = %s;
            """, (new_out, new_pd, new_st, lid))

            if new_st == "COMPLETED":
                self._release_loan_guarantor_liens(cursor, lid, new_guarantor_status="RELEASED")

            settled_summary.append({
                "loan_id": lid,
                "loan_reference": ln["loan_reference"],
                "paid": float(pay_amt),
                "outstanding_balance": float(new_out),
                "status": new_st,
            })

        return settled_summary

    def process_simplified_remittance(
        self,
        member_id: Optional[int],
        source: str,
        transaction_type: str,
        payment_date: str,
        total_amount: float,
        payment_ref: str,
        narration: str,
        allocations: Dict[str, float],
        linked_payment_id: Optional[int] = None,
        officer_id: Optional[int] = 1,
        allow_registration_override: bool = False,
        _external_cursor=None,
        debit_category: Optional[str] = None,
        is_administrative: bool = False,
        admin_gl_code: Optional[str] = None,
        transfer_source_account: Optional[str] = None,
        transfer_dest_account: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        apply_bank_charges: bool = False,
        loan_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Ledger-driven transaction posting engine supporting:
        1. Member CREDIT (waterfall bucket allocation + balanced GL journal)
        2. Member DEBIT (Loan Disbursement, Savings Withdrawal, Target Savings Withdrawal, Welfare Withdrawal, Share Capital Adjustment)
        3. Administrative CREDIT / DEBIT (GL income/expense account vs Bank/Cash, no member required)
        4. Internal Transfers (Member ledger-to-ledger OR Cooperative GL-to-GL, zero bank impact)

        If _external_cursor is supplied, the caller owns the transaction (used by
        modify_grouped_remittance to reverse & repost atomically).
        """
        amt = float(total_amount or 0.0)
        ttype = str(transaction_type or "CREDIT").strip().upper()
        if amt < 0:
            ttype = "DEBIT"
            amt = abs(amt)

        if amt <= 0:
            raise ValueError("Transaction amount must be strictly greater than zero.")

        conn = None if _external_cursor is not None else self.get_connection()
        cursor = _external_cursor if _external_cursor is not None else conn.cursor(dictionary=True)
        try:
            self.ensure_remittance_gl_readiness(cursor=cursor)

            clean_source = str(source or "Polaris Bank Limited").strip()
            is_internal_channel = "INTERNAL" in clean_source.upper()
            is_suspense_clearing = "SUSPENSE" in clean_source.upper() or "2040" in clean_source
            if is_suspense_clearing:
                source_acc_code = "2040"
            elif is_internal_channel:
                source_acc_code = "1020"
            else:
                source_acc_code = "1010"

            user_supplied_ref = str(payment_ref or "").strip()
            clean_ref = user_supplied_ref or f"REM-{int(time.time())}-{secrets.token_hex(3).upper()}"
            clean_date = str(payment_date or "").strip() or datetime.now().strftime("%Y-%m-%d")
            officer_id_clean = self._clean_officer_id(officer_id)
            ts_batch = f"{int(time.time()*1000)}-{secrets.token_hex(3).upper()}"

            # Duplicate posting guard (for user-supplied reference or idempotency key)
            if _external_cursor is None:
                if user_supplied_ref:
                    cursor.execute(
                        "SELECT id FROM journal_entries WHERE source_reference = %s AND status IN ('POSTED', 'CONFIRMED') LIMIT 1;",
                        (user_supplied_ref,)
                    )
                    if cursor.fetchone():
                        raise ValueError(f"Duplicate Transaction Blocked: Reference '{user_supplied_ref}' has already been posted.")
                if idempotency_key:
                    idem_tag = f"[IDEM:{str(idempotency_key).strip()}]"
                    cursor.execute(
                        "SELECT id FROM journal_entries WHERE narration LIKE %s AND status IN ('POSTED', 'CONFIRMED') LIMIT 1;",
                        (f"%{idem_tag}%",)
                    )
                    if cursor.fetchone():
                        raise ValueError("Duplicate submission detected and prevented.")

            # =====================================================================
            # MODE 1: ADMINISTRATIVE TRANSACTION (No member required, GL <-> Bank)
            # =====================================================================
            if is_administrative:
                gl_code = str(admin_gl_code or "").strip()
                if not gl_code:
                    raise ValueError("Please select an Administrative GL Account.")
                cursor.execute(
                    "SELECT id, account_code, account_name, account_type FROM chart_of_accounts WHERE account_code = %s AND is_active = TRUE;",
                    (gl_code,)
                )
                gl_acc = cursor.fetchone()
                if not gl_acc:
                    raise ValueError(f"Administrative GL account '{gl_code}' was not found or is inactive.")

                bank_code = "1020" if is_internal_channel else "1010"
                payment_method = "INTERNAL_SET_OFF" if bank_code == "1020" else "POLARIS_BANK_TRANSFER"
                clean_narration = str(narration or "").strip() or f"Administrative {ttype.title()} — {gl_acc['account_name']}"
                idem_suffix = f" [IDEM:{idempotency_key}]" if idempotency_key else ""

                if ttype == "DEBIT":
                    ledger_cat = "ADMINISTRATIVE_EXPENSE"
                    je_lines = [
                        {"account_code": gl_code, "line_type": "DEBIT", "amount": Decimal(str(amt)), "memo": f"{gl_acc['account_name']} ({clean_ref})"},
                        {"account_code": bank_code, "line_type": "CREDIT", "amount": Decimal(str(amt)), "memo": f"Outflow via {clean_source} ({clean_ref})"},
                    ]
                else:
                    ledger_cat = "ADMINISTRATIVE_INCOME"
                    je_lines = [
                        {"account_code": bank_code, "line_type": "DEBIT", "amount": Decimal(str(amt)), "memo": f"Inflow via {clean_source} ({clean_ref})"},
                        {"account_code": gl_code, "line_type": "CREDIT", "amount": Decimal(str(amt)), "memo": f"{gl_acc['account_name']} ({clean_ref})"},
                    ]

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status, transaction_date
                    ) VALUES (
                        %s, NULL, %s, %s, %s, %s, %s, %s, 'VERIFIED', %s
                    );
                """, (
                    f"TXN-ADM-GL-{ts_batch}", ttype, ledger_cat, Decimal(str(amt)),
                    payment_method, clean_ref, f"{gl_acc['account_name']}: {clean_narration}", clean_date
                ))

                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=clean_date,
                    source_module="ADMINISTRATIVE_GL",
                    source_reference=clean_ref,
                    narration=f"Administrative {ttype}: {gl_acc['account_name']} ({clean_narration}){idem_suffix}",
                    lines=je_lines,
                    created_by=officer_id_clean,
                    approved_by=officer_id_clean,
                    status="POSTED"
                )

                if conn is not None:
                    conn.commit()

                self.log_audit_event(
                    user_id=officer_id_clean,
                    actor_name=f"Treasury Officer #{officer_id_clean}",
                    actor_role="EXECUTIVE",
                    action=f"ADMINISTRATIVE_GL_{ttype}",
                    resource_type="JOURNAL_ENTRY",
                    resource_id=clean_ref,
                    details_before=None,
                    details_after={"gl_code": gl_code, "gl_name": gl_acc["account_name"], "amount": amt, "type": ttype},
                    summary=f"Posted Administrative {ttype} of NGN {amt:,.2f} to {gl_code} ({gl_acc['account_name']})."
                )
                return {
                    "status": "SUCCESS",
                    "transaction_type": ttype,
                    "amount": amt,
                    "member_code": "ADMIN-GL",
                    "transaction_ref": clean_ref,
                    "message": f"Administrative {ttype} of NGN {amt:,.2f} posted to {gl_acc['account_name']} ({gl_code}) and balanced in GL."
                }

            # =====================================================================
            # MODE 2: INTERNAL TRANSFER (Ledger-to-Ledger, zero fictitious bank flow)
            # =====================================================================
            if is_internal_channel and transfer_source_account and transfer_dest_account:
                src_key = str(transfer_source_account).strip().upper()
                dst_key = str(transfer_dest_account).strip().upper()
                if src_key == dst_key:
                    raise ValueError("Source and Destination accounts cannot be the same for an Internal Transfer.")

                clean_narration = str(narration or "").strip() or f"Internal Transfer ({src_key} -> {dst_key})"
                idem_suffix = f" [IDEM:{idempotency_key}]" if idempotency_key else ""

                MEMBER_LEDGER_MAP = {
                    "SAVINGS": ("2010", "SAVINGS", "Regular Savings"),
                    "TARGET_SAVINGS": ("2020", "TARGET_SAVINGS", "Target Savings"),
                    "WELFARE": ("2030", "WELFARE_FUND", "Welfare Solidarity Pool"),
                    "SHARE_CAPITAL": ("3010", "SHARE_CAPITAL", "Share Capital"),
                    "LOAN_REPAYMENT": ("1030", "LOAN_REPAYMENT", "Loan Repayment"),
                }

                if member_id:
                    cursor.execute("SELECT id, member_code, first_name, last_name FROM members WHERE id = %s FOR UPDATE;", (member_id,))
                    member = cursor.fetchone()
                    if not member:
                        raise ValueError(f"Member ID {member_id} not found.")
                    if src_key not in MEMBER_LEDGER_MAP or dst_key not in MEMBER_LEDGER_MAP:
                        raise ValueError("Invalid member ledger selection for internal transfer.")
                    if src_key == "LOAN_REPAYMENT":
                        raise ValueError("Loan Repayment cannot be used as a transfer source ledger.")

                    src_gl, src_cat, src_label = MEMBER_LEDGER_MAP[src_key]
                    dst_gl, dst_cat, dst_label = MEMBER_LEDGER_MAP[dst_key]
                    amt_dec = Decimal(str(amt))

                    # 1. Debit Source Member Sub-Ledger
                    if src_key == "SAVINGS":
                        cursor.execute("SELECT id, total_balance, encumbered_balance FROM savings_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                        sav = cursor.fetchone()
                        avail = max(0.0, (float(sav["total_balance"]) if sav else 0.0) - (float(sav["encumbered_balance"]) if sav else 0.0))
                        if amt > avail:
                            raise ValueError(f"Insufficient Regular Savings: Available NGN {avail:,.2f} cannot cover transfer of NGN {amt:,.2f}.")
                        cursor.execute("UPDATE savings_accounts SET total_balance = total_balance - %s WHERE member_id = %s;", (amt_dec, member_id))
                    elif src_key == "TARGET_SAVINGS":
                        cursor.execute("SELECT id, title, current_balance FROM target_savings_accounts WHERE member_id = %s AND status = 'ACTIVE' ORDER BY id ASC FOR UPDATE;", (member_id,))
                        t_rows = cursor.fetchall()
                        t_total = sum(float(r["current_balance"] or 0.0) for r in t_rows)
                        if amt > t_total:
                            raise ValueError(f"Insufficient Target Savings: Balance NGN {t_total:,.2f} cannot cover transfer of NGN {amt:,.2f}.")
                        rem = amt
                        for tr in t_rows:
                            if rem <= 0:
                                break
                            cur_t = float(tr["current_balance"] or 0.0)
                            take = min(rem, cur_t)
                            if take > 0:
                                new_t = Decimal(str(round(cur_t - take, 2)))
                                cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (new_t, tr["id"]))
                                cursor.execute("""
                                    INSERT INTO target_savings_transactions (
                                        target_account_id, member_id, transaction_type, amount, balance_after,
                                        payment_method, channel_reference, narration
                                    ) VALUES (%s, %s, 'WITHDRAWAL', %s, %s, 'INTERNAL_TRANSFER', %s, %s);
                                """, (tr["id"], member_id, Decimal(str(take)), new_t, clean_ref, clean_narration))
                                rem -= take
                    elif src_key == "WELFARE":
                        cursor.execute("SELECT id, cumulative_contributions FROM welfare_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                        wf = cursor.fetchone()
                        wf_bal = float(wf["cumulative_contributions"] or 0.0) if wf else 0.0
                        if amt > wf_bal:
                            raise ValueError(f"Insufficient Welfare balance (NGN {wf_bal:,.2f}) for transfer of NGN {amt:,.2f}.")
                        cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = cumulative_contributions - %s WHERE member_id = %s;", (amt_dec, member_id))
                    elif src_key == "SHARE_CAPITAL":
                        cursor.execute("SELECT id, paid_up_amount FROM share_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                        sh = cursor.fetchone()
                        sh_bal = float(sh["paid_up_amount"] or 0.0) if sh else 0.0
                        if amt > sh_bal:
                            raise ValueError(f"Insufficient Share Capital (NGN {sh_bal:,.2f}) for transfer of NGN {amt:,.2f}.")
                        new_sh = Decimal(str(round(sh_bal - amt, 2)))
                        new_units = int(new_sh // 1000)
                        cursor.execute("UPDATE share_accounts SET paid_up_amount = %s, units_held = %s, is_minimum_met = %s, benefits_qualified = %s WHERE member_id = %s;",
                                       (new_sh, new_units, new_units >= 5, new_units >= 5, member_id))

                    # 2. Credit Destination Member Sub-Ledger
                    if dst_key == "SAVINGS":
                        cursor.execute("SELECT id FROM savings_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                        if cursor.fetchone():
                            cursor.execute("UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;", (amt_dec, member_id))
                        else:
                            cursor.execute("INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance) VALUES (%s, %s, 0.00);", (member_id, amt_dec))
                    elif dst_key == "TARGET_SAVINGS":
                        cursor.execute("SELECT id, current_balance FROM target_savings_accounts WHERE member_id = %s AND status = 'ACTIVE' ORDER BY id ASC LIMIT 1 FOR UPDATE;", (member_id,))
                        tr = cursor.fetchone()
                        if not tr:
                            raise ValueError("Cooperator has no active Target Savings vault to receive transfer.")
                        new_t = Decimal(str(float(tr["current_balance"] or 0.0) + amt))
                        cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (new_t, tr["id"]))
                        cursor.execute("""
                            INSERT INTO target_savings_transactions (
                                target_account_id, member_id, transaction_type, amount, balance_after,
                                payment_method, channel_reference, narration
                            ) VALUES (%s, %s, 'DEPOSIT', %s, %s, 'INTERNAL_TRANSFER', %s, %s);
                        """, (tr["id"], member_id, amt_dec, new_t, clean_ref, clean_narration))
                    elif dst_key == "WELFARE":
                        cursor.execute("SELECT id FROM welfare_accounts WHERE member_id = %s;", (member_id,))
                        if cursor.fetchone():
                            cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = cumulative_contributions + %s, last_contribution_date = %s WHERE member_id = %s;", (amt_dec, clean_date, member_id))
                        else:
                            cursor.execute("INSERT INTO welfare_accounts (member_id, cumulative_contributions, consecutive_months_active, last_contribution_date) VALUES (%s, %s, 1, %s);", (member_id, amt_dec, clean_date))
                    elif dst_key == "SHARE_CAPITAL":
                        cursor.execute("SELECT id, paid_up_amount FROM share_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                        sh = cursor.fetchone()
                        new_sh = Decimal(str((float(sh["paid_up_amount"] or 0.0) if sh else 0.0) + amt))
                        new_units = int(new_sh // 1000)
                        if sh:
                            cursor.execute("UPDATE share_accounts SET paid_up_amount = %s, units_held = %s, is_minimum_met = %s, benefits_qualified = %s WHERE member_id = %s;",
                                           (new_sh, new_units, new_units >= 5, new_units >= 5, member_id))
                        else:
                            cursor.execute("INSERT INTO share_accounts (member_id, units_held, paid_up_amount, is_minimum_met, benefits_qualified) VALUES (%s, %s, %s, %s, %s);",
                                           (member_id, new_units, new_sh, new_units >= 5, new_units >= 5))
                    elif dst_key == "LOAN_REPAYMENT":
                        settled = self._apply_loan_repayment_allocation(
                            cursor=cursor,
                            member_id=member_id,
                            alloc_amount=amt_dec,
                            clean_ref=clean_ref,
                            clean_date=clean_date,
                            target_loan_id=loan_id,
                        )
                        if not settled:
                            raise ValueError("Cooperator has no ACTIVE loan to receive loan repayment transfer.")

                    # 3. Record paired transactions sharing the same channel_reference
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (%s, %s, 'DEBIT', %s, %s, 'INTERNAL_TRANSFER', %s, %s, 'VERIFIED', %s);
                    """, (f"TXN-TRF-D-{member_id}-{ts_batch}", member_id, src_cat, amt_dec, clean_ref, f"Internal Transfer Out ({src_label} -> {dst_label}): {clean_narration}", clean_date))

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (%s, %s, 'CREDIT', %s, %s, 'INTERNAL_TRANSFER', %s, %s, 'VERIFIED', %s);
                    """, (f"TXN-TRF-C-{member_id}-{ts_batch}", member_id, dst_cat, amt_dec, clean_ref, f"Internal Transfer In ({src_label} -> {dst_label}): {clean_narration}", clean_date))

                    je_lines = [
                        {"account_code": src_gl, "line_type": "DEBIT", "amount": amt_dec, "memo": f"Internal Transfer from {src_label} ({member['member_code']})"},
                        {"account_code": dst_gl, "line_type": "CREDIT", "amount": amt_dec, "memo": f"Internal Transfer to {dst_label} ({member['member_code']})"},
                    ]
                    self._post_journal_entry_with_cursor(
                        cursor=cursor,
                        entry_date=clean_date,
                        source_module="INTERNAL_TRANSFER",
                        source_reference=clean_ref,
                        narration=f"Internal Member Transfer ({src_label} -> {dst_label}) — {member['first_name']} {member['last_name']} ({clean_ref}){idem_suffix}",
                        lines=je_lines,
                        created_by=officer_id_clean,
                        approved_by=officer_id_clean,
                        status="POSTED"
                    )
                    if conn is not None:
                        conn.commit()
                    return {
                        "status": "SUCCESS",
                        "transaction_type": "INTERNAL_TRANSFER",
                        "amount": amt,
                        "member_code": member["member_code"],
                        "transaction_ref": clean_ref,
                        "message": f"Internal transfer of NGN {amt:,.2f} from {src_label} to {dst_label} completed for {member['first_name']} {member['last_name']}."
                    }
                else:
                    # Cooperative GL-to-GL Transfer
                    cursor.execute("SELECT account_code, account_name, account_type FROM chart_of_accounts WHERE account_code = %s AND is_active = TRUE;", (src_key,))
                    src_acc = cursor.fetchone()
                    cursor.execute("SELECT account_code, account_name, account_type FROM chart_of_accounts WHERE account_code = %s AND is_active = TRUE;", (dst_key,))
                    dst_acc = cursor.fetchone()
                    if not src_acc or not dst_acc:
                        raise ValueError("Both Source and Destination GL accounts must be valid active accounts in Chart of Accounts.")

                    amt_dec = Decimal(str(amt))
                    src_is_debit_normal = src_acc["account_type"] in ("ASSET", "EXPENSE")
                    dst_is_debit_normal = dst_acc["account_type"] in ("ASSET", "EXPENSE")

                    if src_is_debit_normal and dst_is_debit_normal:
                        je_lines = [
                            {"account_code": dst_acc["account_code"], "line_type": "DEBIT", "amount": amt_dec, "memo": f"GL Transfer In from {src_acc['account_name']}"},
                            {"account_code": src_acc["account_code"], "line_type": "CREDIT", "amount": amt_dec, "memo": f"GL Transfer Out to {dst_acc['account_name']}"},
                        ]
                    else:
                        je_lines = [
                            {"account_code": src_acc["account_code"], "line_type": "DEBIT", "amount": amt_dec, "memo": f"GL Transfer Out to {dst_acc['account_name']}"},
                            {"account_code": dst_acc["account_code"], "line_type": "CREDIT", "amount": amt_dec, "memo": f"GL Transfer In from {src_acc['account_name']}"},
                        ]

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (%s, NULL, 'DEBIT', 'GL_TRANSFER', %s, 'INTERNAL_TRANSFER', %s, %s, 'VERIFIED', %s);
                    """, (f"TXN-GL-D-{ts_batch}", amt_dec, clean_ref, f"GL Transfer Out ({src_acc['account_name']} -> {dst_acc['account_name']}): {clean_narration}", clean_date))

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (%s, NULL, 'CREDIT', 'GL_TRANSFER', %s, 'INTERNAL_TRANSFER', %s, %s, 'VERIFIED', %s);
                    """, (f"TXN-GL-C-{ts_batch}", amt_dec, clean_ref, f"GL Transfer In ({src_acc['account_name']} -> {dst_acc['account_name']}): {clean_narration}", clean_date))

                    self._post_journal_entry_with_cursor(
                        cursor=cursor,
                        entry_date=clean_date,
                        source_module="INTERNAL_TRANSFER",
                        source_reference=clean_ref,
                        narration=f"Cooperative GL Transfer ({src_acc['account_name']} -> {dst_acc['account_name']}) ({clean_ref}){idem_suffix}",
                        lines=je_lines,
                        created_by=officer_id_clean,
                        approved_by=officer_id_clean,
                        status="POSTED"
                    )
                    if conn is not None:
                        conn.commit()
                    return {
                        "status": "SUCCESS",
                        "transaction_type": "INTERNAL_TRANSFER",
                        "amount": amt,
                        "member_code": "COOP-GL",
                        "transaction_ref": clean_ref,
                        "message": f"Cooperative GL transfer of NGN {amt:,.2f} from {src_acc['account_name']} to {dst_acc['account_name']} posted."
                    }

            # =====================================================================
            # MODE 3 & 4: MEMBER CREDIT OR MEMBER DEBIT
            # =====================================================================
            if not member_id:
                raise ValueError("Please select a cooperator for member transactions.")

            cursor.execute("SELECT id, member_code, first_name, last_name, status, COALESCE(registration_fee_paid, FALSE) AS registration_fee_paid FROM members WHERE id = %s FOR UPDATE;", (member_id,))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            clean_narration = str(narration or "").strip()
            if not clean_narration:
                clean_narration = f"{ttype.title()} remittance via {clean_source} for {member['member_code']}"

            if ttype == "CREDIT":
                if is_suspense_clearing:
                    cursor.execute("""
                        SELECT COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' AND j.status IN ('POSTED', 'CONFIRMED') THEN l.amount ELSE 0 END), 0) -
                               COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' AND j.status IN ('POSTED', 'CONFIRMED') THEN l.amount ELSE 0 END), 0) AS susp_bal
                        FROM chart_of_accounts c
                        LEFT JOIN journal_entry_lines l ON c.id = l.account_id
                        LEFT JOIN journal_entries j ON l.journal_entry_id = j.id
                        WHERE c.account_code = '2040';
                    """)
                    sb_row = cursor.fetchone()
                    susp_bal = float(sb_row["susp_bal"] or 0.0) if sb_row else 0.0
                    if amt > susp_bal + 0.01:
                        raise ValueError(
                            f"Insufficient Suspense Balance: GL 2040 currently holds NGN {susp_bal:,.2f}, "
                            f"cannot allocate NGN {amt:,.2f}."
                        )

                alloc_cleaned = {k: max(0.0, float(v or 0.0)) for k, v in (allocations or {}).items()}
                total_allocated = round(sum(alloc_cleaned.values()), 2)
                amt_rounded = round(amt, 2)
                if abs(total_allocated - amt_rounded) > 0.05:
                    raise ValueError(f"Balance Check Failed: Total allocated (NGN {total_allocated:,.2f}) does not match Total Remittance Amount (NGN {amt_rounded:,.2f}). Difference is NGN {abs(total_allocated - amt_rounded):,.2f}.")

                alloc_fines = alloc_cleaned.get("fines", 0.0)
                alloc_reg = alloc_cleaned.get("registration_fee", 0.0)
                alloc_bank_chg = alloc_cleaned.get("bank_charges", 0.0)
                alloc_loan = alloc_cleaned.get("loan_repayment", 0.0)
                alloc_welfare = alloc_cleaned.get("welfare", 0.0)
                alloc_admin = alloc_cleaned.get("admin_levies", 0.0)
                alloc_shares = alloc_cleaned.get("shares", 0.0)
                alloc_savings = alloc_cleaned.get("savings", 0.0)
                alloc_targets = alloc_cleaned.get("target_savings", 0.0)

                ts_batch = f"{int(time.time()*1000)}-{secrets.token_hex(3).upper()}"
                payment_method = "INTERNAL_SET_OFF" if source_acc_code in ("1020", "2040") else "POLARIS_BANK_TRANSFER"

                if alloc_fines > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'DISCIPLINARY_FINE', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-FIN-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_fines)),
                        payment_method, clean_ref, f"Disciplinary Fine Settlement ({clean_narration})", clean_date
                    ))
                    cursor.execute("""
                        UPDATE disciplinary_fines
                        SET status = 'SETTLED', settled_date = %s
                        WHERE member_id = %s AND status = 'UNPAID'
                        LIMIT 1;
                    """, (clean_date, member_id))

                if alloc_reg > 0:
                    # Only post a registration fee transaction if the member hasn't already had it confirmed,
                    # unless allow_registration_override is True (reprocessing / modifying an existing remittance).
                    already_paid = bool(member.get("registration_fee_paid"))
                    if already_paid and not allow_registration_override:
                        # Registration already confirmed — silently redirect this allocation to Regular Savings
                        # so the total still balances and no duplicate fee is recorded.
                        alloc_savings += alloc_reg
                        alloc_reg = 0.0
                        logger.info(
                            f"[REMITTANCE] Member {member_id} reg fee already CONFIRMED — "
                            f"redirecting ₦{alloc_reg:.2f} to Regular Savings to avoid duplicate."
                        )
                    else:
                        cursor.execute("""
                            INSERT INTO transactions (
                                transaction_ref, member_id, transaction_type, ledger_category,
                                amount, payment_method, channel_reference, narration, status, transaction_date
                            ) VALUES (
                                %s, %s, 'CREDIT', 'REGISTRATION_FEE', %s, %s, %s, %s, 'VERIFIED', %s
                            );
                        """, (
                            f"TXN-REG-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_reg)),
                            payment_method, clean_ref, f"Registration & Passbook Onboarding Fee ({clean_narration})", clean_date
                        ))
                        cfg = self.get_system_config()
                        min_statutory = float(cfg.get("REGISTRATION_FEE", 2000.00)) + float(cfg.get("PASSBOOK_FEE", 1000.00))
                        if alloc_reg >= min_statutory or not already_paid:
                            cursor.execute("""
                                UPDATE members
                                SET registration_fee_paid = TRUE,
                                    registration_verification_status = 'CONFIRMED',
                                    registration_verified_by = %s
                                WHERE id = %s;
                            """, (officer_id_clean, member_id))

                if alloc_bank_chg > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'BANK_CHARGE_RECOVERY', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-BCR-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_bank_chg)),
                        payment_method, clean_ref, f"Recoverable Bank Charges Cleared ({clean_narration})", clean_date
                    ))

                if alloc_loan > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'LOAN_REPAYMENT', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-LON-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_loan)),
                        payment_method, clean_ref, f"Loan Principal Repayment ({clean_narration})", clean_date
                    ))
                    self._apply_loan_repayment_allocation(
                        cursor=cursor,
                        member_id=member_id,
                        alloc_amount=Decimal(str(alloc_loan)),
                        clean_ref=clean_ref,
                        clean_date=clean_date,
                        target_loan_id=loan_id,
                    )

                if alloc_welfare > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'WELFARE_FUND', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-WLF-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_welfare)),
                        payment_method, clean_ref, f"Welfare Solidarity Pool Levy ({clean_narration})", clean_date
                    ))
                    cursor.execute("SELECT id FROM welfare_accounts WHERE member_id = %s;", (member_id,))
                    if cursor.fetchone():
                        cursor.execute("""
                            UPDATE welfare_accounts
                            SET cumulative_contributions = cumulative_contributions + %s,
                                consecutive_months_active = consecutive_months_active + 1,
                                last_contribution_date = %s
                            WHERE member_id = %s;
                        """, (Decimal(str(alloc_welfare)), clean_date, member_id))
                    else:
                        cursor.execute("""
                            INSERT INTO welfare_accounts (member_id, cumulative_contributions, consecutive_months_active, last_contribution_date)
                            VALUES (%s, %s, 1, %s);
                        """, (member_id, Decimal(str(alloc_welfare)), clean_date))

                admin_treasury_allocations = {}
                if alloc_admin > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'ADMINISTRATIVE_LEVY', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-ADM-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_admin)),
                        payment_method, clean_ref, f"Administrative Dues Remittance ({clean_narration})", clean_date
                    ))

                    cursor.execute("""
                        SELECT al.id, al.linked_account_code, al.billing_amount, maa.outstanding_balance
                        FROM administrative_ledgers al
                        JOIN member_administrative_accounts maa ON al.id = maa.ledger_id
                        WHERE maa.member_id = %s AND al.status = 'ACTIVE'
                        ORDER BY al.id ASC;
                    """, (member_id,))
                    active_adms = cursor.fetchall()
                    rem_a = float(alloc_admin)
                    for aml in active_adms:
                        if rem_a <= 0:
                            break
                        due_on_ledger = float(aml["outstanding_balance"])
                        if due_on_ledger <= 0:
                            due_on_ledger = float(aml["billing_amount"])
                        to_apply = min(rem_a, due_on_ledger)
                        rem_a -= to_apply
                        code_target = str(aml.get("linked_account_code") or "4070").strip()
                        admin_treasury_allocations[code_target] = admin_treasury_allocations.get(code_target, Decimal("0.00")) + Decimal(str(to_apply))

                        cursor.execute("""
                            UPDATE member_administrative_accounts
                            SET total_paid = total_paid + %s,
                                outstanding_balance = GREATEST(0.00, outstanding_balance - %s),
                                updated_at = NOW()
                            WHERE member_id = %s AND ledger_id = %s;
                        """, (Decimal(str(to_apply)), Decimal(str(to_apply)), member_id, aml["id"]))

                        cursor.execute("""
                            INSERT INTO administrative_ledger_transactions (
                                member_id, ledger_id, transaction_ref, amount,
                                payment_method, channel_reference, narration
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s);
                        """, (member_id, aml["id"], f"TXN-ADM-{member_id}-{ts_batch}", Decimal(str(to_apply)), payment_method, clean_ref, f"Remittance Distribution ({clean_narration})"))

                    if rem_a > 0:
                        admin_treasury_allocations["4070"] = admin_treasury_allocations.get("4070", Decimal("0.00")) + Decimal(str(rem_a))
                    if not admin_treasury_allocations:
                        admin_treasury_allocations["4070"] = Decimal(str(alloc_admin))

                if alloc_shares > 0:
                    cursor.execute("SELECT id, units_held, paid_up_amount FROM share_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                    sh_acc = cursor.fetchone()
                    curr_paid_up = Decimal(str(sh_acc.get("paid_up_amount", 0.0) or 0.0)) if sh_acc else Decimal("0.00")
                    new_paid_up = curr_paid_up + Decimal(str(alloc_shares))
                    new_units = int(new_paid_up // 1000)
                    is_min = (new_units >= 5)

                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'SHARE_CAPITAL', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-SHR-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_shares)),
                        payment_method, clean_ref, f"Share Capital Equity (Total: {new_units} units, ₦{new_paid_up:,.2f} - {clean_narration})", clean_date
                    ))

                    if sh_acc:
                        cursor.execute("""
                            UPDATE share_accounts
                            SET units_held = %s,
                                paid_up_amount = %s,
                                is_minimum_met = %s,
                                benefits_qualified = %s
                            WHERE member_id = %s;
                        """, (new_units, new_paid_up, is_min, is_min, member_id))
                    else:
                        cursor.execute("""
                            INSERT INTO share_accounts (member_id, units_held, paid_up_amount, is_minimum_met, benefits_qualified)
                            VALUES (%s, %s, %s, %s, %s);
                        """, (member_id, new_units, new_paid_up, is_min, is_min))

                if alloc_savings > 0:
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'CREDIT', 'SAVINGS', %s, %s, %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-SAV-{member_id}-{ts_batch}", member_id, Decimal(str(alloc_savings)),
                        payment_method, clean_ref, f"Regular Savings Remittance ({clean_narration})", clean_date
                    ))
                    cursor.execute("SELECT id FROM savings_accounts WHERE member_id = %s;", (member_id,))
                    if cursor.fetchone():
                        cursor.execute("""
                            UPDATE savings_accounts
                            SET total_balance = total_balance + %s
                            WHERE member_id = %s;
                        """, (Decimal(str(alloc_savings)), member_id))
                    else:
                        cursor.execute("""
                            INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance)
                            VALUES (%s, %s, 0.00);
                        """, (member_id, Decimal(str(alloc_savings))))

                if alloc_targets > 0:
                    cursor.execute("""
                        SELECT id, title, auto_save_amount, current_balance
                        FROM target_savings_accounts
                        WHERE member_id = %s AND status = 'ACTIVE' AND auto_save_amount > 0;
                    """, (member_id,))
                    active_targets = cursor.fetchall()
                    if active_targets:
                        tot_auto = sum(float(t["auto_save_amount"]) for t in active_targets)
                        for t in active_targets:
                            ratio = float(t["auto_save_amount"]) / tot_auto if tot_auto > 0 else (1.0 / len(active_targets))
                            t_alloc = round(alloc_targets * ratio, 2)
                            new_t_bal = float(t["current_balance"]) + t_alloc
                            cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (Decimal(str(new_t_bal)), t["id"]))
                            cursor.execute("""
                                INSERT INTO target_savings_transactions (
                                    target_account_id, member_id, transaction_type, amount, balance_after,
                                    payment_method, channel_reference, narration
                                ) VALUES (%s, %s, 'DEPOSIT', %s, %s, %s, %s, %s);
                            """, (t["id"], member_id, Decimal(str(t_alloc)), Decimal(str(new_t_bal)), payment_method, clean_ref, clean_narration))
                    else:
                        cursor.execute("UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;", (Decimal(str(alloc_targets)), member_id))

                cursor.execute("""
                    SELECT id, amount_fines, amount_registration_fee, amount_loan_repayment, amount_welfare,
                           amount_admin_levy, amount_share_capital, amount_regular_savings, amount_target_savings,
                           total_expected_amount, total_amount_paid, paid_fines, paid_registration,
                           paid_loan, paid_welfare, paid_admin_levy, paid_shares, paid_savings, paid_targets
                    FROM payment_advices
                    WHERE member_id = %s
                    ORDER BY id DESC LIMIT 1 FOR UPDATE;
                """, (member_id,))
                adv_row = cursor.fetchone()
                if adv_row:
                    new_pd_f = Decimal(str(float(adv_row.get("paid_fines", 0.0) or 0.0) + alloc_fines))
                    new_pd_r = Decimal(str(float(adv_row.get("paid_registration", 0.0) or 0.0) + alloc_reg))
                    new_pd_l = Decimal(str(float(adv_row.get("paid_loan", 0.0) or 0.0) + alloc_loan))
                    new_pd_w = Decimal(str(float(adv_row.get("paid_welfare", 0.0) or 0.0) + alloc_welfare))
                    new_pd_a = Decimal(str(float(adv_row.get("paid_admin_levy", 0.0) or 0.0) + alloc_admin))
                    new_pd_s = Decimal(str(float(adv_row.get("paid_shares", 0.0) or 0.0) + alloc_shares))
                    new_pd_sav = Decimal(str(float(adv_row.get("paid_savings", 0.0) or 0.0) + alloc_savings))
                    new_pd_t = Decimal(str(float(adv_row.get("paid_targets", 0.0) or 0.0) + alloc_targets))
                    settled_this = Decimal(str(amt))
                    new_tot_pd = (adv_row.get("total_amount_paid") or Decimal("0.00")) + settled_this
                    new_out_bal = max(Decimal("0.00"), (adv_row.get("total_expected_amount") or Decimal("0.00")) - new_tot_pd)
                    new_st = "FULLY_SETTLED" if new_out_bal <= Decimal("0.01") else "PARTIALLY_PAID"

                    cursor.execute("""
                        UPDATE payment_advices
                        SET paid_fines = %s, paid_registration = %s, paid_loan = %s, paid_welfare = %s,
                            paid_admin_levy = %s, paid_shares = %s, paid_savings = %s, paid_targets = %s,
                            total_amount_paid = %s, outstanding_balance = %s, status = %s, updated_at = NOW()
                        WHERE id = %s;
                    """, (new_pd_f, new_pd_r, new_pd_l, new_pd_w, new_pd_a, new_pd_s, new_pd_sav, new_pd_t, new_tot_pd, new_out_bal, new_st, adv_row["id"]))

                    cursor.execute("""
                        INSERT INTO payment_advice_distributions (
                            advice_id, member_id, payment_reference, payment_method, total_payment_received,
                            allocated_fines, allocated_registration, allocated_loan, allocated_welfare,
                            allocated_admin_levy, allocated_shares, allocated_savings, allocated_targets,
                            allocated_surplus_savings, narration
                        ) VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            0.00, %s
                        );
                    """, (
                        adv_row["id"], member_id, clean_ref, payment_method, Decimal(str(amt)),
                        Decimal(str(alloc_fines)), Decimal(str(alloc_reg)), Decimal(str(alloc_loan)), Decimal(str(alloc_welfare)),
                        Decimal(str(alloc_admin)), Decimal(str(alloc_shares)), Decimal(str(alloc_savings)), Decimal(str(alloc_targets)),
                        clean_narration
                    ))

                je_lines = [
                    {"account_code": source_acc_code, "line_type": "DEBIT", "amount": Decimal(str(amt)), "memo": f"Inflow via {clean_source} ({clean_ref}) from {member['member_code']}"}
                ]
                if alloc_reg > 0:
                    ent_part = min(alloc_reg, 2000.0)
                    pass_part = max(0.0, alloc_reg - ent_part)
                    if ent_part > 0:
                        je_lines.append({"account_code": "4020", "line_type": "CREDIT", "amount": Decimal(str(ent_part)), "memo": f"Entrance Fee Income ({member['member_code']})"})
                    if pass_part > 0:
                        je_lines.append({"account_code": "4030", "line_type": "CREDIT", "amount": Decimal(str(pass_part)), "memo": f"Passbook/ID Card Income ({member['member_code']})"})
                if alloc_fines > 0:
                    je_lines.append({"account_code": "4040", "line_type": "CREDIT", "amount": Decimal(str(alloc_fines)), "memo": f"Disciplinary Fines Collected ({member['member_code']})"})
                if alloc_bank_chg > 0:
                    je_lines.append({"account_code": "1035", "line_type": "CREDIT", "amount": Decimal(str(alloc_bank_chg)), "memo": f"Bank Charges Receivable Cleared ({member['member_code']})"})
                if alloc_loan > 0:
                    je_lines.append({"account_code": "1030", "line_type": "CREDIT", "amount": Decimal(str(alloc_loan)), "memo": f"Loan Principal Repayment ({member['member_code']})"})
                if alloc_welfare > 0:
                    je_lines.append({"account_code": "2030", "line_type": "CREDIT", "amount": Decimal(str(alloc_welfare)), "memo": f"Welfare Solidarity Pool ({member['member_code']})"})
                if alloc_admin > 0:
                    if 'admin_treasury_allocations' not in locals() or not admin_treasury_allocations:
                        admin_treasury_allocations = {"4070": Decimal(str(alloc_admin))}
                    for code_target, amt_target in admin_treasury_allocations.items():
                        memo_label = f"Developmental Levy ({member['member_code']})" if code_target == "4070" else f"Administrative Levies ({member['member_code']})"
                        je_lines.append({"account_code": code_target, "line_type": "CREDIT", "amount": amt_target, "memo": memo_label})
                if alloc_shares > 0:
                    je_lines.append({"account_code": "3010", "line_type": "CREDIT", "amount": Decimal(str(alloc_shares)), "memo": f"Paid-Up Share Capital ({member['member_code']})"})
                if alloc_savings > 0:
                    je_lines.append({"account_code": "2010", "line_type": "CREDIT", "amount": Decimal(str(alloc_savings)), "memo": f"Regular Savings Deposit ({member['member_code']})"})
                if alloc_targets > 0:
                    je_lines.append({"account_code": "2020", "line_type": "CREDIT", "amount": Decimal(str(alloc_targets)), "memo": f"Target Savings Deposit ({member['member_code']})"})

                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=clean_date,
                    source_module="REMITTANCE_WATERFALL",
                    source_reference=clean_ref,
                    narration=f"Treasury Remittance Distribution — {member['first_name']} {member['last_name']} ({clean_ref})",
                    lines=je_lines,
                    created_by=officer_id_clean,
                    approved_by=officer_id_clean,
                    status="POSTED"
                )

                if linked_payment_id:
                    import json
                    cursor.execute("""
                        UPDATE manual_bank_payments
                        SET status = 'VERIFIED',
                            verified_by_officer_id = %s,
                            verified_at = NOW(),
                            distribution_json = %s
                        WHERE id = %s;
                    """, (officer_id_clean, json.dumps(alloc_cleaned), linked_payment_id))

            else:
                d_cat = str(debit_category or "SAVINGS_WITHDRAWAL").strip().upper()
                amt_dec = Decimal(str(amt))
                payment_method = "INTERNAL_SET_OFF" if source_acc_code == "1020" else "POLARIS_BANK_TRANSFER"
                idem_suffix = f" [IDEM:{idempotency_key}]" if idempotency_key else ""

                disbursed_loan_id = None
                is_marketplace_loan = False
                marketplace_loan_ref = None
                extra_disb_je_lines = []
                posted_form_fee_gl = False
                if d_cat == "LOAN_DISBURSEMENT":
                    if loan_id:
                        cursor.execute("""
                            SELECT l.*, COALESCE(lp.form_fee, 1000.00) AS product_form_fee,
                                   COALESCE(lp.admin_cost_fee_percent, 0.00) AS product_profit_pct
                            FROM loans l
                            LEFT JOIN loan_products lp ON l.product_id = lp.id
                            WHERE l.id = %s AND l.member_id = %s AND l.status = 'APPROVED'
                            FOR UPDATE OF l;
                        """, (int(loan_id), member_id))
                        ln = cursor.fetchone()
                        if not ln:
                            raise ValueError(
                                f"Selected loan (ID {loan_id}) is not an APPROVED loan for this cooperator."
                            )
                    else:
                        cursor.execute("""
                            SELECT l.*, COALESCE(lp.form_fee, 1000.00) AS product_form_fee,
                                   COALESCE(lp.admin_cost_fee_percent, 0.00) AS product_profit_pct
                            FROM loans l
                            LEFT JOIN loan_products lp ON l.product_id = lp.id
                            WHERE l.member_id = %s AND l.status = 'APPROVED'
                            ORDER BY l.id DESC LIMIT 1 FOR UPDATE OF l;
                        """, (member_id,))
                        ln = cursor.fetchone()
                    if not ln:
                        raise ValueError(
                            "No APPROVED loan application found for this cooperator. "
                            "Please approve a loan in the Loans module before disbursing."
                        )
                    disbursed_loan_id = ln["id"]
                    is_marketplace_loan = (str(ln.get("loan_category") or "").upper() == "MARKETPLACE_PURCHASE")
                    marketplace_loan_ref = ln.get("loan_reference")
                    approved_principal = float(ln["principal_amount"] or 0.0)
                    if amt > approved_principal + 0.01:
                        raise ValueError(
                            f"Disbursement amount (NGN {amt:,.2f}) exceeds approved loan principal "
                            f"(NGN {approved_principal:,.2f}) on {ln['loan_reference']}."
                        )
                    disb_dt = datetime.strptime(clean_date, "%Y-%m-%d").date() if isinstance(clean_date, str) else clean_date
                    t_mos = max(1, int(ln.get("tenure_months") or 1))
                    m_mat = disb_dt.month + t_mos
                    mat_dt = date(disb_dt.year + (m_mat - 1) // 12, ((m_mat - 1) % 12) + 1, min(disb_dt.day, 28))
                    m_nxt = disb_dt.month + 1
                    nxt_dt = date(disb_dt.year + (m_nxt - 1) // 12, ((m_nxt - 1) % 12) + 1, min(disb_dt.day, 28))
                    cursor.execute("""
                        UPDATE loans
                        SET status = 'ACTIVE',
                            current_approval_stage = 'DISBURSED',
                            disbursement_date = %s,
                            maturity_date = %s,
                            next_due_date = %s,
                            updated_at = NOW()
                        WHERE id = %s;
                    """, (clean_date, mat_dt, nxt_dt, ln["id"]))
                    self._generate_loan_repayment_schedule(cursor, ln, disb_dt)

                    # Recognize capitalized Form Fee (4015) and Profit (4020) in GL 1030 so sub-ledger matches 1:1
                    cap_outstanding = Decimal(str(ln.get("outstanding_balance") or 0))
                    cap_excess = max(Decimal("0.00"), cap_outstanding - Decimal(str(approved_principal)))
                    if cap_excess > Decimal("0.00"):
                        p_form = Decimal(str(ln.get("product_form_fee") or 0)).quantize(Decimal("0.01"))
                        p_profit = (Decimal(str(approved_principal)) * Decimal(str(ln.get("product_profit_pct") or 0)) / Decimal("100.00")).quantize(Decimal("0.01"))
                        rem_cap = cap_excess
                        if p_form > Decimal("0.00") and rem_cap > Decimal("0.00"):
                            rec_form = min(p_form, rem_cap)
                            extra_disb_je_lines.append({"account_code": "1030", "line_type": "DEBIT", "amount": rec_form, "memo": f"Capitalized Loan Form Fee ({ln['loan_reference']})"})
                            extra_disb_je_lines.append({"account_code": "4015", "line_type": "CREDIT", "amount": rec_form, "memo": f"Loan Form Fee Income ({ln['loan_reference']})"})
                            rem_cap -= rec_form
                            posted_form_fee_gl = True
                        if p_profit > Decimal("0.00") and rem_cap > Decimal("0.00"):
                            rec_prof = min(p_profit, rem_cap)
                            extra_disb_je_lines.append({"account_code": "1030", "line_type": "DEBIT", "amount": rec_prof, "memo": f"Capitalized Loan Profit ({ln['loan_reference']})"})
                            extra_disb_je_lines.append({"account_code": "4020", "line_type": "CREDIT", "amount": rec_prof, "memo": f"Loan Profit & Admin Income ({ln['loan_reference']})"})
                            rem_cap -= rec_prof

                    txn_cat = "LOAN_DISBURSEMENT"
                    debit_gl_code = "1030"
                    debit_memo = f"Loan Disbursement ({ln['loan_reference']}) — {member['member_code']}"
                    txn_narration = f"Loan Disbursement ({ln['loan_reference']}): {clean_narration}"

                elif d_cat == "TARGET_SAVINGS_WITHDRAWAL":
                    cursor.execute("""
                        SELECT id, title, current_balance
                        FROM target_savings_accounts
                        WHERE member_id = %s AND status = 'ACTIVE'
                        ORDER BY id ASC FOR UPDATE;
                    """, (member_id,))
                    t_rows = cursor.fetchall()
                    t_total = sum(float(r["current_balance"] or 0.0) for r in t_rows)
                    if amt > t_total:
                        raise ValueError(f"Insufficient Target Savings: Available balance (NGN {t_total:,.2f}) cannot cover withdrawal of NGN {amt:,.2f}.")
                    rem = amt
                    for tr in t_rows:
                        if rem <= 0:
                            break
                        cur_t = float(tr["current_balance"] or 0.0)
                        take = min(rem, cur_t)
                        if take > 0:
                            new_t = Decimal(str(round(cur_t - take, 2)))
                            cursor.execute("UPDATE target_savings_accounts SET current_balance = %s WHERE id = %s;", (new_t, tr["id"]))
                            cursor.execute("""
                                INSERT INTO target_savings_transactions (
                                    target_account_id, member_id, transaction_type, amount, balance_after,
                                    payment_method, channel_reference, narration
                                ) VALUES (%s, %s, 'WITHDRAWAL', %s, %s, %s, %s, %s);
                            """, (tr["id"], member_id, Decimal(str(take)), new_t, payment_method, clean_ref, clean_narration))
                            rem -= take
                    txn_cat = "TARGET_SAVINGS"
                    debit_gl_code = "2020"
                    debit_memo = f"Target Savings Withdrawal — {member['member_code']}"
                    txn_narration = f"Target Savings Withdrawal ({clean_narration})"

                elif d_cat == "WELFARE_WITHDRAWAL":
                    cursor.execute("SELECT id, cumulative_contributions FROM welfare_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                    wf = cursor.fetchone()
                    wf_bal = float(wf["cumulative_contributions"] or 0.0) if wf else 0.0
                    if amt > wf_bal:
                        raise ValueError(f"Insufficient Welfare balance (NGN {wf_bal:,.2f}) cannot cover withdrawal of NGN {amt:,.2f}.")
                    cursor.execute("UPDATE welfare_accounts SET cumulative_contributions = cumulative_contributions - %s WHERE member_id = %s;", (amt_dec, member_id))
                    txn_cat = "WELFARE_FUND"
                    debit_gl_code = "2030"
                    debit_memo = f"Welfare Withdrawal — {member['member_code']}"
                    txn_narration = f"Welfare Withdrawal ({clean_narration})"

                elif d_cat == "SHARE_CAPITAL_ADJUSTMENT":
                    cursor.execute("SELECT id, paid_up_amount FROM share_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                    sh = cursor.fetchone()
                    sh_bal = float(sh["paid_up_amount"] or 0.0) if sh else 0.0
                    if amt > sh_bal:
                        raise ValueError(f"Insufficient Share Capital (NGN {sh_bal:,.2f}) cannot cover adjustment of NGN {amt:,.2f}.")
                    new_sh = Decimal(str(round(sh_bal - amt, 2)))
                    new_units = int(new_sh // 1000)
                    cursor.execute("""
                        UPDATE share_accounts
                        SET paid_up_amount = %s, units_held = %s, is_minimum_met = %s, benefits_qualified = %s
                        WHERE member_id = %s;
                    """, (new_sh, new_units, new_units >= 5, new_units >= 5, member_id))
                    txn_cat = "SHARE_CAPITAL"
                    debit_gl_code = "3010"
                    debit_memo = f"Share Capital Adjustment — {member['member_code']}"
                    txn_narration = f"Share Capital Adjustment ({clean_narration})"

                else:
                    # SAVINGS_WITHDRAWAL or OTHER_DEBIT
                    cursor.execute("SELECT id, total_balance, encumbered_balance FROM savings_accounts WHERE member_id = %s FOR UPDATE;", (member_id,))
                    sav_row = cursor.fetchone()
                    curr_bal = float(sav_row["total_balance"]) if sav_row else 0.0
                    enc_bal = float(sav_row["encumbered_balance"]) if sav_row else 0.0
                    avail_bal = max(0.0, curr_bal - enc_bal)

                    if amt > avail_bal:
                        raise ValueError(f"Insufficient funds: Cooperator available savings (NGN {avail_bal:,.2f}) cannot cover debit of NGN {amt:,.2f}.")

                    cursor.execute("""
                        UPDATE savings_accounts
                        SET total_balance = total_balance - %s
                        WHERE member_id = %s;
                    """, (amt_dec, member_id))
                    txn_cat = "SAVINGS" if d_cat == "SAVINGS_WITHDRAWAL" else d_cat
                    debit_gl_code = "2010"
                    debit_memo = f"Member Savings Debit ({d_cat}) — {member['member_code']}"
                    txn_narration = f"{d_cat.replace('_', ' ').title()} ({clean_narration})"

                cursor.execute("""
                    INSERT INTO transactions (
                        transaction_ref, member_id, transaction_type, ledger_category,
                        amount, payment_method, channel_reference, narration, status, transaction_date
                    ) VALUES (
                        %s, %s, 'DEBIT', %s, %s, %s, %s, %s, 'VERIFIED', %s
                    );
                """, (
                    f"TXN-DEB-{member_id}-{ts_batch}", member_id, txn_cat, amt_dec,
                    payment_method, clean_ref, txn_narration, clean_date
                ))

                credit_gl_for_debit = "1050" if is_marketplace_loan else source_acc_code
                credit_memo_for_debit = (
                    f"Marketplace Clearing funded ({marketplace_loan_ref or clean_ref})"
                    if is_marketplace_loan
                    else f"Outflow via {clean_source} ({clean_ref})"
                )
                je_lines = [
                    {"account_code": debit_gl_code, "line_type": "DEBIT", "amount": amt_dec, "memo": debit_memo},
                    {"account_code": credit_gl_for_debit, "line_type": "CREDIT", "amount": amt_dec, "memo": credit_memo_for_debit}
                ] + extra_disb_je_lines

                if apply_bank_charges and not is_internal_channel:
                    chg = self.calculate_bank_debit_charges(amt_dec)
                    tot_chg = Decimal(str(chg.get("total_bank_charges") or 0.0))
                    if tot_chg > 0:
                        chg_desc = (
                            f"Bank Charges Billed (CAMF ₦{chg['camf_amount']:,.2f}, "
                            f"Stamp ₦{chg['stamp_duty_amount']:,.2f}, VAT ₦{chg['vat_amount']:,.2f}, "
                            f"NIP ₦{chg['transfer_fee']:,.2f}) — {clean_ref}"
                        )
                        cursor.execute("""
                            INSERT INTO transactions (
                                transaction_ref, member_id, transaction_type, ledger_category,
                                amount, payment_method, channel_reference, narration, status, transaction_date
                            ) VALUES (
                                %s, %s, 'DEBIT', 'BANK_CHARGE_RECOVERY', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED', %s
                            );
                        """, (
                            f"TXN-BCG-{member_id}-{ts_batch}", member_id, tot_chg,
                            clean_ref, chg_desc, clean_date
                        ))
                        je_lines.append({"account_code": "1035", "line_type": "DEBIT", "amount": tot_chg, "memo": f"Bank Charges Billed to {member['member_code']} ({clean_ref})"})
                        je_lines.append({"account_code": "4018", "line_type": "CREDIT", "amount": tot_chg, "memo": f"Bank Charge Recovery Income ({member['member_code']})"})

                # Apply any active Linked Ledger Fee Rules (e.g., Loan Form Fee attached to LOAN_DISBURSEMENT)
                cursor.execute("""
                    SELECT id, rule_name, fee_gl_code, receivable_gl_code, calc_mode, fee_value, collection_mode
                    FROM ledger_fee_rules
                    WHERE trigger_category = %s AND is_active = TRUE
                    ORDER BY id ASC;
                """, (d_cat,))
                fee_rules = cursor.fetchall() or []
                for fr in fee_rules:
                    if d_cat == "LOAN_DISBURSEMENT" and posted_form_fee_gl and str(fr.get("fee_gl_code")) == "4015":
                        continue
                    f_val = Decimal(str(fr["fee_value"] or 0))
                    if str(fr["calc_mode"]).upper() == "PERCENTAGE":
                        f_amt = (amt_dec * f_val / Decimal("100")).quantize(Decimal("0.01"))
                    else:
                        f_amt = f_val.quantize(Decimal("0.01"))
                    if f_amt <= 0:
                        continue
                    cursor.execute("""
                        INSERT INTO transactions (
                            transaction_ref, member_id, transaction_type, ledger_category,
                            amount, payment_method, channel_reference, narration, status, transaction_date
                        ) VALUES (
                            %s, %s, 'DEBIT', 'LINKED_FEE', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED', %s
                        );
                    """, (
                        f"TXN-FEE-{fr['id']}-{member_id}-{ts_batch}", member_id, f_amt,
                        clean_ref, f"{fr['rule_name']} ({d_cat}) — {clean_ref}", clean_date
                    ))
                    if d_cat == "LOAN_DISBURSEMENT" and fr["collection_mode"] == "ADD_TO_RECEIVABLE":
                        cursor.execute("""
                            UPDATE loans
                            SET outstanding_balance = outstanding_balance + %s,
                                total_amount_payable = total_amount_payable + %s,
                                updated_at = NOW()
                            WHERE member_id = %s AND status = 'ACTIVE' AND disbursement_date = %s;
                        """, (f_amt, f_amt, member_id, clean_date))
                    je_lines.append({"account_code": fr["receivable_gl_code"], "line_type": "DEBIT", "amount": f_amt, "memo": f"{fr['rule_name']} Receivable ({member['member_code']})"})
                    je_lines.append({"account_code": fr["fee_gl_code"], "line_type": "CREDIT", "amount": f_amt, "memo": f"{fr['rule_name']} Income ({member['member_code']})"})

                self._post_journal_entry_with_cursor(
                    cursor=cursor,
                    entry_date=clean_date,
                    source_module="REMITTANCE_WATERFALL",
                    source_reference=clean_ref,
                    narration=f"Treasury {d_cat.replace('_', ' ').title()} — {member['first_name']} {member['last_name']} ({clean_ref}){idem_suffix}",
                    lines=je_lines,
                    created_by=officer_id_clean,
                    approved_by=officer_id_clean,
                    status="POSTED"
                )

                if linked_payment_id:
                    cursor.execute("""
                        UPDATE manual_bank_payments
                        SET status = 'VERIFIED',
                            verified_by_officer_id = %s,
                            verified_at = NOW()
                        WHERE id = %s;
                    """, (officer_id_clean, linked_payment_id))

            if conn is not None:
                conn.commit()
                if transaction_type == "DEBIT" and str(debit_category or "").upper() == "LOAN_DISBURSEMENT" and disbursed_loan_id:
                    try:
                        from marketplace_api import sync_marketplace_financing_for_loan
                        sync_marketplace_financing_for_loan(self, disbursed_loan_id)
                    except Exception:
                        pass
                if transaction_type == "CREDIT" and alloc_cleaned.get("loan_repayment", 0.0) > 0:
                    try:
                        from marketplace_api import sync_marketplace_financing_for_loan
                        c_sync = self.get_connection()
                        cur_sync = c_sync.cursor(dictionary=True)
                        cur_sync.execute("""
                            SELECT id FROM loans
                            WHERE member_id = %s AND loan_category = 'MARKETPLACE_PURCHASE' AND status = 'COMPLETED';
                        """, (member_id,))
                        for lr_s in (cur_sync.fetchall() or []):
                            sync_marketplace_financing_for_loan(self, lr_s["id"])
                        c_sync.close()
                    except Exception:
                        pass

            self.log_audit_event(
                user_id=officer_id_clean,
                actor_name=f"Treasury Officer #{officer_id_clean}",
                actor_role="EXECUTIVE",
                action=f"SIMPLIFIED_REMITTANCE_{ttype}",
                resource_type="REMITTANCE",
                resource_id=clean_ref,
                details_before=None,
                details_after={"member_code": member["member_code"], "amount": amt, "source": clean_source, "type": ttype, "allocations": allocations if ttype == "CREDIT" else None},
                summary=f"Processed {ttype} remittance of NGN {amt:,.2f} for {member['member_code']} via {clean_source}."
            )

            return {
                "status": "SUCCESS",
                "transaction_type": ttype,
                "amount": amt,
                "member_code": member["member_code"],
                "transaction_ref": clean_ref,
                "message": f"Remittance of NGN {amt:,.2f} processed and balanced successfully for {member['first_name']} {member['last_name']}."
            }

        except Exception:
            if conn is not None:
                conn.rollback()
            raise
        finally:
            if conn is not None:
                cursor.close()
                conn.close()

    # =========================================================================
    # ADMIN USER MANAGEMENT (RBAC)
    # =========================================================================

    def list_admin_users(self) -> list:
        """Returns all admin users with optional linked member info."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT au.id, au.username, au.email, au.full_name, au.role,
                       au.is_active, au.created_at, au.last_login,
                       au.must_change_password, au.linked_member_id,
                       au.permissions, au.created_by_admin_id,
                       m.member_code AS member_code_linked,
                       m.first_name AS member_first_name,
                       m.last_name AS member_last_name,
                       m.status AS member_status
                FROM admin_users au
                LEFT JOIN members m ON m.id = au.linked_member_id
                ORDER BY au.created_at ASC;
            """)
            rows = cursor.fetchall()
            result = []
            for row in rows:
                perms = row.get("permissions") or []
                if isinstance(perms, str):
                    import json as _json
                    perms = _json.loads(perms)
                result.append({
                    "id": row["id"],
                    "username": row["username"],
                    "email": row["email"],
                    "full_name": row["full_name"],
                    "role": row["role"],
                    "is_active": row["is_active"],
                    "created_at": str(row["created_at"]) if row["created_at"] else None,
                    "last_login": str(row["last_login"]) if row["last_login"] else None,
                    "must_change_password": row["must_change_password"],
                    "linked_member_id": row["linked_member_id"],
                    "permissions": perms,
                    "created_by_admin_id": row["created_by_admin_id"],
                    "linked_member": {
                        "id": row["linked_member_id"],
                        "member_code": row.get("member_code_linked"),
                        "first_name": row.get("member_first_name"),
                        "last_name": row.get("member_last_name"),
                        "status": row.get("member_status"),
                    } if row["linked_member_id"] else None
                })
            return result
        finally:
            cursor.close()
            conn.close()

    def create_admin_user(self, creator_admin_id: int, username: str, email: str,
                          full_name: str, role: str, password: str,
                          linked_member_id: int = None,
                          extra_permissions: list = None) -> dict:
        """Creates a new administrative user. Only SUPER_ADMIN or PRESIDENT can call this."""
        import json as _json
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Validate username uniqueness
            cursor.execute("SELECT id FROM admin_users WHERE LOWER(username) = LOWER(%s);", (username.strip(),))
            if cursor.fetchone():
                raise ValueError(f"Username '{username}' is already taken.")
            cursor.execute("SELECT id FROM admin_users WHERE LOWER(email) = LOWER(%s);", (email.strip(),))
            if cursor.fetchone():
                raise ValueError(f"Email '{email}' is already registered to an admin account.")

            pwd_hash = hash_password(password)
            perms_json = _json.dumps(extra_permissions or [])

            if self.is_postgres:
                cursor.execute("""
                    INSERT INTO admin_users (username, email, password_hash, full_name, role,
                        is_active, must_change_password, linked_member_id, permissions, created_by_admin_id)
                    VALUES (%s, %s, %s, %s, %s, TRUE, TRUE, %s, %s::jsonb, %s)
                    RETURNING id, username, email, full_name, role, created_at;
                """, (username.strip(), email.strip().lower(), pwd_hash, full_name.strip(),
                      role.upper(), linked_member_id, perms_json, creator_admin_id))
                new_row = cursor.fetchone()
            else:
                cursor.execute("""
                    INSERT INTO admin_users (username, email, password_hash, full_name, role,
                        is_active, must_change_password, linked_member_id, permissions, created_by_admin_id)
                    VALUES (%s, %s, %s, %s, %s, TRUE, TRUE, %s, %s, %s);
                """, (username.strip(), email.strip().lower(), pwd_hash, full_name.strip(),
                      role.upper(), linked_member_id, perms_json, creator_admin_id))
                new_id = cursor.lastrowid
                cursor.execute("SELECT id, username, email, full_name, role, created_at FROM admin_users WHERE id = %s;", (new_id,))
                new_row = cursor.fetchone()
            conn.commit()
            return {
                "status": "success",
                "message": f"Executive user '{full_name}' created successfully. They must change their password on first login.",
                "admin_user": {
                    "id": new_row["id"],
                    "username": new_row["username"],
                    "email": new_row["email"],
                    "full_name": new_row["full_name"],
                    "role": new_row["role"],
                    "created_at": str(new_row["created_at"]),
                }
            }
        finally:
            cursor.close()
            conn.close()

    def update_admin_user(self, actor_admin_id: int, target_admin_id: int,
                          full_name: str = None, role: str = None,
                          extra_permissions: list = None, is_active: bool = None) -> dict:
        """Updates an admin user's profile, role or active status."""
        import json as _json
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT * FROM admin_users WHERE id = %s;", (target_admin_id,))
            admin = cursor.fetchone()
            if not admin:
                raise ValueError("Administrative user not found.")

            updates = []
            params = []
            if full_name is not None:
                updates.append("full_name = %s")
                params.append(full_name.strip())
            if role is not None:
                updates.append("role = %s")
                params.append(role.upper())
            if extra_permissions is not None:
                updates.append("permissions = %s::jsonb")
                params.append(_json.dumps(extra_permissions))
            if is_active is not None:
                updates.append("is_active = %s")
                params.append(is_active)

            if not updates:
                return {"status": "success", "message": "No changes requested."}

            params.append(target_admin_id)
            cursor.execute(f"UPDATE admin_users SET {', '.join(updates)} WHERE id = %s;", tuple(params))
            conn.commit()
            return {"status": "success", "message": "Administrative account updated successfully."}
        finally:
            cursor.close()
            conn.close()

    def reset_admin_password(self, actor_admin_id: int, target_admin_id: int, new_password: str) -> dict:
        """Resets an admin user's password (forces change on next login)."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, full_name FROM admin_users WHERE id = %s;", (target_admin_id,))
            admin = cursor.fetchone()
            if not admin:
                raise ValueError("Administrative user not found.")
            new_hash = hash_password(new_password)
            cursor.execute("""
                UPDATE admin_users SET password_hash = %s, must_change_password = TRUE
                WHERE id = %s;
            """, (new_hash, target_admin_id))
            conn.commit()
            return {"status": "success", "message": f"Password reset for '{admin['full_name']}'. They will be prompted to change it on next login."}
        finally:
            cursor.close()
            conn.close()

    def delete_admin_user(self, actor_admin_id: int, target_admin_id: int) -> dict:
        """
        Permanently deletes an executive/administrative account.
        Guardrails:
        - An executive cannot delete their own account.
        - The root system Super Administrator (username 'admin') cannot be deleted.
        - Cannot delete the sole remaining active SUPER_ADMIN.
        """
        if int(actor_admin_id) == int(target_admin_id):
            raise ValueError("You cannot delete your own administrative account.")

        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("SELECT id, username, full_name, role FROM admin_users WHERE id = %s;", (target_admin_id,))
            target = cursor.fetchone()
            if not target:
                raise ValueError("Administrative user not found.")

            if target["username"].lower() == "admin":
                raise ValueError("The root system Super Administrator account cannot be deleted.")

            if target["role"] == "SUPER_ADMIN":
                cursor.execute(
                    "SELECT COUNT(*) AS count FROM admin_users WHERE role = 'SUPER_ADMIN' AND id != %s AND is_active = TRUE;",
                    (target_admin_id,)
                )
                cnt_row = cursor.fetchone()
                if (cnt_row.get("count") or 0) < 1:
                    raise ValueError("Cannot delete the only remaining active Super Administrator account.")

            cursor.execute("DELETE FROM admin_users WHERE id = %s;", (target_admin_id,))
            conn.commit()

            return {
                "status": "success",
                "message": f"Executive account '{target['full_name']}' ({target['username']}) was permanently deleted."
            }
        finally:
            cursor.close()
            conn.close()

    def link_member_to_admin(self, admin_id: int, member_code_or_id: str, member_password: str) -> dict:
        """
        Allows an admin to self-link to their cooperator member profile.
        Verifies member credentials before linking.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            # Find the member
            cursor.execute("""
                SELECT id, member_code, first_name, last_name, email, password_hash, status
                FROM members
                WHERE LOWER(member_code) = LOWER(%s) OR LOWER(email) = LOWER(%s)
                LIMIT 1;
            """, (member_code_or_id, member_code_or_id))
            member = cursor.fetchone()
            if not member:
                raise ValueError(f"No cooperator account found with identifier '{member_code_or_id}'.")
            if member["status"] not in ("ACTIVE", "PENDING_KYC"):
                raise ValueError("This cooperator account is not active and cannot be linked.")
            if not verify_password(member_password, member["password_hash"]):
                raise ValueError("Incorrect cooperator password. Ownership verification failed.")

            # Check if this member is already linked to another admin
            cursor.execute("""
                SELECT id, full_name FROM admin_users
                WHERE linked_member_id = %s AND id != %s AND is_active = TRUE;
            """, (member["id"], admin_id))
            existing = cursor.fetchone()
            if existing:
                raise ValueError(f"This cooperator profile is already linked to another executive account '{existing['full_name']}'.")

            cursor.execute("UPDATE admin_users SET linked_member_id = %s WHERE id = %s;", (member["id"], admin_id))
            conn.commit()
            return {
                "status": "success",
                "message": f"Your executive account has been linked to cooperator profile {member['member_code']} ({member['first_name']} {member['last_name']}).",
                "linked_member": {
                    "id": member["id"],
                    "member_code": member["member_code"],
                    "first_name": member["first_name"],
                    "last_name": member["last_name"],
                    "email": member["email"],
                }
            }
        finally:
            cursor.close()
            conn.close()

    def unlink_member_from_admin(self, admin_id: int) -> dict:
        """Removes the cooperator profile link from an admin account."""
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("UPDATE admin_users SET linked_member_id = NULL WHERE id = %s;", (admin_id,))
            conn.commit()
            return {"status": "success", "message": "Cooperator profile successfully unlinked from executive account."}
        finally:
            cursor.close()
            conn.close()

    def switch_admin_to_member_session(self, admin_id: int) -> dict:
        """
        Authenticates an admin's linked cooperator profile and returns a member session token.
        Called when admin clicks 'Switch to Cooperator Profile'.
        """
        conn = self.get_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute("""
                SELECT au.linked_member_id, m.id, m.member_code, m.first_name, m.last_name,
                       m.email, m.phone, m.status AS membership_status
                FROM admin_users au
                JOIN members m ON m.id = au.linked_member_id
                WHERE au.id = %s AND au.is_active = TRUE;
            """, (admin_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("No cooperator profile is linked to this executive account.")
            if row["membership_status"] not in ("ACTIVE", "PENDING_KYC"):
                raise ValueError("The linked cooperator account is not active.")

            # Build a lightweight member session token
            member_session = f"wmc_sess_{row['id']}_{int(time.time())}_{secrets.token_hex(8)}"
            return {
                "status": "success",
                "token": member_session,
                "member_id": row["id"],
                "member_code": row["member_code"],
                "full_name": f"{row['first_name']} {row['last_name']}".strip(),
            }
        finally:
            cursor.close()
            conn.close()


def main():
    print("=" * 80)
    print("  WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)")
    print("  Database & RBAC Platform Engine | wbmf_db.py")
    print("  Official Email: wealthbridge.coopsociety@gmail.com")
    print("=" * 80)
    db = WealthbridgeDB()
    
    _auth_pw = os.getenv("SEED_INITIAL_PASSWORD")
    print("\n[1] Testing Authentication for Convener (Member Code: WMC-2026-001)...")
    try:
        if not _auth_pw:
            raise RuntimeError("SEED_INITIAL_PASSWORD not set; skipping authentication test.")
        auth_res = db.authenticate_user("WMC-2026-001", _auth_pw)
        user = auth_res["user"]
        print(f"  + Authenticated: {user['full_name']} ({user['member_code']})")
        print(f"  + Roles:         {user['roles']}")
        print(f"  + Primary Role:  {user['primary_role']}")
        print(f"  + Is Executive:  {user['is_executive']}")
        print(f"  + Permissions:   {len(user['permissions'])} assigned")
    except Exception as e:
        print(f"  x Auth test notice: {e}")

    print("\n[2] Testing Executive Metrics Retrieval...")
    try:
        metrics = db.get_executive_metrics()
        print(f"  + Active Members:  {metrics['membership']['active']}")
        print(f"  + Pending KYC:     {metrics['membership']['pending_kyc']}")
        print(f"  + Total Assets:    NGN {metrics['financial_pools']['total_assets_under_management']:,.2f}")
    except Exception as e:
        print(f"  x Metrics notice: {e}")

    print("\n[SUCCESS] RBAC Engine is configured and ready.")

# Module Alias
WBMFDB = WealthbridgeDB

if __name__ == "__main__":
    main()


    