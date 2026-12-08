import os
import pathlib
import sys

APP_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))
import wbmf_db  # loads .env first
os.environ["DB_ENGINE"] = "firestore"

from fastapi.testclient import TestClient
from wbmf_api import app

client = TestClient(app)

r_h = client.get("/health")
print("GET /health:", r_h.status_code, r_h.json())
assert r_h.status_code == 200 and r_h.json()["engine"] == "firestore"

r_l = client.post("/api/auth/login", json={"identifier": "WMC-STAGE-001", "password": "TestMember@2026"})
print("POST /api/auth/login:", r_l.status_code, r_l.json().get("status"))
assert r_l.status_code == 200
tok = r_l.json()["token"]
hdr = {"Authorization": f"Bearer {tok}"}

r_s = client.get("/api/members/3/statement", headers=hdr)
print("GET /api/members/3/statement:", r_s.status_code, r_s.json().get("member_code"), "savings:", r_s.json().get("savings_balance"))
assert r_s.status_code == 200

r_dup = client.post(
    "/api/members/3/loans",
    headers={**hdr, "Idempotency-Key": "local-precheck-1"},
    json={"principal_amount": 5000, "tenure_months": 3, "purpose_narration": "API duplicate check", "product_id": 1, "guarantors": []},
)
print("POST /api/members/3/loans (duplicate):", r_dup.status_code, r_dup.json())
assert r_dup.status_code == 409

r_t = client.post("/api/auth/login", json={"identifier": "staging_treasurer", "password": "StagingTreas@2026"})
assert r_t.status_code == 200
t_tok = r_t.json()["token"]
t_hdr = {"Authorization": f"Bearer {t_tok}"}
r_q = client.get("/api/treasury/inward-uploads", headers=t_hdr)
print("GET /api/treasury/inward-uploads:", r_q.status_code, len(r_q.json().get("data", [])))
assert r_q.status_code == 200

r_mh = client.get("/api/marketplace/health")
print("GET /api/marketplace/health:", r_mh.status_code, r_mh.json())
assert r_mh.status_code == 200 and r_mh.json().get("engine") == "firestore"

r_mc = client.get("/api/marketplace/catalogue", headers=hdr)
print("GET /api/marketplace/catalogue:", r_mc.status_code, len(r_mc.json().get("products", [])))
assert r_mc.status_code == 200

r_mo = client.get("/api/marketplace/orders", headers=hdr)
print("GET /api/marketplace/orders:", r_mo.status_code, r_mo.json().get("count"))
assert r_mo.status_code == 200

for ep in ("/api/marketplace/store-categories", "/api/marketplace/product-categories", "/api/marketplace/stores", "/api/marketplace/my-store"):
    r_ep = client.get(ep, headers=hdr)
    print(f"GET {ep}:", r_ep.status_code)
    assert r_ep.status_code == 200

for ep in ("/api/marketplace/admin/settings", "/api/marketplace/admin/reports/summary"):
    r_ep = client.get(ep, headers=t_hdr)
    print(f"GET {ep}:", r_ep.status_code)
    assert r_ep.status_code == 200

print("ALL FASTAPI + FIRESTORE E2E TESTS PASSED!")
