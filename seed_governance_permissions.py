import os
import sys

# Ensure app path in sys.path
APP_DIR = r"c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP"
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from wbmf_db import WealthbridgeDB

def seed_permissions():
    db = WealthbridgeDB()
    conn = db.get_connection()
    cur = conn.cursor(dictionary=True)

    new_perms = [
        ('modify_remittance', 'Modify Remittance Allocation & Dates', 'TREASURY', 'Permits reversing and reposting an existing inward remittance with updated figures or allocations.'),
        ('delete_remittance', 'Delete or Reverse Remittance', 'TREASURY', 'Permits voiding or marking an inward remittance transaction as REVERSED.'),
        ('create_roles', 'Create Operational & Committee Roles', 'GOVERNANCE', 'Allows defining new operational roles and assigning capability permissions.'),
        ('modify_roles', 'Modify Role Details & Permissions', 'GOVERNANCE', 'Allows updating permission matrices and descriptions for statutory and custom roles.'),
        ('delete_roles', 'Delete Custom Roles', 'GOVERNANCE', 'Allows permanently deleting non-system custom operational roles.')
    ]

    print("Seeding permissions into database...")
    for key, name, mod, desc in new_perms:
        if db.is_postgres:
            cur.execute("""
                INSERT INTO permissions (perm_key, perm_name, module, description)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (perm_key) DO UPDATE 
                SET perm_name = EXCLUDED.perm_name, module = EXCLUDED.module, description = EXCLUDED.description;
            """, (key, name, mod, desc))
        else:
            cur.execute("""
                INSERT INTO permissions (perm_key, perm_name, module, description)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE perm_name = VALUES(perm_name), module = VALUES(module), description = VALUES(description);
            """, (key, name, mod, desc))

    conn.commit()

    # Bind to SUPER_ADMIN and PRESIDENT
    for rcode in ['SUPER_ADMIN', 'PRESIDENT']:
        cur.execute("SELECT id FROM roles WHERE role_code = %s;", (rcode,))
        r_row = cur.fetchone()
        if r_row:
            rid = r_row["id"]
            for key, _, _, _ in new_perms:
                cur.execute("SELECT id FROM permissions WHERE perm_key = %s;", (key,))
                p_row = cur.fetchone()
                if p_row:
                    pid = p_row["id"]
                    if db.is_postgres:
                        cur.execute("""
                            INSERT INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING;
                        """, (rid, pid))
                    else:
                        cur.execute("""
                            INSERT IGNORE INTO role_permissions (role_id, permission_id)
                            VALUES (%s, %s);
                        """, (rid, pid))

    conn.commit()
    print("Permissions successfully seeded and bound to SUPER_ADMIN and PRESIDENT!")

    cur.execute("""
        SELECT r.role_code, p.perm_key, p.module
        FROM role_permissions rp
        JOIN roles r ON rp.role_id = r.id
        JOIN permissions p ON rp.permission_id = p.id
        WHERE p.perm_key IN ('modify_remittance', 'delete_remittance', 'create_roles', 'modify_roles', 'delete_roles')
        ORDER BY r.role_code, p.perm_key;
    """)
    for row in cur.fetchall():
        print(f"  ✓ {row['role_code']} -> {row['perm_key']} ({row['module']})")

    cur.execute("SELECT COUNT(*) AS total FROM permissions;")
    print(f"Total active system permissions: {cur.fetchone()['total']}")
    conn.close()

if __name__ == "__main__":
    seed_permissions()
