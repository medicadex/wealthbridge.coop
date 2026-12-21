#!/usr/bin/env python3
"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
STANDALONE BACKEND SUPER ADMIN SEEDER (seed_super_admin.py)
-----------------------------------------------------------------------------
Architecture:
- Strictly manages the dedicated `admin_users` table.
- Creates or updates the root SUPER_ADMIN user with universal clearance across
  all 5 Governance Desks (Membership, Treasury, Credit, Accounting, Governance).
- Does NOT create any member records in the `members` table (strict separation
  of administrative governance from personal cooperator savings).
- Can be run idempotently on startup or via command-line:
    python seed_super_admin.py
    python seed_super_admin.py --username admin --password MySecurePassword123!
    python seed_super_admin.py --reset

Official Invariant Email: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import os
import sys
import argparse
from dotenv import load_dotenv

# Ensure app directory is in Python path
APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

load_dotenv(os.path.join(APP_DIR, ".env"), override=True)
load_dotenv(override=True)

import wbmf_db

DEFAULT_ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
# No hardcoded credential fallback: the super admin password must be supplied via
# --password or the ADMIN_PASSWORD environment variable.
DEFAULT_ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
DEFAULT_ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@wealthbridge.ng")
DEFAULT_ADMIN_FULLNAME = os.getenv("ADMIN_FULLNAME", "System Super Administrator")

def seed_super_admin(
    username: str = DEFAULT_ADMIN_USERNAME,
    password: str = DEFAULT_ADMIN_PASSWORD,
    email: str = DEFAULT_ADMIN_EMAIL,
    full_name: str = DEFAULT_ADMIN_FULLNAME,
    force_reset: bool = False
):
    print("=" * 70)
    print("  WEALTHBRIDGE COOPERATIVE - BACKEND SUPER ADMIN SEEDER")
    print("=" * 70)
    if not password:
        raise SystemExit(
            "Refusing to seed the super admin with a default/well-known password. "
            "Pass --password or set the ADMIN_PASSWORD environment variable."
        )
    DBClass = getattr(wbmf_db, "WBMFDB", getattr(wbmf_db, "WealthbridgeDB", None))
    db = DBClass()
    
    # 1. Ensure table structure is present
    print(f"[*] Verifying `admin_users` table and schema...")
    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Schema definition compatible with PostgreSQL and MySQL
        if db.is_postgres:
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
    except Exception as e:
        print(f"    [!] Schema verification notice: {e}")
    finally:
        cursor.close()
        conn.close()

    # 2. Check for existing super admin
    clean_user = username.strip().lower()
    clean_email = email.strip().lower()
    pwd_hash = wbmf_db.hash_password(password)

    conn = db.get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT id, username, email, role, is_active 
            FROM admin_users 
            WHERE LOWER(username) = %s OR LOWER(email) = %s
            LIMIT 1;
        """, (clean_user, clean_email))
        existing = cursor.fetchone()

        all_desk_permissions = [
            "desk:members", "desk:treasury", "desk:credit", "desk:accounting", "desk:governance",
            "manage_admin_users", "manage_officers", "configure_system", "database_maintenance",
            "system_audit", "manage_members", "approve_kyc", "reject_kyc", "verify_contributions",
            "authorize_disbursements", "executive_oversight", "view_all_members", "view_ledger_audit",
            "issue_fines", "credit_committee_approval", "governance_signoff", "view_financial_statements",
            "manage_meetings", "arbitrate_disputes", "compliance_audit", "view_liquidity_ratio",
            "manage_accounting", "post_manual_journal", "approve_manual_journal", "simulate_dividends",
            "approve_dividends"
        ]
        import json
        perms_json = json.dumps(all_desk_permissions)

        if existing:
            if force_reset:
                print(f"[*] Updating existing Super Admin '{existing['username']}' (ID #{existing['id']})...")
                cursor.execute("""
                    UPDATE admin_users
                    SET password_hash = %s,
                        full_name = %s,
                        role = 'SUPER_ADMIN',
                        is_active = TRUE,
                        must_change_password = FALSE,
                        permissions = %s
                    WHERE id = %s;
                """, (pwd_hash, full_name, perms_json, existing["id"]))
                conn.commit()
                print(f"[SUCCESS] Super Admin account '{existing['username']}' updated & password reset.")
            else:
                print(f"[OK] Active Super Admin account already exists: '{existing['username']}' (ID #{existing['id']}).")
        else:
            print(f"[*] Creating new root Super Admin account '{clean_user}'...")
            cursor.execute("""
                INSERT INTO admin_users (
                    username, email, password_hash, full_name, role,
                    is_active, must_change_password, permissions
                ) VALUES (
                    %s, %s, %s, %s, 'SUPER_ADMIN',
                    TRUE, FALSE, %s
                );
            """, (clean_user, clean_email, pwd_hash, full_name, perms_json))
            conn.commit()
            print(f"[SUCCESS] Root Super Admin '{clean_user}' successfully seeded.")

        print(f"  + Username:   {clean_user}")
        print(f"  + Email:      {clean_email}")
        print(f"  + Role:       SUPER_ADMIN (Universal Clearance Across 5 Desks)")
        print(f"  + Contact:    wealthbridge.coopsociety@gmail.com")
        print("=" * 70)
        return True
    finally:
        cursor.close()
        conn.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Wealthbridge Cooperative Super Admin Seeder")
    parser.add_argument("--username", default=DEFAULT_ADMIN_USERNAME, help="Super Admin username")
    parser.add_argument("--password", default=DEFAULT_ADMIN_PASSWORD, help="Super Admin password")
    parser.add_argument("--email", default=DEFAULT_ADMIN_EMAIL, help="Super Admin email")
    parser.add_argument("--fullname", default=DEFAULT_ADMIN_FULLNAME, help="Super Admin full name")
    parser.add_argument("--reset", action="store_true", help="Force update password/details if user exists")
    args = parser.parse_args()

    seed_super_admin(
        username=args.username,
        password=args.password,
        email=args.email,
        full_name=args.fullname,
        force_reset=args.reset
    )
