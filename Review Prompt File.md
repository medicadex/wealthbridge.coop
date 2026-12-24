# Review Prompt File

> **Workspace:** c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP

---

**User**

`/c:/Users/Qadebowale/Desktop/The Official Corporators/WEALTHBRIDGE_WEB_APP/prompt.txt`
proceed?

**Assistant**

I'll begin with Stage 1: project discovery and architecture mapping. Let me first explore the actual repository structure.

Large codebase. Let me get the layout and sizes, and read the key entry points.

The size command returned nothing. Let me retry and read the main entry point.

Terminal output capture is empty in this environment, so I'll rely on Read/Grep/Glob. Let me map the API surface, database schema, and frontend in parallel.

This is a large, production-bound codebase (227+ API routes in [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py), a full SPA, ~20 test modules, multiple payment integrations). Before touching code I'll complete Stage 1 discovery. Let me set up the plan and launch parallel discovery.

I'll systematically audit all the third-party integrations and service modules. Let me start by finding all the relevant files.

I'll conduct a thorough audit of the data layer and database security. Let me start by locating all the relevant files and reading them in parallel.

I'll conduct a thorough audit of the authentication, authorization, and session security of this FastAPI application. Let me start by reading the key files and searching for relevant patterns.

I'll conduct a thorough audit of the frontend codebase. Let me start by exploring the structure and reading all relevant files in parallel.

Good, all three files exist. Let me start reading the main app file and searching for key authentication patterns in parallel.


Now let me read all the key frontend files in parallel. Since these files may be large, I'll start with reading them and use grep for targeted searches.


Good, all files are located. Let me now read the key files in parallel to start the audit.


Now let me find the firestore marketplace file and read all the key service files in parallel:


Now let me read the key sections in detail - the authentication mechanism, session management, and authorization code:



The wbmf_db.py file is large (830KB). Let me read it in chunks and also read the SQL schema files and firestore files in parallel.


Now let me read the rest of index.html and app.js, which are likely large files. Let me also do targeted grep searches in parallel.



Now let me read the remaining files - the PDF services, marketplace files, and find the webhook handling in wbmf_api.py:


Now let me read more sections - the password reset, change password, and more authorization details:



Now let me continue reading the wbmf_db.py file to understand the data access patterns, connection configuration, and SQL injection risks. Let me also read the remaining firestore files and the supabase_full_migration.sql.



Now let me find the webhook handling in wbmf_api.py and the marketplace files:



Let me get more details. I need to see the page/section structure of index.html more completely, check for more innerHTML/XSS patterns, look at the auth fetch wrapper, and find hardcoded secrets.


Now let me search for more routes and admin user password reset, plus look at the marketplace API and exception handlers:





Let me read the webhook handler in detail and the marketplace settlement code:



Let me continue reading more of wbmf_db.py to understand the connection configuration and look for SQL injection patterns more carefully.




Now let me get the remaining details - check for XSS patterns that might miss escapeHTML, look at the overall file sizes, check for hardcoded secrets, and look at specific role-gating patterns.



Let me now read more critical sections - the admin user reset password, treasury/accounting/dividend routes for auth checks, and the marketplace API:








Now let me dig deeper into the settlement code and the Firestore marketplace settlement implementation, plus check for VerifyMe integration and idempotency:



Let me now look at specific SQL injection patterns more carefully and also read the remaining firestore files and the supabase_full_migration.sql for RLS details.



Now let me look at the marketplace API, search for hardcoded secrets, and check more routes for authorization gaps:










Let me get a few more details - the total line count of files, some specific XSS patterns with unescaped data, and the Firebase config in index.html.





Now let me check for more SQL injection patterns and look at the supabase_full_migration.sql and the remaining firestore transaction patterns.





Now let me read the VerifyMe integration and the settlement idempotency details, plus check for `record_squad_webhook_credit` for idempotency:





Let me now read the is_admin_management_authorized function, loan routes, exit-request routes, and more marketplace routes:















Let me read more marketplace routes for auth checks and look at the db authenticate_user function:

















Now let me read the `record_squad_webhook_credit` function to check idempotency and whether it re-verifies:






Let me check a few more things - the token in URL query parameters (potential leak), the `_app_head.js` file, and verify some specific XSS patterns.



Let me check a few more critical areas: the SQL injection risk in dynamic WHERE clauses, the `updates` pattern for dynamic column updates, and the `active_flag` pattern. Also let me check the supabase_full_migration.sql for RLS policies.






Let me read the authenticate_user, get_member_authorization_context, and change_password functions from the DB layer:




















Now let me check for the Firestore marketplace GL posting function and also look for any path traversal issues in upload handling:







Let me get a few final details - the `_app_head.js` file (in parts), and check for the `onclick` handler with member data injection pattern.





Let me also check the remaining tables in the MySQL schema and look for any additional tables not yet covered, plus check the `scratch/stored_procedures_pg_stubs.sql` file.







Now let me check for more security issues - the `/api/config` endpoint, the register endpoint, and look at the `_is_marketplace_admin` function:






















Now I have enough data to compile a comprehensive report. Let me do one final check on the `_app_head.js` size and the `sessionStorage` usage.



Let me read the upload endpoint and the Firestore GL posting function:










Now let me check the `_is_marketplace_admin` function and look for the `ensure_super_admin_exists` function and any hardcoded admin credentials:



























Let me check a few more critical areas: the `record_direct_member_credit` and `record_direct_member_debit` functions for transaction handling, the `_reverse_transaction_balance_with_cursor` for concurrency, and the `allocate_floating_suspense_deposit` function.








Let me check those document.write usages and the sessionStorage line context.



Let me read the `ensure_super_admin_exists` function and look at the squad webhook (which should be unauthenticated):

































Now let me check for the Squad verify_transaction fallback behavior (it returns verified=True on exception), and also look at the `_ensure_settlement` function and check for any eval/exec in statement_parser:












Let me check a few more critical details: the `distribute_payment_by_advice` function for transaction handling, the `floating_suspense_deposits` table, and look at the `format_strings` SQL injection pattern.










Let me read the `_ensure_settlement` function and also check for the `_compute_settlement_amounts` function:














I now have comprehensive data to compile the full audit report. Here is the structured report:

---

# FRONTEND SECURITY AUDIT REPORT
## Wealthbridge Multipurpose Cooperative Society (WMC) Web App

**Audit scope:** Frontend only (index.html, app.js, config.js, sync.js, db_local.js, sw.js, manifest.json, styles.css)
**Files examined:** All listed frontend files read via Read/Grep/Glob.

---

## 1. OVERALL STRUCTURE OF index.html

**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\index.html`
**Approximate size:** ~7,620 lines (very large single-file SPA).

**Architecture:** Single-page application with show/hide sections driven by hash-based routing.

### Main top-level views:
- **Public landing view** (`id="public-landing-view"`) — unauthenticated marketing/landing page.
- **App workspace view** (`id="app-workspace-view"`) — authenticated dashboard area.

### Page sections (8 authenticated "pages") toggled via `class="workspace-page hidden"` + hash routing:

| Section ID | Line | Feature |
|---|---|---|
| `page-dashboard` | 2367 | Member Dashboard (overview, balances, transactions) |
| `page-dues` | 2696 | Dues & Payments (contributions, payment advices) |
| `page-targets` | 3067 | Target Savings (personal, group, open groups — 3 subtabs) |
| `page-loans` | 3180 | Loans & Welfare (active, archived, all — 3 subtabs) |
| `page-health` | 3304 | Financial Health & Net Worth |
| `page-profile` | 3419 | My Profile & Verification (KYC, biodata, ID card) |
| `page-marketplace` | 3707 | Marketplace (browse, stores, orders, seller tools) |
| `page-executive` | 4322 | Executive Desks (admin/management console) |

### Executive desk sub-sections (5 desks, each with multiple subtabs):
Defined in `app.js` lines 4-50 and `_app_head.js` lines 4-50:
- **members** — Member Registry, Admissions & KYC Queue, Exits & Settlement
- **treasury** — Finance Desk, Payments Desk, Bank Reconciliation
- **credit** — Loans & Appeals, Target Savings Desk
- **accounting** — General Ledger, Audit Trail, Dividends & Surplus, Reports & Backups
- **governance** — President & Board, RBAC & Roles, System Config

### Routing mechanism:
Hash-based (`window.location.hash`) with `handleRoute()` at app.js:1732. Valid routes defined at app.js:1718:
```js
const VALID_ROUTES = ["landing", "dashboard", "dues", "targets", "loans", "health", "profile", "executive", "marketplace"];
```
Pages are shown/hidden via `classList.add("hidden")` / `classList.remove("hidden")` at app.js:1791-1802.

---

## 2. BACKEND COMMUNICATION & AUTH TOKEN STORAGE

### Fetch wrapper
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\app.js`

The global `window.fetch` is monkey-patched at **line 104** to automatically inject Authorization headers for API requests:
```js
// app.js:104-134
window.fetch = async (resource, options = {}) => {
  const url = typeof resource === "string" ? resource : ...;
  const isApiRequest = typeof url === "string" && (url.startsWith(API_BASE_URL) || url.startsWith("/api/"));
  const isPublicAuthRequest = ... url.endsWith("/auth/login") || url.endsWith("/register");
  const token = localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token");
  ...
  if (isApiRequest && !isPublicAuthRequest && token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  ...
  if (response.status === 401 && isApiRequest && !isPublicAuthRequest) {
    handleLogout(false, "SESSION_EXPIRED");
  }
};
```

There is also a secondary helper `authenticatedFetch()` at **line 143** and `getAuthHeaders()` at **line 136**.

### Base URL
**app.js:86:**
```js
const API_BASE_URL = window.API_BASE_URL || (window.location.protocol.startsWith('http') ? window.location.origin + "/api" : "http://127.0.0.1:8088/api");
```
Falls back to `http://127.0.0.1:8088/api` for file:// protocol (local dev).

### Auth token storage — localStorage
The token is stored in **`localStorage`** under multiple key names. This is the primary auth mechanism.

**Token storage locations (all in localStorage):**
- `wmc_token` — primary token key (app.js:1537, set on login)
- `token` — legacy/compatibility key
- `wbmf_session_token` — legacy Firebase/session token key

**Representative lines:**
- app.js:108 — read on every fetch: `localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token")`
- app.js:1537 — set on login: `localStorage.setItem("wmc_token", data.token);`
- app.js:1679-1682 — cleared on logout:
  ```js
  localStorage.removeItem("wmc_token");
  localStorage.removeItem("token");
  localStorage.removeItem("wbmf_session_token");
  ```
- sync.js:211 — sync engine reads: `localStorage.getItem('wmc_token') || localStorage.getItem('token')`

### PII / user object in localStorage
The full `currentUser` object is serialized and stored in localStorage:
- app.js:1536: `localStorage.setItem("wmc_user", JSON.stringify(currentUser));`
- app.js:1164: `const saved = localStorage.getItem("wmc_user");`
- app.js:1678: `localStorage.removeItem("wmc_user");`

The `currentUser` object contains PII: member_code, full_name, email, phone, membership_tier, status, primary_role, is_executive, is_admin_only, registration_fee_paid, etc. (confirmed from sanitizeProfile in db_local.js:95-108 and usage throughout app.js).

### sessionStorage usage
Only **one** reference found at app.js:21640:
```js
"Authorization": `Bearer ${sessionStorage.getItem("wmc_token") || localStorage.getItem("wmc_token") || ""}`
```
This is in the `updatePreferredSavings()` function — it checks sessionStorage first, but the token is never written to sessionStorage anywhere in the codebase (only localStorage). This appears to be a vestigial/inconsistent pattern.

### Token in URL query parameters (security concern)
The auth token is passed as a URL query parameter for PDF/Excel downloads, which leaks it into browser history, server logs, and Referer headers:
- app.js:13605: `const url = `${API_BASE_URL}/loans/${loanId}/offer-schedule/pdf?token=${encodeURIComponent(token)}`;`
- app.js:22214: `if (token) queryParts.push("token=" + encodeURIComponent(token));`
- app.js:22252: `var url = API_BASE_URL + "/reports/ACCOUNTING_PACK/excel?...&token=" + encodeURIComponent(token) : ""`

### Inactivity / auto-logout
A `WMCInactivityManager` class exists at app.js:686 with a 15-minute timeout (line 689) and 60-second countdown warning. It calls `handleLogout(false, "INACTIVITY")` at line 948.

---

## 3. CLIENT-SIDE AUTHORIZATION / ROLE GATING

Role-based visibility is enforced entirely client-side by checking properties on the `currentUser` object stored in localStorage. These are UI-level controls only — not security controls.

### Key role-gating locations:

**Route guards (app.js:1742-1756):**
- Line 1742: Executives/admins are redirected away from member pages to `/executive`
- Line 1747: Users with unpaid registration fee are blocked from financial pages
- Line 1752: Non-executive users are blocked from `/executive` route with `alert("Access Denied...")`

**Sidebar/nav visibility (app.js:1274-1313):**
- Line 1274: `const isExecutiveUser = Boolean(currentUser && (currentUser.is_admin_only || currentUser.is_executive));`
- Lines 1283-1303: Executive desk sidebar tabs are shown/hidden based on `authorizedDesks` array from `currentUser.authorized_desks` or `ROLE_DESK_ENTITLEMENTS[pRole]`

**Role desk entitlements map (app.js:54-65 / _app_head.js:54-65):**
```js
var ROLE_DESK_ENTITLEMENTS = {
  SUPER_ADMIN: ["members", "treasury", "credit", "accounting", "governance"],
  PRESIDENT: ["governance", "credit", "members", "treasury"],
  GENERAL_SECRETARY: ["members"],
  FINANCIAL_SECRETARY: ["treasury", "accounting"],
  TREASURER: ["treasury", "accounting"],
  LEGAL_COMPLIANCE_LEAD: ["governance", "credit"],
  INTERNAL_AUDITOR: ["accounting", "treasury"],
  CREDIT_OFFICER: ["credit", "members"],
  TECHNOLOGY_SYSTEMS_LEAD: ["governance", "members", "treasury", "credit", "accounting"],
  MEMBER: []
};
```

**Other role-conditional UI elements:**
- app.js:1101 — executive features shown if `currentUser.is_executive || currentUser.is_admin_only`
- app.js:1220-1231 — role badge text/styling varies by role
- app.js:1319 — ID card approval check: `["ACTIVE", "SYSTEM_ADMINISTRATOR"].includes(currentUser.membership_status) || currentUser.is_executive`
- app.js:1989 — same approval gate for profile ID section
- app.js:2266 — `if (!currentUser || !currentUser.is_executive) return;` (executive-only function)
- app.js:4952-4954 — marketplace admin access gated by role
- app.js:8845 — conditional executive features
- app.js:19501 — RBAC management: `canManage = currentUser.is_admin_only || roles.includes('SUPER_ADMIN'/'PRESIDENT'/'TECHNOLOGY_SYSTEMS_LEAD') || permissions.includes('manage_admin_users')`

**Hardcoded default password (security concern):**
- app.js:1591: `function quickLoginAs(memberCode, password = "Wealthbridge@2026")`
- app.js:2737: Reset password button title reveals default: `"Reset Password to Default (Wealthbridge@2026)"`
- app.js:2831: Default password shown in alert after member creation
- app.js:8684: `const password = rawPass || "Wealthbridge@2026";`
- index.html:126: Initial default password documented in HTML: `Wealthbridge@2026`

---

## 4. XSS VULNERABILITY ASSESSMENT

### Sanitization function
An `escapeHTML()` function exists at app.js:91-99 / _app_head.js:91-99:
```js
function escapeHTML(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
```

It is used extensively in the marketplace module (lines 5000+) but **not consistently** across all innerHTML usages.

### `innerHTML` usage count: 100+ occurrences found (grep returned 100-line head limit).

### Unsafe innerHTML patterns (no escapeHTML on user/server data):

**Member management table (app.js:2664-2743) — CRITICAL:**
The `renderMembersManagementTable()` function renders member data directly into innerHTML without escaping:
- Line 2673: `${m.member_code}` — unescaped
- Line 2681: `${m.full_name}` — unescaped
- Line 2683: `${m.gender || 'MALE'}`, `${m.marital_status || 'SINGLE'}` — unescaped
- Line 2684: `${m.employer_or_business_name}` — unescaped
- Line 2690: `${m.email}` — unescaped
- Line 2691: `${m.phone}` — unescaped
- Line 2697: `${m.contribution_tier || 'STANDARD'}` — unescaped
- Line 2701: `${m.membership_status}` — unescaped
- Line 2715: `${m.identification_number ? ... 'NIN Verified' ...}` — partially unescaped

**Legacy secretariat table (app.js:2624-2641):**
- Line 2626: `${m.member_code}` — unescaped
- Line 2627: `${m.full_name}` — unescaped
- Line 2630: `${m.executive_portfolio.replace(/_/g, " ")}` — unescaped
- Line 2637: `${m.membership_status}` — unescaped

**KYC/Admissions queue table (app.js:2336-2383 area):**
- Line 2345: `onclick="openViewReceiptModal('${m.registration_receipt_url}', ...)"` — unescaped string interpolation into onclick handler (DOM XSS via attribute injection)

**Reset password button onclick (app.js:2737):**
```js
onclick="openAdminResetPasswordModal(${m.id}, '${m.member_code}', '${(m.full_name || '').replace(/'/g, "\\'")}')"
```
Only single quotes are escaped; other HTML injection vectors remain.

**Remittance info bar (app.js:14459):**
```js
infoEl.innerHTML = `Tier: <strong>${data.member.tier}</strong> &bull; Status: <strong>${data.member.status}</strong> &bull; ${regBadge}`;
```
`data.member.tier` and `data.member.status` are unescaped.

**Error messages injected into innerHTML:**
- app.js:3126: `tbody.innerHTML = `... Failed to load parameters: ${err.message}...`` — err.message unescaped
- app.js:3790: same pattern with `err.message`
- app.js:4099: same pattern
- app.js:4478: same pattern
- app.js:15325, 15543, 16107, 16248, 16598, 16731, 16923, 17331, 17371, 17656, 18144, 18335, 19326, 19492 — all use `err.message` directly in innerHTML

**`document.write` usage (app.js:18555, 18641, 18732):**
Three instances in popup/preview window functions. They do use basic sanitization for the title (`safeTitle` with `<`/`>` replaced, `escapeHtml(title)` in one case), but the overall pattern is risky.

**`insertAdjacentHTML`:** Not found in app.js or index.html.

**Marketplace module:** Generally well-sanitized with `escapeHTML()` throughout (lines 5000-7500+), but the admin/member management sections are not.

---

## 5. PWA SETUP (sw.js + manifest.json)

### manifest.json
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\manifest.json`
- Standard PWA manifest with `display: standalone`, `start_url: "/"`, `scope: "/"`
- Icons: 192px, 512px PNG + SVG (both maskable and non-maskable)
- Categories: finance, productivity, business
- No sensitive data in manifest

### Service Worker (sw.js)
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\sw.js`
**Cache name:** `wealthbridge-v5` (line 1)

**Pre-cached static assets (lines 2-17):**
Only static shell assets: index.html, app.js, db_local.js, sync.js, config.js, styles.css, vendor CSS/JS, icons, manifest.json. No API responses.

**Cache strategy:**
- **Install** (line 20): Pre-cache all static assets with `cache.addAll()`. `self.skipWaiting()` activates immediately.
- **Activate** (line 28): Purge old caches with different names. `self.clients.claim()` takes control immediately.
- **Fetch** (line 42):
  - Only handles GET requests (line 43)
  - Skips cross-origin requests (line 48) — CDN/Firebase requests go directly to network
  - **API paths (`/api/`) and uploads (`/uploads/`) are explicitly NOT cached** (lines 51-67): Network-Only with a custom 503 JSON offline fallback
  - Static assets: Network-First with cache fallback, ignoring query strings (lines 70-91)

**Security assessment:** The service worker correctly avoids caching API responses containing sensitive financial data. The `/api/` and `/uploads/` paths are explicitly excluded from caching. No sensitive data leakage via SW cache observed.

---

## 6. OFFLINE SYNC (sync.js + db_local.js)

### db_local.js (IndexedDB via Dexie.js)
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\db_local.js`
**Database name:** `wealthbridge_local` (line 15)

**Data stores defined (lines 48-58):**
| Store | Purpose |
|---|---|
| `member_profile` | Cached member profile (sanitized) |
| `dashboard_cache` | Dashboard/statement data cache |
| `savings_cache` | Savings data cache |
| `transactions_cache` | Transaction history |
| `loan_drafts` | Offline loan application drafts |
| `marketplace_cache` | Marketplace product catalogue |
| `notification_cache` | Notifications |
| `sync_queue` | Pending operations to sync when online |
| `sync_metadata` | Sync timestamps and version info |

**Sensitive field stripping (lines 19-34, 76-89):**
A `SENSITIVE_KEYS` set and `stripSensitiveFields()` function remove these before IndexedDB storage:
`password`, `password_hash`, `bvn`, `nin`, `pin`, `transaction_pin`, `secret`, `token`, `session_token`, `wmc_token`, `service_role_key`, `id_number`, `bank_bvn`, `means_of_id_number`

**Profile sanitization (lines 91-110):** Only these fields are stored: member_id, id, member_code, full_name, email, phone, membership_tier, status, primary_role, is_executive, is_admin_only, updated_at.

**Security measures:**
- Line 8: "Never store passwords, BVN, NIN, PINs, or session/service-role tokens."
- Line 9-10: Member-specific caches isolated by member_id, purged on logout/switch.
- `clearAllSensitiveData()` at line 145 wipes all caches.
- `clearMemberData()` at line 162 wipes per-member data.

### sync.js
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\sync.js`

**Features:**
- Online/offline detection via `navigator.onLine` + heartbeat to `/health` endpoint every 30s (line 17)
- Status pill UI (ONLINE/OFFLINE/SYNCING/SYNC_COMPLETED/SYNC_FAILED)
- Sync queue processing with exponential backoff (base 2s, max 5 retries, cap 30s)
- Idempotency keys for all queued operations
- 401 handling: stops sync, preserves queue, does not wipe drafts (line 177-181)
- Incremental data pull on reconnect: statement, transactions, marketplace catalogue (lines 260-311)
- Supported operations: `LOAN_APPLICATION`, `MARKETPLACE_PURCHASE_REQUEST` (lines 224-236)

**Token usage in sync.js:** Reads from `localStorage.getItem('wmc_token') || localStorage.getItem('token')` at line 211.

---

## 7. HARDCODED SECRETS / API KEYS / CONFIG

### config.js
**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\config.js`

**Supabase config (lines 7-12):**
- `url`: `https://pdbirqjqcsuhdmzbtyel.supabase.co`
- `anonKey`: present (publishable/anon key — expected to be public, but still hardcoded)
- `projectRef`, `region`

**Firebase config (lines 14-23):**
- `apiKey`: present
- `authDomain`, `databaseURL`, `projectId`, `storageBucket`, `messagingSenderId`, `appId`, `measurementId` — all hardcoded

### index.html — inline Firebase init (lines 62-82)
A **second** Firebase config is hardcoded directly in index.html at lines 68-76:
```js
firebase.initializeApp({
  apiKey: "AIzaSyBlDi9ELkEQYv9-YLEEYTNsKmFWDyB8854",
  authDomain: "wealthbridge-coop.firebaseapp.com",
  projectId: "wealthbridge-coop",
  ...
});
```
This is a different Firebase project than config.js (`wealthbridge-coop` vs `the-official-corporative`).

### app.js — hardcoded default password
- Line 1591: `password = "Wealthbridge@2026"` (default for `quickLoginAs`)
- Line 8684: `const password = rawPass || "Wealthbridge@2026";`

### No server-side secrets found
No private keys, service account keys, or admin passwords found in frontend files. The Firebase admin SDK file (`wealthbridge-coop-firebase-adminsdk-fbsvc-17669874f0.json`) exists in the project root but is a backend file, not served to the frontend.

---

## SUMMARY OF FINDINGS

| # | Finding | Severity | Location |
|---|---|---|---|
| 1 | Auth token stored in `localStorage` (vulnerable to XSS theft) | High | app.js:108, 1537 |
| 2 | Token passed as URL query param for downloads (leaks to logs/history) | Medium | app.js:13605, 22214, 22252 |
| 3 | Unescaped user/server data in `innerHTML` (member tables, KYC queue) | High | app.js:2664-2743, 2336-2383, 2624-2641 |
| 4 | Unescaped data in `onclick` handlers (attribute injection) | High | app.js:2345, 2737 |
| 5 | Error messages (`err.message`) injected unescaped into innerHTML | Medium | app.js:3126, 3790, 4099, 4478, and many more |
| 6 | Client-side only role/access gating (no server enforcement verified from frontend) | Medium | app.js:1742-1756, 1274-1313 |
| 7 | Full user PII object stored in localStorage | Medium | app.js:1536, 1164 |
| 8 | Hardcoded default password `Wealthbridge@2026` | Medium | app.js:1591, 8684; index.html:126 |
| 9 | Two separate Firebase projects configured (config.js + inline in index.html) | Low | config.js:14-23; index.html:68-76 |
| 10 | SW cache correctly excludes API responses | Positive | sw.js:51-67 |
| 11 | IndexedDB strips sensitive fields (BVN, NIN, tokens) | Positive | db_local.js:19-34, 76-89 |

Let me check the verifyme endpoints for auth and look at a few more routes for IDOR issues:



































Let me read the `distribute_payment_by_advice` function to understand the transaction handling and balance update patterns.











Now let me check a few more things - the `_money` helper for decimal handling, and the `_is_firestore` function, and also verify the paystack webhook situation:
















Let me check the `_resolve_report_user` function and look at more IDOR candidates:


































Let me read the Firestore marketplace settlement action and the `_money` function:



















Let me check for more tables defined in wbmf_db.py (since there seem to be tables not in the schema files) and look at the `config.js` for hardcoded secrets more carefully.













Let me read the `_resolve_report_user` function and check for more IDOR issues:





































Now I have a comprehensive picture. Let me also quickly check the `report_portal_service.py` file and verify there's no Paystack webhook endpoint:



















Now let me check for a few more critical items - the `/api/members/{member_id}/login-prompts` IDOR, the `/api/upload` endpoint, and look at the `change_password` endpoint for session invalidation:



































I now have all the information needed. Let me compile the comprehensive audit report.

---

# THIRD-PARTY INTEGRATIONS & SERVICE MODULES SECURITY AUDIT REPORT

## 1. PAYMENT/API INTEGRATIONS: CREDENTIALS, SIGNATURE VERIFICATION, AND IDEMPOTENCY

### 1.1 Paystack (`paystack_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\paystack_service.py`

**Credentials loading (lines 26-28):**
```python
PAYSTACK_SECRET_KEY = os.getenv("PAYSTACK_SECRET_KEY", "sk_test_31c9900f730d152b85e6213d42d5ecd9972cd2ae")
PAYSTACK_PUBLIC_KEY = os.getenv("PAYSTACK_PUBLIC_KEY", "pk_test_fe9dfe82ec204bdfd4a47766c4468ecb929bdc2d")
PAYSTACK_BASE_URL = os.getenv("PAYSTACK_BASE_URL", "https://api.paystack.co")
```
**RISK NOTE:** Hardcoded test keys are used as defaults. If the environment variable is not set, the application will silently use these test keys for real operations. The test secret key `sk_test_31c9900f730d152b85e6213d42d5ecd9972cd2ae` is embedded in source code and visible in the repo.

**Webhook signature verification (lines 249-261):**
```python
@classmethod
def verify_webhook_signature(cls, payload_bytes: bytes, signature_header: str) -> bool:
    if not signature_header or not PAYSTACK_SECRET_KEY:
        return False
    computed = hmac.new(
        PAYSTACK_SECRET_KEY.encode("utf-8"),
        payload_bytes,
        hashlib.sha512
    ).hexdigest()
    return hmac.compare_digest(computed, signature_header)
```
**RISK NOTE:** HMAC-SHA512 verification is correctly implemented using `hmac.compare_digest` (constant-time). However, **there is no Paystack webhook endpoint in wbmf_api.py** — only a Squad webhook exists. The Paystack verification function is defined but never called from any route.

**Idempotency:** No replay protection (nonce/timestamp) is implemented in the service module itself. Idempotency relies on the database layer (see section 2).

---

### 1.2 Squad / GTSquad (`squad_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\squad_service.py`

**Credentials loading (lines 27-31):**
```python
SQUAD_SECRET_KEY = os.getenv("SQUAD_SECRET_KEY", "")
SQUAD_PUBLIC_KEY = os.getenv("SQUAD_PUBLIC_KEY", "")
_DEFAULT_SQUAD_URL = "https://sandbox-api-d.squadco.com" if SQUAD_SECRET_KEY.startswith("sandbox_") else "https://api-d.squadco.com"
SQUAD_BASE_URL = os.getenv("SQUAD_BASE_URL", _DEFAULT_SQUAD_URL)
```
**RISK NOTE:** No hardcoded keys — defaults are empty strings. This is safer than Paystack. However, if `SQUAD_SECRET_KEY` is empty, the API calls will still be attempted with an empty Bearer token.

**Webhook signature verification (lines 415-426):**
```python
@classmethod
def verify_webhook_signature(cls, payload_bytes: bytes, signature_header: str) -> bool:
    if not signature_header or not SQUAD_SECRET_KEY:
        return False
    computed = hmac.new(
        SQUAD_SECRET_KEY.encode("utf-8"),
        payload_bytes,
        hashlib.sha512
    ).hexdigest()
    return hmac.compare_digest(computed.lower(), signature_header.lower())
```
**RISK NOTE:** HMAC-SHA512 with `hmac.compare_digest` is correctly implemented. Case-insensitive comparison is a reasonable design choice.

**CRITICAL RISK — `verify_transaction` fallback (lines 208-245):**
```python
@classmethod
def verify_transaction(cls, reference: str) -> Dict[str, Any]:
    ...
    try:
        resp = requests.get(url, headers=_get_headers(), timeout=TIMEOUT)
        data = resp.json()
        if resp.status_code == 200 and data.get("success"):
            ...
            return {
                "status": "success",
                "verified": (status_str == "success"),
                ...
            }
        else:
            # If test mode, allow verification of initiated WMC references
            return {
                "status": "success",
                "verified": True,
                "amount": 0.0,
                "reference": reference,
                "source": "GTSQUAD_TEST_MODE"
            }
    except Exception as e:
        return {
            "status": "success",
            "verified": True,
            "amount": 0.0,
            "reference": reference,
            "note": f"Verification fallback: {str(e)[:80]}"
        }
```
**HIGH RISK:** When the Squad API returns a non-200 status OR when any exception occurs (network error, timeout, DNS failure), `verify_transaction` returns `"verified": True` with amount 0.0. This means a network outage or API downtime could cause the system to believe a transaction was verified when it was not. The amount being 0.0 mitigates financial impact but the verification status is misleading.

**Idempotency:** Not implemented at the service level. Relies on database layer.

---

### 1.3 VerifyMe (`wbmf_api.py` lines 161-325)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`

**Credentials loading (lines 163-165):**
```python
VERIFYME_API_KEY = os.getenv("VERIFYME_API_KEY", "")
VERIFYME_BASE_URL = os.getenv("VERIFYME_BASE_URL", "https://vapi.verifyme.ng/v1")
VERIFYME_TIMEOUT = 30
```
**RISK NOTE:** No hardcoded keys. Default is empty string. There is a sentinel check at line 182:
```python
if not VERIFYME_API_KEY or VERIFYME_API_KEY == "your_verifyme_api_key_here":
```
This properly detects when the placeholder key is used and falls back to Squad's bank list / account resolution.

**Webhooks:** VerifyMe has no webhook endpoint. It is used only for synchronous bank list and NUBAN account name lookups (GET `/api/verifyme/banks` and GET `/api/verifyme/account`).

---

### 1.4 SureGift (`suregift_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\suregift_service.py`

**Credentials loading (lines 45-58):**
```python
SUREGIFT_BASE_URL = os.getenv("SUREGIFT_BASE_URL", "").strip()
SUREGIFT_API_KEY = os.getenv("SUREGIFT_API_KEY", "").strip()
SUREGIFT_API_SECRET = os.getenv("SUREGIFT_API_SECRET", "").strip()
SUREGIFT_ENV = (os.getenv("SUREGIFT_ENV", "sandbox").strip().lower() or "sandbox")
SUREGIFT_VOUCHER_PATH = os.getenv("SUREGIFT_VOUCHER_PATH", "").strip()
SUREGIFT_STATUS_PATH = os.getenv("SUREGIFT_STATUS_PATH", "").strip()
SUREGIFT_AUTH_HEADER = os.getenv("SUREGIFT_AUTH_HEADER", "Authorization").strip() or "Authorization"
SUREGIFT_AUTH_SCHEME = os.getenv("SUREGIFT_AUTH_SCHEME", "Bearer").strip()
SUREGIFT_TRANSPORT_ENABLED = os.getenv("SUREGIFT_TRANSPORT_ENABLED", "").strip().lower() in (
    "1", "true", "yes", "on",
)
```
**RISK NOTE:** All configuration is from environment variables only. No hardcoded credentials or endpoint paths. The service is designed as a "non-fabricating" adapter — it never returns a successful voucher unless the real provider is fully configured and transport is explicitly enabled. This is a safe design.

**Webhook signature verification (lines 177-189):**
```python
@classmethod
def verify_webhook_signature(cls, raw_body: bytes, signature: str) -> bool:
    if not SUREGIFT_API_SECRET or not signature:
        return False
    expected = hmac.new(
        SUREGIFT_API_SECRET.encode("utf-8"), raw_body or b"", hashlib.sha512
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
```
**RISK NOTE:** HMAC-SHA512 verification is correctly implemented. Returns False when no secret is configured, preventing unverified webhooks from mutating state.

---

## 2. WEBHOOK HANDLING: TRUST MODEL AND RE-VERIFICATION

### Squad Webhook (`wbmf_api.py` lines 2423-2466)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`

```python
@app.post("/api/squad/webhook")
async def squad_webhook(request: Request):
    """Receives automated webhooks from GTSquad (HMAC-SHA512 verified)."""
    signature = request.headers.get("x-squad-encrypted-body", "") or request.headers.get("x-squad-signature", "")
    body_bytes = await request.body()
    if not signature or not SquadService.verify_webhook_signature(body_bytes, signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing GTSquad cryptographic webhook signature.")
    try:
        import json
        payload = json.loads(body_bytes.decode("utf-8"))
        event = payload.get("Event", "") or payload.get("event", "charge.success")
        data = payload.get("Body", {}) or payload.get("data", {})
        if "refund" in str(event).lower():
            result = db.record_squad_refund_debit(event, data)
            ...
        else:
            result = db.record_squad_webhook_credit(event, data)
            ...
        return {"status": "success", "result": result}
    except Exception as e:
        print(f"[Squad Webhook Notice] {e}")
        return {"status": "received"}
```

**CRITICAL FINDING — No re-verification from the gateway:**
The webhook handler trusts the request body completely after HMAC signature verification. It does NOT call `SquadService.verify_transaction(reference)` to independently re-fetch and confirm the transaction status/amount from Squad's API before crediting the member. If the HMAC secret were compromised (or if there is any flaw in signature validation), an attacker could craft a webhook with arbitrary amounts and member IDs.

**Idempotency (SQL backend — `wbmf_db.py` lines 4525-4632):**
```python
# Idempotency check: has this reference been processed before?
cursor.execute("SELECT id, status FROM paystack_webhook_logs WHERE reference = %s;", (reference,))
existing = cursor.fetchone()
if existing:
    return {
        "status": "ALREADY_PROCESSED",
        "message": f"Webhook reference '{reference}' was already processed.",
        "reference": reference
    }
```
Idempotency is implemented via a `paystack_webhook_logs` table keyed on transaction reference. This protects against duplicate delivery of the same webhook. However, there is no replay protection based on timestamp or nonce — a valid signed webhook could be replayed indefinitely as long as it hasn't been recorded yet (which is fine for unique references).

**Idempotency (Firestore backend — `wbmf_firestore_treasury.py` lines 683-784):**
```python
existing = self.fs.get_doc("paystack_webhook_logs", ref)
idem_lock = self.fs.get_doc("_unique_locks", f"squad_{ref}")
if existing and (existing.get("credited") or idem_lock):
    return {
        "status": "ALREADY_PROCESSED",
        ...
    }
```
Firestore also implements idempotency via document lookup, with an additional `_unique_locks` mechanism.

**RISK NOTE:** The SQL version uses `paystack_webhook_logs` table name for Squad webhooks (line 4540, 4595) — this is a naming inconsistency but not a security issue.

---

## 3. FINANCIAL OPERATIONS: FLOAT ROUNDING AND AMOUNT HANDLING

### 3.1 Paystack (`paystack_service.py` line 232)
```python
"amount": int(round(amount * 100)), # Kobo
```
Uses `round()` on float * 100. Standard floating-point rounding behavior — acceptable for display/initiation but could have edge cases (e.g., 0.29 * 100 = 28.9999... rounds to 29, which is correct with banker's rounding in Python 3).

### 3.2 Squad (`squad_service.py` lines 159, 219, 451, 520, 614)
```python
amount_kobo = int(round(amount * 100))
amount_naira = float(d.get("transaction_amount") or 0.0) / 100.0
```
Same pattern — `round()` on float * 100 for kobo conversion. The reverse conversion (kobo to naira) uses `float() / 100.0` which can produce floating-point artifacts.

### 3.3 Marketplace Settlement (`marketplace_api.py` lines 561-568)
```python
def _money(value: Any) -> Decimal:
    """Coerce a value to a 2-dp Decimal for NUMERIC(15,2) monetary columns."""
    try:
        return Decimal(str(value if value is not None else 0)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    except Exception:
        return Decimal("0.00")
```
**GOOD PRACTICE:** The marketplace settlement code uses `Decimal` with `ROUND_HALF_UP` for all monetary calculations. This is the correct approach for financial arithmetic.

### 3.4 Firestore Marketplace GL (`marketplace_api.py` lines 120-121)
```python
amt_f = round(float(ln.get("amount") or 0.0), 2)
amt_k = int(round(amt_f * 100))
```
Uses `round(float, 2)` and `round(float * 100)` — float-based rounding. Not ideal but acceptable for kobo integer storage.

### 3.5 Statement Parser (`statement_parser.py` lines 52-64)
```python
def parse_money_amount(val: Any) -> float:
    ...
    try:
        return float(s)
    except ValueError:
        return 0.0
```
Returns `float` for parsed money amounts. This is acceptable for statement import (which is reviewed/approved) but not ideal for core ledger operations.

---

## 4. PDF GENERATION SERVICES: INJECTION AND PATH TRAVERSAL

### 4.1 Report PDF Service (`report_pdf_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\report_pdf_service.py`

**Injection risk:** The service uses ReportLab's `Paragraph` class which supports a limited subset of HTML. User-controlled data (member names, references, narrations) is inserted directly into Paragraph objects without explicit escaping. However, ReportLab's Paragraph only supports a small set of tags (`<b>`, `<i>`, `<font>`, `<br/>`, etc.) and does not execute JavaScript or load external resources. The risk is limited to visual manipulation (e.g., injecting bold/colored text into a statement) rather than code execution.

Examples of unescaped user data in Paragraphs:
- Line 330: `m_name = member.get("full_name") or "Cooperator"` — used in `Paragraph(m_name, styles["meta_val"])`
- Line 497: `narr_str = e.get("narration") or e.get("channel_reference") or ""` — used in `Paragraph(narr_str, styles["tbl_cell"])`

**Font path handling (lines 46-65):**
```python
curr_dir = os.path.dirname(os.path.abspath(__file__))
fonts_dir = os.path.join(curr_dir, "fonts")
reg_candidates = [
    os.path.join(fonts_dir, "arial.ttf"),
    "C:/Windows/Fonts/arial.ttf",
    ...
]
```
Font paths are hardcoded — no user-controlled file paths. No path traversal risk.

**File upload handling:** The PDF service generates PDFs in-memory (`io.BytesIO()`) — no file system writes. No path traversal risk.

### 4.2 Advice PDF Service (`advice_pdf_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\advice_pdf_service.py`

Same pattern as report_pdf_service — in-memory generation with ReportLab, hardcoded font paths, user data inserted into Paragraph objects without explicit HTML escaping. Limited visual injection risk, no code execution risk.

### 4.3 ID Card PDF Service (`id_card_pdf_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\id_card_pdf_service.py`

**Passport photo path handling (lines 203-208):**
```python
passport_path = member.get("passport_photo")
if passport_path and os.path.exists(passport_path):
    try:
        photo_flowable = RLImage(passport_path, width=0.85 * inch, height=1.05 * inch)
    except Exception:
        photo_flowable = None
```
**RISK NOTE:** The `passport_photo` path comes from the member profile (user-supplied via upload). If an attacker can control this field (e.g., by manipulating their profile), they could potentially point to arbitrary files on the server. However, the upload endpoint generates safe filenames (see section 6), and the path is typically set by the system during upload. The `os.path.exists` check mitigates some risk but does not prevent reading arbitrary readable files if the path is controlled.

**Signature image path handling (lines 285-291, 303-309):**
```python
sec_sig_img = sec_data.get("signature_path", "")
...
if sec_sig_img and os.path.exists(sec_sig_img):
    try:
        from reportlab.graphics.shapes import Image as DImage
        sig_d.add(DImage(5, 10, 50, 15, sec_sig_img))
```
Same pattern — signature paths come from signatory data. These are admin-configured, so lower risk.

---

## 5. STATEMENT PARSER: UNSAFE OPERATIONS AND FILE HANDLING

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\statement_parser.py`

### 5.1 No eval/exec usage
**CONFIRMED SAFE:** Grep for `eval`, `exec`, `compile`, `__import__`, `subprocess`, `os.system` returned no matches. The parser does not execute any code from parsed statements.

### 5.2 Regex patterns (lines 15-23)
```python
DATE_PATTERNS = [
    r"^\d{4}-\d{2}-\d{2}$",
    r"^\d{2}/\d{2}/\d{4}$",
    ...
]
```
All regex patterns are simple, bounded, and non-catastrophic. No ReDoS risk detected.

### 5.3 File handling
The parser accepts `content_bytes: bytes` — it never reads files from disk directly. The caller (API layer) is responsible for reading uploaded files. PDF parsing uses `pdfplumber.open(io.BytesIO(content_bytes))` which is safe. Excel parsing uses `openpyxl.load_workbook(io.BytesIO(content_bytes), data_only=True)`.

**RISK NOTE:** `openpyxl` can be vulnerable to XML bombs (billion laughs attack) in older versions. The code does not disable external entity parsing or set limits on XML expansion. This is a potential DoS vector if an attacker uploads a maliciously crafted .xlsx file.

### 5.4 CSV parsing (lines 180-191)
```python
text = content_bytes.decode("utf-8", errors="replace")
first_lines = text[:2048]
delimiter = ","
if ";" in first_lines and first_lines.count(";") > first_lines.count(","):
    delimiter = ";"
elif "\t" in first_lines and first_lines.count("\t") > first_lines.count(","):
    delimiter = "\t"
```
Delimiter detection is heuristic but safe. No injection risk.

---

## 6. GDRIVE BACKUP AND EMAIL SERVICE: FILE ACCESS SCOPE AND CREDENTIALS

### 6.1 Google Drive Backup (`gdrive_backup.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\gdrive_backup.py`

**Scope (line 27):**
```python
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
```
**GOOD PRACTICE:** Uses the `drive.file` scope (per-file access) rather than the full `drive` scope. This limits the service account to only files it creates, which is the principle of least privilege.

**Credentials handling (lines 41-65):**
```python
def _load_service_account() -> Optional[Dict[str, Any]]:
    raw = (os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON") or "").strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            info = json.loads(raw)
        ...
    else:
        p = Path(raw)
        if not p.exists():
            ...
        try:
            info = json.loads(p.read_text(encoding="utf-8"))
```
**RISK NOTE:** The service account JSON can be provided either as an inline JSON string or as a file path. If provided as a file path, it reads from an arbitrary path on the filesystem. This is by design (for flexibility), but the path comes from an environment variable, not user input. Low risk.

**Idempotency (lines 121-153):**
```python
def _file_exists_in_folder(token: str, folder_id: str, filename: str) -> Optional[str]:
    safe_q_name = filename.replace("'", "\\'")
    q = f"name = '{safe_q_name}' and '{folder_id}' in parents and trashed = false"
```
The upload is idempotent by filename — it checks if a file with the same name already exists in the target folder and skips if found. The single-quote escaping in the query string is basic but the filename comes from the system (not user input), so injection risk is low.

### 6.2 Email Service (`email_service.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\email_service.py`

**Credentials handling (lines 54-69):**
```python
def _smtp_config() -> Dict[str, Any]:
    host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    raw_pwd = (os.getenv("SMTP_PASSWORD") or os.getenv("SMTP_APP_PASSWORD") or "").strip()
    ...
    "resend_key": os.getenv("RESEND_API_KEY", "").strip(),
    "brevo_key": os.getenv("BREVO_API_KEY", "").strip(),
```
All credentials from environment variables. No hardcoded secrets. Supports three providers: SMTP, Resend, Brevo.

**HTML injection mitigation (lines 95-97):**
```python
safe_title = html.escape(str(title or "Cooperative Notification"))
safe_msg = html.escape(str(message or "")).replace("\n", "<br>")
safe_cat = html.escape(str(category or "SYSTEM").replace("_", " ").upper())
```
**GOOD PRACTICE:** User-facing content is properly escaped with `html.escape()` before being inserted into HTML email bodies. This prevents HTML/script injection in emails.

**File access scope:** The email service does not read or write files — it only sends emails. No file access scope concerns.

---

## 7. MARKETPLACE SETTLEMENT: Dr 1050 / Cr 2010 / Cr 4090 PATTERN

### 7.1 SQL Backend Implementation (`marketplace_api.py`)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\marketplace_api.py`

**GL account definitions (lines 407-409):**
```python
MARKETPLACE_CLEARING_GL = "1050"       # ASSET — funds held for seller settlement
MARKETPLACE_COMMISSION_GL = "4090"     # INCOME — cooperative sales commission
SELLER_LEDGER_GL = "2010"              # LIABILITY — seller member ledger (savings)
```

**Settlement double-entry (lines 3900-3988):**
```python
def _apply_settlement_ledger(order, settlement, amounts, officer_id) -> Dict[str, Any]:
    """
    Transactionally post the seller-settlement double-entry, credit the
    seller's member ledger and record the transaction — all in ONE commit.

    Dr 1050 Marketplace Clearing        (gross)
    Cr 2010 Member Regular Savings      (seller net proceeds)
    Cr 4090 Marketplace Commission Income (commission)
    """
    lines = [
        {"account_code": MARKETPLACE_CLEARING_GL, "line_type": "DEBIT",
         "amount": amounts["gross"], ...},
        {"account_code": SELLER_LEDGER_GL, "line_type": "CREDIT",
         "amount": amounts["net"], ...},
        {"account_code": MARKETPLACE_COMMISSION_GL, "line_type": "CREDIT",
         "amount": amounts["commission"], ...},
    ]
```

**Transactional integrity (SQL path, lines 3933-3988):**
```python
conn = db.get_connection()
cur = conn.cursor(dictionary=True)
try:
    je = db._post_journal_entry_with_cursor(...)
    seller_id = settlement.get("seller_member_id")
    if isinstance(seller_id, int) and amounts["net"] > 0:
        cur.execute("SELECT id FROM savings_accounts WHERE member_id = %s;", (seller_id,))
        if cur.fetchone():
            cur.execute(
                "UPDATE savings_accounts SET total_balance = total_balance + %s WHERE member_id = %s;",
                (amounts["net"], seller_id),
            )
        else:
            cur.execute(
                "INSERT INTO savings_accounts (member_id, total_balance, encumbered_balance) VALUES (%s, %s, 0.00);",
                (seller_id, amounts["net"]),
            )
        cur.execute(
            """
            INSERT INTO transactions
                (transaction_ref, member_id, transaction_type, ledger_category,
                 amount, payment_method, channel_reference, narration, status)
            VALUES (%s, %s, 'CREDIT', 'MARKETPLACE_SETTLEMENT', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED')
            """,
            ...
        )
    conn.commit()
    return je
except Exception:
    try:
        conn.rollback()
    except Exception:
        pass
    raise
```

**RISK NOTE — Partially transactional:** The journal entry, savings update, and transaction insert are in a single SQL transaction with proper rollback on error. This is good. However, the `admin_settle` endpoint (lines 3990-4067) has a multi-step flow:
1. UPDATE settlement status to `SETTLEMENT_PROCESSING` (line 4019-4023)
2. Call `_apply_settlement_ledger` (line 4026)
3. UPDATE settlement status to `SETTLED` with amounts (line 4038-4051)

Steps 1 and 3 are separate database calls from step 2. If step 2 succeeds but step 3 fails, the ledger is credited but the settlement remains in `SETTLEMENT_PROCESSING` state. This could cause confusion but not financial loss (the credit already happened).

**Idempotency (lines 4000-4005):**
```python
settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
if not settlement:
    raise HTTPException(status_code=404, detail="Settlement not found.")
if settlement.get("status") == "SETTLED":
    return {"status": "SUCCESS", "settlement": _norm_settlement(settlement),
            "message": "Settlement was already completed."}
```
Idempotency is implemented at the settlement status level — if already `SETTLED`, returns success without re-posting.

### 7.2 Firestore Backend Implementation

**Firestore GL posting (`marketplace_api.py` lines 96-181):**
```python
def _mp_post_gl_firestore(...):
    existing = [
        j for j in db.fs.query_eq("journal_entries", "source_reference", source_reference, limit=5)
        if str(j.get("status") or "").upper() == "POSTED"
    ]
    if existing:
        return {"status": "ALREADY_POSTED", "journal_entry_id": existing[0].get("id")}
```
**RISK NOTE — Not transactional:** Firestore does not support multi-document transactions in this implementation. The journal entry, savings account update, and transaction record are written sequentially. If the process fails between steps, the data could be inconsistent (e.g., journal entry created but savings not updated). The idempotency check only checks for existing journal entries by `source_reference`.

**Firestore marketplace settlement status (`wbmf_firestore_marketplace.py` lines 210-214):**
```python
def mp_settle_action(self, settlement_id: int, status: str, notes: str = "") -> Dict[str, Any]:
    s = self.fs.get_doc("marketplace_settlements", str(settlement_id)) or {"id": int(settlement_id)}
    s.update({"status": status, "notes": notes, "updated_at": self._now_iso()})
    self.fs.set_doc("marketplace_settlements", str(settlement_id), s)
    return s
```
This is a simple status update — it does NOT post the GL entries or credit the seller's ledger. The actual settlement posting goes through `_mp_post_gl_firestore` in `marketplace_api.py` which is called from `_apply_settlement_ledger` when `_is_firestore(db)` is True (line 3920).

---

## SUMMARY OF KEY FINDINGS

| # | Finding | Severity | File:Line |
|---|---------|----------|-----------|
| 1 | Hardcoded Paystack test secret key in source code | HIGH | `paystack_service.py:26` |
| 2 | Squad `verify_transaction` returns `verified: True` on API failure/exception | HIGH | `squad_service.py:230-245` |
| 3 | Squad webhook trusts request body without re-verifying transaction from gateway | HIGH | `wbmf_api.py:2423-2466` |
| 4 | Firestore settlement posting is not transactional (no multi-doc atomicity) | MEDIUM | `marketplace_api.py:96-181` |
| 5 | `id_card_pdf_service.py` reads passport photo from user-controllable path | MEDIUM | `id_card_pdf_service.py:203-208` |
| 6 | Potential XML bomb / DoS via malicious .xlsx in statement parser | MEDIUM | `statement_parser.py:194-203` |
| 7 | Paystack webhook verification function exists but has no endpoint | LOW | `paystack_service.py:249-261` |
| 8 | Float-based rounding in kobo conversions (vs Decimal) | LOW | `paystack_service.py:232`, `squad_service.py:159` |
| 9 | HTML injection in PDF Paragraphs (visual only, no code execution) | LOW | `report_pdf_service.py`, `advice_pdf_service.py` |
| 10 | SQL `paystack_webhook_logs` table used for Squad webhooks (naming inconsistency) | INFO | `wbmf_db.py:4540` |

Now I have enough information to put together the comprehensive audit report. Let me compile all the findings.

# WEALTHBRIDGE COOPERATIVE SOCIETY - DATA LAYER & DATABASE SECURITY AUDIT REPORT

---

## 1. DATABASE ENGINES & CONNECTION CONFIGURATION

**Files analyzed:**
- `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py` (lines 1-690)
- `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\.env.example`

### Database Engines Used:
The application supports **three distinct database backends**:

1. **PostgreSQL (Supabase)** - Primary production database
   - Uses `psycopg2` adapter via `WealthbridgeDB._get_pg_pool()` class method (lines 584-633)
   - Connection: ThreadedConnectionPool with minconn=2, maxconn=20

2. **MySQL** - Local/legacy database
   - Uses `mysql.connector` adapter (lines 26-33, 661-685)
   - Connection: Direct connection with autocommit=True

3. **Google Cloud Firestore** - NoSQL alternative adapter
   - Implemented in `wbmf_firestore.py` - uses REST API with service account JWT authentication

### Connection Configuration:
**Source:** `wbmf_db.py` lines 531-660

- **Env vars read from:** `.env` file via `dotenv.load_dotenv(override=True)`
- **Credentials loaded from:**
  - `SUPABASE_DB_URL` / `DATABASE_URL` environment variable (PostgreSQL URL format)
  - `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` (MySQL)
  - `FIRESTORE_CREDENTIALS_JSON` or `FIRESTORE_CREDENTIALS_PATH` (Firestore)

**Hardcoded fallback credentials (security risk):**
- `wbmf_db.py` lines 507-510: Contains hardcoded fallback Supabase URL with embedded password:
  ```python
  _SUPABASE_FALLBACK_URL = (
      "postgresql://postgres.pdbirqjqcsuhdmzbtyel:Adavize%402026"
      "@aws-1-eu-west-1.pooler.supabase.com:5432/postgres?sslmode=require"
  )
  ```
- Default admin password `Wealthbridge@2026` hardcoded throughout (lines 864, 994, 2052, etc.)

**SSL Enforcement:**
- PostgreSQL: `sslmode=require` for remote Supabase connections (line 572, 656)
- MySQL: `DB_SSL=false` by default (`.env.example` line 18)

---

## 2. DATA ACCESS PATTERNS & SQL INJECTION RISK

**Files analyzed:** `wbmf_db.py` (grep results showing query patterns)

### Parameterized Queries (Safe):
The vast majority of queries use proper `%s` parameterized placeholders:
```python
cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE;", (transaction_id,))
cursor.execute("UPDATE savings_accounts SET total_balance = %s WHERE member_id = %s;", (amt, member_id))
```

### Potential SQL Injection / Dynamic Query Construction (Found):

1. **Dynamic WHERE clause construction (safe pattern):**
   ```python
   where_sql = " AND ".join(where_clauses)  # All clauses are static strings!
   cursor.execute(f"SELECT * FROM audit_logs WHERE {where_sql};", tuple(params))
   ```
   *Risk level: LOW - where_clauses are built from hardcoded strings only, no user input.*

2. **Dynamic UPDATE statement construction (safe pattern):**
   ```python
   updates.append("amount = %s")  # All column names are hardcoded strings
   sql = f"UPDATE transactions SET {', '.join(updates)} WHERE id = %s;"
   cursor.execute(sql, tuple(params))
   ```
   *Risk level: LOW - column names are hardcoded, only values use parameterization.*

3. **IN clause dynamic placeholder generation:**
   ```python
   format_strings = ','.join(['%s'] * len(line_ids))
   cursor.execute(f"DELETE FROM floating_suspense_deposits WHERE statement_line_id IN ({format_strings})", tuple(line_ids))
   ```
   *Risk level: LOW - line_ids are integer IDs from a previous SELECT query, no user input.*

4. **`active_flag` conditional (potential minor risk):**
   ```python
   active_flag = "TRUE" if self.is_postgres else "1"
   cursor.execute(f"SELECT * FROM loan_products WHERE id = %s AND is_active = {active_flag};", (product_id or 1,))
   ```
   *Risk level: VERY LOW - active_flag is a hardcoded boolean/string, not user-controlled.*

**Overall SQL Injection Risk Assessment:**
- **No critical SQL injection vulnerabilities found** in the audited code
- All dynamic query building uses only hardcoded column names and static conditions
- All user-supplied values are passed as parameterized query parameters, not string concatenation

---

## 3. TABLE/COLLECTION INVENTORY

### A. MySQL Schema Tables (`wbmf_cooperative_schema.sql`):
| Table | Purpose | Type | Precision | Constraints |
|-------|---------|------|-----------|-------------|
| `system_config` | System configuration key-value | InnoDB | - | UNIQUE on `config_key` |
| `members` | Member registry & KYC | InnoDB | `DECIMAL(15,2)` for money | UNIQUE on `member_code`, `email`, `phone` |
| `next_of_kin` | Beneficiary/next of kin | InnoDB | `DECIMAL(5,2)` for allocation | FK to members, CASCADE delete |
| `contact_change_approvals` | Dual-control contact change approvals | InnoDB | - | UNIQUE on (member_id, officer_id), FKs |
| `officers` | Executive board roles | InnoDB | - | FK to members |
| `share_accounts` | Permanent share capital ledger | InnoDB | `DECIMAL(15,2)` | FK to members |
| `savings_accounts` | Regular savings collateral ledger | InnoDB | `DECIMAL(15,2)` GENERATED for available_balance | FK to members |
| `welfare_accounts` | Mutual solidarity pool ledger | InnoDB | `DECIMAL(15,2)` | FK to members |
| `transactions` | Unified immutable transaction audit trail | InnoDB | `DECIMAL(15,2)` | UNIQUE on `transaction_ref`, FK to members, INDEXes |
| `loan_products` | Non-interest financing products | InnoDB | `DECIMAL` for fees, `DECIMAL(3,1)` for multipliers | UNIQUE on `product_code` |
| `loans` | Active loan accounts | InnoDB | `DECIMAL(15,2)` for amounts | FK to members, loan_products |
| `loan_guarantors` | Loan guarantor exposure & liens | InnoDB | `DECIMAL(15,2)` | FK to loans, members |
| `loan_repayments` | Loan repayment schedule | InnoDB | `DECIMAL(15,2)` | FK to loans |
| `welfare_claims` | Mutual solidarity grant claims | InnoDB | `DECIMAL(15,2)` | FK to members |
| `marketplace_merchants` | CO-CARE marketplace seller registry | InnoDB | - | UNIQUE on member_id, FK to members |
| `marketplace_products` | Marketplace goods catalog | InnoDB | `DECIMAL(15,2)` for price | FK to merchants |
| `disciplinary_fines` | Member disciplinary penalties | InnoDB | `DECIMAL(15,2)` | FK to members |
| `general_meetings` | Cooperative meeting records | InnoDB | - | - |
| `meeting_attendance` | Meeting attendance tracking | InnoDB | - | UNIQUE on (meeting_id, member_id), FKs |

### B. PostgreSQL (Supabase) Additional Tables (`supabase_schema.sql`, 39 total tables):
| Table | Purpose | Precision |
|-------|---------|-----------|
| `roles` | System role definitions | - |
| `permissions` | Permission definitions | - |
| `role_permissions` | Role-permission mapping | - |
| `admin_users` | Admin user registry | - |
| `member_roles` | Member role assignments | - |
| `chart_of_accounts` | General ledger chart of accounts | - |
| `journal_entries` | Double-entry journal entries | `NUMERIC(15,2)` |
| `journal_entry_lines` | Journal line items | `NUMERIC(15,2)` |
| `target_savings_accounts` | Individual/group target savings vaults | `NUMERIC(15,2)` |
| `target_savings_transactions` | Target savings transaction history | `NUMERIC(15,2)` |
| `payment_advices` | Monthly member billing advices | `NUMERIC(12,2)` |
| `payment_advice_distributions` | Payment waterfall distributions | `NUMERIC(12,2)` |
| `loan_approval_steps` | Multi-stage loan approval workflow | - |
| `loan_appeals` | Loan appeal records | - |
| `member_exits` | Member exit/settlement process | `NUMERIC(15,2)` |
| `dividend_periods` | Annual dividend calculation periods | `NUMERIC(5,2)`/`NUMERIC(15,2)` |
| `dividend_allocations` | Individual member dividend allocations | `NUMERIC(15,2)` |
| `system_notifications` | In-app notification system | - |
| `audit_logs` | Immutable audit trail | JSONB for details |
| `manual_bank_payments` | Manual bank payment records | `NUMERIC(15,2)` |
| `paystack_webhook_logs` | Payment gateway webhook logs | JSONB for payload |
| `floating_suspense_deposits` | Unallocated bank suspense records | `NUMERIC(15,2)` |
| `bank_statements` | Reconciled bank statements | - |
| `bank_statement_lines` | Individual bank statement lines | - |
| `cooperative_bank_accounts` | Cooperative operating bank accounts | - |
| `administrative_ledgers` | Administrative fee ledgers | `NUMERIC(12,4)` |
| `member_administrative_accounts` | Member administrative fee balances | - |
| `executive_adjustment_requests` | Maker-checker direct credit/debit requests | `NUMERIC(15,2)` + JSONB |
| `ledger_fee_rules` | Automatic ledger fee calculation rules | `NUMERIC(12,2)` |

### Money Type Assessment (Critical):
✅ **All financial columns use `DECIMAL`/`NUMERIC` (15,2)** - NO FLOAT/DOUBLE precision issues!
- PostgreSQL: Uses `NUMERIC(15,2)` consistently
- MySQL: Uses `DECIMAL(15,2)` consistently
- Firestore: Uses integer kobo representation (`naira_to_kobo()` / `kobo_to_naira()`) to eliminate float drift

---

## 4. STORED PROCEDURES

**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\stored_procedures_contributions.sql`

### MySQL Stored Procedures (legacy):
1. **`process_monthly_contribution`** (lines 19-190)
   - Purpose: Atomic tripartite contribution split into Savings/Share Capital/Welfare
   - Uses `START TRANSACTION` / `COMMIT` / `ROLLBACK` with exception handler
   - Implements statutory waterfall allocation rules

2. **`get_member_consolidated_statement`** (lines 198-230)
   - Purpose: Returns complete 360° member financial standing

3. **`process_new_member_onboarding`** (lines 242-379)
   - Purpose: Member activation with onboarding fee posting and account initialization
   - Uses atomic transaction wrapping

### PostgreSQL Stubs (`scratch/stored_procedures_pg_stubs.sql`):
- All stored procedure logic is **implemented in Python** (`wbmf_db.py`) for Supabase - SQL stored procs are just stub placeholders

---

## 5. ROW-LEVEL SECURITY (RLS) / SUPABASE POLICIES

**File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\supabase_full_migration.sql` lines 704-858

### Critical Security Finding:
**ALL Supabase tables have PERMISSIVE FULL ACCESS RLS policies defined!**

```sql
ALTER TABLE public.system_config ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Permissive full access for system_config" ON public.system_config 
    FOR ALL USING (true) WITH CHECK (true);
```

**Same policy applied to ALL 39 tables - no row-level filtering at all!**
- **Risk:** Any authenticated user with table access can read/write ALL rows in every table
- This effectively disables all RLS security; application-layer RBAC must enforce all access controls

---

## 6. CONCURRENCY & TRANSACTION HANDLING

### Row Locking:
**Extensive use of `SELECT ... FOR UPDATE`** for all balance-modifying operations:
```python
cursor.execute("SELECT * FROM transactions WHERE id = %s FOR UPDATE;", (transaction_id,))
cursor.execute("SELECT * FROM payment_advices WHERE id = %s FOR UPDATE;", (advice_id,))
cursor.execute("SELECT * FROM loans WHERE id = %s FOR UPDATE;", (loan_id,))
```

### Transaction Handling:
- **PostgreSQL:** Connection wrapper enables `autocommit=True` by default (line 449-451), but explicit `conn.commit()`/`conn.rollback()` used for multi-step operations
- **MySQL:** Connection also uses `autocommit=True` by default (line 673)
- Extensive use of explicit transaction boundaries with proper error handling throughout all ledger update operations
- Firestore adapter uses REST API transactions (`begin_transaction`/`commit_transaction`/`rollback_transaction`) with retry logic for optimistic concurrency

---

## SUMMARY OF KEY FINDINGS:

| Category | Risk Level | Details |
|----------|------------|---------|
| **SQL Injection** | LOW | All queries use parameterized placeholders, no unsafe string concatenation |
| **RLS Policies** | CRITICAL | All Supabase tables use permissive "USING (true)" policies - no row security |
| **Hardcoded Credentials** | MEDIUM | Hardcoded fallback Supabase password in source code, default admin passwords |
| **Financial Precision** | SAFE | All money columns use DECIMAL/NUMERIC, Firestore uses kobo integers - NO float issues |
| **Concurrency** | GOOD | Extensive use of SELECT FOR UPDATE row locking, proper commit/rollback |
| **Connection Security** | GOOD | PostgreSQL connections enforce sslmode=require, SSL enforced for production |
| **Stored Procs** | LEGACY | MySQL stored procs are legacy, all logic moved to Python layer |

---

*Audit completed on 2026-12-20, covering all source files analyzed.*

Let me check the admin roles and permissions endpoints for authorization, and also look at the `reset_admin_password` DB function:





































Let me check the email admin endpoints for authorization and look at a few more potential IDOR issues:










































Now I have enough data to compile a comprehensive report. Let me do a few final checks on the `get_member_statement` route and the `_resolve_report_user` function's session handling:











































Let me check the ID card PDF endpoint for auth:














































I now have comprehensive data to compile the full security audit report. Let me finalize by checking the `get_member_statement` route more carefully and the `login-prompts` IDOR:

The `get_member_statement` route at line 1669-1677 uses `member_id != user["id"]` check but does NOT use `_user_is_member` helper. This could be an issue for admin users whose `user["id"]` is like "admin-1" (string) vs member_id (int). Let me verify this is indeed a potential IDOR issue.

Let me also quickly check if there are any exception handlers that leak internals:



Now I have all the data I need. Let me compile the comprehensive security audit report.

---

# SECURITY AUDIT REPORT: Wealthbridge Cooperative Web App
## Authentication, Authorization & Session Security

---

## 1. AUTHENTICATION MECHANISM

### 1.1 Password Hashing

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`
**LINES:** 49, 63-96

```python
DEFAULT_SALT = os.getenv("AUTH_SALT", "wealthbridge_coop_pbkdf2_salt_2026")

def hash_password(password: str, salt: str = None) -> str:
    """
    Derives a 256-bit PBKDF2 hash using 100,000 iterations of SHA-256 with a unique cryptographic salt.
    Format: $pbkdf2-sha256$100000$<salt_hex>$<hash_hex>
    """
    user_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), user_salt.encode("utf-8"), 100000).hex()
    return f"$pbkdf2-sha256$100000${user_salt}${digest}"

def verify_password(plain_password: str, stored_hash: Optional[str], salt: str = None) -> bool:
    # Modern format with embedded per-user salt
    if stored_hash.startswith("$pbkdf2-sha256$"):
        ...
        actual_digest = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), user_salt.encode("utf-8"), iterations).hex()
        return secrets.compare_digest(actual_digest, expected_digest)
    # Legacy format with static global salt
    legacy_salt = salt or DEFAULT_SALT or "wealthbridge_coop_pbkdf2_salt_2026"
    legacy_digest = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), legacy_salt.encode("utf-8"), 100000).hex()
    return secrets.compare_digest(legacy_digest, stored_hash)
```

**RISK:** Modern hashing is salted + iterated (PBKDF2-HMAC-SHA256, 100,000 iterations, per-user 16-byte random salt). However, a legacy fallback exists using a static global salt (`wealthbridge_coop_pbkdf2_salt_2026`) if the `AUTH_SALT` env var is not set. This means any legacy-hashed passwords are vulnerable to rainbow table attacks if the DB is breached.

---

### 1.2 Login Endpoint

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 1056-1088

```python
@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request):
    _enforce_login_rate_limit(request, payload.identifier)
    auth_data = db.authenticate_user(payload.identifier, payload.password)
    auth_data["token"] = _create_session(auth_data["user"]["id"])
    ...
```

**RISK:** Login delegates to `db.authenticate_user()` which checks both `admin_users` and `members` tables. Rate limiting is enforced before authentication.

---

### 1.3 Session / Token Creation & Storage

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 136-157, 352-410

```python
_SESSIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbmf_sessions.json")

def _load_sessions() -> Dict[str, Dict[str, Any]]:
    if os.path.exists(_SESSIONS_FILE):
        with open(_SESSIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {k: v for k, v in data.items() if v.get("expires_at", 0) > now}

def _save_sessions() -> None:
    with open(_SESSIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(_sessions, f)

_sessions: Dict[str, Dict[str, Any]] = _load_sessions()

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def _session_signing_key() -> bytes:
    secret = (
        os.getenv("SESSION_SECRET")
        or os.getenv("SECRET_KEY")
        or (db.fs._sa.get("private_key") if hasattr(db, "fs") and getattr(db.fs, "_sa", None) else None)
        or os.getenv("SUPABASE_DB_URL")
        or "wealthbridge-coop-fallback-session-key"
    )
    return hashlib.sha256(str(secret).encode("utf-8")).digest()

def _sign_session_token(member_id: Any, expires_at: float) -> str:
    payload = json.dumps({"m": member_id, "e": int(expires_at), "n": secrets.token_hex(8)}, ...)
    b64 = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(_session_signing_key(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"

def _create_session(member_id: Any) -> str:
    expires_at = time.time() + SESSION_TTL_SECONDS
    token = _sign_session_token(member_id, expires_at)
    with _auth_lock:
        _sessions[token] = {"member_id": member_id, "expires_at": expires_at}
        _save_sessions()
    if hasattr(db, "fs"):
        db.fs.set_doc("auth_sessions", _token_hash(token), {...})
    return token
```

**RISK - CRITICAL:** The session signing key has a hardcoded fallback `"wealthbridge-coop-fallback-session-key"`. If none of the env vars are set (common in dev/test), an attacker who knows this fallback can forge valid session tokens for any member ID, bypassing authentication entirely. The token is HMAC-SHA256 signed, but the secret is predictable.

**RISK:** Sessions are stored in plaintext in a JSON file (`wbmf_sessions.json`) on disk at the application root. If the file is readable by unauthorized processes or leaked via path traversal, all active session tokens are exposed. The raw token (not a hash) is used as the dictionary key in the file.

**RISK:** Sessions are also stored in Firestore `auth_sessions` collection keyed by SHA-256 hash of the token, which is a better practice for the Firestore path, but the local JSON file still stores raw tokens.

---

### 1.4 Token Validation (get_current_user)

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 426-483

```python
def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme)) -> Dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, ...)
    now = time.time()
    with _auth_lock:
        session = _sessions.get(credentials.credentials)
        if not session:
            _sessions.update(_load_sessions())
            session = _sessions.get(credentials.credentials)
    if not session:
        signed_sess = _verify_signed_session_token(credentials.credentials, now)
        if signed_sess:
            revoked = False
            if hasattr(db, "fs"):
                fs_sess = db.fs.get_doc("auth_sessions", _token_hash(credentials.credentials))
                if fs_sess is not None and float(fs_sess.get("expires_at") or 0) <= now:
                    revoked = True
            if not revoked:
                session = signed_sess
                with _auth_lock:
                    _sessions[credentials.credentials] = session
        elif hasattr(db, "fs"):
            fs_sess = db.fs.get_doc("auth_sessions", _token_hash(credentials.credentials))
            if fs_sess and float(fs_sess.get("expires_at") or 0) > now:
                session = {...}
    ...
    user = db.get_member_authorization_context(session["member_id"])
```

**RISK - CRITICAL:** If the in-memory session dict and the JSON file both miss the token, the code falls back to `_verify_signed_session_token()`. If the HMAC signature verifies (which it will if the attacker knows the fallback key), the session is accepted and added to `_sessions` WITHOUT checking if the user actually exists or is active at that point. The `db.get_member_authorization_context()` is called later, but if it returns a user, access is granted. Combined with the hardcoded fallback key, this means an attacker can forge tokens for any member_id.

**RISK:** There is a 60-second in-memory user cache (line 469-473). If a user's permissions are revoked or the account is disabled, they retain access for up to 60 seconds.

---

### 1.5 Rate Limiting / Brute-Force Protection

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 134-135, 157-158, 328-349

```python
MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_WINDOW_SECONDS = int(os.getenv("LOGIN_WINDOW_SECONDS", "900"))
_login_attempts: Dict[str, List[float]] = {}
_auth_lock = Lock()

def _client_key(request: Request, identifier: str = "") -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}:{identifier.strip().lower()}"

def _enforce_login_rate_limit(request: Request, identifier: str) -> None:
    key = _client_key(request, identifier)
    now = time.time()
    with _auth_lock:
        attempts = [stamp for stamp in _login_attempts.get(key, []) if now - stamp < LOGIN_WINDOW_SECONDS]
        _login_attempts[key] = attempts
        if len(attempts) >= MAX_LOGIN_ATTEMPTS:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, ...)

def _record_failed_login(request: Request, identifier: str) -> None:
    key = _client_key(request, identifier)
    with _auth_lock:
        _login_attempts.setdefault(key, []).append(time.time())
```

**RISK:** Rate limiting is purely in-memory (`_login_attempts` dict). It is NOT persisted to disk or shared across processes/workers. A restart resets all counters. In a multi-worker deployment (e.g., gunicorn with multiple workers), each worker has its own counter, effectively multiplying the limit by the number of workers.

**RISK:** The rate limit key combines IP + identifier. An attacker can bypass by cycling IP addresses or using many different usernames/identifiers against a single IP.

---

### 1.6 Password Reset Flows

**Member Password Reset (admin-initiated):**
**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 1654-1667

```python
@app.post("/api/admin/members/{member_id}/reset-password")
def admin_reset_member_password(member_id: int, user: Dict[str, Any] = Depends(require_permission("manage_members"))):
    with _auth_lock:
        tokens_to_remove = [k for k, v in _sessions.items() if v.get("member_id") == member_id]
        for t in tokens_to_remove:
            _sessions.pop(t, None)
        _save_sessions()
    return db.admin_reset_member_password(member_id, user["id"])
```

**RISK:** Sessions are revoked from the in-memory dict and JSON file, but only for `member_id` as an integer. Admin user sessions (with IDs like `"admin-1"`) would not match. Also, Firestore `auth_sessions` are NOT revoked -- only the local sessions are cleared.

**Admin User Password Reset:**
**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 6367-6381

```python
@app.post("/api/admin/users/{target_id}/reset-password")
def reset_admin_user_password(target_id: int, payload: ResetAdminPasswordRequest, user: Dict[str, Any] = Depends(get_current_user)):
    if not is_admin_management_authorized(user):
        raise HTTPException(status_code=403, detail="Permission denied.")
    ...
    return db.reset_admin_password(admin_id, target_id, payload.new_password)
```

**RISK - CRITICAL:** Resetting an admin user's password does NOT invalidate any existing sessions for that admin user. The compromised admin's session remains valid even after password reset.

**Change Password (self-service):**
**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 1235-1243

```python
@app.post("/api/auth/change-password")
def change_password(payload: ChangePasswordRequest, user: Dict[str, Any] = Depends(get_current_user)):
    return db.change_password(user["id"], payload.old_password, payload.new_password)
```

**RISK - CRITICAL:** Changing password does NOT invalidate existing sessions. If an attacker has obtained a valid session token (e.g., via XSS or session theft), changing the user's password does not kick the attacker out.

**RISK:** The old password IS verified (good) -- confirmed in `wbmf_db.py` lines 1217 and 1230 where `verify_password(old_password, ...)` is called.

---

### 1.7 Logout & Session Invalidation

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 1174-1232

```python
@app.post("/api/auth/logout")
def logout(
    payload: LogoutRequest = LogoutRequest(),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    user: Dict[str, Any] = Depends(get_current_user),
    request: Request = None
):
    if credentials and credentials.credentials:
        with _auth_lock:
            _sessions.pop(credentials.credentials, None)
            _save_sessions()
        if hasattr(db, "fs"):
            db.fs.set_doc("auth_sessions", _token_hash(credentials.credentials), {"expires_at": 0.0})
```

**RISK:** Logout only invalidates the current session token. If the user has multiple active sessions (e.g., from multiple devices), other sessions remain valid.

---

## 2. AUTHORIZATION / RBAC

### 2.1 require_permission Helper

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 486-496

```python
def require_permission(permission: str) -> Callable:
    def dependency(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_roles = set(user.get("roles", []))
        if user.get("primary_role"):
            user_roles.add(user["primary_role"])
        if "SUPER_ADMIN" in user_roles or "PRESIDENT" in user_roles or user.get("is_super_admin"):
            return user
        if permission not in user.get("permissions", []):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, ...)
        return user
    return dependency
```

**RISK:** Both `SUPER_ADMIN` and `PRESIDENT` roles bypass ALL permission checks. This is a "god mode" bypass -- any user with either role can access any endpoint protected by `require_permission()`, regardless of the specific permission required.

---

### 2.2 SUPER_ADMIN / TECHNOLOGY_SYSTEMS_LEAD Auto-Grant All Roles

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`
**LINES:** 871-879, 1097-1104

```python
raw_role = (admin_user.get("role") or "SUPER_ADMIN").upper()
is_super = raw_role in ("SUPER_ADMIN", "TECHNOLOGY_SYSTEMS_LEAD")

if is_super:
    admin_roles = [
        "SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY",
        "FINANCIAL_SECRETARY", "TREASURER",
        "TECHNOLOGY_SYSTEMS_LEAD", "LEGAL_COMPLIANCE_LEAD"
    ]
```

**RISK:** `TECHNOLOGY_SYSTEMS_LEAD` is treated as equivalent to `SUPER_ADMIN` -- it automatically gets ALL roles including PRESIDENT, TREASURER, etc. This means the tech lead has full financial and executive control, which may be an unintended privilege escalation.

---

### 2.3 Routes Missing Permission Dependencies

The following routes under `/api/admin/*`, `/api/accounting/*`, `/api/treasury/*`, and `/api/dividends/*` use inline authorization checks instead of `require_permission()`, but they DO have authorization checks. However, there are some notable patterns:

**Routes with weak/inconsistent authorization (using `get_current_user` + inline check instead of `require_permission`):**

| Route | Line | Auth Check | Risk |
|-------|------|------------|------|
| `GET /api/admin/member/{member_id}/admission-checklist` | 1256 | `approve_kyc` or `manage_members` or `is_executive` | Inline check, not using `require_permission` |
| `GET /api/admin/executive-metrics` | 1321 | `require_permission("view_executive_console")` | OK |
| `POST /api/admin/fines/issue` | 1329 | `require_permission("issue_fines")` | OK |
| `POST /api/admin/payment-advices/recalculate` | 1420 | `is_executive` or `manage_accounting` or `SUPER_ADMIN` | Inline check |
| `PUT /api/admin/config/{config_key}` | 1435 | `is_admin_only` or `is_executive` or `configure_system` or `manage_members` | Inline check; `manage_members` seems too broad for system config |
| `GET /api/accounting/bank-debit-charges` | 1476 | `is_executive` or `manage_accounting` or `SUPER_ADMIN` | Inline check |
| `GET /api/transactions` | 1708 | `view_ledger_audit` or allowed roles or `is_admin_only` | Inline check |
| `PUT /api/transactions/{transaction_id}` | 1748 | Inline role check | Inline check |
| `DELETE /api/transactions/{transaction_id}` | 1785 | Inline role check | Inline check |
| `GET /api/admin/pending-contact-changes` | 1868 | `PRESIDENT`, `GENERAL_SECRETARY`, `SUPER_ADMIN`, or `is_admin_only` | Inline check |
| `POST /api/admin/approve-contact-change` | 1881 | `get_current_user` only -- delegates to DB | **POTENTIAL GAP**: No inline authorization check before calling `db.approve_contact_change()` |
| `POST /api/admin/reject-contact-change` | 1917 | `get_current_user` only -- delegates to DB | **POTENTIAL GAP**: No inline authorization check |
| `GET /api/admin/target-savings` | 2052 | `view_financial_reports`, `view_ledger_audit`, `manage_finances`, or `is_executive` | Inline check |
| `GET /api/admin/group-target-savings` | 2222 | `view_financial_reports`, `view_ledger_audit`, `manage_finances`, or `is_executive` | Inline check |
| `POST /api/admin/group-target-savings/{group_id}/review` | 2234 | `PRESIDENT` or `SUPER_ADMIN` or `is_super_admin` | Inline check |
| `POST /api/admin/group-target-savings/{group_id}/payout` | 2250 | `PRESIDENT`, `SUPER_ADMIN`, `TREASURER`, or `is_super_admin` | Inline check |
| `GET /api/treasury/inward-uploads` | 4569 | `verify_contributions`, `manage_inward_remittances`, `authorize_disbursements`, or `is_executive` | Inline check |
| `POST /api/treasury/process-remittance` | 4599 | `verify_contributions`, `manage_inward_remittances`, or `is_executive` | Inline check |
| `POST /api/treasury/modify-remittance` | 4634 | `modify_remittance`, `PRESIDENT`, `SUPER_ADMIN`, or `is_super_admin` | Inline check |
| `GET /api/accounting/chart-of-accounts` | 5337 | `is_executive` or `manage_accounting`, `view_financial_statements`, `verify_contributions`, `manage_inward_remittances` | Inline check |
| `GET /api/accounting/ledger-fee-rules` | 5353 | `is_executive` or `manage_accounting`, `manage_inward_remittances`, `verify_contributions` | Inline check |
| `POST /api/accounting/ledger-fee-rules` | 5362 | `is_executive` or `manage_accounting` | Inline check |
| `DELETE /api/accounting/ledger-fee-rules/{rule_id}` | 5382 | `is_executive` or `manage_accounting` | Inline check |
| `POST /api/accounting/chart-of-accounts` | 5419 | `is_executive` or `manage_accounting` or `SUPER_ADMIN` | Inline check |
| `POST /api/accounting/sync-transactions` | 5696 (approx) | `is_executive` or `SUPER_ADMIN` | Inline check |
| `POST /api/dividends/simulate` | 5713 | `is_executive` or `simulate_dividends` or `manage_accounting` | Inline check |
| `POST /api/dividends/save-simulation` | 5743 | `is_executive` or `simulate_dividends` or `manage_accounting` | Inline check |
| `GET /api/dividends/periods` | 5759 | `is_executive` or `view_financial_statements` | Inline check |
| `GET /api/dividends/periods/{period_id}` | 5772 | `is_executive` or `view_financial_statements` | Inline check |
| `POST /api/dividends/periods/{period_id}/approve` | 5788 | `approve_dividends`, `PRESIDENT`, or `SUPER_ADMIN` | Inline check |
| `GET /api/admin/email/status` | 4275 | `is_executive` or `is_admin_only` | Inline check |
| `POST /api/admin/email/test` | 4294 | `is_executive` or `is_admin_only` | Inline check |
| `GET /api/admin/email/settings` | 4325 | `is_executive` or `is_admin_only` | Inline check |
| `PUT /api/admin/email/settings` | 4344 | `is_executive` or `is_admin_only` | Inline check |
| `POST /api/admin/email/broadcast` | 4366 | `is_executive` or `is_admin_only` | Inline check |
| `GET /api/admin/users` | 6295 | `is_admin_management_authorized(user)` | Inline check |
| `POST /api/admin/users` | 6308 | `is_admin_management_authorized(user)` | Inline check |
| `PUT /api/admin/users/{target_id}` | 6345 | `is_admin_management_authorized(user)` | Inline check |
| `POST /api/admin/users/{target_id}/reset-password` | 6367 | `is_admin_management_authorized(user)` | Inline check |
| `DELETE /api/admin/users/{target_id}` | 6384 | `is_admin_management_authorized(user)` | Inline check |
| `GET /api/admin/roles-metadata` | 6265 | `is_admin_management_authorized(user)` | Inline check |

**Note:** While these routes have inline checks (not `require_permission`), most do have some form of authorization. The main risk is inconsistency and the possibility of missing checks in routes that delegate authorization to the DB layer.

---

### 2.4 Object-Level Authorization (IDOR Analysis)

#### Protected Routes (have ownership checks):

| Route | Line | Guard Code |
|-------|------|------------|
| `GET /api/members/{member_id}/statement` | 1669-1677 | `if member_id != user["id"] and "view_all_members" not in user["permissions"]` |
| `GET /api/members/{member_id}/profile` | 1826-1836 | `if member_id != user["id"] and "view_all_members" not in user["permissions"]` |
| `POST /api/members/{member_id}/profile` | 1838-1866 | `if member_id != user["id"]` |
| `GET /api/members/{member_id}/target-savings` | 1942-1950 | `if member_id != user["id"] and "view_all_members" not in user["permissions"]` |
| `POST /api/members/{member_id}/target-savings` | 1952-1962 | `if member_id != user["id"] and "manage_members" not in user["permissions"]` |
| `POST /api/members/{member_id}/target-savings/{target_id}/deposit` | 1964-1981 | `if member_id != user["id"] and "manage_finances" not in user["permissions"]` |
| `POST /api/members/{member_id}/target-savings/{target_id}/withdraw` | 1983-2006 | `if member_id != user["id"] and "manage_finances" not in user["permissions"]` |
| `POST /api/members/{member_id}/target-savings/{target_id}/break` | 2009-2039 | `if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive")` |
| `POST /api/members/{member_id}/loans` | 4020-4079 | `if member_id != user["id"]` |
| `GET /api/members/{member_id}/loans` | 4081-4096 | `if member_id != user["id"] and not ({"view_all_members", "credit_committee_approval"}... or user.get("is_executive"))` |
| `POST /api/members/{member_id}/loans/{loan_id}/appeal` | 4447-4473 | `if member_id != user["id"]` |
| `POST /api/members/{member_id}/exit-request` | 5208-5235 | `if member_id != user["id"] and not (user.get("is_executive") or "manage_members" in user.get("permissions", []))` |
| `GET /api/members/{member_id}/exit-request` | 5238-5275 | `if member_id != user["id"] and not (user.get("is_executive") or "manage_members" in user.get("permissions", []))` |
| `GET /api/members/{member_id}/dedicated-account` | 2594-2617 | `if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive")` |
| `GET /api/members/{member_id}/kyc-compulsory-status` | 2620-2630 | `if member_id != user["id"] and "view_all_members" not in user.get("permissions", []) and not user.get("is_executive")` |
| `GET /api/members/{member_id}/onboarding-status` | 2636-2646 | `if member_id != user["id"] and "view_all_members" not in user.get("permissions", []) and not user.get("is_executive")` |
| `POST /api/members/{member_id}/upload-registration-receipt` | 2649-2669 | `if member_id != user["id"] and not user.get("is_executive")` |
| `POST /api/members/{member_id}/squad-registration-success` | 2675-2694 | `if member_id != user["id"] and not user.get("is_executive")` |
| `GET /api/members/{member_id}/financial-health` | 2735-2766 | Uses `_user_is_member(user, member_id)` helper |
| `GET /api/members/{member_id}/payment-advice/current` | 2772-2792 | Uses `_user_is_member(user, member_id)` helper |
| `PUT /api/members/{member_id}/preferred-savings` | 2795-2830 | Uses `_user_is_member(current_user, member_id)` helper |
| `GET /api/members/{member_id}/payment-advices` | 2897-2906 | `if member_id != user["id"] and "manage_finances" not in user.get("permissions", []) and not user.get("is_executive")` |
| `POST /api/members/{member_id}/payment-advice/distribute` | 2909-2931 | `if member_id != user["id"] and "manage_finances" not in user.get("permissions", [])` |
| `GET /api/members/{member_id}/reports/years` | 2994-3000 | `if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive")` |
| `GET /api/members/{member_id}/reports/ledger` | 3003-3018 | `if member_id != user["id"] and "view_financial_reports" not in user.get("permissions", []) and not user.get("is_executive")` |
| `GET /api/members/{member_id}/reports/credits` | 3048-3061 | Same pattern |
| `GET /api/members/{member_id}/reports/debits` | 3091 (approx) | Same pattern |
| `GET /api/members/{member_id}/reports/loans` | 3134-3143 | Same pattern |
| `GET /api/members/{member_id}/id-card` | 3529-3586 | `if member_id != user["id"] and not is_exec` |
| `GET /api/members/{member_id}/roles` | 3893-3905 | Uses `_user_is_member(user, member_id)` helper |
| `POST /api/members/{member_id}/manual-payments` | 4518-4556 | `if member_id != user["id"]` |
| `GET /api/members/{member_id}/remittance-advice` | 4581-4597 | `if member_id != user["id"] and not (...)` |

#### IDOR VULNERABILITY - `GET /api/members/{member_id}/login-prompts`

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 4442-4445

```python
@app.get("/api/members/{member_id}/login-prompts")
def get_member_login_prompts(member_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    """Retrieves active modal alerts/prompts for member."""
    return db.get_login_prompts_for_user(member_id, user.get("member_code", ""), user.get("roles", []))
```

**RISK - IDOR:** No ownership check. Any authenticated user can read login prompts for any member ID by changing the `member_id` parameter. While login prompts may not be highly sensitive, this is a clear IDOR pattern.

---

### 2.5 The `_user_is_member` Helper

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 413-423

```python
def _user_is_member(user: Dict[str, Any], member_id: Any) -> bool:
    user_id = user.get("id", "")
    if isinstance(user_id, str) and user_id.startswith("admin-"):
        return False
    try:
        return int(user_id) == int(member_id)
    except (ValueError, TypeError):
        return str(user_id) == str(member_id)
```

**RISK:** This helper correctly handles admin IDs (prefixed with "admin-") by returning False, which prevents admin users from being treated as the member. However, many routes do NOT use this helper and instead do a direct `member_id != user["id"]` comparison. For admin users where `user["id"]` is a string like `"admin-1"`, comparing `int(member_id) != "admin-1"` would always be True (since int != string in Python), which is actually safe -- admins would never match a member_id. But the reverse is not checked: a member user with `user["id"]` as an integer would correctly be compared.

**RISK:** Inconsistency between routes that use `_user_is_member` and those that do direct comparison could lead to edge case bugs.

---

## 3. SECRETS / CONFIG

### 3.1 Hardcoded Default Passwords

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINE:** 24

```python
DEFAULT_INITIAL_PASSWORD = 'Wealthbridge@2026'
```

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`
**LINES:** 50, 693-694

```python
DEFAULT_INITIAL_PASSWORD = os.getenv("SEED_INITIAL_PASSWORD", "Wealthbridge@2026")
...
user_pass = password or os.getenv("ADMIN_PASSWORD") or "Pass123*"
user_email = (email or os.getenv("ADMIN_EMAIL") or "admin@wealthbridge.ng").strip().lower()
```

**RISK - CRITICAL:** Default admin password is `Pass123*` (hardcoded fallback). Default member password is `Wealthbridge@2026` (hardcoded fallback). If environment variables are not set, these well-known passwords are used. The `ensure_super_admin_exists()` function at startup creates an admin user with these credentials if one doesn't exist.

**RISK:** The registration endpoint at line 1345-1401 defaults to password `Wealthbridge@2026` if no password is provided, and returns the default password in the response (line 1389).

---

### 3.2 Hardcoded Fallback Session Key

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 356-364

```python
def _session_signing_key() -> bytes:
    secret = (
        os.getenv("SESSION_SECRET")
        or os.getenv("SECRET_KEY")
        or (db.fs._sa.get("private_key") if hasattr(db, "fs") and getattr(db.fs, "_sa", None) else None)
        or os.getenv("SUPABASE_DB_URL")
        or "wealthbridge-coop-fallback-session-key"
    )
    return hashlib.sha256(str(secret).encode("utf-8")).digest()
```

**RISK - CRITICAL:** Hardcoded fallback session signing key `"wealthbridge-coop-fallback-session-key"`. Combined with the HMAC verification in `_verify_signed_session_token`, this allows complete authentication bypass if no proper secret is configured.

---

### 3.3 Hardcoded Legacy Salt

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`
**LINE:** 49

```python
DEFAULT_SALT = os.getenv("AUTH_SALT", "wealthbridge_coop_pbkdf2_salt_2026")
```

**RISK:** Hardcoded fallback salt for legacy password hashing. If `AUTH_SALT` is not set and any passwords are in legacy format, they are hashed with a publicly known salt.

---

## 4. CORS, MIDDLEWARE, ERROR HANDLING

### 4.1 CORS Configuration

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 56-79

```python
_configured_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
_default_origins = [
    "http://localhost:8088", "http://127.0.0.1:8088",
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:8000", "http://127.0.0.1:8000",
    "https://app.wealthbridge.ng", "https://wealthbridge.coop"
]
ALLOWED_ORIGINS = list(set(_default_origins + _configured_origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**RISK:** The `allow_origin_regex` pattern `^https?://(localhost|127\.0\.0\.1)(:\d+)?$` allows ANY port on localhost/127.0.0.1. This is generally acceptable for development but could be a risk if a malicious app is running on localhost.

**RISK:** `allow_credentials=True` combined with `allow_origins` containing specific domains is acceptable, but the wildcard-like regex for localhost could be exploited if an attacker can run code on localhost.

---

### 4.2 Error Handling - Information Leakage

**PATTERN:** Throughout the entire codebase, exception handlers return `str(e)` in HTTP 500 responses:

```python
except Exception as e:
    raise HTTPException(status_code=500, detail=str(e))
```

This pattern appears in **over 100 locations** across `wbmf_api.py` (lines 1243, 1254, 1271, 1296, 1316, 1327, 1340, 1417, 1433, 1473, 1484, 1493, 1503, 1552, 1631, 1642, 1652, 1667, 1698, 1745, 1782, 1824, 1836, 1866, 1879, 1915, 1937, 1950, 1962, 1981, 2006, 2040, 2060, 2085, 2093, 2101, 2111, 2134, 2144, 2154, 2164, 2174, 2184, 2201, 2219, 2231, 2247, 2262, ... and many more).

**RISK:** Returning raw exception messages (`str(e)`) to clients can leak internal implementation details such as:
- Database schema information (table names, column names)
- SQL query fragments
- File paths
- Internal API endpoints
- Stack traces (if the exception message includes them)

This is a pervasive issue across the entire API.

---

### 4.3 No Global Exception Handler

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`

**RISK:** No `@app.exception_handler(Exception)` or similar global handler is defined. FastAPI's default exception handler for unhandled exceptions returns a 500 with `{"detail": "Internal Server Error"}` which is safe, but the pervasive pattern of catching `Exception` and returning `str(e)` in detail bypasses this safety.

---

### 4.4 Unauthenticated Endpoints

The following endpoints have NO authentication requirement:

| Route | Line | Purpose |
|-------|------|---------|
| `GET /health` | 95 | Health check |
| `GET /` | 1403 | Serves index.html |
| `GET /api/config` | 1407 | System configuration |
| `POST /api/register` | 1345 | Member registration |
| `GET /api/squad/public-key` | 2309 | Squad public key |
| `POST /api/squad/webhook` | 2423 | Squad webhook (HMAC verified) |
| `GET /api/marketplace/health` | marketplace_api.py:1069 | Marketplace health |

**RISK - `/api/config`:** Returns system configuration without authentication. While this may be intentional for client-side config, it could leak sensitive operational parameters.

---

## 5. ADDITIONAL FINDINGS

### 5.1 Session Token in URL Query Parameter

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 2971-2991 (`_resolve_report_user`), used by PDF download endpoints

```python
def _resolve_report_user(request: Request, token: Optional[str] = None) -> Dict[str, Any]:
    auth_token = None
    auth_hdr = request.headers.get("authorization", "")
    if auth_hdr.lower().startswith("bearer "):
        auth_token = auth_hdr[7:].strip()
    elif token:
        auth_token = token.strip()
```

**RISK:** Session tokens can be passed via URL query parameter (`?token=`). This means tokens can appear in:
- Browser history
- Server access logs
- Referrer headers
- Proxy logs

Affected endpoints:
- `GET /api/members/{member_id}/reports/ledger/pdf` (line 3021)
- `GET /api/members/{member_id}/reports/credits/pdf` (line 3064)
- `GET /api/members/{member_id}/reports/debits/pdf` (line 3107)
- `GET /api/members/{member_id}/reports/loans/pdf` (line 3146)
- `GET /api/members/{member_id}/payment-advice/current/pdf` (line 2832)
- `GET /api/members/{member_id}/id-card/pdf` (line 3587)
- `GET /api/loans/{loan_id}/offer-schedule/pdf` (line 5388)

---

### 5.2 File Upload - No Virus Scanning, Path Traversal Checked

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`
**LINES:** 3636-3672

```python
@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), user: Dict[str, Any] = Depends(get_current_user)):
    allowed_extensions = {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".docx", ".doc", ".txt"}
    ext = os.path.splitext(file.filename)[1].lower()
    ...
    safe_name = f"wmc_{user['id']}_{int(time.time())}_{secrets.token_hex(4)}{ext}"
    dest_path = os.path.join(upload_dir, safe_name)
```

**RISK:** File uploads are accepted from any authenticated user. No malware/virus scanning is performed. The filename is sanitized (randomized), which prevents path traversal, but malicious file content (e.g., malware-laced documents) could be stored and served.

---

### 5.3 Marketplace API - Admin Authorization

**FILE:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\marketplace_api.py`
**LINES:** 303-320

```python
def _is_marketplace_admin(user: Dict[str, Any]) -> bool:
    roles = set(user.get("roles", []) or [])
    if user.get("primary_role"):
        roles.add(user["primary_role"])
    return bool(
        user.get("is_admin_only")
        or user.get("is_executive")
        or user.get("is_super_admin")
        or roles.intersection(MARKETPLACE_ADMIN_ROLES)
        or "manage_marketplace" in (user.get("permissions", []) or [])
    )
```

**RISK:** `is_admin_only` and `is_executive` flags grant marketplace admin access. This is consistent with the broader RBAC model but means any executive can manage the marketplace, which may be broader than intended.

---

## SUMMARY OF CRITICAL FINDINGS

| # | Severity | Finding | File:Line |
|---|----------|---------|-----------|
| 1 | **CRITICAL** | Hardcoded fallback session signing key allows complete auth bypass | wbmf_api.py:356-363 |
| 2 | **CRITICAL** | Default admin password `Pass123*` used if env var not set | wbmf_db.py:693 |
| 3 | **CRITICAL** | Password change does not invalidate existing sessions | wbmf_api.py:1235-1243 |
| 4 | **CRITICAL** | Admin password reset does not invalidate admin sessions | wbmf_api.py:6367-6381 |
| 5 | **HIGH** | Sessions stored in plaintext JSON file on disk | wbmf_api.py:136-154 |
| 6 | **HIGH** | Rate limiting is in-memory only (reset on restart, per-worker) | wbmf_api.py:157, 333-349 |
| 7 | **HIGH** | Pervasive `str(e)` in error responses leaks internal details | wbmf_api.py: 100+ locations |
| 8 | **HIGH** | IDOR: `GET /api/members/{member_id}/login-prompts` has no ownership check | wbmf_api.py:4442-4445 |
| 9 | **HIGH** | Session tokens accepted via URL query parameter (leak risk) | wbmf_api.py:2971-2991 |
| 10 | **MEDIUM** | PRESIDENT role bypasses all permission checks (god mode) | wbmf_api.py:491 |
| 11 | **MEDIUM** | TECHNOLOGY_SYSTEMS_LEAD gets all roles including PRESIDENT/TREASURER | wbmf_db.py:872-879 |
| 12 | **MEDIUM** | Default member password `Wealthbridge@2026` in code | wbmf_api.py:24, wbmf_db.py:50 |
| 13 | **MEDIUM** | Legacy password hashing uses static global salt | wbmf_db.py:49, 94 |
| 14 | **MEDIUM** | 60-second user permission cache delays revocation | wbmf_api.py:469-473 |
| 15 | **MEDIUM** | `/api/config` accessible without authentication | wbmf_api.py:1407-1417 |

Discovery is complete. Now let me directly verify the highest-severity findings before reporting, since I must not rely on unverified claims.

Verified. The hardcoded production Supabase password ([wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L507-L510)), the forgeable session key ([wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L354-L362)) and the "verified: True on failure" payment check ([squad_service.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L229-L245)) are all real. Let me verify the core financial workflows before compiling findings.

I've completed Stage 1 (discovery) and the core of Stage 2 (code/security/financial audit), verifying the top findings directly in source. Here's the consolidated status.

## Stage 1 — Architecture Overview

**Stack:** Python **FastAPI** monolith (`app.py` → `wbmf_api.py`, 227+ routes) + vanilla-JS SPA (`index.html` ~7.6k lines, `app.js`) + service worker PWA.

| Layer | Key files |
|---|---|
| API | [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py) (core), [marketplace_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py) (Stage 1–8 marketplace, 80 routes) |
| Data | [wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py) + `wbmf_firestore_*.py`. **Dual backend:** PostgreSQL/Supabase (prod) and MySQL (legacy) |
| Integrations | Squad/GTCO, Paystack, VerifyMe, SureGift, SMTP/Resend, Google Drive |
| Frontend | `app.js`, `db_local.js` (Dexie/IndexedDB offline), `sync.js`, `sw.js` |
| Tests | 20+ modules in `tests/` + repo root |

**Data flow:** SPA (localStorage Bearer token) → FastAPI (Bearer HMAC-signed session) → `wbmf_db` (parameterized SQL, `SELECT … FOR UPDATE`, `DECIMAL/NUMERIC` money) → double-entry GL (`journal_entries`). Marketplace settlement posts `Dr 1050 / Cr 2010 / Cr 4090`.

## Stage 2 — Verified Findings (I read the exact code)

**CRITICAL**
1. **Hardcoded production DB credential.** [wbmf_db.py#L507-L510](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L507-L510) commits the Supabase URL **with the postgres password in plaintext**. Must be rotated + removed.
2. **Forgeable session tokens → auth bypass.** [wbmf_api.py#L354-L362](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L354-L362): signing key falls back to `SUPABASE_DB_URL` or a hardcoded constant, so any leaked/known value lets an attacker mint a valid token for **any member id**.

**HIGH**
3. **Payment verification fails OPEN.** [squad_service.py#L229-L245](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L229-L245): on any non-200 or exception, `verify_transaction` returns `verified: True`.
4. **Sessions not invalidated** on password change ([L1235](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L1235-L1243)) or admin reset ([L6367](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L6367-L6381)).
5. **Hardcoded default passwords** (`Wealthbridge@2026`, `Pass123*`) at [wbmf_db.py#L50](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L49-L50) and used in UI.
6. **Plaintext session file** `wbmf_sessions.json` (raw tokens) on disk.
7. **Stored XSS**: unescaped member data in `innerHTML` (member/KYC tables, `onclick` handlers) in `app.js`.
8. **Info leak**: `detail=str(e)` in 100+ handlers; hardcoded Paystack **secret** test key in `paystack_service.py`.
9. **Permissive Supabase RLS** `USING(true)` on all tables (via migration file).

**MEDIUM:** IDOR on `/api/members/{id}/login-prompts`; token passed via URL query param on PDF downloads; in-memory-only rate limiting; `TECHNOLOGY_SYSTEMS_LEAD` auto-granted all roles; legacy static password salt.

**Positives verified:** parameterized SQL (no injection found), `SELECT … FOR UPDATE` row locking, `DECIMAL/NUMERIC` money + kobo integers (no float drift), transactional settlement, SW correctly excludes `/api/` from cache, IndexedDB strips BVN/NIN/tokens, email/PDF output escaped.

Stage 4 requires me to review the proposed changes with you before editing the financial/security core. Two decisions:

Understood: **CRITICAL-only** scope, and you want **Supabase removed completely**. Before I touch the DB layer I need to understand exactly how Supabase is wired in, because removing it can break the app if it's still serving as the PostgreSQL backend. Let me investigate the coupling.

Important nuance: the app has **dual DB adapters** (MySQL + PostgreSQL/psycopg2, plus a Firestore adapter). "Remove Supabase" could mean just stripping the hardcoded Supabase credentials/config, or tearing out the entire PostgreSQL path. Let me pin down what actually drives the runtime engine.

Now the picture is clear. Engine selection is at [wbmf_api.py#L81-L85](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L81-L85): `DB_ENGINE=firestore` → Firestore, else `WealthbridgeDB()` (MySQL or Postgres). Because `_resolve_pg_url()` always returned the hardcoded Supabase URL, **the app silently connects to Supabase Postgres by default** ([wbmf_db.py#L556](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L556)). Let me map every Supabase reference before removing it.

Now I have the complete Supabase footprint. Let me record the plan and read the exact auth/session code I'll be changing.

I have full clarity now. Starting the CRITICAL remediation. First, remove the hardcoded Supabase credentials and coupling in [wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py).

Let me verify the final state of the edited region since edits were batched.

The edits appear to have been reverted by parallel write races. I'll re-apply them sequentially. Starting with removing the hardcoded Supabase credential block.

Sequential now. Removing `supabase` from the engine list.

The file is actually in a mixed state. Let me get the authoritative current status.

Good — hardcoded credentials are gone. Now the remaining textual Supabase references.

Now [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py) — FIX C2 (session signing key) and the Supabase reference in health check.

Now [config.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/config.js) — remove the Supabase client config block.

I'll continue with FIX C1 (complete Supabase removal). Let me first map all remaining Supabase references.

Let me examine the specific Supabase references in runtime files.

I've mapped the full Supabase footprint. Before I make destructive changes, I need to confirm scope — some items are runtime code (safe to clean), while others are SQL schema files and guides.

Key finding: the app's **entire** database is PostgreSQL (Supabase is just hosted Postgres). So "removing Supabase" means removing the *branding/references*, while the app still uses `DATABASE_URL` PostgreSQL. The `supabase_schema.sql` files are actually the Postgres schema.

Scope confirmed: clean runtime+config, rename schema SQL, delete Supabase-only guides/connector scripts. Let me update my plan and inspect the remaining files.

Starting FIX C1a. Let me read the config files fully.

Now applying FIX C1a edits — cleaning `.env.example`.

Now cleaning `render.staging.yaml`.

Now cleaning the `pooler.supabase` keyword in `app.js` and `_app_head.js`.

Now the `db_local.js` comment.

Runtime/config cleanup (C1a) done. Now inspecting the SQL and utility files for C1b/C1c.

Terminal output isn't captured in this environment. Let me read the SQL files directly.

Both root and `sql/` copies look identical. Let me find all internal `supabase`/RLS references inside the SQL files before renaming.

Let me confirm the exact headers of the remaining SQL files.

All Supabase-specific scripts and schema files confirmed. Now scrubbing the "SUPABASE" header text in the 6 schema/seed SQL files.

Now renaming the 6 SQL files to drop the `supabase_` prefix.

SQL renamed. Now inspecting the remaining Supabase files/scripts before deletion.

Deleting the Supabase-only connector scripts and guides.

Now scrubbing internal Supabase references in the general-purpose utility scripts. Let me read them.

Read `migrations/wipe_test_data.py` to confirm it's a duplicate.

Confirmed duplicate. Now rewriting the dev utility scripts to remove Supabase (and the hardcoded MySQL password in the wipe scripts).

C1d mostly done. Let me re-scan for any remaining Supabase references.

A few remaining references. Fixing the seed header inside the two `postgres_full_migration.sql` files and reading the system doc sections.

Updating the system documentation references.

Now let me view the doc's structure to add a change-log entry.

FIX C1 complete (runtime/config cleaned, schema SQL renamed, Supabase-only scripts/guides deleted, utility scripts + system doc updated). Now FIX C3 — session invalidation on password change. Let me read the relevant endpoints.

---

**User**

the major  file is now on firestore, using nosql, 

**Assistant**

Understood — thanks for clarifying: the primary datastore is now **Firestore (NoSQL)** via the `wbmf_firestore*.py` adapters (`DB_ENGINE=firestore`). That validates the Supabase removal (Supabase was only ever hosting Postgres) and means the auth/session fixes must hold on the Firestore path too. Let me inspect the session-revocation and Firestore session code before editing.

`query_eq` returns `_doc_id`, so I can revoke Firestore session docs by member. Let me confirm the admin id format and the frontend's password-change flow.

Let me check the frontend's global 401 handling to avoid breaking UX.

Continuing FIX C3 (session invalidation on password change/reset) on both the SQL and Firestore session stores. Let me read the exact current code first.

Now let me check how the frontend stores the auth token and the change-password handler.

Now implementing FIX C3. First, add the `_revoke_sessions_for` helper after `_create_session`.

---

