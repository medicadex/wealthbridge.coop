"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CO-CARE MARKETPLACE — FOUNDATION API ROUTER (marketplace_api.py)
-----------------------------------------------------------------------------
Stage 1 (Marketplace Foundation) backend surface.

This router is mounted into the existing FastAPI application (wbmf_api.py) so
the Marketplace reuses the cooperative's existing member authentication,
RBAC permissions, database engine and financial ledger — it is NOT an
isolated application.

Build the router with build_marketplace_router(db, get_current_user) AFTER the
authentication dependency and the WealthbridgeDB instance exist in wbmf_api.py.

Statutory Jurisdiction: Lagos State Cooperative Societies Law (Cap C15)
Official Secretariat Contact: wealthbridge.coopsociety@gmail.com
=============================================================================
"""

import datetime
import json
import logging
import secrets
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from email_service import dispatch_notification_email
from pydantic import BaseModel, Field

# SureGift external-voucher adapter (Stage 7). Optional import so the marketplace
# router still builds if the adapter module is unavailable in a given runtime.
try:
    from suregift_service import SureGiftService
except Exception:  # pragma: no cover - defensive optional import
    SureGiftService = None

logger = logging.getLogger("wealthbridge_marketplace")

# Branding preserved per owner decision: the feature keeps the existing
# "CO-CARE Marketplace" name used across the platform (permission, loan product,
# bye-law text).
MARKETPLACE_BRAND = "CO-CARE Marketplace"


def _is_firestore(db) -> bool:
    return hasattr(db, "fs")


def _safe_rows(db, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
    """
    Execute a read query defensively.

    During Stage 1 the legacy marketplace_* tables may be empty or may not yet
    carry every column the full Marketplace will use, so catalogue reads must
    degrade gracefully to an empty list rather than break the landing page.
    """
    if _is_firestore(db):
        return []
    conn = None
    cur = None
    try:
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(query, params)
        rows = cur.fetchall() or []
        return [dict(r) for r in rows]
    except Exception as e:  # pragma: no cover - defensive read
        logger.warning(f"[MARKETPLACE] catalogue read skipped: {e}")
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return []
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _one(db, query: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    """Return the first row of a read query, or None."""
    rows = _safe_rows(db, query, params)
    return rows[0] if rows else None


def _mp_post_gl_firestore(
    db,
    source_reference: str,
    narration: str,
    lines: List[Dict[str, Any]],
    seller_id: Any = None,
    seller_credit_ngn: float = 0.0,
    tx_ref: Optional[str] = None,
    officer_id: Any = None,
) -> Dict[str, Any]:
    """Firestore equivalent of Marketplace GL posting + seller savings settlement."""
    existing = [
        j for j in db.fs.query_eq("journal_entries", "source_reference", source_reference, limit=5)
        if str(j.get("status") or "").upper() == "POSTED"
    ]
    if existing:
        return {"status": "ALREADY_POSTED", "journal_entry_id": existing[0].get("id")}

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    today_str = now_iso[:10]
    norm_lines: List[Dict[str, Any]] = []
    dr_kobo = 0
    cr_kobo = 0
    for ln in lines:
        amt_f = round(float(ln.get("amount") or 0.0), 2)
        amt_k = int(round(amt_f * 100))
        etype = str(ln.get("line_type") or ln.get("entry_type") or "DEBIT").upper()
        if etype == "DEBIT":
            dr_kobo += amt_k
        else:
            cr_kobo += amt_k
        norm_lines.append({
            "account_code": str(ln["account_code"]),
            "entry_type": etype,
            "line_type": etype,
            "amount_kobo": amt_k,
            "amount": amt_f,
            "memo": ln.get("memo") or narration,
        })

    je_id = db.fs.next_seq("journal_entries")
    je_ref = f"JE-MP-{today_str.replace('-', '')}-{je_id:05d}"
    db.fs.set_doc("journal_entries", str(je_id), {
        "id": je_id,
        "entry_ref": je_ref,
        "entry_date": today_str,
        "source_module": "MARKETPLACE_SETTLEMENT",
        "source_reference": source_reference,
        "description": narration,
        "narration": narration,
        "status": "POSTED",
        "total_debit_kobo": dr_kobo,
        "total_credit_kobo": cr_kobo,
        "lines": norm_lines,
        "created_by": officer_id,
        "approved_by": officer_id,
        "created_at": now_iso,
    })

    if seller_id is not None and float(seller_credit_ngn or 0.0) > 0:
        sid = str(seller_id)
        cred_kobo = int(round(float(seller_credit_ngn) * 100))
        sav = db.fs.get_doc("savings_accounts", sid) or {"member_id": int(seller_id) if str(seller_id).isdigit() else seller_id, "total_balance_kobo": 0, "encumbered_balance_kobo": 0}
        new_kobo = int(sav.get("total_balance_kobo") or int(round(float(sav.get("total_balance") or 0) * 100))) + cred_kobo
        sav["total_balance_kobo"] = new_kobo
        sav["total_balance"] = round(new_kobo / 100.0, 2)
        sav["updated_at"] = now_iso
        db.fs.set_doc("savings_accounts", sid, sav)

        tid = db.fs.next_seq("transactions")
        db.fs.set_doc("transactions", str(tid), {
            "id": tid,
            "transaction_ref": tx_ref or f"TXN-MPS-{tid:05d}",
            "member_id": int(seller_id) if str(seller_id).isdigit() else seller_id,
            "transaction_type": "CREDIT",
            "ledger_category": "MARKETPLACE_SETTLEMENT",
            "amount_kobo": cred_kobo,
            "amount": round(cred_kobo / 100.0, 2),
            "payment_method": "INTERNAL_SET_OFF",
            "channel_reference": source_reference,
            "narration": narration[:255],
            "status": "VERIFIED",
            "transaction_date": today_str,
            "created_at": now_iso,
        })
    return {"status": "POSTED", "journal_entry_id": je_id, "entry_ref": je_ref}


def _mp_reverse_gl_firestore(
    db,
    source_reference: str,
    narration: str,
    seller_id: Any = None,
    seller_debit_ngn: float = 0.0,
    tx_ref: Optional[str] = None,
    officer_id: Any = None,
) -> Dict[str, Any]:
    """Firestore equivalent of Marketplace GL reversal + seller savings debit."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    today_str = now_iso[:10]
    originals = [
        j for j in db.fs.query_eq("journal_entries", "source_reference", source_reference, limit=5)
        if str(j.get("status") or "").upper() == "POSTED"
    ]
    rev_id = None
    for orig in originals:
        rev_lines = []
        for ln in (orig.get("lines") or []):
            cur_type = str(ln.get("entry_type") or ln.get("line_type") or "DEBIT").upper()
            opp = "CREDIT" if cur_type == "DEBIT" else "DEBIT"
            rev_lines.append({**ln, "entry_type": opp, "line_type": opp})
        rev_id = db.fs.next_seq("journal_entries")
        db.fs.set_doc("journal_entries", str(rev_id), {
            "id": rev_id,
            "entry_ref": f"JE-MP-REV-{rev_id:05d}",
            "entry_date": today_str,
            "source_module": "MARKETPLACE_SETTLEMENT",
            "source_reference": f"REV-{source_reference}",
            "description": narration,
            "narration": narration,
            "status": "POSTED",
            "total_debit_kobo": int(orig.get("total_credit_kobo") or 0),
            "total_credit_kobo": int(orig.get("total_debit_kobo") or 0),
            "lines": rev_lines,
            "created_by": officer_id,
            "approved_by": officer_id,
            "created_at": now_iso,
        })
        db.fs.set_doc("journal_entries", str(orig["id"]), {**orig, "status": "REVERSED", "updated_at": now_iso})

    if seller_id is not None and float(seller_debit_ngn or 0.0) > 0:
        sid = str(seller_id)
        deb_kobo = int(round(float(seller_debit_ngn) * 100))
        sav = db.fs.get_doc("savings_accounts", sid) or {"member_id": int(seller_id) if str(seller_id).isdigit() else seller_id, "total_balance_kobo": 0, "encumbered_balance_kobo": 0}
        new_kobo = max(0, int(sav.get("total_balance_kobo") or int(round(float(sav.get("total_balance") or 0) * 100))) - deb_kobo)
        sav["total_balance_kobo"] = new_kobo
        sav["total_balance"] = round(new_kobo / 100.0, 2)
        sav["updated_at"] = now_iso
        db.fs.set_doc("savings_accounts", sid, sav)

        tid = db.fs.next_seq("transactions")
        db.fs.set_doc("transactions", str(tid), {
            "id": tid,
            "transaction_ref": tx_ref or f"TXN-MPS-REV-{tid:05d}",
            "member_id": int(seller_id) if str(seller_id).isdigit() else seller_id,
            "transaction_type": "DEBIT",
            "ledger_category": "MARKETPLACE_SETTLEMENT",
            "amount_kobo": deb_kobo,
            "amount": round(deb_kobo / 100.0, 2),
            "payment_method": "INTERNAL_SET_OFF",
            "channel_reference": source_reference,
            "narration": narration[:255],
            "status": "VERIFIED",
            "transaction_date": today_str,
            "created_at": now_iso,
        })
    return {"status": "REVERSED", "journal_entry_id": rev_id}


def _write(db, query: str, params: tuple = ()) -> Optional[int]:
    """
    Execute a write statement and return the inserted row id (when available).

    The platform's Postgres connection wrapper auto-commits and populates
    `lastrowid` for INSERTs, so this mirrors the existing DB write pattern.
    """
    if _is_firestore(db):
        return None
    conn = None
    cur = None
    try:
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(query, params)
        row_id = cur.lastrowid
        conn.commit()
        return row_id
    finally:
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# Store status vocabulary (APPROVED == the spec's "Active" state).
STORE_STATUSES = ("PENDING_APPROVAL", "APPROVED", "SUSPENDED", "CLOSED", "REJECTED")

# Listing lifecycle vocabulary (mirrors the Stage 3 `listing_status` CHECK).
LISTING_STATUSES = ("DRAFT", "PENDING_APPROVAL", "PUBLISHED", "UNPUBLISHED", "ARCHIVED")
LISTING_STATUS_LABELS = {
    "DRAFT": "Draft",
    "PENDING_APPROVAL": "Pending Approval",
    "PUBLISHED": "Published",
    "UNPUBLISHED": "Unpublished",
    "ARCHIVED": "Archived",
}

# Administrative roles permitted to approve/suspend/reactivate stores.
MARKETPLACE_ADMIN_ROLES = ("SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY")


def _is_marketplace_admin(user: Dict[str, Any]) -> bool:
    """
    Server-side check for marketplace store administration.

    Granted to platform administrators, executives, and the designated
    governance roles — consistent with the existing RBAC model. A future
    dedicated `manage_marketplace` permission is honoured if ever granted.
    """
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


class StoreUpsertRequest(BaseModel):
    business_trading_name: str = Field(..., min_length=3, max_length=150)
    category: str = Field(..., min_length=2, max_length=100)
    store_description: Optional[str] = Field(None, max_length=2000)
    store_location: Optional[str] = Field(None, max_length=200)
    logo_url: Optional[str] = Field(None, max_length=500)
    contact_phone: Optional[str] = Field(None, max_length=30)
    contact_email: Optional[str] = Field(None, max_length=150)


class StoreDecisionRequest(BaseModel):
    note: Optional[str] = Field(None, max_length=500)


class ProductUpsertRequest(BaseModel):
    """A store owner's product/service listing (spec §6)."""

    product_title: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = Field(None, max_length=5000)
    category_id: Optional[int] = None
    subcategory: Optional[str] = Field(None, max_length=100)
    listing_type: Optional[str] = Field(None, max_length=40)
    unit_of_measure: Optional[str] = Field(None, max_length=50)
    condition: Optional[str] = Field(None, max_length=30)
    price: float = Field(..., ge=0)
    stock_quantity: int = Field(0, ge=0)
    image_urls: Optional[List[str]] = None
    delivery_info: Optional[str] = Field(None, max_length=2000)
    estimated_delivery_days: Optional[int] = Field(None, ge=0, le=3650)
    variations: Optional[List[Dict[str, Any]]] = None
    is_financing_eligible: bool = True


# Product/service listing lifecycle (spec §6). Drafts never reach the catalogue.
LISTING_STATUSES = ("DRAFT", "PENDING_APPROVAL", "PUBLISHED", "UNPUBLISHED", "ARCHIVED")

# ---------------------------------------------------------------------------
# Stage 4 — Internal purchase workflow (spec §9–§12)
# ---------------------------------------------------------------------------
# The three purchase options defined by the specification.
ORDER_PAYMENT_OPTIONS = ("PAY_UPFRONT", "DEPOSIT_PLUS_FINANCING", "FULL_FINANCING")
PAYMENT_OPTION_LABELS = {
    "PAY_UPFRONT": "Pay Upfront",
    "DEPOSIT_PLUS_FINANCING": "Deposit + Cooperative Balance",
    "FULL_FINANCING": "Full Cooperative Financing",
}
# Order lifecycle (mirrors the spec §12 purchase buckets).
ORDER_STATUSES = (
    "AWAITING_PAYMENT", "FINANCING_PENDING", "APPROVED", "PROCESSING",
    "AWAITING_DELIVERY", "DELIVERED", "COMPLETED", "CANCELLED", "DISPUTED",
)

# ---------------------------------------------------------------------------
# Stage 6 — Seller fulfilment, buyer confirmation, disputes & settlement (§13–§15)
# ---------------------------------------------------------------------------
# Delivery/fulfilment lifecycle (mirrors marketplace_deliveries.status).
DELIVERY_STATUSES = ("PREPARING", "SHIPPED", "DELIVERED", "CONFIRMED", "CANCELLED")
SELLER_SETTABLE_DELIVERY_STATUSES = ("PREPARING", "SHIPPED", "DELIVERED")
# Settlement lifecycle (spec §15).
SETTLEMENT_STATUSES = (
    "AWAITING_BUYER_CONFIRMATION", "PENDING_SETTLEMENT", "SETTLEMENT_PROCESSING",
    "SETTLED", "SETTLEMENT_FAILED", "DISPUTED", "REVERSED",
)
# Dispute lifecycle (§15).
DISPUTE_STATUSES = ("OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED", "CANCELLED")
DISPUTE_REASON_CATEGORIES = ("NOT_RECEIVED", "INCOMPLETE_DELIVERY", "DEFECTIVE", "WRONG_ITEM", "OTHER")
DISPUTE_REASON_LABELS = {
    "NOT_RECEIVED": "Goods / service not received",
    "INCOMPLETE_DELIVERY": "Incomplete delivery",
    "DEFECTIVE": "Defective goods / unsatisfactory service",
    "WRONG_ITEM": "Wrong item delivered",
    "OTHER": "Other",
}
SETTLEMENT_STATUS_LABELS = {
    "AWAITING_BUYER_CONFIRMATION": "Awaiting Buyer Confirmation",
    "PENDING_SETTLEMENT": "Pending Settlement",
    "SETTLEMENT_PROCESSING": "Settlement Processing",
    "SETTLED": "Settled",
    "SETTLEMENT_FAILED": "Settlement Failed",
    "DISPUTED": "Disputed",
    "REVERSED": "Reversed",
}
# General Ledger accounts used by the settlement engine (created by the Stage 6
# migration; see migrations/migrate_marketplace_fulfilment_settlement.py).
MARKETPLACE_CLEARING_GL = "1050"       # ASSET — funds held for seller settlement
MARKETPLACE_COMMISSION_GL = "4090"     # INCOME — cooperative sales commission
SELLER_LEDGER_GL = "2010"              # LIABILITY — seller member ledger (savings)

# ---------------------------------------------------------------------------
# Stage 7 — External Market / SureGift vouchers (spec §17–§21)
# ---------------------------------------------------------------------------
# External purchase request lifecycle (mirrors marketplace_external_requests.status
# and the spec §20 status vocabulary).
EXTERNAL_REQUEST_STATUSES = (
    "REQUEST_SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "AWAITING_PAYMENT",
    "PROCESSING_WITH_SUREGIFT", "VOUCHER_GENERATED", "VOUCHER_DELIVERED",
    "FAILED", "CANCELLED", "REFUNDED",
)
EXTERNAL_REQUEST_STATUS_LABELS = {
    "REQUEST_SUBMITTED": "Request Submitted",
    "UNDER_REVIEW": "Under Review",
    "APPROVED": "Approved",
    "REJECTED": "Rejected",
    "AWAITING_PAYMENT": "Awaiting Payment",
    "PROCESSING_WITH_SUREGIFT": "Processing with SureGift",
    "VOUCHER_GENERATED": "Voucher Generated",
    "VOUCHER_DELIVERED": "Voucher Delivered",
    "FAILED": "Failed",
    "CANCELLED": "Cancelled",
    "REFUNDED": "Refunded",
}
# Requests a member may still cancel, and the terminal states.
EXTERNAL_CANCELLABLE_STATUSES = ("REQUEST_SUBMITTED", "UNDER_REVIEW", "APPROVED", "AWAITING_PAYMENT")
EXTERNAL_TERMINAL_STATUSES = ("REJECTED", "FAILED", "VOUCHER_DELIVERED", "CANCELLED", "REFUNDED")
EXTERNAL_PAYMENT_STATUSES = ("PENDING", "PAID", "FAILED", "REFUNDED")
# Voucher lifecycle (mirrors marketplace_external_vouchers.status).
EXTERNAL_VOUCHER_STATUSES = ("PENDING", "PROCESSING", "GENERATED", "DELIVERED", "FAILED", "CANCELLED", "REFUNDED")


class OrderCreateRequest(BaseModel):
    """A member's marketplace purchase (spec §9–§12)."""

    product_id: int
    quantity: int = Field(1, ge=1, le=100000)
    payment_option: str = Field(..., max_length=30)
    payment_method: Optional[str] = Field(None, max_length=40)
    deposit_amount: Optional[float] = Field(None, ge=0)
    deposit_reference: Optional[str] = Field(None, max_length=60)
    delivery_address: Optional[str] = Field(None, max_length=500)
    buyer_note: Optional[str] = Field(None, max_length=1000)
    variation: Optional[str] = Field(None, max_length=200)
    tenure_months: Optional[int] = Field(None, ge=1, le=120)


class OrderCancelRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class MarketplaceSettingsUpdateRequest(BaseModel):
    """Marketplace-admin settings update payload (spec §16, §27)."""

    settings: Dict[str, Any] = Field(default_factory=dict)


class SellerDecisionRequest(BaseModel):
    """A seller's accept/reject/availability decision on an order (spec §13)."""

    reason: Optional[str] = Field(None, max_length=500)


class DeliveryUpdateRequest(BaseModel):
    """A seller's fulfilment/delivery update with optional evidence (spec §13/§14)."""

    status: Optional[str] = Field(None, max_length=30)
    carrier: Optional[str] = Field(None, max_length=120)
    tracking_number: Optional[str] = Field(None, max_length=120)
    delivery_address: Optional[str] = Field(None, max_length=500)
    delivery_note: Optional[str] = Field(None, max_length=1000)
    evidence_urls: Optional[List[str]] = None


class BuyerConfirmRequest(BaseModel):
    """A buyer's confirmation of receipt (spec §14)."""

    comments: Optional[str] = Field(None, max_length=1000)
    evidence_urls: Optional[List[str]] = None


class DisputeCreateRequest(BaseModel):
    """A buyer's or seller's dispute over an order (spec §15)."""

    reason_category: str = Field("OTHER", max_length=40)
    description: Optional[str] = Field(None, max_length=2000)
    evidence_urls: Optional[List[str]] = None


class DisputeResolveRequest(BaseModel):
    """An administrator's investigation outcome for a dispute (spec §16)."""

    status: str = Field(..., max_length=30)
    resolution_note: Optional[str] = Field(None, max_length=1000)


class SettlementActionRequest(BaseModel):
    """An administrator's note when settling, failing or reversing a settlement."""

    admin_note: Optional[str] = Field(None, max_length=1000)


class ExternalRequestCreateRequest(BaseModel):
    """A member's External Market voucher request (spec §18)."""

    requested_amount: float = Field(..., gt=0)
    currency: Optional[str] = Field("NGN", max_length=8)
    preferred_product: Optional[str] = Field(None, max_length=200)
    preferred_merchant: Optional[str] = Field(None, max_length=200)
    product_description: str = Field(..., min_length=3, max_length=5000)
    quantity: int = Field(1, ge=1, le=100000)
    purpose: Optional[str] = Field(None, max_length=2000)
    additional_info: Optional[str] = Field(None, max_length=2000)


class ExternalDecisionRequest(BaseModel):
    """An administrator's approval/rejection of an external request (spec §20)."""

    approved_amount: Optional[float] = Field(None, ge=0)
    note: Optional[str] = Field(None, max_length=1000)


class ExternalActionRequest(BaseModel):
    """An administrator's note for a payment/generation/reconciliation action."""

    note: Optional[str] = Field(None, max_length=1000)


class ExternalCancelRequest(BaseModel):
    """A member's cancellation of an external request."""

    reason: Optional[str] = Field(None, max_length=500)


class CategoryUpsertRequest(BaseModel):
    """Create/update a store or product category (spec §16 — category management)."""

    name: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    listing_type: Optional[str] = Field(None, max_length=40)
    parent_id: Optional[int] = Field(None, ge=1)
    sort_order: Optional[int] = Field(0, ge=0, le=100000)
    is_active: Optional[bool] = True


class ListingModerationRequest(BaseModel):
    """An administrator's note when approving/rejecting/removing a listing (spec §16)."""

    note: Optional[str] = Field(None, max_length=1000)


def _money(value: Any) -> Decimal:
    """Coerce a value to a 2-dp Decimal for NUMERIC(15,2) monetary columns."""
    try:
        return Decimal(str(value if value is not None else 0)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    except Exception:
        return Decimal("0.00")


def _gen_reference(prefix: str) -> str:
    """Human-readable, collision-resistant marketplace reference."""
    stamp = datetime.datetime.now().strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{secrets.token_hex(3).upper()}"


def _json_param(value: Any) -> str:
    """Serialise a Python value for a Postgres JSONB column parameter."""
    return json.dumps(value if value is not None else [])


# ============================================================================
# STAGE 5 — LOAN PLATFORM INTEGRATION (spec §11) + MARKETPLACE ADMIN SETTINGS
# ----------------------------------------------------------------------------
# Marketplace purchase financing REUSES the cooperative's existing loan
# platform. Nothing here builds a parallel approval engine: a financing request
# creates a linked row in `loans` (loan_category = 'MARKETPLACE_PURCHASE') that
# the authorized officers review through the EXISTING loan approval interface.
#
# The economics — store opening fee, sales commission, the profit repaid by
# buyers, voucher commission and the financing mode — are governed by
# marketplace-admin settings rather than being hard-coded, so the existing
# General Purchase Loan product is effectively "linked to marketplace".
# ============================================================================

# Financing lifecycle vocabulary (mirrors the loan platform, spec §11).
FINANCING_STATUSES = (
    "SUBMITTED", "UNDER_REVIEW", "PENDING_INFO", "APPROVED",
    "REJECTED", "CANCELLED", "DISBURSED", "COMPLETED",
)

# Marketplace-admin selectable financing modes (spec §16/§27 + owner decision).
FINANCING_MODES = (
    "LINKED_TO_MARKETPLACE",   # default: enter the existing loan platform
    "ORDINARY_LOAN_2X",        # route to the Ordinary Loan (*2 of savings) product
    "DEBIT_SAVINGS",           # recover from the member's savings
    "APPROVED_SALES_LIMIT",    # recover against the member's approved sales limit
)
FINANCING_MODE_LABELS = {
    "LINKED_TO_MARKETPLACE": "Linked to Marketplace (General Purchase Loan)",
    "ORDINARY_LOAN_2X": "Convert to Ordinary Loan (*2 of savings)",
    "DEBIT_SAVINGS": "Debit from Savings",
    "APPROVED_SALES_LIMIT": "Approved Sales Limit",
}

# Non-restrictive defaults (spec §9): the cooperative adopts real figures later.
DEFAULT_MARKETPLACE_SETTINGS: Dict[str, Any] = {
    "store_opening_fee": Decimal("0.00"),
    "sales_commission_percent": Decimal("0.00"),
    "buyer_financing_profit_percent": Decimal("0.00"),
    "voucher_commission_percent": Decimal("0.00"),
    "financing_mode": "LINKED_TO_MARKETPLACE",
    "financing_qualification_enabled": False,
    "default_financing_tenure_months": 6,
    "buyer_confirmation_window_days": 7,
    "listing_approval_required": False,
    "purchase_eligibility_enabled": False,
}

# Editable settings catalogue: key -> validation/display metadata.
MARKETPLACE_SETTING_SPECS: Dict[str, Dict[str, Any]] = {
    "store_opening_fee": {
        "data_type": "DECIMAL", "category": "CHARGES", "label": "Store Opening Fee",
        "description": "Fee charged to a member to open a store.", "min": 0.0, "max": 100000000.0,
    },
    "sales_commission_percent": {
        "data_type": "DECIMAL", "category": "CHARGES", "label": "Sales Commission (%)",
        "description": "Cooperative commission (%) deducted from each sale at settlement.",
        "min": 0.0, "max": 100.0,
    },
    "buyer_financing_profit_percent": {
        "data_type": "DECIMAL", "category": "CHARGES", "label": "Buyer Financing Profit (%)",
        "description": "Profit (%) added to the buyer's cooperative financing repayment.",
        "min": 0.0, "max": 200.0,
    },
    "voucher_commission_percent": {
        "data_type": "DECIMAL", "category": "CHARGES", "label": "Voucher Commission (%)",
        "description": "Commission (%) on External Market voucher generation.",
        "min": 0.0, "max": 100.0,
    },
    "financing_mode": {
        "data_type": "TEXT", "category": "FINANCING", "label": "Financing Mode",
        "description": "How cooperative purchase financing is funded.",
        "options": list(FINANCING_MODES),
    },
    "financing_qualification_enabled": {
        "data_type": "BOOLEAN", "category": "FINANCING", "label": "Enforce Financing Qualification",
        "description": "When true, enforces the configured purchase qualification rules.",
    },
    "default_financing_tenure_months": {
        "data_type": "INTEGER", "category": "FINANCING", "label": "Default Financing Tenure (months)",
        "description": "Default repayment tenure for marketplace purchase financing.",
        "min": 1, "max": 60,
    },
    "buyer_confirmation_window_days": {
        "data_type": "INTEGER", "category": "FULFILMENT", "label": "Buyer Confirmation Window (days)",
        "description": "Days a buyer has to confirm delivery before auto-escalation.",
        "min": 1, "max": 90,
    },
    "listing_approval_required": {
        "data_type": "BOOLEAN", "category": "LISTINGS", "label": "Require Listing Approval",
        "description": "When true, a published listing is routed to admin review (PENDING_APPROVAL) before it appears in the catalogue.",
    },
    "purchase_eligibility_enabled": {
        "data_type": "BOOLEAN", "category": "ELIGIBILITY", "label": "Enforce Purchase Eligibility",
        "description": "When true, enforces the cooperative's purchase eligibility rules. Remains non-restrictive until the cooperative defines the rules.",
    },
}

# Friendly labels for the loan platform's approval stages.
LOAN_STAGE_LABELS = {
    "GUARANTOR_CONSENT": "Guarantor Consent",
    "CREDIT_COMMITTEE": "Credit Committee",
    "FINANCIAL_SECRETARY": "Financial Secretary",
    "TREASURER": "Treasurer",
    "APPROVED": "Fully Approved",
}


def _coerce_setting_value(raw_value: Any, data_type: str) -> Any:
    """Coerce a stored setting into its declared Python type (or None)."""
    dt = (data_type or "TEXT").upper()
    if raw_value is None:
        return None
    try:
        if dt == "DECIMAL":
            return _money(raw_value)
        if dt == "INTEGER":
            return int(raw_value)
        if dt == "BOOLEAN":
            if isinstance(raw_value, bool):
                return raw_value
            return str(raw_value).strip().lower() in ("1", "true", "yes", "on")
        return str(raw_value)
    except Exception:
        return None


def get_marketplace_settings(db) -> Dict[str, Any]:
    """
    All marketplace-admin settings, falling back to the non-restrictive
    defaults when a key has not been persisted yet.
    """
    settings = dict(DEFAULT_MARKETPLACE_SETTINGS)
    rows = _safe_rows(db, "SELECT setting_key, setting_value, data_type FROM marketplace_settings")
    for r in rows:
        key = r.get("setting_key")
        if key in DEFAULT_MARKETPLACE_SETTINGS:
            coerced = _coerce_setting_value(r.get("setting_value"), r.get("data_type"))
            if coerced is not None:
                settings[key] = coerced
    return settings


# Which existing loan product each financing mode routes to (spec §11).
_FINANCING_MODE_PRODUCT_CODE = {
    "LINKED_TO_MARKETPLACE": "GENERAL_PURCHASE_LOAN",
    "ORDINARY_LOAN_2X": "ORDINARY_LOAN",
    "DEBIT_SAVINGS": "GENERAL_PURCHASE_LOAN",
    "APPROVED_SALES_LIMIT": "GENERAL_PURCHASE_LOAN",
}


def _resolve_loan_product(db, product_code: str) -> Optional[Dict[str, Any]]:
    """Resolve an existing loan product by code, then the statutory id 4, then any."""
    return (
        _one(db, "SELECT * FROM loan_products WHERE product_code = %s LIMIT 1", (product_code,))
        or _one(db, "SELECT * FROM loan_products WHERE id = 4 LIMIT 1")
        or _one(db, "SELECT * FROM loan_products ORDER BY id LIMIT 1")
    )


def _map_loan_state_to_financing(loan_row: Dict[str, Any]) -> Optional[str]:
    """Map an existing loan platform state onto the marketplace financing vocabulary."""
    status = (loan_row.get("status") or "").strip().upper()
    if status == "DECLINED":
        return "REJECTED"
    if status in ("ACTIVE", "DISBURSED"):
        return "DISBURSED"
    if status == "COMPLETED":
        return "COMPLETED"
    if status == "APPROVED":
        return "APPROVED"
    if status in ("PENDING", "UNDER_APPEAL"):
        return "UNDER_REVIEW"
    return None


# Financing status -> the purchase bucket the order should reflect (spec §12).
# REJECTED is intentionally absent: a rejected purchase stays open so the buyer
# can cancel or retry rather than being auto-cancelled.
_ORDER_STATUS_BY_FINANCING = {
    "UNDER_REVIEW": "FINANCING_PENDING",
    "PENDING_INFO": "FINANCING_PENDING",
    "APPROVED": "APPROVED",
    "DISBURSED": "PROCESSING",
    "COMPLETED": "PROCESSING",
}


def _append_order_status_history(db, order_id, old_status, new_status, actor_id, actor_role, note=None):
    """Append a system-generated entry to a purchase's timeline."""
    _write(
        db,
        """
        INSERT INTO marketplace_order_status_history
            (order_id, old_status, new_status, changed_by, changed_by_role, note)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (order_id, old_status, new_status, str(actor_id), actor_role, note),
    )


def create_linked_marketplace_loan(
    db,
    order_id: int,
    financing_id: Optional[int],
    member_id: int,
    financing_amount: Any,
    member_deposit: Any = 0,
    total_purchase_value: Any = None,
    purchase_reference: str = None,
    product_summary: str = None,
    store_summary: str = None,
    purchase_quantity: Optional[int] = None,
    tenure_months: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Originate a linked purchase-financing application in the EXISTING loan
    platform (spec §11). The loan is tagged 'MARKETPLACE_PURCHASE' and carries
    the originating order/financing ids so it is fully traceable, then enters
    the SAME approval hierarchy as every other loan — no parallel engine.

    The financing mode and the buyer financing profit come from the
    marketplace-admin settings, so the General Purchase Loan is effectively
    "linked to marketplace".
    """
    settings = get_marketplace_settings(db)
    mode = str(settings.get("financing_mode") or "LINKED_TO_MARKETPLACE").upper()
    if mode not in FINANCING_MODES:
        mode = "LINKED_TO_MARKETPLACE"

    product_code = _FINANCING_MODE_PRODUCT_CODE.get(mode, "GENERAL_PURCHASE_LOAN")
    product = _resolve_loan_product(db, product_code)
    if not product:
        raise ValueError("No loan product is available to originate marketplace financing.")

    principal = _money(financing_amount)
    if principal <= 0:
        raise ValueError("The cooperative financing amount must be greater than zero.")

    # Marketplace-admin-controlled profit + product form_fee (if configured).
    profit_pct = Decimal(str(settings.get("buyer_financing_profit_percent") or 0))
    profit_fee = _money(principal * profit_pct / Decimal("100"))
    raw_form = product.get("form_fee")
    form_fee = _money(raw_form) if raw_form is not None else Decimal("0.00")
    admin_fee = _money(form_fee + profit_fee)
    total_payable = _money(principal + admin_fee)

    raw_tenure = tenure_months if (tenure_months is not None and int(tenure_months) > 0) else (settings.get("default_financing_tenure_months") or 6)
    tenure = int(raw_tenure)
    min_t = int(product.get("min_tenure_months") or 1)
    max_t = int(product.get("max_tenure_months") or 12)
    tenure = max(min_t, min(max_t, tenure))
    monthly_inst = _money(principal / Decimal(tenure)) if tenure else principal

    # Qualification is NON-RESTRICTIVE by default (spec §9). Only when the
    # marketplace admin enables it is the product ceiling enforced.
    if settings.get("financing_qualification_enabled"):
        ceiling = _money(product.get("max_principal_ceiling") or 0)
        if ceiling > 0 and principal > ceiling:
            raise ValueError(
                f"Requested financing (NGN {principal:,.2f}) exceeds the "
                f"{product.get('product_name')} limit of NGN {ceiling:,.2f}."
            )

    ref = f"L-WMC-{datetime.datetime.now().year}-{secrets.token_hex(4).upper()}"
    narration = (
        f"{MARKETPLACE_BRAND} purchase financing [{mode}] for order "
        f"{purchase_reference or order_id}"
        + (f" — {product_summary}" if product_summary else "")
        + (f" @ {store_summary}" if store_summary else "")
        + (f"; qty {purchase_quantity}" if purchase_quantity else "")
        + f"; purchase value NGN {_money(total_purchase_value or principal):,.2f}"
        + f"; member deposit NGN {_money(member_deposit or 0):,.2f}"
    )

    loan_id = _write(
        db,
        """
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
        )
        """,
        (
            ref, member_id, product.get("id"), principal,
            admin_fee, total_payable, tenure,
            monthly_inst, total_payable,
            narration, order_id, financing_id,
        ),
    )

    if financing_id:
        _write(
            db,
            """
            UPDATE marketplace_purchase_financing
               SET loan_id = %s, loan_application_reference = %s,
                   status = CASE WHEN status = 'SUBMITTED' THEN 'UNDER_REVIEW' ELSE status END,
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = %s
            """,
            (loan_id, ref, financing_id),
        )
    if loan_id:
        _write(
            db,
            """
            INSERT INTO loan_approval_steps (
                loan_id, step_name, officer_id, officer_role,
                action, percentage_granted, comments
            ) VALUES (%s, 'CREDIT_COMMITTEE', %s, 'MEMBER', 'APPROVED', 0, %s)
            """,
            (loan_id, member_id, f"Marketplace financing lodged for order {purchase_reference or order_id} ({tenure} mos)."),
        )

    return {
        "loan_id": loan_id,
        "loan_reference": ref,
        "product_id": product.get("id"),
        "product_name": product.get("product_name"),
        "product_code": product.get("product_code"),
        "financing_mode": mode,
        "financing_mode_label": FINANCING_MODE_LABELS.get(mode),
        "principal_amount": float(principal),
        "profit_amount": float(profit_fee),
        "profit_percent": float(profit_pct),
        "total_amount_payable": float(total_payable),
        "tenure_months": tenure,
        "monthly_installment": float(monthly_inst),
        "approval_stage": "CREDIT_COMMITTEE",
    }


def sync_marketplace_financing_for_loan(db, loan_id: int) -> Optional[Dict[str, Any]]:
    """
    Propagate an EXISTING loan's state back into its marketplace financing
    request and purchase (spec §11: "The Marketplace must receive approval
    status updates from the loan platform").

    Idempotent and additive: it only touches marketplace records linked to this
    loan, and only appends an order-history entry when the purchase bucket
    actually changes. Returns None when the loan is not a marketplace financing.
    """
    financing = _one(
        db,
        """
        SELECT id, order_id, member_id, status, loan_id
        FROM marketplace_purchase_financing
        WHERE loan_id = %s
        ORDER BY id DESC
        LIMIT 1
        """,
        (loan_id,),
    )
    if not financing:
        return None

    loan = _one(
        db,
        """
        SELECT id, loan_reference, status, current_approval_stage,
               approval_level_percent, decline_reason
        FROM loans WHERE id = %s
        """,
        (loan_id,),
    )
    if not loan:
        return None

    new_financing_status = _map_loan_state_to_financing(loan)
    if not new_financing_status:
        return {
            "loan_id": loan_id, "financing_id": financing["id"],
            "loan_status": loan.get("status"), "changed": False,
        }

    changed = False
    if (financing.get("status") or "") != new_financing_status:
        _write(
            db,
            """
            UPDATE marketplace_purchase_financing
               SET status = %s, decision_note = %s,
                   decision_at = CASE WHEN %s IN ('APPROVED','REJECTED')
                                      THEN CURRENT_TIMESTAMP ELSE decision_at END,
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = %s
            """,
            (
                new_financing_status,
                f"Loan platform: {loan.get('status')} at "
                f"{LOAN_STAGE_LABELS.get(loan.get('current_approval_stage'), loan.get('current_approval_stage'))}."
                + (f" Reason: {loan.get('decline_reason')}" if loan.get("decline_reason") else ""),
                new_financing_status, financing["id"],
            ),
        )
        changed = True

    order = _one(
        db,
        "SELECT id, order_status, financing_status FROM marketplace_orders WHERE id = %s",
        (financing["order_id"],),
    )
    order_status = order.get("order_status") if order else None

    if order and (order.get("financing_status") or "") != new_financing_status:
        _write(
            db,
            "UPDATE marketplace_orders SET financing_status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
            (new_financing_status, order["id"]),
        )
        changed = True

    target_order_status = _ORDER_STATUS_BY_FINANCING.get(new_financing_status)
    if order and target_order_status and order_status != target_order_status:
        # Only advance within the financing buckets — never regress a purchase
        # that has already moved further along fulfilment.
        if order_status in ("AWAITING_PAYMENT", "FINANCING_PENDING", "APPROVED"):
            _write(
                db,
                "UPDATE marketplace_orders SET order_status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
                (target_order_status, order["id"]),
            )
            _append_order_status_history(
                db, order["id"], order_status, target_order_status, "SYSTEM", "SYSTEM",
                f"Financing {new_financing_status.lower().replace('_', ' ')} "
                f"(loan {loan.get('loan_reference')}).",
            )
            changed = True

    return {
        "loan_id": loan_id,
        "loan_reference": loan.get("loan_reference"),
        "financing_id": financing["id"],
        "order_id": financing["order_id"],
        "loan_status": loan.get("status"),
        "financing_status": new_financing_status,
        "order_status": target_order_status or order_status,
        "changed": changed,
    }


def build_marketplace_router(db, get_current_user: Callable) -> APIRouter:
    """
    Build and return the CO-CARE Marketplace foundation router.

    Args:
        db: the shared WealthbridgeDB instance (connection/pool owner).
        get_current_user: the existing FastAPI authentication dependency so the
            Marketplace inherits the platform's bearer-token session handling.
    """
    router = APIRouter(prefix="/api/marketplace", tags=["CO-CARE Marketplace"])

    def _require_marketplace_view(user: Dict[str, Any]) -> None:
        """
        Server-side authorization for marketplace access.

        Members and executives may browse the marketplace. Access is granted
        when the user holds the `view_marketplace` permission, or is an
        executive/super admin (consistent with the existing RBAC model).
        """
        perms = user.get("permissions", []) or []
        roles = user.get("roles", []) or []
        if (
            "view_marketplace" in perms
            or user.get("is_executive")
            or user.get("is_admin_only")
            or "SUPER_ADMIN" in roles
        ):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Marketplace access requires an active cooperative membership.",
        )

    @router.get("/health")
    def marketplace_health():
        """
        Diagnostic endpoint (no auth) — confirms the router is mounted and
        reports whether the foundation marketplace tables are reachable.
        """
        if _is_firestore(db):
            stores = db.fs.list_collection("marketplace_merchants", page_size=200)
            products = db.fs.list_collection("marketplace_products", page_size=200)
            return {
                "status": "ok",
                "module": "marketplace",
                "engine": "firestore",
                "brand": MARKETPLACE_BRAND,
                "tables_reachable": True,
                "store_count": len(stores),
                "product_count": len(products),
            }
        stores = _safe_rows(db, "SELECT COUNT(*) AS c FROM marketplace_merchants")
        products = _safe_rows(db, "SELECT COUNT(*) AS c FROM marketplace_products")
        return {
            "status": "ok",
            "module": "marketplace",
            "stage": 1,
            "brand": MARKETPLACE_BRAND,
            "tables_reachable": bool(stores is not None and products is not None),
            "store_count": stores[0]["c"] if stores else 0,
            "product_count": products[0]["c"] if products else 0,
        }

    @router.get("/landing")
    def marketplace_landing(user: Dict[str, Any] = Depends(get_current_user)):
        """
        Landing payload for the CO-CARE Marketplace home.

        Returns the two distinguishable sections required by the specification
        (Internal Market and External Market) plus real catalogue data where it
        already exists. No placeholder/mock data is fabricated — empty tables
        yield empty lists.
        """
        _require_marketplace_view(user)

        # Featured products: active products from approved stores, newest first.
        # Column set is intentionally conservative to tolerate the legacy schema.
        catalog_rows = _safe_rows(
            db,
            """
            SELECT p.id, p.product_title, p.description, p.price, p.stock_quantity,
                   p.is_active, p.created_at, m.business_trading_name AS store_name,
                   m.category AS store_category
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            WHERE p.is_active = TRUE AND m.status = 'APPROVED'
            ORDER BY p.created_at DESC
            LIMIT 60
            """,
        )

        featured = []
        for r in catalog_rows[:12]:
            featured.append(
                {
                    "id": r.get("id"),
                    "title": r.get("product_title"),
                    "price": float(r.get("price") or 0),
                    "store_name": r.get("store_name"),
                    "category": r.get("store_category"),
                    "available": (r.get("stock_quantity") or 0) > 0,
                }
            )

        recent = []
        for r in catalog_rows[:12]:
            recent.append(
                {
                    "id": r.get("id"),
                    "title": r.get("product_title"),
                    "price": float(r.get("price") or 0),
                    "store_name": r.get("store_name"),
                    "category": r.get("store_category"),
                }
            )

        categories = sorted(
            {r.get("store_category") for r in catalog_rows if r.get("store_category")}
        )

        mp_settings = get_marketplace_settings(db)
        f_mode = str(mp_settings.get("financing_mode") or "LINKED_TO_MARKETPLACE").upper()
        f_prod = _resolve_loan_product(db, _FINANCING_MODE_PRODUCT_CODE.get(f_mode, "GENERAL_PURCHASE_LOAN")) or {}
        min_t = int(f_prod.get("min_tenure_months") or 1)
        max_t = int(f_prod.get("max_tenure_months") or 12)
        def_t = max(min_t, min(max_t, int(mp_settings.get("default_financing_tenure_months") or 6)))

        return {
            "brand": MARKETPLACE_BRAND,
            "financing_policy": {
                "min_tenure_months": min_t,
                "max_tenure_months": max_t,
                "default_tenure_months": def_t,
                "profit_percent": float(mp_settings.get("buyer_financing_profit_percent") or 0),
                "product_name": f_prod.get("product_name") or "General Purchase Loan",
            },
            "sections": [
                {
                    "key": "internal",
                    "label": "Internal Market",
                    "description": "Member-to-member trade of goods, foodstuff, assets and services.",
                    "enabled": True,
                },
                {
                    "key": "external",
                    "label": "External Market",
                    "description": "Cooperative-facilitated external voucher purchases via SureGift.",
                    "enabled": False,
                },
            ],
            "internal": {
                "featured": featured,
                "recent": recent,
                "categories": categories,
                "stats": {
                    "stores": (
                        _one(
                            db,
                            "SELECT COUNT(*) AS c FROM marketplace_merchants WHERE status = 'APPROVED'",
                        )
                        or {}
                    ).get("c", 0),
                    "products": len(catalog_rows),
                },
            },
            "external": {
                "enabled": False,
                "message": (
                    "The External Market will be enabled once the SureGift API "
                    "integration is completed and verified."
                ),
            },
            "announcements": [],
        }

    @router.get("/me")
    def marketplace_me(user: Dict[str, Any] = Depends(get_current_user)):
        """
        Marketplace context for the signed-in member: their access level and
        whether they already own a store (one store per member).
        """
        _require_marketplace_view(user)

        owns_store = False
        store = None
        member_id = user.get("id")
        if isinstance(member_id, int):
            rows = _safe_rows(
                db,
                """
                SELECT id, business_trading_name, category, status, registered_at
                FROM marketplace_merchants
                WHERE member_id = %s
                LIMIT 1
                """,
                (member_id,),
            )
            if rows:
                owns_store = True
                store = rows[0]

        return {
            "member_id": member_id,
            "member_name": user.get("full_name") or user.get("name"),
            "can_browse": True,
            "owns_store": owns_store,
            "store": store,
            "can_create_store": (not owns_store) and isinstance(member_id, int),
            "brand": MARKETPLACE_BRAND,
        }

    # =========================================================================
    # STAGE 2 — INTERNAL MARKET STORES
    # Store creation, one-store-per-member enforcement, store management and
    # administrative approval. All writes are server-side authorized and
    # recorded in the store status history + platform audit_logs.
    # =========================================================================

    def _record_status_change(store_id, old_status, new_status, actor, note=None):
        role = actor.get("primary_role") or ("ADMIN" if actor.get("is_admin_only") else "MEMBER")
        _write(
            db,
            """
            INSERT INTO marketplace_store_status_history
                (store_id, old_status, new_status, changed_by, changed_by_role, note)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (store_id, old_status, new_status, str(actor.get("id")), role, note),
        )

    def _audit(actor, action, resource_id, before, after, summary, resource_type="marketplace_store"):
        try:
            uid = actor.get("id") if isinstance(actor.get("id"), int) else None
            db.log_audit_event(
                uid,
                actor.get("full_name") or "Marketplace User",
                actor.get("primary_role") or "MEMBER",
                action,
                resource_type,
                str(resource_id),
                before,
                after,
                summary,
            )
        except Exception as e:  # non-fatal
            logger.warning(f"[MARKETPLACE] audit log skipped: {e}")

    def _active_categories_lower():
        rows = _safe_rows(
            db,
            "SELECT LOWER(name) AS n FROM marketplace_store_categories WHERE is_active = TRUE",
        )
        return {r["n"] for r in rows if r.get("n")}

    def _require_admin(user: Dict[str, Any]) -> None:
        if not _is_marketplace_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Marketplace administration access required.",
            )

    def _admin_set_status(store_id, new_status, action, payload, user):
        _require_admin(user)
        if _is_firestore(db):
            note = payload.note if payload else ""
            try:
                store = db.mp_set_store_status(store_id, new_status, reason=note or "")
                return {"status": "SUCCESS", "store_status": new_status, "store": store}
            except ValueError as ve:
                raise HTTPException(status_code=404, detail=str(ve))
        store = _one(db, "SELECT * FROM marketplace_merchants WHERE id = %s", (store_id,))
        if not store:
            raise HTTPException(status_code=404, detail="Store not found.")
        old = store.get("status")
        note = payload.note if payload else None
        actor_id = user.get("admin_id") or (
            user.get("id") if isinstance(user.get("id"), int) else None
        )
        if new_status == "APPROVED":
            _write(
                db,
                """
                UPDATE marketplace_merchants
                   SET status='APPROVED', approved_by=%s, approved_at=CURRENT_TIMESTAMP,
                       approval_note=%s, updated_at=CURRENT_TIMESTAMP
                 WHERE id=%s
                """,
                (actor_id, note, store_id),
            )
        else:
            _write(
                db,
                """
                UPDATE marketplace_merchants
                   SET status=%s, approval_note=%s, updated_at=CURRENT_TIMESTAMP
                 WHERE id=%s
                """,
                (new_status, note, store_id),
            )
        _record_status_change(store_id, old, new_status, user, note or f"Status changed to {new_status}.")
        _audit(
            user,
            action,
            store_id,
            {"status": old},
            {"status": new_status},
            f"Store '{store.get('business_trading_name')}' -> {new_status}.",
        )
        return {"status": "SUCCESS", "store_status": new_status, "previous_status": old}

    @router.get("/store-categories")
    def list_store_categories(user: Dict[str, Any] = Depends(get_current_user)):
        """Active store categories for the store creation form."""
        _require_marketplace_view(user)
        if _is_firestore(db):
            return {"categories": db.mp_list_categories("store", active_only=True)}
        rows = _safe_rows(
            db,
            """
            SELECT id, name, description
            FROM marketplace_store_categories
            WHERE is_active = TRUE
            ORDER BY sort_order ASC, name ASC
            """,
        )
        return {"categories": rows}

    @router.get("/stores")
    def list_stores(q: str = "", category: str = "", user: Dict[str, Any] = Depends(get_current_user)):
        """Store directory — approved/active stores only."""
        _require_marketplace_view(user)
        if _is_firestore(db):
            stores = db.mp_list_stores("APPROVED")
            if q and q.strip():
                ql = q.strip().lower()
                stores = [s for s in stores if ql in str(s.get("business_trading_name", "")).lower()]
            if category and category.strip():
                stores = [s for s in stores if s.get("category") == category.strip()]
            return {"stores": stores}
        where = ["m.status = 'APPROVED'"]
        params: List[Any] = []
        if q and q.strip():
            where.append("(m.business_trading_name ILIKE %s OR COALESCE(m.store_description, '') ILIKE %s)")
            like = f"%{q.strip()}%"
            params.extend([like, like])
        if category and category.strip():
            where.append("m.category = %s")
            params.append(category.strip())
        sql = f"""
            SELECT m.id, m.business_trading_name, m.category, m.store_description,
                   m.store_location, m.logo_url, m.registered_at, m.approved_at,
                   (SELECT COUNT(*) FROM marketplace_products p
                     WHERE p.merchant_id = m.id AND p.is_active = TRUE) AS product_count
            FROM marketplace_merchants m
            WHERE {' AND '.join(where)}
            ORDER BY m.business_trading_name ASC
            LIMIT 200
        """
        return {"stores": _safe_rows(db, sql, tuple(params))}

    @router.get("/my-store")
    def my_store(user: Dict[str, Any] = Depends(get_current_user)):
        """The signed-in member's own store (any status) plus its status history."""
        _require_marketplace_view(user)
        mid = user.get("id")
        if not isinstance(mid, int):
            return {
                "owns_store": False,
                "store": None,
                "history": [],
                "can_create_store": False,
                "is_admin_account": True,
            }
        if _is_firestore(db):
            store = db.mp_get_my_store(mid)
            return {
                "owns_store": bool(store),
                "store": store,
                "history": [],
                "can_create_store": not store,
                "is_admin_account": False,
            }
        store = _one(db, "SELECT * FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,))
        history = []
        if store:
            history = _safe_rows(
                db,
                """
                SELECT old_status, new_status, changed_by_role, note, created_at
                FROM marketplace_store_status_history
                WHERE store_id = %s
                ORDER BY created_at DESC
                LIMIT 20
                """,
                (store["id"],),
            )
        return {
            "owns_store": bool(store),
            "store": store,
            "history": history,
            "can_create_store": not store,
            "is_admin_account": False,
        }

    @router.post("/my-store", status_code=201)
    def create_store(payload: StoreUpsertRequest, user: Dict[str, Any] = Depends(get_current_user)):
        """Create a member's single store (submitted as PENDING_APPROVAL)."""
        _require_marketplace_view(user)
        mid = user.get("id")
        if not isinstance(mid, int):
            raise HTTPException(status_code=403, detail="Only cooperative members can open a store.")
        if _is_firestore(db):
            try:
                store = db.mp_create_store(
                    member_id=mid,
                    business_trading_name=payload.business_trading_name,
                    category=payload.category,
                    store_description=payload.store_description,
                    store_location=payload.store_location,
                    logo_url=payload.logo_url,
                )
                return {"status": "SUCCESS", "store": store}
            except ValueError as ve:
                raise HTTPException(status_code=409, detail=str(ve))
        existing = _one(db, "SELECT id FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,))
        if existing:
            raise HTTPException(
                status_code=409,
                detail="You already own a store. A member may only operate one store.",
            )
        name = payload.business_trading_name.strip()
        category = payload.category.strip()
        valid = _active_categories_lower()
        if valid and category.lower() not in valid:
            raise HTTPException(status_code=400, detail="Please select a valid store category.")

        # Derive contact details from the member profile where not supplied.
        contact_email = payload.contact_email or user.get("email")
        contact_phone = payload.contact_phone
        if not contact_phone:
            profile = _one(db, "SELECT phone FROM members WHERE id = %s", (mid,))
            contact_phone = profile.get("phone") if profile else None

        store_id = _write(
            db,
            """
            INSERT INTO marketplace_merchants
                (member_id, business_trading_name, category, store_description, store_location,
                 logo_url, contact_phone, contact_email, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PENDING_APPROVAL')
            """,
            (
                mid, name, category, payload.store_description, payload.store_location,
                payload.logo_url, contact_phone, contact_email,
            ),
        )
        if store_id is None:
            row = _one(db, "SELECT id FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,))
            store_id = row["id"] if row else None

        _record_status_change(store_id, None, "PENDING_APPROVAL", user, "Store submitted for approval.")
        _audit(
            user, "MARKETPLACE_STORE_CREATED", store_id, None,
            {"business_trading_name": name, "category": category},
            f"Store '{name}' submitted for approval.",
        )
        return {
            "status": "SUCCESS",
            "store_id": store_id,
            "store_status": "PENDING_APPROVAL",
            "message": "Store submitted. It becomes visible to members once approved.",
        }

    @router.put("/my-store")
    def update_store(payload: StoreUpsertRequest, user: Dict[str, Any] = Depends(get_current_user)):
        """Edit the member's own store. A rejected store is resubmitted on edit."""
        _require_marketplace_view(user)
        mid = user.get("id")
        store = _one(db, "SELECT * FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,)) \
            if isinstance(mid, int) else None
        if not store:
            raise HTTPException(status_code=404, detail="You do not have a store to edit.")
        if store.get("status") == "CLOSED":
            raise HTTPException(
                status_code=400,
                detail="A closed store cannot be edited. Please contact the Marketplace administrator.",
            )
        name = payload.business_trading_name.strip()
        category = payload.category.strip()
        valid = _active_categories_lower()
        if valid and category.lower() not in valid:
            raise HTTPException(status_code=400, detail="Please select a valid store category.")

        new_status = "PENDING_APPROVAL" if store.get("status") == "REJECTED" else store.get("status")
        _write(
            db,
            """
            UPDATE marketplace_merchants
               SET business_trading_name=%s, category=%s, store_description=%s, store_location=%s,
                   logo_url=%s, contact_phone=%s, contact_email=%s, status=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (
                name, category, payload.store_description, payload.store_location, payload.logo_url,
                payload.contact_phone or store.get("contact_phone"),
                payload.contact_email or store.get("contact_email"),
                new_status, store["id"],
            ),
        )
        if new_status != store.get("status"):
            _record_status_change(store["id"], store.get("status"), new_status, user, "Resubmitted after edit.")
        _audit(
            user, "MARKETPLACE_STORE_UPDATED", store["id"],
            {"business_trading_name": store.get("business_trading_name"), "category": store.get("category")},
            {"business_trading_name": name, "category": category},
            f"Store '{name}' updated.",
        )
        return {"status": "SUCCESS", "store_status": new_status, "message": "Store details updated."}

    @router.post("/my-store/close")
    def close_my_store(user: Dict[str, Any] = Depends(get_current_user)):
        """Owner voluntarily closes their store."""
        _require_marketplace_view(user)
        mid = user.get("id")
        store = _one(db, "SELECT * FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,)) \
            if isinstance(mid, int) else None
        if not store:
            raise HTTPException(status_code=404, detail="You do not have a store.")
        if store.get("status") == "CLOSED":
            return {"status": "SUCCESS", "store_status": "CLOSED", "message": "Store is already closed."}
        _write(
            db,
            "UPDATE marketplace_merchants SET status='CLOSED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (store["id"],),
        )
        _record_status_change(store["id"], store.get("status"), "CLOSED", user, "Closed by store owner.")
        _audit(
            user, "MARKETPLACE_STORE_CLOSED", store["id"],
            {"status": store.get("status")}, {"status": "CLOSED"}, "Store closed by owner.",
        )
        return {"status": "SUCCESS", "store_status": "CLOSED", "message": "Your store has been closed."}

    @router.get("/stores/{store_id}")
    def store_detail(store_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """Store profile + active listings. Non-approved stores are owner/admin only."""
        _require_marketplace_view(user)
        store = _one(
            db,
            """
            SELECT id, member_id, business_trading_name, category, store_description, store_location,
                   logo_url, contact_phone, contact_email, status, registered_at, approved_at
            FROM marketplace_merchants
            WHERE id = %s
            """,
            (store_id,),
        )
        if not store:
            raise HTTPException(status_code=404, detail="Store not found.")
        is_owner = store.get("member_id") == user.get("id")
        if store.get("status") != "APPROVED" and not is_owner and not _is_marketplace_admin(user):
            raise HTTPException(status_code=404, detail="Store not found.")
        products = _safe_rows(
            db,
            """
            SELECT id, product_title, description, price, stock_quantity, is_active, created_at
            FROM marketplace_products
            WHERE merchant_id = %s AND listing_status = 'PUBLISHED'
            ORDER BY created_at DESC
            LIMIT 200
            """,
            (store_id,),
        )
        return {"store": store, "products": products, "is_owner": is_owner}

    # ------------------------------------------------------------------ Admin
    @router.get("/admin/stores")
    def admin_list_stores(status_filter: str = "", user: Dict[str, Any] = Depends(get_current_user)):
        """Administrative store register, optionally filtered by status."""
        _require_admin(user)
        if _is_firestore(db):
            return {"stores": db.mp_list_stores(status_filter or None)}
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            where.append("m.status = %s")
            params.append(status_filter.strip().upper())
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        sql = f"""
            SELECT m.id, m.member_id, m.business_trading_name, m.category, m.store_description,
                   m.store_location, m.status, m.registered_at, m.approved_at, m.approval_note,
                   (SELECT CONCAT(first_name, ' ', last_name) FROM members mm WHERE mm.id = m.member_id) AS owner_name,
                   (SELECT COUNT(*) FROM marketplace_products p WHERE p.merchant_id = m.id) AS product_count
            FROM marketplace_merchants m
            {clause}
            ORDER BY m.registered_at DESC
            LIMIT 300
        """
        return {"stores": _safe_rows(db, sql, tuple(params))}

    @router.post("/admin/stores/{store_id}/approve")
    def admin_approve_store(store_id: int, payload: Optional[StoreDecisionRequest] = None,
                            user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_status(store_id, "APPROVED", "MARKETPLACE_STORE_APPROVED", payload, user)

    @router.post("/admin/stores/{store_id}/reject")
    def admin_reject_store(store_id: int, payload: Optional[StoreDecisionRequest] = None,
                           user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_status(store_id, "REJECTED", "MARKETPLACE_STORE_REJECTED", payload, user)

    @router.post("/admin/stores/{store_id}/suspend")
    def admin_suspend_store(store_id: int, payload: Optional[StoreDecisionRequest] = None,
                            user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_status(store_id, "SUSPENDED", "MARKETPLACE_STORE_SUSPENDED", payload, user)

    @router.post("/admin/stores/{store_id}/reactivate")
    def admin_reactivate_store(store_id: int, payload: Optional[StoreDecisionRequest] = None,
                               user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_status(store_id, "APPROVED", "MARKETPLACE_STORE_REACTIVATED", payload, user)

    @router.post("/admin/stores/{store_id}/close")
    def admin_close_store(store_id: int, payload: Optional[StoreDecisionRequest] = None,
                          user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_status(store_id, "CLOSED", "MARKETPLACE_STORE_CLOSED", payload, user)

    # =========================================================================
    # STAGE 3 — PRODUCT & SERVICE LISTINGS
    # Seller listing lifecycle (Save as Draft / Publish / Unpublish / Archive),
    # the product-first Internal Market catalogue (search + filters) and the
    # product detail view with verified-buyer ratings (spec §6–§8).
    # =========================================================================

    def _my_store_row(user) -> Optional[Dict[str, Any]]:
        mid = user.get("id")
        if not isinstance(mid, int):
            return None
        return _one(db, "SELECT * FROM marketplace_merchants WHERE member_id = %s LIMIT 1", (mid,))

    def _require_own_store(user) -> Dict[str, Any]:
        store = _my_store_row(user)
        if not store:
            raise HTTPException(
                status_code=404,
                detail="You do not have a store. Open a store before managing listings.",
            )
        return store

    def _own_product(store, product_id) -> Dict[str, Any]:
        product = _one(
            db,
            "SELECT * FROM marketplace_products WHERE id = %s AND merchant_id = %s",
            (product_id, store["id"]),
        )
        if not product:
            raise HTTPException(status_code=404, detail="Listing not found in your store.")
        return product

    def _decode_json(value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return value
        return value

    def _norm_product_row(r: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise a product row into the shape the frontend expects."""
        imgs = _decode_json(r.get("image_urls"))
        variations = _decode_json(r.get("variations"))
        stock = r.get("stock_quantity") or 0
        store_id = r.get("store_id")
        if store_id is None:
            store_id = r.get("merchant_id")
        return {
            "id": r.get("id"),
            "title": r.get("product_title"),
            "description": r.get("description"),
            "price": float(r.get("price") or 0),
            "stock_quantity": stock,
            "available": stock > 0,
            "listing_type": r.get("listing_type"),
            "condition": r.get("condition"),
            "category_id": r.get("category_id"),
            "category_name": r.get("category_name"),
            "subcategory": r.get("subcategory"),
            "unit_of_measure": r.get("unit_of_measure"),
            "delivery_info": r.get("delivery_info"),
            "estimated_delivery_days": r.get("estimated_delivery_days"),
            "images": imgs if isinstance(imgs, list) else [],
            "variations": variations if isinstance(variations, list) else [],
            "is_financing_eligible": r.get("is_financing_eligible"),
            "listing_status": r.get("listing_status"),
            "store_id": store_id,
            "store_name": r.get("store_name"),
            "avg_rating": float(r.get("avg_rating") or 0),
            "review_count": r.get("review_count") or 0,
            "created_at": r.get("created_at"),
            "published_at": r.get("published_at"),
            "updated_at": r.get("updated_at"),
        }

    @router.get("/product-categories")
    def list_product_categories(user: Dict[str, Any] = Depends(get_current_user)):
        """Active product categories (with subcategories) for listings and filters."""
        _require_marketplace_view(user)
        if _is_firestore(db):
            return {"categories": db.mp_list_categories("product", active_only=True)}
        rows = _safe_rows(
            db,
            """
            SELECT id, name, slug, parent_id, listing_type, sort_order
            FROM marketplace_product_categories
            WHERE is_active = TRUE
            ORDER BY COALESCE(parent_id, id), parent_id NULLS FIRST, sort_order, name
            """,
        )
        return {"categories": rows}

    @router.get("/catalogue")
    def marketplace_catalogue(
        q: str = "",
        category_id: Optional[int] = None,
        subcategory: str = "",
        listing_type: str = "",
        condition: str = "",
        store_id: Optional[int] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        available: bool = False,
        sort: str = "newest",
        since: Optional[str] = None,
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        Product-first Internal Market catalogue (spec §7).

        The primary browsing experience shows individual published products and
        services across all active stores — never a directory of stores.
        """
        _require_marketplace_view(user)
        if _is_firestore(db):
            prods = db.get_marketplace_catalogue(since=since, q=q)
            if min_price is not None:
                prods = [p for p in prods if float(p.get("price", 0)) >= min_price]
            if max_price is not None:
                prods = [p for p in prods if float(p.get("price", 0)) <= max_price]
            if available:
                prods = [p for p in prods if int(p.get("stock_quantity", 0)) > 0]
            if sort == "price_asc":
                prods.sort(key=lambda p: float(p.get("price", 0)))
            elif sort == "price_desc":
                prods.sort(key=lambda p: float(p.get("price", 0)), reverse=True)
            return {"products": prods}
        where = ["p.listing_status = 'PUBLISHED'", "m.status = 'APPROVED'"]
        params: List[Any] = []
        if q and q.strip():
            like = f"%{q.strip()}%"
            where.append(
                "(p.product_title ILIKE %s OR COALESCE(p.description, '') ILIKE %s "
                "OR COALESCE(p.subcategory, '') ILIKE %s)"
            )
            params.extend([like, like, like])
        if category_id:
            where.append("p.category_id = %s")
            params.append(category_id)
        if subcategory and subcategory.strip():
            where.append("COALESCE(p.subcategory, '') ILIKE %s")
            params.append(f"%{subcategory.strip()}%")
        if listing_type and listing_type.strip():
            where.append("p.listing_type = %s")
            params.append(listing_type.strip())
        if condition and condition.strip():
            where.append("p.condition = %s")
            params.append(condition.strip())
        if store_id:
            where.append("p.merchant_id = %s")
            params.append(store_id)
        if min_price is not None:
            where.append("p.price >= %s")
            params.append(min_price)
        if max_price is not None:
            where.append("p.price <= %s")
            params.append(max_price)
        if available:
            where.append("p.stock_quantity > 0")
        if since and since.strip():
            where.append("p.updated_at > %s")
            params.append(since.strip())

        order = {
            "price_asc": "p.price ASC",
            "price_desc": "p.price DESC",
        }.get(sort, "p.published_at DESC NULLS LAST, p.created_at DESC")

        sql = f"""
            SELECT p.id, p.product_title, p.description, p.price, p.stock_quantity,
                   p.listing_type, p.condition, p.category_id, p.subcategory,
                   p.unit_of_measure, p.image_urls, p.delivery_info,
                   p.estimated_delivery_days, p.variations, p.is_financing_eligible,
                   p.listing_status, p.created_at, p.published_at, p.updated_at,
                   m.id AS store_id, m.business_trading_name AS store_name,
                   m.category AS store_category, c.name AS category_name,
                   COALESCE(rv.avg_rating, 0) AS avg_rating,
                   COALESCE(rv.review_count, 0) AS review_count
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            LEFT JOIN marketplace_product_categories c ON c.id = p.category_id
            LEFT JOIN (
                SELECT product_id, AVG(rating)::numeric(4,2) AS avg_rating, COUNT(*) AS review_count
                FROM marketplace_product_reviews
                WHERE is_verified = TRUE
                GROUP BY product_id
            ) rv ON rv.product_id = p.id
            WHERE {' AND '.join(where)}
            ORDER BY {order}
            LIMIT 200
        """
        rows = _safe_rows(db, sql, tuple(params))
        return {"products": [_norm_product_row(r) for r in rows], "count": len(rows)}

    @router.get("/products/{product_id}")
    def product_detail(product_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """
        Product/service detail page: gallery, delivery, seller and ratings (spec §8).

        Ratings and reviews are sourced only from verified completed purchases, so
        they remain empty until the purchase/settlement stages populate them.
        """
        _require_marketplace_view(user)
        row = _one(
            db,
            """
            SELECT p.*, m.id AS store_id, m.business_trading_name AS store_name,
                   m.category AS store_category, m.status AS store_status,
                   m.store_location, m.contact_phone AS store_phone,
                   m.contact_email AS store_email, m.logo_url AS store_logo,
                   c.name AS category_name,
                   COALESCE(rv.avg_rating, 0) AS avg_rating,
                   COALESCE(rv.review_count, 0) AS review_count
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            LEFT JOIN marketplace_product_categories c ON c.id = p.category_id
            LEFT JOIN (
                SELECT product_id, AVG(rating)::numeric(4,2) AS avg_rating, COUNT(*) AS review_count
                FROM marketplace_product_reviews
                WHERE is_verified = TRUE
                GROUP BY product_id
            ) rv ON rv.product_id = p.id
            WHERE p.id = %s
            """,
            (product_id,),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found.")

        store = _my_store_row(user)
        is_owner = bool(store and store.get("id") == row.get("merchant_id"))
        visible = (row.get("listing_status") == "PUBLISHED" and row.get("store_status") == "APPROVED")
        if not visible and not is_owner and not _is_marketplace_admin(user):
            raise HTTPException(status_code=404, detail="Listing not found.")

        reviews = _safe_rows(
            db,
            """
            SELECT r.id, r.rating, r.review_text, r.created_at, r.is_verified,
                   CONCAT(mm.first_name, ' ', mm.last_name) AS buyer_name
            FROM marketplace_product_reviews r
            LEFT JOIN members mm ON mm.id = r.buyer_member_id
            WHERE r.product_id = %s AND r.is_verified = TRUE
            ORDER BY r.created_at DESC
            LIMIT 50
            """,
            (product_id,),
        )

        product = _norm_product_row(row)
        product["variations"] = _decode_json(row.get("variations")) or []
        return {
            "product": product,
            "store": {
                "id": row.get("store_id"),
                "business_trading_name": row.get("store_name"),
                "category": row.get("store_category"),
                "store_location": row.get("store_location"),
                "contact_phone": row.get("store_phone"),
                "contact_email": row.get("store_email"),
                "logo_url": row.get("store_logo"),
                "status": row.get("store_status"),
            },
            "reviews": reviews,
            "rating": {
                "average": float(row.get("avg_rating") or 0),
                "count": row.get("review_count") or 0,
            },
            "is_owner": is_owner,
        }

    # ----------------------------------------------------- Seller: my listings
    @router.get("/my-store/products")
    def my_store_products(user: Dict[str, Any] = Depends(get_current_user)):
        """All listings belonging to the signed-in member's store (every status)."""
        _require_marketplace_view(user)
        if _is_firestore(db):
            mid = user.get("id")
            store = db.mp_get_my_store(mid) if isinstance(mid, int) else None
            if not store:
                raise HTTPException(status_code=404, detail="You do not have a store yet.")
            return {"store": store, "products": db.mp_list_store_products(mid)}
        store = _require_own_store(user)
        rows = _safe_rows(
            db,
            """
            SELECT p.*, c.name AS category_name,
                   COALESCE(rv.avg_rating, 0) AS avg_rating,
                   COALESCE(rv.review_count, 0) AS review_count
            FROM marketplace_products p
            LEFT JOIN marketplace_product_categories c ON c.id = p.category_id
            LEFT JOIN (
                SELECT product_id, AVG(rating)::numeric(4,2) AS avg_rating, COUNT(*) AS review_count
                FROM marketplace_product_reviews
                WHERE is_verified = TRUE
                GROUP BY product_id
            ) rv ON rv.product_id = p.id
            WHERE p.merchant_id = %s
            ORDER BY p.updated_at DESC NULLS LAST, p.created_at DESC
            LIMIT 300
            """,
            (store["id"],),
        )
        return {
            "store": {
                "id": store.get("id"),
                "business_trading_name": store.get("business_trading_name"),
                "status": store.get("status"),
            },
            "products": [_norm_product_row(r) for r in rows],
        }

    @router.post("/my-store/products", status_code=201)
    def create_product(payload: ProductUpsertRequest, user: Dict[str, Any] = Depends(get_current_user)):
        """Create a product/service listing as a DRAFT (spec: Save as Draft)."""
        _require_marketplace_view(user)
        if _is_firestore(db):
            mid = user.get("id")
            if not isinstance(mid, int):
                raise HTTPException(status_code=403, detail="Member account required.")
            try:
                prod = db.mp_create_product(
                    member_id=mid,
                    product_title=payload.product_title,
                    price=float(payload.price),
                    description=payload.description,
                    stock_quantity=payload.stock_quantity,
                    listing_type=payload.listing_type,
                    condition=payload.condition,
                    is_financing_eligible=payload.is_financing_eligible,
                )
                return {"status": "SUCCESS", "product": prod}
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve))
        store = _require_own_store(user)
        title = payload.product_title.strip()
        pid = _write(
            db,
            """
            INSERT INTO marketplace_products
                (merchant_id, product_title, description, price, is_financing_eligible, stock_quantity,
                 is_active, category_id, subcategory, listing_type, unit_of_measure, condition,
                 image_urls, delivery_info, estimated_delivery_days, variations, listing_status)
            VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s, %s, %s, %s, %s,
                    %s::jsonb, %s, %s, %s::jsonb, 'DRAFT')
            """,
            (
                store["id"], title, payload.description, payload.price, payload.is_financing_eligible,
                payload.stock_quantity, payload.category_id, payload.subcategory, payload.listing_type,
                payload.unit_of_measure, payload.condition, _json_param(payload.image_urls),
                payload.delivery_info, payload.estimated_delivery_days, _json_param(payload.variations),
            ),
        )
        _audit(
            user, "MARKETPLACE_PRODUCT_CREATED", pid, None,
            {"product_title": title, "listing_status": "DRAFT"},
            f"Listing '{title}' created (draft).", resource_type="marketplace_product",
        )
        return {
            "status": "SUCCESS",
            "product_id": pid,
            "listing_status": "DRAFT",
            "message": "Draft saved. Publish the listing to appear in the catalogue.",
        }

    @router.put("/my-store/products/{product_id}")
    def update_product(product_id: int, payload: ProductUpsertRequest,
                       user: Dict[str, Any] = Depends(get_current_user)):
        """Edit a listing. The current listing status is preserved on edit."""
        _require_marketplace_view(user)
        store = _require_own_store(user)
        product = _own_product(store, product_id)
        title = payload.product_title.strip()
        _write(
            db,
            """
            UPDATE marketplace_products
               SET product_title=%s, description=%s, price=%s, is_financing_eligible=%s,
                   stock_quantity=%s, category_id=%s, subcategory=%s, listing_type=%s,
                   unit_of_measure=%s, condition=%s, image_urls=%s::jsonb, delivery_info=%s,
                   estimated_delivery_days=%s, variations=%s::jsonb, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s AND merchant_id=%s
            """,
            (
                title, payload.description, payload.price, payload.is_financing_eligible,
                payload.stock_quantity, payload.category_id, payload.subcategory, payload.listing_type,
                payload.unit_of_measure, payload.condition, _json_param(payload.image_urls),
                payload.delivery_info, payload.estimated_delivery_days, _json_param(payload.variations),
                product_id, store["id"],
            ),
        )
        _audit(
            user, "MARKETPLACE_PRODUCT_UPDATED", product_id,
            {"product_title": product.get("product_title")}, {"product_title": title},
            f"Listing '{title}' updated.", resource_type="marketplace_product",
        )
        return {"status": "SUCCESS", "message": "Listing updated."}

    @router.post("/my-store/products/{product_id}/publish")
    def publish_product(product_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """Publish a listing so it appears in the catalogue (store must be approved)."""
        _require_marketplace_view(user)
        store = _require_own_store(user)
        product = _own_product(store, product_id)
        if store.get("status") != "APPROVED":
            raise HTTPException(
                status_code=400,
                detail="Your store must be approved before listings can be published.",
            )
        # When the cooperative enables listing approval (spec §6), a publish is
        # routed to admin review instead of appearing in the catalogue at once.
        approval_required = bool(get_marketplace_settings(db).get("listing_approval_required"))
        new_status = "PENDING_APPROVAL" if approval_required else "PUBLISHED"
        _write(
            db,
            """
            UPDATE marketplace_products
               SET listing_status=%s, is_active=%s,
                   published_at=CASE WHEN %s='PUBLISHED' THEN COALESCE(published_at, CURRENT_TIMESTAMP) ELSE published_at END,
                   updated_at=CURRENT_TIMESTAMP
             WHERE id=%s AND merchant_id=%s
            """,
            (new_status, not approval_required, new_status, product_id, store["id"]),
        )
        _audit(
            user, "MARKETPLACE_PRODUCT_PUBLISHED", product_id,
            {"listing_status": product.get("listing_status")}, {"listing_status": new_status},
            f"Listing '{product.get('product_title')}' -> {new_status}.", resource_type="marketplace_product",
        )
        if approval_required:
            _notify_admins(
                "MARKETPLACE_LISTING", f"Listing submitted for approval: {product.get('product_title')}",
                f"Store '{store.get('business_trading_name')}' submitted a listing for approval.",
                "INFO", "MARKETPLACE_PRODUCT", product_id,
            )
            return {
                "status": "SUCCESS", "listing_status": "PENDING_APPROVAL",
                "message": "Listing submitted for cooperative approval.",
            }
        _notify_all_members(
            "MARKETPLACE_LISTING",
            f"New Goods in Marketplace: {product.get('product_title')}",
            f"{store.get('business_trading_name') or 'A member store'} just listed '{product.get('product_title')}' for NGN {float(product.get('price') or 0):,.2f}.",
            "INFO", "MARKETPLACE_PRODUCT", product_id,
            exclude_member_id=store.get("member_id"),
        )
        return {"status": "SUCCESS", "listing_status": "PUBLISHED", "message": "Listing published to the catalogue."}

    @router.post("/my-store/products/{product_id}/unpublish")
    def unpublish_product(product_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """Hide a published listing from the catalogue without deleting it."""
        _require_marketplace_view(user)
        store = _require_own_store(user)
        product = _own_product(store, product_id)
        _write(
            db,
            """
            UPDATE marketplace_products
               SET listing_status='UNPUBLISHED', is_active=FALSE, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s AND merchant_id=%s
            """,
            (product_id, store["id"]),
        )
        _audit(
            user, "MARKETPLACE_PRODUCT_UNPUBLISHED", product_id,
            {"listing_status": product.get("listing_status")}, {"listing_status": "UNPUBLISHED"},
            f"Listing '{product.get('product_title')}' unpublished.", resource_type="marketplace_product",
        )
        return {"status": "SUCCESS", "listing_status": "UNPUBLISHED", "message": "Listing removed from the catalogue."}

    @router.post("/my-store/products/{product_id}/archive")
    def archive_product(product_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """Archive a listing (retained for records; hidden from the catalogue)."""
        _require_marketplace_view(user)
        store = _require_own_store(user)
        product = _own_product(store, product_id)
        _write(
            db,
            """
            UPDATE marketplace_products
               SET listing_status='ARCHIVED', is_active=FALSE, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s AND merchant_id=%s
            """,
            (product_id, store["id"]),
        )
        _audit(
            user, "MARKETPLACE_PRODUCT_ARCHIVED", product_id,
            {"listing_status": product.get("listing_status")}, {"listing_status": "ARCHIVED"},
            f"Listing '{product.get('product_title')}' archived.", resource_type="marketplace_product",
        )
        return {"status": "SUCCESS", "listing_status": "ARCHIVED", "message": "Listing archived."}

    # =========================================================================
    # STAGE 4 — INTERNAL PURCHASE WORKFLOW
    # Product selection, quantity/price calculation, the three payment options
    # (A Pay Upfront / B Deposit + Cooperative Balance / C Full Cooperative
    # Financing), purchase references and the My Purchases dashboard
    # (spec §9–§12). Financing REQUESTS are recorded here; routing them into the
    # existing loan platform is Stage 5 and ledger posting is Stage 6. No
    # financing request is ever auto-approved and no payment is auto-confirmed.
    # =========================================================================

    def _record_order_status(order_id, old_status, new_status, actor, note=None):
        role = actor.get("primary_role") or ("ADMIN" if actor.get("is_admin_only") else "MEMBER")
        _write(
            db,
            """
            INSERT INTO marketplace_order_status_history
                (order_id, old_status, new_status, changed_by, changed_by_role, note)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (order_id, old_status, new_status, str(actor.get("id")), role, note),
        )

    def _norm_order_row(r: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise an order row into the shape the My Purchases UI expects."""
        return {
            "id": r.get("id"),
            "order_reference": r.get("order_reference"),
            "payment_option": r.get("payment_option"),
            "payment_option_label": PAYMENT_OPTION_LABELS.get(
                r.get("payment_option"), r.get("payment_option")
            ),
            "subtotal": float(r.get("subtotal") or 0),
            "deposit_amount": float(r.get("deposit_amount") or 0),
            "financing_amount": float(r.get("financing_amount") or 0),
            "total_amount": float(r.get("total_amount") or 0),
            "payment_method": r.get("payment_method"),
            "order_status": r.get("order_status"),
            "payment_status": r.get("payment_status"),
            "financing_status": r.get("financing_status"),
            "delivery_status": r.get("delivery_status"),
            "store_id": r.get("store_id") or r.get("merchant_id"),
            "store_name": r.get("store_name"),
            "product_id": r.get("product_id"),
            "product_title": r.get("product_title"),
            "quantity": r.get("quantity"),
            "is_financing_eligible": r.get("is_financing_eligible"),
            "financing_reference": r.get("financing_reference"),
            "loan_reference": r.get("loan_application_reference"),
            "created_at": r.get("created_at"),
            "expected_delivery_date": r.get("expected_delivery_date"),
            "cancelled_reason": r.get("cancelled_reason"),
        }

    @router.post("/orders", status_code=201)
    def create_order(payload: OrderCreateRequest, user: Dict[str, Any] = Depends(get_current_user)):
        """
        Create a marketplace purchase (spec §9–§12).

        Computes the total from the listing's unit price × quantity, records the
        buyer's chosen payment option, generates a purchase reference and — for
        options B/C — records a purchase-financing request (status SUBMITTED).
        The listing must be PUBLISHED in an APPROVED store and in stock.
        """
        _require_marketplace_view(user)
        buyer_id = user.get("id")
        if not isinstance(buyer_id, int):
            raise HTTPException(status_code=403, detail="An active member account is required to purchase.")

        option = (payload.payment_option or "").strip().upper()
        if option not in ORDER_PAYMENT_OPTIONS:
            raise HTTPException(status_code=400, detail="Invalid payment option.")

        if _is_firestore(db):
            try:
                order = db.create_marketplace_order(
                    member_id=buyer_id,
                    product_id=payload.product_id,
                    quantity=payload.quantity,
                )
                return {"status": "success", "order": order}
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve))

        product = _one(
            db,
            """
            SELECT p.*, m.id AS store_id, m.business_trading_name AS store_name,
                   m.status AS store_status
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            WHERE p.id = %s
            """,
            (payload.product_id,),
        )
        if not product:
            raise HTTPException(status_code=404, detail="Listing not found.")
        if product.get("listing_status") != "PUBLISHED" or product.get("store_status") != "APPROVED":
            raise HTTPException(status_code=400, detail="This listing is not available for purchase.")

        own_store = _my_store_row(user)
        if own_store and own_store.get("id") == product.get("merchant_id"):
            raise HTTPException(status_code=400, detail="You cannot purchase from your own store.")

        stock = product.get("stock_quantity") or 0
        if stock <= 0:
            raise HTTPException(status_code=400, detail="This listing is out of stock.")
        if payload.quantity > stock:
            raise HTTPException(status_code=400, detail=f"Only {stock} unit(s) are available.")

        unit_price = _money(product.get("price"))
        quantity = payload.quantity
        subtotal = _money(unit_price * Decimal(quantity))

        deposit = Decimal("0.00")
        financing = Decimal("0.00")
        financing_status = "NOT_REQUESTED"
        order_status = "AWAITING_PAYMENT"
        payment_status = "UNPAID"
        pay_type = "FULL_PAYMENT"

        if option == "PAY_UPFRONT":
            # Full amount paid personally; awaiting payment confirmation.
            pay_amount = subtotal
        else:
            if not product.get("is_financing_eligible"):
                raise HTTPException(
                    status_code=400,
                    detail="This listing is not eligible for cooperative financing.",
                )
            if option == "DEPOSIT_PLUS_FINANCING":
                deposit = _money(payload.deposit_amount or 0)
                if deposit <= 0:
                    raise HTTPException(status_code=400, detail="A deposit amount is required for this option.")
                if deposit >= subtotal:
                    raise HTTPException(
                        status_code=400,
                        detail="The deposit must be less than the total purchase amount.",
                    )
                financing = _money(subtotal - deposit)
                pay_type = "DEPOSIT"
                pay_amount = deposit
            else:  # FULL_FINANCING
                deposit = Decimal("0.00")
                financing = subtotal
                pay_amount = Decimal("0.00")
            financing_status = "SUBMITTED"
            order_status = "FINANCING_PENDING"

        total = subtotal

        # Duplicate-submission guard (spec §26): reject an identical, still-open
        # purchase created in the last 60 seconds.
        recent = _safe_rows(
            db,
            """
            SELECT id FROM marketplace_orders
            WHERE buyer_member_id = %s AND merchant_id = %s AND payment_option = %s
              AND order_status IN ('AWAITING_PAYMENT','FINANCING_PENDING')
              AND created_at > (CURRENT_TIMESTAMP - INTERVAL '60 seconds')
            LIMIT 1
            """,
            (buyer_id, product.get("merchant_id"), option),
        )
        if recent:
            raise HTTPException(
                status_code=409,
                detail="A similar purchase was just submitted. Please review My Purchases before retrying.",
            )

        ref = _gen_reference("MP-ORD")
        order_id = _write(
            db,
            """
            INSERT INTO marketplace_orders
                (order_reference, buyer_member_id, merchant_id, payment_option, subtotal,
                 deposit_amount, financing_amount, total_amount, payment_method, deposit_reference,
                 order_status, payment_status, financing_status, delivery_status,
                 delivery_address, buyer_note)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING', %s, %s)
            """,
            (
                ref, buyer_id, product.get("merchant_id"), option, subtotal,
                deposit, financing, total, payload.payment_method, payload.deposit_reference,
                order_status, payment_status, financing_status,
                payload.delivery_address, payload.buyer_note,
            ),
        )

        _write(
            db,
            """
            INSERT INTO marketplace_order_items
                (order_id, product_id, product_title, unit_of_measure, variation,
                 unit_price, quantity, line_total)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                order_id, product.get("id"), product.get("product_title"),
                product.get("unit_of_measure"), payload.variation,
                unit_price, quantity, subtotal,
            ),
        )

        # Payment intent record — recorded only, never auto-confirmed.
        if pay_amount > 0:
            _write(
                db,
                """
                INSERT INTO marketplace_payments
                    (order_id, member_id, payment_reference, amount, payment_type,
                     payment_method, status, note)
                VALUES (%s, %s, %s, %s, %s, %s, 'PENDING', %s)
                """,
                (
                    order_id, buyer_id,
                    payload.deposit_reference if pay_type == "DEPOSIT" else None,
                    pay_amount, pay_type, payload.payment_method,
                    "Recorded at purchase — pending confirmation.",
                ),
            )

        # Financing request (options B/C). The request is recorded, then
        # immediately routed into the EXISTING loan platform as a linked
        # MARKETPLACE_PURCHASE application (spec §11) so the cooperative's
        # officers review it through the existing loan approval interface.
        fin_ref = None
        loan_info = None
        if financing > 0:
            fin_ref = _gen_reference("MP-FIN")
            financing_id = _write(
                db,
                """
                INSERT INTO marketplace_purchase_financing
                    (order_id, member_id, financing_reference, financing_option, product_summary,
                     store_summary, total_purchase_value, member_deposit, financing_amount,
                     quantity, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'SUBMITTED')
                """,
                (
                    order_id, buyer_id, fin_ref, option, product.get("product_title"),
                    product.get("store_name"), total, deposit, financing, quantity,
                ),
            )
            try:
                loan_info = create_linked_marketplace_loan(
                    db,
                    order_id=order_id,
                    financing_id=financing_id,
                    member_id=buyer_id,
                    financing_amount=financing,
                    member_deposit=deposit,
                    total_purchase_value=total,
                    purchase_reference=ref,
                    product_summary=product.get("product_title"),
                    store_summary=product.get("store_name"),
                    purchase_quantity=quantity,
                    tenure_months=payload.tenure_months,
                )
                _write(
                    db,
                    "UPDATE marketplace_orders SET financing_status='UNDER_REVIEW', "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                    (order_id,),
                )
                financing_status = "UNDER_REVIEW"
            except Exception as e:
                # The financing request is preserved either way; the linked loan
                # can be originated later by a marketplace administrator. The
                # purchase itself must never fail because of financing routing.
                logger.warning(f"[MARKETPLACE] linked purchase-loan creation deferred: {e}")

        _record_order_status(order_id, None, order_status, user, "Purchase created.")
        _audit(
            user, "MARKETPLACE_ORDER_CREATED", order_id, None,
            {"order_reference": ref, "payment_option": option,
             "total_amount": float(total), "order_status": order_status},
            f"Purchase {ref} created ({PAYMENT_OPTION_LABELS.get(option)}).",
            resource_type="marketplace_order",
        )
        _notify_member(
            product.get("store_member_id"), "MARKETPLACE_ORDER",
            f"New Marketplace Order: {ref}",
            f"{user.get('full_name') or 'A cooperator'} ordered {quantity}x '{product.get('product_title')}' (NGN {float(total):,.2f}).",
            "INFO", "MARKETPLACE_ORDER", order_id,
        )
        _notify_member(
            user.get("id"), "MARKETPLACE_ORDER",
            f"Order Placed: {ref}",
            f"Your order for {quantity}x '{product.get('product_title')}' (NGN {float(total):,.2f}) has been recorded ({order_status}).",
            "SUCCESS", "MARKETPLACE_ORDER", order_id,
        )

        return {
            "status": "SUCCESS",
            "order_id": order_id,
            "order_reference": ref,
            "order_status": order_status,
            "payment_option": option,
            "payment_option_label": PAYMENT_OPTION_LABELS.get(option),
            "subtotal": float(subtotal),
            "deposit_amount": float(deposit),
            "financing_amount": float(financing),
            "total_amount": float(total),
            "financing_reference": fin_ref,
            "financing_status": financing_status,
            "loan_reference": (loan_info or {}).get("loan_reference"),
            "linked_loan_id": (loan_info or {}).get("loan_id"),
            "financing_mode": (loan_info or {}).get("financing_mode"),
            "message": "Purchase submitted. Track it under My Purchases.",
        }

    @router.get("/orders")
    def my_orders(
        order_status: Optional[str] = Query(None, alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        The signed-in member's purchases (My Purchases — spec §12), newest first,
        optionally filtered by order status.
        """
        _require_marketplace_view(user)
        buyer_id = user.get("id")
        if not isinstance(buyer_id, int):
            return {"orders": [], "count": 0}

        if _is_firestore(db):
            orders = db.fs.query_eq("marketplace_orders", "buyer_member_id", buyer_id, limit=200)
            if order_status and order_status.strip():
                allowed_st = {s.strip().upper() for s in order_status.split(",") if s.strip()}
                orders = [o for o in orders if str(o.get("status", "")).upper() in allowed_st]
            orders.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
            return {"orders": orders, "count": len(orders)}

        where = ["o.buyer_member_id = %s"]
        params: List[Any] = [buyer_id]
        if order_status and order_status.strip():
            statuses = [s.strip().upper() for s in order_status.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in ORDER_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown order status: {', '.join(unknown)}.")
            placeholders = ", ".join(["%s"] * len(statuses))
            where.append(f"o.order_status IN ({placeholders})")
            params.extend(statuses)

        rows = _safe_rows(
            db,
            f"""
            SELECT o.*, m.business_trading_name AS store_name,
                   i.product_title, i.product_id, i.quantity,
                   p.is_financing_eligible,
                   f.financing_reference, f.loan_application_reference
            FROM marketplace_orders o
            JOIN marketplace_merchants m ON m.id = o.merchant_id
            LEFT JOIN marketplace_order_items i ON i.order_id = o.id
            LEFT JOIN marketplace_products p ON p.id = i.product_id
            LEFT JOIN marketplace_purchase_financing f ON f.order_id = o.id
            WHERE {' AND '.join(where)}
            ORDER BY o.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {"orders": [_norm_order_row(r) for r in rows], "count": len(rows)}

    @router.get("/orders/{order_id}")
    def order_detail(order_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """
        Full purchase detail + timeline. Visible only to the buyer, the seller of
        record and marketplace administrators (spec §26).
        """
        _require_marketplace_view(user)
        row = _one(
            db,
            """
            SELECT o.*, m.business_trading_name AS store_name, m.contact_phone AS store_phone,
                   m.contact_email AS store_email, m.store_location
            FROM marketplace_orders o
            JOIN marketplace_merchants m ON m.id = o.merchant_id
            WHERE o.id = %s
            """,
            (order_id,),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Purchase not found.")

        buyer_id = user.get("id")
        is_buyer = row.get("buyer_member_id") == buyer_id
        seller = _my_store_row(user)
        is_seller = bool(seller and seller.get("id") == row.get("merchant_id"))
        if not (is_buyer or is_seller or _is_marketplace_admin(user)):
            raise HTTPException(status_code=404, detail="Purchase not found.")

        items = _safe_rows(
            db,
            """
            SELECT id, product_id, product_title, unit_of_measure, variation,
                   unit_price, quantity, line_total
            FROM marketplace_order_items
            WHERE order_id = %s
            ORDER BY id
            """,
            (order_id,),
        )
        history = _safe_rows(
            db,
            """
            SELECT id, old_status, new_status, changed_by_role, note, created_at
            FROM marketplace_order_status_history
            WHERE order_id = %s
            ORDER BY created_at, id
            """,
            (order_id,),
        )
        financing = _one(
            db,
            """
            SELECT id, financing_reference, financing_option, total_purchase_value,
                   member_deposit, financing_amount, status, loan_application_reference,
                   loan_id, application_date, decision_at, decision_note
            FROM marketplace_purchase_financing
            WHERE order_id = %s
            ORDER BY id DESC
            LIMIT 1
            """,
            (order_id,),
        )
        payments = _safe_rows(
            db,
            """
            SELECT id, payment_reference, amount, payment_type, payment_method,
                   status, confirmed_at, created_at
            FROM marketplace_payments
            WHERE order_id = %s
            ORDER BY id
            """,
            (order_id,),
        )

        # Linked loan-platform record (spec §11: the member tracks their
        # purchase-financing application from within the Marketplace).
        linked_loan = None
        if financing and financing.get("loan_id"):
            loan = _one(
                db,
                """
                SELECT id, loan_reference, status, current_approval_stage,
                       approval_level_percent, principal_amount, admin_cost_fee,
                       total_amount_payable, tenure_months, monthly_installment,
                       application_date, approval_date, decline_reason
                FROM loans WHERE id = %s
                """,
                (financing["loan_id"],),
            )
            if loan:
                linked_loan = {
                    **loan,
                    "principal_amount": float(loan.get("principal_amount") or 0),
                    "admin_cost_fee": float(loan.get("admin_cost_fee") or 0),
                    "total_amount_payable": float(loan.get("total_amount_payable") or 0),
                    "monthly_installment": float(loan.get("monthly_installment") or 0),
                    "stage_label": LOAN_STAGE_LABELS.get(
                        loan.get("current_approval_stage"), loan.get("current_approval_stage")
                    ),
                }

        order = _norm_order_row(row)
        order["delivery_address"] = row.get("delivery_address")
        order["buyer_note"] = row.get("buyer_note")
        order["store"] = {
            "id": row.get("merchant_id"),
            "business_trading_name": row.get("store_name"),
            "contact_phone": row.get("store_phone"),
            "contact_email": row.get("store_email"),
            "store_location": row.get("store_location"),
        }

        return {
            "order": order,
            "items": [
                {
                    **it,
                    "unit_price": float(it.get("unit_price") or 0),
                    "line_total": float(it.get("line_total") or 0),
                }
                for it in items
            ],
            "history": history,
            "financing": (
                {
                    **financing,
                    "total_purchase_value": float(financing.get("total_purchase_value") or 0),
                    "member_deposit": float(financing.get("member_deposit") or 0),
                    "financing_amount": float(financing.get("financing_amount") or 0),
                    "financing_option_label": PAYMENT_OPTION_LABELS.get(financing.get("financing_option")),
                }
                if financing
                else None
            ),
            "payments": [
                {**pm, "amount": float(pm.get("amount") or 0)} for pm in payments
            ],
            "linked_loan": linked_loan,
            "is_buyer": is_buyer,
        }

    @router.post("/orders/{order_id}/cancel")
    def cancel_order(
        order_id: int,
        payload: Optional[OrderCancelRequest] = None,
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        Cancel a purchase that has not yet progressed past payment/financing
        (spec §12). Only the buyer may cancel, and only while AWAITING_PAYMENT or
        FINANCING_PENDING. Any still-open financing request is cancelled with it.
        """
        _require_marketplace_view(user)
        buyer_id = user.get("id")
        order = _one(db, "SELECT * FROM marketplace_orders WHERE id = %s", (order_id,))
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if order.get("buyer_member_id") != buyer_id:
            raise HTTPException(status_code=403, detail="You can only cancel your own purchases.")
        if order.get("order_status") not in ("AWAITING_PAYMENT", "FINANCING_PENDING"):
            raise HTTPException(
                status_code=400,
                detail="This purchase can no longer be cancelled at its current stage.",
            )

        reason = payload.reason if payload else None
        _write(
            db,
            """
            UPDATE marketplace_orders
               SET order_status='CANCELLED', cancelled_at=CURRENT_TIMESTAMP,
                   cancelled_reason=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (reason, order_id),
        )
        _write(
            db,
            """
            UPDATE marketplace_purchase_financing
               SET status='CANCELLED', updated_at=CURRENT_TIMESTAMP
             WHERE order_id=%s AND status IN ('SUBMITTED','UNDER_REVIEW','PENDING_INFO')
            """,
            (order_id,),
        )
        _record_order_status(
            order_id, order.get("order_status"), "CANCELLED", user,
            reason or "Cancelled by buyer.",
        )
        _audit(
            user, "MARKETPLACE_ORDER_CANCELLED", order_id,
            {"order_status": order.get("order_status")}, {"order_status": "CANCELLED"},
            f"Purchase {order.get('order_reference')} cancelled.",
            resource_type="marketplace_order",
        )
        return {"status": "SUCCESS", "order_status": "CANCELLED", "message": "Purchase cancelled."}

    # =========================================================================
    # STAGE 5 — MARKETPLACE ADMIN SETTINGS + LOAN PLATFORM INTEGRATION
    # The marketplace administrator governs the charges, commissions, buyer
    # financing profit and financing mode; purchase financing itself flows
    # through the existing loan platform (spec §11, §16, §27).
    # =========================================================================

    @router.get("/admin/settings")
    def get_admin_settings(user: Dict[str, Any] = Depends(get_current_user)):
        """Current marketplace-admin settings with their editable metadata."""
        _require_admin(user)
        current = db.mp_get_settings() if _is_firestore(db) else get_marketplace_settings(db)
        items = []
        for key, spec in MARKETPLACE_SETTING_SPECS.items():
            value = current.get(key, DEFAULT_MARKETPLACE_SETTINGS.get(key))
            items.append(
                {
                    "setting_key": key,
                    "label": spec.get("label"),
                    "category": spec.get("category"),
                    "data_type": spec["data_type"],
                    "description": spec.get("description"),
                    "options": spec.get("options"),
                    "min": spec.get("min"),
                    "max": spec.get("max"),
                    "value": float(value) if isinstance(value, Decimal) else value,
                }
            )
        return {
            "settings": items,
            "financing_modes": [
                {"value": m, "label": FINANCING_MODE_LABELS.get(m, m)} for m in FINANCING_MODES
            ],
            "brand": MARKETPLACE_BRAND,
        }

    @router.put("/admin/settings")
    def update_admin_settings(
        payload: MarketplaceSettingsUpdateRequest,
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """Update marketplace-admin settings (validated, audited, never destructive)."""
        _require_admin(user)
        updates = payload.settings or {}
        if not updates:
            raise HTTPException(status_code=400, detail="No settings were provided.")
        unknown = [k for k in updates if k not in MARKETPLACE_SETTING_SPECS]
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown setting(s): {', '.join(unknown)}.")

        before = get_marketplace_settings(db)
        actor_name = user.get("full_name") or user.get("member_code") or "Marketplace Admin"

        for key, raw in updates.items():
            spec = MARKETPLACE_SETTING_SPECS[key]
            dtype = spec["data_type"]

            if dtype == "DECIMAL":
                try:
                    val = Decimal(str(raw))
                except Exception:
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must be a number.")
                if spec.get("min") is not None and val < Decimal(str(spec["min"])):
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must be at least {spec['min']}.")
                if spec.get("max") is not None and val > Decimal(str(spec["max"])):
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must not exceed {spec['max']}.")
                stored = f"{_money(val):.2f}"
            elif dtype == "INTEGER":
                try:
                    val = int(raw)
                except Exception:
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must be a whole number.")
                if spec.get("min") is not None and val < spec["min"]:
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must be at least {spec['min']}.")
                if spec.get("max") is not None and val > spec["max"]:
                    raise HTTPException(status_code=400, detail=f"{spec['label']} must not exceed {spec['max']}.")
                stored = str(val)
            elif dtype == "BOOLEAN":
                val = raw if isinstance(raw, bool) else str(raw).strip().lower() in ("1", "true", "yes", "on")
                stored = "true" if val else "false"
            else:  # TEXT
                val = str(raw).strip()
                options = spec.get("options")
                if options:
                    matched = next((o for o in options if o.upper() == val.upper()), None)
                    if not matched:
                        raise HTTPException(
                            status_code=400,
                            detail=f"{spec['label']} must be one of: {', '.join(options)}.",
                        )
                    val = matched
                stored = val

            _write(
                db,
                """
                INSERT INTO marketplace_settings
                    (setting_key, setting_value, data_type, category, description, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (setting_key) DO UPDATE
                    SET setting_value = EXCLUDED.setting_value,
                        updated_by = EXCLUDED.updated_by,
                        updated_at = CURRENT_TIMESTAMP
                """,
                (key, stored, dtype, spec.get("category"), spec.get("description"), actor_name),
            )

        after = get_marketplace_settings(db)
        _audit(
            user, "MARKETPLACE_SETTINGS_UPDATED", "settings",
            {k: (float(v) if isinstance(v, Decimal) else v) for k, v in before.items() if k in updates},
            {k: (float(v) if isinstance(v, Decimal) else v) for k, v in after.items() if k in updates},
            f"Updated marketplace settings: {', '.join(updates.keys())}.",
            resource_type="marketplace_settings",
        )
        return {
            "status": "SUCCESS",
            "settings": {k: (float(v) if isinstance(v, Decimal) else v) for k, v in after.items()},
            "message": "Marketplace settings updated.",
        }

    @router.get("/admin/financing")
    def admin_list_financing(
        status_filter: str = Query("", alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        Marketplace purchase-financing requests, newest first, so administrators
        can track applications alongside the existing loan review interface.
        """
        _require_admin(user)
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in FINANCING_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown financing status: {', '.join(unknown)}.")
            where.append(f"f.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT f.id, f.financing_reference, f.financing_option, f.financing_amount,
                   f.member_deposit, f.total_purchase_value, f.status, f.loan_id,
                   f.loan_application_reference, f.order_id, f.application_date,
                   o.order_reference, o.order_status, o.financing_status,
                   m.business_trading_name AS store_name
            FROM marketplace_purchase_financing f
            JOIN marketplace_orders o ON o.id = f.order_id
            JOIN marketplace_merchants m ON m.id = o.merchant_id
            {clause}
            ORDER BY f.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {
            "financing": [
                {
                    **r,
                    "financing_amount": float(r.get("financing_amount") or 0),
                    "member_deposit": float(r.get("member_deposit") or 0),
                    "total_purchase_value": float(r.get("total_purchase_value") or 0),
                    "financing_option_label": PAYMENT_OPTION_LABELS.get(r.get("financing_option")),
                }
                for r in rows
            ],
            "count": len(rows),
        }

    @router.post("/admin/financing/{financing_id}/sync")
    def admin_sync_financing(financing_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """
        Pull the latest state of a linked loan back into its marketplace
        financing request and purchase (spec §11). Safe to call repeatedly.
        """
        _require_admin(user)
        fin = _one(
            db,
            "SELECT id, loan_id FROM marketplace_purchase_financing WHERE id = %s",
            (financing_id,),
        )
        if not fin:
            raise HTTPException(status_code=404, detail="Financing request not found.")
        if not fin.get("loan_id"):
            raise HTTPException(
                status_code=400,
                detail="This financing request is not yet linked to a loan-platform record.",
            )
        result = sync_marketplace_financing_for_loan(db, fin["loan_id"])
        _audit(
            user, "MARKETPLACE_FINANCING_SYNCED", financing_id,
            {"loan_id": fin["loan_id"]}, result,
            f"Synced marketplace financing {financing_id} with its loan-platform record.",
            resource_type="marketplace_financing",
        )
        return {"status": "SUCCESS", "result": result}

    # =========================================================================
    # STAGE 6 — SELLER FULFILMENT, BUYER CONFIRMATION, DISPUTES & SETTLEMENT
    # (spec §13–§15). Settlement REUSES the platform's existing double-entry
    # General Ledger (wbmf_db._post_journal_entry_with_cursor) and member ledger
    # — there is no parallel accounting engine. Nothing is auto-transferred when
    # an order is merely marked Delivered: funds move only when an authorised
    # officer settles a buyer-confirmed order.
    # =========================================================================

    # --- shared helpers -----------------------------------------------------

    def _order_with_store(order_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a purchase together with its store (incl. the seller member id)."""
        return _one(
            db,
            """
            SELECT o.*, m.business_trading_name AS store_name, m.member_id AS seller_member_id,
                   m.contact_phone AS store_phone, m.contact_email AS store_email
            FROM marketplace_orders o
            JOIN marketplace_merchants m ON m.id = o.merchant_id
            WHERE o.id = %s
            """,
            (order_id,),
        )

    def _seller_owns(order: Dict[str, Any], user: Dict[str, Any]) -> bool:
        store = _my_store_row(user)
        return bool(store and store.get("id") == order.get("merchant_id"))

    def _notify_member(member_id, category, title, message, severity="INFO", ref_type=None, ref_id=None):
        if not isinstance(member_id, int):
            return
        if hasattr(db, "create_notification"):
            try:
                db.create_notification(
                    recipient_type="MEMBER",
                    recipient_id=member_id,
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    reference_type=ref_type,
                    reference_id=str(ref_id) if ref_id is not None else None,
                    action_route="marketplace",
                )
                dispatch_notification_email(
                    db=db,
                    recipient_type="MEMBER",
                    recipient_id=member_id,
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    action_route="marketplace",
                )
                return
            except Exception as e:
                logger.warning(f"[MARKETPLACE NOTIFY MEMBER] {e}")
        _write(
            db,
            """
            INSERT INTO system_notifications
                (recipient_type, recipient_id, category, title, message, severity, reference_type, reference_id)
            VALUES ('MEMBER', %s, %s, %s, %s, %s, %s, %s)
            """,
            (member_id, category, title, message, severity, ref_type,
             str(ref_id) if ref_id is not None else None),
        )

    def _notify_admins(category, title, message, severity="INFO", ref_type=None, ref_id=None):
        if hasattr(db, "create_notification"):
            try:
                db.create_notification(
                    recipient_type="EXCO",
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    target_roles=["GENERAL_SECRETARY", "PRESIDENT", "TREASURER", "FINANCIAL_SECRETARY"],
                    reference_type=ref_type,
                    reference_id=str(ref_id) if ref_id is not None else None,
                    action_route="executive",
                )
                dispatch_notification_email(
                    db=db,
                    recipient_type="EXCO",
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    target_roles=["GENERAL_SECRETARY", "PRESIDENT", "TREASURER", "FINANCIAL_SECRETARY"],
                    action_route="executive",
                )
                return
            except Exception as e:
                logger.warning(f"[MARKETPLACE NOTIFY ADMINS] {e}")
        _write(
            db,
            """
            INSERT INTO system_notifications
                (recipient_type, category, title, message, severity, reference_type, reference_id)
            VALUES ('ALL_ADMIN', %s, %s, %s, %s, %s, %s)
            """,
            (category, title, message, severity, ref_type,
             str(ref_id) if ref_id is not None else None),
        )

    def _notify_all_members(category, title, message, severity="INFO", ref_type=None, ref_id=None, exclude_member_id=None):
        if hasattr(db, "create_notification"):
            try:
                db.create_notification(
                    recipient_type="ALL_MEMBERS",
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    reference_type=ref_type,
                    reference_id=str(ref_id) if ref_id is not None else None,
                    action_route="marketplace",
                    exclude_member_id=exclude_member_id,
                )
                dispatch_notification_email(
                    db=db,
                    recipient_type="ALL_MEMBERS",
                    category=category,
                    title=title,
                    message=message,
                    severity=severity,
                    action_route="marketplace",
                    exclude_member_id=exclude_member_id,
                )
                return
            except Exception as e:
                logger.warning(f"[MARKETPLACE NOTIFY ALL MEMBERS] {e}")

    def _compute_settlement_amounts(order: Dict[str, Any]) -> Dict[str, Any]:
        """Seller payable = order total less the marketplace-admin sales commission."""
        settings = get_marketplace_settings(db)
        gross = _money(order.get("total_amount"))
        pct = _money(settings.get("sales_commission_percent") or 0)
        commission = _money(gross * pct / Decimal("100"))
        other = Decimal("0.00")
        net = _money(gross - commission - other)
        return {
            "gross": gross,
            "commission_percent": pct,
            "commission": commission,
            "other_charges": other,
            "net": net,
        }

    def _norm_settlement(row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": row.get("id"),
            "settlement_reference": row.get("settlement_reference"),
            "order_id": row.get("order_id"),
            "order_reference": row.get("order_reference"),
            "store_name": row.get("store_name"),
            "seller_member_id": row.get("seller_member_id"),
            "gross_amount": float(row.get("gross_amount") or 0),
            "commission_percent": float(row.get("commission_percent") or 0),
            "commission_amount": float(row.get("commission_amount") or 0),
            "other_charges": float(row.get("other_charges") or 0),
            "net_amount": float(row.get("net_amount") or 0),
            "status": row.get("status"),
            "status_label": SETTLEMENT_STATUS_LABELS.get(row.get("status"), row.get("status")),
            "journal_entry_number": row.get("journal_entry_number"),
            "reversal_journal_entry_number": row.get("reversal_journal_entry_number"),
            "settled_at": row.get("settled_at"),
            "failure_reason": row.get("failure_reason"),
            "admin_note": row.get("admin_note"),
            "created_at": row.get("created_at"),
        }

    def _norm_delivery(row: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": row.get("id"),
            "delivery_reference": row.get("delivery_reference"),
            "order_id": row.get("order_id"),
            "order_reference": row.get("order_reference"),
            "store_name": row.get("store_name"),
            "carrier": row.get("carrier"),
            "tracking_number": row.get("tracking_number"),
            "delivery_address": row.get("delivery_address"),
            "delivery_note": row.get("delivery_note"),
            "evidence_urls": _decode_json(row.get("evidence_urls")),
            "status": row.get("status"),
            "shipped_at": row.get("shipped_at"),
            "delivered_at": row.get("delivered_at"),
            "confirmed_at": row.get("confirmed_at"),
            "confirmed_by": row.get("confirmed_by"),
            "confirmation_note": row.get("confirmation_note"),
            "created_at": row.get("created_at"),
        }

    def _ensure_delivery(order: Dict[str, Any], seller_member_id, created_by) -> Dict[str, Any]:
        existing = _one(
            db,
            "SELECT * FROM marketplace_deliveries WHERE order_id = %s ORDER BY id DESC LIMIT 1",
            (order["id"],),
        )
        if existing:
            return existing
        ref = _gen_reference("MP-DLV")
        delivery_id = _write(
            db,
            """
            INSERT INTO marketplace_deliveries
                (delivery_reference, order_id, merchant_id, seller_member_id, status,
                 delivery_address, created_by)
            VALUES (%s, %s, %s, %s, 'PREPARING', %s, %s)
            """,
            (ref, order["id"], order.get("merchant_id"), seller_member_id,
             order.get("delivery_address"), created_by),
        )
        return _one(db, "SELECT * FROM marketplace_deliveries WHERE id = %s", (delivery_id,))

    def _ensure_settlement(order: Dict[str, Any], status: str = "AWAITING_BUYER_CONFIRMATION",
                           seller_member_id=None) -> Dict[str, Any]:
        existing = _one(
            db,
            "SELECT * FROM marketplace_settlements WHERE order_id = %s ORDER BY id DESC LIMIT 1",
            (order["id"],),
        )
        if existing:
            if status and existing.get("status") != status:
                _write(
                    db,
                    "UPDATE marketplace_settlements SET status = %s, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
                    (status, existing["id"]),
                )
                existing["status"] = status
            return existing

        amounts = _compute_settlement_amounts(order)
        ref = _gen_reference("MP-SET")
        settlement_id = _write(
            db,
            """
            INSERT INTO marketplace_settlements
                (settlement_reference, order_id, merchant_id, seller_member_id,
                 gross_amount, commission_percent, commission_amount, other_charges,
                 net_amount, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (ref, order["id"], order.get("merchant_id"), seller_member_id,
             amounts["gross"], amounts["commission_percent"], amounts["commission"],
             amounts["other_charges"], amounts["net"], status),
        )
        return _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))

    # --- SELLER DASHBOARD & ORDER MANAGEMENT (spec §13) ---------------------

    @router.get("/seller/orders")
    def seller_dashboard(
        order_status: str = Query("", alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        The signed-in seller's store dashboard: aggregate counters and the orders
        received by their store (spec §13). A seller only ever sees their own
        store's orders.
        """
        _require_marketplace_view(user)
        store = _my_store_row(user)
        if not store:
            raise HTTPException(status_code=404, detail="You do not have a store.")
        store_id = store["id"]

        where = ["o.merchant_id = %s"]
        params: List[Any] = [store_id]
        if order_status and order_status.strip():
            statuses = [s.strip().upper() for s in order_status.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in ORDER_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown order status: {', '.join(unknown)}.")
            where.append(f"o.order_status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)

        orders = _safe_rows(
            db,
            f"""
            SELECT o.*, i.product_title, i.quantity,
                   b.first_name AS buyer_first_name, b.last_name AS buyer_last_name,
                   b.member_code AS buyer_member_code
            FROM marketplace_orders o
            LEFT JOIN marketplace_order_items i ON i.order_id = o.id
            LEFT JOIN members b ON b.id = o.buyer_member_id
            WHERE {' AND '.join(where)}
            ORDER BY o.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )

        listing_rows = _safe_rows(
            db,
            "SELECT listing_status, COUNT(*) AS c FROM marketplace_products WHERE merchant_id = %s GROUP BY listing_status",
            (store_id,),
        )
        listing_counts = {r.get("listing_status"): int(r.get("c") or 0) for r in listing_rows}
        order_counts = _safe_rows(
            db,
            "SELECT order_status, COUNT(*) AS c, COALESCE(SUM(total_amount),0) AS amt "
            "FROM marketplace_orders WHERE merchant_id = %s GROUP BY order_status",
            (store_id,),
        )
        counts = {r.get("order_status"): int(r.get("c") or 0) for r in order_counts}
        revenue = sum(float(r.get("amt") or 0) for r in order_counts
                      if r.get("order_status") in ("COMPLETED",))
        pending_settlements = _one(
            db,
            "SELECT COUNT(*) AS c FROM marketplace_settlements WHERE merchant_id = %s "
            "AND status IN ('AWAITING_BUYER_CONFIRMATION','PENDING_SETTLEMENT','SETTLEMENT_PROCESSING','DISPUTED')",
            (store_id,),
        )
        product_performance = _safe_rows(
            db,
            """
            SELECT i.product_title,
                   SUM(i.quantity) AS units_sold,
                   COALESCE(SUM(i.line_total),0) AS revenue
            FROM marketplace_order_items i
            JOIN marketplace_orders o ON o.id = i.order_id
            WHERE o.merchant_id = %s AND o.order_status = 'COMPLETED'
            GROUP BY i.product_title
            ORDER BY revenue DESC
            LIMIT 10
            """,
            (store_id,),
        )

        return {
            "store": {"id": store_id, "business_trading_name": store.get("business_trading_name"),
                      "status": store.get("status")},
            "stats": {
                "total_listings": sum(listing_counts.values()),
                "published_products": listing_counts.get("PUBLISHED", 0),
                "draft_listings": listing_counts.get("DRAFT", 0),
                "pending_orders": counts.get("FINANCING_PENDING", 0) + counts.get("AWAITING_PAYMENT", 0),
                "approved_orders": counts.get("APPROVED", 0),
                "orders_awaiting_delivery": counts.get("AWAITING_DELIVERY", 0) + counts.get("PROCESSING", 0),
                "completed_sales": counts.get("COMPLETED", 0),
                "cancelled_orders": counts.get("CANCELLED", 0),
                "sales_revenue": revenue,
                "pending_settlements": int((pending_settlements or {}).get("c") or 0),
            },
            "product_performance": [
                {"product_title": p.get("product_title"), "units_sold": int(p.get("units_sold") or 0),
                 "revenue": float(p.get("revenue") or 0)}
                for p in product_performance
            ],
            "orders": [
                {
                    **_norm_order_row(o),
                    "buyer_name": " ".join(
                        x for x in [o.get("buyer_first_name"), o.get("buyer_last_name")] if x
                    ) or o.get("buyer_member_code"),
                }
                for o in orders
            ],
            "count": len(orders),
        }

    @router.post("/orders/{order_id}/seller/accept")
    def seller_accept_order(order_id: int, payload: Optional[SellerDecisionRequest] = None,
                            user: Dict[str, Any] = Depends(get_current_user)):
        """Accept a paid/approved order and begin fulfilment (spec §13)."""
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if not _seller_owns(order, user):
            raise HTTPException(status_code=403, detail="You can only manage orders for your own store.")
        if order.get("order_status") not in ("APPROVED", "PROCESSING"):
            raise HTTPException(
                status_code=400,
                detail="This order can only be accepted after payment/financing is approved.",
            )
        _ensure_delivery(order, order.get("seller_member_id"), user.get("id") or order.get("seller_member_id"))
        _write(
            db,
            "UPDATE marketplace_orders SET order_status='AWAITING_DELIVERY', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (order_id,),
        )
        _record_order_status(order_id, order.get("order_status"), "AWAITING_DELIVERY", user,
                             (payload.reason if payload else None) or "Order accepted by seller.")
        _notify_member(
            order.get("buyer_member_id"), "MARKETPLACE_ORDER",
            f"Order accepted: {order.get('order_reference')}",
            f"{order.get('store_name')} has accepted your order and is preparing it for delivery.",
            "INFO", "MARKETPLACE_ORDER", order_id,
        )
        _audit(user, "MARKETPLACE_ORDER_ACCEPTED", order_id,
               {"order_status": order.get("order_status")}, {"order_status": "AWAITING_DELIVERY"},
               f"Seller accepted order {order.get('order_reference')}.",
               resource_type="marketplace_order")
        return {"status": "SUCCESS", "order_status": "AWAITING_DELIVERY",
                "message": "Order accepted. You can now provide delivery details."}

    @router.post("/orders/{order_id}/seller/reject")
    def seller_reject_order(order_id: int, payload: Optional[SellerDecisionRequest] = None,
                            user: Dict[str, Any] = Depends(get_current_user)):
        """Reject an order before delivery (spec §13); the reason is required."""
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if not _seller_owns(order, user):
            raise HTTPException(status_code=403, detail="You can only manage orders for your own store.")
        if order.get("order_status") not in ("APPROVED", "PROCESSING", "AWAITING_DELIVERY"):
            raise HTTPException(status_code=400, detail="This order can no longer be rejected at its current stage.")
        reason = (payload.reason if payload else None) or ""
        if not reason.strip():
            raise HTTPException(status_code=400, detail="A reason is required to reject an order.")

        _write(
            db,
            """
            UPDATE marketplace_orders
               SET order_status='CANCELLED', cancelled_at=CURRENT_TIMESTAMP,
                   cancelled_reason=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (f"Rejected by seller: {reason}", order_id),
        )
        _write(
            db,
            "UPDATE marketplace_deliveries SET status='CANCELLED', updated_at=CURRENT_TIMESTAMP WHERE order_id=%s",
            (order_id,),
        )
        _record_order_status(order_id, order.get("order_status"), "CANCELLED", user,
                             f"Rejected by seller: {reason}")
        _notify_member(
            order.get("buyer_member_id"), "MARKETPLACE_ORDER",
            f"Order rejected: {order.get('order_reference')}",
            f"{order.get('store_name')} could not fulfil your order. Reason: {reason}",
            "WARNING", "MARKETPLACE_ORDER", order_id,
        )
        _notify_admins(
            "MARKETPLACE_ORDER",
            f"Order rejected by seller: {order.get('order_reference')}",
            f"Seller {order.get('store_name')} rejected order {order.get('order_reference')}. Reason: {reason}",
            "WARNING", "MARKETPLACE_ORDER", order_id,
        )
        _audit(user, "MARKETPLACE_ORDER_REJECTED", order_id,
               {"order_status": order.get("order_status")}, {"order_status": "CANCELLED", "reason": reason},
               f"Seller rejected order {order.get('order_reference')}.",
               resource_type="marketplace_order")
        return {"status": "SUCCESS", "order_status": "CANCELLED", "message": "Order rejected."}

    @router.post("/orders/{order_id}/seller/availability")
    def seller_confirm_availability(order_id: int, payload: Optional[SellerDecisionRequest] = None,
                                    user: Dict[str, Any] = Depends(get_current_user)):
        """Seller confirms the product is available, recording a timeline note (spec §13)."""
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if not _seller_owns(order, user):
            raise HTTPException(status_code=403, detail="You can only manage orders for your own store.")
        note = (payload.reason if payload else None) or "Product availability confirmed by seller."
        _record_order_status(order_id, order.get("order_status"), order.get("order_status"), user, note)
        _audit(user, "MARKETPLACE_AVAILABILITY_CONFIRMED", order_id, None, {"note": note},
               f"Seller confirmed availability for order {order.get('order_reference')}.",
               resource_type="marketplace_order")
        return {"status": "SUCCESS", "message": "Availability confirmed."}

    @router.post("/orders/{order_id}/delivery")
    def seller_update_delivery(order_id: int, payload: DeliveryUpdateRequest,
                               user: Dict[str, Any] = Depends(get_current_user)):
        """
        Seller provides/updates delivery details, moves the fulfilment status
        (PREPARING → SHIPPED → DELIVERED) and attaches delivery evidence
        (spec §13/§14). A Delivered order notifies the buyer to confirm.
        """
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if not _seller_owns(order, user):
            raise HTTPException(status_code=403, detail="You can only manage orders for your own store.")
        if order.get("order_status") in ("CANCELLED", "COMPLETED"):
            raise HTTPException(status_code=400, detail="This order is closed for delivery updates.")

        delivery = _ensure_delivery(order, order.get("seller_member_id"), user.get("id") or order.get("seller_member_id"))
        new_status = (payload.status or "").strip().upper() or delivery.get("status") or "PREPARING"
        if new_status not in SELLER_SETTABLE_DELIVERY_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Delivery status must be one of: {', '.join(SELLER_SETTABLE_DELIVERY_STATUSES)}.",
            )

        evidence = payload.evidence_urls
        evidence_json = _json_param(evidence) if evidence is not None else None
        _write(
            db,
            """
            UPDATE marketplace_deliveries
               SET status = %s,
                   carrier = COALESCE(%s, carrier),
                   tracking_number = COALESCE(%s, tracking_number),
                   delivery_address = COALESCE(%s, delivery_address),
                   delivery_note = COALESCE(%s, delivery_note),
                   evidence_urls = COALESCE(%s::jsonb, evidence_urls),
                   shipped_at = CASE WHEN %s = 'SHIPPED' AND shipped_at IS NULL
                                     THEN CURRENT_TIMESTAMP ELSE shipped_at END,
                   delivered_at = CASE WHEN %s = 'DELIVERED' AND delivered_at IS NULL
                                       THEN CURRENT_TIMESTAMP ELSE delivered_at END,
                   updated_at = CURRENT_TIMESTAMP
             WHERE id = %s
            """,
            (new_status, payload.carrier, payload.tracking_number, payload.delivery_address,
             payload.delivery_note, evidence_json, new_status, new_status, delivery["id"]),
        )

        old_order_status = order.get("order_status")
        if new_status == "DELIVERED" and old_order_status != "DELIVERED":
            _write(
                db,
                "UPDATE marketplace_orders SET order_status='DELIVERED', delivery_status='DELIVERED', "
                "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (order_id,),
            )
            _record_order_status(order_id, old_order_status, "DELIVERED", user, "Marked delivered by seller.")
            _notify_member(
                order.get("buyer_member_id"), "MARKETPLACE_DELIVERY",
                f"Delivered: {order.get('order_reference')}",
                f"{order.get('store_name')} has marked your order as delivered. "
                f"Please confirm receipt in the Marketplace.",
                "INFO", "MARKETPLACE_ORDER", order_id,
            )
        elif new_status == "SHIPPED":
            _write(
                db,
                "UPDATE marketplace_orders SET delivery_status='SHIPPED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (order_id,),
            )

        updated = _one(db, "SELECT * FROM marketplace_deliveries WHERE id = %s", (delivery["id"],))
        _audit(user, "MARKETPLACE_DELIVERY_UPDATED", order_id,
               {"delivery_status": delivery.get("status")}, {"delivery_status": new_status},
               f"Delivery for order {order.get('order_reference')} set to {new_status}.",
               resource_type="marketplace_delivery")
        return {"status": "SUCCESS", "delivery": _norm_delivery({**updated, "order_reference": order.get("order_reference")}),
                "message": f"Delivery updated to {new_status}."}

    @router.get("/orders/{order_id}/delivery")
    def order_delivery_detail(order_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """Delivery/fulfilment record for a purchase (buyer, seller or admin)."""
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        is_buyer = order.get("buyer_member_id") == user.get("id")
        if not (is_buyer or _seller_owns(order, user) or _is_marketplace_admin(user)):
            raise HTTPException(status_code=404, detail="Purchase not found.")
        delivery = _one(
            db,
            "SELECT * FROM marketplace_deliveries WHERE order_id = %s ORDER BY id DESC LIMIT 1",
            (order_id,),
        )
        return {"delivery": _norm_delivery({**(delivery or {}), "order_reference": order.get("order_reference")})
                if delivery else None}

    # --- BUYER CONFIRMATION & DISPUTES (spec §14/§15) -----------------------

    @router.post("/orders/{order_id}/confirm-delivery")
    def buyer_confirm_delivery(order_id: int, payload: Optional[BuyerConfirmRequest] = None,
                               user: Dict[str, Any] = Depends(get_current_user)):
        """
        The buyer confirms receipt of the goods/service (spec §14). This completes
        the order and opens the seller settlement (Pending Settlement) — funds are
        NOT moved automatically; an authorised officer settles them.
        """
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if order.get("buyer_member_id") != user.get("id"):
            raise HTTPException(status_code=403, detail="Only the buyer can confirm receipt.")
        if order.get("order_status") == "COMPLETED":
            existing = _one(db, "SELECT * FROM marketplace_settlements WHERE order_id=%s ORDER BY id DESC LIMIT 1", (order_id,))
            return {"status": "SUCCESS", "order_status": "COMPLETED",
                    "settlement": _norm_settlement(existing) if existing else None,
                    "message": "Receipt was already confirmed."}
        if order.get("order_status") not in ("AWAITING_DELIVERY", "DELIVERED"):
            raise HTTPException(
                status_code=400,
                detail="Receipt can only be confirmed once the order is awaiting delivery or delivered.",
            )

        note = (payload.comments if payload else None)
        evidence = payload.evidence_urls if payload else None
        delivery = _one(db, "SELECT * FROM marketplace_deliveries WHERE order_id=%s ORDER BY id DESC LIMIT 1", (order_id,))
        if delivery:
            _write(
                db,
                """
                UPDATE marketplace_deliveries
                   SET status='CONFIRMED', confirmed_at=CURRENT_TIMESTAMP, confirmed_by=%s,
                       confirmation_note=%s,
                       evidence_urls = COALESCE(%s::jsonb, evidence_urls),
                       updated_at=CURRENT_TIMESTAMP
                 WHERE id=%s
                """,
                (user.get("id"), note, _json_param(evidence) if evidence is not None else None, delivery["id"]),
            )
        else:
            ref = _gen_reference("MP-DLV")
            _write(
                db,
                """
                INSERT INTO marketplace_deliveries
                    (delivery_reference, order_id, merchant_id, seller_member_id, status,
                     confirmed_at, confirmed_by, confirmation_note, evidence_urls)
                VALUES (%s, %s, %s, %s, 'CONFIRMED', CURRENT_TIMESTAMP, %s, %s, %s::jsonb)
                """,
                (ref, order_id, order.get("merchant_id"), order.get("seller_member_id"),
                 user.get("id"), note, _json_param(evidence or [])),
            )

        _write(
            db,
            """
            UPDATE marketplace_orders
               SET order_status='COMPLETED', delivery_status='CONFIRMED', updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (order_id,),
        )
        settlement = _ensure_settlement(order, status="PENDING_SETTLEMENT",
                                        seller_member_id=order.get("seller_member_id"))
        _record_order_status(order_id, order.get("order_status"), "COMPLETED", user,
                             note or "Receipt confirmed by buyer.")
        _notify_member(
            order.get("seller_member_id"), "MARKETPLACE_SETTLEMENT",
            f"Buyer confirmed receipt: {order.get('order_reference')}",
            f"The buyer confirmed receipt of order {order.get('order_reference')}. "
            f"A settlement of NGN {float(settlement.get('net_amount') or 0):,.2f} is pending.",
            "INFO", "MARKETPLACE_SETTLEMENT", settlement.get("id"),
        )
        _notify_admins(
            "MARKETPLACE_SETTLEMENT",
            f"Settlement pending: {order.get('order_reference')}",
            f"Order {order.get('order_reference')} was confirmed by the buyer. "
            f"Seller settlement of NGN {float(settlement.get('net_amount') or 0):,.2f} is ready for processing.",
            "INFO", "MARKETPLACE_SETTLEMENT", settlement.get("id"),
        )
        _audit(user, "MARKETPLACE_RECEIPT_CONFIRMED", order_id,
               {"order_status": order.get("order_status")}, {"order_status": "COMPLETED"},
               f"Buyer confirmed receipt for order {order.get('order_reference')}.",
               resource_type="marketplace_order")
        return {"status": "SUCCESS", "order_status": "COMPLETED",
                "settlement": _norm_settlement(settlement),
                "message": "Receipt confirmed. The seller settlement is now pending."}

    @router.post("/orders/{order_id}/dispute")
    def raise_dispute(order_id: int, payload: DisputeCreateRequest,
                      user: Dict[str, Any] = Depends(get_current_user)):
        """
        The buyer or seller raises a dispute over a purchase (spec §15). The order
        and its settlement (if any) are marked Disputed pending investigation.
        """
        _require_marketplace_view(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        is_buyer = order.get("buyer_member_id") == user.get("id")
        is_seller = _seller_owns(order, user)
        if not (is_buyer or is_seller):
            raise HTTPException(status_code=403, detail="Only the buyer or seller can raise a dispute.")
        if order.get("order_status") in ("CANCELLED",):
            raise HTTPException(status_code=400, detail="A cancelled order cannot be disputed.")

        category = (payload.reason_category or "OTHER").strip().upper()
        if category not in DISPUTE_REASON_CATEGORIES:
            raise HTTPException(
                status_code=400,
                detail=f"Reason must be one of: {', '.join(DISPUTE_REASON_CATEGORIES)}.",
            )
        settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE order_id=%s ORDER BY id DESC LIMIT 1", (order_id,))
        ref = _gen_reference("MP-DSP")
        dispute_id = _write(
            db,
            """
            INSERT INTO marketplace_disputes
                (dispute_reference, order_id, settlement_id, raised_by, raised_by_role,
                 reason_category, description, evidence_urls, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, 'OPEN')
            """,
            (ref, order_id, (settlement or {}).get("id"), user.get("id"),
             "BUYER" if is_buyer else "SELLER", category, payload.description,
             _json_param(payload.evidence_urls or [])),
        )
        _write(
            db,
            "UPDATE marketplace_orders SET order_status='DISPUTED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (order_id,),
        )
        if settlement and settlement.get("status") not in ("SETTLED", "REVERSED"):
            _write(
                db,
                "UPDATE marketplace_settlements SET status='DISPUTED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (settlement["id"],),
            )
        _record_order_status(order_id, order.get("order_status"), "DISPUTED", user,
                             f"Dispute raised ({DISPUTE_REASON_LABELS.get(category, category)}).")
        _notify_admins(
            "MARKETPLACE_DISPUTE",
            f"Dispute raised: {order.get('order_reference')}",
            f"A {'buyer' if is_buyer else 'seller'} raised a dispute on order "
            f"{order.get('order_reference')}: {DISPUTE_REASON_LABELS.get(category, category)}.",
            "WARNING", "MARKETPLACE_DISPUTE", dispute_id,
        )
        _audit(user, "MARKETPLACE_DISPUTE_RAISED", order_id, None,
               {"dispute_reference": ref, "reason_category": category},
               f"Dispute {ref} raised on order {order.get('order_reference')}.",
               resource_type="marketplace_dispute")
        return {"status": "SUCCESS", "dispute_reference": ref, "dispute_id": dispute_id,
                "order_status": "DISPUTED", "message": "Dispute submitted for investigation."}

    # --- ADMIN: FULFILMENT, SETTLEMENT & DISPUTE MONITORING (spec §16) -------

    @router.post("/admin/orders/{order_id}/confirm-payment")
    def admin_confirm_payment(order_id: int, payload: Optional[SettlementActionRequest] = None,
                              user: Dict[str, Any] = Depends(get_current_user)):
        """
        Administrator confirms that the buyer's payment/financing conditions are
        satisfied, advancing the order to Approved so the seller can fulfil it
        (spec §14 step 1: notify the seller).
        """
        _require_admin(user)
        order = _order_with_store(order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Purchase not found.")
        if order.get("order_status") not in ("AWAITING_PAYMENT", "FINANCING_PENDING", "APPROVED"):
            raise HTTPException(status_code=400, detail="This purchase is already past the payment stage.")
        _write(
            db,
            "UPDATE marketplace_orders SET order_status='APPROVED', payment_status='PAID', "
            "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (order_id,),
        )
        _write(
            db,
            "UPDATE marketplace_payments SET status='CONFIRMED', confirmed_at=CURRENT_TIMESTAMP, "
            "recorded_by=%s, updated_at=CURRENT_TIMESTAMP WHERE order_id=%s AND status='PENDING'",
            (user.get("id"), order_id),
        )
        # Post balanced GL entry for buyer cash/deposit inflow into Marketplace Clearing (GL 1050)
        fin_amt = _money(order.get("financing_amount") or 0)
        cash_amt = _money(order.get("deposit_amount") or 0) if fin_amt > 0 else _money(order.get("total_amount") or 0)
        pay_ref_gl = f"MP-PAY-{order.get('order_reference')}"
        if cash_amt > 0 and _is_firestore(db):
            try:
                _mp_post_gl_firestore(
                    db,
                    source_reference=pay_ref_gl,
                    narration=f"Marketplace buyer payment confirmed ({order.get('order_reference')})",
                    lines=[
                        {"account_code": "1010", "line_type": "DEBIT", "amount": cash_amt, "memo": f"Buyer cash inflow ({order.get('order_reference')})"},
                        {"account_code": MARKETPLACE_CLEARING_GL, "line_type": "CREDIT", "amount": cash_amt, "memo": f"Marketplace Clearing funded ({order.get('order_reference')})"},
                    ],
                    officer_id=user.get("id"),
                )
            except Exception as gl_err:
                logger.warning(f"[MARKETPLACE] Firestore GL 1010/1050 post failed for order {order_id}: {gl_err}")
        elif cash_amt > 0 and not _one(db, "SELECT id FROM journal_entries WHERE source_reference=%s AND status='POSTED' LIMIT 1", (pay_ref_gl,)):
            conn_gl = db.get_connection()
            cur_gl = conn_gl.cursor(dictionary=True)
            try:
                officer_clean = db._clean_officer_id(user.get("id")) if hasattr(db, "_clean_officer_id") else 1
                db._post_journal_entry_with_cursor(
                    cursor=cur_gl,
                    entry_date=datetime.date.today(),
                    source_module="MARKETPLACE_SETTLEMENT",
                    source_reference=pay_ref_gl,
                    narration=f"Marketplace buyer payment confirmed ({order.get('order_reference')})",
                    lines=[
                        {"account_code": "1010", "line_type": "DEBIT", "amount": cash_amt, "memo": f"Buyer cash inflow ({order.get('order_reference')})"},
                        {"account_code": MARKETPLACE_CLEARING_GL, "line_type": "CREDIT", "amount": cash_amt, "memo": f"Marketplace Clearing funded ({order.get('order_reference')})"},
                    ],
                    created_by=officer_clean,
                    approved_by=officer_clean,
                    status="POSTED",
                )
                conn_gl.commit()
            except Exception as gl_err:
                conn_gl.rollback()
                logger.warning(f"[MARKETPLACE] GL 1010/1050 post failed for order {order_id}: {gl_err}")
            finally:
                cur_gl.close()
                conn_gl.close()
        _record_order_status(order_id, order.get("order_status"), "APPROVED", user,
                             (payload.admin_note if payload else None) or "Payment/financing verified by administrator.")
        _notify_member(
            order.get("seller_member_id"), "MARKETPLACE_ORDER",
            f"New paid order: {order.get('order_reference')}",
            f"You have a new order ({order.get('order_reference')}) for NGN "
            f"{float(order.get('total_amount') or 0):,.2f}. Please review and fulfil it.",
            "INFO", "MARKETPLACE_ORDER", order_id,
        )
        _notify_member(
            order.get("buyer_member_id"), "MARKETPLACE_ORDER",
            f"Payment verified: {order.get('order_reference')}",
            f"Your payment for order {order.get('order_reference')} has been verified. "
            f"The seller has been notified to fulfil it.",
            "INFO", "MARKETPLACE_ORDER", order_id,
        )
        _audit(user, "MARKETPLACE_PAYMENT_CONFIRMED", order_id,
               {"order_status": order.get("order_status")}, {"order_status": "APPROVED"},
               f"Payment confirmed for order {order.get('order_reference')}.",
               resource_type="marketplace_order")
        return {"status": "SUCCESS", "order_status": "APPROVED", "message": "Payment confirmed; seller notified."}

    @router.get("/admin/deliveries")
    def admin_list_deliveries(
        status_filter: str = Query("", alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """Monitor delivery/fulfilment across all stores (spec §16)."""
        _require_admin(user)
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in DELIVERY_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown delivery status: {', '.join(unknown)}.")
            where.append(f"d.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT d.*, o.order_reference, o.order_status, m.business_trading_name AS store_name
            FROM marketplace_deliveries d
            JOIN marketplace_orders o ON o.id = d.order_id
            JOIN marketplace_merchants m ON m.id = d.merchant_id
            {clause}
            ORDER BY d.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {"deliveries": [_norm_delivery(r) for r in rows], "count": len(rows)}

    @router.get("/admin/settlements")
    def admin_list_settlements(
        status_filter: str = Query("", alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """Monitor seller settlements across all stores (spec §16)."""
        _require_admin(user)
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in SETTLEMENT_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown settlement status: {', '.join(unknown)}.")
            where.append(f"s.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT s.*, o.order_reference, o.order_status, m.business_trading_name AS store_name
            FROM marketplace_settlements s
            JOIN marketplace_orders o ON o.id = s.order_id
            LEFT JOIN marketplace_merchants m ON m.id = s.merchant_id
            {clause}
            ORDER BY s.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {"settlements": [_norm_settlement(r) for r in rows], "count": len(rows)}

    @router.get("/admin/disputes")
    def admin_list_disputes(
        status_filter: str = Query("", alias="status"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """Monitor and investigate disputes before settlement (spec §15/§16)."""
        _require_admin(user)
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in DISPUTE_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown dispute status: {', '.join(unknown)}.")
            where.append(f"d.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT d.*, o.order_reference, o.order_status, m.business_trading_name AS store_name
            FROM marketplace_disputes d
            JOIN marketplace_orders o ON o.id = d.order_id
            LEFT JOIN marketplace_merchants m ON m.id = o.merchant_id
            {clause}
            ORDER BY d.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {
            "disputes": [
                {**r,
                 "evidence_urls": _decode_json(r.get("evidence_urls")),
                 "reason_label": DISPUTE_REASON_LABELS.get(r.get("reason_category"), r.get("reason_category"))}
                for r in rows
            ],
            "count": len(rows),
        }

    @router.post("/admin/disputes/{dispute_id}/resolve")
    def admin_resolve_dispute(dispute_id: int, payload: DisputeResolveRequest,
                              user: Dict[str, Any] = Depends(get_current_user)):
        """Record the investigation outcome for a dispute (spec §15/§16)."""
        _require_admin(user)
        new_status = (payload.status or "").strip().upper()
        if new_status not in ("UNDER_REVIEW", "RESOLVED", "REJECTED", "CANCELLED"):
            raise HTTPException(status_code=400, detail="Status must be UNDER_REVIEW, RESOLVED, REJECTED or CANCELLED.")
        dispute = _one(db, "SELECT * FROM marketplace_disputes WHERE id = %s", (dispute_id,))
        if not dispute:
            raise HTTPException(status_code=404, detail="Dispute not found.")
        order = _order_with_store(dispute["order_id"])
        if not order:
            raise HTTPException(status_code=404, detail="Linked purchase not found.")

        _write(
            db,
            """
            UPDATE marketplace_disputes
               SET status=%s, resolution_note=%s, resolved_by=%s,
                   resolved_at=CASE WHEN %s IN ('RESOLVED','REJECTED') THEN CURRENT_TIMESTAMP ELSE resolved_at END,
                   updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (new_status, payload.resolution_note, user.get("id"), new_status, dispute_id),
        )

        if new_status in ("RESOLVED", "REJECTED"):
            # The dispute is closed: return the purchase to the delivered state so
            # the buyer can confirm receipt (or the settlement can proceed).
            if order.get("order_status") == "DISPUTED":
                _write(
                    db,
                    "UPDATE marketplace_orders SET order_status='DELIVERED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                    (order["id"],),
                )
                _record_order_status(order["id"], "DISPUTED", "DELIVERED", user,
                                     f"Dispute {new_status.lower()} — {payload.resolution_note or ''}".strip())
            settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE order_id=%s ORDER BY id DESC LIMIT 1", (order["id"],))
            if settlement and settlement.get("status") == "DISPUTED":
                _write(
                    db,
                    "UPDATE marketplace_settlements SET status='PENDING_SETTLEMENT', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                    (settlement["id"],),
                )

        _notify_member(
            order.get("buyer_member_id"), "MARKETPLACE_DISPUTE",
            f"Dispute {new_status.lower()}: {order.get('order_reference')}",
            f"Your dispute on order {order.get('order_reference')} has been marked {new_status.lower()}. "
            f"{payload.resolution_note or ''}".strip(),
            "INFO", "MARKETPLACE_DISPUTE", dispute_id,
        )
        _notify_member(
            order.get("seller_member_id"), "MARKETPLACE_DISPUTE",
            f"Dispute {new_status.lower()}: {order.get('order_reference')}",
            f"The dispute on order {order.get('order_reference')} has been marked {new_status.lower()}. "
            f"{payload.resolution_note or ''}".strip(),
            "INFO", "MARKETPLACE_DISPUTE", dispute_id,
        )
        _audit(user, "MARKETPLACE_DISPUTE_RESOLVED", dispute_id,
               {"status": dispute.get("status")}, {"status": new_status},
               f"Dispute {dispute.get('dispute_reference')} marked {new_status}.",
               resource_type="marketplace_dispute")
        return {"status": "SUCCESS", "dispute_status": new_status, "message": "Dispute updated."}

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
             "amount": amounts["gross"],
             "memo": f"Marketplace sale {order.get('order_reference')} — clearing"},
            {"account_code": SELLER_LEDGER_GL, "line_type": "CREDIT",
             "amount": amounts["net"],
             "memo": f"Seller proceeds for {order.get('order_reference')}"},
            {"account_code": MARKETPLACE_COMMISSION_GL, "line_type": "CREDIT",
             "amount": amounts["commission"],
             "memo": f"Marketplace commission for {order.get('order_reference')}"},
        ]
        if _is_firestore(db):
            je = _mp_post_gl_firestore(
                db,
                source_reference=settlement["settlement_reference"],
                narration=f"Seller settlement for marketplace sale {order.get('order_reference')}",
                lines=lines,
                seller_id=settlement.get("seller_member_id"),
                seller_credit_ngn=float(amounts["net"] or 0),
                tx_ref=f"TXN-MPS-{settlement['id']}",
                officer_id=officer_id,
            )
            return {"journal_entry_id": je.get("journal_entry_id")}

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            je = db._post_journal_entry_with_cursor(
                cursor=cur,
                entry_date=datetime.date.today(),
                source_module="MARKETPLACE_SETTLEMENT",
                source_reference=settlement["settlement_reference"],
                narration=f"Seller settlement for marketplace sale {order.get('order_reference')}",
                lines=lines,
                created_by=officer_id,
                approved_by=officer_id,
                status="POSTED",
            )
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
                    (
                        f"TXN-MPS-{settlement['id']}",
                        seller_id,
                        amounts["net"],
                        settlement["settlement_reference"],
                        f"Marketplace seller settlement for sale {order.get('order_reference')}",
                    ),
                )
            conn.commit()
            return je
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                cur.close()
            except Exception:
                pass
            conn.close()

    @router.post("/admin/settlements/{settlement_id}/settle")
    def admin_settle(settlement_id: int, payload: Optional[SettlementActionRequest] = None,
                     user: Dict[str, Any] = Depends(get_current_user)):
        """
        Settle a buyer-confirmed order: recompute the commission from the current
        marketplace-admin settings, post the balanced double-entry, credit the
        seller's member ledger and mark the settlement Settled (spec §15). The
        operation is idempotent — an already-settled settlement is returned as-is.
        """
        _require_admin(user)
        settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
        if not settlement:
            raise HTTPException(status_code=404, detail="Settlement not found.")
        if settlement.get("status") == "SETTLED":
            return {"status": "SUCCESS", "settlement": _norm_settlement(settlement),
                    "message": "Settlement was already completed."}
        if settlement.get("status") not in ("PENDING_SETTLEMENT", "SETTLEMENT_FAILED", "SETTLEMENT_PROCESSING"):
            raise HTTPException(
                status_code=400,
                detail="Only a buyer-confirmed (Pending Settlement) order can be settled.",
            )
        order = _order_with_store(settlement["order_id"])
        if not order:
            raise HTTPException(status_code=404, detail="Linked purchase not found.")
        if order.get("order_status") != "COMPLETED":
            raise HTTPException(status_code=400, detail="The buyer must confirm receipt before settlement.")

        amounts = _compute_settlement_amounts(order)
        officer_id = user.get("id")
        _write(
            db,
            "UPDATE marketplace_settlements SET status='SETTLEMENT_PROCESSING', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (settlement_id,),
        )

        try:
            je = _apply_settlement_ledger(order, {**settlement, "seller_member_id": order.get("seller_member_id")},
                                          amounts, officer_id)
        except Exception as exc:
            logger.error(f"[MARKETPLACE] settlement posting failed: {exc}")
            _write(
                db,
                "UPDATE marketplace_settlements SET status='SETTLEMENT_FAILED', failure_reason=%s, "
                "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
                (str(exc)[:500], settlement_id),
            )
            raise HTTPException(status_code=500, detail="Settlement could not be posted to the ledger.")

        _write(
            db,
            """
            UPDATE marketplace_settlements
               SET status='SETTLED', gross_amount=%s, commission_percent=%s, commission_amount=%s,
                   other_charges=%s, net_amount=%s, journal_entry_id=%s, journal_entry_number=%s,
                   settled_at=CURRENT_TIMESTAMP, settled_by=%s, admin_note=%s, failure_reason=NULL,
                   updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (amounts["gross"], amounts["commission_percent"], amounts["commission"],
             amounts["other_charges"], amounts["net"], je.get("id"), je.get("entry_number"),
             officer_id, (payload.admin_note if payload else None), settlement_id),
        )
        updated = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
        _notify_member(
            order.get("seller_member_id"), "MARKETPLACE_SETTLEMENT",
            f"Settlement completed: {order.get('order_reference')}",
            f"Your settlement for order {order.get('order_reference')} has been completed. "
            f"NGN {float(amounts['net']):,.2f} was credited to your member ledger "
            f"(commission NGN {float(amounts['commission']):,.2f}).",
            "INFO", "MARKETPLACE_SETTLEMENT", settlement_id,
        )
        _audit(user, "MARKETPLACE_SETTLEMENT_COMPLETED", settlement_id,
               {"status": settlement.get("status")},
               {"status": "SETTLED", "journal_entry": je.get("entry_number"), "net_amount": float(amounts["net"])},
               f"Settled marketplace order {order.get('order_reference')} (JE {je.get('entry_number')}).",
               resource_type="marketplace_settlement")
        return {"status": "SUCCESS", "settlement": _norm_settlement(updated),
                "journal_entry": je, "message": "Settlement posted to the cooperative ledger."}

    @router.post("/admin/settlements/{settlement_id}/fail")
    def admin_settlement_fail(settlement_id: int, payload: Optional[SettlementActionRequest] = None,
                              user: Dict[str, Any] = Depends(get_current_user)):
        """Mark a settlement as Failed (e.g. unresolved bank/account issue) — no ledger movement."""
        _require_admin(user)
        settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
        if not settlement:
            raise HTTPException(status_code=404, detail="Settlement not found.")
        if settlement.get("status") in ("SETTLED", "REVERSED"):
            raise HTTPException(status_code=400, detail="A settled/reversed settlement cannot be failed.")
        reason = (payload.admin_note if payload else None) or "Marked failed by administrator."
        _write(
            db,
            "UPDATE marketplace_settlements SET status='SETTLEMENT_FAILED', failure_reason=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (reason, settlement_id),
        )
        _audit(user, "MARKETPLACE_SETTLEMENT_FAILED", settlement_id,
               {"status": settlement.get("status")}, {"status": "SETTLEMENT_FAILED", "reason": reason},
               f"Settlement {settlement.get('settlement_reference')} marked failed.",
               resource_type="marketplace_settlement")
        return {"status": "SUCCESS", "settlement_status": "SETTLEMENT_FAILED", "message": "Settlement marked failed."}

    @router.post("/admin/settlements/{settlement_id}/reverse")
    def admin_settlement_reverse(settlement_id: int, payload: Optional[SettlementActionRequest] = None,
                                 user: Dict[str, Any] = Depends(get_current_user)):
        """
        Reverse a completed settlement: post a balanced reversing journal entry and
        debit back the seller's member ledger credit, recording a reversal
        transaction. The settlement becomes Reversed (spec §15).
        """
        _require_admin(user)
        settlement = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
        if not settlement:
            raise HTTPException(status_code=404, detail="Settlement not found.")
        if settlement.get("status") != "SETTLED":
            raise HTTPException(status_code=400, detail="Only a Settled settlement can be reversed.")
        order = _order_with_store(settlement["order_id"])
        if not order:
            raise HTTPException(status_code=404, detail="Linked purchase not found.")

        officer_id = user.get("id")
        net = _money(settlement.get("net_amount"))
        seller_id = settlement.get("seller_member_id")
        if _is_firestore(db):
            je_rev = _mp_reverse_gl_firestore(
                db,
                source_reference=settlement["settlement_reference"],
                narration=f"Reversal of marketplace settlement {settlement['settlement_reference']}",
                seller_id=seller_id,
                seller_debit_ngn=float(net or 0),
                tx_ref=f"TXN-MPS-REV-{settlement['id']}",
                officer_id=officer_id,
            )
            db.mp_settle_action(settlement_id, "REVERSED", reason or "Reversed")
            return {"status": "SUCCESS", "settlement_status": "REVERSED", "journal_entry_id": je_rev.get("journal_entry_id")}
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            je_rev = db._reverse_journal_entry_with_cursor(
                cursor=cur,
                source_reference=settlement["settlement_reference"],
                entry_date=datetime.date.today(),
                narration=f"Reversal of marketplace settlement {settlement['settlement_reference']}",
                created_by=officer_id,
                source_module="MARKETPLACE_SETTLEMENT",
            )
            if isinstance(seller_id, int) and net > 0:
                cur.execute(
                    "UPDATE savings_accounts SET total_balance = GREATEST(0.00, total_balance - %s) WHERE member_id = %s;",
                    (net, seller_id),
                )
                cur.execute(
                    """
                    INSERT INTO transactions
                        (transaction_ref, member_id, transaction_type, ledger_category,
                         amount, payment_method, channel_reference, narration, status)
                    VALUES (%s, %s, 'DEBIT', 'MARKETPLACE_SETTLEMENT', %s, 'INTERNAL_SET_OFF', %s, %s, 'VERIFIED')
                    """,
                    (
                        f"TXN-MPS-REV-{settlement['id']}",
                        seller_id,
                        net,
                        settlement["settlement_reference"],
                        f"Reversal of marketplace settlement for sale {order.get('order_reference')}",
                    ),
                )
            conn.commit()
        except Exception as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"[MARKETPLACE] settlement reversal failed: {exc}")
            raise HTTPException(status_code=500, detail="Settlement reversal could not be posted.")
        finally:
            try:
                cur.close()
            except Exception:
                pass
            conn.close()

        _write(
            db,
            """
            UPDATE marketplace_settlements
               SET status='REVERSED', reversal_journal_entry_id=%s, reversal_journal_entry_number=%s,
                   reversed_at=CURRENT_TIMESTAMP, reversed_by=%s, admin_note=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            ((je_rev or {}).get("id"), (je_rev or {}).get("entry_number"), officer_id,
             (payload.admin_note if payload else None), settlement_id),
        )
        updated = _one(db, "SELECT * FROM marketplace_settlements WHERE id = %s", (settlement_id,))
        _notify_member(
            seller_id, "MARKETPLACE_SETTLEMENT",
            f"Settlement reversed: {order.get('order_reference')}",
            f"The settlement for order {order.get('order_reference')} has been reversed. "
            f"NGN {float(net):,.2f} was debited from your member ledger.",
            "WARNING", "MARKETPLACE_SETTLEMENT", settlement_id,
        )
        _audit(user, "MARKETPLACE_SETTLEMENT_REVERSED", settlement_id,
               {"status": "SETTLED"},
               {"status": "REVERSED", "reversal_journal_entry": (je_rev or {}).get("entry_number")},
               f"Reversed settlement {settlement.get('settlement_reference')}.",
               resource_type="marketplace_settlement")
        return {"status": "SUCCESS", "settlement": _norm_settlement(updated),
                "reversal_journal_entry": je_rev, "message": "Settlement reversed."}

    # -----------------------------------------------------------------------
    # STAGE 7 — EXTERNAL MARKET / SUREGIFT VOUCHERS (spec §17–§21)
    # -----------------------------------------------------------------------
    # A member submits an external purchase voucher request; the cooperative
    # reviews, approves and confirms payment; ONLY THEN is the voucher requested
    # from SureGift. The adapter never fabricates a voucher — until the official
    # SureGift documentation and credentials are supplied it reports
    # NOT_CONFIGURED and no voucher row is ever written (spec §19/§30.14).

    def _external_suregift_config() -> Dict[str, Any]:
        if SureGiftService is None:
            return {
                "provider": "SUREGIFT", "configured": False, "live_transport_enabled": False,
                "environment": "unknown", "missing_configuration": ["suregift_service module"],
                "documentation_required": True,
                "message": "The SureGift adapter module is unavailable in this runtime.",
            }
        return SureGiftService.get_configuration()

    def _external_commission(amount) -> Dict[str, Any]:
        """Commission is the marketplace-admin `voucher_commission_percent` on the amount."""
        settings = get_marketplace_settings(db)
        pct = _money(settings.get("voucher_commission_percent") or 0)
        base = _money(amount)
        commission = _money(base * pct / Decimal("100"))
        return {"commission_percent": pct, "commission": commission, "payable": _money(base + commission)}

    def _external_request_row(request_id: int) -> Optional[Dict[str, Any]]:
        return _one(
            db,
            """
            SELECT r.*, CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                   m.member_code AS member_code
            FROM marketplace_external_requests r
            LEFT JOIN members m ON m.id = r.member_id
            WHERE r.id = %s
            """,
            (request_id,),
        )

    def _external_latest_voucher(request_id: int) -> Optional[Dict[str, Any]]:
        return _one(
            db,
            "SELECT * FROM marketplace_external_vouchers WHERE request_id = %s ORDER BY id DESC LIMIT 1",
            (request_id,),
        )

    def _norm_external_voucher(r: Optional[Dict[str, Any]], include_secrets: bool = False) -> Optional[Dict[str, Any]]:
        if not r:
            return None
        out = {
            "id": r.get("id"),
            "voucher_reference": r.get("voucher_reference"),
            "request_id": r.get("request_id"),
            "provider": r.get("provider"),
            "provider_transaction_reference": r.get("provider_transaction_reference"),
            "product_code": r.get("product_code"),
            "denomination": float(r.get("denomination") or 0),
            "currency": r.get("currency"),
            "voucher_serial": r.get("voucher_serial"),
            "redemption_instructions": r.get("redemption_instructions"),
            "status": r.get("status"),
            "failure_reason": r.get("failure_reason"),
            "generated_at": r.get("generated_at"),
            "delivered_at": r.get("delivered_at"),
            "created_at": r.get("created_at"),
        }
        if include_secrets:
            # Sensitive voucher codes: only ever returned to the intended member
            # or an authorised administrator (spec §21).
            out["voucher_code"] = r.get("voucher_code")
            out["voucher_pin"] = r.get("voucher_pin")
        return out

    def _norm_external_request(r: Dict[str, Any], include_voucher: bool = False,
                               include_secrets: bool = False) -> Dict[str, Any]:
        out = {
            "id": r.get("id"),
            "request_reference": r.get("request_reference"),
            "member_id": r.get("member_id"),
            "member_name": r.get("member_name"),
            "member_code": r.get("member_code"),
            "requested_amount": float(r.get("requested_amount") or 0),
            "currency": r.get("currency"),
            "preferred_product": r.get("preferred_product"),
            "preferred_merchant": r.get("preferred_merchant"),
            "product_description": r.get("product_description"),
            "quantity": r.get("quantity"),
            "purpose": r.get("purpose"),
            "additional_info": r.get("additional_info"),
            "status": r.get("status"),
            "status_label": EXTERNAL_REQUEST_STATUS_LABELS.get(r.get("status"), r.get("status")),
            "payment_status": r.get("payment_status"),
            "approved_amount": float(r.get("approved_amount") or 0),
            "commission_percent": float(r.get("commission_percent") or 0),
            "commission_amount": float(r.get("commission_amount") or 0),
            "payable_amount": float(r.get("payable_amount") or 0),
            "linked_loan_reference": r.get("linked_loan_reference"),
            "decision_note": r.get("decision_note"),
            "failure_reason": r.get("failure_reason"),
            "cancellation_reason": r.get("cancellation_reason"),
            "created_at": r.get("created_at"),
            "updated_at": r.get("updated_at"),
        }
        if include_voucher:
            out["voucher"] = _norm_external_voucher(
                _external_latest_voucher(r.get("id")), include_secrets=include_secrets
            )
        return out

    def _external_record_status(request_id, old_status, new_status, actor, note=None):
        role = actor.get("primary_role") or ("ADMIN" if actor.get("is_admin_only") else "MEMBER")
        _write(
            db,
            """
            INSERT INTO marketplace_external_status_history
                (request_id, old_status, new_status, changed_by, changed_by_role, note)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (request_id, old_status, new_status, str(actor.get("id")), role, note),
        )

    @router.get("/external/config")
    def external_config(user: Dict[str, Any] = Depends(get_current_user)):
        """SureGift adapter configuration status (spec §19) — never exposes secrets."""
        _require_marketplace_view(user)
        return {"status": "SUCCESS", "suregift": _external_suregift_config()}

    @router.post("/external/requests", status_code=201)
    def create_external_request(payload: ExternalRequestCreateRequest,
                                user: Dict[str, Any] = Depends(get_current_user)):
        """
        A member submits an external purchase voucher request (spec §18).

        This records a REQUEST for the cooperative to facilitate an external
        voucher purchase — it is explicitly NOT a direct purchase from an
        Internal Market seller, and no voucher is generated here.
        """
        _require_marketplace_view(user)
        member_id = user.get("id")
        if not isinstance(member_id, int):
            raise HTTPException(status_code=403, detail="An active member account is required.")

        amount = _money(payload.requested_amount)
        if amount <= 0:
            raise HTTPException(status_code=400, detail="A positive requested amount is required.")
        commission = _external_commission(amount)
        ref = _gen_reference("MP-EXT")
        request_id = _write(
            db,
            """
            INSERT INTO marketplace_external_requests
                (request_reference, member_id, requested_amount, currency, preferred_product,
                 preferred_merchant, product_description, quantity, purpose, additional_info,
                 status, payment_status, commission_percent, commission_amount, payable_amount)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'REQUEST_SUBMITTED', 'PENDING', %s, %s, %s)
            """,
            (ref, member_id, amount, (payload.currency or "NGN").upper(),
             payload.preferred_product, payload.preferred_merchant, payload.product_description,
             payload.quantity, payload.purpose, payload.additional_info,
             commission["commission_percent"], commission["commission"], commission["payable"]),
        )
        row = _external_request_row(request_id)
        _external_record_status(request_id, None, "REQUEST_SUBMITTED", user, "Request submitted by member.")
        _notify_admins(
            "MARKETPLACE_EXTERNAL",
            f"New external purchase request: {ref}",
            f"{user.get('full_name') or 'A member'} requested an external voucher of "
            f"{row.get('currency')} {float(amount):,.2f}. Please review.",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_CREATED", request_id, None,
               {"status": "REQUEST_SUBMITTED", "amount": float(amount)},
               f"External purchase request {ref} submitted.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request": _norm_external_request(row),
                "message": "External purchase request submitted for cooperative review."}

    @router.get("/external/requests")
    def my_external_requests(status_filter: str = Query("", alias="status"),
                             user: Dict[str, Any] = Depends(get_current_user)):
        """The signed-in member's external purchase requests (spec §21)."""
        _require_marketplace_view(user)
        member_id = user.get("id")
        if not isinstance(member_id, int):
            raise HTTPException(status_code=403, detail="An active member account is required.")
        where = ["r.member_id = %s"]
        params: List[Any] = [member_id]
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in EXTERNAL_REQUEST_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown status: {', '.join(unknown)}.")
            where.append(f"r.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        rows = _safe_rows(
            db,
            f"""
            SELECT r.*, CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                   m.member_code AS member_code
            FROM marketplace_external_requests r
            LEFT JOIN members m ON m.id = r.member_id
            WHERE {' AND '.join(where)}
            ORDER BY r.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {
            "requests": [_norm_external_request(r, include_voucher=True, include_secrets=True) for r in rows],
            "count": len(rows),
        }

    @router.get("/external/requests/{request_id}")
    def external_request_detail(request_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        """An external request with its timeline and voucher (owner or admin only)."""
        _require_marketplace_view(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        is_owner = row.get("member_id") == user.get("id")
        is_admin = _is_marketplace_admin(user)
        if not (is_owner or is_admin):
            raise HTTPException(status_code=404, detail="Request not found.")
        history = _safe_rows(
            db,
            "SELECT * FROM marketplace_external_status_history WHERE request_id = %s ORDER BY id ASC",
            (request_id,),
        )
        return {
            "request": _norm_external_request(row, include_voucher=True, include_secrets=True),
            "history": [
                {
                    "old_status": h.get("old_status"), "new_status": h.get("new_status"),
                    "note": h.get("note"), "changed_by_role": h.get("changed_by_role"),
                    "created_at": h.get("created_at"),
                }
                for h in history
            ],
        }

    @router.post("/external/requests/{request_id}/cancel")
    def cancel_external_request(request_id: int, payload: Optional[ExternalCancelRequest] = None,
                                user: Dict[str, Any] = Depends(get_current_user)):
        """A member cancels their own external request before it is processed."""
        _require_marketplace_view(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("member_id") != user.get("id"):
            raise HTTPException(status_code=403, detail="You can only cancel your own request.")
        if row.get("status") not in EXTERNAL_CANCELLABLE_STATUSES:
            raise HTTPException(status_code=400, detail="This request can no longer be cancelled.")
        reason = (payload.reason if payload else None) or "Cancelled by member."
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='CANCELLED', cancellation_reason=%s, "
            "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (reason, request_id),
        )
        _external_record_status(request_id, row.get("status"), "CANCELLED", user, reason)
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_CANCELLED", request_id,
               {"status": row.get("status")}, {"status": "CANCELLED", "reason": reason},
               f"External request {row.get('request_reference')} cancelled.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "CANCELLED", "message": "Request cancelled."}

    # --- ADMIN OVERSIGHT, APPROVAL, PAYMENT & RECONCILIATION (spec §20/§21) ---

    @router.get("/admin/external/requests")
    def admin_list_external_requests(status_filter: str = Query("", alias="status"),
                                     user: Dict[str, Any] = Depends(get_current_user)):
        """Monitor all external purchase requests (admin)."""
        _require_admin(user)
        where = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in EXTERNAL_REQUEST_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown status: {', '.join(unknown)}.")
            where.append(f"r.status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT r.*, CONCAT(m.first_name, ' ', m.last_name) AS member_name,
                   m.member_code AS member_code
            FROM marketplace_external_requests r
            LEFT JOIN members m ON m.id = r.member_id
            {clause}
            ORDER BY r.created_at DESC
            LIMIT 200
            """,
            tuple(params),
        )
        return {
            "requests": [_norm_external_request(r, include_voucher=True) for r in rows],
            "count": len(rows),
            "suregift": _external_suregift_config(),
        }

    @router.post("/admin/external/requests/{request_id}/review")
    def admin_review_external_request(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                      user: Dict[str, Any] = Depends(get_current_user)):
        """Move a submitted external request into review (spec §20)."""
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("status") not in ("REQUEST_SUBMITTED", "UNDER_REVIEW"):
            raise HTTPException(status_code=400, detail="This request is not awaiting review.")
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='UNDER_REVIEW', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (request_id,),
        )
        note = (payload.note if payload else None) or "Under cooperative review."
        _external_record_status(request_id, row.get("status"), "UNDER_REVIEW", user, note)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"External request under review: {row.get('request_reference')}",
            "Your external purchase request is now under cooperative review.", "INFO",
            "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_REVIEW", request_id,
               {"status": row.get("status")}, {"status": "UNDER_REVIEW"},
               f"External request {row.get('request_reference')} moved to review.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "UNDER_REVIEW",
                "request": _norm_external_request(_external_request_row(request_id)),
                "message": "Request is under review."}

    @router.post("/admin/external/requests/{request_id}/approve")
    def admin_approve_external_request(request_id: int, payload: Optional[ExternalDecisionRequest] = None,
                                       user: Dict[str, Any] = Depends(get_current_user)):
        """
        Approve an external request and move it to Awaiting Payment (spec §20).
        The approved amount defaults to the requested amount; commission is
        recomputed from the current marketplace settings.
        """
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("status") not in ("REQUEST_SUBMITTED", "UNDER_REVIEW", "APPROVED", "AWAITING_PAYMENT"):
            raise HTTPException(status_code=400, detail="This request can no longer be approved.")
        approved = _money(
            payload.approved_amount if (payload and payload.approved_amount is not None)
            else row.get("requested_amount")
        )
        if approved <= 0:
            raise HTTPException(status_code=400, detail="The approved amount must be positive.")
        commission = _external_commission(approved)
        note = (payload.note if payload else None) or "Approved by cooperative."
        _write(
            db,
            """
            UPDATE marketplace_external_requests
               SET status='AWAITING_PAYMENT', approved_amount=%s, commission_percent=%s,
                   commission_amount=%s, payable_amount=%s, decided_by=%s, decided_at=CURRENT_TIMESTAMP,
                   decision_note=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (approved, commission["commission_percent"], commission["commission"],
             commission["payable"], user.get("id"), note, request_id),
        )
        _external_record_status(request_id, row.get("status"), "AWAITING_PAYMENT", user, note)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"External request approved: {row.get('request_reference')}",
            f"Your external purchase request was approved for {row.get('currency')} "
            f"{float(approved):,.2f} (payable {float(commission['payable']):,.2f} including commission). "
            f"Please complete payment to proceed.",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_APPROVED", request_id,
               {"status": row.get("status")}, {"status": "AWAITING_PAYMENT", "approved_amount": float(approved)},
               f"External request {row.get('request_reference')} approved.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "AWAITING_PAYMENT",
                "request": _norm_external_request(_external_request_row(request_id)),
                "message": "Request approved; awaiting payment."}

    @router.post("/admin/external/requests/{request_id}/reject")
    def admin_reject_external_request(request_id: int, payload: Optional[ExternalDecisionRequest] = None,
                                      user: Dict[str, Any] = Depends(get_current_user)):
        """Reject an external request before processing (spec §20)."""
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("status") in EXTERNAL_TERMINAL_STATUSES:
            raise HTTPException(status_code=400, detail="This request is already closed.")
        note = (payload.note if payload else None) or "Rejected by cooperative."
        _write(
            db,
            """
            UPDATE marketplace_external_requests
               SET status='REJECTED', decided_by=%s, decided_at=CURRENT_TIMESTAMP,
                   decision_note=%s, updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (user.get("id"), note, request_id),
        )
        _external_record_status(request_id, row.get("status"), "REJECTED", user, note)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"External request rejected: {row.get('request_reference')}",
            f"Your external purchase request was not approved. Reason: {note}",
            "WARNING", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_REJECTED", request_id,
               {"status": row.get("status")}, {"status": "REJECTED", "reason": note},
               f"External request {row.get('request_reference')} rejected.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "REJECTED", "message": "Request rejected."}

    @router.post("/admin/external/requests/{request_id}/confirm-payment")
    def admin_confirm_external_payment(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                       user: Dict[str, Any] = Depends(get_current_user)):
        """
        Confirm the member's payment for an approved external request and move it
        to Processing with SureGift (spec §20 step 8). No voucher is generated by
        this action.
        """
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("status") not in ("AWAITING_PAYMENT", "APPROVED", "PROCESSING_WITH_SUREGIFT"):
            raise HTTPException(status_code=400, detail="This request is not awaiting payment.")
        _write(
            db,
            "UPDATE marketplace_external_requests SET payment_status='PAID', status='PROCESSING_WITH_SUREGIFT', "
            "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (request_id,),
        )
        ext_pay_ref = f"MP-EXT-PAY-{row.get('request_reference')}"
        payable_amt = _money(row.get("payable_amount") or row.get("approved_amount") or row.get("requested_amount") or 0)
        comm_amt = _money(row.get("commission_amount") or 0)
        clearing_amt = max(Decimal("0.00"), payable_amt - comm_amt)
        if payable_amt > 0 and _is_firestore(db):
            try:
                ext_lines = [
                    {"account_code": "1010", "line_type": "DEBIT", "amount": payable_amt, "memo": f"External request payment ({row.get('request_reference')})"},
                ]
                if clearing_amt > 0:
                    ext_lines.append({"account_code": MARKETPLACE_CLEARING_GL, "line_type": "CREDIT", "amount": clearing_amt, "memo": f"External procurement clearing ({row.get('request_reference')})"})
                if comm_amt > 0:
                    ext_lines.append({"account_code": MARKETPLACE_COMMISSION_GL, "line_type": "CREDIT", "amount": comm_amt, "memo": f"External procurement commission ({row.get('request_reference')})"})
                _mp_post_gl_firestore(
                    db,
                    source_reference=ext_pay_ref,
                    narration=f"External marketplace payment confirmed ({row.get('request_reference')})",
                    lines=ext_lines,
                    officer_id=user.get("id"),
                )
            except Exception as gl_err:
                logger.warning(f"[MARKETPLACE] Firestore External GL post failed for request {request_id}: {gl_err}")
        elif payable_amt > 0 and not _one(db, "SELECT id FROM journal_entries WHERE source_reference=%s AND status='POSTED' LIMIT 1", (ext_pay_ref,)):
            conn_ext = db.get_connection()
            cur_ext = conn_ext.cursor(dictionary=True)
            try:
                officer_clean = db._clean_officer_id(user.get("id")) if hasattr(db, "_clean_officer_id") else 1
                ext_lines = [
                    {"account_code": "1010", "line_type": "DEBIT", "amount": payable_amt, "memo": f"External request payment ({row.get('request_reference')})"},
                ]
                if clearing_amt > 0:
                    ext_lines.append({"account_code": MARKETPLACE_CLEARING_GL, "line_type": "CREDIT", "amount": clearing_amt, "memo": f"External procurement clearing ({row.get('request_reference')})"})
                if comm_amt > 0:
                    ext_lines.append({"account_code": MARKETPLACE_COMMISSION_GL, "line_type": "CREDIT", "amount": comm_amt, "memo": f"External procurement commission ({row.get('request_reference')})"})
                db._post_journal_entry_with_cursor(
                    cursor=cur_ext,
                    entry_date=datetime.date.today(),
                    source_module="MARKETPLACE_SETTLEMENT",
                    source_reference=ext_pay_ref,
                    narration=f"External marketplace payment confirmed ({row.get('request_reference')})",
                    lines=ext_lines,
                    created_by=officer_clean,
                    approved_by=officer_clean,
                    status="POSTED",
                )
                conn_ext.commit()
            except Exception as gl_err:
                conn_ext.rollback()
                logger.warning(f"[MARKETPLACE] External GL post failed for request {request_id}: {gl_err}")
            finally:
                cur_ext.close()
                conn_ext.close()
        note = (payload.note if payload else None) or "Payment verified by administrator."
        _external_record_status(request_id, row.get("status"), "PROCESSING_WITH_SUREGIFT", user, note)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"Payment received: {row.get('request_reference')}",
            "Your payment was received. The cooperative is processing your external voucher request.",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_PAYMENT_CONFIRMED", request_id,
               {"status": row.get("status")}, {"status": "PROCESSING_WITH_SUREGIFT", "payment_status": "PAID"},
               f"Payment confirmed for external request {row.get('request_reference')}.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "PROCESSING_WITH_SUREGIFT",
                "request": _norm_external_request(_external_request_row(request_id)),
                "message": "Payment confirmed; ready to process with SureGift."}

    @router.post("/admin/external/requests/{request_id}/generate-voucher")
    def admin_generate_external_voucher(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                        user: Dict[str, Any] = Depends(get_current_user)):
        """
        Request the SureGift voucher for a paid external request (spec §20 steps
        8–11). If SureGift is not configured the request is left untouched and no
        voucher is written — the response explains exactly why (spec §30.14).
        """
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")

        existing = _external_latest_voucher(request_id)
        if existing and existing.get("status") in ("GENERATED", "DELIVERED"):
            return {"status": "SUCCESS", "voucher_generated": True,
                    "voucher": _norm_external_voucher(existing, include_secrets=True),
                    "request": _norm_external_request(_external_request_row(request_id), include_voucher=True),
                    "message": "A voucher already exists for this request."}
        if row.get("status") not in ("PROCESSING_WITH_SUREGIFT", "APPROVED", "AWAITING_PAYMENT"):
            raise HTTPException(status_code=400, detail="This request is not ready for voucher generation.")
        if row.get("payment_status") != "PAID":
            raise HTTPException(status_code=400, detail="Payment must be confirmed before a voucher can be generated.")

        amount = _money(row.get("approved_amount") or row.get("requested_amount"))
        # Idempotency key prevents duplicate vouchers on retry (spec §20).
        idempotency_key = f"MP-EXT-REQ-{request_id}"
        payload_out = {
            "idempotency_key": idempotency_key,
            "request_reference": row.get("request_reference"),
            "amount": float(amount),
            "currency": row.get("currency"),
            "product": row.get("preferred_product"),
            "merchant": row.get("preferred_merchant"),
            "member_id": row.get("member_id"),
        }
        if SureGiftService is None:
            result: Dict[str, Any] = {
                "status": "NOT_CONFIGURED", "success": False, "voucher": None,
                "message": "The SureGift adapter module is unavailable in this runtime.",
            }
        else:
            result = SureGiftService.generate_voucher(payload_out)

        if result.get("status") != "SUCCESS" or not result.get("voucher"):
            # NEVER fabricate a voucher. The request stays safely pending.
            _external_record_status(request_id, row.get("status"), row.get("status"), user,
                                    f"Voucher generation not completed ({result.get('status')}).")
            _audit(user, "MARKETPLACE_EXTERNAL_VOUCHER_ATTEMPT", request_id, None,
                   {"result": result.get("status")},
                   f"Voucher generation returned {result.get('status')} for {row.get('request_reference')}.",
                   resource_type="marketplace_external_request")
            return {
                "status": result.get("status"),
                "voucher_generated": False,
                "config": _external_suregift_config(),
                "request": _norm_external_request(_external_request_row(request_id), include_voucher=True),
                "message": result.get("message") or "SureGift did not confirm a voucher; the request remains pending.",
            }

        # Provider-confirmed success only: persist the voucher (idempotent insert).
        v = result["voucher"]
        voucher_ref = f"MP-VCH-{row.get('request_reference')}"
        _write(
            db,
            """
            INSERT INTO marketplace_external_vouchers
                (voucher_reference, request_id, member_id, provider, provider_transaction_reference,
                 product_code, denomination, currency, voucher_code, voucher_pin, voucher_serial,
                 redemption_instructions, status, idempotency_key, provider_response, generated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'GENERATED', %s, %s::jsonb, CURRENT_TIMESTAMP)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (voucher_ref, request_id, row.get("member_id"), "SUREGIFT",
             v.get("provider_transaction_reference"), v.get("product_code"), _money(v.get("denomination") or amount),
             row.get("currency"), v.get("voucher_code"), v.get("voucher_pin"), v.get("voucher_serial"),
             v.get("redemption_instructions"), idempotency_key, _json_param(v.get("raw_response") or {})),
        )
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='VOUCHER_GENERATED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (request_id,),
        )
        _external_record_status(request_id, row.get("status"), "VOUCHER_GENERATED", user,
                                "Voucher generated by SureGift.")
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"Voucher generated: {row.get('request_reference')}",
            "Your external voucher has been generated. Open My External Purchases to view it.",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_VOUCHER_GENERATED", request_id,
               {"status": row.get("status")}, {"status": "VOUCHER_GENERATED"},
               f"Voucher generated for external request {row.get('request_reference')}.",
               resource_type="marketplace_external_request")
        return {
            "status": "SUCCESS", "voucher_generated": True,
            "voucher": _norm_external_voucher(_external_latest_voucher(request_id), include_secrets=True),
            "request": _norm_external_request(_external_request_row(request_id), include_voucher=True),
            "message": "Voucher generated and stored securely.",
        }

    @router.post("/admin/external/requests/{request_id}/deliver-voucher")
    def admin_deliver_external_voucher(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                       user: Dict[str, Any] = Depends(get_current_user)):
        """Mark a generated voucher as delivered to the member (spec §20 step 11)."""
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        voucher = _external_latest_voucher(request_id)
        if not voucher or voucher.get("status") not in ("GENERATED", "DELIVERED"):
            raise HTTPException(status_code=400, detail="There is no generated voucher to deliver.")
        _write(
            db,
            "UPDATE marketplace_external_vouchers SET status='DELIVERED', "
            "delivered_at=COALESCE(delivered_at, CURRENT_TIMESTAMP), updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (voucher["id"],),
        )
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='VOUCHER_DELIVERED', updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (request_id,),
        )
        _external_record_status(request_id, row.get("status"), "VOUCHER_DELIVERED", user,
                                (payload.note if payload else None) or "Voucher delivered to member.")
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"Voucher delivered: {row.get('request_reference')}",
            "Your external voucher is now available in My External Purchases.",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_VOUCHER_DELIVERED", request_id,
               {"status": row.get("status")}, {"status": "VOUCHER_DELIVERED"},
               f"Voucher delivered for external request {row.get('request_reference')}.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "VOUCHER_DELIVERED",
                "request": _norm_external_request(_external_request_row(request_id), include_voucher=True),
                "message": "Voucher marked delivered."}

    @router.post("/admin/external/requests/{request_id}/reconcile")
    def admin_reconcile_external_request(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                         user: Dict[str, Any] = Depends(get_current_user)):
        """
        Reconcile an external request against the provider (spec §20). Never
        fabricates a status — reports the adapter's honest result.
        """
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        voucher = _external_latest_voucher(request_id)
        provider_ref = (voucher or {}).get("provider_transaction_reference")
        if SureGiftService is None:
            result: Dict[str, Any] = {
                "status": "NOT_CONFIGURED", "success": False,
                "message": "The SureGift adapter module is unavailable in this runtime.",
            }
        else:
            result = SureGiftService.check_voucher_status(provider_ref)
        _audit(user, "MARKETPLACE_EXTERNAL_RECONCILE", request_id, None,
               {"result": result.get("status")},
               f"Reconciliation attempted for {row.get('request_reference')} ({result.get('status')}).",
               resource_type="marketplace_external_request")
        return {
            "status": result.get("status"),
            "reconciled": result.get("status") == "SUCCESS",
            "request": _norm_external_request(_external_request_row(request_id), include_voucher=True),
            "message": result.get("message") or "Reconciliation completed.",
        }

    @router.post("/admin/external/requests/{request_id}/fail")
    def admin_fail_external_request(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                    user: Dict[str, Any] = Depends(get_current_user)):
        """Mark an external request as Failed (spec §20) — no voucher is generated."""
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("status") in ("VOUCHER_DELIVERED", "REJECTED", "CANCELLED", "REFUNDED"):
            raise HTTPException(status_code=400, detail="This request is already closed.")
        reason = (payload.note if payload else None) or "Marked failed by administrator."
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='FAILED', failure_reason=%s, "
            "updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (reason, request_id),
        )
        _external_record_status(request_id, row.get("status"), "FAILED", user, reason)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"External request failed: {row.get('request_reference')}",
            f"Your external purchase request could not be completed. Reason: {reason}",
            "WARNING", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_FAILED", request_id,
               {"status": row.get("status")}, {"status": "FAILED", "reason": reason},
               f"External request {row.get('request_reference')} marked failed.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "FAILED", "message": "Request marked failed."}

    @router.post("/admin/external/requests/{request_id}/refund")
    def admin_refund_external_request(request_id: int, payload: Optional[ExternalActionRequest] = None,
                                      user: Dict[str, Any] = Depends(get_current_user)):
        """
        Record a refund for a paid external request (spec §20, where supported).
        This marks the request/payment Refunded; it does not move funds here.
        """
        _require_admin(user)
        row = _external_request_row(request_id)
        if not row:
            raise HTTPException(status_code=404, detail="Request not found.")
        if row.get("payment_status") != "PAID":
            raise HTTPException(status_code=400, detail="Only a paid request can be refunded.")
        if row.get("status") in ("REFUNDED", "CANCELLED"):
            raise HTTPException(status_code=400, detail="This request cannot be refunded.")
        note = (payload.note if payload else None) or "Refund recorded by administrator."
        _write(
            db,
            "UPDATE marketplace_external_requests SET status='REFUNDED', payment_status='REFUNDED', "
            "decision_note=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s",
            (note, request_id),
        )
        ext_pay_ref = f"MP-EXT-PAY-{row.get('request_reference')}"
        if _is_firestore(db):
            try:
                _mp_reverse_gl_firestore(
                    db,
                    source_reference=ext_pay_ref,
                    narration=f"Refund reversal for external request {row.get('request_reference')}",
                    officer_id=user.get("id"),
                )
            except Exception as gl_err:
                logger.warning(f"[MARKETPLACE] Firestore External refund GL reversal failed for request {request_id}: {gl_err}")
        elif _one(db, "SELECT id FROM journal_entries WHERE source_reference=%s AND status='POSTED' LIMIT 1", (ext_pay_ref,)):
            conn_ref = db.get_connection()
            cur_ref = conn_ref.cursor(dictionary=True)
            try:
                officer_clean = db._clean_officer_id(user.get("id")) if hasattr(db, "_clean_officer_id") else 1
                db._reverse_journal_entry_with_cursor(
                    cursor=cur_ref,
                    source_reference=ext_pay_ref,
                    entry_date=datetime.date.today(),
                    narration=f"Refund reversal for external request {row.get('request_reference')}",
                    created_by=officer_clean,
                    source_module="MARKETPLACE_SETTLEMENT",
                )
                conn_ref.commit()
            except Exception as gl_err:
                conn_ref.rollback()
                logger.warning(f"[MARKETPLACE] External refund GL reversal failed for request {request_id}: {gl_err}")
            finally:
                cur_ref.close()
                conn_ref.close()
        _external_record_status(request_id, row.get("status"), "REFUNDED", user, note)
        _notify_member(
            row.get("member_id"), "MARKETPLACE_EXTERNAL",
            f"External request refunded: {row.get('request_reference')}",
            f"A refund has been recorded for your external request. {note}",
            "INFO", "MARKETPLACE_EXTERNAL_REQUEST", request_id,
        )
        _audit(user, "MARKETPLACE_EXTERNAL_REQUEST_REFUNDED", request_id,
               {"status": row.get("status")}, {"status": "REFUNDED", "payment_status": "REFUNDED"},
               f"External request {row.get('request_reference')} refund recorded.",
               resource_type="marketplace_external_request")
        return {"status": "SUCCESS", "request_status": "REFUNDED", "message": "Refund recorded."}

    # =========================================================================
    # STAGE 8 — ADMINISTRATION, ANALYTICS/REPORTS & RECONCILIATION
    # (spec §16 administration, §27 admin navigation, §29 Stage 8, §31
    #  deliverables, §32 acceptance Scenario 8).
    #
    # Adds the oversight surfaces that complete the administrative dashboard:
    #   - Listing moderation (view all listings, approve/reject, remove).
    #   - Store & product category management (create/update/activate).
    #   - Analytics & reports (summary, transactions, seller & product performance).
    #   - Financial reconciliation (settlements vs the posted GL journal entries).
    # Every endpoint is admin-gated server-side and audited; report reads never
    # mutate data. No new tables are introduced — Stage 8 is a pure oversight,
    # analytics and testing layer over the Stage 1–7 schema.
    # =========================================================================

    def _count(sql: str, params: tuple = ()) -> int:
        row = _one(db, sql, params)
        return int(row.get("c") or 0) if row else 0

    def _group_counts(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        rows = _safe_rows(db, sql, params)
        return [{"status": r.get("status"), "count": int(r.get("c") or 0)} for r in rows]

    # ---- Listing moderation (spec §16) --------------------------------------

    def _norm_admin_listing(r: Dict[str, Any]) -> Dict[str, Any]:
        imgs = _decode_json(r.get("image_urls"))
        return {
            "id": r.get("id"),
            "title": r.get("product_title"),
            "price": float(r.get("price") or 0),
            "stock_quantity": r.get("stock_quantity") or 0,
            "listing_status": r.get("listing_status"),
            "listing_status_label": LISTING_STATUS_LABELS.get(
                r.get("listing_status"), r.get("listing_status")
            ),
            "listing_type": r.get("listing_type"),
            "category_id": r.get("category_id"),
            "category_name": r.get("category_name"),
            "store_id": r.get("store_id"),
            "store_name": r.get("store_name"),
            "store_status": r.get("store_status"),
            "images": imgs if isinstance(imgs, list) else [],
            "created_at": r.get("created_at"),
            "published_at": r.get("published_at"),
        }

    @router.get("/admin/listings")
    def admin_list_listings(
        status_filter: str = Query("", alias="status"),
        store_id: Optional[int] = None,
        category_id: Optional[int] = None,
        q: str = "",
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """All listings across stores, with filters — for listing moderation."""
        _require_admin(user)
        where: List[str] = []
        params: List[Any] = []
        if status_filter and status_filter.strip():
            statuses = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
            unknown = [s for s in statuses if s not in LISTING_STATUSES]
            if unknown:
                raise HTTPException(status_code=400, detail=f"Unknown listing status: {', '.join(unknown)}.")
            where.append(f"p.listing_status IN ({', '.join(['%s'] * len(statuses))})")
            params.extend(statuses)
        if store_id:
            where.append("p.merchant_id = %s")
            params.append(store_id)
        if category_id:
            where.append("p.category_id = %s")
            params.append(category_id)
        if q and q.strip():
            like = f"%{q.strip()}%"
            where.append("(p.product_title ILIKE %s OR COALESCE(p.description, '') ILIKE %s)")
            params.extend([like, like])
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        rows = _safe_rows(
            db,
            f"""
            SELECT p.id, p.product_title, p.price, p.stock_quantity, p.listing_status,
                   p.listing_type, p.category_id, p.image_urls, p.created_at, p.published_at,
                   m.id AS store_id, m.business_trading_name AS store_name, m.status AS store_status,
                   c.name AS category_name
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            LEFT JOIN marketplace_product_categories c ON c.id = p.category_id
            {clause}
            ORDER BY p.created_at DESC
            LIMIT 300
            """,
            tuple(params),
        )
        return {"listings": [_norm_admin_listing(r) for r in rows], "count": len(rows)}

    def _admin_listing_row(product_id: int) -> Dict[str, Any]:
        row = _one(
            db,
            """
            SELECT p.*, m.business_trading_name AS store_name, m.status AS store_status,
                   m.member_id AS store_member_id
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            WHERE p.id = %s
            """,
            (product_id,),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found.")
        return row

    def _admin_set_listing_status(product_id, new_status, action, payload, user):
        _require_admin(user)
        product = _admin_listing_row(product_id)
        old = product.get("listing_status")
        note = (payload.note if payload else None) or f"Listing {new_status.lower()} by administrator."
        active = new_status == "PUBLISHED"
        _write(
            db,
            """
            UPDATE marketplace_products
               SET listing_status=%s, is_active=%s,
                   published_at=CASE WHEN %s THEN COALESCE(published_at, CURRENT_TIMESTAMP) ELSE published_at END,
                   updated_at=CURRENT_TIMESTAMP
             WHERE id=%s
            """,
            (new_status, active, active, product_id),
        )
        _audit(
            user, action, product_id,
            {"listing_status": old}, {"listing_status": new_status},
            f"Listing '{product.get('product_title')}' -> {new_status}. {note}".strip(),
            resource_type="marketplace_product",
        )
        _notify_member(
            product.get("store_member_id"), "MARKETPLACE_LISTING",
            f"Listing {new_status.replace('_', ' ').title()}: {product.get('product_title')}",
            f"Your listing '{product.get('product_title')}' is now {LISTING_STATUS_LABELS.get(new_status, new_status)}. {note}",
            "INFO", "MARKETPLACE_PRODUCT", product_id,
        )
        if new_status == "PUBLISHED":
            _notify_all_members(
                "MARKETPLACE_LISTING",
                f"New Goods in Marketplace: {product.get('product_title')}",
                f"'{product.get('product_title')}' (NGN {float(product.get('price') or 0):,.2f}) is now live in the cooperative marketplace.",
                "INFO", "MARKETPLACE_PRODUCT", product_id,
                exclude_member_id=product.get("store_member_id"),
            )
        return {"status": "SUCCESS", "listing_status": new_status, "message": f"Listing {new_status.lower()}."}

    @router.post("/admin/listings/{product_id}/approve")
    def admin_approve_listing(product_id: int, payload: Optional[ListingModerationRequest] = None,
                              user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_listing_status(product_id, "PUBLISHED", "MARKETPLACE_LISTING_APPROVED", payload, user)

    @router.post("/admin/listings/{product_id}/reject")
    def admin_reject_listing(product_id: int, payload: Optional[ListingModerationRequest] = None,
                             user: Dict[str, Any] = Depends(get_current_user)):
        return _admin_set_listing_status(product_id, "UNPUBLISHED", "MARKETPLACE_LISTING_REJECTED", payload, user)

    @router.post("/admin/listings/{product_id}/remove")
    def admin_remove_listing(product_id: int, payload: Optional[ListingModerationRequest] = None,
                             user: Dict[str, Any] = Depends(get_current_user)):
        """Remove a prohibited/withdrawn listing from the catalogue (retained for records)."""
        return _admin_set_listing_status(product_id, "ARCHIVED", "MARKETPLACE_LISTING_REMOVED", payload, user)

    # ---- Category management (spec §16) -------------------------------------

    def _slugify(name: str) -> str:
        out: List[str] = []
        prev_dash = False
        for ch in str(name).strip().lower():
            if ch.isalnum():
                out.append(ch)
                prev_dash = False
            elif not prev_dash:
                out.append("-")
                prev_dash = True
        return "".join(out).strip("-") or "category"

    def _unique_product_slug(name: str) -> str:
        base = _slugify(name)
        slug = base
        for _ in range(5):
            if not _one(db, "SELECT id FROM marketplace_product_categories WHERE slug = %s", (slug,)):
                return slug
            slug = f"{base}-{secrets.token_hex(2)}"
        return f"{base}-{secrets.token_hex(3)}"

    @router.get("/admin/categories")
    def admin_list_categories(user: Dict[str, Any] = Depends(get_current_user)):
        """Store & product categories (including inactive) for administration."""
        _require_admin(user)
        store_categories = _safe_rows(
            db,
            """
            SELECT id, name, description, is_active, sort_order,
                   (SELECT COUNT(*) FROM marketplace_merchants mm WHERE mm.category = sc.name) AS store_count
            FROM marketplace_store_categories sc
            ORDER BY sort_order ASC, name ASC
            """,
        )
        product_categories = _safe_rows(
            db,
            """
            SELECT id, name, slug, parent_id, listing_type, is_active, sort_order,
                   (SELECT COUNT(*) FROM marketplace_products pp WHERE pp.category_id = pc.id) AS listing_count
            FROM marketplace_product_categories pc
            ORDER BY COALESCE(parent_id, id), parent_id NULLS FIRST, sort_order, name
            """,
        )
        return {"store_categories": store_categories, "product_categories": product_categories}

    @router.post("/admin/store-categories", status_code=201)
    def admin_create_store_category(payload: CategoryUpsertRequest,
                                    user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        name = payload.name.strip()
        if _one(db, "SELECT id FROM marketplace_store_categories WHERE LOWER(name) = LOWER(%s)", (name,)):
            raise HTTPException(status_code=400, detail="A store category with that name already exists.")
        new_id = _write(
            db,
            """
            INSERT INTO marketplace_store_categories (name, description, is_active, sort_order)
            VALUES (%s, %s, %s, %s)
            """,
            (name, payload.description, payload.is_active if payload.is_active is not None else True,
             payload.sort_order or 0),
        )
        _audit(user, "MARKETPLACE_STORE_CATEGORY_CREATED", new_id or name, None, {"name": name},
               f"Store category '{name}' created.", resource_type="marketplace_store_category")
        return {"status": "SUCCESS", "id": new_id, "message": "Store category created."}

    @router.put("/admin/store-categories/{category_id}")
    def admin_update_store_category(category_id: int, payload: CategoryUpsertRequest,
                                    user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        row = _one(db, "SELECT * FROM marketplace_store_categories WHERE id = %s", (category_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Store category not found.")
        _write(
            db,
            """
            UPDATE marketplace_store_categories
               SET name=%s, description=%s, is_active=%s, sort_order=%s
             WHERE id=%s
            """,
            (payload.name.strip(), payload.description,
             payload.is_active if payload.is_active is not None else row.get("is_active"),
             payload.sort_order if payload.sort_order is not None else row.get("sort_order"),
             category_id),
        )
        _audit(user, "MARKETPLACE_STORE_CATEGORY_UPDATED", category_id, {"name": row.get("name")},
               {"name": payload.name.strip()}, f"Store category '{payload.name}' updated.",
               resource_type="marketplace_store_category")
        return {"status": "SUCCESS", "message": "Store category updated."}

    @router.post("/admin/store-categories/{category_id}/toggle")
    def admin_toggle_store_category(category_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        row = _one(db, "SELECT * FROM marketplace_store_categories WHERE id = %s", (category_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Store category not found.")
        new_active = not bool(row.get("is_active"))
        _write(db, "UPDATE marketplace_store_categories SET is_active=%s WHERE id=%s", (new_active, category_id))
        _audit(user, "MARKETPLACE_STORE_CATEGORY_TOGGLED", category_id,
               {"is_active": row.get("is_active")}, {"is_active": new_active},
               f"Store category '{row.get('name')}' {'activated' if new_active else 'deactivated'}.",
               resource_type="marketplace_store_category")
        return {"status": "SUCCESS", "is_active": new_active}

    @router.post("/admin/product-categories", status_code=201)
    def admin_create_product_category(payload: CategoryUpsertRequest,
                                      user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        name = payload.name.strip()
        if payload.parent_id and not _one(db, "SELECT id FROM marketplace_product_categories WHERE id = %s", (payload.parent_id,)):
            raise HTTPException(status_code=400, detail="Parent category not found.")
        if _one(db, "SELECT id FROM marketplace_product_categories WHERE LOWER(name) = LOWER(%s) AND COALESCE(parent_id,0) = COALESCE(%s,0)",
                (name, payload.parent_id)):
            raise HTTPException(status_code=400, detail="A product category with that name already exists here.")
        new_id = _write(
            db,
            """
            INSERT INTO marketplace_product_categories (name, slug, parent_id, listing_type, is_active, sort_order)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (name, _unique_product_slug(name), payload.parent_id, payload.listing_type,
             payload.is_active if payload.is_active is not None else True, payload.sort_order or 0),
        )
        _audit(user, "MARKETPLACE_PRODUCT_CATEGORY_CREATED", new_id or name, None, {"name": name},
               f"Product category '{name}' created.", resource_type="marketplace_product_category")
        return {"status": "SUCCESS", "id": new_id, "message": "Product category created."}

    @router.put("/admin/product-categories/{category_id}")
    def admin_update_product_category(category_id: int, payload: CategoryUpsertRequest,
                                      user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        row = _one(db, "SELECT * FROM marketplace_product_categories WHERE id = %s", (category_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Product category not found.")
        if payload.parent_id == category_id:
            raise HTTPException(status_code=400, detail="A category cannot be its own parent.")
        _write(
            db,
            """
            UPDATE marketplace_product_categories
               SET name=%s, parent_id=%s, listing_type=%s, is_active=%s, sort_order=%s
             WHERE id=%s
            """,
            (payload.name.strip(), payload.parent_id, payload.listing_type,
             payload.is_active if payload.is_active is not None else row.get("is_active"),
             payload.sort_order if payload.sort_order is not None else row.get("sort_order"),
             category_id),
        )
        _audit(user, "MARKETPLACE_PRODUCT_CATEGORY_UPDATED", category_id, {"name": row.get("name")},
               {"name": payload.name.strip()}, f"Product category '{payload.name}' updated.",
               resource_type="marketplace_product_category")
        return {"status": "SUCCESS", "message": "Product category updated."}

    @router.post("/admin/product-categories/{category_id}/toggle")
    def admin_toggle_product_category(category_id: int, user: Dict[str, Any] = Depends(get_current_user)):
        _require_admin(user)
        row = _one(db, "SELECT * FROM marketplace_product_categories WHERE id = %s", (category_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Product category not found.")
        new_active = not bool(row.get("is_active"))
        _write(db, "UPDATE marketplace_product_categories SET is_active=%s WHERE id=%s", (new_active, category_id))
        _audit(user, "MARKETPLACE_PRODUCT_CATEGORY_TOGGLED", category_id,
               {"is_active": row.get("is_active")}, {"is_active": new_active},
               f"Product category '{row.get('name')}' {'activated' if new_active else 'deactivated'}.",
               resource_type="marketplace_product_category")
        return {"status": "SUCCESS", "is_active": new_active}

    # ---- Analytics & reports (spec §16/§31) ---------------------------------

    @router.get("/admin/reports/summary")
    def admin_report_summary(user: Dict[str, Any] = Depends(get_current_user)):
        """High-level marketplace KPIs across stores, listings, orders and finance."""
        _require_admin(user)
        if _is_firestore(db):
            return db.mp_reports_summary()
        orders_gmv = _one(
            db,
            """
            SELECT COALESCE(SUM(total_amount), 0) AS gmv
            FROM marketplace_orders
            WHERE order_status <> 'CANCELLED'
            """,
        ) or {}
        financing_total = _one(
            db,
            "SELECT COALESCE(SUM(financing_amount), 0) AS amt FROM marketplace_purchase_financing",
        ) or {}
        settled_total = _one(
            db,
            """
            SELECT COALESCE(SUM(gross_amount), 0) AS gross,
                   COALESCE(SUM(commission_amount), 0) AS commission,
                   COALESCE(SUM(net_amount), 0) AS net
            FROM marketplace_settlements WHERE status = 'SETTLED'
            """,
        ) or {}
        external_total = _one(
            db,
            "SELECT COALESCE(SUM(COALESCE(approved_amount, requested_amount)), 0) AS amt FROM marketplace_external_requests",
        ) or {}
        return {
            "stores": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_merchants"),
                "by_status": _group_counts("SELECT status, COUNT(*) AS c FROM marketplace_merchants GROUP BY status"),
            },
            "listings": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_products"),
                "by_status": _group_counts(
                    "SELECT listing_status AS status, COUNT(*) AS c FROM marketplace_products GROUP BY listing_status"
                ),
            },
            "orders": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_orders"),
                "by_status": _group_counts(
                    "SELECT order_status AS status, COUNT(*) AS c FROM marketplace_orders GROUP BY order_status"
                ),
                "gmv": float(orders_gmv.get("gmv") or 0),
            },
            "financing": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_purchase_financing"),
                "by_status": _group_counts(
                    "SELECT status, COUNT(*) AS c FROM marketplace_purchase_financing GROUP BY status"
                ),
                "amount_requested": float(financing_total.get("amt") or 0),
            },
            "deliveries": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_deliveries"),
                "by_status": _group_counts(
                    "SELECT status, COUNT(*) AS c FROM marketplace_deliveries GROUP BY status"
                ),
            },
            "settlements": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_settlements"),
                "by_status": _group_counts(
                    "SELECT status, COUNT(*) AS c FROM marketplace_settlements GROUP BY status"
                ),
                "settled_gross": float(settled_total.get("gross") or 0),
                "settled_commission": float(settled_total.get("commission") or 0),
                "settled_net": float(settled_total.get("net") or 0),
            },
            "disputes": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_disputes"),
                "by_status": _group_counts(
                    "SELECT status, COUNT(*) AS c FROM marketplace_disputes GROUP BY status"
                ),
            },
            "external_requests": {
                "total": _count("SELECT COUNT(*) AS c FROM marketplace_external_requests"),
                "by_status": _group_counts(
                    "SELECT status, COUNT(*) AS c FROM marketplace_external_requests GROUP BY status"
                ),
                "amount_requested": float(external_total.get("amt") or 0),
            },
        }

    @router.get("/admin/reports/transactions")
    def admin_report_transactions(
        days: int = Query(30, ge=1, le=3650),
        report_type: str = Query("ALL", alias="type"),
        user: Dict[str, Any] = Depends(get_current_user),
    ):
        """
        A unified, most-recent-first transaction log across purchases, financing,
        settlements and external requests for the configured window (spec §16/§31).
        """
        _require_admin(user)
        rtype = (report_type or "ALL").strip().upper()
        if rtype not in ("ALL", "ORDERS", "FINANCING", "SETTLEMENTS", "EXTERNAL"):
            raise HTTPException(status_code=400, detail="Unknown report type.")
        items: List[Dict[str, Any]] = []
        interval = f"{int(days)} days"

        if rtype in ("ALL", "ORDERS"):
            for r in _safe_rows(
                db,
                """
                SELECT o.order_reference AS reference, o.order_status AS status,
                       o.total_amount AS amount, o.created_at,
                       m.business_trading_name AS store_name,
                       CONCAT(mm.first_name, ' ', mm.last_name) AS member_name
                FROM marketplace_orders o
                JOIN marketplace_merchants m ON m.id = o.merchant_id
                LEFT JOIN members mm ON mm.id = o.buyer_member_id
                WHERE o.created_at >= CURRENT_TIMESTAMP - INTERVAL %s
                ORDER BY o.created_at DESC LIMIT 200
                """,
                (interval,),
            ):
                items.append({**r, "amount": float(r.get("amount") or 0), "type": "ORDER"})

        if rtype in ("ALL", "FINANCING"):
            for r in _safe_rows(
                db,
                """
                SELECT f.financing_reference AS reference, f.status,
                       f.financing_amount AS amount, f.created_at,
                       m.business_trading_name AS store_name,
                       CONCAT(mm.first_name, ' ', mm.last_name) AS member_name
                FROM marketplace_purchase_financing f
                JOIN marketplace_orders o ON o.id = f.order_id
                JOIN marketplace_merchants m ON m.id = o.merchant_id
                LEFT JOIN members mm ON mm.id = f.member_id
                WHERE f.created_at >= CURRENT_TIMESTAMP - INTERVAL %s
                ORDER BY f.created_at DESC LIMIT 200
                """,
                (interval,),
            ):
                items.append({**r, "amount": float(r.get("amount") or 0), "type": "FINANCING"})

        if rtype in ("ALL", "SETTLEMENTS"):
            for r in _safe_rows(
                db,
                """
                SELECT s.settlement_reference AS reference, s.status,
                       s.net_amount AS amount, s.created_at,
                       m.business_trading_name AS store_name,
                       CONCAT(mm.first_name, ' ', mm.last_name) AS member_name
                FROM marketplace_settlements s
                JOIN marketplace_orders o ON o.id = s.order_id
                JOIN marketplace_merchants m ON m.id = s.merchant_id
                LEFT JOIN members mm ON mm.id = s.seller_member_id
                WHERE s.created_at >= CURRENT_TIMESTAMP - INTERVAL %s
                ORDER BY s.created_at DESC LIMIT 200
                """,
                (interval,),
            ):
                items.append({**r, "amount": float(r.get("amount") or 0), "type": "SETTLEMENT"})

        if rtype in ("ALL", "EXTERNAL"):
            for r in _safe_rows(
                db,
                """
                SELECT e.request_reference AS reference, e.status,
                       COALESCE(e.approved_amount, e.requested_amount) AS amount, e.created_at,
                       NULL AS store_name,
                       CONCAT(mm.first_name, ' ', mm.last_name) AS member_name
                FROM marketplace_external_requests e
                LEFT JOIN members mm ON mm.id = e.member_id
                WHERE e.created_at >= CURRENT_TIMESTAMP - INTERVAL %s
                ORDER BY e.created_at DESC LIMIT 200
                """,
                (interval,),
            ):
                items.append({**r, "amount": float(r.get("amount") or 0), "type": "EXTERNAL"})

        items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return {"transactions": items[:300], "count": len(items[:300]), "days": int(days), "type": rtype}

    @router.get("/admin/reports/seller-performance")
    def admin_report_seller_performance(user: Dict[str, Any] = Depends(get_current_user)):
        """Per-store performance: listings, orders, completed sales and settled net."""
        _require_admin(user)
        rows = _safe_rows(
            db,
            """
            SELECT m.id AS store_id, m.business_trading_name AS store_name, m.status AS store_status,
                   (SELECT COUNT(*) FROM marketplace_products p WHERE p.merchant_id = m.id) AS listings,
                   (SELECT COUNT(*) FROM marketplace_products p WHERE p.merchant_id = m.id AND p.listing_status = 'PUBLISHED') AS published,
                   (SELECT COUNT(*) FROM marketplace_orders o WHERE o.merchant_id = m.id) AS orders,
                   (SELECT COUNT(*) FROM marketplace_orders o WHERE o.merchant_id = m.id AND o.order_status = 'COMPLETED') AS completed_orders,
                   (SELECT COALESCE(SUM(o.total_amount), 0) FROM marketplace_orders o
                     WHERE o.merchant_id = m.id AND o.order_status IN ('DELIVERED','COMPLETED')) AS gross_sales,
                   (SELECT COALESCE(SUM(s.net_amount), 0) FROM marketplace_settlements s
                     WHERE s.merchant_id = m.id AND s.status = 'SETTLED') AS settled_net
            FROM marketplace_merchants m
            ORDER BY gross_sales DESC NULLS LAST
            LIMIT 300
            """,
        )
        return {
            "sellers": [
                {
                    **r,
                    "gross_sales": float(r.get("gross_sales") or 0),
                    "settled_net": float(r.get("settled_net") or 0),
                }
                for r in rows
            ],
            "count": len(rows),
        }

    @router.get("/admin/reports/product-performance")
    def admin_report_product_performance(user: Dict[str, Any] = Depends(get_current_user)):
        """Per-product performance: units sold, revenue and verified rating."""
        _require_admin(user)
        rows = _safe_rows(
            db,
            """
            SELECT p.id AS product_id, p.product_title, p.listing_status,
                   m.business_trading_name AS store_name,
                   COALESCE(oi.units_sold, 0) AS units_sold,
                   COALESCE(oi.revenue, 0) AS revenue,
                   COALESCE(rv.avg_rating, 0) AS avg_rating,
                   COALESCE(rv.review_count, 0) AS review_count
            FROM marketplace_products p
            JOIN marketplace_merchants m ON m.id = p.merchant_id
            LEFT JOIN (
                SELECT oi.product_id, SUM(oi.quantity) AS units_sold, SUM(oi.line_total) AS revenue
                FROM marketplace_order_items oi
                JOIN marketplace_orders o ON o.id = oi.order_id
                WHERE o.order_status NOT IN ('CANCELLED')
                GROUP BY oi.product_id
            ) oi ON oi.product_id = p.id
            LEFT JOIN (
                SELECT product_id, AVG(rating)::numeric(4,2) AS avg_rating, COUNT(*) AS review_count
                FROM marketplace_product_reviews WHERE is_verified = TRUE GROUP BY product_id
            ) rv ON rv.product_id = p.id
            ORDER BY revenue DESC NULLS LAST
            LIMIT 300
            """,
        )
        return {
            "products": [
                {
                    **r,
                    "units_sold": int(r.get("units_sold") or 0),
                    "revenue": float(r.get("revenue") or 0),
                    "avg_rating": float(r.get("avg_rating") or 0),
                    "review_count": int(r.get("review_count") or 0),
                }
                for r in rows
            ],
            "count": len(rows),
        }

    @router.get("/admin/reports/reconciliation")
    def admin_report_reconciliation(user: Dict[str, Any] = Depends(get_current_user)):
        """
        Financial reconciliation: compare the marketplace settlement records with
        the General Ledger journal entries they posted (spec §24/§31). Read-only;
        it never alters a financial record.
        """
        _require_admin(user)
        settlement_totals = _one(
            db,
            """
            SELECT COUNT(*) AS total_count,
                   COALESCE(SUM(gross_amount), 0) AS gross,
                   COALESCE(SUM(commission_amount), 0) AS commission,
                   COALESCE(SUM(net_amount), 0) AS net
            FROM marketplace_settlements
            """,
        ) or {}
        settled = _one(
            db,
            """
            SELECT COUNT(*) AS settled_count,
                   COALESCE(SUM(gross_amount), 0) AS gross,
                   COALESCE(SUM(commission_amount), 0) AS commission,
                   COALESCE(SUM(net_amount), 0) AS net
            FROM marketplace_settlements WHERE status = 'SETTLED'
            """,
        ) or {}
        ledger = _one(
            db,
            """
            SELECT COUNT(*) AS entries,
                   COALESCE(SUM(total_debit), 0) AS total_debit,
                   COALESCE(SUM(total_credit), 0) AS total_credit
            FROM journal_entries
            WHERE source_module = 'MARKETPLACE_SETTLEMENT' AND status = 'POSTED'
            """,
        ) or {}
        unbalanced = _count(
            "SELECT COUNT(*) AS c FROM journal_entries WHERE source_module = 'MARKETPLACE_SETTLEMENT' AND is_balanced = FALSE",
        )
        settled_without_journal = _count(
            "SELECT COUNT(*) AS c FROM marketplace_settlements WHERE status = 'SETTLED' AND journal_entry_number IS NULL",
        )
        amount_mismatches = _count(
            """
            SELECT COUNT(*) AS c FROM marketplace_settlements
            WHERE status = 'SETTLED'
              AND ROUND(net_amount + commission_amount + other_charges, 2) <> ROUND(gross_amount, 2)
            """,
        )
        total_debit = float(ledger.get("total_debit") or 0)
        total_credit = float(ledger.get("total_credit") or 0)
        return {
            "settlements": {
                "total_count": int(settlement_totals.get("total_count") or 0),
                "gross": float(settlement_totals.get("gross") or 0),
                "commission": float(settlement_totals.get("commission") or 0),
                "net": float(settlement_totals.get("net") or 0),
            },
            "settled": {
                "count": int(settled.get("settled_count") or 0),
                "gross": float(settled.get("gross") or 0),
                "commission": float(settled.get("commission") or 0),
                "net": float(settled.get("net") or 0),
            },
            "ledger": {
                "entries": int(ledger.get("entries") or 0),
                "total_debit": total_debit,
                "total_credit": total_credit,
                "difference": round(total_debit - total_credit, 2),
            },
            "exceptions": {
                "unbalanced_journal_entries": unbalanced,
                "settled_without_journal": settled_without_journal,
                "amount_mismatches": amount_mismatches,
            },
            "reconciled": bool(
                abs(total_debit - total_credit) < 0.01
                and unbalanced == 0
                and settled_without_journal == 0
                and amount_mismatches == 0
            ),
        }

    return router
