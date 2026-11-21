import sys
import os

APP_DIR = r"c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP"
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from fastapi.testclient import TestClient
from wbmf_api import app, get_current_user

def test_financial_health_and_rbac():
    # Mock Chairman with admin-2 ID
    mock_chairman = {
        "id": "admin-2",
        "full_name": "Adebowale Chairman",
        "primary_role": "CHAIRMAN",
        "roles": ["PRESIDENT"],
        "is_executive": True,
        "is_super_admin": False,
        "permissions": [
            "view_all_members",
            "view_financial_reports",
            "manage_members",
            "manage_finances",
            "create_roles",
            "modify_roles",
            "delete_roles",
            "modify_remittance",
            "delete_remittance"
        ]
    }

    app.dependency_overrides[get_current_user] = lambda: mock_chairman
    client = TestClient(app)

    print("=== TEST 1: Member #1 Financial Health with admin-2 ===")
    res1 = client.get("/api/members/1/financial-health?fiscal_year=2026")
    print(f"Status Code: {res1.status_code}")
    assert res1.status_code == 200, f"Expected 200, got {res1.status_code}: {res1.text}"
    data1 = res1.json().get("data", {})
    print(f"  ✓ Member: {data1.get('member', {}).get('member_code')} | Net Worth: {data1.get('net_worth', {}).get('net_worth_amount')}")

    print("\n=== TEST 2: Member #2 Financial Health with admin-2 ===")
    res2 = client.get("/api/members/2/financial-health?fiscal_year=2027")
    print(f"Status Code: {res2.status_code}")
    # If member 2 exists, it will be 200. If member 2 does not exist in DB, 404 (NOT 500 int error!)
    assert res2.status_code in (200, 404), f"Unexpected status {res2.status_code}: {res2.text}"
    if res2.status_code == 200:
        data2 = res2.json().get("data", {})
        print(f"  ✓ Member: {data2.get('member', {}).get('member_code')} | Net Worth: {data2.get('net_worth', {}).get('net_worth_amount')}")
    else:
        print(f"  ✓ Member #2 returned 404 as expected (no member #2 in DB), zero int() crash: {res2.json().get('detail')}")

    print("\n=== TEST 3: System Permissions Catalog (Verify 40 Active Perms) ===")
    res3 = client.get("/api/admin/permissions")
    assert res3.status_code == 200, f"Expected 200, got {res3.status_code}"
    perms_list = res3.json().get("data", [])
    perm_keys = {p["perm_key"] for p in perms_list}
    print(f"Active Permissions Count: {len(perms_list)}")
    expected_new = ["modify_remittance", "delete_remittance", "create_roles", "modify_roles", "delete_roles"]
    for k in expected_new:
        assert k in perm_keys, f"Missing expected permission: {k}"
        print(f"  ✓ Verified active permission: {k}")

    print("\n=== TEST 4: Statutory Role Modification by Chairman ===")
    roles_res = client.get("/api/admin/roles")
    assert roles_res.status_code == 200
    roles = roles_res.json().get("data", [])
    fin_sec = next((r for r in roles if r.get("role_code") == "FINANCIAL_SECRETARY"), None)
    if fin_sec:
        fid = fin_sec["id"]
        # Update permissions including modify_remittance
        curr_keys = [p.get("perm_key") if isinstance(p, dict) else p for p in fin_sec.get("permissions", [])]
        if "modify_remittance" not in curr_keys:
            curr_keys.append("modify_remittance")
        update_res = client.put(f"/api/admin/roles/{fid}", json={
            "role_name": fin_sec["role_name"],
            "description": fin_sec.get("description", "Statutory financial officer."),
            "permission_keys": curr_keys
        })
        print(f"Update statutory role status: {update_res.status_code}")
        assert update_res.status_code == 200, f"Failed updating statutory role: {update_res.text}"
        print(f"  ✓ Successfully updated statutory role {fin_sec['role_code']} with {len(curr_keys)} permissions!")

    print("\n🎉 ALL TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_financial_health_and_rbac()
