# WEALTHBRIDGE — Bill Payments (Utilities) + Pay-Later Integration Plan

## 1. Summary

Add a member-facing **Bill Payments** feature ("Utilities") to the Wealthbridge portal (`index.html`) and the Lite mobile app (`lite.html`). Members buy **Airtime, Data, Electricity, Cable TV** via Squad's vending API. The cooperative's Squad merchant wallet is debited by Squad and the member receives the value immediately. The spent amount is then recorded against the member as an **immediately-ACTIVE loan** ("Data/Utility Loan", repayable in full in the next payment cycle). Also add an **executive-only** Squad merchant balance + utility monitoring desk, and use Squad's payout account lookup to give every bank-entry point (member KYC **and** the executive bank desk) a searchable bank dropdown with automatic account-name resolution.

Confirmed decisions (from clarification):
- **Funding**: Squad debits the coop wallet at vend time; member's cost is booked as a member debt.
- **Services**: Airtime, Data, Electricity, Cable TV (no betting).
- **Surfaces**: Member web page **and** the Lite/APK app (`/lite`). No new APK binary needed — Lite is a WebView pointing at `/lite`, so web-layer changes ship on deploy.
- **Loan recording**: Immediately-ACTIVE loan row (no approval pipeline), exact amount, single bullet repayment next cycle.
- **Eligibility / limit**: `min(5% of member savings, ₦50,000)`, configurable.
- **Buy for others + bulk**: recipient may be a third party; bulk batches book one aggregated loan.
- **Parameters are dynamic**: the "Data/Utility Loan" is a normal loan product managed from the existing **Loan Products settings platform** (Executive → Loans desk), not hardcoded.
- **Executive monitoring desk**: Squad wallet balance + all utility purchases + period summary (exec-only).
- **API generation**: Unified `/vending/bills/*` for cable/electricity + classic `/vending/purchase/*` + `/vending/data-bundles` for airtime/data.
- **Exec-only**: `GET /merchant/balance` (amounts in KOBO).

## 2. Current State Analysis (grounded)

- **[squad_service.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py)** — `SquadService` class. Base URL auto-selects sandbox vs production from the key prefix ([lines 30-33](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L30-L33)); `SQUAD_BASE_URL` can override. `_get_headers()` already sends `Authorization: Bearer <SQUAD_SECRET_KEY>`. **[resolve_account_number](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L94-L144) already calls `POST /payout/account/lookup`** — the exact endpoint the user referenced. There is **no vending / airtime / data / electricity / merchant-balance code**.
- **[wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py)** — auth deps: `get_current_user` ([line 864](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L864)) and `require_permission("<perm>")` ([line 928](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L928)). Existing Squad routes: `/api/squad/banks` ([line 3112](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3112)), `/api/squad/resolve-account` ([line 3122](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3122)). Existing VerifyMe routes: `/api/verifyme/banks` ([line 3064](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3064)), `/api/verifyme/account` ([line 3080](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3080)).
- **Loan products** — table `loan_products` (columns: `id, product_name, product_code, description, min_membership_months, max_multiplier_of_savings, max_principal_ceiling, admin_cost_fee_percent, form_fee, min_tenure_months, max_tenure_months, is_active`). Routes `GET /api/loan-products`, `GET/POST /api/admin/loan-products`, `PUT /api/admin/loan-products/{product_id}` ([wbmf_api.py ~4918-4968](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L4918)). Admin UI: Executive → Loans desk (`#/executive`), table `loan-products-admin-tbody`, modal `modal-loan-product`, fields `lp-product-name`, `lp-product-code`, `lp-min-membership`, `lp-max-multiplier`, `lp-max-ceiling`, `lp-profit-percent`, `lp-form-fee`, `lp-min-tenure`, `lp-max-tenure`, `lp-description`, `lp-is-active`. JS: `loadAdminLoanProducts`, `openCreateLoanProductModal`, `openEditLoanProductModal`, `handleLoanProductSubmit` ([app.js ~17504-17646](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L17504)).
- **Loans** — table `loans` (key cols: `loan_reference, member_id, product_id, principal_amount, admin_cost_fee, total_amount_payable, tenure_months, monthly_installment, total_paid, outstanding_balance, status, approval_level_percent, current_approval_stage, application_date, disbursement_date, maturity_date, next_due_date, loan_category, source_order_id, source_financing_id`). Statuses include `ACTIVE`. `loan_category` values today: `STANDARD`, `MARKETPLACE_PURCHASE`. Repayment schedule via `_generate_loan_repayment_schedule` ([wbmf_db.py ~7653](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L7653)) → `loan_repayments(loan_id, installment_number, due_date, amount_due, amount_paid, status)`. The closest analogue is [create_linked_marketplace_loan](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py#L858) (inserts a `PENDING` `MARKETPLACE_PURCHASE` loan). Firestore mirrors `loans` + `loan_products` collections.
- **Web UI** — SPA with hash routes + sidebar; dynamic rendering in `app.js`; Tailwind. Profile & KYC modal `#modal-profile` ([index.html line 680](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html#L680)) with a **searchable bank dropdown + auto account-name autofill already built**: ids `profile-bank-name`, `profile-bank-code`, `profile-bank-account-num`, `profile-bank-account-name`, `profile-bank-list`, `profile-account-verify-status`; functions `loadVerifyMeBanks` ([app.js 10292](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10292)), `filterBankList` ([10338](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10338)), `selectBank` ([10408](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10408)), `verifyAccountName` ([10418](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10418)); global `cachedBanks` ([app.js 1014](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L1014)).
- **Bank-entry points** — the `BANK_FORM_MAP` registry ([app.js 10265-10290](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10265-L10290)) already powers searchable bank dropdowns + auto name resolution for `profile`, `admin-add`, `admin-edit`, sourced from `/verifyme/banks` + `/verifyme/account`. The executive "Add Cooperative Bank Account" desk (modal `modal-manage-coop-bank-account`, fields `coop-bank-name` / `coop-account-name` / `coop-account-num` / `coop-bank-branch`, table `exec-coop-bank-accounts-tbody`, [handleCoopBankAccountSubmit](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L21554-L21590) → `POST /api/admin/cooperative-bank-accounts`) is still **fully free text** with no lookup.
- **Lite app** — [lite.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.html) (custom inline CSS, `<section class="view" data-view="X">`) + [lite.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js). View switching `showView(name)` ([lite.js 203](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js#L203)); auth via `api(path, opts)` helper adding `Bearer state.token` ([lite.js 165](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js#L165)); `MAIN_APP_URL = "https://wealthbridge-app.onrender.com"` ([lite.js 13](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js#L13)); existing Squad pay flow `squadPay()` / `verifyPendingSquad()` ([lite.js 630-687](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js#L630)).
- **Env** — `.env.example` declares `SQUAD_PUBLIC_KEY`, `SQUAD_SECRET_KEY`, `SQUAD_ENV`, `RECONCILE_SECRET`.
- **Docs** — `WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt` (numbered chronological sections; latest ≈ Section 41).

## 3. Proposed Changes

### 3.1 Squad vending client — [squad_service.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py)
Add classmethods to `SquadService` (all reuse `_get_headers()` + `SQUAD_BASE_URL`, mirroring the existing method style/return dicts). Amounts are sent to the API in **kobo**; responses return naira — normalise inside the service so callers deal in naira.

| New method | HTTP call | Purpose |
|---|---|---|
| `list_data_bundles(network)` | `GET /vending/data-bundles?network=MTN` | Data bundle catalogue |
| `purchase_airtime(network, phone, amount_naira, ref)` | `POST /vending/purchase/airtime` | Airtime vend (amount→kobo) |
| `purchase_data(network, phone, bundle_code, ref)` | `POST /vending/purchase/data` | Data vend |
| `list_bill_products(service, provider)` | `GET /vending/bills/products?service=&provider=` | Cable/Electricity product catalogue |
| `lookup_bill_customer(service_path, payload)` | `POST /vending/bills/lookup/{cabletv\|electricity\|betting}` | Validate customer, return `validation_token` |
| `vend_bill(payload)` | `POST /vending/bills/vend` | Complete purchase (uses `validation_token`) |
| `get_vending_transaction(merchant_reference)` | `GET /vending/transactions/{merchant_reference}` | Poll 202/PENDING → SUCCESS |
| `list_electricity_providers()` | `GET /vending/utilities/electricity/service-providers` | Classic electricity provider list |
| `get_vending_history(page, per_page, action)` | `GET /vending/transactions?page=&perPage=&action=debit` | Vendor-side transaction history |
| `get_merchant_balance()` | `GET /merchant/balance` | Coop Squad wallet balance (**kobo**) |
| `lookup_payout_account(bank_code, account_number)` | `POST /payout/account/lookup` | Thin alias of existing `resolve_account_number` for the KYC flow |

Rules honoured: `validation_token` is single-use; only `SUCCESS` is final; never re-vend a PENDING transaction — poll `merchant_reference` instead; always use product codes returned by the products endpoint. Return the raw `meta_json` (meter token / bouquet / units / receipt) to the caller.

**Recipient-agnostic (third-party purchases)**: in the Airtime/Data methods, `phone` is the **recipient** number and may differ from the purchasing member. Electricity/Cable `customer_identifier` is likewise the meter/smartcard being credited (may be someone else's). No API change is required — the member is always the payer; the identifier is the beneficiary.

### 3.2 Persistence — new table + loan recording ([wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py) + migration script)
- **New table `bill_payments`** (idempotent CREATE TABLE + Firestore collection `bill_payments`):
  `id, reference (unique), batch_reference (nullable, groups a bulk submission), member_id, service (AIRTIME|DATA|ELECTRICITY|CABLE), provider, customer_identifier (recipient/meter/smartcard), recipient_label (optional, e.g. "My MTN line" / "Mum"), customer_name, amount, status (PENDING|SUCCESS|FAILED), squad_reference, merchant_reference, validation_token, meta_json, loan_id, created_at, updated_at`.
  `reference` + `merchant_reference` give idempotency (mirrors the existing `paystack_webhook_logs` / `_unique_locks` idempotency pattern).
- **`loans` ALTER (idempotent)**: `ADD COLUMN IF NOT EXISTS source_vending_ref VARCHAR(100)` + unique index; extend allowed `loan_category` to include `UTILITY_VENDING`.
- **New DB function `create_active_utility_loan(member_id, amount, ref)`**:
  1. Look up the loan product by `product_code = 'DATA_UTILITY_LOAN'` (created via the Loan Products settings platform). Fall back gracefully if absent.
  2. INSERT a `loans` row already `ACTIVE`: `loan_category='UTILITY_VENDING'`, `principal_amount=amount`, `admin_cost_fee` = `amount * admin_cost_fee_percent/100` (0 by default), `total_amount_payable`, `tenure_months=1`, `monthly_installment=total`, `total_paid=0`, `outstanding_balance=total`, `approval_level_percent=100`, `current_approval_stage='AUTO'`, `application_date=CURDATE()`, `disbursement_date=CURDATE()`, `source_vending_ref = batch_reference or reference`. **For a bulk batch, `amount` is the batch total so the member receives ONE loan per batch** (all `bill_payments` rows in the batch share that `loan_id`).
  3. Call `_generate_loan_repayment_schedule(...)` → **one** installment due the next cycle.
  4. Mirror to the Firestore `loans` collection (same shape as existing loan docs).
- **Migration script** `migrate_data_utility_loan.py` (follows [migrate_statutory_loan_products.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/migrate_statutory_loan_products.py) style): idempotently seeds the `DATA_UTILITY_LOAN` product with defaults `admin_cost_fee_percent=0`, `form_fee=0`, `min_tenure_months=1`, `max_tenure_months=1`, `min_membership_months=0`, **`max_multiplier_of_savings=0.05` (5% of member savings)**, **`max_principal_ceiling=50000` (₦50,000 cap)**, `is_active=true`; and creates the `bill_payments` table. At vend time the flow reads these same columns, so officers can retune the 5% / ₦50,000 envelope from the admin Loans desk with no code change.

### 3.3 API routes — [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py)
Member routes (`Depends(get_current_user)`), grouped under a new "Utilities / Vending" block near the existing Squad routes (~line 3120):

| Route | Method | Notes |
|---|---|---|
| `/api/vending/data-bundles` | GET | `?network=` |
| `/api/vending/electricity-providers` | GET | provider list |
| `/api/vending/products` | GET | `?service=&provider=` (cable/electricity) |
| `/api/vending/lookup` | POST | `{service, provider, customer_identifier, meter_type?}` → returns token + customer name + limits |
| `/api/vending/purchase` | POST | Single purchase. Pre-check the envelope: `amount ≤ min(max_multiplier_of_savings × member_savings, max_principal_ceiling) − outstanding_utility_debt` (default **5% of savings capped at ₦50,000**, headroom measured against the member's **unpaid** Data/Utility Loan balances) and membership months ≥ `min_membership_months`. Then server-side: generate `reference` → lookup (if needed) → `vend` → poll on 202 → on SUCCESS write `bill_payments` + `create_active_utility_loan` → return token/receipt + new loan summary. Idempotent on `reference`. |
| `/api/vending/purchase-bulk` | POST | `{service, provider, items:[{customer_identifier, recipient_label?, amount?...}]}`. Validate each line, enforce the same envelope against the **batch total**, vend each line, group them under one `batch_reference`, and book **one aggregated loan** for the batch. |
| `/api/vending/eligibility` | GET | Returns the member's live envelope for the UI: `member_savings`, `limit = min(multiplier×savings, ceiling)`, `remaining`, `outstanding_utility_debt` (sum of unpaid Data/Utility Loan balances), and the product params. Revolving line — headroom returns as the member repays. |
| `/api/vending/history` | GET | Member's own `bill_payments` rows |

Executive-only routes (`Depends(require_permission("view_executive_console"))`):
| `/api/admin/squad/balance` | GET | `SquadService.get_merchant_balance()`; amount in **kobo** (+ naira convenience field). |
| `/api/admin/vending/transactions` | GET | Paginated, filterable (service, status, member, date range) list of all `bill_payments` incl. linked `loan_id` — powers the monitoring desk. |
| `/api/admin/vending/summary` | GET | Totals for a period, spend by service, and total outstanding utility-loan exposure. |

Enforce the project rules: validate backend success state before returning 200 (use the existing `_assert_mutation_applied` convention); do any slow side-effects (notifications) in daemon threads. The envelope check must run **before** any Squad `vend` call so an over-limit request never debits the coop wallet.

### 3.4 Web UI — [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html) + [app.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js)
- Add sidebar nav item **"Bill Payments"** → hash route `#/bills`, page container `page-bills` (mirrors existing page pattern).
- **Eligibility banner** at the top sourced from `/api/vending/eligibility`: "You can spend up to ₦X (5% of savings, capped at ₦50,000)" + remaining **headroom** + outstanding (unpaid) amount. Headroom is a revolving line against unpaid Data/Utility Loans — it frees up as the member repays; a purchase never locks out the next one.
- Page tabs: **Airtime / Data / Electricity / Cable TV / Bulk**, each a small form:
  - Airtime: network select, **recipient phone** (prefilled with the member's own number), optional recipient label, amount.
  - Data: network select → bundle dropdown (from `/api/vending/data-bundles`), recipient phone.
  - Electricity: provider select, meter/account no., prepaid/postpaid, amount; `lookup` shows customer name + `minimum_vend`.
  - Cable: provider select (DSTV/GOTV/STARTIMES), smartcard no. → product (bouquet) dropdown from `/api/vending/products`.
  - **Bulk** (Airtime/Data): repeatable rows of `recipient phone + amount/bundle + label`, validated against the batch envelope, submitted to `/api/vending/purchase-bulk`.
- Shared flow: **Lookup → Confirm (shows customer name + amount + "For: <recipient>") → Purchase → Success card** showing token/units/receipt and "Added to your Data/Utility Loan — due next cycle".
- Render functions + handlers added to `app.js` (namespaced `vending*`, e.g. `renderBillsPage`, `vendingLookup`, `vendingPurchase`, `vendingPurchaseBulk`). Attach any new globals to `window` (project rule) for the sync engine.

### 3.5 Lite / APK UI — [lite.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.html) + [lite.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js)
- Add `<section class="view" data-view="bills">` and a bottom-nav entry; handlers use the existing `api()` helper. Same 5 tabs (incl. **Bulk**), the **eligibility banner** (5% of savings, cap ₦50,000), recipient field, and Lookup→Confirm→Purchase→Success flow, styled with the Lite dark theme.
- Because Lite is the WebView source for the APK, **no new APK build is required** — deploying the branch updates the installed app on next load.

### 3.6 Bank dropdown + account lookup (member KYC **and** executive platform)
Squad's `POST /payout/account/lookup` (already in `SquadService.resolve_account_number`) becomes the account-name resolver for **every** bank-entry point, driven by the existing reusable registry `BANK_FORM_MAP` ([app.js 10265-10290](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10265-L10290)).

1. **Switch the resolver source.** In `verifyAccountName(prefix)` ([app.js 10418](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10418)), resolve via `/api/squad/resolve-account` (backed by `POST /payout/account/lookup`) and fall back to `/api/verifyme/account` on failure. In `loadVerifyMeBanks(force)` ([app.js 10292](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10292)), seed `cachedBanks` from `/api/squad/banks` first, `/api/verifyme/banks` as fallback. Because all three existing entries (`profile`, `admin-add`, `admin-edit`) share these helpers, they all upgrade at once.
2. **Fix exec add/edit fields (currently free text).** `admin-add-bank-name` / `admin-edit-bank-name` ([index.html 251, 445](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html#L251)) are plain inputs already registered in `BANK_FORM_MAP`, but the markup lacks the `*-bank-code` hidden input, `*-bank-list` dropdown container and `*-account-verify-status` element. Add those three elements for both `admin-add` and `admin-edit`, and wire `oninput` → `filterBankList(prefix)` (bank name) and the account-number field → `verifyAccountName(prefix)`.
3. **NEW — Executive "Add Coop Bank Account" (the platform bank desk).** The modal `modal-manage-coop-bank-account` / form `form-manage-coop-bank-account` ([handleCoopBankAccountSubmit](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L21554-L21590), table `exec-coop-bank-accounts-tbody`) is entirely free text: `coop-bank-name`, `coop-account-name`, `coop-account-num`, `coop-bank-branch`. Upgrade it to the same searchable-dropdown + auto-name pattern:
   - Add a new `"coop-add"` entry to `BANK_FORM_MAP` → `{ name: "coop-bank-name", code: "coop-bank-code", list: "coop-bank-list", accNum: "coop-account-num", accName: "coop-account-name", status: "coop-account-verify-status" }`.
   - In [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html) (modal around line 5225 region / the modal definition) add the hidden `coop-bank-code`, the `coop-bank-list` dropdown, and the `coop-account-verify-status` element next to the existing fields; make `coop-account-name` readonly (auto-filled by lookup).
   - When a bank is selected / account number entered, resolve and auto-fill `coop-account-name`; keep `coop-bank-branch` manual.
   - No backend change needed: `handleCoopBankAccountSubmit` keeps POSTing `/api/admin/cooperative-bank-accounts` with `bank_name` + resolved `account_name`.
4. Keep `verifyAccountName` tolerant: if resolution fails, leave the name editable and show the status message (don't block submission).

### 3.7 Config / env
- No base-URL change needed: `SQUAD_BASE_URL` auto-derives from the key prefix (sandbox→`sandbox-api-d.squadco.com`, live→`api-d.squadco.com`). For production, set the **live** `SQUAD_SECRET_KEY` (non-`sandbox_`) on Render; document `SQUAD_BASE_URL` as an optional override in `.env.example`.

### 3.8 Documentation
- Append a new numbered section to `WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt` covering: vending client methods, `bill_payments` table, `UTILITY_VENDING` loan category + auto-active loan, the new routes (incl. exec balance + monitoring), the Bill Payments UI (web + Lite), the bank-lookup switch, and the env note.

### 3.9 Executive utility monitoring desk (new)
A new tab in the Executive console (`#/executive`), added to the existing tab strip exactly like the Loans desk (`desk-loans`); new section id `desk-utilities`, table `admin-vending-tbody`, summary strip `admin-vending-summary`.
- **Coop Squad wallet balance** card from `GET /api/admin/squad/balance` (kobo → naira) with a Refresh action and a low-balance warning.
- **Utility purchases table** from `GET /api/admin/vending/transactions`: Member | Service | Provider | Recipient/Meter | Amount | Squad ref | Loan ref | Status | Date, with filters (service, status, member search, date range) and pagination.
- **Summary strip** from `GET /api/admin/vending/summary`: period total, spend by service, outstanding utility-loan exposure.
- Row action: click through to the linked `loans` row / member dossier.
- JS `loadAdminVendingDesk()`, `loadAdminVendingSummary()`, `refreshSquadBalance()` (each `window`-attached), guarded by `view_executive_console`.

### 3.10 Data/Utility Loan configuration (dynamic parameters)
The loan is configured entirely from the existing **Loan Products settings platform** (Executive → Loans desk; modal `modal-loan-product`, fields `lp-*`; API `POST/PUT /api/admin/loan-products`). **No new admin UI is built.** Seeded values:

| Field | Value | Meaning |
|---|---|---|
| `product_name` | Data & Utility Loan | display name |
| `product_code` | `DATA_UTILITY_LOAN` | key the vending flow looks up |
| `max_multiplier_of_savings` | `0.05` | **5% of member savings** |
| `max_principal_ceiling` | `50000` | **₦50,000 hard cap** |
| `admin_cost_fee_percent` | `0.0` | no fee (editable) |
| `form_fee` | `0.0` | no form fee |
| `min_tenure_months` / `max_tenure_months` | `1` / `1` | single bullet, next cycle |
| `min_membership_months` | `0` | eligibility gate (editable) |
| `is_active` | `true` | master on/off |

Runtime mapping read at vend time (so officer edits apply instantly, no deploy):
- Per-purchase / batch limit = `min(max_multiplier_of_savings × member_savings, max_principal_ceiling)` → **5% of savings, capped ₦50,000**.
- Fee = `amount × admin_cost_fee_percent / 100`.
- Eligibility = member's completed membership months ≥ `min_membership_months`.
- `is_active = false` disables Bill Payments for all members.

## 4. Assumptions & Decisions
- **Loan product**: `DATA_UTILITY_LOAN` is a standard loan product created/seeded once and thereafter configured from the Executive Loan Products settings UI (dynamic params). No hardcoding.
- **Repayment**: one bullet installment due the next payment cycle (tenure 1). Admin fee defaults to 0 (exact amount) unless the product sets `admin_cost_fee_percent`.
- **Ordering of side effects**: the loan row is written only after Squad returns a final `SUCCESS` (never on PENDING). PENDING is polled via `merchant_reference`; no re-vend.
- **Idempotency**: our `reference` (unique) + Squad `merchant_reference`; duplicate submissions return the existing result.
- **Eligibility & limit**: a member may spend up to `min(5% of their savings, ₦50,000)` per cycle — driven by the `DATA_UTILITY_LOAN` product (`max_multiplier_of_savings` / `max_principal_ceiling`) and gated by `min_membership_months`. If the coop Squad wallet balance is insufficient, Squad returns an error surfaced to the user (the exec desk balance card monitors this).
- **Third parties & bulk**: the payer is always the member; the recipient phone / meter / smartcard may belong to anyone. A bulk submission books **one aggregated loan** for the batch (multiple `bill_payments` lines sharing a `batch_reference` and `loan_id`).
- **Monitoring**: officers get a utility monitoring desk (Squad balance + all purchases + period summary) under `view_executive_console`.
- **Configurability**: every threshold above lives on the `DATA_UTILITY_LOAN` product and is edited from the existing Loan Products settings UI; the vending flow re-reads it at each purchase.
- **Auth**: member token for vending; `view_executive_console` permission for merchant balance.
- **Firestore**: `bill_payments` collection + mirrored `loans` docs; Postgres is the write source of truth (consistent with marketplace loan creation).
- **No betting** in this pass (excluded by decision); the client method set leaves room to add it later.

## 5. Verification
1. **Unit/sandbox smoke** (sandbox keys): call `list_data_bundles('MTN')`, `list_electricity_providers()`, `list_bill_products('CABLE','DSTV')`, `get_merchant_balance()` and confirm expected shapes.
2. **End-to-end sandbox purchase** for each of the 4 services: lookup → confirm → purchase → assert (a) `bill_payments` row `SUCCESS`, (b) an `ACTIVE` `loans` row with `loan_category='UTILITY_VENDING'` and one `loan_repayments` installment due next cycle, (c) token/receipt shown. Re-submit the same `reference` and assert no duplicate loan.
3. **PENDING path**: force a 202 and assert the server polls `merchant_reference` and does not double-vend.
4. **Exec balance**: confirm `/api/admin/squad/balance` returns kobo and is rejected (403) for a non-executive token.
5. **KYC lookup**: in Profile & KYC, pick a bank from the searchable dropdown, enter a 10-digit NUBAN, confirm the account name auto-populates via Squad (fallback to VerifyMe on failure).
6. **Lite/APK**: load `/lite`, open Bill Payments, complete a purchase; confirm no new APK build is needed.
7. **Docs**: confirm the new section is appended.
8. **No secrets committed**: grep the diff for hardcoded keys before commit; switch `SQUAD_SECRET_KEY` to the live key only on Render.
9. **Envelope enforcement**: for a member with known savings, assert a purchase under `min(5%·savings, ₦50,000)` succeeds and one over the limit is rejected **before** any Squad `vend` call (no wallet debit).
10. **Bulk / third-party**: submit a bulk airtime batch for several recipient numbers; assert one `batch_reference`, **one** aggregated `loans` row, N `bill_payments` rows all sharing the `loan_id`, and the batch total enforced against the envelope.
11. **Exec monitoring desk**: as an executive, open the Utilities desk; confirm the Squad balance card (kobo→naira), the purchases table with filters, and the summary strip; confirm a non-executive token receives 403 on all three admin routes.
