# Read Wealthbridge Marketplace Project

> **Workspace:** c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP

---

**User**

`/c:/Users/Qadebowale/Desktop/The Official Corporators/WEALTHBRIDGE_WEB_APP/# PROJECT WEALTHBRIDGE MARKETPLACE.txt`
read and treat

**Assistant**

I'll read the spec and start by inspecting the existing application. Let me do a quick memory pass and explore the project structure.

This is a large, mature app (Flask/FastAPI + PostgreSQL/Supabase, ~800KB backend & frontend files). I'll inspect it in depth via parallel research agents plus direct reads before proposing anything.

I'll analyze the frontend of the WEALTHBRIDGE_WEB_APP project systematically. Let me start by exploring the file structure and then examining each file in detail.

I'll analyze the database schema systematically. Let me start by exploring the project structure and locating all relevant files.

I'll analyze the backend of the WEALTHBRIDGE_WEB_APP project systematically. Let me start by exploring the project structure and the key files mentioned.

Good, I found all the key files. Now let me examine each one in detail. Given the large file sizes (index.html 675KB, app.js 786KB), I'll need to read them strategically.


Now let me read the key files to understand the database setup. I'll start with the env file, the main schema files, and the migration guide.


Now let me examine the beginning of index.html and app.js to understand the structure, then search for key patterns.


Now let me read the key configuration and entry point files:


Now let me read the wbmf_cooperative_schema.sql, the full migration file (first portion to understand structure), the wbmf_db.py to understand the database engine, and some migration scripts.



Good start. Now let me search for key patterns across the codebase to answer the specific questions.



Now let me examine the wbmf_api.py file to understand the API structure. Since it's large (264KB), I'll read it in sections:



Let me now check the wbmf_db.py for the database engine selection logic, the stored procedures file, and look at the full migration file size/content structure. Let me also check for KYC tables and any additional tables not in the supabase_schema.



Let me continue reading more routes and the auth functions:



Let me dig deeper into the routing mechanism, dashboard structure, and marketplace-related code.



Let me continue reading more routes and examine key sections:




Now let me check the KYC schema migration, governance migration, and the developer handover manual for additional context. Let me also look at the wbmf_db.py connection logic more closely.





Now let me look at the dashboard structure, login flow, and more details about the app structure.





Let me continue reading the auth and RBAC functions, plus the loan section:





Now let me examine the wbmf_db.py file for the database layer, member model, and accounting functions:







Now let me check the remaining migration scripts and look for more details on specific tables. Let me also check the supabase_full_migration.sql for any additional content beyond the schema (like seed data, indexes, FKs).






Let me look at the dashboard page structure in index.html, the executive desk system, and more about the UI structure.






Let me read the WealthbridgeDB class definition, connection method, and authenticate_user:









Now let me check for the remaining tables and look at the full supabase migration file structure. Let me also check for any KYC-specific tables, sessions, and the paystack migration.








Now let me look at the switchExecutiveDesk function, the dashboard page structure in HTML, and the CSS variables.






Let me continue reading the member model, loan functions, and accounting functions:











Let me get more details about the app structure, the executive page, and the modal system.








Now let me check for the translate_mysql_to_postgres function and verify some details about the loan approval workflow, and check for any sessions table.











Let me search for accounting/ledger functions and the loan application flow:
















Let me read the switchExecutiveTab function, AVAILABLE_SHORTCUTS, and check for the modal system patterns more thoroughly.








Let me read the key loan and accounting functions:


















Let me now check for the statutory loan products migration and look at the loan approval workflow in more detail. Also, let me verify the total line count of the supabase_full_migration.sql and check the end of the file for any additional objects.
















Let me now look at the accounting/ledger functions and the notification system:






















Now let me get a sense of the total app.js file size and structure by looking at the end sections and any routing setup. Let me also check if there are any marketplace pages that were mentioned.







Let me now look at the upload handling, squad_service.py, paystack_service.py, and migration scripts:
























Now I have a comprehensive understanding of the database schema. Let me compile the final technical report with all the findings.

---

## WEALTHBRIDGE_WEB_APP Database Schema Technical Report

This report analyzes the database architecture of the WEALTHBRIDGE_WEB_APP project, based on the primary schema files and migration scripts.

### 1. Database Technology: Dual-Engine Architecture (MySQL + Supabase PostgreSQL)

The project uses a **dual-database adapter architecture** supporting both:
- **Legacy MySQL 8.0** (local development fallback, port 3306)
- **Supabase PostgreSQL** (cloud production, `pdbirqjqcsuhdmzbtyel.supabase.co`)

**Evidence from files:**
- `.env.example` lines 7-18: Contains connection strings for both MySQL (`DB_HOST=127.0.0.1:3306`) and Supabase PostgreSQL (`SUPABASE_DB_URL=postgresql://postgres.pdbirqjqcsuhdmzbtyel...`)
- `wbmf_db.py` lines 500-686: Implements a `WealthbridgeDB` class with dual connection logic using `psycopg2` for PostgreSQL and `mysql.connector` for MySQL
- `docs/SUPABASE_MIGRATION_GUIDE.md` line 18: Explicitly states the transition from local MySQL to Supabase Cloud PostgreSQL
- `wbmf_db.py` lines 294-326: Contains a `translate_mysql_to_postgres()` function that transparently converts MySQL dialect to PostgreSQL syntax (backticks, `CURDATE()`, `DATE_ADD()`, `ON DUPLICATE KEY UPDATE`)

### 2. Complete Table List (39 Total Tables, Grouped by Domain)

**Members & KYC Domain:**
| Table | Purpose |
|-------|---------|
| `system_config` | System configuration key-value store |
| `roles` | RBAC role definitions |
| `permissions` | Granular permission definitions |
| `role_permissions` | Many-to-many role-permission mapping |
| `admin_users` | Executive/admin user accounts |
| `members` | Core member registry with KYC fields |
| `next_of_kin` | Member beneficiary/next of kin |
| `member_roles` | Many-to-many member-role assignments |
| `officers` | Elected society officer portfolios |
| `contact_change_approvals` | Pending contact change approval trail (MySQL only) |

**Savings & Contributions Domain:**
| Table | Purpose |
|-------|---------|
| `savings_accounts` | Regular savings balances |
| `share_accounts` | Member share capital equity |
| `welfare_accounts` | Welfare solidarity pool contributions |
| `target_savings_accounts` | Voluntary goal-based savings envelopes |
| `target_savings_transactions` | Target savings transaction audit trail |
| `transactions` | Unified member transaction ledger |
| `payment_advices` | Monthly billing/payment advices |
| `payment_advice_distributions` | Remittance waterfall distribution records |
| `disciplinary_fines` | Disciplinary fine issuance |
| `manual_bank_payments` | Manual bank transfer receipts |
| `paystack_webhook_logs` | Paystack payment webhook audit logs |

**Loan & Credit Domain:**
| Table | Purpose |
|-------|---------|
| `loan_products` | Configurable loan product definitions |
| `loans` | Core loan application and status tracking |
| `loan_approval_steps` | Multi-stage approval audit trail |
| `loan_guarantors` | Loan guarantor consents and encumbrances |
| `loan_repayments` | Individual loan installment tracking |
| `loan_appeals` | Loan appeal/review records |

**Accounting & Ledger Domain:**
| Table | Purpose |
|-------|---------|
| `chart_of_accounts` | Double-entry general ledger accounts |
| `journal_entries` | Immutable journal entry headers |
| `journal_entry_lines` | Individual debit/credit line items |
| `dividend_periods` | Dividend simulation and distribution periods |
| `dividend_allocations` | Individual member dividend allocations |

**Governance & Compliance Domain:**
| Table | Purpose |
|-------|---------|
| `general_meetings` | Meeting records and minutes |
| `meeting_attendance` | Meeting attendance tracking |
| `member_exits` | Member withdrawal/estate settlement records |
| `welfare_claims` | Welfare benefit claim records |
| `audit_logs` | Tamper-evident immutable audit trail |
| `system_notifications` | In-app notification system |

**Marketplace Domain:**
| Table | Purpose |
|-------|---------|
| `marketplace_merchants` | CO-CARE marketplace approved merchants |
| `marketplace_products` | Marketplace product catalog |

*Source: `sql/supabase_schema.sql` lines 1-698, `wbmf_cooperative_schema.sql` lines 1-390*

### 3. Financial Column Typing (All Use Precise NUMERIC/DECIMAL)

**All monetary fields use `NUMERIC(15,2)` or `DECIMAL(15,2)` with 2 decimal places — NEVER float/double.** Examples:

- `members.monthly_income_verified NUMERIC(15,2)` (`sql/supabase_schema.sql` line 93)
- `savings_accounts.total_balance NUMERIC(15,2)` (`sql/supabase_schema.sql` line 211)
- `loans.principal_amount NUMERIC(15,2)` (`sql/supabase_schema.sql` line 393)
- `payment_advices.total_expected_amount NUMERIC(12,2)` (`sql/supabase_schema.sql` line 314)

**Generated column example:**
```sql
available_balance NUMERIC(15,2) GENERATED ALWAYS AS (total_balance - encumbered_balance) STORED
```
*Source: `sql/supabase_schema.sql` line 213*

### 4. Primary Key / ID Conventions

- **Serial/Integer IDs**: All tables use `SERIAL PRIMARY KEY` (PostgreSQL) or `INT AUTO_INCREMENT` (MySQL) as the primary key (`id`)
- **Business key format**: `member_code VARCHAR(20)` uses format `WMC-YYYY-NNN` (e.g., `WMC-2026-001`)
- **Unique natural keys**: 
  - `member_code`, `email`, `phone` are unique in the `members` table
  - `transaction_ref`, `advice_reference`, `loan_reference` are all unique string identifiers
  - `account_code` for GL accounts follows a hierarchical numeric format (e.g., `1010`, `1020`, etc.)

*Source: `sql/supabase_schema.sql` lines 73, 162, 281, 300, 390*

### 5. Row-Level Security, Foreign Keys, Indexes, and Migration System

**Row-Level Security (RLS):** All 39 tables have `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` with permissive full-access policies currently applied. *Source: `sql/supabase_schema.sql` lines 704-858*

**Foreign Key Constraints (MySQL schema):**
```sql
FOREIGN KEY (member_id) REFERENCES members(id) ON DELETE CASCADE
FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
-- ... many more referential integrity constraints
```
*Source: `wbmf_cooperative_schema.sql` lines 102-393*

**Indexes:** Each table has performance indexes on status columns, member_id foreign keys, and frequently queried fields.

**Migration Application:**
- **Supabase migration:** Run via `apply_supabase_migration.py` which connects to Supabase using `psycopg2` and executes the full schema + seed data
- **Incremental migrations:** Individual migration scripts exist in `migrations/` and root (`migrate_*.py`) for adding new tables/columns incrementally
- **Stored Procedures:** Legacy MySQL stored procedures exist in `stored_procedures_contributions.sql` for `process_monthly_contribution()`, `get_member_consolidated_statement()`, and `process_new_member_onboarding()` — these handle the tripartite ledger waterfall allocation logic

### 6. Loan Approval Workflow Statuses

**Loan approval stages (from `wbmf_db.py` and migration scripts):**
1. **Initial stage:** `GUARANTOR_CONSENT` (if guarantors are required) or `CREDIT_COMMITTEE` (0% approval)
2. **Stage progression:** 
   - `CREDIT_COMMITTEE` → 33% → `FINANCIAL_SECRETARY`
   - `FINANCIAL_SECRETARY` → 66% → `TREASURER`
   - `TREASURER` → 100% approval → disbursement
3. **Loan status enum:** `PENDING`, `PARTIAL`, `PAID`, `OVERDUE`
4. **Approval tracking:** All approvals are immutable logged in the `loan_approval_steps` table with officer role, action, and timestamp

*Source: `wbmf_db.py` lines 7097-7964, `sql/supabase_schema.sql` lines 388-444*

### 7. Marketplace-Related Tables

**Two marketplace tables already exist in the schema:**
- `marketplace_merchants` (`sql/supabase_schema.sql` lines 500-507): Tracks approved member merchants with status `PENDING_APPROVAL`/`APPROVED`/`SUSPENDED`
- `marketplace_products` (`sql/supabase_schema.sql` lines 512-522): Product catalog with pricing, financing eligibility, and stock quantity

**Related context:** These tables support the "CO-CARE Marketplace" — a member marketplace where members can access 0% financing for household assets via the General Purchase Loan product (`product_code='GENERAL_PURCHASE_LOAN'`). *Source: `migrate_statutory_loan_products.py` lines 58-70*

### 8. General Ledger / GL Structure

The double-entry accounting system uses:
1. **`chart_of_accounts` table:** Account hierarchy with types: `ASSET`, `LIABILITY`, `EQUITY`, `INCOME`, `EXPENSE` (e.g., `1010` = Polaris Bank Escrow, `2010` = Member Savings Deposits, `3010` = Share Capital)
2. **`journal_entries` table:** Header for each transaction with `entry_number`, `total_debit`, `total_credit`, balanced flag, and source module
3. **`journal_entry_lines` table:** Individual line items with `line_type` (DEBIT/CREDIT), amount, and account reference
4. **Guarantee:** All entries maintain `total_debit = total_credit` = 0 balance invariant per cooperative audit requirements

*Source: `migrate_accounting_and_dividends.py` lines 22-78, `sql/supabase_schema.sql` lines 158-203*

Let me search for notification creation and look at migration scripts:


























Perfect! Now I have all the information I need. Let me compile the comprehensive technical report.

---

# WEALTHBRIDGE_WEBAPP Frontend Technical Analysis Report

## Summary of Key Findings

This report is based on analysis of the frontend codebase at `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP`. Below are the detailed findings for each question:

---

## 1. SPA vs Server-Rendered & Routing Mechanism

**This is a pure Single-Page Application (SPA)** with client-side hash routing, no full page reloads.

**Files & mechanism:**
- **Routing system:** `app.js#L1590-L1726` implements hash-based routing
- **Route definition:** `VALID_ROUTES = ["landing", "dashboard", "dues", "targets", "loans", "health", "profile", "executive"]` at `app.js#L1594`
- **Key functions:**
  - `getHashRoute()` (`app.js#L1595-L1599`) - parses `window.location.hash`
  - `navigateTo(route)` (`app.js#L1601-L1605`) - changes URL hash to trigger navigation
  - `handleRoute()` (`app.js#L1607-L1725`) - main route handler with guards and view toggling
- **View switching mechanism:** At `app.js#L1664-L1677`, the system toggles CSS `hidden` class on page divs:
  ```javascript
  pages.forEach(p => {
    const el = document.getElementById(`page-${p}`);
    if (p === route) el.classList.remove("hidden");
    else el.classList.add("hidden");
  });
  ```
- **Initialization:** At `app.js#L1152`, the router listens for `hashchange` events:
  ```javascript
  window.addEventListener("hashchange", handleRoute);
  ```
- **Route guards:** `handleRoute()` includes authentication checks, role-based redirection, and registration fee gating at `app.js#L1610-L1631`

**In index.html, pages are defined as separate div elements:**
- `public-landing-view` (`index.html#L1489`)
- `app-workspace-view` (`index.html#L2010`) containing:
  - `page-dashboard` (`index.html#L2289`)
  - `page-dues` (`index.html#L2615`)
  - `page-targets` (`index.html#L2981`)
  - `page-loans` (`index.html#L3054`)
  - `page-health` (`index.html#L3178`)
  - `page-profile` (`index.html#L3293`)
  - `page-executive` (`index.html#L3577`)

---

## 2. Dashboard Architecture & Sections

The dashboard system has two distinct dashboard types: **Member Dashboard** and **Executive/Admin Dashboard**.

### Member Dashboard (`page-dashboard` at `index.html#L2289`)
Rendered in `app.js` via `handleRoute()` calls when route is "dashboard" at `app.js#L1691-L1701`. It loads:
- `loadAuthenticatedMember()` - member profile data
- `renderDashboardShortcuts()` - customizable shortcut bar
- `loadMemberCurrentPaymentAdvice()` - billing info
- `loadCooperativeBankAccounts()` - account balances
- `loadMemberUnifiedLedger()` - transaction history
- `loadMemberDedicatedAccount()` - virtual account info
- `loadMemberTargetSavings()` - savings goals
- `loadMemberAdministrativeLedgers()` - fees/dues
- `refreshTransactions()` - transaction feed

**Main member dashboard sections (`index.html#L2289-L2454`):**
1. **Top Member Status Bar** - avatar, role badge, KYC completion meter, view switcher
2. **Favorite Shortcuts Bar** - customizable quick access buttons (configurable via `renderDashboardShortcuts()` at `app.js#L13579`)
3. **Financial Metric Cockpit (4 cards):**
   - Regular Savings balance (`stat-savings`)
   - Share Equity holdings (`stat-shares-amount`)
   - 2× Borrowing Capacity (`stat-loan-limit`)
   - Total Monthly Advice (`stat-dash-monthly-advice`)
4. **GTSquad Dedicated Virtual Account** - payment transfer info
5. **Passbook Ledger View** - transaction history
6. **Payment Advice Summary** - dues breakdown
7. **Quick Links to other pages**

**Available shortcuts (`app.js#L13560-L13567`):**
- Dues & Payments
- Financial Health
- Apply for Loan
- Target Savings
- Digital ID Card
- My Profile & KYC

### Executive/Admin Dashboard (`page-executive` at `index.html#L3577`)
Rendered when admin/executive users log in, redirect from `handleRoute()` at `app.js#L1617-L1619`.

**Executive Desk Structure (`app.js#L4-L50`):**
The executive console uses a multi-level tab system defined in `EXECUTIVE_DESKS`:
1. **Membership & Admissions Desk** - subtabs: Member Registry, Admissions & KYC Queue, Exits & Settlement
2. **Treasury & Banking Desk** - subtabs: Finance Desk, Payments Desk, Bank Reconciliation
3. **Credit & Facilities Desk** - subtabs: Loans & Appeals, Target Savings
4. **Accounting & Audit Desk** - subtabs: General Ledger, Audit Trail, Dividends & Surplus, Reports & Backups
5. **Governance & Config Desk** - subtabs: President & Board, Roles & Access, System Config

**Executive dashboard function flow:**
- `switchExecutiveDesk(deskKey)` (`app.js#L14520-L14550`) - switches between main desk categories
- `activateExecutiveSubtab(subKey)` (`app.js#L14553-L14571`) - activates subtab pills
- `switchExecutiveTab(tabKey)` (`app.js#L1931-L1990`) - shows/hides individual desk panels and loads data

**Executive dashboard main sections (`index.html#L3580-L3626`):**
1. **Society Balances Overview (6 cards):** Total Assets, Total Savings, Share Capital, Welfare Fund, Target Savings, Polaris Bank Balance
2. **Desk Tabs Bar** - 5 main operational hubs
3. **Dynamic Sub-pills container** - changes based on active desk
4. **Individual desk panels** (15 total desk panels: members, sec, fin, targets, pres, admin, loans, polaris, reconciliation, rbac, audit, exits, accounting, dividends, reports)

---

## 3. API Connector & Backend Communication

**Base URL definition:** `app.js#L86`:
```javascript
const API_BASE_URL = window.API_BASE_URL || (window.location.protocol.startsWith('http') ? window.location.origin + "/api" : "http://127.0.0.1:8088/api");
```

**Auth mechanism & fetch wrapper:**
1. **Global fetch override** (`app.js#L103-L134`): The app overrides `window.fetch` to automatically inject auth headers:
   - Detects API requests matching `API_BASE_URL` or `/api/`
   - Adds `Authorization: Bearer {token}` header for all non-public auth API calls
   - Handles 401 expired sessions by calling `handleLogout(false, "SESSION_EXPIRED")`
   - Resets inactivity timer on successful API calls

2. **`getAuthHeaders()` helper** (`app.js#L136-L140`): Returns object with Authorization header if token exists

3. **`authenticatedFetch()` helper** (`app.js#L143-L153`): Centralized wrapper that normalizes URLs and adds auth headers

4. **`downloadAuthenticatedFile()`** (`app.js#L156-L194`): Helper for authenticated file downloads with blob URL handling

**Token storage locations (fallback chain):** `localStorage.getItem("wmc_token") || localStorage.getItem("token") || localStorage.getItem("wbmf_session_token")` (found throughout `app.js`, e.g., `app.js#L108`)

---

## 4. Login & Auth Flow

**Login form location:** Inside `modal-login` div element in `index.html#L517` (modal dialog that opens on unauthenticated routes).

**Login flow (`app.js#L1434-L1525` - `handleLoginSubmit(e)`):**
1. Collects `login-identifier` (member code/email) and `login-password` from form
2. Sends POST request to `${API_BASE_URL}/auth/login` with JSON credentials
3. On success:
   - Stores `wmc_user` as JSON in localStorage
   - Stores `wmc_token` (JWT) in localStorage
   - Starts inactivity manager
   - Redirects to appropriate page: `#/executive` for admins, `#/dashboard` for members
   - Shows welcome toast with `showLoginAlert()`

**Session storage:** All session data stored in `localStorage`:
- `wmc_user` - JSON string of current user object
- `wmc_token` - authentication JWT
- `token` / `wbmf_session_token` - fallback token keys
- `wmc_last_active_ts` - inactivity timer
- `wmc_logout_broadcast` - cross-tab synchronization

**Logout flow (`app.js#L1535-L1588` - `handleLogout(isManual, reason)`):**
1. Stops inactivity manager
2. Sends best-effort POST to `${API_BASE_URL}/auth/logout` with reason
3. Broadcasts logout event to other tabs via localStorage
4. **Purges all credentials** from localStorage: `wmc_user`, `wmc_token`, `token`, `wbmf_session_token`, `wmc_last_active_ts`
5. Sets `currentUser = null`
6. Navigates to `#/landing` page
7. Shows appropriate alert based on logout reason (manual, inactivity, session expired)

---

## 5. UI Component System

**Overall UI structure (`index.html`):**
- Top utility bar (`top-utility-bar`) - `index.html#L66-L87`
- `public-header` - sticky navigation for landing page
- `app-sidebar` (`index.html#L2018`) - fixed left sidebar navigation, responsive (hidden on mobile, uses `toggleMobileSidebar()` to show/hide)
- Main workspace area with page content
- `mobile-bottom-nav` - appears in lite/mobile view
- `public-footer` - footer on landing page

**Modal/dialog system:**
- **Pattern:** All modals are pre-defined HTML elements with class `fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-md hidden`, shown/hidden via `classList.remove("hidden") / add("hidden")`
- **Open/Close function naming convention:** `open[ModalName]Modal()` / `close[ModalName]Modal()`
- **Key modal functions found (`app.js`):**
  - `openLoginModal()` / `closeLoginModal()` (`app.js#L1388-L1401`)
  - `openAdminAddMemberModal()` / `closeAdminAddMemberModal()`
  - `openProfileModal()` / `closeProfileModal()`
  - `openChangePasswordModal()` / `closeChangePasswordModal()`
  - `openLoanModal()` / `closeLoanModal()`
  - ~40+ modal pairs defined for all operations

**Toast/notification system:**
- **`showToast(message, type, duration)`** (`app.js#L961-L1010`): Creates dynamic toast notifications with:
  - Types: `success`, `error`, `warning`, `info`
  - Auto-dismiss after configurable duration (default 4000ms)
  - Styled with backdrop blur, icons, and slide-in/slide-out animations
  - Container positioned at `fixed top-5 right-5 z-[99999]`

**Tab system:**
- Sidebar navigation tabs styled via `updateSidebarActive(route)` (`app.js#L1747-L1762`)
- Executive desk tabs via `switchExecutiveDesk()` and `switchExecutiveTab()`
- Sub-pill buttons for executive desk categories

---

## 6. Styling Approach & PWA Setup

**CSS Variables/Tokens (`styles.css#L9-L38`):**
The design system uses a comprehensive color palette with CSS custom properties:
```css
:root {
  --wmc-navy-950: #071224, --wmc-navy-900: #0b1a30, --wmc-navy-800: #102544;
  --wmc-gold-600: #b45309, --wmc-gold-500: #d97706;
  --wmc-emerald-600: #059669, --wmc-emerald-500: #10b981;
  --wmc-purple-600: #7c3aed, --wmc-purple-500: #8b5cf6;
  --wmc-slate-900 through --wmc-slate-50 for neutrals
}
```

**Additional styling approach:**
- Uses **Tailwind CSS CDN** (`index.html#L9`) for utility-first styling
- Custom classes for glassmorphism: `.glass-panel` with `backdrop-filter: blur(12px)`
- Font stack: Plus Jakarta Sans (primary), Playfair Display (titles) - imported from Google Fonts
- Custom scrollbar styling, button variants, tier card hover animations

**Responsive/mobile patterns (`app.js#L1018-L1039`):**
- Adaptive view mode system with `MOBILE_BREAKPOINT = 768`
- `applyViewMode(mode)` switches between 'lite' (mobile) and 'full' (desktop) views
- Mobile bottom navigation appears in lite mode
- Sidebar transforms off-screen on mobile, uses `toggleMobileSidebar()` for drawer behavior

**PWA Setup:**
1. **Manifest (`manifest.json`):** Defines app metadata:
   - `name`: "Wealthbridge Multipurpose Cooperative Society"
   - `start_url`: "/"
   - `display`: "standalone" (native app-like behavior)
   - `theme_color` & `background_color`: "#0B192C"
   - Icons for 192px, 512px, SVG
2. **Service Worker (`sw.js`):**
   - Cache name: `wealthbridge-v4`
   - Pre-caches static assets on install: `/`, `/index.html`, `/app.js`, `/styles.css`, icons, manifest
   - Network-first strategy for API calls with offline fallback
   - Purges old caches on activate
   - Registered via standard PWA meta tags in `index.html#L48-L58`

---

## 7. app.js Structure & Complexity

app.js is **~786KB** of vanilla JavaScript, organized into clear functional sections:

**Overall organization (`app.js#L1-L100` onwards):**
1. **Configuration & Constants** (`app.js#L1-L86`) - Executive desk config, role entitlements, API base URL
2. **Core Utilities** - `escapeHTML()`, fetch wrappers, formatters
3. **Toast & UI Helpers** - `showToast()`, view mode detection
4. **Session Management** - `restoreSavedSession()`, `handleLoginSubmit()`, `handleLogout()`
5. **Router System** - `getHashRoute()`, `navigateTo()`, `handleRoute()`, `updateSidebarActive()`
6. **Member Portfolio Data Loaders** - `loadAuthenticatedMember()`, `loadLoansPageData()`, `loadMemberTargetSavings()`, `loadMemberFinancialHealth()` etc.
7. **Executive Governance Console** - `loadExecutiveData()`, `switchExecutiveDesk()`, `switchExecutiveTab()`
8. **Render Functions** - ~60+ functions following `render[Thing]` pattern for tables, statements, dashboards
9. **Admin Operations** - User management, system config, reports
10. **PDF/CSV Export Engine**

**Naming conventions:**
- **Data loaders:** `load[Entity]()` - async functions that fetch from API and populate UI
- **Render functions:** `render[Entity]()` - synchronous functions that generate HTML from data
- **Modal operations:** `open[X]Modal()` / `close[X]Modal()`
- **Event handlers:** `handle[Action]()` - form submissions, button clicks
- **Total count:** ~160+ functions defined in app.js

---

## 8. Marketplace-Related Code

**Marketplace references exist in the codebase as a planned feature, not yet fully implemented:**

**Found references:**
1. **`redirectToMarketplacePortal()` function** (`app.js#L4299-L4307`): A stub function that calls `switchPage("marketplace")` and sets `window.location.hash = "#/marketplace"` - this indicates a marketplace page was planned but not yet present in the HTML.

2. **Loan product integration:** When the "General Purchase Loan" product is selected, a notice appears (`app.js#L4271-L4273`, `index.html#L1154-L1163`):
   ```javascript
   const isMarketplace = (product.product_code || "").toUpperCase() === "GENERAL_PURCHASE_LOAN";
   ```
   This shows a UI button labeled "Proceed to CO-CARE Marketplace" which would redirect to the marketplace portal.

3. **UI descriptions in index.html:**
   - `index.html#L1339`: Link text "CO-CARE Marketplace" appears in navigation
   - `index.html#L1743-L1745`: Description: "CO-CARE Member Marketplace - A member marketplace where merchants trade directly. Members get 0% financing for equipment and bulk goods."
   - `index.html#L8794-L8801`: Bylaw references to "CO-CARE marketplace" as a planned society objective

4. **No actual marketplace implementation:** The code references are all planning and integration hooks. There is no actual marketplace page UI, cart logic, product listing, or e-commerce functionality implemented in the current codebase. The marketplace exists only as a conceptual feature tied to the General Purchase Loan product.

---

All findings are based on direct code inspection of the specified files. No modifications were made during this analysis.

Let me look at the notification creation code and the PostgresConnectionWrapper:



























Let me read the PostgresConnectionWrapper and the journal entry function:
































Let me read the member registration function and look at the remaining migration scripts:

































Now I have a comprehensive understanding of the codebase. Let me compile the final report.

---

# WEALTHBRIDGE_WEB_APP Backend Technical Report

## 1. Web Framework & Server Configuration

**Framework: FastAPI**
- The API is built with FastAPI (version >=0.110.0 per requirements.txt) [requirements.txt#L4](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\requirements.txt#L4-L4)
- The FastAPI `app` instance is created in `wbmf_api.py` at line 44 [wbmf_api.py#L44-L52](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L44-L52)
- Swagger/OpenAPI docs available at `/docs` on port 8088 [wbmf_api.py#L9](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L9-L9)

**Server Entry Points:**
- `app.py` is the cloud hosting entry point that re-exports `app` from `wbmf_api.py` [app.py#L17-L22](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\app.py#L17-L22)
- Default port: 8088 (from `$PORT` env var or fallback) [app.py#L21](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\app.py#L21-L21)

**Hosting Configuration:**
- **Procfile**: `web: uvicorn app:app --host 0.0.0.0 --port $PORT` [Procfile#L1](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\Procfile#L1-L1)
- **render.yaml**: Python 3.11.8, build via `pip install -r requirements.txt`, start via `uvicorn app:app --host 0.0.0.0 --port $PORT` [render.yaml#L1-L10](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\render.yaml#L1-L10)
- **gunicorn.conf.py**: Uses UvicornWorker ASGI worker class, 120s timeout, dynamic PORT from env, default 1 worker [gunicorn.conf.py#L1-L12](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\gunicorn.conf.py#L1-L12)

**CORS:** Whitelists localhost dev ports plus `app.wealthbridge.ng` and `wealthbridge.coop` [wbmf_api.py#L54-L77](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L54-L77)

---

## 2. Route/Endpoint Inventory

There are approximately 195+ endpoints. Grouped by feature area:

### Auth & Session (3 endpoints)
- `POST /api/auth/login` - Authenticate member or admin [wbmf_api.py#L930](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L930-L930)
- `POST /api/auth/logout` - Terminate session [wbmf_api.py#L961](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L961-L961)
- `POST /api/auth/change-password` - Change password [wbmf_api.py#L1012](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1012-L1012)

### Member Registration & Admissions (7 endpoints)
- `POST /api/register` - Public member registration [wbmf_api.py#L1098](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1098-L1098)
- `GET /api/admin/pending-members` - List pending KYC applicants [wbmf_api.py#L1025](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1025-L1025)
- `GET /api/admin/member/{member_id}/admission-checklist` - Admission checklist [wbmf_api.py#L1033](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1033-L1033)
- `POST /api/admin/approve-member` - Approve membership [wbmf_api.py#L1051](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1051-L1051)
- `POST /api/admin/reject-member` - Reject membership [wbmf_api.py#L1063](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1063-L1063)
- `GET /api/admin/pending-members/{member_id}/dossier` - Applicant dossier [wbmf_api.py#L3034](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3034-L3034)
- `POST /api/onboarding` (deprecated) - Legacy onboarding [wbmf_api.py#L1431](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1431-L1431)

### Member Management (12+ endpoints)
- `GET /api/members` - List members [wbmf_api.py#L1218](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1218-L1218)
- `POST /api/admin/members` - Create member (admin) [wbmf_api.py#L1226](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1226-L1226)
- `POST /api/admin/members/bulk-import` - Bulk CSV import [wbmf_api.py#L1240](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1240-L1240)
- `GET /api/admin/members/template-csv` - CSV template download [wbmf_api.py#L1314](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1314-L1314)
- `GET /api/admin/members/export-csv` - Export members CSV [wbmf_api.py#L1346](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1346-L1346)
- `GET /api/admin/members/{member_id}` - Member detail (admin) [wbmf_api.py#L1365](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1365-L1365)
- `PUT /api/admin/members/{member_id}/biodata` - Update biodata [wbmf_api.py#L1375](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1375-L1375)
- `POST /api/admin/members/{member_id}/reset-password` - Reset password [wbmf_api.py#L1385](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1385-L1385)
- `GET /api/members/{member_id}/profile` - Get profile [wbmf_api.py#L1545](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1545-L1545)
- `POST /api/members/{member_id}/profile` - Update profile [wbmf_api.py#L1557](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1557-L1557)
- `PUT /api/members/{member_id}/preferred-savings` - Set preferred savings [wbmf_api.py#L2156](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2156-L2156)
- `POST /api/members/{member_id}/evaluate-tier` - Evaluate tier [wbmf_api.py#L5034](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5034-L5034)
- `POST /api/members/evaluate-all-tiers` - Bulk tier evaluation [wbmf_api.py#L5055](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5055-L5055)

### Contact Change Approval (3 endpoints)
- `GET /api/admin/pending-contact-changes` [wbmf_api.py#L1574](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1574-L1574)
- `POST /api/admin/approve-contact-change` [wbmf_api.py#L1587](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1587-L1587)
- `POST /api/admin/reject-contact-change` [wbmf_api.py#L1597](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1597-L1597)

### Contributions & Savings (8+ endpoints)
- `POST /api/contributions` - Submit contribution [wbmf_api.py#L1410](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1410-L1410)
- `GET /api/transactions` - List transactions [wbmf_api.py#L1439](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1439-L1439)
- `PUT /api/transactions/{transaction_id}` - Update transaction [wbmf_api.py#L1467](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1467-L1467)
- `DELETE /api/transactions/{transaction_id}` - Delete transaction [wbmf_api.py#L1504](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1504-L1504)
- `GET /api/members/{member_id}/statement` - Member statement [wbmf_api.py#L1400](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1400-L1400)
- `GET /api/members/{member_id}/unified-ledger` - Unified ledger view [wbmf_api.py#L4018](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4018-L4018)
- `GET /api/members/{member_id}/financial-health` - Financial health score [wbmf_api.py#L2098](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2098-L2098)

### Target Savings (7 endpoints)
- `GET /api/members/{member_id}/target-savings` - List target savings [wbmf_api.py#L1610](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1610-L1610)
- `POST /api/members/{member_id}/target-savings` - Create target savings [wbmf_api.py#L1620](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1620-L1620)
- `POST /api/members/{member_id}/target-savings/{target_id}/deposit` - Deposit [wbmf_api.py#L1632](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1632-L1632)
- `POST /api/members/{member_id}/target-savings/{target_id}/withdraw` - Withdraw [wbmf_api.py#L1651](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1651-L1651)
- `POST /api/members/{member_id}/target-savings/{target_id}/break` - Break target [wbmf_api.py#L1677](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1677-L1677)
- `POST /api/members/me/target-savings/{target_id}/break` - Self break [wbmf_api.py#L1711](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1711-L1711)
- `GET /api/admin/target-savings` - Admin view [wbmf_api.py#L1720](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1720-L1720)

### Loan Platform (12+ endpoints)
- `GET /api/loan-products` - List active loan products [wbmf_api.py#L3266](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3266-L3266)
- `GET /api/admin/loan-products` - All products (admin) [wbmf_api.py#L3277](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3277-L3277)
- `POST /api/admin/loan-products` - Create product [wbmf_api.py#L3289](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3289-L3289)
- `PUT /api/admin/loan-products/{product_id}` - Update product [wbmf_api.py#L3303](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3303-L3303)
- `GET /api/members/guarantor-candidates` - Eligible guarantors [wbmf_api.py#L3317](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3317-L3317)
- `POST /api/members/{member_id}/loans` - Apply for loan [wbmf_api.py#L3326](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3326-L3326)
- `GET /api/members/{member_id}/loans` - Member's loans [wbmf_api.py#L3351](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3351-L3351)
- `GET /api/admin/loans/pending-review` - Loans for review [wbmf_api.py#L3368](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3368-L3368)
- `POST /api/admin/loans/{loan_id}/review` - Review/approve/decline [wbmf_api.py#L3394](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3394-L3394)
- `POST /api/admin/loans/{loan_id}/foreclosure-offset` - Foreclosure [wbmf_api.py#L3424](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3424-L3424)
- `POST /api/members/{member_id}/loans/{loan_id}/appeal` - Appeal declined loan [wbmf_api.py#L3467](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3467-L3467)
- `GET /api/admin/loan-appeals` - List appeals [wbmf_api.py#L3495](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3495-L3495)
- `POST /api/admin/loan-appeals/{appeal_id}/resolve` - Resolve appeal [wbmf_api.py#L3509](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3509-L3509)
- `GET /api/loans/{loan_id}/offer-schedule/pdf` - Loan offer PDF [wbmf_api.py#L4350](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4350-L4350)

### Guarantors (2 endpoints)
- `GET /api/members/{member_id}/guarantor-requests` - Pending guarantor requests [wbmf_api.py#L4127](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4127-L4127)
- `POST /api/members/{member_id}/guarantor-requests/{request_id}/respond` - Accept/decline [wbmf_api.py#L4142](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4142-L4142)

### Accounting / General Ledger (12+ endpoints)
- `GET /api/accounting/chart-of-accounts` - Chart of accounts [wbmf_api.py#L4299](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4299-L4299)
- `POST /api/accounting/chart-of-accounts` - Create GL account [wbmf_api.py#L4381](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4381-L4381)
- `GET /api/accounting/ledger-fee-rules` - Fee rules [wbmf_api.py#L4315](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4315-L4315)
- `POST /api/accounting/ledger-fee-rules` - Create fee rule [wbmf_api.py#L4324](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4324-L4324)
- `DELETE /api/accounting/ledger-fee-rules/{rule_id}` - Delete fee rule [wbmf_api.py#L4344](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4344-L4344)
- `GET /api/accounting/trial-balance` - Trial balance [wbmf_api.py#L4516](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4516-L4516)
- `GET /api/accounting/income-expenditure` - Income/expenditure [wbmf_api.py#L4533](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4533-L4533)
- `GET /api/accounting/balance-sheet` - Balance sheet [wbmf_api.py#L4551](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4551-L4551)
- `GET /api/accounting/cash-flow` - Cash flow [wbmf_api.py#L4568](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4568-L4568)
- `GET /api/accounting/journal-entries` - Journal entries list [wbmf_api.py#L4586](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4586-L4586)
- `POST /api/accounting/journal-entries` - Create journal entry [wbmf_api.py#L4605](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4605-L4605)
- `POST /api/accounting/journal-entries/{entry_id}/approve` - Approve journal [wbmf_api.py#L4628](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4628-L4628)
- `POST /api/accounting/sync-transactions` - Sync to GL [wbmf_api.py#L4658](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4658-L4658)
- `GET /api/accounting/bank-debit-charges` - Bank charges [wbmf_api.py#L1207](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1207-L1207)

### Administrative Ledgers (5 endpoints)
- `GET /api/admin/administrative-ledgers` - List admin ledgers [wbmf_api.py#L4406](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4406-L4406)
- `POST /api/admin/administrative-ledgers` - Create admin ledger [wbmf_api.py#L4434](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4434-L4434)
- `PUT /api/admin/administrative-ledgers/{ledger_id}/status` - Update status [wbmf_api.py#L4463](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4463-L4463)
- `GET /api/admin/administrative-ledgers/{ledger_id}/members` - Members in ledger [wbmf_api.py#L4487](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4487-L4487)
- `GET /api/members/{member_id}/administrative-ledgers` - Member's admin ledgers [wbmf_api.py#L4502](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4502-L4502)

### Dividends (7 endpoints)
- `POST /api/dividends/simulate` - Simulate dividend [wbmf_api.py#L4675](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4675-L4675)
- `POST /api/dividends/save-simulation` - Save simulation [wbmf_api.py#L4705](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4705-L4705)
- `GET /api/dividends/periods` - List periods [wbmf_api.py#L4721](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4721-L4721)
- `GET /api/dividends/periods/{period_id}` - Period detail [wbmf_api.py#L4734](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4734-L4734)
- `POST /api/dividends/periods/{period_id}/approve` - Approve period [wbmf_api.py#L4750](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4750-L4750)
- `GET /api/members/{member_id}/dividend-preference` - Payout preference [wbmf_api.py#L4772](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4772-L4772)
- `PUT /api/members/{member_id}/dividend-preference` - Update preference [wbmf_api.py#L4798](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4798-L4798)
- `GET /api/members/{member_id}/dividend-history` - Dividend history [wbmf_api.py#L4815](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4815-L4815)

### Payment Advices (8 endpoints)
- `GET /api/members/{member_id}/payment-advice/current` - Current advice [wbmf_api.py#L2135](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2135-L2135)
- `GET /api/members/{member_id}/payment-advice/current/pdf` - PDF advice [wbmf_api.py#L2193](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2193-L2193)
- `GET /api/members/{member_id}/payment-advices` - Advice history [wbmf_api.py#L2258](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2258-L2258)
- `POST /api/members/{member_id}/payment-advice/distribute` - Distribute [wbmf_api.py#L2270](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2270-L2270)
- `PUT /api/admin/payment-advice/{advice_id}` - Update advice [wbmf_api.py#L2295](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2295-L2295)
- `GET /api/admin/payment-advices` - Admin list [wbmf_api.py#L2313](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2313-L2313)
- `POST /api/admin/payment-advices/recalculate` - Recalculate [wbmf_api.py#L1151](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1151-L1151)
- `POST /api/admin/payment-advices/{advice_id}/modify` - Modify advice [wbmf_api.py#L3838](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3838-L3838)

### Manual Payments / Treasury (10+ endpoints)
- `POST /api/members/{member_id}/manual-payments` - Log manual payment [wbmf_api.py#L3538](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3538-L3538)
- `GET /api/admin/manual-payments/pending` - Pending payments [wbmf_api.py#L3567](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3567-L3567)
- `POST /api/admin/manual-payments/{payment_id}/verify` - Verify [wbmf_api.py#L3689](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3689-L3689)
- `POST /api/admin/manual-payments/{payment_id}/reject` - Reject [wbmf_api.py#L3715](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3715-L3715)
- `POST /api/admin/manual-payments/direct-credit` - Direct credit [wbmf_api.py#L3737](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3737-L3737)
- `POST /api/admin/manual-payments/direct-debit` - Direct debit [wbmf_api.py#L3764](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3764-L3764)
- `GET /api/admin/manual-payments/adjustments/pending` - Pending adjustments [wbmf_api.py#L3799](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3799-L3799)
- `POST /api/admin/manual-payments/adjustments/{request_id}/review` - Review adjustment [wbmf_api.py#L3810](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3810-L3810)

### Bank Statement Reconciliation / Treasury (8 endpoints)
- `POST /api/treasury/bank-statements/preview` - Preview statement [wbmf_api.py#L4845](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4845-L4845)
- `POST /api/treasury/bank-statements/upload` - Upload statement [wbmf_api.py#L4867](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4867-L4867)
- `GET /api/treasury/bank-statements` - List statements [wbmf_api.py#L4911](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4911-L4911)
- `GET /api/treasury/bank-statements/{statement_id}` - Statement detail [wbmf_api.py#L4918](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4918-L4918)
- `DELETE /api/treasury/bank-statements/{statement_id}` - Delete statement [wbmf_api.py#L4934](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4934-L4934)
- `POST /api/treasury/bank-statements/lines/{line_id}/approve` - Approve line [wbmf_api.py#L4950](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4950-L4950)
- `POST /api/treasury/bank-statements/lines/{line_id}/suspense` - Mark as suspense [wbmf_api.py#L4972](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4972-L4972)
- `GET /api/treasury/floating-suspense` - Floating suspense [wbmf_api.py#L4993](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4993-L4993)
- `POST /api/treasury/floating-suspense/{deposit_id}/allocate` - Allocate suspense [wbmf_api.py#L5003](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5003-L5003)
- `GET /api/treasury/inward-uploads` - Inward uploads [wbmf_api.py#L3578](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3578-L3578)
- `POST /api/treasury/process-remittance` - Process remittance [wbmf_api.py#L3608](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3608-L3608)
- `POST /api/treasury/modify-remittance` - Modify remittance [wbmf_api.py#L3642](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3642-L3642)

### Notifications (2 endpoints)
- `GET /api/notifications` - List notifications [wbmf_api.py#L3451](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3451-L3451)
- `POST /api/notifications/{notification_id}/read` - Mark read [wbmf_api.py#L3457](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3457-L3457)

### KYC & Onboarding (7+ endpoints)
- `GET /api/members/{member_id}/kyc-compulsory-status` - KYC status [wbmf_api.py#L1983](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1983-L1983)
- `GET /api/members/{member_id}/onboarding-status` - Onboarding status [wbmf_api.py#L1999](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1999-L1999)
- `POST /api/members/{member_id}/upload-registration-receipt` - Upload receipt [wbmf_api.py#L2012](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2012-L2012)
- `POST /api/members/{member_id}/squad-registration-success` - Squad payment success [wbmf_api.py#L2038](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2038-L2038)
- `GET /api/admin/pending-registration-payments` - Pending reg payments [wbmf_api.py#L2060](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2060-L2060)
- `POST /api/members/{member_id}/verify-registration-payment` - Verify payment [wbmf_api.py#L2072](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2072-L2072)
- `GET /api/members/{member_id}/dedicated-account` - DVA account [wbmf_api.py#L1957](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1957-L1957)

### Reports (8+ endpoints)
- `GET /api/reports/catalog` - Report catalog [wbmf_api.py#L2569](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2569-L2569)
- `POST /api/reports/preview` - Preview report [wbmf_api.py#L2705](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2705-L2705)
- `GET /api/reports/{report_type}/preview` - Preview by type [wbmf_api.py#L2740](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2740-L2740)
- `GET /api/reports/{report_type}/excel` - Excel export [wbmf_api.py#L2787](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2787-L2787)
- `GET /api/reports/{report_type}/pdf` - PDF export [wbmf_api.py#L2838](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2838-L2838)
- `GET /api/members/{member_id}/reports/years` - Available years [wbmf_api.py#L2355](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2355-L2355)
- `GET /api/members/{member_id}/reports/ledger` - Ledger report [wbmf_api.py#L2364](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2364-L2364)
- `GET /api/members/{member_id}/reports/credits` - Credits report [wbmf_api.py#L2409](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2409-L2409)
- `GET /api/members/{member_id}/reports/debits` - Debits report [wbmf_api.py#L2452](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2452-L2452)
- `GET /api/members/{member_id}/reports/loans` - Loans report [wbmf_api.py#L2495](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2495-L2495)

### ID Card (2 endpoints)
- `GET /api/members/{member_id}/id-card` - ID card data [wbmf_api.py#L2890](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2890-L2890)
- `GET /api/members/{member_id}/id-card/pdf` - ID card PDF [wbmf_api.py#L2948](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2948-L2948)

### File Upload (1 endpoint)
- `POST /api/upload` - Upload document [wbmf_api.py#L2997](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2997-L2997)

### RBAC / Roles (8+ endpoints)
- `GET /api/admin/roles` - List roles [wbmf_api.py#L3055](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3055-L3055)
- `POST /api/admin/roles` - Create role [wbmf_api.py#L3066](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3066-L3066)
- `PUT /api/admin/roles/{role_id}` - Update role [wbmf_api.py#L3099](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3099-L3099)
- `DELETE /api/admin/roles/{role_id}` - Delete role [wbmf_api.py#L3133](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3133-L3133)
- `PUT /api/admin/roles/{role_id}/permissions` - Set permissions [wbmf_api.py#L3159](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3159-L3159)
- `GET /api/admin/permissions` - List permissions [wbmf_api.py#L3187](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3187-L3187)
- `GET /api/members/{member_id}/roles` - Member roles [wbmf_api.py#L3198](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3198-L3198)
- `POST /api/admin/members/{member_id}/roles` - Assign role [wbmf_api.py#L3212](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3212-L3212)
- `DELETE /api/admin/members/{member_id}/roles/{role_id}` - Remove role [wbmf_api.py#L3239](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3239-L3239)
- `GET /api/admin/roles-metadata` - Roles metadata [wbmf_api.py#L5138](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5138-L5138)

### Admin Users (7 endpoints)
- `GET /api/admin/users` - List admin users [wbmf_api.py#L5168](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5168-L5168)
- `POST /api/admin/users` - Create admin user [wbmf_api.py#L5181](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5181-L5181)
- `PUT /api/admin/users/{target_id}` - Update admin user [wbmf_api.py#L5218](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5218-L5218)
- `POST /api/admin/users/{target_id}/reset-password` - Reset admin password [wbmf_api.py#L5240](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5240-L5240)
- `DELETE /api/admin/users/{target_id}` - Delete admin user [wbmf_api.py#L5257](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5257-L5257)
- `POST /api/admin/me/link-member` - Link member to admin [wbmf_api.py#L5276](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5276-L5276)
- `DELETE /api/admin/me/link-member` - Unlink member [wbmf_api.py#L5296](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5296-L5296)
- `POST /api/admin/me/switch-to-member` - Switch to member view [wbmf_api.py#L5311](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L5311-L5311)

### Payment Gateway - Squad (12 endpoints)
- `GET /api/squad/public-key` - Public key [wbmf_api.py#L1774](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1774-L1774)
- `GET /api/squad/banks` - Bank list [wbmf_api.py#L1780](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1780-L1780)
- `GET /api/squad/resolve-account` - Account resolution [wbmf_api.py#L1790](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1790-L1790)
- `POST /api/squad/initialize` - Initialize payment [wbmf_api.py#L1806](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1806-L1806)
- `GET /api/squad/verify/{reference}` - Verify payment [wbmf_api.py#L1830](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1830-L1830)
- `POST /api/squad/webhook` - Webhook receiver [wbmf_api.py#L1870](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1870-L1870)
- `POST /api/squad/direct/charge-card` - Charge card [wbmf_api.py#L1891](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1891-L1891)
- `POST /api/squad/direct/authorize` - Authorize [wbmf_api.py#L1904](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1904-L1904)
- `POST /api/squad/direct/gtbank-debit` - GTBank debit [wbmf_api.py#L1913](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1913-L1913)
- `POST /api/squad/direct/validate-bank` - Validate bank [wbmf_api.py#L1926](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1926-L1926)
- `GET /api/squad/direct/ussd-banks` - USSD banks [wbmf_api.py#L1934](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1934-L1934)
- `POST /api/squad/direct/initiate-ussd` - Initiate USSD [wbmf_api.py#L1939](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1939-L1939)
- `GET /api/squad/direct/verify-ussd/{reference}` - Verify USSD [wbmf_api.py#L1951](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1951-L1951)

### VerifyMe (2 endpoints)
- `GET /api/verifyme/banks` - Bank list [wbmf_api.py#L1733](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1733-L1733)
- `GET /api/verifyme/account` - Account lookup [wbmf_api.py#L1749](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1749-L1749)

### Member Exit (4 endpoints)
- `POST /api/members/{member_id}/exit-request` - Submit exit request [wbmf_api.py#L4174](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4174-L4174)
- `GET /api/members/{member_id}/exit-request` - Get exit status [wbmf_api.py#L4204](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4204-L4204)
- `GET /api/admin/exits/pending` - Pending exits [wbmf_api.py#L4240](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4240-L4240)
- `POST /api/admin/exits/{exit_id}/approve` - Approve exit [wbmf_api.py#L4261](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4261-L4261)

### Audit Logs (2 endpoints)
- `GET /api/admin/audit-logs` - Audit logs [wbmf_api.py#L4040](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4040-L4040)
- `GET /api/admin/audit-logs/export` - Export audit logs [wbmf_api.py#L4081](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4081-L4081)

### Fines & Discipline (1 endpoint)
- `POST /api/admin/fines/issue` - Issue fine [wbmf_api.py#L1082](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1082-L1082)

### Cooperative Bank Accounts (5 endpoints)
- `GET /api/cooperative-bank-accounts` - List bank accounts [wbmf_api.py#L3870](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3870-L3870)
- `GET /api/admin/cooperative-bank-accounts` - Admin list [wbmf_api.py#L3878](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3878-L3878)
- `POST /api/admin/cooperative-bank-accounts` - Create account [wbmf_api.py#L3886](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3886-L3886)
- `PUT /api/admin/cooperative-bank-accounts/{account_id}` - Update [wbmf_api.py#L3905](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3905-L3905)
- `DELETE /api/admin/cooperative-bank-accounts/{account_id}` - Delete [wbmf_api.py#L3925](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3925-L3925)

### Compulsory Dues (3 endpoints)
- `GET /api/admin/compulsory-dues` - List dues [wbmf_api.py#L3939](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3939-L3939)
- `POST /api/admin/compulsory-dues` - Create due [wbmf_api.py#L3947](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3947-L3947)
- `PUT /api/admin/compulsory-dues/{due_id}` - Update due [wbmf_api.py#L3970](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3970-L3970)

### System Config (2 endpoints)
- `GET /api/config` - Public config [wbmf_api.py#L1138](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1138-L1138)
- `PUT /api/admin/config/{config_key}` - Update config [wbmf_api.py#L1166](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1166-L1166)

### Governance (1 endpoint)
- `GET /api/governance/signatories` - Signatories [wbmf_api.py#L1308](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1308-L1308)

### Health & Misc (3 endpoints)
- `GET /health` - Health check [wbmf_api.py#L89](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L89-L89)
- `GET /` - Root [wbmf_api.py#L1134](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1134-L1134)
- `GET /api/members/{member_id}/login-prompts` - Login prompts [wbmf_api.py#L3462](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3462-L3462)
- `GET /api/members/{member_id}/remittance-advice` - Remittance advice [wbmf_api.py#L3590](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3590-L3590)
- `POST /api/admin/remittances/{distribution_id}/redistribute` - Redistribute [wbmf_api.py#L3991](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3991-L3991)
- `GET /api/admin/executive-metrics` - Executive metrics [wbmf_api.py#L1074](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L1074-L1074)

---

## 3. Authentication Mechanism

**Login Flow:**
- Members and admins both use `POST /api/auth/login` [wbmf_api.py#L930-L959](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L930-L959)
- Authentication is handled by `db.authenticate_user(identifier, password)` [wbmf_api.py#L939](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L939-L939)
- Identifier can be: Member Code (WMC-2026-xxx), Email, or Phone [wbmf_db.py#L827](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L827-L827)

**Password Storage:**
- PBKDF2-HMAC-SHA256 with 100,000 iterations and per-user cryptographic salt [wbmf_db.py#L63-L72](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L63-L72)
- Hash format: `$pbkdf2-sha256$100000$<salt_hex>$<hash_hex>` [wbmf_db.py#L66](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L66-L66)
- Legacy static salt format is also supported for transparent migration [wbmf_db.py#L74-L96](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L74-L96)
- Passwords are verified using `secrets.compare_digest` for constant-time comparison [wbmf_db.py#L90](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L90-L90)
- Default initial password: `Wealthbridge@2026` [wbmf_db.py#L50](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L50-L50)

**Session/Token Handling:**
- Bearer token authentication via HTTPBearer scheme [wbmf_api.py#L124](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L124-L124)
- Session tokens are generated with `secrets.token_urlsafe(48)` [wbmf_api.py#L345](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L345-L345)
- Sessions stored in `wbmf_sessions.json` file (persisted to disk) [wbmf_api.py#L128](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L128-L128)
- Session TTL: 28800 seconds (8 hours) by default [wbmf_api.py#L125](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L125-L125)
- In-memory user cache with 60-second TTL to reduce DB queries [wbmf_api.py#L380-L384](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L380-L384)
- Login rate limiting: max 5 attempts per 900-second window [wbmf_api.py#L126-L127](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L126-L127)

**Auth Check Functions:**
- `get_current_user()` - Validates bearer token, loads session, returns user context [wbmf_api.py#L365-L394](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L365-L394)
- `require_permission(permission)` - Higher-order dependency that checks specific RBAC permission [wbmf_api.py#L397-L407](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L397-L407)
- `_user_is_member(user, member_id)` - Checks if authenticated user owns the member account [wbmf_api.py#L352-L362](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L352-L362)

**Admin vs Member Separation:**
- Two separate authentication paths in `authenticate_user()`:
  1. **Admin users** (from `admin_users` table): IDs prefixed with `admin-` (e.g., `admin-1`), membership_status = `SYSTEM_ADMINISTRATOR` [wbmf_db.py#L834-L959](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L834-L959)
  2. **Regular members** (from `members` table): Numeric IDs, membership_status = `ACTIVE`/`PENDING_KYC`/`SUSPENDED` [wbmf_db.py#L962-L1067](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L962-L1067)
- Admin accounts can be linked to a member profile via `linked_member_id` [wbmf_db.py#L906-L914](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L906-L914)
- RBAC roles: SUPER_ADMIN, PRESIDENT, GENERAL_SECRETARY, FINANCIAL_SECRETARY, TREASURER, TECHNOLOGY_SYSTEMS_LEAD, LEGAL_COMPLIANCE_LEAD, MEMBER [wbmf_db.py#L102-L200](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L102-L200)

---

## 4. Member Data Model

**Member ID Convention:**
- Format: `WMC-{YEAR}-{SEQUENTIAL_NUMBER:03d}` (e.g., `WMC-2026-001`) [wbmf_db.py#L2019-L2029](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2019-L2029)
- Sequential number auto-increments based on the highest existing code for that year [wbmf_db.py#L2020-L2028](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2020-L2028)

**Key Member Fields (from `members` table):**
- `id` - Auto-increment primary key
- `member_code` - WMC-YYYY-XXX format [wbmf_db.py#L2029](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2029-L2029)
- `first_name`, `last_name`, `other_names` - Name fields
- `email` - Unique email [wbmf_db.py#L2011-L2013](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2011-L2013)
- `password_hash` - PBKDF2 hashed password [wbmf_db.py#L2046](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2046-L2046)
- `phone` - Unique phone number [wbmf_db.py#L2015-L2017](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2015-L2017)
- `gender` - MALE/FEMALE
- `marital_status` - SINGLE/MARRIED/DIVORCED/WIDOWED [migrations/migrate_kyc_schema.py#L29](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_kyc_schema.py#L29-L29)
- `residential_address` - Physical address
- `identification_type` - e.g., NIN
- `identification_number` - ID number
- `national_id_nin` - NIN specifically
- `passport_photo` - Photo URL/path
- `employment_status` - e.g., SALARY_EARNER
- `employer_or_business_name` - Employer/business
- `occupation` - Job title
- `monthly_income_verified` - Verified income
- `bank_name`, `bank_account_number`, `bank_account_name` - Bank details
- `bvn` - Bank Verification Number
- `contribution_tier` - STANDARD/PLUS/PREMIUM [wbmf_api.py#L433](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L433-L433)
- `preferred_monthly_savings` - Voluntary savings amount
- `status` (membership_status) - PENDING_KYC/ACTIVE/SUSPENDED/EXITED/DECEASED [migrations/migrate_member_operations.py#L31](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_member_operations.py#L31-L31)
- `kyc_completion_percent` - KYC progress 0-100 [wbmf_db.py#L2031-L2043](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2031-L2043)
- `registration_fee_paid`, `registration_verification_status`, `registration_payment_method`, `registration_receipt_url`, `registration_payment_reference`, `registration_paid_at` - Registration payment fields
- `must_change_password` - Force password change flag
- `contact_change_status` - NONE/PENDING_APPROVAL/APPROVED/REJECTED
- `pending_email`, `pending_phone`, `pending_address` - Pending contact changes
- `admission_date` - Date of membership approval
- `last_login` - Last login timestamp

**Tripartite Accounts (created on registration):**
- `share_accounts` - Share capital units [wbmf_db.py#L2088-L2091](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2088-L2091)
- `savings_accounts` - Regular savings [wbmf_db.py#L2093-L2096](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2093-L2096)
- `welfare_accounts` - Welfare fund [wbmf_db.py#L2098-L2101](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L2098-L2101)

---

## 5. Loan Platform

**Loan Products:**
- Stored in `loan_products` table [wbmf_db.py#L7805-L7834](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7805-L7834)
- 4 statutory products seeded by migration [migrations/migrate_statutory_loan_products.py#L18-L71](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_statutory_loan_products.py#L18-L71):
  1. **ORDINARY_LOAN** - 2x savings, 2.5% admin fee, 6 months min membership, 1-24 months tenure
  2. **INVESTMENT_LOAN** - 3x savings, 3% admin fee, 6 months min membership, 3-36 months tenure
  3. **SALARY_ADVANCE** - 1x savings, 1.5% admin fee, 1 month min membership, 1-3 months tenure
  4. **GENERAL_PURCHASE_LOAN** - 2x savings, 2% admin fee, 3 months min membership, 1-12 months tenure
- Product fields: product_name, product_code, min_membership_months, max_multiplier_of_savings, max_principal_ceiling, admin_cost_fee_percent, form_fee, min_tenure_months, max_tenure_months, is_active

**Loan Application:**
- Function: `apply_for_loan()` [wbmf_db.py#L7086-L7223](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7086-L7223)
- Loan reference format: `L-WMC-{YEAR}-{HEX}` [wbmf_db.py#L7110](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7110-L7110)
- Creates loan record with status `PENDING`, approval_level 0%
- Initial stage: `GUARANTOR_CONSENT` if guarantors attached, else `CREDIT_COMMITTEE` [wbmf_db.py#L7113](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7113-L7113)
- Computes admin fee, total payable, monthly installment
- Records first step in `loan_approval_steps` table

**Guarantors:**
- Table: `loan_guarantors` with status: PENDING_CONSENT, ACCEPTED, DECLINED, RELEASED, INVOKED [migrations/migrate_member_operations.py#L40](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_member_operations.py#L40-L40)
- Guarantor must be a different member (cannot self-guarantee) [wbmf_db.py#L7145-L7146](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7145-L7146)
- Guarantors respond via `respond` endpoint [wbmf_api.py#L4142](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4142-L4142)

**Approval Workflow (Multi-Tier Sequential Governance):**
- Function: `review_loan_application()` [wbmf_db.py#L7380-L7479](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7380-L7479)
- **Stage 0**: GUARANTOR_CONSENT (peer guarantor digital consent)
- **Stage 1**: CREDIT_COMMITTEE -> sets 33%, advances to FINANCIAL_SECRETARY [wbmf_db.py#L7391](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7391-L7391)
- **Stage 2**: FINANCIAL_SECRETARY -> sets 66%, advances to TREASURER
- **Stage 3**: TREASURER -> sets 100%, status ACTIVE/DISBURSED, generates repayment schedule
- **Presidential Override**: President/Super Admin can approve at any stage, immediately sets 100% DISBURSED [wbmf_db.py#L7394](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L7394-L7394)
- **Decline**: Sets status DECLINED, captures decline reason, member can appeal

**Loan Statuses:**
- `PENDING` - In review pipeline
- `UNDER_APPEAL` - Declined but appealed
- `DECLINED` - Rejected
- `ACTIVE`/`DISBURSED` - Approved and disbursed
- (Also default/foreclosure states implied by 30/45/90-day default tracking)

**Appeals:**
- Members can appeal declined loans via `submit_loan_appeal()` [wbmf_db.py (referenced in API at wbmf_api.py#L3467)](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3467-L3467)
- Appeals resolved by Credit Committee/executive: REINSTATE or UPHOLD [wbmf_api.py#L3516-L3518](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3516-L3518)

**Foreclosure:**
- 90-day default triggers foreclosure offset process [wbmf_db.py#L13603-L13618](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L13603-L13618)
- Authorized by Financial Secretary and President
- Offsets from borrower savings and guarantor encumbered savings
- Posts double-entry GL journal: Dr Member Savings (2010), Cr Loans Receivable (1030)

**Key Tables:**
- `loans` - Main loan records
- `loan_products` - Loan product definitions
- `loan_guarantors` - Guarantor links
- `loan_approval_steps` - Audit trail of each approval step
- `loan_appeals` - Appeal records

---

## 6. Financial Ledger / Accounting

**Double-Entry GL Structure:**
- Core tables: `journal_entries` + `journal_entry_lines` [migrations/migrate_accounting_and_dividends.py#L82-L100](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_accounting_and_dividends.py#L82-L100)
- Chart of Accounts: `chart_of_accounts` table [migrations/migrate_accounting_and_dividends.py#L23-L34](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_accounting_and_dividends.py#L23-L34)

**Account Classifications (5 types):**
- `ASSET` (1000 series)
- `LIABILITY` (2000 series)
- `EQUITY` (3000 series)
- `INCOME` (4000 series)
- `EXPENSE` (5000 series)
- Enforced by ENUM constraint [migrations/migrate_accounting_and_dividends.py#L28](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_accounting_and_dividends.py#L28-L28)

**Standard Chart of Accounts (seeded):**
- **Assets (1000s)**: Polaris Bank Escrow (1010), DVA Clearing (1020), Loan Facilities Receivable (1030), Fines Receivable (1040)
- **Liabilities (2000s)**: Regular Savings (2010), Target Savings (2020), Welfare Pool (2030), Unallocated Suspense (2040)
- **Equity (3000s)**: Share Capital (3010), Statutory Reserve (3020), Education Reserve (3030), Retained Surplus (3040)
- **Income (4000s)**: Loan Admin Fees (4010), Registration Fees (4020), Passbook Fees (4030), Fines (4040), Exit Fees (4050), Sundry Income (4060)
- **Expenses (5000s)**: Bank Charges (5010), Welfare Grants (5020), AGM/Governance (5030), Legal/Audit (5040), Technology (5050)
- Additional admin accounts added dynamically: 1035, 4015, 4018, 4020, 4080, 5060-5100 [wbmf_db.py#L11026-L11037](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L11026-L11037)

**Transaction Posting:**
- Main function: `post_journal_entry()` [wbmf_db.py#L10889-L10925](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10889-L10925)
- Internal engine: `_post_journal_entry_with_cursor()` [wbmf_db.py#L10743-L10836](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10743-L10836)
- Strictly enforces: Total Debits == Total Credits (within 0.01 tolerance) [wbmf_db.py#L10790-L10792](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10790-L10792)
- Requires minimum 2 line items [wbmf_db.py#L10760-L10761](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10760-L10761)
- Journal entry number format: `JE-{YYYYMMDD}-{HEX}` [wbmf_db.py#L10794](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10794-L10794)
- Statuses: DRAFT, POSTED, REJECTED [migrations/migrate_accounting_and_dividends.py#L93](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_accounting_and_dividends.py#L93-L93)

**Reversal:**
- Function: `_reverse_journal_entry_with_cursor()` [wbmf_db.py#L10838-L10887](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10838-L10887)
- Mirrors original entry by swapping DEBIT/CREDIT on all lines
- Marks original entries as REVERSED status
- Creates new POSTED reversal entry

**Source Modules:**
- REMITTANCE_WATERFALL, LOAN_DISBURSEMENT, LOAN_REPAYMENT, EXIT_SETTLEMENT, WELFARE_PAYOUT, DIVIDEND_DISTRIBUTION, MANUAL_JOURNAL, LOAN_FORECLOSURE, MEMBER_ONBOARDING, ADMINISTRATIVE_GL, INTERNAL_TRANSFER [wbmf_db.py#L11016-L11023](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L11016-L11023)

**Ledger Categories (in transactions table):**
- SAVINGS, SHARE_CAPITAL, WELFARE_FUND, REGISTRATION_FEE, PASSBOOK_FEE, LOAN_DISBURSEMENT, LOAN_REPAYMENT, WELFARE_GRANT, DISCIPLINARY_FINE, MARKETPLACE_SETTLEMENT, ADMINISTRATIVE_LEVY, TARGET_SAVINGS, SUSPENSE_DEPOSIT, ADMINISTRATIVE_EXPENSE, ADMINISTRATIVE_INCOME, GL_TRANSFER, BANK_CHARGE_RECOVERY, LINKED_FEE [wbmf_db.py#L10975-L10983](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L10975-L10983)

**Financial Reports:**
- Trial Balance: `get_chart_of_accounts()` with real-time debit/credit/net balance [wbmf_db.py#L11264-L11303](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L11264-L11303)
- Income & Expenditure, Balance Sheet, Cash Flow - all derived from GL data
- Sync function: `sync_transactions_to_general_ledger()` - moves transactions table data into journal_entries [wbmf_db.py#L12667](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L12667-L12667)

---

## 7. Notification System

**Storage:**
- Table: `system_notifications`
- Fields: recipient_type (MEMBER, ALL_ADMIN, OFFICER), recipient_id, category, title, message, severity, reference_type, reference_id, milestone_tier, is_read
- Retrieved via `get_notifications()` [wbmf_db.py#L13784-L13808](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L13784-L13808)

**Creation:**
- Notifications are created inline within business logic functions (not a dedicated create function)
- Example: Loan default milestones (30/45/90 days) generate notifications for admins and guarantors [wbmf_db.py#L13544-L13591](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L13544-L13591)
- Admin notifications: recipient_type = 'ALL_ADMIN'
- Member notifications: recipient_type = 'MEMBER' with specific recipient_id
- Severity levels: WARNING (30 days), CRITICAL (45 days), DANGER (90 days) [wbmf_db.py#L13553](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L13553-L13553)

**Delivery:**
- Pull-based: clients fetch via `GET /api/notifications` [wbmf_api.py#L3451-L3455](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3451-L3455)
- No push/email/SMS delivery observed in the code reviewed
- Read status tracked via `is_read` column, set by `mark_notification_as_read()` [wbmf_db.py#L13810-L13820](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L13810-L13820)
- Login prompts also serve as in-app notifications/alerts [wbmf_api.py#L3462-L3465](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3462-L3465)

---

## 8. File/Image Upload Handling

**Upload Endpoint:**
- `POST /api/upload` [wbmf_api.py#L2997-L3030](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2997-L3030)
- Requires authentication (user must be logged in)

**Storage Location:**
- Files stored in `uploads/` directory relative to project root [wbmf_api.py#L3014](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3014-L3014)
- Directory auto-created with `os.makedirs(..., exist_ok=True)` [wbmf_api.py#L3015](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3015-L3015)
- URL path: `/uploads/{filename}` [wbmf_api.py#L3023](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3023-L3023)
- The uploads folder contains a `.gitkeep` file (empty directory tracked in git)

**Validation:**
- Allowed extensions: `.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp`, `.docx`, `.doc`, `.txt` [wbmf_api.py#L3006](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3006-L3006)
- Extension check is case-insensitive (lowered before comparison) [wbmf_api.py#L3007](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3007-L3007)

**File Naming:**
- Pattern: `wmc_{user_id}_{timestamp}_{random_hex}{ext}` [wbmf_api.py#L3017](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L3017-L3017)
- Uses `secrets.token_hex(4)` for randomness to prevent filename collisions and enumeration

**Use Cases:**
- Loan appeal supporting documents
- Manual bank payment receipts
- KYC verification documents
- Registration receipts [wbmf_api.py#L2012](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L2012-L2012)
- Bank statement uploads for reconciliation [wbmf_api.py#L4867](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L4867-L4867)

---

## 9. Database Access Layer (wbmf_db.py)

**Library Used:**
- **Primary**: psycopg2 with PostgreSQL (Supabase) [wbmf_db.py#L36-L40](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L36-L40)
- **Fallback**: mysql-connector-python with MySQL [wbmf_db.py#L27-L33](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L27-L33)
- Uses raw SQL throughout — no ORM

**Main Class:**
- `WealthbridgeDB` - Singleton-style database connector and business logic engine [wbmf_db.py#L502](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L502-L502)
- Single instance created at module level in wbmf_api.py: `db = WealthbridgeDB()` [wbmf_api.py#L79](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L79-L79)

**Connection Management:**
- `get_connection()` - Main connection getter [wbmf_db.py#L637-L687](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L637-L687)
- PostgreSQL uses `ThreadedConnectionPool` (min 2, max 20 connections) [wbmf_db.py#L597-L607](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L597-L607)
- Pool is a class-level singleton with lock protection [wbmf_db.py#L547-L548](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L547-L548)
- Falls back to direct connection if pool fails [wbmf_db.py#L649-L661](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L649-L661)
- Port fallback: tries 5432, then 6543 (Supabase pooler ports) [wbmf_db.py#L610-L634](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L610-L634)

**PostgresConnectionWrapper:**
- Wraps psycopg2 connection to mirror mysql.connector interface [wbmf_db.py#L442-L499](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L442-L499)
- Provides `cursor(dictionary=True)`, `commit()`, `rollback()`, `close()` methods
- Uses `RealDictCursor` for dictionary-style rows [wbmf_db.py#L455](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L455-L455)
- Returns connections to pool on close [wbmf_db.py#L470-L480](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L470-L480)
- Autocommit enabled by default [wbmf_db.py#L448-L450](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L448-L450)

**Naming Conventions:**
- Query functions follow descriptive verb-noun patterns:
  - `get_*` - Read operations (e.g., `get_member_loans`, `get_chart_of_accounts`)
  - `create_*` - Insert operations (e.g., `create_loan_product`, `create_chart_of_accounts_account`)
  - `update_*` - Update operations (e.g., `update_loan_product`, `update_administrative_ledger_status`)
  - `post_*` - Transactional posting (e.g., `post_journal_entry`)
  - `apply_*` - Application submission (e.g., `apply_for_loan`)
  - `review_*` - Approval workflows (e.g., `review_loan_application`)
  - `execute_*` - Complex operations (e.g., `execute_loan_foreclosure_offset`)
  - `_*` - Internal/private helpers (e.g., `_post_journal_entry_with_cursor`, `_reverse_journal_entry_with_cursor`)
  - `ensure_*` - Idempotent setup (e.g., `ensure_remittance_gl_readiness`, `ensure_super_admin_exists`)
  - `log_*` - Audit logging (e.g., `log_audit_event`)
  - `calculate_*` - Computation (e.g., `calculate_kyc_completion`)
  - `sync_*` - Synchronization (e.g., `sync_transactions_to_general_ledger`)

**Key Classes/Functions Summary:**
- `hash_password()` / `verify_password()` - Password crypto [wbmf_db.py#L63-L96](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L63-L96)
- `ROLE_PERMISSIONS` dict - Static RBAC matrix [wbmf_db.py#L102-L200+](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L102-L200)
- `PostgresConnectionWrapper` - DB compatibility layer [wbmf_db.py#L442-L499](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L442-L499)
- `WealthbridgeDB` class - ~14,000+ lines of database operations and business logic [wbmf_db.py#L502](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py#L502-L502)

---

## Additional Notes

**Migration Scripts (in `migrations/` and root):**
- `migrate_accounting_and_dividends.py` - Chart of Accounts, journal entries, dividend engine [migrations/migrate_accounting_and_dividends.py#L1-L100](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_accounting_and_dividends.py#L1-L100)
- `migrate_governance_suite.py` - RBAC tables, loan approval steps, audit logs, manual payments [migrations/migrate_governance_suite.py#L1-L80](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_governance_suite.py#L1-L80)
- `migrate_kyc_schema.py` - KYC fields, bank details, BVN, contact change approval [migrations/migrate_kyc_schema.py#L1-L69](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_kyc_schema.py#L1-L69)
- `migrate_member_operations.py` - Member status enum, guarantor status, member_exits table [migrations/migrate_member_operations.py#L1-L80](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_member_operations.py#L1-L80)
- `migrate_statutory_loan_products.py` - Seed 4 loan products [migrations/migrate_statutory_loan_products.py#L1-L80](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_statutory_loan_products.py#L1-L80)
- `migrate_target_savings.py` - Target savings accounts and transactions [migrations/migrate_target_savings.py#L1-L80](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrations\migrate_target_savings.py#L1-L80)
- `migrate_payment_advice.py`, `migrate_registration_fee_advice.py`, `migrate_pad_column.py`, `migrate_paystack.py` - Additional migrations

**Payment Gateways:**
- **Squad (GTBank/HabariPay)**: `squad_service.py` - Checkout, DVA, NUBAN resolution, webhooks, direct charge, USSD [squad_service.py#L1-L100](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\squad_service.py#L1-L100)
- **Paystack**: `paystack_service.py` - DVA, NUBAN resolution, bank list, webhooks, checkout [paystack_service.py#L1-L100](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\paystack_service.py#L1-L100)
- **VerifyMe.ng**: Integrated directly in wbmf_api.py for bank list and account name resolution [wbmf_api.py#L153-L317](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py#L153-L317)

**Client Config (config.js):**
- Supabase config (PostgreSQL backend) [config.js#L7-L12](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\config.js#L7-L12)
- Firebase config (for real-time features/notifications) [config.js#L14-L23](c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\config.js#L14-L23)

Let me verify the existing marketplace hooks and schema directly.

I've read the spec and completed a full inspection of the existing application. Here's the technical assessment and proposed plan. **I have not changed anything yet** — per your spec's final instruction, I'm presenting the integration assessment first.

## 1. Existing application — technical assessment

**Stack (as built, not as README claims):**
- **Backend:** FastAPI (Python 3.11), ASGI entrypoint [app.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.py#L16-L22), app object + routes in [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L44-L79). ~195 endpoints. Deployed via Render/Procfile/gunicorn.
- **DB layer:** [wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L502-L687) — single `WealthbridgeDB` class, **raw SQL via psycopg2** against Supabase/PostgreSQL (legacy MySQL fallback + MySQL→PG translator). `ThreadedConnectionPool`, no ORM.
- **Frontend:** Vanilla JS SPA — [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html) + [app.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L1590-L1726) (~160 functions), hash routing (`#/dashboard`, `#/loans`, `#/executive`…), Tailwind CDN + CSS tokens in styles.css. PWA (manifest + [sw.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/sw.js)).

**Auth:** `POST /api/auth/login` → bearer token ([wbmf_api.py#L930](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L930-L959)), sessions in `wbmf_sessions.json`, PBKDF2-SHA256 100k hashes ([wbmf_db.py#L63-L96](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L63-L96)). RBAC via `require_permission()` + `role_permissions` tables; roles include PRESIDENT, GENERAL_SECRETARY, FINANCIAL_SECRETARY, TREASURER.

**Loan platform (the critical integration target):** `loans`, `loan_products`, `loan_guarantors`, `loan_approval_steps`, `loan_appeals`. Apply: `apply_for_loan()` [wbmf_db.py#L7086](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L7086-L7223). Approval chain: GUARANTOR_CONSENT → CREDIT_COMMITTEE (33%) → FINANCIAL_SECRETARY (66%) → TREASURER (100%→disbursed), logged in `loan_approval_steps` [wbmf_db.py#L7380-L7479](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L7380-L7479). Products include `GENERAL_PURCHASE_LOAN` already.

**Ledger:** true double-entry — `chart_of_accounts` (ASSET/LIABILITY/EQUITY/INCOME/EXPENSE), `journal_entries` + `journal_entry_lines`. Posting `post_journal_entry()` enforces Dr=Cr, reversal via `_reverse_journal_entry_with_cursor()` [wbmf_db.py#L10743-L10925](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L10743-L10925). Monetary columns are `NUMERIC(15,2)`. **`MARKETPLACE_SETTLEMENT` already exists as a `ledger_category`** ([supabase_schema.sql#L284](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/sql/supabase_schema.sql#L284-L284)).

**Notifications:** `system_notifications` (recipient_type MEMBER/ALL_ADMIN/OFFICER), pull-based `GET /api/notifications`; created inline in business logic. **Uploads:** `POST /api/upload` → `uploads/` with extension whitelist.

## 2. Key finding — a Marketplace stub already exists (branded "CO-CARE")

- Tables [`marketplace_merchants`](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/sql/supabase_schema.sql#L500-L522) (one row per member, `UNIQUE member_id` — exactly your "one store per member" rule) and `marketplace_products`.
- Permission `view_marketplace` ("Browse CO-CARE Market").
- Frontend hooks: `redirectToMarketplacePortal()` [app.js#L4299-L4307](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L4299-L4307), and a "Proceed to Marketplace" button on the General Purchase Loan flow — but **no marketplace page, no cart, no orders, no External Market, no SureGift code exists yet**.

## 3. Proposed architecture (integrating, not isolating)

- **New `marketplace` route/view** in the existing SPA (`#/marketplace` with sub-routes), opened via a dashboard shortcut + configurable keyboard shortcut; session/bearer reused (spec §2).
- **New backend module `marketplace_api.py`** mounted into the existing FastAPI app (APIRouter) — keeps `wbmf_api.py` untouched; plus a `marketplace_db.py` for SQL, reusing `WealthbridgeDB` connection/pool.
- **Extend, don't replace** the two existing marketplace tables (rename/alias to your `marketplace_stores`/`marketplace_products` model) and add the remainder of the ~17 entities from spec §25 (orders, order_items, purchase_financing, payments, deliveries, settlements, reviews, disputes, external_purchase_requests, external_voucher_transactions, notifications, audit_logs).
- **Financing** creates linked records in the existing `loans`/`loan_approval_steps` with a `MARKETPLACE_PURCHASE` category — reusing the existing approval chain and status sync, never a parallel engine (spec §11).
- **Ledger** posts through the existing `post_journal_entry()` using existing accounts + `MARKETPLACE_SETTLEMENT` category; every reversal is a reversing entry.
- **Notifications** via existing `system_notifications`.
- **Migrating existing tables/columns is done via a new reversible `migrate_marketplace*.py`** following the repo's `migrations/` pattern; no destructive SQL; schema files updated.
- Per your standing rule, every change is appended to [WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt).

## 4. Implementation sequence

I'll follow your Stage 1–8 order (Foundation → Stores → Listings → Purchase workflow → Loan integration → Fulfilment/Settlement → External Market → Admin/Testing), verifying each stage before moving on, using synthetic test data only (spec §30).

## 5. Blockers / decisions before I start writing code

Two items genuinely block parts of the build (External Market + branding), and one affects how I proceed. Let me confirm.

Noted — stage-by-stage, keep **CO-CARE Marketplace** branding, External Market stubbed for later, target = your local sandbox PostgreSQL. Let me gather the exact integration points I need for Stage 1.

I have the full picture of the integration surface. Let me create a plan and implement **Stage 1 – Marketplace Foundation**.

Now mount the router in wbmf_api.py before the static-file mounts.

Now the frontend. Adding the sidebar link, mobile drawer entry, and the Marketplace page in index.html.

Now insert the Marketplace page. Let me place it before the executive page.

Now the app.js wiring. Let me review the init block and the existing marketplace stub.

Now let me verify both files parse correctly.

Router registers cleanly. Let me clean up the temp file and check the documentation file's format.

Let me confirm the full app imports cleanly with the router mounted.

I'll verify the Stage 1 deliverables are actually in place before reporting completion.

All Stage 1 artifacts are present. Let me run a final verification that the backend boots and the router registers cleanly.

Stage 1 (CO-CARE Marketplace Foundation) is verified complete.

**Delivered & verified:**
- [marketplace_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py) — new `APIRouter` factory mounted into the existing app. Live routes confirmed: `/api/marketplace/health`, `/api/marketplace/landing`, `/api/marketplace/me`. Catalogue reads degrade gracefully (empty lists, no fabricated data). Reuses existing auth, DB, and RBAC (`view_marketplace` / executive / SUPER_ADMIN).
- [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L5369-L5372) — router mounted before the static catch-all. No existing routes touched.
- [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html#L3589) — `#page-marketplace` workspace, sidebar link, mobile drawer entry, hotkey modal.
- [app.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L4304) — route wiring, Internal/External section switcher, landing loaders, configurable shortcut (default `Ctrl+Shift+M`), and `redirectToMarketplacePortal()` realigned to `navigateTo("marketplace")` (the old `switchPage` stub was dead code).
- Documentation appended: `SECTION 21` in [WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt#L561).

**Safeguards observed:** no production data touched, no invented SureGift endpoints (External Market shown as "not yet enabled"), legacy `marketplace_merchants`/`marketplace_products` tables extended rather than replaced.

Stage 2 (Internal Market — Store creation, one-store-per-member enforcement, store management, admin approval) will introduce **new schema** (store profile fields, approval workflow), so it needs your go-ahead first.

Approved. Let me inspect the existing marketplace schema and migration conventions before designing Stage 2.

Let me re-read the spec's Stage 2 requirements to build precisely to them.

Now let me inspect the current marketplace UI structure and existing permissions so Stage 2 fits the established patterns.

I now have full context on the existing schema, auth, RBAC, and DB wrapper. Here's the Stage 2 plan before I apply it.

## Stage 2 — Internal Market Stores: Plan

**Schema (reversible Postgres migration `migrations/migrate_marketplace_stores.py`, local-sandbox guarded):**
- Extend the existing `marketplace_merchants` table (already the store table, with `member_id UNIQUE` enforcing one-store-per-member) with: `store_description`, `logo_url`, `contact_phone`, `contact_email`, `store_location`, `approved_by`, `approved_at`, `approval_note`, `updated_at`.
- Widen `status` CHECK to: `PENDING_APPROVAL`, `APPROVED`, `SUSPENDED`, `CLOSED`, `REJECTED` (spec statuses; `APPROVED` == "Active", keeps Stage 1 queries valid).
- New `marketplace_store_categories` (seeded) and `marketplace_store_status_history` (spec's "status history" requirement).

**Backend ([marketplace_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py)):** member endpoints (`/store-categories`, `/stores`, `/stores/{id}`, `GET|POST|PUT /my-store`, `/my-store/close`) + admin endpoints (`/admin/stores`, approve/reject/suspend/reactivate/close), all server-side authorized and audit-logged.

**Frontend:** My Store create/edit form + status banner, Store Directory (search/filter → store detail modal), and an admin-only "Store Approvals" tab.

Applying now.

Now creating the reversible migration.

Migration applied to the local sandbox. Now let me check the audit_logs schema before wiring backend audit logging.

Now the Stage 2 backend. First, update imports and add module-level helpers.

Now add module-level helpers after `_safe_rows`.

Now insert the Stage 2 endpoints into the router.

Now verify the backend compiles and registers all Stage 2 routes.

16 routes registered. Now the frontend. Adding the admin tab button and store UI to index.html.

Now the JS. Let me verify helper functions exist, then wire Stage 2.

I'll complete Stage 2 verification and documentation. Let me start by verifying the code compiles and the routes resolve.

Output was truncated. Let me capture results to a file.

Let me run the checks separately with explicit markers.

The sandbox is interfering with shell redirection. Let me use a Python script to run checks and write results.

Backend compiles, 16 routes confirmed. Node check passed earlier (wrote `JS_OK`) but node isn't on the subprocess PATH. Let me verify the DB schema from the applied migration.

All Stage 2 DB changes verified: new columns present, both tables exist, 13 categories seeded. Let me clean up temp files and prepare the documentation.

Stage 2 verified. Now appending documentation.

**Stage 2 — Internal Market Stores: complete and verified.**

Verification results (local sandbox):
- `marketplace_api.py` compiles cleanly; **16 routes** registered under `/api/marketplace/*` (13 new in Stage 2).
- DB confirmed: `marketplace_merchants` has all new columns; `marketplace_store_categories` (13 rows) and `marketplace_store_status_history` both exist.
- `app.js` passed `node --check`. Temp verification files removed.
- Documentation appended: **SECTION 22: CO-CARE MARKETPLACE — STAGE 2 (INTERNAL MARKET STORES)**.

What this stage delivers: one-store-per-member enforcement (DB UNIQUE + API 409), store create/edit/close by owner, public store directory with search/category filter, store detail modal, and an admin-only approvals tab with approve/reject/suspend/reactivate/close — every transition logged to `marketplace_store_status_history` and the immutable `audit_logs`. Migration is fully reversible; no production data touched.

Next per the spec is **Stage 3 — Product & Service Listings** (add/list/edit products & services within an approved store; product-first catalogue browsing; categories; pricing/stock; images).

Approved. Let me inspect the current state and the spec's requirements for product listings before building.

Now let me read the current backend and the marketplace UI/JS sections to extend consistently.

Now let me look at the marketplace UI tabs and the migration pattern.

Now let me examine the Stage 2 JS block in app.js to extend consistently.

Let me check the DB wrapper's SQL translation to ensure JSONB and RETURNING work as expected.

Now I have full context. Let me build Stage 3.

Let me fix an awkward construct in the seeding logic.

Now let me apply the migration to the local sandbox.

Migration applied: 19 statements OK, 6 parents + 20 subcategories seeded. Now the backend.

Now inserting the Stage 3 backend block.

Let me verify the backend compiles and enumerate routes.

Backend verified — 25 routes (9 new). Now the UI. First the Browse Products tab.

Now add the product detail modal after the store modal.

Now the Stage 3 JavaScript. First wire the tab dispatch.

Let me check how app.js is loaded (module vs classic) to ensure inline handlers work.

I'll continue Stage 3 by finishing the JavaScript wiring. Let me first inspect the current state of the relevant app.js sections.

Let me read the Stage 1/2 block to understand patterns and find the insertion point.

Now let me read the Stage 3 HTML to match exact element IDs.

Now let me read the Stage 3 backend endpoints to match the response shapes.

Let me check `navigateTo` to confirm no hidden marketplace trigger.

Let me read the `ProductUpsertRequest` model to match field names and types.

Now I have full context. Let me update the todo list and implement.

Now add the marketplace route hydration (currently missing, so the page never loads data on navigation):

Now insert the Stage 3 JS block after the Stage 2 block:

Now bump the `app.js` cache-buster version in index.html:

Now verify JS syntax:

Let me use the editor's language diagnostics to validate the JS.

There's an existing JS sanity checker. Let me read it.

Let me install a JS engine to do a reliable parse-only syntax check.

Let me write a proper JS-aware balance checker (handles nested template literals) and run it on the isolated Stage 3 block.

Braces balance perfectly, but the scanner ends inside templates. Let me instrument it to find where.

---

**User**

Continue

**Assistant**

The scanner needs to treat `${` as a brace context. Let me fix it.

Found it — `open_pos` isn't pushed for quotes/comments but is popped. Let me fix.

Balanced. Let me also scan the entire `app.js` as an extra signal.

I'll verify the Stage 3 JS with the real JS parser (esprima was successfully installed per `_pipout.txt`), then finish docs and cleanup.

esprima 4.0.1 only supports up to ES2017 and chokes on pre-existing ES2020 syntax at line 761. Let me confirm that's the cause.

Confirmed: line 761 uses ES2020 optional chaining (`?.`) — esprima 4.0.1 can't parse it, so it's a parser limitation, not a code error. Let me check for a real JS engine.

No JS engine present. Let me check whether the Stage 3 block itself contains ES2020 syntax (which would block block-level esprima parsing), and try installing a bundled JS engine.

None of the ES2020 tokens fall inside the Stage 3 block, so esprima can validate the extracted block. Let me do that.

Real JS parser confirms the Stage 3 block is valid (28,721 chars, 24 functions, 0 ES2020 tokens). Now verifying the backend compiles and locating the doc insertion point.

Backend compiles OK. Let me read the tail of the docs to match format before appending Section 23.

Now let me confirm the exact Stage 3 route paths and migration details before documenting.

All details confirmed. Now appending Section 23 to the documentation.

Documentation appended. Now cleaning up the temporary verification scratch files.

Stage 3 is complete and verified. Summary:

**Stage 3 — Product & Service Listings (done)**
- **Migration** [migrate_marketplace_products.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/migrations/migrate_marketplace_products.py): extends `marketplace_products` (category_id, subcategory, listing_type, unit, condition, `image_urls`/`variations` JSONB, listing_status, etc.), adds `marketplace_product_categories` (6 parents + 20 subcategories) and `marketplace_product_reviews`. Reversible; applied to local sandbox only.
- **Backend** [marketplace_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py): 9 new endpoints (25 total) — `product-categories`, `catalogue`, `products/{id}`, plus owner CRUD + `publish`/`unpublish`/`archive`. Compiles OK; publish gated on APPROVED store; all writes audited.
- **Frontend** [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html) + [app.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js): product-first catalogue (search/filters/price/availability), product detail modal, seller dashboard + listing editor. Added route hydration for `#/marketplace`.
- **Verification**: real JS parser (esprima) → Stage 3 block (28,721 chars, 24 functions) SYNTAX OK; IDE diagnostics zero; backend compiles. Documentation appended as **SECTION 23**; temp scratch files removed.

Next per the spec's 8-stage sequence is **Stage 4 — Purchase Workflow** (payment options A = Pay Upfront, B = Deposit + Cooperative Balance, C = Full Cooperative Financing, buyer "My Purchases", order creation), with Loan Platform integration in Stage 5.

Approved. But first let me fix the bug you reported — clicking the Marketplace lands on the landing page instead of the marketplace. Let me investigate the routing.

Found the likely cause — `getHashRoute()` only returns the route if it's in `VALID_ROUTES`, otherwise it falls back to `"landing"`. Let me check `VALID_ROUTES`.

Confirmed the bug: `marketplace` is missing from `VALID_ROUTES`, so `#/marketplace` falls back to `landing`. Fixing it now.

Now let me verify the related entry points (General Purchase redirect and dashboard shortcut) route correctly.

The fix is a one-line change to `VALID_ROUTES`. Let me confirm diagnostics are clean and bump the cache-buster so the fix is picked up.

Let me record this fix in the documentation.

Fix applied and documented. Now let me re-read the spec's Stage 4 (Purchase Workflow) requirements before building, so the implementation is accurate.

Now let me check existing state: current marketplace tabs/UI, whether order tables already exist, and the Stage 1 foundation tables.

Let me set up the Stage 4 plan and inspect the existing backend patterns and current DB schema.

Now let me inspect the live sandbox schema so the new tables' FKs and types match exactly.

Schema confirmed (money is `numeric(15,2)`, no orders tables yet). Let me read the tab-dispatch helpers I'll extend.

I have everything needed. Let me create the Stage 4 migration.

Now applying the migration to the local sandbox.

Migration applied. Let me confirm the DB write wrapper's `lastrowid` behaviour before writing the backend.

Confirmed — the wrapper appends `RETURNING id` for INSERTs. Now adding the Stage 4 backend. First the imports and models.

Now adding `Query` to imports and inserting the Stage 4 endpoints.

I'll verify the Stage 4 backend compiles, then continue the build.

Backend compiles. Let me verify the Stage 4 routes are present and confirm the route count.

Backend verified — 29 routes including the 4 Stage 4 order endpoints. Now the frontend.

Now let me read the marketplace page HTML to see exactly what's there.

Now let me look at the product detail modal.

Now let me look at the Stage 3 JS functions in app.js, especially the purchase stub.

Let me find the end of the Stage 3 JS block.

Let me read the Stage 4 backend block to get exact response shapes for the JS.

Let me check the helper function signatures I'll rely on.

Let me check established patterns: `confirm(`, and the `showToast` signature.

Patterns confirmed. Now let me make the HTML edits.

Now add the purchase checkout and order detail modals after the product detail modal.

HTML done. Now the JS — first add the `purchases` dispatch branch.

Now replace the purchase stub with the full Stage 4 JS block.

Now bump the cache-buster in index.html.

Now validate the Stage 4 JS block syntax with esprima.

JS syntax valid, no ES2020 tokens. Now check IDE diagnostics.

Let me verify the My Purchases tab button exists in the marketplace page.

Let me verify the Stage 4 tables exist in the sandbox.

All 5 tables present. Now the documentation. Let me check the end of the docs file.

Now append Section 24 to the documentation.

---

