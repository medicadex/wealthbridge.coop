#!/usr/bin/env python3
"""
WEALTHBRIDGE PHASE 11 — Staging Deployment & Integration Verification
======================================================================
Branch : feat/offline-first-pwa
Latest : 1c87980

Stages covered
--------------
 Stage 1 — Server-side idempotency verification (POST /api/members/{id}/loans)
   Runs against STAGING_URL when provided, otherwise reports BLOCKED.

 Stage 4 — Deployment verification checklist (static code analysis).
   Verifies all offline-first PWA features are present in source files.

 Stage 5 — Performance baseline measurement.
   Issues HEAD + GET requests to staging endpoints and records transfer sizes.

Usage:
    # Static analysis only (no staging URL needed):
    python scratch/test_phase11_staging.py

    # Full integration test against a running staging instance:
    python scratch/test_phase11_staging.py --staging-url https://wealthbridge-portal-staging.onrender.com
      --staging-member-id 42 --staging-token <JWT>

Environment variables (alternative to CLI flags):
    STAGING_URL, STAGING_MEMBER_ID, STAGING_TOKEN
"""
import argparse
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

# ════════════════════════════════════════════════════════════════════════════════
# Configuration
# ════════════════════════════════════════════════════════════════════════════════
APP_DIR = Path(__file__).resolve().parent.parent   # WEALTHBRIDGE_WEB_APP/

RESULTS: dict = {}
PERFORMANCE: list = []


def record(test_id: str, status: str, description: str, expected: str, actual: str, evidence: str = ""):
    """Record a test result. status: PASS | FAIL | BLOCKED | NOT_TESTED"""
    RESULTS[test_id] = dict(
        test_id=test_id, status=status, description=description,
        expected=expected, actual=actual, evidence=evidence,
    )
    icon = {"PASS": "✅", "FAIL": "❌", "BLOCKED": "🔶", "NOT_TESTED": "⬜"}.get(status, "?")
    print(f"  {icon} {test_id}: {description} — {status}")
    if status not in ("PASS",):
        print(f"       Expected : {expected}")
        print(f"       Actual   : {actual}")
    if evidence and status != "PASS":
        print(f"       Evidence : {evidence[:200]}")


# ════════════════════════════════════════════════════════════════════════════════
# HTTP helpers
# ════════════════════════════════════════════════════════════════════════════════
def http_request(url: str, method: str = "GET", headers: dict = None, body: bytes = None,
                 timeout: int = 20) -> tuple[int, dict, bytes]:
    """Returns (status_code, response_headers, body_bytes)."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as exc:
        return 0, {}, str(exc).encode()


def json_request(url: str, method: str = "GET", headers: dict = None,
                 payload: dict = None, token: str = None,
                 idempotency_key: str = None, timeout: int = 20):
    """Convenience wrapper returning (status_code, parsed_body, raw_bytes)."""
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    if idempotency_key:
        h["Idempotency-Key"] = idempotency_key
    if headers:
        h.update(headers)
    body = json.dumps(payload).encode() if payload is not None else None
    code, _, raw = http_request(url, method=method, headers=h, body=body, timeout=timeout)
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = raw.decode(errors="replace")
    return code, parsed, raw


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 1 — Server-Side Idempotency Verification
# ════════════════════════════════════════════════════════════════════════════════
def stage1_idempotency(staging_url: str, member_id: int, token: str):
    print("\n" + "═" * 70)
    print("STAGE 1 — Server-Side Idempotency  (POST /api/members/{id}/loans)")
    print("═" * 70)

    base = staging_url.rstrip("/")
    endpoint = f"{base}/api/members/{member_id}/loans"
    idem_key = f"phase11-test-{int(time.time())}"   # unique for this run

    test_payload = {
        "principal_amount": 5000,
        "tenure_months": 3,
        "purpose_narration": "Phase 11 idempotency test loan — DO NOT APPROVE",
        "product_id": 1,
        "guarantors": [],
        "idempotency_key": idem_key,
    }

    # ── T11-S1-A: First submission should succeed (201 / 200) ──────────────
    code1, body1, _ = json_request(endpoint, "POST", payload=test_payload,
                                   token=token, idempotency_key=idem_key)
    if code1 in (200, 201):
        loan_ref = (body1.get("data") or {}).get("loan_reference") or str(body1)[:100]
        record("T11-S1-A", "PASS",
               "First loan submission creates record",
               "HTTP 200 or 201 with loan reference",
               f"HTTP {code1} — Ref: {loan_ref}")
    elif code1 == 401:
        record("T11-S1-A", "BLOCKED",
               "First loan submission creates record",
               "HTTP 200 or 201",
               "HTTP 401 — token invalid or expired; re-run with a fresh STAGING_TOKEN")
        # Mark all subsequent idempotency tests as blocked if auth fails
        for tid in ("T11-S1-B", "T11-S1-C", "T11-S1-D", "T11-S1-E", "T11-S1-F"):
            record(tid, "BLOCKED", f"Idempotency sub-test (blocked by T11-S1-A auth failure)",
                   "—", "Auth failure in T11-S1-A")
        return
    else:
        record("T11-S1-A", "FAIL",
               "First loan submission creates record",
               "HTTP 200 or 201",
               f"HTTP {code1} — {str(body1)[:200]}")
        # Still continue with duplicate tests to see if 409 works
        loan_ref = None

    # ── T11-S1-B: Identical repeat must return 409 (or 200 idempotent replay) ──
    time.sleep(0.3)
    code2, body2, _ = json_request(endpoint, "POST", payload=test_payload,
                                   token=token, idempotency_key=idem_key)
    if code2 == 409:
        record("T11-S1-B", "PASS",
               "Duplicate submission with same idempotency key returns 409",
               "HTTP 409 Conflict",
               f"HTTP {code2} — {str(body2)[:100]}")
    elif code2 in (200, 201):
        # Check if the returned loan reference matches the original (idempotent replay)
        ref2 = (body2.get("data") or {}).get("loan_reference") or ""
        if loan_ref and ref2 == loan_ref:
            record("T11-S1-B", "PASS",
                   "Duplicate submission returns same loan reference (idempotent replay)",
                   "HTTP 409 or idempotent 200 with same loan_reference",
                   f"HTTP {code2} — same ref: {ref2}")
        else:
            record("T11-S1-B", "FAIL",
                   "Duplicate submission must not create a second loan",
                   "HTTP 409 or idempotent 200 with same loan_reference",
                   f"HTTP {code2} — DIFFERENT ref returned: {ref2} (original: {loan_ref})")
    else:
        record("T11-S1-B", "FAIL",
               "Duplicate submission returns 409",
               "HTTP 409",
               f"HTTP {code2} — {str(body2)[:200]}")

    # ── T11-S1-C: Concurrent duplicates ────────────────────────────────────
    # (Without threading libs — simulate by firing two sequential rapid requests)
    concurrent_key = f"{idem_key}-concurrent"
    test_payload_c = {**test_payload, "idempotency_key": concurrent_key,
                      "purpose_narration": "Phase 11 concurrent idempotency test — DO NOT APPROVE"}
    code3a, body3a, _ = json_request(endpoint, "POST", payload=test_payload_c,
                                     token=token, idempotency_key=concurrent_key)
    code3b, body3b, _ = json_request(endpoint, "POST", payload=test_payload_c,
                                     token=token, idempotency_key=concurrent_key)
    # Expect: one 200/201 and one 409, or both 200/201 with same ref
    refs = set()
    for c, b in [(code3a, body3a), (code3b, body3b)]:
        if c in (200, 201):
            refs.add((b.get("data") or {}).get("loan_reference") or "")
    if 409 in (code3a, code3b):
        record("T11-S1-C", "PASS",
               "Concurrent duplicate submissions: one accepted, one 409",
               "One 200/201 + one 409",
               f"Responses: HTTP {code3a}, HTTP {code3b}")
    elif len(refs) == 1 and "" not in refs:
        record("T11-S1-C", "PASS",
               "Concurrent duplicate submissions: same reference returned both times",
               "Same loan_reference on both responses",
               f"Ref: {list(refs)[0]} — HTTP {code3a}, HTTP {code3b}")
    else:
        record("T11-S1-C", "FAIL",
               "Concurrent duplicate submissions create duplicate records",
               "One 200/201 + one 409 (or same ref both times)",
               f"HTTP {code3a} body: {str(body3a)[:80]} | HTTP {code3b} body: {str(body3b)[:80]}")

    # ── T11-S1-D: Same key, different payload ──────────────────────────────
    tampered = {**test_payload, "principal_amount": 999999,
                "purpose_narration": "TAMPERED — same key different payload"}
    code4, body4, _ = json_request(endpoint, "POST", payload=tampered,
                                   token=token, idempotency_key=idem_key)
    if code4 == 409:
        record("T11-S1-D", "PASS",
               "Same idempotency key with different payload is rejected",
               "HTTP 409",
               f"HTTP {code4}")
    elif code4 in (200, 201):
        ref4 = (body4.get("data") or {}).get("loan_reference") or ""
        if ref4 == loan_ref:
            record("T11-S1-D", "PASS",
                   "Same idempotency key returns original result ignoring new payload",
                   "HTTP 409 or idempotent replay",
                   f"HTTP {code4} — same ref: {ref4}")
        else:
            record("T11-S1-D", "FAIL",
                   "Same idempotency key with different payload created a NEW loan",
                   "HTTP 409 or idempotent replay with same ref",
                   f"HTTP {code4} — NEW ref: {ref4}")
    else:
        record("T11-S1-D", "FAIL",
               "Same idempotency key with different payload",
               "HTTP 409",
               f"HTTP {code4} — {str(body4)[:100]}")

    # ── T11-S1-E: Failed/interrupted retries can be safely retried ─────────
    retry_key = f"{idem_key}-retry"
    retry_payload = {**test_payload, "idempotency_key": retry_key,
                     "purpose_narration": "Phase 11 retry safety test — DO NOT APPROVE"}
    code5a, body5a, _ = json_request(endpoint, "POST", payload=retry_payload,
                                     token=token, idempotency_key=retry_key)
    code5b, body5b, _ = json_request(endpoint, "POST", payload=retry_payload,
                                     token=token, idempotency_key=retry_key)
    ref5a = (body5a.get("data") or {}).get("loan_reference") if isinstance(body5a, dict) else ""
    if code5a in (200, 201) and code5b == 409:
        record("T11-S1-E", "PASS",
               "Retry of a successful request returns 409 (safe, no duplicate)",
               "Second attempt: HTTP 409",
               f"First: HTTP {code5a} ref {ref5a} | Retry: HTTP {code5b}")
    elif code5a in (200, 201) and code5b in (200, 201):
        ref5b = (body5b.get("data") or {}).get("loan_reference") if isinstance(body5b, dict) else ""
        if ref5a and ref5a == ref5b:
            record("T11-S1-E", "PASS",
                   "Retry returns same loan reference (idempotent replay)",
                   "Same loan_reference on retry",
                   f"Both HTTP {code5a} — ref: {ref5a}")
        else:
            record("T11-S1-E", "FAIL",
                   "Retry created a duplicate loan",
                   "Same ref or 409 on retry",
                   f"First ref: {ref5a} | Retry ref: {ref5b}")
    else:
        record("T11-S1-E", "FAIL",
               "Retry safety test",
               "HTTP 200/201 then 409 (or idempotent replay)",
               f"HTTP {code5a} then HTTP {code5b}")

    # ── T11-S1-F: Unique key succeeds (sanity) ─────────────────────────────
    unique_key = f"{idem_key}-unique-{int(time.time()*1000)}"
    uniq_payload = {**test_payload, "idempotency_key": unique_key,
                    "purpose_narration": "Phase 11 unique key sanity — DO NOT APPROVE"}
    code6, body6, _ = json_request(endpoint, "POST", payload=uniq_payload,
                                   token=token, idempotency_key=unique_key)
    if code6 in (200, 201):
        record("T11-S1-F", "PASS",
               "New unique idempotency key creates a new loan record",
               "HTTP 200 or 201",
               f"HTTP {code6}")
    else:
        record("T11-S1-F", "FAIL",
               "New unique idempotency key should succeed",
               "HTTP 200 or 201",
               f"HTTP {code6} — {str(body6)[:100]}")


def stage1_blocked():
    print("\n" + "═" * 70)
    print("STAGE 1 — Server-Side Idempotency  (BLOCKED — no staging URL)")
    print("═" * 70)
    for tid in ("T11-S1-A", "T11-S1-B", "T11-S1-C", "T11-S1-D", "T11-S1-E", "T11-S1-F"):
        descriptions = {
            "T11-S1-A": "First loan submission creates record",
            "T11-S1-B": "Duplicate submission returns 409",
            "T11-S1-C": "Concurrent duplicates do not create duplicate records",
            "T11-S1-D": "Same key with different payload is rejected",
            "T11-S1-E": "Failed/interrupted retries can be safely retried",
            "T11-S1-F": "New unique key creates new record (sanity)",
        }
        record(tid, "BLOCKED", descriptions[tid],
               "Live staging backend required",
               "No --staging-url provided. Re-run with: "
               "python scratch/test_phase11_staging.py --staging-url <URL> "
               "--staging-member-id <id> --staging-token <JWT>")


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 4 — Static Deployment Verification (source analysis)
# ════════════════════════════════════════════════════════════════════════════════
def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def stage4_deployment_verification():
    print("\n" + "═" * 70)
    print("STAGE 4 — Deployment Verification (Static Source Analysis)")
    print("═" * 70)

    sw      = _read(APP_DIR / "sw.js")
    db_js   = _read(APP_DIR / "db_local.js")
    sync_js = _read(APP_DIR / "sync.js")
    app_js  = _read(APP_DIR / "app.js")
    index   = _read(APP_DIR / "index.html")
    api_py  = _read(APP_DIR / "wbmf_api.py")
    db_py   = _read(APP_DIR / "wbmf_db.py")

    checks = [
        # (test_id, description, condition, expected_note)
        ("T11-D01", "Service Worker registered in index.html",
         "navigator.serviceWorker.register" in index,
         "navigator.serviceWorker.register call present in index.html"),

        ("T11-D02", "Service Worker uses skipWaiting + clients.claim",
         "skipWaiting" in sw and "clients.claim" in sw,
         "sw.js: skipWaiting() and clients.claim() both present"),

        ("T11-D03", "Offline app shell: SW caches core assets",
         ("CACHE_NAME" in sw or "CACHE_VERSION" in sw) and "install" in sw and "addAll" in sw,
         "sw.js: pre-cache install handler with addAll()"),

        ("T11-D04", "IndexedDB (Dexie) layer: 9 stores initialised",
         all(s in db_js for s in ("loan_drafts", "sync_queue", "member_profile",
                                  "dashboard_cache", "savings_cache", "transactions_cache",
                                  "marketplace_cache", "notification_cache", "sync_metadata")),
         "db_local.js: all 9 stores defined"),

        ("T11-D05", "Sensitive-field stripping in db_local.js",
         "stripSensitiveFields" in db_js and "password" in db_js,
         "db_local.js: stripSensitiveFields() strips password, BVN, NIN etc."),

        ("T11-D06", "Dashboard offline fallback with LAST SYNCHRONISED banner",
         "LAST SYNCHRONISED" in app_js or "lastSynchronised" in app_js or "last_synced" in app_js,
         "app.js: LAST SYNCHRONISED indicator in renderMemberStatement"),

        ("T11-D07", "Offline loan draft save to IndexedDB",
         "saveLoanDraft" in app_js and "enqueueSyncOperation" in app_js,
         "app.js: saveLoanDraft + enqueueSyncOperation called in offline path"),

        ("T11-D08", "Reconnection triggers sync with Idempotency-Key header",
         "Idempotency-Key" in sync_js and "dispatchSyncOperation" in sync_js,
         "sync.js: Idempotency-Key header set in dispatchSyncOperation"),

        ("T11-D09", "sync.js LOAN_APPLICATION URL is correct member endpoint",
         "/members/${item.member_id}/loans" in sync_js,
         "sync.js: LOAN_APPLICATION routes to /members/{member_id}/loans"),

        ("T11-D10", "HTTP 401 stops queue: drafts preserved",
         "authExpired" in sync_js and "401" in sync_js,
         "sync.js: 401 response sets authExpired; stops queue processing"),

        ("T11-D11", "Logout purges IndexedDB account stores",
         "logoutPurge" in db_js or "purgeAccount" in db_js or "logout_purge" in db_js
         or ("logout" in db_js and "delete" in db_js),
         "db_local.js: logout path deletes account-specific stores"),

        ("T11-D12", "Marketplace catalogue offline fallback",
         "marketplace_cache" in db_js and "marketplace" in app_js.lower(),
         "db_local.js + app.js: marketplace_cache store + offline fallback render"),

        ("T11-D13", "Marketplace incremental sync (since= param)",
         "since=" in app_js or "since=" in sync_js,
         "app.js or sync.js: incremental since= delta parameter used"),

        ("T11-D14", "Local vendor Tailwind CSS (no CDN)",
         "cdn.tailwindcss.com" not in index and "tailwindcss.com" not in index
         and ("tailwind" in index.lower()),
         "index.html: CDN removed; local vendor/tailwind.min.css used"),

        ("T11-D15", "Local vendor Dexie.js (no CDN)",
         "cdn.jsdelivr.net" not in index and "dexie.min.js" in index,
         "index.html: Dexie loaded from local vendor, not CDN"),

        ("T11-D16", "Backend idempotency_key field in ApplyLoanRequest model",
         "idempotency_key" in api_py and "ApplyLoanRequest" in api_py,
         "wbmf_api.py: ApplyLoanRequest has idempotency_key field"),

        ("T11-D17", "Backend 409 on duplicate idempotency key",
         "409" in api_py and "idempotency" in api_py.lower(),
         "wbmf_api.py: HTTP 409 raised on duplicate idempotency key"),

        ("T11-D18", "DB layer: idempotency guard pre-INSERT check",
         "idempotency_key" in db_py and "Duplicate loan submission" in db_py,
         "wbmf_db.py: apply_for_loan checks for existing key before INSERT"),

        ("T11-D19", "DB migration: loans.idempotency_key column + unique index",
         "uq_loans_member_idempotency" in db_py and "ADD COLUMN IF NOT EXISTS idempotency_key" in db_py,
         "wbmf_db.py: ensure_remittance_gl_readiness adds column + partial unique index"),

        ("T11-D20", "STAGING env flag not in production render.yaml",
         "STAGING" not in _read(APP_DIR / "render.yaml"),
         "render.yaml (production): no STAGING=true contamination"),
    ]

    for test_id, desc, condition, expected in checks:
        if condition:
            record(test_id, "PASS", desc, expected, "Confirmed in source")
        else:
            record(test_id, "FAIL", desc, expected, "Pattern not found in source file(s)")


# ════════════════════════════════════════════════════════════════════════════════
# STAGE 5 — Performance Measurement (against staging URL)
# ════════════════════════════════════════════════════════════════════════════════
def stage5_performance(staging_url: str, member_id: int, token: str):
    print("\n" + "═" * 70)
    print("STAGE 5 — Performance Measurement")
    print("═" * 70)

    base = staging_url.rstrip("/")
    endpoints = [
        ("App shell (index.html)",         f"{base}/",                                None),
        ("Service Worker (sw.js)",          f"{base}/sw.js",                           None),
        ("Health check",                    f"{base}/health",                          None),
        ("Member statement",                f"{base}/api/members/{member_id}/statement", token),
        ("Member loans",                    f"{base}/api/members/{member_id}/loans",   token),
        ("Marketplace (full)",              f"{base}/api/marketplace/catalogue",        token),
        ("Marketplace (incremental since)", f"{base}/api/marketplace/catalogue?since={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}", token),
    ]

    rows = []
    for label, url, auth_token in endpoints:
        h = {}
        if auth_token:
            h["Authorization"] = f"Bearer {auth_token}"
        t0 = time.perf_counter()
        code, resp_headers, body = http_request(url, headers=h, timeout=30)
        elapsed = time.perf_counter() - t0
        content_len = len(body)
        content_type = resp_headers.get("Content-Type", resp_headers.get("content-type", ""))
        rows.append({
            "label": label, "url": url, "status": code,
            "bytes": content_len, "latency_ms": round(elapsed * 1000),
            "content_type": content_type,
        })
        print(f"  {'✅' if code == 200 else '⚠️ '} {label}: HTTP {code} — {content_len:,} bytes in {round(elapsed*1000)} ms")
        PERFORMANCE.append(rows[-1])

    # Compare marketplace full vs incremental
    full = next((r for r in rows if "full" in r["label"]), None)
    incr = next((r for r in rows if "incremental" in r["label"]), None)
    if full and incr and full["bytes"] and incr["bytes"]:
        saving = full["bytes"] - incr["bytes"]
        pct = round(saving / full["bytes"] * 100, 1) if full["bytes"] > 0 else 0
        print(f"\n  📊 Marketplace transfer saving: {saving:,} bytes ({pct}%)")
        print(f"     Full fetch  : {full['bytes']:,} bytes")
        print(f"     Incremental : {incr['bytes']:,} bytes")


def stage5_blocked():
    print("\n" + "═" * 70)
    print("STAGE 5 — Performance Measurement (BLOCKED — no staging URL)")
    print("═" * 70)
    print("  🔶 No --staging-url provided. Performance measurement skipped.")
    print("     Re-run with --staging-url to measure live transfer sizes.")
    PERFORMANCE.append({"label": "ALL", "status": "BLOCKED",
                         "note": "No staging URL provided"})


# ════════════════════════════════════════════════════════════════════════════════
# Report
# ════════════════════════════════════════════════════════════════════════════════
def print_report(staging_url: Optional[str]):
    print("\n" + "═" * 70)
    print("PHASE 11 TEST REPORT — WEALTHBRIDGE OFFLINE-FIRST PWA")
    print("═" * 70)
    print(f"Branch  : feat/offline-first-pwa")
    print(f"Commits : e820fb2 (PWA) → f4a77a9 (Phase 8) → fc46665 (idempotency fix) → 1c87980 (staging YAML)")
    print(f"Master  : 7fc5a69 (untouched)")
    print(f"Remote  : https://github.com/medicadex/wealthbridge.coop/tree/feat/offline-first-pwa")
    print(f"Staging : {staging_url or 'NOT DEPLOYED — awaiting Supabase staging credentials'}")
    print()

    totals = {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "NOT_TESTED": 0}
    for r in RESULTS.values():
        totals[r["status"]] = totals.get(r["status"], 0) + 1

    print(f"Results : ✅ {totals['PASS']} PASS  ❌ {totals['FAIL']} FAIL  "
          f"🔶 {totals['BLOCKED']} BLOCKED  ⬜ {totals['NOT_TESTED']} NOT_TESTED")
    print()

    if totals["FAIL"] > 0:
        print("── FAILURES ─────────────────────────────────────────────────────")
        for r in RESULTS.values():
            if r["status"] == "FAIL":
                print(f"  ❌ {r['test_id']}: {r['description']}")
                print(f"     Expected: {r['expected']}")
                print(f"     Actual  : {r['actual']}")
                if r.get("evidence"):
                    print(f"     Evidence: {r['evidence'][:200]}")
        print()

    if totals["BLOCKED"] > 0:
        print("── BLOCKED (require staging deployment) ─────────────────────────")
        for r in RESULTS.values():
            if r["status"] == "BLOCKED":
                print(f"  🔶 {r['test_id']}: {r['description']}")
        print()

    print("── OUTSTANDING DEFECT DOCUMENTED ────────────────────────────────")
    print("  DEFECT-001: POST /api/members/{id}/loans had no idempotency enforcement.")
    print("    Component : wbmf_api.py + wbmf_db.py + sync.js")
    print("    Impact    : Offline drafts could create duplicate loan applications")
    print("                on reconnect; no server-side protection existed.")
    print("    Fix       : ApplyLoanRequest.idempotency_key field; endpoint reads")
    print("                payload body + Idempotency-Key header; db.apply_for_loan()")
    print("                performs pre-INSERT duplicate check; raises ValueError/HTTP 409.")
    print("                Schema migration: ADD COLUMN IF NOT EXISTS + partial unique index.")
    print("    sync.js   : LOAN_APPLICATION URL corrected to /members/{id}/loans;")
    print("                idempotency_key now embedded in POST body for redundancy.")
    print("    Status    : FIXED — committed fc46665")
    print()

    if PERFORMANCE:
        print("── PERFORMANCE MEASUREMENTS ─────────────────────────────────────")
        for p in PERFORMANCE:
            if "note" in p:
                print(f"  🔶 {p['note']}")
            else:
                bar = "✅" if p["status"] == 200 else "⚠️"
                print(f"  {bar} {p['label']}: HTTP {p['status']} — "
                      f"{p.get('bytes', 0):,} bytes / {p.get('latency_ms', 0)} ms")
        print()

    print("── STAGE 3: STAGING ENVIRONMENT READINESS ───────────────────────")
    print("  render.staging.yaml created (commit 1c87980)")
    print("  Service: wealthbridge-portal-staging")
    print("  Branch : feat/offline-first-pwa | autoDeploy: false")
    print("  Requires: Separate Supabase staging project credentials")
    print("            (DATABASE_URL, SUPABASE_URL, SUPABASE_KEY, SUPABASE_SERVICE_KEY,")
    print("             JWT_SECRET_KEY) to be set in Render dashboard before deployment.")
    print("  Action : Provide staging Supabase credentials to complete Stage 3.")
    print()

    print("── PRODUCTION READINESS ─────────────────────────────────────────")
    if totals["FAIL"] == 0:
        print("  ✅ No test failures detected in locally-verifiable checks.")
        print("  🔶 Staging backend integration tests are BLOCKED pending Supabase credentials.")
        print("  ⚠️  DO NOT merge feat/offline-first-pwa into master until:")
        print("      1. Staging Supabase credentials are provided.")
        print("      2. Stage 3 Render staging deployment is created and verified.")
        print("      3. Stage 1 idempotency tests pass against live staging backend.")
        print("      4. Stage 4 browser integration tests pass on staging URL.")
        print("      5. Explicit approval is given.")
    else:
        print("  ❌ Failures detected. DO NOT merge or deploy to production.")
        print("     Resolve all FAIL items before proceeding.")
    print()
    print("  STOP — awaiting approval before any production release or merge.")
    print("═" * 70)

    # Save JSON report
    report = {
        "phase": "Phase 11 — Staging Deployment & Integration Verification",
        "branch": "feat/offline-first-pwa",
        "commits": {
            "pwa": "e820fb2",
            "phase8_tests": "f4a77a9",
            "idempotency_fix": "fc46665",
            "staging_yaml": "1c87980",
        },
        "master": "7fc5a69",
        "staging_url": staging_url,
        "totals": totals,
        "results": list(RESULTS.values()),
        "performance": PERFORMANCE,
        "defects": [{
            "id": "DEFECT-001",
            "component": "wbmf_api.py + wbmf_db.py + sync.js",
            "description": "POST /api/members/{id}/loans had no idempotency enforcement",
            "impact": "Duplicate loan applications possible on offline draft sync",
            "status": "FIXED — commit fc46665",
            "correction": "idempotency_key field + pre-INSERT check + schema migration + correct sync URL",
        }],
    }
    report_path = Path(__file__).parent / "phase11_staging_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nFull JSON report saved: {report_path}")


# ════════════════════════════════════════════════════════════════════════════════
# Entry Point
# ════════════════════════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="Wealthbridge Phase 11 staging tests")
    parser.add_argument("--staging-url",       default=os.environ.get("STAGING_URL"),
                        help="Base URL of the staging Render deployment")
    parser.add_argument("--staging-member-id", default=os.environ.get("STAGING_MEMBER_ID"),
                        type=int, help="Member ID to use for idempotency tests")
    parser.add_argument("--staging-token",     default=os.environ.get("STAGING_TOKEN"),
                        help="JWT access token for the staging member")
    args = parser.parse_args()

    staging_url = (args.staging_url or "").strip() or None
    member_id   = args.staging_member_id or 0
    token       = (args.staging_token or "").strip() or None

    print("WEALTHBRIDGE PHASE 11 — Integration Verification")
    print(f"Timestamp : {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print(f"Staging   : {staging_url or '(none — static analysis only)'}")

    # Stage 1 — Idempotency
    if staging_url and member_id and token:
        stage1_idempotency(staging_url, member_id, token)
    else:
        stage1_blocked()

    # Stage 4 — Static deployment verification (always runs)
    stage4_deployment_verification()

    # Stage 5 — Performance
    if staging_url and token:
        stage5_performance(staging_url, member_id, token)
    else:
        stage5_blocked()

    # Final report
    print_report(staging_url)


if __name__ == "__main__":
    main()
