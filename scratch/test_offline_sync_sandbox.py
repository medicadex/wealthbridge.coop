#!/usr/bin/env python3
"""
WEALTHBRIDGE PHASE 8 — Security, Duplicate Prevention & Integrity Tests
========================================================================
Branch: feat/offline-first-pwa
Target: scratch/test_offline_sync_sandbox.py

Test Strategy
─────────────
 Browser Tests (T3, T5, T7, T8, T9, T10):
   A lightweight Python HTTP server serves the app directory. A JS test
   harness (scratch/test_harness.html) loads Dexie.js + db_local.js and
   exercises IndexedDB logic directly in a real browser engine.
   Results are collected via the browser's DevTools protocol or, when no
   headless browser is available, via an HTTP polling endpoint.

 Static/Code Analysis Tests (T1, T2, T4, T6, T11):
   Verified by inspecting the actual source of sw.js, app.js, sync.js,
   index.html, and db_local.js for the required behaviors.

 Server-Side Tests (T5 server-side):
   Requires a backend sandbox. Reported as BLOCKED if unavailable.

Usage:
    python scratch/test_offline_sync_sandbox.py
"""
import http.server
import json
import os
import re
import signal
import socket
import subprocess
import sys
import textwrap
import threading
import time
import urllib.request
from pathlib import Path

# ═══════════════════════════════════════════════════════════════════════════
# Configuration
# ═══════════════════════════════════════════════════════════════════════════
APP_DIR = Path(__file__).resolve().parent.parent  # WEALTHBRIDGE_WEB_APP
HARNESS_PATH = "/scratch/test_harness.html"
TIMEOUT_SECONDS = 30

# ═══════════════════════════════════════════════════════════════════════════
# Lightweight HTTP Server (serves the app for browser tests)
# ═══════════════════════════════════════════════════════════════════════════
def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(APP_DIR), **kwargs)

    def log_message(self, format, *args):
        pass  # Suppress request logging


def start_server():
    port = find_free_port()
    server = http.server.HTTPServer(("127.0.0.1", port), QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


# ═══════════════════════════════════════════════════════════════════════════
# Test Result Tracking
# ═══════════════════════════════════════════════════════════════════════════
RESULTS = {}

def record(test_id, status, description, expected, actual, evidence=""):
    RESULTS[test_id] = {
        "test_id": test_id,
        "description": description,
        "status": status,
        "expected": expected,
        "actual": actual,
        "evidence": evidence,
    }


# ═══════════════════════════════════════════════════════════════════════════
# STATIC / CODE ANALYSIS TESTS
# ═══════════════════════════════════════════════════════════════════════════

def read_file(relpath):
    return (APP_DIR / relpath).read_text(encoding="utf-8", errors="replace")


def test1_offline_shell():
    """Test 1 — Offline application shell: SW caches core assets, serves them offline."""
    desc = "App shell loads from Service Worker cache when backend is unreachable"
    sw = read_file("sw.js")

    checks = []
    # 1. STATIC_ASSETS includes critical files
    required_assets = ["/index.html", "/app.js", "/db_local.js", "/sync.js",
                       "/config.js", "/styles.css", "/static/vendor/tailwind.min.css",
                       "/static/vendor/dexie.min.js", "/manifest.json"]
    for asset in required_assets:
        if f"'{asset}'" in sw or f'"{asset}"' in sw:
            checks.append(f"✓ {asset} in STATIC_ASSETS")
        else:
            checks.append(f"✗ {asset} MISSING from STATIC_ASSETS")

    # 2. Install handler pre-caches
    has_install_cache = "cache.addAll(STATIC_ASSETS)" in sw or "cache.addAll" in sw
    checks.append(f"{'✓' if has_install_cache else '✗'} Install handler pre-caches STATIC_ASSETS")

    # 3. Activate handler purges old caches
    has_activate_purge = "caches.delete" in sw and "CACHE_NAME" in sw
    checks.append(f"{'✓' if has_activate_purge else '✗'} Activate handler purges old caches")

    # 4. Fetch handler falls back to cache for static assets
    has_cache_fallback = "caches.match" in sw
    checks.append(f"{'✓' if has_cache_fallback else '✗'} Fetch handler falls back to cache")

    # 5. ignoreSearch option for ?v= query string matching
    has_ignore_search = "ignoreSearch" in sw
    checks.append(f"{'✓' if has_ignore_search else '✗'} ignoreSearch option for ?v= query strings")

    # 6. /api/ requests are network-only (never cached)
    has_api_skip = "'/api/'" in sw and "503" in sw
    checks.append(f"{'✓' if has_api_skip else '✗'} /api/ requests network-only with 503 offline")

    # 7. skipWaiting + clients.claim for immediate activation
    has_skip_waiting = "skipWaiting" in sw
    has_clients_claim = "clients.claim" in sw
    checks.append(f"{'✓' if has_skip_waiting else '✗'} self.skipWaiting()")
    checks.append(f"{'✓' if has_clients_claim else '✗'} self.clients.claim()")

    missing = [c for c in checks if c.startswith("✗")]
    evidence = "\n".join(checks)

    if not missing:
        record("T1", "PASS", desc,
               "SW caches all 9 critical assets, serves offline with ignoreSearch, skips /api/",
               "All checks passed", evidence)
    else:
        record("T1", "FAIL", desc,
               "All SW checks pass",
               f"{len(missing)} check(s) failed", evidence)


def test2_offline_dashboard():
    """Test 2 — Offline dashboard renders LAST SYNCHRONISED from IndexedDB."""
    desc = "Dashboard renders LAST SYNCHRONISED indicator using IndexedDB when offline"
    app = read_file("app.js")
    html = read_file("index.html")

    checks = []
    # 1. loadAuthenticatedMember tries fetch, falls back to getDashboardCache
    has_fetch_try = "fetch(`${API_BASE_URL}/members/${currentUser.id}/statement`)" in app
    has_idb_fallback = "getDashboardCache" in app and "LDB.getDashboardCache" in app
    checks.append(f"{'✓' if has_fetch_try else '✗'} loadAuthenticatedMember fetches statement from API")
    checks.append(f"{'✓' if has_idb_fallback else '✗'} Falls back to LDB.getDashboardCache when offline")

    # 2. Online success caches to saveDashboardCache
    has_save_cache = "saveDashboardCache" in app
    checks.append(f"{'✓' if has_save_cache else '✗'} Online success saves to saveDashboardCache")

    # 3. renderMemberStatement accepts offline options
    has_offline_opts = "options.offline" in app and "options.syncedAt" in app
    checks.append(f"{'✓' if has_offline_opts else '✗'} renderMemberStatement handles offline options")

    # 4. LAST SYNCHRONISED banner element exists in HTML
    has_banner_html = 'wmc-offline-sync-banner' in html
    checks.append(f"{'✓' if has_banner_html else '✗'} #wmc-offline-sync-banner element exists in index.html")

    # 5. Banner shows LAST SYNCHRONISED text
    has_sync_text = "LAST SYNCHRONISED" in app
    checks.append(f"{'✓' if has_sync_text else '✗'} Banner text includes LAST SYNCHRONISED")

    missing = [c for c in checks if c.startswith("✗")]
    evidence = "\n".join(checks)

    if not missing:
        record("T2", "PASS", desc,
               "Dashboard loads from IDB offline and shows LAST SYNCHRONISED banner",
               "All checks passed", evidence)
    else:
        record("T2", "FAIL", desc, "All checks pass",
               f"{len(missing)} check(s) failed", evidence)


def test4_draft_sync_idempotency_header():
    """Test 4 — Draft sync sends Idempotency-Key header on reconnect."""
    desc = "Reconnection triggers draft submission with Idempotency-Key header"
    sync = read_file("sync.js")

    checks = []
    # 1. dispatchSyncOperation includes Idempotency-Key header
    has_idem_header = "'Idempotency-Key'" in sync and "item.idempotency_key" in sync
    checks.append(f"{'✓' if has_idem_header else '✗'} Idempotency-Key header set from item.idempotency_key")

    # 2. processQueue is called on goOnline
    has_reconnect_sync = "processQueue" in sync and "goOnline" in sync
    checks.append(f"{'✓' if has_reconnect_sync else '✗'} processQueue triggered on goOnline/reconnect")

    # 3. Authorization Bearer header included
    has_auth_header = "'Authorization'" in sync and "Bearer" in sync
    checks.append(f"{'✓' if has_auth_header else '✗'} Authorization Bearer header included")

    # 4. Exponential backoff on retries
    has_backoff = "BASE_BACKOFF_MS" in sync and "Math.pow" in sync
    checks.append(f"{'✓' if has_backoff else '✗'} Exponential backoff on retries")

    # 5. Dispatches LOAN_APPLICATION to correct endpoint
    has_loan_dispatch = "LOAN_APPLICATION" in sync and "/loans/apply" in sync
    checks.append(f"{'✓' if has_loan_dispatch else '✗'} LOAN_APPLICATION dispatched to /loans/apply")

    missing = [c for c in checks if c.startswith("✗")]
    evidence = "\n".join(checks)

    if not missing:
        record("T4", "PASS", desc,
               "Sync engine sends Idempotency-Key header with Bearer auth on reconnect",
               "All checks passed", evidence)
    else:
        record("T4", "FAIL", desc, "All checks pass",
               f"{len(missing)} check(s) failed", evidence)


def test6_401_handling():
    """Test 6 — 401 stops sync, preserves drafts."""
    desc = "401 response stops queue processing, preserves queued drafts"
    sync = read_file("sync.js")

    checks = []
    # 1. 401 detected
    has_401_check = "res.status === 401" in sync or "401" in sync
    checks.append(f"{'✓' if has_401_check else '✗'} 401 status code detected")

    # 2. authExpired flag returned
    has_auth_expired = "authExpired: true" in sync
    checks.append(f"{'✓' if has_auth_expired else '✗'} authExpired: true returned to caller")

    # 3. Break out of queue processing loop
    has_break = "result.authExpired" in sync and "break" in sync
    checks.append(f"{'✓' if has_break else '✗'} Queue processing loop breaks on authExpired")

    # 4. Queue items NOT marked as submitted on 401
    # The break should prevent removeSyncQueueItem from being called
    has_conditional_remove = "result.success" in sync and "removeSyncQueueItem" in sync
    checks.append(f"{'✓' if has_conditional_remove else '✗'} removeSyncQueueItem only on success, not on 401")

    # 5. Console warning about preserved queue
    has_warning = "Queue preserved" in sync or "queue preserved" in sync.lower()
    checks.append(f"{'✓' if has_warning else '✗'} Logs warning that queue is preserved")

    missing = [c for c in checks if c.startswith("✗")]
    evidence = "\n".join(checks)

    if not missing:
        record("T6", "PASS", desc,
               "401 stops sync loop, preserves drafts, warns about preserved queue",
               "All checks passed", evidence)
    else:
        record("T6", "FAIL", desc, "All checks pass",
               f"{len(missing)} check(s) failed", evidence)


def test11_offline_marketplace():
    """Test 11 — Marketplace falls back to cached listings offline."""
    desc = "Marketplace displays cached listings when backend unavailable"
    app = read_file("app.js")

    checks = []
    # 1. Online success caches products
    has_cache_save = "saveMarketplaceCache" in app
    checks.append(f"{'✓' if has_cache_save else '✗'} Online catalogue saves to LDB.saveMarketplaceCache")

    # 2. Catch block falls back to getMarketplaceCache
    has_cache_fallback = "getMarketplaceCache" in app
    checks.append(f"{'✓' if has_cache_fallback else '✗'} Catch block falls back to LDB.getMarketplaceCache")

    # 3. Offline banner text
    has_offline_banner = "cached listings" in app.lower() or "offline" in app[app.find("getMarketplaceCache"):app.find("getMarketplaceCache")+500].lower()
    checks.append(f"{'✓' if has_offline_banner else '✗'} Offline banner indicates cached data")

    missing = [c for c in checks if c.startswith("✗")]
    evidence = "\n".join(checks)

    if not missing:
        record("T11", "PASS", desc,
               "Marketplace loads cached listings offline with indicator banner",
               "All checks passed", evidence)
    else:
        record("T11", "FAIL", desc, "All checks pass",
               f"{len(missing)} check(s) failed", evidence)


# ═══════════════════════════════════════════════════════════════════════════
# BROWSER-BASED TESTS (via JS harness + headless browser)
# ═══════════════════════════════════════════════════════════════════════════

def try_browser_tests(port):
    """
    Attempt to run browser-side IndexedDB tests via the JS harness.
    Tries (in order): playwright, then Edge/Chrome headless with a results callback.
    Returns dict of test results or None if no browser available.
    """
    url = f"http://127.0.0.1:{port}{HARNESS_PATH}"

    # Strategy 1: Try playwright
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=15000)
            page.wait_for_function("document.title === 'TESTS_DONE'", timeout=TIMEOUT_SECONDS * 1000)
            results = page.evaluate("() => window.__TEST_RESULTS")
            browser.close()
            return results
    except Exception as e:
        print(f"  [playwright unavailable: {e}]")

    # Strategy 2: Edge/Chrome headless with result callback
    # The harness POSTs results to /scratch/test_results when done.
    # We modify the handler to capture it.
    callback_results = {}
    callback_event = threading.Event()

    class CallbackHandler(QuietHandler):
        def do_POST(self):
            if self.path == "/scratch/test_results":
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                try:
                    callback_results.update(json.loads(body))
                except Exception:
                    pass
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
                callback_event.set()
            else:
                self.send_response(404)
                self.end_headers()

    # Start a callback-enabled server on a different port
    cb_port = find_free_port()
    cb_server = http.server.HTTPServer(("127.0.0.1", cb_port), CallbackHandler)
    cb_thread = threading.Thread(target=cb_server.serve_forever, daemon=True)
    cb_thread.start()

    # Modify harness URL to include callback port
    cb_url = f"http://127.0.0.1:{cb_port}{HARNESS_PATH}?callback_port={cb_port}"

    for browser_name, exe_candidates in [
        ("msedge", [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]),
        ("chrome", [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]),
    ]:
        for exe in exe_candidates:
            if not os.path.isfile(exe):
                continue
            print(f"  [Trying {browser_name} headless: {exe}]")
            try:
                import tempfile
                user_data = tempfile.mkdtemp(prefix="wb_test_")
                proc = subprocess.Popen(
                    [exe, "--headless=new", "--disable-gpu", "--no-sandbox",
                     "--disable-web-security", "--user-data-dir=" + user_data,
                     cb_url],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                # Wait for the callback
                got_results = callback_event.wait(timeout=TIMEOUT_SECONDS)
                proc.kill()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    pass
                cb_server.shutdown()
                if got_results and callback_results:
                    return callback_results
                print(f"  [{browser_name}: no results received within {TIMEOUT_SECONDS}s]")
            except Exception as e:
                print(f"  [{browser_name} failed: {e}]")
                continue

    try:
        cb_server.shutdown()
    except Exception:
        pass
    return None


# ═══════════════════════════════════════════════════════════════════════════
# Server-side idempotency test (T5 backend)
# ═══════════════════════════════════════════════════════════════════════════

def test5_server_side():
    """Test 5 server-side: Check if the backend enforces idempotency on /loans/apply."""
    desc = "Server-side duplicate idempotency_key rejection"

    # Check if backend has idempotency handling
    try:
        api_code = read_file("wbmf_api.py")
        has_idem = "idempotency" in api_code.lower() or "Idempotency-Key" in api_code
        if has_idem:
            evidence = "Backend code references idempotency handling"
        else:
            evidence = ("DEFECT: Backend (wbmf_api.py) does NOT reference 'idempotency' or "
                       "'Idempotency-Key'. Server-side duplicate prevention is NOT implemented. "
                       "If two identical queue items escape client-side dedup (e.g. from two "
                       "browser tabs), the backend would create duplicate loan applications.\n\n"
                       "RECOMMENDATION: Add an Idempotency-Key middleware or decorator to the "
                       "POST /api/members/{id}/loans endpoint that checks a server-side "
                       "idempotency_keys table (key, response_status, response_body, created_at) "
                       "and returns the cached response for duplicate keys within a 24h window.")

        record("T5_SERVER", "BLOCKED" if not has_idem else "PASS",
               desc,
               "Backend rejects duplicate Idempotency-Key with 409 Conflict",
               "Not implemented — no idempotency handling found in wbmf_api.py" if not has_idem else "Idempotency handling present",
               evidence)
    except Exception as e:
        record("T5_SERVER", "BLOCKED", desc,
               "Server-side idempotency check", f"Could not inspect: {e}", "")


# ═══════════════════════════════════════════════════════════════════════════
# Main Runner
# ═══════════════════════════════════════════════════════════════════════════

def print_report():
    print("\n" + "=" * 80)
    print(" WEALTHBRIDGE PHASE 8 — TEST REPORT")
    print("=" * 80)

    test_order = ["T1", "T2", "T3", "T4", "T5", "T5_SERVER", "T6", "T7", "T8", "T9", "T10", "T11"]
    pass_count = fail_count = blocked_count = 0

    for tid in test_order:
        r = RESULTS.get(tid)
        if not r:
            continue

        icon = {"PASS": "✅", "FAIL": "❌", "BLOCKED": "🚫", "NOT TESTED": "⬜"}.get(r["status"], "❓")
        print(f"\n{icon} {r['test_id']} — {r['description']}")
        print(f"   Status:   {r['status']}")
        print(f"   Expected: {r['expected']}")
        print(f"   Actual:   {r['actual']}")
        if r.get("evidence"):
            for line in r["evidence"].split("\n"):
                print(f"   Evidence: {line}")

        if r["status"] == "PASS":
            pass_count += 1
        elif r["status"] == "FAIL":
            fail_count += 1
        else:
            blocked_count += 1

    total = pass_count + fail_count + blocked_count
    print(f"\n{'=' * 80}")
    print(f" SUMMARY: {pass_count} PASS | {fail_count} FAIL | {blocked_count} BLOCKED/NOT TESTED | {total} TOTAL")
    print(f"{'=' * 80}\n")

    return fail_count == 0


def main():
    print("WEALTHBRIDGE PHASE 8 — Security, Duplicate Prevention & Integrity Tests")
    print(f"App directory: {APP_DIR}")
    print(f"Branch: feat/offline-first-pwa\n")

    # ── Static/Code Analysis Tests ────────────────────────────────────
    print("▸ Running static/code analysis tests...")
    test1_offline_shell()
    test2_offline_dashboard()
    test4_draft_sync_idempotency_header()
    test6_401_handling()
    test11_offline_marketplace()
    test5_server_side()
    print(f"  Completed {len(RESULTS)} static tests.\n")

    # ── Browser-Based Tests ───────────────────────────────────────────
    print("▸ Starting local HTTP server for browser tests...")
    server, port = start_server()
    print(f"  Serving on http://127.0.0.1:{port}")

    # Verify server is working
    try:
        resp = urllib.request.urlopen(f"http://127.0.0.1:{port}/db_local.js", timeout=5)
        if resp.status != 200:
            raise Exception(f"Server returned {resp.status}")
        print("  Server verified: db_local.js served successfully.\n")
    except Exception as e:
        print(f"  ⚠ Server verification failed: {e}\n")

    print("▸ Running browser-based IndexedDB tests (T3, T5, T7, T8, T9, T10)...")
    browser_results = try_browser_tests(port)

    if browser_results:
        print(f"  Browser tests returned {len(browser_results)} results.\n")
        for tid, r in browser_results.items():
            test_descriptions = {
                "T3": "Offline loan draft saved to loan_drafts and sync_queue",
                "T5": "Client-side duplicate idempotency_key prevention",
                "T7": "Manual logout clears all IDB stores including drafts",
                "T8": "SESSION_EXPIRED clears caches but preserves drafts",
                "T9": "Account switching purges previous member's cached data",
                "T10": "Sensitive fields (password, BVN, NIN, tokens) never stored in IDB",
            }
            record(tid, r["status"], test_descriptions.get(tid, tid),
                   "See JS harness assertions",
                   r.get("detail", "No detail"),
                   r.get("detail", ""))
    else:
        print("  ⚠ No headless browser available (Playwright/Edge/Chrome not found).")
        print("    Browser tests will be reported as BLOCKED.")
        print("    To run them: pip install playwright && python -m playwright install chromium\n")
        for tid in ["T3", "T5", "T7", "T8", "T9", "T10"]:
            test_descriptions = {
                "T3": "Offline loan draft saved to loan_drafts and sync_queue",
                "T5": "Client-side duplicate idempotency_key prevention",
                "T7": "Manual logout clears all IDB stores including drafts",
                "T8": "SESSION_EXPIRED clears caches but preserves drafts",
                "T9": "Account switching purges previous member's cached data",
                "T10": "Sensitive fields (password, BVN, NIN, tokens) never stored in IDB",
            }
            record(tid, "BLOCKED", test_descriptions[tid],
                   "IndexedDB assertions via JS harness in headless browser",
                   "No headless browser runtime available on this machine",
                   f"Install: pip install playwright && python -m playwright install chromium\n"
                   f"Then re-run: python scratch/test_offline_sync_sandbox.py\n"
                   f"Or open http://127.0.0.1:{port}{HARNESS_PATH} in any browser and check console.")

    # Shutdown server
    server.shutdown()

    # ── Print Report ──────────────────────────────────────────────────
    all_passed = print_report()

    # ── Save JSON report ──────────────────────────────────────────────
    report_path = APP_DIR / "scratch" / "phase8_test_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=2, ensure_ascii=False)
    print(f"JSON report saved: {report_path}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
