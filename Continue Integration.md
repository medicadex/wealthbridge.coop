# Continue Integration

> **Workspace:** c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP

---

**User**

/plan `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\Continue Chat from Memory.md`
followup on this chat from line 3058 and continue the integration. /grill me for questions

**Assistant**

I'll start by reading the referenced file to understand the context, then explore the codebase.

Let me read the end of the file to understand where the integration left off.

The file has 1939 lines? But I read line 2900-3148 which returned content. Hmm, `Measure-Object -Line` counts lines but the file might have inconsistent line endings. Actually the Read tool showed up to line 3148. Let me use a different approach - the Read tool with offset. The Measure-Object gave 1939 lines but that might be because of how it counts. Let me just read the tail of the file.

Actually the Read result showed lines up to 3148. Let me read from 3140 onwards to the end.

Wait, Measure-Object -Line returned 1939 which contradicts. This file might have mixed line endings (\r without \n). Let me just read from line 3148 with a large limit.

The file ends at line 3148. Let me explore the codebase to understand the Squad integration state and what "continue the integration" means.

The directory is large due to Android build files. Let me target the key backend files and search for Squad-related code.

Let me read the key file: `squad_service.py`. And search for vending endpoints in `wbmf_api.py`, and existing Squad payment integration in `app.js`/`index.html`.

Let me read squad_service.py first.

Now I understand the Squad service. It already has a lot of capabilities. What's missing is the vending (airtime & data) endpoints:
- POST /vending/purchase/airtime
- POST /vending/purchase/data
- GET /vending/data-bundles?network=MTN
- GET /vending/transactions

Let me look at the existing Squad routes in wbmf_api.py to understand the routes and how they're wired. Let me search for routes.

This is a big file. Let me read the Squad section of wbmf_api.py from around 3100 to the end. Let me find the total lines of wbmf_api.py. Let me read from 3100 onward in chunks. Actually let me find where the squad section ends. Let me grep for more specific things - vending, airtime in wbmf_api.py.

Actually the grep matched "squad" heavily. Let me search specifically for "vending" and "airtime" globally.

Let me read the beginning of this chat file to understand the overall integration scope.

Let me scan key sections of the chat to identify the integration being built.

Hmm no matches. The Grep might not work on the .md file due to encoding? Let me try a simpler grep.

Let me delegate a focused read of the chat file to a search agent to identify what the integration is and where it stands.

I'll read the transcript file and analyze it systematically. Let me start by reading the file in chunks, focusing on the key sections you mentioned.

I have the beginning and end. Now let me read more of the middle sections to understand the full scope, especially around lines 1700-2500 and 2700-3000.


Now let me read the very last section more carefully to understand the final state, and also check the earlier parts for more context on the loan/Pay-Later discussion.



---

**User**

let us also add utility payments

info
Environment base URL:

Test: https://sandbox-api-d.squadco.com

Production: https://api-d.squadco.com

Authorization keys are to be passed via Headers as a Bearer token.

Example: Authorization: Bearer sandbox_sk_94f2b798466408ef4d19e848ee1a4d1a3e93f104046f


`c:\Users\Qadebowale\AppData\Roaming\Trae\User\workspaceStorage\ac5e882537854ccfb4b954f7b653b1c9\long-text\6b2ffe2f37d2317447bd5d89\my4pupvb-l20b\All reques....txt`

**Assistant**

The user switched to Default mode and wants to add **utility payments** (Squad Vending/Bills: Cable, Electricity, Betting). Let me explore the codebase to ground the implementation.

I'll systematically explore the codebase to answer all your questions. Let me start with parallel searches across multiple files.

Now let me read the key files. I'll start by examining the Squad API section in wbmf_api.py, the database files, and the frontend files:

Now let me read the Squad API section and key database methods in detail:


---

**User**

This API allows you to retrieve the list of electricity providers.

GET
https://sandbox-api-d.squadco.com/vending/utilities/electricity/service-providers


Lookup Meter
This Endpoint allows you to look up and retrieve the details of a meter

POST
https://sandbox-api-d.squadco.com/vending/utilities/electricity/lookup


Electricity Purchase(vending)
This endpoint generates and sells electricity tokens.

POST
https://sandbox-api-d.squadco.com/vending/utilities/electricity

Retrieve Transactions
This endpoint allows you to retrieve and verify the details and status of your transactions.

GET
https://sandbox-api-d.squadco.com/vending/transactions


**Assistant**

The mode is now Default. Let me gather focused context before proposing anything. Let me read the Squad routes and the frontend payment structure.

Let me check the frontend for existing Squad usage and any services/bills UI.

Now I understand the frontend patterns. Let me now ask the user clarifying questions since there's significant ambiguity:

Key ambiguities:
1. **Payment source / who pays for utilities**: Members pay for utilities via Squad checkout (like existing payment flow)? Or should it debit the member's cooperative savings/ledger? Or should it be exec/officer-initiated?
2. **Which vending API to use**: There are two API variants in the docs:
   - `/vending/purchase/airtime`, `/vending/purchase/data`, `/vending/data-bundles` (from earlier chat)
   - `/vending/bills/products`, `/vending/bills/lookup/{service}`, `/vending/bills/vend` (from "All reques....txt")
   - `/vending/utilities/electricity/service-providers`, `/vending/utilities/electricity/lookup`, `/vending/utilities/electricity` (latest message)
   The latest message emphasizes utilities (electricity). Which set to implement? Probably all (airtime, data, cable, electricity, betting).
3. **Scope**: Full feature (backend service + API routes + web UI + lite UI) or backend-only first?
4. **Wallet model**: Does the app have a member wallet to fund/debit, or does each purchase go through Squad's checkout inline widget?

Also the base URL: The user says test = sandbox-api-d.squadco.com, production = api-d.squadco.com. The squad_service.py already auto-selects based on key prefix.

Given "grill me for questions", I'll ask the most critical ones. But the mode is Default now — I can ask questions AND then implement.

Actually, the user said "/grill me for questions" which strongly indicates they want questions. Let me ask 3-4 well-structured questions.

Let me first quickly check: is there a member wallet concept? Let me grep for "wallet" in the codebase to inform question 1. And check the marketplace (marketplace_api.py) since the earlier chat mentioned marketplace.

Let me do a quick grep for "wallet".

I now have enough context. The app is a single-page app with hash routing (`#/dashboard`, `#/dues`, `#/marketplace`, etc.), sidebar navigation, and page divs `id="page-XXX"`.

There is no existing "Utilities" or "Bills" page. So adding utility payments means:
- Backend: extend squad_service.py with vending methods + add API routes in wbmf_api.py (both Postgres and Firestore db backends via the `db` object).
- Frontend: add a new page (e.g. `#/services` or `#/bills`) with UI, nav link.
- Possibly lite.js/lite.html too.

Given the significant scope and ambiguity, and the explicit ask to "grill me with questions", I'll ask clarifying questions now.

Critical questions:
1. **Payment model**: How should members pay for utilities/bills?
   - (a) Member pays directly via Squad checkout (card/transfer) at the point of purchase — no wallet debit. Squad's vending API debits Squad's merchant wallet? Actually, Squad's vending API requires a funded Squad wallet (the merchant's Squad balance). Hmm. Actually the vending API `POST /vending/bills/vend` sells to the customer and debits... Let me think. Squad's vending utilities API: you call vending with amount; Squad debits the merchant's Squad wallet and delivers the token. So the cooperative's Squad wallet funds it, and the member must pay separately. OR Squad's inline checkout collects the member's payment first.
   
   Actually, for a cooperative, the typical flow: member initiates service purchase → Squad inline checkout charges member's card → on success, then call vending API to deliver. Or debit member's savings.

   This is a key design decision. Let me ask.

2. **Scope of services**: Which services to include in this integration?
   - Airtime + Data + Electricity + Cable TV + Betting (all)
   - Just Electricity (per latest message)
   - Airtime + Data + Electricity + Cable (exclude betting)

3. **Where in the UI**: New "Bill Payments / Utilities" page accessible to members (and lite app), or a new executive desk, or both?

4. **API variant**: The docs provide two flows — the newer `/vending/bills/*` (products/lookup/vend) and the older `/vending/purchase/airtime|data`, `/vending/utilities/electricity/*`. Which to implement? Probably the newer unified `/vending/bills/*` plus airtime/data. Hmm, but the user explicitly pasted the electricity utilities endpoints. 

Given max 3 questions per round and 2 rounds max, let me pick the 3 most critical:
- Q1: Payment/funding model (how is the member charged?)
- Q2: Which services to include now
- Q3: Which API/endpoint style to use (or let me handle it)

Actually, let me reconsider Q3 — it may be too technical. Better to ask about UI placement.

Hmm, but "grill me for questions" suggests the user WANTS to be interrogated thoroughly on requirements. Let me ask a strong first round of 3-4 questions.

Actually, I realize I should also confirm whether they want the production base URL switch (the user said change base URL to production). squad_service.py already auto-switches based on key prefix. But the user's env var SQUAD_BASE_URL could override. Let me note that.

Let me also verify: is there a `.env` with SQUAD_BASE_URL? I can't read .env (it might not exist / gitignored). Let me check .env.example.

Let me read .env.example quickly to understand env vars.

Actually let me just ask the questions. But first a tiny check on .env.example and whether vending needs a funded Squad wallet.

Let me read .env.example.

I've mapped the current Squad integration. Before building, here's what I found so you can steer correctly:

- **Backend**: [squad_service.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py) already auto-switches sandbox↔production by key prefix, and has checkout, DVA, refunds, USSD, direct card/bank. **No vending/airtime/data/electricity code exists yet.**
- **API routes**: [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3100-L3580) has Squad routes but nothing for vending.
- **Frontend**: [index.html](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/index.html) is an SPA with hash routes + sidebar pages; [lite.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/lite.js) has a Squad pay widget. **There is no Utilities/Bills page anywhere.**

Four decisions drive the whole design:

Your answers change the design significantly — utility purchases become **member loans** (coop Squad wallet is debited, member's loan ledger is charged, repaid next cycle), plus an **executive-only `/merchant/balance`** viewer. That ties directly into the existing loan subsystem, so I need to map it precisely before writing code.

Let me explore the loan engine, the ledger/db layer, and the frontend page patterns in parallel.

I'll systematically explore the codebase to answer all 8 questions. Let me start by examining the key files in parallel.

I'll systematically explore the codebase to answer all 7 questions. Let me start by finding the relevant files and reading them in parallel.

Now let me read the key files in parallel:


Now let me read the key files in parallel to understand the loan subsystem:

Good, all files found. Let me read the key files in parallel to answer the questions.


Now let me dig deeper into the key functions and table schemas:


Good, I have the initial structure. Now let me search for the specific squad ledger methods and understand the class hierarchy better.


Good progress. Now let me read the key routing functions and sidebar/page structure from index.html:


Now let me read the specific sections I need. Let me get the class definitions, the transactions table schema, the squad methods, and the _emit_notification function.



---

**User**

this should be on the .apk app too

**Assistant**

Understood. Key design locked in: coop Squad wallet is debited → member receives value → the amount is recorded as a **member loan** payable next cycle. Plus a new executive-only `/merchant/balance` endpoint. Let me explore the loan subsystem so I record the debt correctly.

Let me look at the loan application function in wbmf_db.py (line 7394) and the API route apply_for_loan (line 4979) to understand how to record a loan. Also the statutory loan products migration to know product codes. And `marketplace_api.py` line 735 `_resolve_loan_product`.

Let me read these.

Now I understand the loan application flow: `apply_for_loan` inserts into `loans` table with status PENDING and an approval pipeline. That's a full approval workflow — not appropriate for instant vending purchases.

The user wants: on utility purchase, debit the coop Squad wallet (Squad does this), member gets value, and "member loan ledger is debited and transaction is recorded as loan for the member to payback in the next payment cycle."

Hmm. "member loan ledger is debited" is a bit odd phrasing. Let me re-read: "member loan ledger is debited and transaction is recorded as loan for the member to payback in the next payment cycle."

I think it means: The member incurs a debt (loan) equal to the purchase amount, to be repaid next payment cycle. So we need to record a loan record for the member.

But the existing loan flow requires approval pipeline and guarantors. For instant vending, we'd want a streamlined "record as loan" without the full approval pipeline, OR create a loan in an approved/disbursed state directly.

This is getting complex. There's ambiguity about HOW to record the loan:
- Create a `loans` row with status ACTIVE/DISBURSED (bypassing approval)?
- Or add to the member's monthly payment advice as an extra charge?
- Or a new dedicated table?

Given the project's pattern of "reverse-and-repost" and payment advices, maybe the cleanest is to add the vending purchase as an amount added to the member's next payment advice. But the user said "member loan ledger".

Hmm, I really should ask a clarifying question here because the exact accounting treatment is critical and ambiguous. Earlier the chat log (line 2900+) was exploring the loan subsystem precisely to design this.

Actually wait — let me reconsider. The user's answer said "member loan ledger is debited and transaction is recorded as loan for the member to payback in the next payment cycle." 

Maybe there's an existing "loan ledger" concept. Let me search for "loan_ledger".

Also let me reconsider the scale of this. This is a big feature. I should probably:
1. Clarify the loan-recording mechanism (since the existing apply_for_loan is a full approval pipeline).
2. Then implement.

But the user seems to want progress. However, getting the accounting wrong would be bad.

Let me search for "loan_ledger" and how loans get disbursed, and whether there's a direct "disburse" function. Also check the marketplace financing loan link migration (Stage 5) — maybe it already creates loans for marketplace purchases, which is analogous to what we need for vending.

Let me read `migrations/migrate_marketplace_financing_loan_link.py` and search for "loan_ledger".

Let me also check how marketplace records a financing loan (since General Purchase Loan via CO-CARE is the same concept - purchase now, pay later through the loan ledger).

Let me grep for "loan_ledger", "disburse", "GENERAL_PURCHASE_LOAN" usage.

There's no direct "loan_ledger". Let me look at how a loan gets disbursed (the final stage) to understand if there's a function that creates an ACTIVE loan with repayment schedule. Let me search for "def .*disburse" or where status is set to ACTIVE. Let me search wbmf_db.py for "SET status = 'ACTIVE'" and "loan_repayments INSERT".

Let me grep for "loan_repayments" INSERT in wbmf_db.py, and "ACTIVE" near loans.

Actually, let me step back and think about the scope/budget. This is a very large feature. I've spent a lot of exploration. I think the best approach:

Given the complexity of the loan-recording accounting, I should confirm the exact recording mechanism with the user. But the user already gave an answer. Let me interpret it reasonably and proceed, but I must ground it in the existing code.

Let me look at how the marketplace handles a "financing" purchase that links to a loan — because that's literally the same pattern (buy now, pay later, recorded as a loan). Let me read marketplace_api.py around 700-900 and the financing loan link migration.

Let me read marketplace_api.py lines 700-900.

Actually, let me reconsider — the marketplace financing might just create a PENDING loan application. Let me check.

Let me read marketplace_api.py 700-900.

Let me read the rest of create_linked_marketplace_loan (858-950) to see how the loan row is inserted (status etc.).

Now I understand the loan recording pattern. Marketplace creates a loan row with status PENDING and loan_category 'MARKETPLACE_PURCHASE'. It enters the approval hierarchy.

For vending, the user said: record as loan for the member to payback in the next payment cycle. This suggests a loan that's immediately active (no approval pipeline) since the value has already been delivered.

But maybe the user wants the same "loan application" approach (PENDING → approval). Hmm, but the value is delivered instantly by Squad, so the debt is real immediately; it can't be "pending approval".

Actually, re-reading: "member loan ledger is debited and transaction is recorded as loan for the member to payback in the next payment cycle." I think this means: the member's loan account/ledger is debited (i.e., they owe it), recorded as a loan to be repaid next cycle.

Given the complexity, I should ask ONE focused clarifying question about the loan-recording mechanism:
- Option A: Create an immediately-ACTIVE loan record in the `loans` table with category like 'UTILITY_VENDING' (no approval pipeline), plus a repayment schedule due next cycle.
- Option B: Create it through the existing approval hierarchy (PENDING) like marketplace financing.
- Option C: Add as an extra line item to the member's next monthly payment advice (not a loans row).

Hmm, but the user already answered the funding question with a specific description. Asking again might annoy. But the exact implementation is genuinely ambiguous and high-stakes.

Actually, let me reconsider. Let me re-read the user's exact words: "the cooporative squad wallet is debited by squad, the member get the value. member loan ledger is debited and transaction is recorded as loan for the member to payback in the next payment cycle."

I think "member loan ledger" = the loans table / loan account for the member. "debited" is odd (debit means reduce). Actually in the member's perspective, their loan liability increases. Hmm. Or "loan ledger debited" could mean the coop's "Loan Ledger" GL account is debited (asset increases) — double-entry! Yes! In double-entry accounting: when the coop pays out for a member (loan disbursement), you DEBIT "Loans Receivable" (asset) and CREDIT "Cash/Squad wallet" (asset). So "member loan ledger is debited" = debit the Loans Receivable asset account for that member.

So this is a proper accounting entry + a loan record. The project has a chart_of_accounts and GL. There's `_assert_mutation_applied` and double-entry.

OK this is getting deep. Let me look at how the ledger/GL posting works, e.g., how disbursement posts to GL. Search for functions like `post_gl_entry`, `record_ledger_entry`, `create_journal`.

Given the huge scope, and to avoid over-engineering, let me make a pragmatic decision and confirm with the user in one short question about the loan recording approach, then proceed.

Actually, I've already asked one round. The instruction says max 2 rounds. Let me ask a second (final) round with 1-2 targeted questions.

But wait — the user also said "add this for executive only" regarding /merchant/balance. That's clear.

Let me ask a focused question about the loan recording mechanism. Let me first quickly check the GL posting helper names so the options are grounded.

Let me grep for "gl_entries|journal_entries|post_gl|chart_of_accounts" def.

I've traced the loan engine. Two things remain genuinely ambiguous and high-stakes before I write code — the existing loan flow ([apply_for_loan](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L7394-L7531)) is a multi-stage approval pipeline, and marketplace purchases get recorded as a **PENDING** loan ([create_linked_marketplace_loan](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/marketplace_api.py#L858-L883)). Vending is different — Squad delivers the value instantly, so the debt is real immediately.

The user answered:
1. Immediate active loan (loan_category 'UTILITY_VENDING').
2. Exact amount, single bullet next cycle.
3. Additional: "this information should be dynamic according to the loan setting platform, we can create the data/utility loan and input the parameters."

So they want a new loan product (e.g., "Utility/Data Loan") configured in the loan_products platform, and the vending loan should use that product's parameters dynamically (admin fee %, tenure, etc.). So I should create a new loan product row for utility/data loans, and the vending flow reads its parameters from loan_products. But repayment default is single bullet next cycle with exact amount — but "dynamic according to loan setting platform" means the admin can configure the product (fee, tenure) and the vending loan adopts it.

So plan: 
- Add a new loan product, e.g., product_code "UTILITY_LOAN" / "DATA_UTILITY_LOAN", with configurable params (default admin_cost_fee_percent = 0, min/max tenure 1 month).
- The vending loan creation resolves the product by code, reads admin_cost_fee_percent and tenure, computes total payable, and creates an ACTIVE loan with a repayment schedule.

Now let me plan the implementation. This is large. Let me create a todo list and start implementing.

Given the mode is Default, I should now implement. But wait — the original request was `/plan`. The mode switched to Default. Hmm. The system reminder said "You are now in Default mode. Any instructions for other modes (e.g. Plan mode) are no Longer active."

So I should implement directly. But this is a big feature spanning backend + frontend + docs. Let me use TodoWrite to structure.

Actually — should I write a plan file first? The plan-mode instructions are no longer active. But given the size, writing a brief plan/todo is wise. I'll use TodoWrite for the task list and implement.

Let me think about what's needed:

### Backend

**1. `squad_service.py`** — add vending methods:
- `purchase_airtime(network, phone, amount_ngn, reference)` → POST /vending/purchase/airtime
- `purchase_data(network, phone, plan_code, reference)` → POST /vending/purchase/data
- `get_data_bundles(network)` → GET /vending/data-bundles?network=X
- `get_bill_products(service, provider)` → GET /vending/bills/products
- `lookup_bill_customer(service_path, service, provider, customer_identifier, meter_type)` → POST /vending/bills/lookup/{service_path}
- `vend_bill(validation_token, service, amount_kobo, products, customer)` → POST /vending/bills/vend
- `get_vending_transaction(merchant_reference)` → GET /vending/transactions/{ref}
- `get_merchant_balance()` → GET /merchant/balance (kobo)
- Also electricity classic endpoints: `get_electricity_providers()`, `electricity_lookup()`, `purchase_electricity()`. The user gave both bills and utilities electricity endpoints. Since we chose "Unified bills + classic airtime/data", I'll use unified bills for electricity/cable. The classic electricity endpoints may be redundant. But the user pasted them explicitly... Hmm. The user said option "Unified bills + classic airtime/data". So use unified bills for electricity/cable/betting and classic for airtime/data. Good.

**2. New loan product** — migration to add a "Utility/Data Loan" product (product_code 'UTILITY_DATA_LOAN'), plus allow dynamic params. Create a migration file `migrations/migrate_utility_vending_loan_product.py`. Also need a schema change: `loans.loan_category` column (already exists from marketplace migration), `source_order_id`, `source_financing_id`. We may add `source_reference` or reuse `purpose_narration`. Let me check the loans table schema for loan_category + source columns (they exist per migrate_marketplace_financing_loan_link.py). Good — I can reuse loan_category='UTILITY_VENDING'.

Also need a table to store vending transactions (for history + reconciliation + idempotency). E.g., `utility_vending_transactions`. Let me create a migration for that.

**3. `wbmf_db.py`** — add `record_utility_vending_loan(...)` method (Postgres/MySQL) that:
- creates the loan row ACTIVE with the product's params
- creates a loan_repayment row due next cycle
- records the vending transaction
- idempotent by Squad merchant reference.

**4. `wbmf_firestore*`** — the dual backend. This is a big complication. The system uses dual-backend (Postgres and Firestore). Implementing everything twice

---

**User**

Account Lookup
This API allows you lookup/confirm the account name of the recipient you intend to credit. This should be done before initiating the transfer.

POST
https://sandbox-api-d.squadco.com/payout/account/lookup
This API allows you confirm Account Name to be transferred to.
Parameters
Body
bank_code*

String

Unique NIP code that identifies a bank.

account_number*

String

Account number you want to transfer to

`c:\Users\Qadebowale\AppData\Roaming\Trae\User\workspaceStorage\ac5e882537854ccfb4b954f7b653b1c9\long-text\6b2ffe2f37d2317447bd5d89\my4qgqke-0vxn\Available....txt`

we can use this to select account number from drop down menu with a search instead of typin, member input account number and account name pop up automatically using the api, is this possible?


we can use this in the update kyc zone where a member input account number

**User**

Account Lookup
This API allows you lookup/confirm the account name of the recipient you intend to credit. This should be done before initiating the transfer.

POST
https://sandbox-api-d.squadco.com/payout/account/lookup
This API allows you confirm Account Name to be transferred to.
Parameters
Body
bank_code*

String

Unique NIP code that identifies a bank.

account_number*

String

Account number you want to transfer to

`c:\Users\Qadebowale\AppData\Roaming\Trae\User\workspaceStorage\ac5e882537854ccfb4b954f7b653b1c9\long-text\6b2ffe2f37d2317447bd5d89\my4qgqke-0vxn\Available....txt`

we can use this to select account number from drop down menu with a search instead of typin, member input account number and account name pop up automatically using the api, is this possible?


we can use this in the update kyc zone where a member input account number

**Assistant**

Good question — **yes, it's possible**, and most of the plumbing already exists: [SquadService.resolve_account_number](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L94-L144) + `GET /api/squad/banks` + `GET /api/squad/resolve-account` are already wired. Let me check the current KYC form to see what's free-text today.

Most of the account-lookup plumbing already exists (`/api/verifyme/banks` dropdown + `/api/verifyme/account` autofill via `cachedBanks`). Let me map the two remaining unknowns precisely before writing the plan: the loan-settings platform (so the Data/Utility loan is configurable) and the KYC zone + Lite app structure.

I'll systematically research the codebase to answer all your questions. Let me start by exploring the project structure and then dive into each part.

I'll conduct a thorough search of the WEALTHBRIDGE_WEB_APP codebase to map the loan products/loan settings platform. Let me start with parallel searches across multiple dimensions.

Now let me search for the specific areas mentioned in the task. I'll run multiple searches in parallel:


Good. Now let me search for loan product tables, API routes, and related code in parallel.


Now let me read the specific sections of these files in more detail:



Excellent. Now let me dig deeper into the specific details - the CREATE TABLE SQL, the loan products table schema, the INSERT statements for loans, and the repayment table.



Now let me find the KYC page/route and the render function, plus the lite app details:



The CREATE TABLE statements aren't found with that pattern. Let me search for where the table schema is defined - maybe in init or setup code. Let me also look at the specific function bodies.



Now let me get more details on the loan repayment schedule generation, the marketplace loan INSERT, the Firestore equivalent, and the frontend loan product admin form.



Let me continue reading to get the remaining information I need:



Now let me get the Firestore loan document shape, the full `loans` table schema (CREATE TABLE), and the `loan_category` values. Let me also check the marketplace financing loan link migration.





Let me get more details about the lite app structure, the KYC route, and the documentation file:





Let me also check the API_BASE_URL definition in lite.js:



Now let me find the hash route for the loan products admin page, and get the full loans table column list from a SELECT query. Let me also check the main admin navigation page where loan products are accessed.




Let me now find the page/section where the loan products admin table lives, and get the full loans table column list. Let me also check the Firestore loan document shape more thoroughly.






Perfect, I now have all the information I need. Let me compile this into a comprehensive structured report.

---

# WEALTHBRIDGE_WEB_APP Research Report

## PART A — KYC / Bank Account Zone (Web App)

### 1. KYC / Profile Bank Update Zone (`app.js`)
**File Path:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\app.js`

**DOM Element IDs (Bank/Profile Section):**
- `profile-bank-name` (bank name input) - line 10031
- `profile-bank-code` (bank code hidden/readonly field) - line 10035
- `profile-bank-account-num` (account number input) - line 10041
- `profile-bank-account-name` (resolved account name display) - line 10044
- `profile-bank-list` (dropdown list container) - line 10269
- `profile-account-verify-status` (status message display) - line 10272

**Key Functions & Line Numbers:**
- `loadMemberProfile(memberId)` - **lines 9973-10124** - Loads and populates the KYC/profile modal, including bank fields
- `handleProfileSubmit(e)` - **lines 10191-10260** - Handles profile/KYC form submission
- `loadVerifyMeBanks(force)` - **lines 10292-10309** - Loads bank list from API
- `showBankList(prefix)` - **lines 10315-10329** - Shows bank dropdown
- `filterBankList(prefix)` - **lines 10338-10348** - Filters bank list by search query
- `selectBank(prefix, bankName, bankCode)` - **lines 10408-10416** - Handles bank selection
- `verifyAccountName(prefix)` - **lines 10418-10473** - Resolves and verifies account name

### 2. Bank Dropdown & Account Name Resolution Logic

**`cachedBanks` Storage:**
- Defined as a global variable at **line 1014**: `let cachedBanks = [];`
- Companion flag: `banksLoaded` (boolean flag at line 1015) tracks whether banks have been loaded
- Populated by `loadVerifyMeBanks()` - sorted alphabetically by name

**Bank List Fetch (`/api/verifyme/banks`):**
- Called in `loadVerifyMeBanks()` at **line 10295**
- Returns list of banks, stored in `cachedBanks` array
- Cached locally after first fetch, subsequent calls return cached data

**Account Resolution (`/api/verifyme/account`):**
- Called in `verifyAccountName()` at **line 10454**
- Requires `bank_code` and `account_number` query parameters
- Resolves account holder name, auto-fills `profile-bank-account-name` field

**UI Element IDs for Profile Form:**
| Element ID | Purpose |
|------------|---------|
| `profile-bank-name` | Searchable bank name input (triggers dropdown) |
| `profile-bank-code` | Auto-populated bank code field |
| `profile-bank-list` | Dropdown container showing filtered results |
| `profile-bank-account-num` | 10-digit NUBAN account number input |
| `profile-bank-account-name` | Auto-resolved account name display |
| `profile-account-verify-status` | Verification status message |

**Input Handling Pattern:**
- Bank name input uses `oninput` event to trigger `filterBankList('profile')`
- Account number input uses `onblur`/`oninput` to trigger `verifyAccountName('profile')`
- Built-in validation requires 10-digit numeric account number

### 3. Backend VerifyMe Routes (`wbmf_api.py`)
**File Path:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`

#### Route `/api/verifyme/banks` - line 3064
- **Handler Function:** `get_nigerian_banks()`
- **Description:** Returns merged list of Nigerian banks from VerifyMe API
- **Response Shape:**
  ```json
  {
    "status": "success",
    "count": number,
    "data": [{"name": "Bank Name", "code": "BANK_CODE"}, ...]
  }
  ```

#### Route `/api/verifyme/account` - line 3080
- **Handler Function:** `verify_account_name()`
- **Query Parameters:** `bank_code` (string), `account_number` (10-digit string)
- **Description:** Resolves account holder name via VerifyMe
- **Response Shape:**
  ```json
  {
    "status": "success",
    "data": {"account_name": "ACCOUNT HOLDER NAME"}
  }
  ```

### 4. Backend Squad Routes (`wbmf_api.py`)

#### Route `/api/squad/banks` - line 3112
- **Handler Function:** `get_squad_banks()`
- **Description:** Returns list of Nigerian banks via GTSquad API
- **Response Shape:** Same as VerifyMe banks route

#### Route `/api/squad/resolve-account` - line 3122
- **Handler Function:** `resolve_squad_account()`
- **Query Parameters:** `bank_code` (string), `account_number` (10-digit string)
- **Description:** Resolves bank account holder name via GTSquad NIP
- **Response Shape:** Same as VerifyMe account route

### 5. KYC Page/Route in SPA
- **Hash Route:** `#/profile` (defined at line 1956, 1956, 1961 in app.js)
- **UI Element:** Modal `#modal-profile` in `index.html` (line 680) with title "Profile & KYC"
- **Modal Trigger:** Function `openProfileModal()` at line 9516 in app.js
- **Navigation:** Appears as "Profile & KYC" option in main navigation, opens modal form containing all KYC fields

---

## PART B — Lite Mobile App Structure

### 6. Lite App File Structure
- **HTML File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\lite.html` (~500 lines, inline CSS)
- **JS File:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\lite.js` (~1400 lines, self-contained)

**Page/Section Structure (`lite.html`):**
Pages are implemented as `<section class="view" data-view="VIEW_NAME">` elements:
1. `login` - Password login screen
2. `password-change` - Password change
3. `pin-setup` - 4-digit PIN setup
4. `unlock` - PIN unlock screen
5. `dashboard` - Main dashboard (balances, quick actions)
6. `payment` - Payments & Squad flow
7. `settings` - App settings
8. `transactions` - Transaction history
9. `health` - Financial health overview
10. `notifications` - Notifications center

**View Switching (`lite.js`):**
- Function `showView(name)` at **line 203** - toggles visibility by adding/removing `active` class on `.view` elements
- Only one view is visible at a time, controlled by bottom nav drawer

### 7. Lite App API & Authentication
- **Base URL:** `MAIN_APP_URL = "https://wealthbridge-app.onrender.com"` (line 13)
- **API Helper:** `api(path, opts)` function at **line 165** - wrapper around `fetch` with automatic auth
- **Authentication Header:** `Authorization: Bearer {state.token}` (set at line 169)
- **Token Storage:** Device token stored under key `K_DEVICE_TOKEN = "wmc_device_token"` (localStorage)
- **API Pattern:** All requests go through the `api()` helper which:
  - Adds Bearer token header
  - Handles JSON serialization
  - Implements offline caching
  - Handles error responses

### 8. Squad Payments Flow in Lite
- **Function `squadPay()`** - **lines 630-651** - Initializes Squad payment
- **Function `verifyPendingSquad()`** - **lines 657-687** - Verifies pending Squad transaction
- **Flow:**
  1. User enters amount on payment view
  2. `squadPay()` calls `/api/squad/initialize`
  3. Stores reference in `K_PENDING_SQD = "wmc_pending_squad_ref"`
  4. `verifyPendingSquad()` polls `/api/squad/verify/{ref}`
  5. Auto-updates ledger when payment is confirmed

### 9. CSS Framework
- **lite.html uses inline custom CSS (not Tailwind CDN)** - all styles are defined in `<style>` block starting at line 8
- Uses CSS custom properties (`--navy`, `--gold`, `--teal`, etc.) for consistent theming
- Reuses the same component patterns as the main web app (cards, buttons, forms) but with a dark Navy theme

---

## PART C — Documentation & Environment

### 10. System Documentation
- **File Path:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt`
- **Structure:** Chronological changelog with numbered sections (SECTION 15 onward, ~3000+ lines)
- **Top-level sections include:**
  - Section 15: Consolidated Transactions
  - Section 16: Reversed Transaction Exclusion
  - Section 17: Registration Panel Improvements
  - Section 18-28: Marketplace & Co-Care features
  - Section 29-33: Security fixes
  - Section 34: Android APK build system
  - Section 35: Android Biometric Login
  - Section 36: Lite App v2.0
  - Section 38: Notifications system
  - Section 41: Payment Channel Fixes

### 11. Environment Variables
- **File Path:** `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\.env.example`
- **SQUAD-related env vars:**
  - `SQUAD_PUBLIC_KEY`
  - `SQUAD_SECRET_KEY`
  - `SQUAD_ENV`
  - `RECONCILE_SECRET`

This completes the mapping of the KYC/bank zone and Lite app structure.

Let me get the full Firestore apply_for_loan to see the document shape, and also get the full loans table column list from a comprehensive query. Let me also check the form_fee ALTER TABLE and the desk-loans page.








Excellent. Now let me get the full SELECT query from the loan statement function to see all columns in the loans table, and also get the repayment schedule INSERT full context. Let me also check if there are more loan categories in use.







Now let me find the full list of loan status values and also look at the loan_repayments table columns more comprehensively. Let me also check the `_compute_loan_product_terms` function for the complete picture.








Now let me find the loans table schema more comprehensively - look for where it's created or where all columns are referenced. Let me also check the Firestore marketplace module for loan products.










Let me look at the review_loan_application function to see all the status values and column updates, and also find where the loan is set to ACTIVE/DISBURSED. Let me also look for the full loans table column list from a comprehensive query.












Let me now look at the disbursement flow to see when a loan becomes ACTIVE, and also look at the update_loan_product function to see all columns in the loan_products table. Let me also check for the `loan_category` check constraint values.














Let me find the disbursement logic and where the loan transitions to ACTIVE status. Let me also look at the full loan status lifecycle.


















Now I have a very comprehensive picture. Let me do a few final checks: look at the loan_repayments table columns more thoroughly, and check the `get_active_loan_products` function for the full column list.


















Let me get the full list of columns from the executive loans query to see all columns in the loans table.



















Now I have a comprehensive picture. Let me also check the `_apply_loan_repayment_allocation` function for the full loan_repayments INSERT, and check for the `loan_category` values that exist. Let me also look at the `source_order_id` and `source_financing_id` columns more carefully.

Let me also verify the Firestore loan_repayments equivalent.













Let me check the source_order_id and source_financing_id columns more carefully, and also look for the Firestore marketplace loan equivalents.














Perfect! Now I have gathered comprehensive information. Let me compile the final structured report.

---

# WEALTHBRIDGE_WEB_APP Loan Platform Research Report

This is a comprehensive, file-and-line grounded mapping of the WEALTHBRIDGE_WEB_APP loan products/loan settings platform.

---

## PART 1: Database Table - `loan_products` (Loan Product Settings/Configurations)

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`

### Table Definition
The `loan_products` table stores all configurable loan product parameters. It uses the following columns (from `INSERT` statements in `create_loan_product` function, lines 8170-8174, and `get_active_loan_products` function, lines 8121-8126):

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Primary key, auto-increment |
| `product_name` | VARCHAR | Display name of loan product |
| `product_code` | VARCHAR (unique) | Uppercase code identifier |
| `description` | TEXT | Optional policy summary for members |
| `min_membership_months` | INTEGER | Minimum required membership tenure |
| `max_multiplier_of_savings` | NUMERIC | Savings collateral multiplier (0 = not tied to savings) |
| `max_principal_ceiling` | NUMERIC | Maximum loan amount cap |
| `admin_cost_fee_percent` | NUMERIC | One-time admin/profit fee percentage |
| `form_fee` | NUMERIC | Fixed application fee (ALTER TABLE added at line 11292) |
| `min_tenure_months` | INTEGER | Minimum repayment duration |
| `max_tenure_months` | INTEGER | Maximum repayment duration |
| `is_active` | BOOLEAN | Whether the product is visible to members |

**Note**: The `form_fee` column was added via idempotent ALTER TABLE at line 11292, defaulting to 1000.00.

---

## PART 2: API Routes for Loan Products

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_api.py`

| HTTP Method | Route Path | Handler Function | Line | Description |
|-------------|------------|------------------|------|-------------|
| `GET` | `/api/loan-products` | `get_loan_products` | 4918 | Returns only ACTIVE loan products for member dropdown |
| `GET` | `/api/admin/loan-products` | `get_all_loan_products_admin` | 4929 | Returns ALL (active + inactive) products for admin management |
| `POST` | `/api/admin/loan-products` | `create_loan_product_endpoint` | 4941 | Creates new loan product (requires `manage_loans` permission) |
| `PUT` | `/api/admin/loan-products/{product_id}` | `update_loan_product_endpoint` | 4955 | Updates existing loan product (requires `manage_loans` permission) |

### Request Schema (LoanProductRequest class, lines 1309-1320):
```python
class LoanProductRequest(BaseModel):
    product_name: str = Field(..., min_length=2)
    product_code: str = Field(..., min_length=2)
    min_membership_months: int = Field(default=0, ge=0)
    max_multiplier_of_savings: float = Field(default=2.0, ge=0)
    max_principal_ceiling: float = Field(default=5000000.0, gt=0)
    admin_cost_fee_percent: float = Field(default=0.0, ge=0)
    form_fee: float = Field(default=1000.0, ge=0)
    min_tenure_months: int = Field(default=1, ge=1)
    max_tenure_months: int = Field(default=12, ge=1)
    is_active: bool = Field(default=True)
    description: Optional[str] = Field(default="")
```

---

## PART 3: Frontend UI for Loan Products Management

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\index.html`

### Page Location:
- The loan products admin table lives inside **`#desk-loans`** (lines 5253-5410), which is one of the executive dashboard tabs.
- Hash route: **`#/executive`** (the executive dashboard tab that contains `desk-loans`)

### Admin UI Components:

1. **Products Table** (lines 5373-5410):
   - Table id: `loan-products-admin-tbody`
   - Columns displayed: Product Code, Name, Min Months, Multiplier, Ceiling, Profit %, Form Fee, Tenure, Status, Action (Edit)

2. **Create/Edit Modal** (lines 1101-1185):
   - Modal id: `modal-loan-product`
   - Form id: `loan-product-form`
   - DOM element ids for form fields:
     - `lp-product-name` (text input)
     - `lp-product-code` (uppercase text input)
     - `lp-min-membership` (number)
     - `lp-max-multiplier` (number, step 0.1)
     - `lp-max-ceiling` (number)
     - `lp-profit-percent` (number)
     - `lp-form-fee` (number)
     - `lp-min-tenure` (number)
     - `lp-max-tenure` (number)
     - `lp-description` (text)
     - `lp-is-active` (checkbox)
     - `lp-edit-id` (hidden input for edit mode)

### Frontend JS Functions (app.js, lines 17500-17646):
| Function | Line | Description |
|----------|------|-------------|
| `loadAdminLoanProducts()` | 17504 | Loads and renders the loan products table via `/admin/loan-products` |
| `openCreateLoanProductModal()` | 17555 | Opens modal in create mode with defaults |
| `openEditLoanProductModal(productId)` | 17575 | Opens modal in edit mode, populates from cached product data |
| `closeLoanProductModal()` | 17596 | Closes the modal |
| `handleLoanProductSubmit(e)` | 17602 | Submits create/update request to API, refreshes table |

---

## PART 4: The `loans` Table Schema and Creation Flow

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`

### Columns from `INSERT`/`SELECT` queries:
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Primary key |
| `loan_reference` | VARCHAR | Unique ref like `L-WMC-2026-ABCD1234` |
| `member_id` | INTEGER | Borrower member ID |
| `product_id` | INTEGER | Foreign key to `loan_products.id` |
| `principal_amount` | NUMERIC | Approved loan amount |
| `admin_cost_fee` | NUMERIC | One-time fees + profit |
| `total_amount_payable` | NUMERIC | Principal + fees |
| `tenure_months` | INTEGER | Repayment duration |
| `monthly_installment` | NUMERIC | Equal monthly principal payment |
| `total_paid` | NUMERIC | Total amount repaid so far |
| `outstanding_balance` | NUMERIC | Remaining principal balance |
| `status` | VARCHAR | Application status (see below) |
| `approval_level_percent` | INTEGER | Approval progress (0-33-66-100%) |
| `current_approval_stage` | VARCHAR | Current review stage |
| `presidential_override` | BOOLEAN | Whether President approved directly |
| `purpose_narration` | TEXT | Member's stated purpose |
| `decline_reason` | TEXT | If declined, officer's reason |
| `declined_by_officer_id` | INTEGER | Officer who declined |
| `declined_by_role` | VARCHAR | Role of declining officer |
| `application_date` | DATE | Date application was lodged |
| `approval_date` | DATE | Date of final approval |
| `disbursement_date` | DATE | Date funds were released |
| `maturity_date` | DATE | Final repayment due date |
| `next_due_date` | DATE | Next installment due date |
| `loan_category` | VARCHAR | `'STANDARD'` (default) or `'MARKETPLACE_PURCHASE'` (added via migration line 58) |
| `source_order_id` | INTEGER | Linked marketplace order (added via migration line 60) |
| `source_financing_id` | INTEGER | Linked marketplace financing row (added via migration line 61) |
| `created_at` | TIMESTAMP | Row creation timestamp |
| `updated_at` | TIMESTAMP | Last update timestamp |

---

### Loan Application INSERT (from `apply_for_loan`, lines 7423-7436):
```sql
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
```

### Marketplace Linked Loan INSERT (from `marketplace_api.py`, lines 861-876):
```sql
INSERT INTO loans (
    loan_reference, member_id, product_id, principal_amount,
    admin_cost_fee, total_amount_payable, tenure_months,
    monthly_installment, total_paid, outstanding_balance,
    status, approval_level_percent, current_approval_stage,
    purpose_narration, application_date,
    loan_category, source_order_id, source_financing_id
) VALUES (
    %s, %s, %s, %s,
    %s, %s, %s,
    %s, 0.00, %s,
    'PENDING', 0, 'CREDIT_COMMITTEE',
    %s, CURRENT_DATE,
    'MARKETPLACE_PURCHASE', %s, %s
);
```

---

## PART 5: Existing Loan Category Values

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\migrate_statutory_loan_products.py`

### Seeded Loan Products (4 statutory bye-law products, lines 18-70):

| ID | Product Name | Product Code | Key Parameters |
|----|--------------|--------------|----------------|
| 1 | Ordinary loan (*2 of savings) | `ORDINARY_LOAN` | min_mem=6mo, mult=2.0×, ceiling=5M, fee=2.5%, tenure 1-24mo |
| 2 | Investment Loan | `INVESTMENT_LOAN` | min_mem=6mo, mult=3.0×, ceiling=10M, fee=3.0%, tenure 3-36mo |
| 3 | Salary Advance Loan | `SALARY_ADVANCE` | min_mem=1mo, mult=1.0×, ceiling=500k, fee=1.5%, tenure 1-3mo |
| 4 | General Purchase Loan | `GENERAL_PURCHASE_LOAN` | min_mem=3mo, mult=2.0×, ceiling=2M, fee=2.0%, tenure 1-12mo |

### Loan Status Values (from code analysis):
- `PENDING` - Application awaiting review
- `GUARANTOR_CONSENT` - Waiting for peer guarantor approval
- `CREDIT_COMMITTEE` - Stage 1 review (0% → 33%)
- `FINANCIAL_SECRETARY` - Stage 2 review (33% → 66%)
- `TREASURER` - Stage 3 review (66% → 100%)
- `APPROVED` - Final approval granted, awaiting disbursement
- `UNDER_APPEAL` - Member has appealed a decline
- `DECLINED` - Application rejected
- `ACTIVE` - Loan disbursed and in repayment
- `COMPLETED` - Fully repaid
- `MATURED` - Loan past due date

### Loan Category Values (from migration):
- `'STANDARD'` (default - all legacy loans)
- `'MARKETPLACE_PURCHASE'` (linked to marketplace purchase financing)

---

## PART 6: Firestore Equivalent for Loans and Loan Products

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_firestore.py`

### Firestore Collections:
1. **`loan_products` collection** (lines 1767-1770, `wbmf_firestore_credit_reports.py` lines 16-39):
   - Document fields: `id`, `product_name`, `product_code`, `max_principal_ceiling`, `max_principal_ceiling_kobo`, `admin_cost_fee_percent`, `max_multiplier_of_savings`, `min_tenure_months`, `max_tenure_months`, `form_fee`, `is_active`, `created_at`, `updated_at`
   - Accessed via: `get_active_loan_products()` method

2. **`loans` collection** (lines 670-686):
   - Document fields: `id`, `loan_reference`, `member_id`, `product_id`, `product_name`, `principal_amount_kobo`, `principal_amount`, `tenure_months`, `purpose_narration`, `status`, `approval_progress`, `guarantors`, `idempotency_key`, `application_date`, `created_at`

### Note: The Firestore loan engine exists as a parallel implementation, but the primary SQL implementation (PostgreSQL) is the active one used by the web app.

---

## PART 7: `loan_repayments` Table and Repayment Schedule

**Absolute File Path**: `c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\wbmf_db.py`

### `loan_repayments` Table Schema (from INSERT statements):
| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Primary key |
| `loan_id` | INTEGER | Foreign key to `loans.id` |
| `installment_number` | INTEGER | 1-based installment counter |
| `due_date` | DATE | Payment due date |
| `amount_due` | NUMERIC | Amount due for this installment |
| `amount_paid` | NUMERIC | Amount already paid |
| `paid_date` | TIMESTAMP | When this installment was paid |
| `transaction_ref` | VARCHAR | Linked ledger transaction reference |
| `status` | VARCHAR | `'PENDING'`, `'PARTIAL'`, `'PAID'`, `'OVERDUE'` |

### Repayment Schedule Generation (lines 7653-7686):
The function `_generate_loan_repayment_schedule` creates one row per month:
1. First installment includes principal portion + all admin fees
2. Middle installments = equal monthly principal amounts
3. Final installment = remaining balance adjustment
4. Installments are anchored to the disbursement date

### Repayment INSERT Example (line 7680-7686):
```sql
INSERT INTO loan_repayments (
    loan_id, installment_number, due_date,
    amount_due, amount_paid, status
) VALUES (
    %s, %s, %s, %s, 0.00, 'PENDING'
);
```

---

## Summary for Implementing DATA_UTILITY_LOAN:

To add a new `DATA_UTILITY_LOAN` product, you would:
1. Create a new loan product via the admin UI or API with product_code `DATA_UTILITY_LOAN`
2. The product would inherit the standard loan workflow (application → approval → disbursement)
3. For automatic active loan creation after utility purchase, you would replicate the `marketplace_api.create_linked_marketplace_loan` pattern:
   - Set `loan_category = 'DATA_UTILITY_VENDING'` (new category)
   - Set `status = 'ACTIVE'` immediately (bypassing approval)
   - Generate repayment schedule immediately with `_generate_loan_repayment_schedule`
   - The loan would use the existing repayment and disbursement infrastructure

I now have a complete, grounded picture. Before writing the plan, let me check the referenced chat context at line 3058 to be sure I capture the exact "integration" in progress.

The chat context confirms this is the same Squad-vending + Pay-Later integration that stalled on a quota error. Let me confirm the two implementation conventions I'll depend on: the Squad client shape and the auth/permission dependencies.

I now have everything needed. Squad's `/payout/account/lookup` is already implemented in [resolve_account_number](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/squad_service.py#L94-L144), member routes use `Depends(get_current_user)`, and exec routes use `Depends(require_permission(...))`. Writing the plan.

Now notify the user for review.

Let me call NotifyUser with the plan file path.

---

**User**

for line 92, we can also use the api  in add bank on executive platform.

**Assistant**

Got it — the Squad account-lookup should also power the **executive platform's "Add/Edit Bank"** flow, not just the member KYC zone. Let me inspect those fields.

There's a shared bank-field registry (`profile`, `admin-add`, `admin-edit`) and an executive "coop bank accounts" desk. Let me read both to get this right.

Found it. The executive platform has a **free-text** "Add Cooperative Bank Account" form ([handleCoopBankAccountSubmit](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L21554-L21590): `coop-bank-name`, `coop-account-name`, `coop-account-num`, `coop-bank-branch`) — no dropdown, no name resolution. And there's a reusable `BANK_FORM_MAP` registry ([app.js 10265-10290](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L10265-L10290)). Updating the plan to bring this flow in too.

Now updating the Current State Analysis for grounding.

Plan updated to include the executive bank desk. Re-submitting for review.

The plan keeps getting rejected without specific feedback, so let me pin down what you actually want changed rather than keep guessing.

Adding the three gaps. Let me re-read the plan sections I need to extend.

Now let me make the edits.

Edit A: §3.1 — add recipient/third-party note after the rules paragraph.

Edit B: §3.2 — add batch_reference column + aggregation note; and update loan func to accept batch.

Edit C: §3.3 — add bulk purchase + admin monitoring route.

Edit D: §3.4 — add recipient field + buy-for-others + bulk UI.

Edit E: §3.5 — same for Lite.

Edit F: add §3.9 and §3.10 after §3.8.

Edit G: §4 assumptions additions.

Edit H: §5 verification additions.

Let me read the rest (87-end) to get exact text for §3.5-§5.

I have §3.5 from earlier (lines 87-89) and §3.6-3.8 and §4, §5. Let me read from 87 to end.

Now let me make the edits.

Edit A: §3.1 rules line → append third-party note.
old: "Rules honoured: ... Return the raw `meta_json` (meter token / bouquet / units / receipt) to the caller."
new: same + "\n\n**Recipient-agnostic**: `phone` (airtime/data) and `customer_identifier` (electricity/cable) are the *beneficiary* and may differ from the purchasing member — the service layer does not assume the recipient is the member."

Edit B: §3.2 — add batch_reference to bill_payments columns and a bullet about batch aggregation.

old: "  `id, reference (unique), member_id, service (AIRTIME|DATA|ELECTRICITY|CABLE), provider, customer_identifier, customer_name, amount, status (PENDING|SUCCESS|FAILED), squad_reference, merchant_reference, validation_token, meta_json, loan_id, created_at, updated_at`."
new: add `batch_reference`, `recipient_phone`, `recipient_label`.

Also add a bullet: "**Batches (third-party / bulk)**: rows submitted together share `batch_reference`. The whole batch books **one** aggregated `UTILITY_VENDING` loan (sum of successful lines) so the member holds a single debt; every line's `loan_id` points to it."

Edit C: §3.3 — add rows:
| `/api/vending/purchase-bulk` | POST | array of lines; validates each, computes total, enforces `max_principal_ceiling`, books one aggregated loan |
| `/api/admin/vending/transactions` | GET | exec desk list

---

**User**

`c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\.trae\documents\WEALTHBRIDGE_UTILITY_BILL_PAYMENTS_PLAN.md``c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\.trae\documents\WEALTHBRIDGE_UTILITY_BILL_PAYMENTS_PLAN.md``c:\Users\Qadebowale\Desktop\The Official Corporators\WEALTHBRIDGE_WEB_APP\.trae\documents\WEALTHBRIDGE_UTILITY_BILL_PAYMENTS_PLAN.md` eligibility, 5% of members savings capped at 50,000 max, i guess this info is also in the loan settings on executive console

**Assistant**

Clear — eligibility is `min(5% of member savings, ₦50,000)`, which maps exactly onto the existing loan-product columns `max_multiplier_of_savings` (0.05) and `max_principal_ceiling` (50000). Updating the plan with that plus the three gaps.

Now Edit 2: §3.2 — add batch_reference column and update seeded params. Let me edit the table columns line and the migration bullet.

Line 53: `id, reference (unique), member_id, service (AIRTIME|DATA|ELECTRICITY|CABLE), provider, customer_identifier, customer_name, amount, status (PENDING|SUCCESS|FAILED), squad_reference, merchant_reference, validation_token, meta_json, loan_id, created_at, updated_at`.`

Add `batch_reference`, `recipient_label`.

And the migration bullet line 59-ish (now shifted by 2). Let me edit the migration bullet text: "idempotently seeds the `DATA_UTILITY_LOAN` product (defaults: 0% admin fee, `min_tenure_months=1`, `max_tenure_months=1`, `min_membership_months=0`, high ceiling, `is_active=true`)".

Update to: defaults 0% admin fee, min/max tenure 1, min_membership_months=0, `max_multiplier_of_savings=0.05` (5% of savings), `max_principal_ceiling=50000` (₦50,000 cap), form_fee=0, is_active=true.

Also add a bullet about batch aggregation and the loan function signature change: create_active_utility_loan(member_id, amount, ref) → add batch_ref. Let me update the function bullet to mention batch: "amount covers the whole batch".

Let me do the edits.

Now update the loan function bullet to mention the batch (amount = batch total), and the migration seed params.

Let me edit the function bullet 1 and add a batch note. And the migration bullet.

Edit: function bullet 1 → "Look up the loan product by `product_code = 'DATA_UTILITY_LOAN'`... For a bulk batch, `amount` is the batch total so the member gets **one** loan per batch."

And `source_vending_ref` = batch_reference (or single reference). Let me adjust: `source_vending_ref = batch_reference or reference`.

Let me edit bullets 1 and 2.

Actually simpler: edit bullet 1 to add the batch aggregation, and change `source_vending_ref=ref` to `source_vending_ref = batch_reference or reference`.

Let me do a combined edit on the function block.

Now Edit 3: §3.3 — add bulk purchase route + admin monitoring route + eligibility enforcement note.

Let me edit the routes table and the exec-only block.

Current:
```
| `/api/vending/purchase` | POST | server-side: generate `reference` → lookup (if needed) → `vend` → poll on 202 → on SUCCESS write `bill_payments` + `create_active_utility_loan` → return token/receipt + new loan summary. Idempotent on `reference`. |
| `/api/vending/history` | GET | member's own `bill_payments` rows |

Executive-only route:
| `/api/admin/squad/balance` | GET | `Depends(require_permission("view_executive_console"))` → `SquadService.get_merchant_balance()`; returns amount in **kobo** (+ naira convenience field). |

Enforce the project rules: ...
```

Let me replace with expanded table including bulk + eligibility + the admin monitoring routes.

New:
| `/api/vending/purchase` | POST | single purchase. Pre-check: `amount ≤ min(max_multiplier_of_savings × member_savings, max_principal_ceiling)` (default 5% of savings capped ₦50,000) and membership months ≥ `min_membership_months`. Then server-side: generate `reference` → lookup (if needed) → `vend` → poll on 202 → on SUCCESS write `bill_payments` + `create_active_utility_loan` → return token/receipt + new loan summary. Idempotent on `reference`. |
| `/api/vending/purchase-bulk` | POST | `{service, provider, items:[{customer_identifier, recipient_label?, amount?...}]}`. Validates each line, enforces the same eligibility on the batch total, vends each line, groups them under one `batch_reference`, and books ONE aggregated loan. |
| `/api/vending/eligibility` | GET | returns the member's current envelope: `member_savings`, computed `limit = min(multiplier×savings, ceiling)`, `remaining`, product params — used to render the UI. |
| `/api/vending/history` | GET | member's own `bill_payments` rows |

Executive-only routes:
| `/api/admin/squad/balance` | GET | ... |
| `/api/admin/vending/transactions` | GET | ... paginated list of all `bill_payments` with filters (service, status, member, date range) + linked `loan_id`. |
| `/api/admin/vending/summary` | GET | totals (today/period), spend by service, total outstanding utility-loan exposure. |

Let me write the edit.

Note: the "member_savings" — which savings? Project uses consolidated savings balance. I'll say "member savings balance (consolidated)". Reference the project_memory note: "Financial health metrics and mobile app displays MUST use the consolidated transaction list."

Let me edit.

Now Edit 4: §3.4 Web UI — add recipient/bulk and eligibility envelope display.

Current §3.4:
```
- Add sidebar nav item **"Bill Payments"** → hash route `#/bills`, page container `page-bills` (mirrors existing page pattern).
- Page tabs: **Airtime / Data / Electricity / Cable TV**, each a small form:
  - Airtime: network select, phone, amount.
  - Data: network select → bundle dropdown (from `/api/vending/data-bundles`), phone.
  - Electricity: provider select, meter/account no., prepaid/postpaid, amount; `lookup` shows customer name + `minimum_vend`.
  - Cable: provider select (DSTV/GOTV/STARTIMES), smartcard no. → product (bouquet) dropdown from `/api/vending/products`.
- Shared flow: **Lookup → Confirm (shows customer name + amount) → Purchase → Success card** showing token/units/receipt and "Added to your Data/Utility Loan — due next cycle".
- Render functions + handlers added to `app.js` (namespaced `vending*`, e.g. `renderBillsPage`, `vendingLookup`, `vendingPurchase`). Attach any new globals to `window` (project rule) for the sync engine.
```

Let me add:
- Eligibility banner at top: "You can spend up to ₦X this cycle (5% of savings, cap ₦50,000)." sourced from `/api/vending/eligibility`.
- Each form has a **Recipient phone** field defaulting to the member's own number, with an optional "For someone else" toggle + label.
- A **Bulk** tab (Airtime/Data): repeatable rows (phone + amount/bundle + label), submits to `/api/vending/purchase-bulk`.

Let me edit.

Now Edit 5: §3.5 Lite — update to mention recipient/bulk + eligibility.

Current: "- Add `<section class="view" data-view="bills">` and a bottom-nav entry; handlers use the existing `api()` helper. Same 4 tabs and Lookup→Confirm→Purchase→Success flow, styled with the Lite dark theme."

Update: "Same 5 tabs (incl. Bulk), eligibility banner, and Lookup→Confirm→Purchase→Success flow, styled with the Lite dark theme."

Let me edit.

Now Edit 6: add §3.9 (exec monitoring desk) and §3.10 (loan config detail) after §3.8, and renumber... Actually §3.7 and §3.8 are Config/env and Docs. Let me insert new sections 3.9 and 3.10 before "## 4. Assumptions". That keeps 3.7/3.8 as-is and adds 3.9/3.10. Slightly out of order but acceptable. Better: add them as 3.9 & 3.10 after 3.8.

Let me insert before "## 4. Assumptions & Decisions".

Let me read the §3.8/§4 boundary to get exact text.

From earlier: 
```
### 3.8 Documentation
- Append a new numbered section to `WEALTHBRIDGE_SYSTEM_DOCUMENTATION_A_TO_Z.txt` covering: vending client methods, `bill_payments` table, `UTILITY_VENDING` loan category + auto-active loan, the new routes (incl. exec-only balance), the Bill Payments UI (web + Lite), the KYC lookup switch, and the env note.

## 4. Assumptions & Decisions
```

Let me insert new sections between them.

Content:

### 3.9 Executive utility monitoring desk
- New tab in the Executive console (`#/executive`), placed alongside the existing desks (same pattern as the Loans desk `desk-loans`). New section id `desk-utilities`.
- Contents:
  1. **Coop Squad wallet balance** card from `GET /api/admin/squad/balance` (kobo→naira), with a "refresh" action and a low-balance warning.
  2. **Utility purchases table** (`admin-vending-tbody`) from `GET /api/admin/vending/transactions`: Member | Service | Provider | Recipient/Meter | Amount | Squad ref | Loan ref | Status | Date. Filters: service, status, member search, date range; pagination.
  3. **Summary strip** from `GET /api/admin/vending/summary`: period total, spend by service, outstanding utility-loan exposure.
- Row action: click through to the linked loan (`loans` row) and the member's dossier.
- JS: `loadAdminVendingDesk()`, `loadAdminVendingSummary()`, `refreshSquadBalance()` — all `window`-attached; guarded by `view_executive_console`.
- Nav/tab wiring: add the tab button into the executive tab strip and the `desk-utilities` container in index.html.

### 3.10 Data/Utility Loan configuration (dynamic parameters)
The loan is **fully configurable** from the existing Loan Products settings platform (Executive → Loans desk; modal `modal-loan-product`, fields `lp-*`; API `POST/PUT /api/admin/loan-products`). No new UI is built.

Seed (`DATA_UTILITY_LOAN`):
| Field | Value | Meaning |
|---|---|---|
| product_name | Data & Utility Loan | display |
| product_code | DATA_UTILITY_LOAN | key the vending flow looks up |
| `max_multiplier_of_savings` | 0.05 | **5% of member savings** |
| `max_principal_ceiling` | 50000 | **₦50,000 hard cap** |
| `admin_cost_fee_percent` | 0.0 | no fee (editable) |
| `form_fee` | 0.0 | no form fee |
| `min_tenure_months` / `max_tenure_months` | 1 / 1 | single bullet, next cycle |
| `min_membership_months` | 0 | eligibility gate (editable) |
| `is_active` | true | |

Runtime mapping (what the vending flow reads at vend time):
- Per-purchase/batch limit = `min(max_multiplier_of_savings × member_savings, max_principal_ceiling)`.
- Fee = `amount × admin_cost_fee_percent/100`.
- Eligibility = member's completed membership months ≥ `min_membership_months`.
- `is_active=false` disables the feature for all members.
Changes take effect immediately (no deploy) because the product row is read on each purchase.

Let me write the edit.

Now Edit 7: §4 assumptions — rewrite the Eligibility bullet.

Current line 152 (was 115): "- **Eligibility**: any member in good standing may use it; if the coop Squad wallet balance is insufficient, Squad returns an error surfaced to the user (exec balance view helps monitor this)."

Rewrite: "- **Eligibility & limit**: a member may spend up to `min(5% of their savings, ₦50,000)` per cycle (driven by the `DATA_UTILITY_LOAN` product's `max_multiplier_of_savings`/`max_principal_ceiling`); members must also meet `min_membership_months`. If the coop Squad wallet balance is insufficient, Squad returns an error surfaced to the user (the exec desk balance card monitors this)."

Also add bullets for third-party/bulk and exec desk.

Let me edit: replace the Eligibility bullet with the new one plus extra bullets.

Also update the "No betting" bullet? keep.

Let me do the edit on the Eligibility bullet and add bullets.

I'll replace:
"- **Eligibility**: any member in good standing may use it; if the coop Squad wallet balance is insufficient, Squad returns an error surfaced to the user (exec balance view helps monitor this)."

with:
"- **Eligibility & limit**: a member may spend up to `min(5% of their savings, ₦50,000)` per cycle, driven by the `DATA_UTILITY_LOAN` product (`max_multiplier_of_savings` / `max_principal_ceiling`) and gated by `min_membership_months`. If the coop Squad wallet balance is insufficient, Squad returns an error surfaced to the user (the exec desk balance card monitors this).
- **Third parties & bulk**: the payer is always the member; the recipient phone / meter / smartcard may belong to anyone. A bulk submission books **one aggregated loan** for the batch.
- **Monitoring**: officers get a utility monitoring desk (balance + all purchases + summary) under `view_executive_console`."

Let me edit.

Now Edit 8: §5 Verification — add steps for bulk/third-party, exec monitoring desk, and eligibility envelope.

Current §5 items 1-8. Let me insert new items.

Let me add after item 2 (end-to-end purchase) a new item about envelope rejection and bulk, and after item 4 (exec balance) the monitoring desk.

Let me re-read §5 exact text and edit.

From earlier (line numbers shifted). Let me just edit specific strings.

Item 2: "**End-to-end sandbox purchase** for each of the 4 services: lookup → confirm → purchase → assert (a) `bill_payments` row `SUCCESS`, (b) an `ACTIVE` `loans` row with `loan_category='UTILITY_VENDING'` and one `loan_repayments` installment due next cycle, (c) token/receipt shown. Re-submit the same `reference` and assert no duplicate loan."

I'll append new items after it.

Let me edit by replacing item 2 text with item 2 + new items 3,4 (renumbering later items). Renumbering is annoying. Instead, append items at the end as 9,10,11 to avoid renumbering. That's simpler and acceptable.

Current item 8 is the last. Let me append 9, 10, 11.

Let me find item 8 text: "8. **No secrets committed**: grep the diff for hardcoded keys before commit; switch `SQUAD_SECRET_KEY` to the live key only on Render."

Append after it:
"9. **Envelope enforcement**: set a member's savings so the 5%/₦50,000 limit is known; assert a purchase under the limit succeeds and one over the limit is rejected **before** any Squad vend (no wallet debit).
10. **Bulk / third-party**: submit a bulk airtime batch to several recipient numbers; assert one `batch_reference`, one aggregated `loans` row, N `bill_payments` rows all sharing the `loan_id`, and the batch total enforced against the envelope.
11. **Exec monitoring desk**: as an executive, open the Utilities desk; confirm the Squad balance card (kobo→naira), the purchases table with filters, and the summary strip; confirm a non-exec token gets 403."

Let me edit.

Now aligning the Summary section.

Plan updated with all four additions. Re-submitting for review.

I'll start by refreshing context from the plan file and key source files.

Plan is approved. Let me set up the task list and read the key source sections needed to implement.

Now let me look at the Create Active Utility Loan analogues in wbmf_db.py, and marketplace_api's create_linked_marketplace_loan. Let me also read the `require_permission` and `get_current_user` deps, and look at api patterns for `_assert_mutation_applied`.

Let me read wbmf_db.py sections. Let me search for the loan_products table definition, create_loan_product, _generate_loan_repayment_schedule, apply_for_loan insert, and the bill table setup patterns.

Let me use Grep to find relevant locations.

Let me read the key wbmf_db.py sections: loan_products table schema (find where table is defined - probably in init), get_active_loan_products (8113-8230), _generate_loan_repayment_schedule (7653-7720), and the loans INSERT pattern (apply_for_loan).

Let me also read marketplace_api.py create_linked_marketplace_loan (784-1080).

Let me search for loan_products table creation differently (maybe lowercase or with schema).

Now let me read the loans INSERT pattern (apply_for_loan ~7423 in the summary, but the grep shows 7288 in wbmf_db.py selects). Let me read around 7200-7530 to understand the loan insert and structure. Also read the form_fee ALTER around 11290, and the schema init section for how tables are created.

Let me also read the marketplace_api create_linked_marketplace_loan.

Let me batch reads.

Now I have a good understanding of the loan insert pattern. Let me look at how tables are created (the schema init section) to add the `bill_payments` table properly. Let me find where loan_products table is created. Grep didn't find "CREATE TABLE IF NOT EXISTS loan_products". Let me search differently.

The tables seem to be created in another file or a schema SQL. Let me search for where `loan_products` table is created - maybe in a separate schema file. Let me look for a schema file.

Actually, grep for "CREATE TABLE" only found a few. Maybe the schema uses a big SQL string in a separate file like `database_schema.sql`. Let me search the repo.

Actually, let me look at the squad_pending_payments table creation around 4728 to understand the pattern used for new tables (this is a recently added table). Let me read that section.

The tables are created via schema SQL files + runtime idempotent `_ensure_*` methods. Given the plan says "idempotent CREATE TABLE + Firestore collection bill_payments", I'll follow the `_ensure_squad_pending_table` pattern within a new `_ensure_bill_payments_table` and call it in the relevant methods. Also need a migration script.

Given the scale, I'll structure the DB methods:
- `_ensure_bill_payments_table(self, cursor)` — idempotent CREATE TABLE.
- `get_loan_product_by_code(self, product_code)` 
- `get_member_savings_balance(member_id)` — actually there's already `savings_accounts.total_balance`.
- `create_active_utility_loan(self, member_id, amount, ref, source_vending_ref=None)` — insert ACTIVE loan + schedule + mirror.
- `record_bill_payment(...)` insert.
- `list_member_bill_payments(member_id)`.
- `list_all_bill_payments(...)` for exec.
- `get_vending_summary(...)`.
- `get_member_membership_months(member_id)`.

Let me look at how Firestore mirror is done for loans in wbmf_db.py. Let me grep for "collection(" or "firestore" in wbmf_db.py.

Actually, the dual backend (PostgreSQL primary + Firestore mirror) mentioned in the summary. Let me check how loans are mirrored. Let me grep.

The Firestore mirror is not in wbmf_db.py within these grep results. The summary said "dual backend (PostgreSQL primary + Firestore mirror)". Let me check how loans are mirrored — maybe there's a separate firestore sync module or the db class has a different mechanism. Let me grep for "firestore" across the repo.

Actually, let me not over-engineer. The plan mentions mirroring to Firestore `loans` collection. But if there is no existing mirror mechanism in wbmf_db.py for loans, maybe the Firestore mirror is handled elsewhere or automatically. Let me search more broadly.

There is a wbmf_firestore.py and various wbmf_firestore_*.py modules. The Firestore operations for loans are likely handled there, and wbmf_db.py's `get_connection` / `is_postgres` abstraction. Let me check how the codebase decides between postgres and firestore. Actually, looking at the `record_squad_pending_payment`, it directly uses SQL (`self.is_postgres`). The Firestore mirroring may be a separate sync. Given complexity and the plan says "Mirror to the Firestore loans collection (same shape as existing loan docs)", let me check how existing loans get mirrored to Firestore.

Let me grep in wbmf_firestore.py for loans.

Let me check the attachments dir for the Squad API reference docs the user provided.

The attachments dir doesn't exist (was for a different session). Let me check the "Continue Chat from Memory.md" for the Squad vending API docs the user pasted. Let me grep around it.

Let me read the section of Continue Chat from Memory.md around lines 3050-3120 to get the API docs the user pasted.

Now I have enough context. Let me implement §3.1 — the Squad vending client methods.

§3.1 done. Now let me inspect the `loans` and `savings_accounts` schema to build the DB layer correctly.

The migration file's loans table doesn't include `loan_category`/`source_order_id`/`source_financing_id` — those were added later via ALTER (as seen in marketplace). Let me read the loans table definition in the migration (388-450) and check current columns. Also read savings_accounts (208-245).

Let me read those sections. Also check where `loan_category` etc. are ALTERed in wbmf_db.py to follow the idempotent-add pattern.

Good. Let me read the marketplace migration to mirror the ALTER style, and check where these columns are ensured at runtime (there must be an idempotent ensure in wbmf_db.py for marketplace). Let me read migrate_marketplace_financing_loan_link.py.

Now I understand the migration + schema pattern. Also I need to check where the runtime ensures loan_category columns exist (so that create_active_utility_loan doesn't fail if migration not run). Let me search for where the runtime adds `loan_category` column. Probably in `ensure_*_readiness`. Let me grep for "marketplace" ensure in wbmf_db.py, or the runtime ALTER for loan_category.

Actually the marketplace insert would fail if the column doesn't exist, so the runtime likely runs the ALTER on startup. Let me grep for "ADD COLUMN IF NOT EXISTS" in wbmf_db.py.

Now §3.2 — the DB layer. Let me add the `bill_payments` table, loan plumbing, and functions to `wbmf_db.py`.

I need to declare the `_bill_payments_ready` class flag. Let me find where `_remittance_gl_ready` is declared.

The `_remittance_gl_ready = False` is declared at line 11725, which is AFTER my new methods (8250). But that's fine because class attribute lookup happens at runtime (when the method is called), not at class-definition time. Since the class body is fully executed before any instance method runs, `_bill_payments_ready` must be defined somewhere in the class body. Let me add it near `_remittance_gl_ready`.

Actually, attribute access `self.__class__._bill_payments_ready` at runtime will find the class attribute if defined anywhere in the class body. So I just need to declare it. Let me add it right before `_remittance_gl_ready`.

Now the migration script. Let me read the existing seeder to follow its style.

This uses MySQL-style `ON DUPLICATE KEY UPDATE` / `VALUES()`. But the DB is Postgres now. This seeder may be legacy. I'll write the migration to be engine-aware, or use postgres `ON CONFLICT`. Given the plan says follow this script's style, I'll write a script that works with the DB abstraction and is idempotent. I'll detect `db.is_postgres` and use appropriate upsert. Also seed `form_fee`.

Let me write `migrate_data_utility_loan.py`:
- Seeds DATA_UTILITY_LOAN product (idempotent).
- Ensures bill_payments table + loans.source_vending_ref + constraint via db._ensure_bill_payments_readiness.
- Prints result.

I'll use the db methods where possible: `db._ensure_bill_payments_readiness(cursor)` then upsert product. Actually create_loan_product raises if exists. I'll do a direct upsert.

Let me write it following the migration files style (with up/down, remote guard) but simpler, matching migrate_statutory_loan_products.py (which is a plain script). I'll write a plain idempotent script.

Let me write it.

§3.2 done. Now §3.3 — API routes. Let me find the request model patterns and permission conventions.

Let me read InitializePaymentRequest and SquadDirectCardChargeRequest to follow the model style, then add vending request models. Let me read lines 1160-1200.

Now let me add the Pydantic request models and the vending routes.

I mistakenly omitted the `items` field from VendingBulkRequest. Let me fix that.

Now let me add the routes. I'll insert after `/api/squad/resolve-account` endpoint (ends with line 3135 originally, but line numbers shifted by +~37 from model additions; the resolve endpoint is now around 3169). Let me anchor on the endpoint code text.

The anchor:
```python
@app.get("/api/squad/resolve-account")
def resolve_squad_account(
    bank_code: str = Query(..., description="Bank NIP code"),
    account_number: str = Query(..., description="10-digit NUBAN"),
    user: Dict[str, Any] = Depends(get_current_user)
):
    """Resolves bank account holder name enquiry via GTSquad NIP."""
    try:
        result = SquadService.resolve_account_number(account_number=account_number, bank_code=bank_code)
        return {"status": "success", "data": result}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/squad/initialize")
```

I'll insert the vending block between them.

Now, I need to check that `time`, `json`, `secrets` are imported in wbmf_api.py. `time` is used (line 868). `json`? Let me check. And `secrets`. Let me grep quickly. Actually I'll use `json` and `secrets`; let me verify imports.

Let me grep for "^import json" and "^import secrets".

Let me add a small DB helper to link a batch's rows to the aggregated loan.

Now the vending API routes. Inserting after the Squad resolve-account endpoint.

I'll re-orient by reading the approved plan and checking current state before continuing.

Let me update the todo list and verify the current state of the files. §3.1–3.3 done. Let me verify quickly the key sections exist. Let me check the todo list, then verify §3.1-3.3 completions, then start §3.4.

Let me first confirm the state of the implemented sections. Let me grep for key markers in squad_service.py, wbmf_db.py, wbmf_api.py.

Let me batch: update todos + verify markers.

§3.1–3.3 confirmed implemented. Now starting §3.4 (Web UI). Let me map the SPA patterns in `index.html` and `app.js`.

Let me read the routing logic and one example page + nav item. Let me read app.js lines 1100-1200 (handleRoute), 1933-2000 (navigateTo), and index.html sidebar (2095-2160) and one page container (3223-3350 for page-loans).

Also need to look at page-marketplace since it's a rich page with sub-tabs — the closest analogue for the bills page with tabs.

Let me read these.

Let me continue reading handleRoute to see the post-switch logic and where page-specific loaders are called.

Now I understand the pattern. Let me look at a representative page container to mimic structure. Let me read page-loans (3223-3350) and the marketplace page briefly + the app.js API helper (how it makes authenticated requests), and a couple of representative render functions (e.g., loadMarketplaceLanding or loadLoansPageData).

Given the size of the task, I should delegate the actual implementation to a general_purpose_task subagent — but the guidance says for cross-layer/high-volume changes that are planned out, that's appropriate. However, the risk is the subagent lacks context. The plan is quite detailed. But the summary instruction says I should do the work.

Actually, I think the best approach: I'll implement §3.4 myself since it's central and requires careful pattern-matching. Let me gather the necessary reference patterns first:
1. API helper in app.js (fetch with token).
2. A representative page HTML.
3. A representative render function.
4. How `window.` globals are attached.

Let me grep for the api fetch helper and read page-loans HTML.

Now I need the API fetch helper. Let me grep for fetch usage pattern in app.js to find the standard authed request helper (maybe `apiRequest` or inline `fetch`).

Let me find `authenticatedFetch` and how it's used, plus a standard fetch with auth headers. Let me grep for "authenticatedFetch" definition and token retrieval. Also find the common pattern like `fetch(API_BASE_URL + ..., { headers: { Authorization: ... }})`.

Now let me read the exact API contract I built so the UI matches the response shapes.

Now I understand the full API contract. Let me also check the `get_member_utility_eligibility` return shape and `list_member_bill_payments` shape, and squad_service list methods' return shapes (data structures for bundles/providers/products) so my UI can render correctly.

Let me read wbmf_db.py eligibility + list_member_bill_payments, and squad_service list methods.

Let me read the relevant sections.

I now have the complete API contract. Let me also check `list_member_bill_payments` return shape.

I have enough. Let me now build the web UI.

Plan for §3.4:

**index.html changes:**
1. Sidebar nav item "Bill Payments" after Dues (or after Loans). Route `#/bills`, id `sidebar-link-bills`. Icon 🧾.
2. Page container `<div id="page-bills" class="workspace-page hidden space-y-8">` inserted after `page-loans` (before page-health). Contains:
   - Eligibility banner (`vending-eligibility-banner`) with limit/remaining text.
   - Tabs: Airtime / Data / Electricity / Cable TV / Bulk (`switchVendingTab`).
   - Airtime form: network select, recipient phone, recipient label, amount, Lookup/Confirm flow.
   - Data form: network select, bundle dropdown, recipient phone, label.
   - Electricity form: provider select, meter no, prepaid/postpaid, amount.
   - Cable form: provider select, smartcard, product dropdown.
   - Bulk form: repeatable rows.
   - A result/success card container.
   - History table/list.

Actually, given the summary mentions the plan specifies this, and to keep the page manageable, I'll build a shared "form area" with tab-specific fields, a confirm step, and a success card. Let me design a reasonably complete but not over-engineered UI.

Given the complexity, let me structure it as:
- Top: header + eligibility banner.
- Tabs strip.
- Panels: one per service (Airtime/Data/Electricity/Cable/Bulk) each with its own form + a service-specific result area.
- Bottom: "My Bill Payments History" list.

I'll keep JS functions:
- `renderBillsPage()` → loads eligibility + history + populates static selects (electricity providers, cable products, data bundles on network change).
- `loadVendingEligibility()`
- `switchVendingTab(tab)`
- `vendingOnNetworkChange(scope)` → load data bundles for data tab.
- `vendingLoadElectricityProviders()`, `vendingLoadCableProducts(provider)`
- `vendingLookup(service)` → returns customer name displayed in a confirm area
- `vendingPurchase(service)`
- `vendingAddBulkRow()`, `vendingPurchaseBulk()`
- `loadVendingHistory()`
- Append to `window`.

I need to be careful about IDs and not overcomplicate. Let me write a clean, self-contained implementation.

Let me now check index.html around the page-loans end (line 3342) — insert page-bills after `</div>` of page-loans at line 3342 and before the page-health comment at 3344.

Also need to add the "bills" to route lists in app.js:
- `pages` array (line 1997)
- `updateAppHeaderTitle` map
- `updateSidebarActive` routes array (line 2083)
- `handleRoute` hydrate block (add `else if (route === "bills") { ... }`)
- Route guard lists: line 1949 and 1954 arrays `["dashboard", "dues", "targets", "loans", "health"]` → should bills be included? bills is a member service; admin-only should be redirected to executive. And registration fee pending gate should apply to bills too (probably yes). I'll add "bills" to both lists so execs get redirected and unpaid members get gated. Hmm—but is that desired? The plan says "Add sidebar nav item Bill Payments". Members with pending registration fee gated; admin-only redirected to executive. Consistent with loans. I'll add "bills" to both.

Let me also verify how the sidebar visibility works: `sidebar-member-nav` is shown to members; `sidebar-executive-nav` for execs. Looking at line 2098 `sidebar-member-nav`. So bills link inside member nav.

Now, is `page-bills` shown for admins? handleRoute guard redirects admin_only/executive from dashboard/dues/... to executive. Adding bills to that list keeps them out. Good.

Let me write the HTML block. I'll keep styling consistent with Tailwind + glass-panel.

Let me now craft the index.html insertion. I'll write a comprehensive but focused block.

Let me think about the fields and IDs:

Banner:
```
<div id="vending-eligibility-banner" class="...">
  <div>...Bill Payments...</div>
  <div id="vending-eligibility-body">Loading your spending envelope...</div>
</div>
```

Tabs:
```
<button id="vending-tab-airtime" onclick="switchVendingTab('airtime')">Airtime</button>
... data, electricity, cable, bulk
```

Panels: I'll use a single card that shows/hides sections:
- `#vending-panel-airtime`
- `#vending-panel-data`
- `#vending-panel-electricity`
- `#vending-panel-cable`
- `#vending-panel-bulk`

Airtime panel fields:
- `#vending-airtime-network` (select MTN/AIRTEL/GLO/9MOBILE)
- `#vending-airtime-recipient` (tel)
- `#vending-airtime-label` (text optional)
- `#vending-airtime-amount` (number)
- button → `vendingPurchase('AIRTIME')`
- result box `#vending-airtime-result`

Data panel:
- `#vending-data-network` select (onchange `vendingLoadDataBundles()`)
- `#vending-data-bundle` select
- `#vending-data-recipient`
- `#vending-data-label`
- button → `vendingPurchase('DATA')`
- result `#vending-data-result`

Electricity panel:
- `#vending-elec-provider` select (populated)
- `#vending-elec-meter` 
- `#vending-elec-type` select prepaid/postpaid
- `#vending-elec-amount`
- button Lookup → `vendingLookup('ELECTRICITY')`; shows `#vending-elec-lookup` (customer name + min vend)
- button Confirm Purchase → `vendingPurchase('ELECTRICITY')`
- result `#vending-elec-result`

Cable panel:
- `#vending-cable-provider` select (DSTV/GOTV/STARTIMES) onchange load products
- `#vending-cable-smartcard`
- `#vending-cable-product` select
- button Lookup → `vendingLookup('CABLE')`
- lookup display
- button → `vendingPurchase('CABLE')`
- result

Bulk panel:
- `#vending-bulk-network`
- `#vending-bulk-service` select (AIRTIME/DATA)
- container `#vending-bulk-rows`
- button Add row → `vendingAddBulkRow()`
- button Submit → `vendingPurchaseBulk()`
- result `#vending-bulk-result`

History:
- `#vending-history-list`

For the "Lookup → Confirm → Purchase" shared flow, I'll implement a lightweight approach: lookup populates a confirm area with customer name; a separate confirm button then purchases. This matches the plan.

Now the JS. Let me define:

```js
// ====== BILL PAYMENTS / UTILITIES (VENDING) ======
let vendingEligibility = null;
const VENDING_NETWORKS = ["MTN","AIRTEL","GLO","9MOBILE"];

function vendingNaira(n){ return "₦" + (Number(n||0)).toLocaleString("en-NG",{minimumFractionDigits:2, maximumFractionDigits:2}); }

async function loadVendingEligibility(){
  const bodyEl = document.getElementById("vending-eligibility-body");
  try {
    const res = await authenticatedFetch(API_BASE_URL + "/vending/eligibility");
    const js = await res.json();
    vendingEligibility = js.data || null;
    // render
  } catch(e){ ... }
}
```

I need to be careful: `authenticatedFetch` returns fetch promise, so `.json()`. Good.

The API wraps as `{status:"success", data: {...}}` for eligibility, history. For purchase: `{status:"success", data:{...}, loan:{...}, eligibility:{...}}`. For bulk: `{status:"success", batch_reference, results, batch_total, loan, eligibility}`.

For data-bundles: returns `{status:"success", network, data:[...]}` directly (not wrapped). For electricity-providers: `{status:"success", data:[...]}`. For products: `{status:"success", data:[...]}`.

For lookup: returns `SquadService.lookup_bill_customer(...)` = `{status:"success", data:{customer_name, validation_token, minimum_vend}}` or for airtime/data `{status:"success", data:{...}}`.

OK.

Now `renderBillsPage` will call `loadVendingEligibility()`, populate network selects (static), load elec providers, load cable products for default provider, load history. Data bundles load on network change (default MTN).

Let me write helper `vendingFillNetworks(selectId)`.

Now, for the amount validation against remaining, we rely on the backend; frontend just shows the banner.

Let me write the code now. I'll append to app.js near the end or in a logical place. Let me find a good insertion point — maybe right before the marketplace section or at the end of file. Let me check the end of app.js.

Actually appending at the end is fine and safe. Let me check the last lines of app.js.

Let me also check `list_member_bill_payments` shape for history rendering.

Now I have all the contracts. Let me check the end of app.js to find an append point and confirm the file doesn't have trailing module structure.

Actually, I'll insert the vending JS block right after the marketplace-related functions or near the `authenticatedFetch` region is not ideal. Best to append before the final IIFE / at end. Let me check the last ~40 lines.

app.js has 21397 lines (Measure-Object says 21397, but Read shows line 23379 exists — discrepancy because Measure-Object -Line counts newline-terminated lines; likely file is ~23390+ lines). Let me just read the actual end of the file. The Read at offset 23340 worked and shows content, so file is longer than 23379. Let me read from 23380 to the end.

Actually the discrepancy: `Get-Content | Measure-Object -Line` counts 21397 — that seems off. Maybe Get-Content line counting differs. Let me just read the tail.

Let me find the actual end of app.js. Read from 23500.

Let me find the true end of file. Let me read from 23620 onwards.

I have the full contract. Now implementing §3.4. First the sidebar nav item.

Now the `page-bills` container, inserted before the Financial Health page.

Now the `app.js` wiring — route registration.

Now append the vending JS module to the end of `app.js`.

Let me verify `escapeAttr` exists (used in my new code) and check for syntax sanity.

§3.4 complete and syntax-valid. Now §3.5 — Lite/APK view.

Now let me read lite.js to understand the patterns: `api()`, `showView()`, `state`, the drawer nav handler, the Squad pay flow, formatting helpers.

Let me read lite.js fully (or key parts).

I'll continue with §3.5 (Lite/APK bill view). Let me read the full current state of both Lite files to make precise edits.

Now let me read lite.js fully.

Now let me read the plan's §3.5 section to follow it precisely.

Let me read the plan sections §3.4 to understand the exact UI field names used in the web, so the Lite version matches. Let me read the plan around lines 60-120.

I need to verify the exact response shapes from the API routes before writing the Lite JS. Let me read the vending routes.

Now let me read the request models to get exact field names.

Let me check the SquadService vending method shapes to render dropdowns correctly.

Let me check how the web app populates these dropdowns so the Lite version matches.

Let me read more to see cable products, lookup, purchase, and success card rendering in the web app, so the Lite version is consistent.

Now I have full clarity. Let me now write the Lite HTML section and Lite JS module.

Let me first add CSS for tabs and receipt in lite.html, then add the section, then the drawer nav item, then the JS.

Let me add CSS for tabbar/tab. I'll insert into the `<style>` block before `.hidden{...}` or near the end. Let me add after `.modal-actions .btn{flex:1}` line (157). Actually there's a blank line 158 then `</style>` at 159. Let me insert before `</style>`.

CSS:
```css
  .tabbar{display:flex;gap:6px;overflow-x:auto;padding-bottom:2px;margin-bottom:14px;scrollbar-width:none}
  .tabbar::-webkit-scrollbar{display:none}
  .tab{flex:0 0 auto;padding:8px 13px;border-radius:10px;background:var(--navy-2);border:1px solid var(--line);
    color:var(--muted);font-size:12.5px;font-weight:800;white-space:nowrap}
  .tab.active{background:var(--gold);color:#0B192C;border-color:var(--gold)}
  .receipt{background:#0e1f38;border:1px solid var(--line);border-radius:14px;padding:14px;margin-top:12px;font-size:13px;line-height:1.6}
  .receipt.ok{border-color:#17502f}
  .receipt .ttl{font-weight:900;font-size:14px;margin-bottom:6px}
  .receipt .kv{display:flex;justify-content:space-between;gap:10px;font-size:12.5px;margin-top:4px}
  .receipt .kv span:last-child{font-weight:800}
  .brow{display:flex;align-items:flex-end;gap:8px;background:var(--navy-2);border:1px solid var(--line);border-radius:12px;padding:10px;margin-bottom:8px}
  .brow > div{flex:1;min-width:0}
  .brow .rm{flex:0 0 auto;width:38px;height:38px;border-radius:10px;background:none;border:1px solid #5c2a2a;color:var(--danger);font-size:15px;font-weight:900}
  #lite-bills-elig-limit{font-size:22px}
```

Now the section markup. I'll place it after the notifications section (line 495) and before the Drawer comment (497).

Let me write the section.

```html
<!-- ══════════════ BILL PAYMENTS (UTILITIES) ══════════════ -->
<section class="view" data-view="bills">
  <div class="topbar">
    <button class="icon-btn" data-back="dashboard" type="button" aria-label="Back">&#8249;</button>
    <div class="who">Bill Payments</div>
  </div>

  <div class="card" style="margin-bottom:14px">
    <div class="row">
      <div class="kpi">SPEND LIMIT THIS CYCLE</div>
      <span class="pill" id="lite-bills-elig-pill">&mdash;</span>
    </div>
    <div class="val" id="lite-bills-elig-limit">&hellip;</div>
    <div class="muted" id="lite-bills-elig-body" style="font-size:11.5px;margin-top:6px;line-height:1.55">
      5% of your savings, capped at &#8358;50,000. Repay next cycle.
    </div>
  </div>

  <div class="tabbar" id="lite-bills-tabs">
    <button class="tab active" data-btab="airtime" type="button">Airtime</button>
    <button class="tab" data-btab="data" type="button">Data</button>
    <button class="tab" data-btab="electricity" type="button">Electricity</button>
    <button class="tab" data-btab="cable" type="button">Cable</button>
    <button class="tab" data-btab="bulk" type="button">Bulk</button>
  </div>

  <!-- Airtime -->
  <div class="vpanel stack" data-bpanel="airtime">
    <div class="card stack">
      <div>
        <label for="lite-airtime-network">Network</label>
        <select id="lite-airtime-network"></select>
      </div>
      <div>
        <label for="lite-airtime-recipient">Recipient phone</label>
        <input id="lite-airtime-recipient" type="text" inputmode="numeric" placeholder="e.g. 08031234567">
      </div>
      <div>
        <label for="lite-airtime-label">Recipient label (optional)</label>
        <input id="lite-airtime-label" type="text" placeholder="e.g. Myself, Mum">
      </div>
      <div>
        <label for="lite-airtime-amount">Amount (&#8358;)</label>
        <input id="lite-airtime-amount" type="number" inputmode="decimal" min="50" placeholder="e.g. 1000">
      </div>
      <div class="err" id="lite-airtime-err"></div>
      <button class="btn teal" id="lite-airtime-buy" type="button">Buy airtime</button>
      <div id="lite-airtime-result"></div>
    </div>
  </div>

  <!-- Data -->
  <div class="vpanel stack hidden" data-bpanel="data">
    <div class="card stack">
      <div>
        <label for="lite-data-network">Network</label>
        <select id="lite-data-network"></select>
      </div>
      <div>
        <label for="lite-data-bundle">Bundle</label>
        <select id="lite-data-bundle"><option value="">Select a bundle&hellip;</option></select>
      </div>
      <div>
        <label for="lite-data-recipient">Recipient phone</label>
        <input id="lite-data-recipient" type="text" inputmode="numeric" placeholder="e.g. 08031234567">
      </div>
      <div>
        <label for="lite-data-label">Recipient label (optional)</label>
        <input id="lite-data-label" type="text" placeholder="e.g. Myself, Mum">
      </div>
      <div class="err" id="lite-data-err"></div>
      <button class="btn teal" id="lite-data-buy" type="button">Buy data</button>
      <div id="lite-data-result"></div>
    </div>
  </div>

  <!-- Electricity -->
  <div class="vpanel stack hidden" data-bpanel="electricity">
    <div class="card stack">
      <div>
        <label for="lite-elec-provider">Disco (provider)</label>
        <select id="lite-elec-provider"><option value="">Select a disco&hellip;</option></select>
      </div>
      <div>
        <label for="lite-elec-meter">Meter / account number</label>
        <input id="lite-elec-meter" type="text" inputmode="numeric" placeholder="e.g. 04123456789">
      </div>
      <div>
        <label for="lite-elec-type">Meter type</label>
        <select id="lite-elec-type">
          <option value="prepaid">Prepaid</option>
          <option value="postpaid">Postpaid</option>
        </select>
      </div>
      <div>
        <label for="lite-elec-amount">Amount (&#8358;)</label>
        <input id="lite-elec-amount" type="number" inputmode="decimal" min="500" placeholder="e.g. 5000">
      </div>
      <div class="err" id="lite-elec-err"></div>
      <button class="btn ghost" id="lite-elec-verify" type="button">Verify meter</button>
      <div class="hint" id="lite-elec-lookup"></div>
      <button class="btn teal" id="lite-elec-buy" type="button">Buy electricity</button>
      <div id="lite-elec-result"></div>
    </div>
  </div>

  <!-- Cable -->
  <div class="vpanel stack hidden" data-bpanel="cable">
    <div class="card stack">
      <div>
        <label for="lite-cable-provider">Provider</label>
        <select id="lite-cable-provider">
          <option value="DSTV">DStv</option>
          <option value="GOTV">GOtv</option>
          <option value="STARTIMES">Startimes</option>
        </select>
      </div>
      <div>
        <label for="lite-cable-smartcard">Smartcard / IUC number</label>
        <input id="lite-cable-smartcard" type="text" inputmode="numeric" placeholder="e.g. 7032100439">
      </div>
      <div>
        <label for="lite-cable-product">Bouquet</label>
        <select id="lite-cable-product"><option value="">Select a bouquet&hellip;</option></select>
      </div>
      <div class="err" id="lite-cable-err"></div>
      <button class="btn ghost" id="lite-cable-verify" type="button">Verify smartcard</button>
      <div class="hint" id="lite-cable-lookup"></div>
      <button class="btn teal" id="lite-cable-buy" type="button">Buy cable TV</button>
      <div id="lite-cable-result"></div>
    </div>
  </div>

  <!-- Bulk -->
  <div class="vpanel stack hidden" data-bpanel="bulk">
    <div class="card stack">
      <div>
        <label for="lite-bulk-service">Service</label>
        <select id="lite-bulk-service">
          <option value="AIRTIME">Airtime</option>
          <option value="DATA">Data</option>
        </select>
      </div>
      <div>
        <label for="lite-bulk-network">Network</label>
        <select id="lite-bulk-network"></select>
      </div>
      <div class="hidden" id="lite-bulk-bundle-wrap">
        <label for="lite-bulk-bundle">Bundle (all recipients)</label>
        <select id="lite-bulk-bundle"><option value="">Select a bundle&hellip;</option></select>
      </div>
      <div>
        <label>Recipients</label>
        <div id="lite-bulk-rows"></div>
        <button class="btn sm ghost" id="lite-bulk-add" type="button" style="margin-top:4px">+ Add recipient</button>
      </div>
      <div class="err" id="lite-bulk-err"></div>
      <button class="btn teal" id="lite-bulk-buy" type="button">Submit batch</button>
      <div id="lite-bulk-result"></div>
    </div>
  </div>

  <div class="sect-title" style="margin:18px 0 8px">RECENT BILL PAYMENTS</div>
  <div id="lite-bills-history" class="stack"></div>
</section>
```

Now the drawer nav entry. Insert after "Financial Health" nav item (line 509) or before settings. Let me put it after "Make Payment" order... Actually logically right after Dashboard or after Make Payment. Let me add after "Make Payment" so it's near the top:
```html
    <button class="navitem" data-nav="bills" type="button"><span class="ic">&#129534;</span> Bill Payments <span class="ext-arrow hidden" id="drawer-bills-new">NEW</span></button>
```
Hmm the ext-arrow has an arrow char styling. I'll use a simple `<span class="pill" style="margin-left:auto;font-size:9px">NEW</span>`. Actually `.pill` has display:inline-block. Let me use that.

Let me place it after the "Make Payment" navitem (line 506).

Now the JS. I'll add the Bill Payments module before the WIRING section or after it. Let me insert a new section before `// ══ WIRING ══` (line 1266), and add wiring in `wire()`.

Let me write the JS module.

```js
  // ══════════════════════ BILL PAYMENTS (UTILITIES) ══════════════════════
  var LITE_NETWORKS = ["MTN", "AIRTEL", "GLO", "9MOBILE"];
  var liteVendingElig = null;

  function liteVendingNaira

---

**User**

if a member buy 100 naira airtime and his 5% is 2000 naira, would the member be allowed to buy till it reach 5% capacity or he must pay back the 100 naira before getting another airtime?

i would prefer the member buy up to the 5% limit before cut off

**Assistant**

The user's preference matches what I need to verify. Let me check the actual eligibility implementation to confirm whether spending is cumulative (up to the 5% cap) or blocks on each new purchase.

Let me read more to see the rest of the eligibility function.

Good question — and the answer is that the **current implementation already behaves the way you prefer**: cumulative up to the 5% cap, with **no forced repayment** before the next purchase.

Here is the exact logic in [wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L8385-L8443) + [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3349-L3359):

- `limit = min(5% × member_savings, ₦50,000)`
- `spent = SUM(amount) of all SUCCESS utility purchases this cycle`
- `remaining = limit − spent`
- A purchase is allowed as long as `amount ≤ remaining` — nothing else is gated.

Your example (5% = ₦2,000):

| Step | Purchase | Cumulative spent | Remaining | Allowed? |
|---|---|---|---|---|
| 1 | ₦100 airtime | ₦100 | ₦1,900 | ✅ |
| 2 | ₦1,900 airtime (immediately) | ₦2,000 | ₦0 | ✅ |
| 3 | any further ₦ | — | ₦0 | ❌ cut-off |

So the member buys repeatedly until cumulative spend hits ₦2,000 — **no need to repay the ₦100 first**. Each purchase books its own immediately-ACTIVE **Data/Utility Loan** due next cycle (a Bulk batch books one aggregated loan), and those loans are repaid through the normal payment cycle independently of further buying.

One design detail I want to confirm, because it defines where the cap "resets":

You chose outstanding-balance based — so the cap should be a live revolving line measured against unpaid utility-loan debt (resets as the member repays), not a monthly bucket. Let me verify the loan columns so I update the eligibility query correctly.

Now I understand the loans table columns: `loan_category`, `outstanding_balance`, `status`, `member_id`, `source_vending_ref`.

Now I need to change `get_member_utility_eligibility` so that the cap is measured against **outstanding utility-loan balances** instead of monthly spend.

So `spent` → `outstanding` = SUM(outstanding_balance) of loans WHERE member_id = ? AND loan_category = 'UTILITY_VENDING' AND status IN ('ACTIVE', 'DISBURSED', ...) (i.e., not fully paid). 

What statuses exist? ACTIVE. Possibly PAID / SETTLED / CLOSED once repaid. Let me use `status <> 'REPAID'`... Hmm, I don't know the exact terminal status names for this codebase. Let me search for how outstanding balance / loan status is used elsewhere.

Better: sum `outstanding_balance` where `loan_category = 'UTILITY_VENDING'` and `outstanding_balance > 0`. That naturally excludes repaid loans regardless of status naming. That's robust.

So:
```sql
SELECT COALESCE(SUM(outstanding_balance), 0) AS outstanding
FROM loans
WHERE member_id = %s AND loan_category = 'UTILITY_VENDING' AND outstanding_balance > 0;
```

Then `spent_this_cycle` semantics change. I should keep the response field names but rename meaning. The UI reads `spent_this_cycle` and labels it "Used This Cycle". Since we're switching to outstanding, I should rename the displayed concept to "Outstanding" / "Unpaid Utility Debt". 

I'll keep `spent_this_cycle` for backward-compat but add `outstanding_utility_debt` and update the UI label. Actually simpler: rename the field to `outstanding` and update both UIs. But the web UI (already implemented) reads `d.spent_this_cycle`. And the Lite UI I haven't written yet. Let me keep both: provide `outstanding_utility_debt` and also keep `spent_this_cycle` set to the same value (for compat) — no, that's confusing. Better: update the field to `outstanding` and update the web UI label accordingly. Since the web UI was just written by me in this session, I can update it freely.

Hmm, but minimizing churn: the plan/§3.4 said "Used This Cycle". Changing to outstanding is a semantic change the user requested. Let me:

1. In `get_member_utility_eligibility`, change the query to sum outstanding utility debt. Rename the returned field from `spent_this_cycle` to `outstanding_utility_debt`, and compute `remaining = limit - outstanding` (floor 0). Keep `spent_this_cycle` too? To avoid breaking anything else, let me grep for `spent_this_cycle` usage.

Let me grep for `spent_this_cycle` and `outstanding_utility` across the repo.

Also need to consider: the cap is now "cumulative unpaid utility debt ≤ 5% of savings". The `limit` still = min(5% × savings, ₦50,000). Good.

But wait: there's a subtlety. Under the outstanding model, once the member repays (through the normal payment cycle, which applies repayment to the loan's outstanding_balance), their headroom frees up. Good — revolving line.

Now, there's also the question: does the member's savings balance change as they buy? No; buying creates a loan, not a savings deduction. Savings stays the same, so limit stays stable. Good.

Now let me also think: should I remove the monthly cycle concept entirely? The user chose outstanding-based. So yes, drop the month filter. The `cycle_start` and monthly filter go away.

Let me grep for references to `spent_this_cycle`.

The grep is too broad. Let me narrow to just `spent_this_cycle` across py/js files.

The user's choice changes the model: the cap should be a live revolving line measured against **unpaid** utility-loan balances (frees up as they repay), not a monthly bucket. Let me update the eligibility computation, the API messages, and the UI label.

Now the query + return block.

Now update the API error messages that reference "this cycle".

Now update the web UI banner to reflect the revolving-line model.

The label "Limit This Cycle" still says "This Cycle". Let me change it to "Utility Credit Limit" to match the revolving model.

Let me keep the plan doc consistent with the decided revolving-line model.

Now line 89 in the plan. Let me update the eligibility banner wording.

Let me verify the edited files parse cleanly.

Confirmed and applied. Your preference is now the actual behavior — with the exact semantics you picked (outstanding-balance based).

**What changed**

1. [wbmf_db.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_db.py#L8385-L8450) — `get_member_utility_eligibility` now measures the cap against **unpaid** utility debt:
   - `limit = min(5% × savings, ₦50,000)`
   - `outstanding = SUM(outstanding_balance)` of the member's `UTILITY_VENDING` loans with balance > 0
   - `remaining = max(0, limit − outstanding)` → returned as `outstanding_utility_debt` (replaced `spent_this_cycle`; the old monthly-reset query is gone)
2. [wbmf_api.py](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/wbmf_api.py#L3354-L3360) — single + bulk over-limit errors reworded to "available headroom … repay your outstanding Data/Utility Loan to free up more".
3. [app.js](file:///c:/Users/Qadebowale/Desktop/The%20Official%20Corporators/WEALTHBRIDGE_WEB_APP/app.js#L23810-L23815) — banner relabeled: **Utility Credit Limit · Remaining Headroom · Outstanding (Unpaid) · Your Savings**.
4. Plan doc §3.3/§3.4 updated to match.

**Your example, under the new model** (5% = ₦2,000):

| Step | Purchase | Outstanding | Headroom | Allowed? |
|---|---|---|---|---|
| 1 | ₦100 airtime | ₦100 | ₦1,900 | ✅ |
| 2 | ₦1,900 airtime (immediately) | ₦2,000 | ₦0 | ✅ |
| 3 | any further ₦ | — | ₦0 | ❌ cut-off |
| 4 | member repays ₦500 | ₦1,500 | ₦500 | ✅ headroom restored |

So the member buys freely **up to the 5% ceiling** — no forced repayment before the next purchase — and the line is revolving: as they repay each Data/Utility Loan, headroom grows back. Cut-off only happens when cumulative **unpaid** utility debt reaches the limit.

`python -m py_compile` and `node --check app.js` both pass.

Remaining from the approved plan: §3.5 Lite/APK bill view, §3.6 bank dropdown + account-lookup upgrade, §3.9 executive utility monitoring desk, §3.8 documentation. Want me to continue with §3.5 (Lite/APK) now?

---

**User**

continue

**Assistant**

Now implementing §3.5 (Lite/APK). First the CSS for tabs/panels in `lite.html`.

Now the drawer nav entry. Let me read the drawer block.

Now add the drawer nav item after "Make Payment" (line 516).

Now the bills view section. Let me locate the end of the payment section.

Insert the bills section after line 394 (`</section>` of payment) and before line 396 (SETTINGS comment).

Let me write the section.

Now the Lite JS. Let me read the `api()` helper and the nav wiring in `wire()`.

Now let me read the `wire()` function nav handlers around 1267-1360 and the end of file to know where to add the module and how to attach.

Let me read lines 1255-1385.

Let me re-read the vending routes to confirm exact param names and accepted values.

Let me continue reading to see how the success response is built (return shape) and the bulk route, plus the purchase finalization.

Good. Confirmed:
- `/api/vending/products?service=cabletv&provider=DSTV` — service param is `cabletv`.
- lookup: service values AIRTIME/DATA/ELECTRICITY/CABLE (need to confirm CABLE is in `_VENDING_SERVICES`). `_vending_execute_line` maps service CABLE → svc_path "cabletv". So `_VENDING_SERVICES` likely includes "CABLE". Let me verify quickly. Let me read the `_VENDING_SERVICES` definition (~3180).

Also response shapes:
- purchase success: `{status:"success", data:{...squad data, reference, service, recipient, customer_name, amount}, loan:{...}, eligibility:{...}}`. Note `loan` from `create_active_utility_loan` returns `{status:"success", id, loan_reference, principal_amount, total_amount_payable, due_date, mutated}`. Good — my success card uses `loan.loan_reference`, `loan.due_date`.
- purchase pending: `{status:"pending", reference, message}`.
- purchase idempotent: `{status:"success", idempotent:true, reference, message}`.
- bulk: `{status:"success", batch_reference, results:[{reference, recipient, amount, status, message}], batch_total, loan, eligibility}`.
- eligibility: `{status:"success", data:{...}}`.
- history: `{status:"success", data:[rows]}`.
- data-bundles: returns `SquadService.list_data_bundles(network)` directly — which is `{status, data:[...]}` presumably. Let me confirm the shape: earlier summary said list_data_bundles returns `{status, data}`. My code reads `res.data`. Good.
- electricity-providers: `SquadService.list_electricity_providers()` → `{status, data}`.
- products: `list_bill_products(service, provider)` → `{status, data}`.
- lookup: returns Squad's lookup result directly `{status, data:{customer_name, validation_token, minimum_vend}}`.

Good. Now let me confirm `_VENDING_SERVICES` includes CABLE, and check the electricity provider field name from the service (the fallback uses `provider` and `name`). Let me read squad_service list_electricity_providers and list_bill_products and lookup_bill_customer quickly to confirm field names. Let me read squad_service.py 700-970.

Actually I read that region before but results cleared. Let me read the specific methods.

Let me find `_VENDING_SERVICES` definition.

Good, CABLE is supported. Now let me confirm the field names returned by `list_electricity_providers`, `list_data_bundles`, and `list_bill_products`, so dropdowns populate correctly. Let me read squad_service.py in the vending suite region.

Confirmed field names:
- data bundles: `bundle_code`, `name`, `amount`.
- electricity providers: `name`, `provider`, `code`. I'll use `provider` (the disco code, e.g. IKEDC) as the value — matching what `_vending_execute_line` sends as `provider`. Wait: in `_vending_execute_line`, it sends `line.get("provider")` to look_body as `provider` and vend_body as `provider`. And `list_bill_products` uses `provider` for lookup. But Squad's actual API likely expects the disco code like "ikeja-electric" (the `code` field) — the fallback provides both `provider` (IKEDC) and `code` (ikeja-electric). Hmm.

Which one does the web app send? I need to check the web app's electricity provider population. Let me check app.js `vendingLoadElectricityProviders`. Let me grep.

Actually, this matters for consistency between web and lite. Let me check.

The web app uses `p.provider || p.code || p.name`. My Lite code matches exactly. Good.

Also confirm the cable provider population in web app. Let me grep `vendingLoadCableProducts`.

Now insert the Bill Payments module into `lite.js` before the wiring section.

Now wire the `data-nav="bills"` branch and the controls.

Now add control wiring after the `[data-ext]` block. Let me find the current line numbers for the data-ext block. It was around 1349 originally, now shifted. Let me insert right after the `document.querySelectorAll("[data-ext]")...` block and before the document click handler.

Let me read that region to get exact text.

Update the cable button label since it now verifies the smartcard.

Now verify JS syntax of lite.js with node --check.

Also verify lite.html is well-formed (no tool for that, but I can eyeball). Let me run node --check lite.js.

Let me verify the CSS classes I used exist in `lite.html`.

Let me confirm the history row field names returned to the client.

History returns `service`, `customer_identifier`, `recipient_label`, `amount`, `status`, `created_at`, `loan_id`. My lite rendering matches.

Now — the loan_id may be None for PENDING/FAILED lines (only set on SUCCESS). Fine; I guard with `r.loan_id ?`.

§3.5 is complete. Let me do a final visual check of the lite.html section structure to ensure no unclosed tags. The section was inserted and appears balanced. The `.hidden` class exists (used for `lite-bulk-bundle-wrap`). Let me confirm `.hidden` is defined.

§3.5 (Lite/APK) is complete and syntax-checked. Continuing to §3.6. Let me read the plan's §3.6 to implement it precisely.

Let me read §3.6 specifically. Let me search the plan for "3.6".

§3.5 done. Now §3.6 — this touches several shared helpers. Let me read the current implementations.

Now I understand the helpers. Changes for §3.6:

### Change 1: `loadVerifyMeBanks` — seed from `/api/squad/banks` first, `/verifyme/banks` fallback.

What's the shape of `/api/squad/banks`? Let me check. The plan says seed `cachedBanks` from `/api/squad/banks` first. Need to confirm route exists and its response shape (probably `{status:"success", data:[{name, code}]}`). Let me grep.

### Change 2: `verifyAccountName` — resolve via `/api/squad/resolve-account` first, fallback `/api/verifyme/account`.

Need `/api/squad/resolve-account` route params. From summary: it's after the vending block? Actually summary said "Vending block after `/api/squad/resolve-account`". So the route exists. Let me check its params + response.

### Change 3: index.html admin-add / admin-edit add bank-code hidden, bank-list dropdown, verify-status.

### Change 4: coop-add BANK_FORM_MAP entry + index.html modal additions + readonly account name.

Let me gather all these details. Let me grep for `/api/squad/banks`, `/api/squad/resolve-account`, and read the coop bank modal + handleCoopBankAccountSubmit.

Let me do parallel reads/greps.

Now I need the shape of `SquadService.get_banks()` and `resolve_account_number()`.

Let me read those in squad_service.py.

I'll continue with §3.6 (Bank dropdown + account lookup). Let me first re-examine the current implementations.

Now let me read the plan §3.6 and find the relevant markup in index.html.

Let me read the plan §3.6 section in full.

Now let me examine the index.html markup for the exec bank forms and the coop bank modal.

Let me read the profile bank form (the reference pattern) and the exec add/edit + coop bank modals.

Interesting — the profile-bank-name markup (line 934) is a plain input too! It doesn't have the `profile-bank-code` hidden input, `profile-bank-list` dropdown, or `profile-account-verify-status`. Wait, but BANK_FORM_MAP references them. Let me search for `profile-bank-list`, `profile-bank-code`, `profile-account-verify-status` in index.html.

No matches found at all! So even the profile bank form lacks the bank-list dropdown, bank-code hidden input, and verify-status elements. This means the BANK_FORM_MAP registry exists in JS but the markup doesn't have any of these helper elements anywhere.

Wait — let me double-check. Maybe the markup is generated dynamically. Let me search more broadly for "bank-list" or "verify-status" or "selectBank" or "filterBankList" in index.html.

So `selectBank`, `filterBankList`, `verifyAccountName`, `bank-list`, `verify-status` do NOT appear in index.html at all. That means the profile bank form does not currently have the dropdown/verify elements either. So the BANK_FORM_MAP registry exists but no markup uses it!

Wait, but the profile form is referred to as "already registered". Let me double check by searching for "profile-bank" occurrences.

Actually the search for `-bank-code` returned nothing, and `selectBank|filterBankList|...` returned nothing relevant. Let me search for the exact string "BankList" or "renderBankList" or "ShowBankList" in index.html, and also check for the account verify element maybe using different naming.

Actually, my grep pattern `profile-bank-list|profile-bank-code|profile-account-verify-status|...|bank-list|account-verify-status|-bank-code` returned "No matches found". So none of these exist in index.html currently.

Hmm, so the current profile form in index.html is a plain input. So maybe the banking dropdown feature was never wired into the markup. The BANK_FORM_MAP was defined but no markup ever used it. That's a big gap.

Wait — but the summary says "Because all three existing entries (profile, admin-add, admin-edit) share these helpers, they all upgrade at once." implying the helpers exist. But the markup doesn't have the elements. Let me verify by searching for "profile-bank-account-num" and reading around it. Already seen at 938: plain input, no dropdown div, no verify status.

Hmm. So actually there is no dropdown markup for the profile form either. This is important. Let me reconsider.

Maybe the bank dropdown is inside a different file? Or perhaps app.js also injects markup dynamically. Let me search app.js for where it might inject the bank list elements (e.g., createElement for bank-list or innerHTML injection).

Let me search app.js for "bank-list" and "verify-status" and "listEl" etc. Actually I already saw renderBankList uses `document.getElementById(ids.list)`. If the element doesn't exist, it returns early. So the feature is dormant.

Let me check git history? That's heavy. Let me just search the whole repo for "profile-bank-list".

Actually, let me reconsider — maybe there's another html file (e.g., a KYC partial). Let me grep across the repo.

The bank-form helper elements aren't in index.html at all. Let me check how the profile form is wired and whether markup is injected.

Let me look at lines 3000-3120 and 10034-10060 to see how these are used (probably `setupBankLookup` or similar) and whether the markup is created dynamically. Let me read 10020-10060.

Let me look at lines 3000-3120 to see the wiring. Those `loadVerifyMeBanks()` calls — likely in a function like `setupBankDropdown` or `initBankForms` that attaches event listeners and possibly injects markup.

Let me read 3000-3120.

Now let me read the exec add/edit bank markup and the coop bank modal.

Now the coop bank modal. Let me read 11141-11185.

Let me check the coop bank submit handler and the Squad bank/resolve API routes.

Now let me check the API routes `/api/squad/banks` and `/api/squad/resolve-account` and `/api/verifyme/banks` and `/api/verifyme/account` in wbmf_api.py to know response shapes.

From the summary: `get_squad_banks` (3144) returns `{status:"success", count, data}`; `resolve_squad_account` (3154) returns `{status:"success", data: result}`. And squad_service `resolve_account_number` returns `{status:"success", account_number, account_name, bank_code, ...}`. So `data.data.account_name`.

For banks: `data.data` = list of `{name, code, type?}`? Let me verify the shape. `get_squad_banks` returns `{status, count, data}` where data is from `squad.get_banks()`. Let me read squad_service.get_banks to know the item shape (name, code).

Now let me check `SquadService.get_banks()` to know the item shape and `resolve_account_number` return keys.

Now I understand the shapes. `get_banks()` items have `{name, code, slug}` (no `type`; the renderBankList handles `b.type === "microfinance"` gracefully — undefined so no MFB label). The verifyMe banks likely have `type`. That's fine.

`resolve_account_number` returns `{status, account_number, account_name, bank_code, source}` — but for the sandbox fallback it returns `account_name` too. Good. So `data.data.account_name`.

Now `/api/verifyme/banks` and `/api/verifyme/account` — let me check their response shapes to make the fallback work. Let me read wbmf_api.py around 3064-3110.

Let me verify how app.js is loaded and where `cachedBanks`/`banksLoaded` are declared.

app.js is a classic script (`<script src="app.js?v=...">`), so top-level `function` declarations are global (on window). Good — inline `onfocus="showBankList('profile')"` will work.

Now let me find where `cachedBanks` and `banksLoaded` are declared.

I have all the context needed. Now implementing §3.6. First, update `loadVerifyMeBanks` to source from Squad first.

Now add the `coop-add` entry to `BANK_FORM_MAP`.

Now update `verifyAccountName` to resolve via Squad first with VerifyMe fallback.

Now the index.html markup. First the member profile (KYC) bank section.

Now the admin-add bank section.

Now the admin-edit bank section.

Now the coop bank account modal.

Add auto-verify on bank selection in `selectBank`.

Now verify syntax and check for duplicate IDs.

node --check exit 0. Good.

Now let me verify there are no duplicate IDs introduced. Let me grep for the new IDs count in index.html.

New IDs: profile-bank-code, profile-bank-list, profile-account-verify-status, admin-add-bank-code, admin-add-bank-list, admin-add-account-verify-status, admin-edit-bank-code, admin-edit-bank-list, admin-edit-account-verify-status, coop-bank-code, coop-bank-list, coop-account-verify-status.

Let me grep count.

Hmm the count output is confusing: "12" then "Found 0 total occurrence". Actually the `count` mode returns counts per file. It says "12" (12 matches in index.html) — wait, no file listed. Let me re-run with content mode to confirm each id appears exactly once.

Actually the output format is odd. Let me just do a content grep to list them.

§3.6 is implemented. Let me check the plan's progress markers to keep them consistent.

§3.6 done. Now continuing to §3.9 (Executive utility monitoring desk). Let me study the existing executive desk structure.

So the executive page has:
- Sidebar rail buttons (line 2182+): `sidebar-exec-desk-members`, `-treasury`, `-credit`, `-accounting`, `-reports`, `-governance`.
- Tab strip buttons (line 4621+): `tab-btn-exec-members`, `-treasury`, `-credit`, `-accounting`, `-governance`.
- Desk sections: `desk-members` (4661), `desk-loans` (5451) — note `desk-loans` is a hidden section within... which desk? It's placed after `desk-members`? Let me check. Actually `desk-loans` at 5451. The tabs are members/treasury/credit/accounting/governance but there's a `desk-loans`. Hmm.

Wait, the §3.9 plan says "added to the existing tab strip exactly like the Loans desk (desk-loans)". But `desk-loans` isn't in the tab strip above. Let me look more carefully. Maybe `desk-loans` is a subtab under credit, and there's a separate sub-tab mechanism (`EXECUTIVE_DESKS[].subtabs`).

Let me read the switchExecutiveDesk function and the desk sections structure. Let me look at index.html around 4621-4680 and find how desk sections/subtabs are laid out.

Let me also read the switchExecutiveDesk function in app.js.

Let me search app.js for switchExecutiveDesk.

Now I need to understand `switchExecutiveTab(subKey)`. This is the internal desk switcher that maps subKeys to desk sections. The §3.9 says "A new tab in the Executive console (#/executive), added to the existing tab strip exactly like the Loans desk (desk-loans); new section id desk-utilities".

But desk-loans isn't in the parent tabs; it's a subtab under credit. So "exactly like the Loans desk" means: add a new subtab under an appropriate desk (probably `treasury` — "Treasury & Banking" — since Squad merchant wallet + utility monitoring is a treasury/payments function), with section id `desk-utilities`.

Hmm, actually which desk? Utility bill payments monitoring + Squad wallet balance is a Treasury/payments concern. The `treasury` desk subtabs are: fin (Finance Desk), polaris (Payments Desk), reconciliation (Bank Reconciliation). Adding `utilities` to treasury makes sense. Alternatively `credit` since utility loans. The plan says "Executive utility monitoring desk". Given Squad merchant balance is treasury, I'll put it under `treasury`.

Let me look at `switchExecutiveTab` to understand the section-toggling and how subtab keys map to section ids.

Let me search for switchExecutiveTab.

Now I understand the mechanism:
- `switchExecutiveTab(tabKey)` toggles `desk-{tabKey}` sections and `tab-btn-{tabKey}` buttons, then loads data via a big if/else chain.
- Tab keys list defined at line 2270.

So to add §3.9:
1. Add `"utilities"` to the `tabs` array at line 2270.
2. Add `else if (tabKey === "utilities") { loadAdminVendingDesk(); loadAdminVendingSummary(); refreshSquadBalance(); }`.
3. Add a `<div id="desk-utilities" class="hidden space-y-6">...</div>` section in index.html (near other desk sections, e.g. after desk-loans or in treasury area).
4. Add the subtab entry to EXECUTIVE_DESKS (treasury) so a subpill appears.
5. Optionally add a sidebar rail button. The plan says "added to the existing tab strip exactly like the Loans desk (desk-loans)". The Loans desk has no parent tab button (it's a subtab under credit). So no parent tab-btn needed. But there IS a sidebar rail entry? Let me check: rail buttons include reports (accounting/reports). Loans doesn't have a rail entry.

So the minimal approach: add `utilities` subtab under `treasury`, section `desk-utilities`, and wire `switchExecutiveTab`.

Now, the plan's §3.9 mentions exact IDs: `desk-utilities`, `admin-vending-tbody`, `admin-vending-summary`. And functions `loadAdminVendingDesk()`, `loadAdminVendingSummary()`, `refreshSquadBalance()`.

Let me look at the `desk-loans` section markup to mirror the structure/classes. Let me read index.html 5451-... to see desk-loans structure, and also the `exec-subpills-container` region around 4658.

Let me read index.html 4600-4680.

Now let me look at the `desk-loans` section structure (5451) to mirror the styling, and find where desk sections end so I can place `desk-utilities`. Let me also find the `desk-accounting`/`desk-reconciliation` to see a "desk" that has a summary strip and table — to mirror.

Let me read around 5440-5560 for desk-loans.

Let me check the exec vending API routes that were implemented.

Now let me check the DB methods `list_all_bill_payments` and `get_vending_summary` return shapes. Let me read wbmf_db.py around them.

From the summary: `list_all_bill_payments` (8624) and `get_vending_summary`. Let me read them to know the JSON shape for rendering.

Good. Shapes:
- transactions: `{status, total, page, per_page, data:[{id, reference, batch_reference, member_id, member_code, member_name, service, provider, customer_identifier, recipient_label, customer_name, amount, status, squad_reference, merchant_reference, loan_id, loan_reference, created_at}]}`
- summary: `{status, period_count, period_total, by_service:[{service, cnt, total}], loan_count, outstanding_exposure}`

Now Squad balance route returns `{status:"success", data: res}` where res = `SquadService.get_merchant_balance()`. Let me check its shape.

From summary: `/merchant/balance` returns kobo. Let me check `get_merchant_balance`.

Balance shape: `{status, balance_kobo, balance_naira, currency, source}` nested under `data`.

Now I have everything to build §3.9.

Let me plan the edits:

**index.html:**
1. Add `<div id="desk-utilities" class="hidden space-y-6">...</div>` after the exec-subpills-container close (line 4659).
2. Add a subtab to EXECUTIVE_DESKS in app.js (treasury): `{ key: "utilities", label: "🏦 Bill Payments" }`. Wait, `switchExecutiveTab` is called with the subtab key, and it looks for `desk-${key}` and `tab-btn-${key}`. So subtab key `utilities` → `desk-utilities`. Good.

**app.js:**
1. Add `"utilities"` to the tabs array (line 2270).
2. Add `else if (tabKey === "utilities") { loadAdminVendingDesk(); loadAdminVendingSummary(); refreshSquadBalance(); }`.
3. Add `{ key: "utilities", label: "🏦 Bill Payments" }` to treasury subtabs in EXECUTIVE_DESKS.
4. Add functions: `loadAdminVendingDesk()`, `loadAdminVendingSummary()`, `refreshSquadBalance()` + helpers `renderAdminVendingTable`, filtering, pagination, window-attach.

Let me think about how much functionality to build. The plan requires: balance card + refresh + low-balance warning; transactions table with filters (service, status, member search, date range) + pagination; summary strip; row action to linked loan/member dossier.

Given the app style (many desks use server-side rendering with client filters), I'll implement:
- `refreshSquadBalance()` → GET `/admin/squad/balance`, render naira + kobo, low-balance warning if < threshold (say ₦50,000).
- `loadAdminVendingSummary()` → GET `/admin/vending/summary`, render period total, count, outstanding exposure, by-service breakdown into `admin-vending-summary`.
- `loadAdminVendingDesk(page)` → GET `/admin/vending/transactions` with filters from the input elements; render rows into `admin-vending-tbody`; render pagination controls into `admin-vending-pagination`.

Let me keep filters: service select, status select, member search, date_from, date_to. I'll include them.

Row action: click to open member dossier. There's likely a function `openMemberDossier(...)` or `viewMemberProfile`. Let me check. Also loans desk row action. Hmm, to keep it safe, I'll make the loan ref a link that navigates to the credit/loans desk or shows a toast. Actually simplest: render loan_reference as text; member name as a button calling an existing member dossier function if available, else nothing.

Let me search for a member dossier opener.

Let me grep app.js for "Dossier|openMember|viewMember|memberProfile".

Actually, to avoid over-engineering and unknown dependencies, I'll render member name as plain text plus member_code. And loan_reference as text. The plan says "Row action: click through to the linked loans row / member dossier." I'll implement a member click that calls a function if it exists. Let me check what exists.

Let me grep.

Now let me verify `getAuthHeaders` exists and check `escapeHTML`/`vendingNaira` naming to avoid clashes.

Good. All exist. `vendingNaira` at 23781 (the member module). I'll use `_vendingNaira` for exec to avoid duplicate function declarations (a duplicate `function vendingNaira` would just override; but to be safe use a distinct name).

Actually, I could just reuse `vendingNaira` since it's already defined and does the same thing. That avoids a new helper. Let me reuse `vendingNaira`. But it's defined at line 23781, which is AFTER my insertion point (~2330). Function declarations are hoisted within the same script, so calling `vendingNaira` from a function that runs later is fine (both are top-level function declarations in the same script → hoisted). So reusing is fine.

Hmm, but is `vendingNaira` defined inside an IIFE? The summary says "The `vending*` module (appended end-of-file, ~23736+) is complete and `window`-attached." Let me check whether `vendingNaira` is top-level or inside an IIFE. Let me read around 23736-23800.

`vendingNaira` and `vendingStatusBadge` are top-level function declarations (hoisted). I can reuse them. `vendingStatusBadge` produces a similar badge. I'll reuse both to avoid duplication.

Let me reuse:
- `vendingNaira(n)` for currency.
- `vendingStatusBadge(status)` for the status badge.

That reduces new code. 

Now let me insert the desk markup into index.html and the JS into app.js.

Let me also double check `getAuthHeaders` returns header object.

Line 136: function getAuthHeaders(). Let me quickly read it.

Now adding §3.9. First the tab wiring in app.js.

Now add the `utilities` subtab to the treasury desk in `EXECUTIVE_DESKS`.

Now add the `desk-utilities` section markup in index.html.

I referenced `debounceExecVendingSearch()`. Let me check the existing debounce pattern and add it.

Good. I'll add a matching `debounceExecVendingSearch`. Add it near the vending desk functions (right after `renderAdminVendingTable` / before `window.renderAdminVendingTable`). Actually add it after the `_adminVendingPage`/`_adminVendingPerPage` declarations.

Let me edit: add after `var _adminVendingPerPage = 50;`.

Now run node --check app.js again.

Also, I should double check there are no id/path conflicts and that `desk-utilities` and its children (squad-wallet-balance etc.) are unique.

Let me run node --check.

Error: {"code":4008,"message":"Your requests have exceeded the quota."}

---

