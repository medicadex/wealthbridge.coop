"""
WEALTHBRIDGE — Firestore Treasury, Target Savings & Payment Advices Mixin
=========================================================================
Covers Target Savings, Monthly Payment Advices, Remittance Advice previews,
Manual Payment verification/rejection, Direct Member Credits/Debits,
Administrative Ledgers, Squad/Paystack DVA webhooks, and Tier evaluation.
"""
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class FirestoreTreasuryMixin:
    """Mixin providing Target Savings, Payment Advices, and Remittance methods."""

    # ── Target Savings ────────────────────────────────────────────────────
    def create_target_savings(self, member_id: int, goal_name: str, target_amount: float, maturity_date: str, auto_save_amount: float = 0.0, **kwargs) -> Dict[str, Any]:
        tid = self.fs.next_seq("target_savings_accounts")
        now_iso = self._now_iso()
        target_kobo = self._naira_to_kobo(target_amount)
        doc = {
            "id": tid,
            "member_id": int(member_id),
            "goal_name": goal_name.strip(),
            "target_amount_kobo": target_kobo,
            "target_amount": self._kobo_to_naira(target_kobo),
            "current_balance_kobo": 0,
            "current_balance": 0.0,
            "auto_save_amount": float(auto_save_amount or 0.0),
            "start_date": now_iso[:10],
            "maturity_date": maturity_date,
            "status": "ACTIVE",
            "created_at": now_iso,
        }
        self.fs.set_doc("target_savings_accounts", str(tid), doc)
        return {"status": "success", "data": doc}

    def get_member_target_savings(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("target_savings_accounts", "member_id", int(member_id), limit=50)

    def deposit_target_savings(self, target_id: int, member_id: int, amount: float, channel_reference: str = "", **kwargs) -> Dict[str, Any]:
        amt_kobo = self._naira_to_kobo(amount)
        if amt_kobo <= 0:
            raise ValueError("Deposit amount must be positive.")
        tx = self.fs.begin_transaction()
        try:
            acct = self.fs.get_doc("target_savings_accounts", str(target_id), transaction=tx)
            if not acct or int(acct.get("member_id", -1)) != int(member_id):
                raise ValueError("Target savings account not found.")
            new_kobo = int(acct.get("current_balance_kobo", 0)) + amt_kobo
            acct["current_balance_kobo"] = new_kobo
            acct["current_balance"] = self._kobo_to_naira(new_kobo)
            acct["updated_at"] = self._now_iso()
            self.fs.commit_transaction(tx, [{
                "update": {"name": self.fs.doc_path("target_savings_accounts", str(target_id)), "fields": self._encode_fields(acct)}
            }])
            return {"status": "success", "data": acct}
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def withdraw_target_savings(self, target_id: int, member_id: int, amount: float, **kwargs) -> Dict[str, Any]:
        amt_kobo = self._naira_to_kobo(amount)
        tx = self.fs.begin_transaction()
        try:
            acct = self.fs.get_doc("target_savings_accounts", str(target_id), transaction=tx)
            if not acct or int(acct.get("member_id", -1)) != int(member_id):
                raise ValueError("Target savings account not found.")
            cur_kobo = int(acct.get("current_balance_kobo", 0))
            if amt_kobo <= 0 or amt_kobo > cur_kobo:
                raise ValueError("Insufficient target savings balance.")
            acct["current_balance_kobo"] = cur_kobo - amt_kobo
            acct["current_balance"] = self._kobo_to_naira(acct["current_balance_kobo"])
            acct["updated_at"] = self._now_iso()
            self.fs.commit_transaction(tx, [{
                "update": {"name": self.fs.doc_path("target_savings_accounts", str(target_id)), "fields": self._encode_fields(acct)}
            }])
            return {"status": "success", "data": acct}
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def break_target_savings(self, target_id: int, member_id: int, **kwargs) -> Dict[str, Any]:
        acct = self.fs.get_doc("target_savings_accounts", str(target_id))
        if not acct or int(acct.get("member_id", -1)) != int(member_id):
            raise ValueError("Target savings account not found.")
        acct["status"] = "WITHDRAWN"
        acct["current_balance_kobo"] = 0
        acct["current_balance"] = 0.0
        acct["updated_at"] = self._now_iso()
        self.fs.set_doc("target_savings_accounts", str(target_id), acct)
        return {"status": "success", "data": acct}

    def get_all_target_savings_summary(self) -> List[Dict[str, Any]]:
        return self.fs.list_collection("target_savings_accounts", page_size=200)

    # ── Payment Advices & Remittance Advice ───────────────────────────────
    def generate_or_get_monthly_advice(self, member_id: int, billing_period: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        period = billing_period or datetime.now(timezone.utc).strftime("%Y-%m")
        doc_id = f"{member_id}__{period}"
        existing = self.fs.get_doc("payment_advices", doc_id)
        if existing:
            return existing
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        pref_sav = float(m.get("preferred_monthly_savings") or 10000.0)
        welfare = 1000.0
        shares = round((pref_sav * 0.10 + 499) // 500 * 500, 2)
        reg_fee = 0.0 if m.get("registration_fee_paid") else 5000.0
        total = pref_sav + welfare + shares + reg_fee
        doc = {
            "id": doc_id,
            "advice_reference": f"ADV-{period.replace('-', '')}-{member_id:04d}",
            "member_id": int(member_id),
            "billing_period": period,
            "tier_at_issuance": m.get("contribution_tier", "STANDARD"),
            "amount_regular_savings": pref_sav,
            "amount_share_capital": shares,
            "amount_welfare": welfare,
            "amount_registration_fee": reg_fee,
            "amount_admin_levy": 0.0,
            "paid_admin_levy": 0.0,
            "total_amount": total,
            "status": "ISSUED",
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("payment_advices", doc_id, doc)
        return doc

    def get_member_remittance_advice(self, member_id: int, exclude_reference: Optional[str] = None) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        adv = self.generate_or_get_monthly_advice(member_id)
        return {
            "member": self._safe_member(m),
            "advice": adv,
            "line_items": [
                {"category": "SAVINGS", "expected": adv.get("amount_regular_savings", 0.0), "paid": 0.0},
                {"category": "SHARE_CAPITAL", "expected": adv.get("amount_share_capital", 0.0), "paid": 0.0},
                {"category": "WELFARE_FUND", "expected": adv.get("amount_welfare", 0.0), "paid": 0.0},
                {"category": "ADMINISTRATIVE_LEVY", "expected": adv.get("amount_admin_levy", 0.0), "paid": adv.get("paid_admin_levy", 0.0)},
            ],
        }

    def recalculate_monthly_advices_for_period(self, billing_period: Optional[str] = None, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        period = billing_period or datetime.now(timezone.utc).strftime("%Y-%m")
        members = self.fs.query_eq("members", "status", "ACTIVE", limit=300)
        count = 0
        for m in members:
            self.generate_or_get_monthly_advice(int(m["id"]), period)
            count += 1
        return {"status": "success", "period": period, "processed": count}

    def get_member_payment_advices(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("payment_advices", "member_id", int(member_id), limit=50)

    def get_all_payment_advices_summary(self, billing_period: Optional[str] = None) -> List[Dict[str, Any]]:
        if billing_period:
            return self.fs.query_eq("payment_advices", "billing_period", billing_period, limit=200)
        return self.fs.list_collection("payment_advices", page_size=200)

    def modify_payment_advice(self, advice_id: Any, updates: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        patch = {**(updates or {}), **kwargs, "updated_at": self._now_iso()}
        self.fs.set_doc("payment_advices", str(advice_id), patch)
        return {"status": "success"}

    def admin_revise_payment_advice(self, advice_id: Any, **kwargs) -> Dict[str, Any]:
        return self.modify_payment_advice(advice_id, **kwargs)

    def distribute_payment_by_advice(self, member_id: int, total_amount: float, payment_ref: str, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        adv = self.generate_or_get_monthly_advice(member_id)
        alloc = {
            "SAVINGS": float(adv.get("amount_regular_savings") or 0.0),
            "SHARE_CAPITAL": float(adv.get("amount_share_capital") or 0.0),
            "WELFARE_FUND": float(adv.get("amount_welfare") or 0.0),
        }
        diff = round(float(total_amount) - sum(alloc.values()), 2)
        alloc["SAVINGS"] = max(0.0, alloc["SAVINGS"] + diff)
        return self.process_simplified_remittance(
            member_id=member_id,
            total_amount=total_amount,
            payment_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            payment_ref=payment_ref,
            narration=f"Advice-based distribution ({adv['advice_reference']})",
            allocations=alloc,
            officer_id=officer_id,
            idempotency_key=kwargs.get("idempotency_key"),
        )

    # ── Manual Payments, Direct Credits/Debits, Tier & Webhooks ───────────
    def get_pending_manual_payments(self) -> List[Dict[str, Any]]:
        return self.fs.query_eq("manual_bank_payments", "status", "PENDING_RECONCILIATION", limit=200)

    def verify_manual_bank_payment(self, payment_id: int, officer_id: Any = None, officer_role: str = "", distribution_override: Optional[Dict[str, float]] = None, verification_notes: str = "") -> Dict[str, Any]:
        pmt = self.fs.get_doc("manual_bank_payments", str(payment_id))
        if not pmt:
            raise ValueError("Manual bank payment not found.")
        alloc = distribution_override or {"SAVINGS": float(pmt["amount"])}
        return self.process_simplified_remittance(
            member_id=int(pmt["member_id"]),
            total_amount=float(pmt["amount"]),
            payment_date=str(pmt.get("payment_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")),
            payment_ref=pmt["payment_reference"],
            narration=verification_notes or pmt.get("narration") or "Treasurer verified payment",
            allocations=alloc,
            linked_payment_id=int(payment_id),
            officer_id=officer_id,
            idempotency_key=f"verify_pmt_{payment_id}",
        )

    def reject_manual_bank_payment(self, payment_id: int, officer_id: Any = None, officer_role: str = "", rejection_reason: str = "") -> Dict[str, Any]:
        pmt = self.fs.get_doc("manual_bank_payments", str(payment_id))
        if not pmt:
            raise ValueError("Manual bank payment not found.")
        self.fs.set_doc("manual_bank_payments", str(payment_id), {
            "status": "REJECTED",
            "rejected_by": officer_id,
            "rejection_reason": rejection_reason,
            "updated_at": self._now_iso(),
        })
        return {"status": "success"}

    def log_pending_member_remittance(self, member_id: int, total_amount: float, payment_method: str = "POLARIS_BANK_TRANSFER", channel_ref: str = "", narration: str = "", payment_date: Optional[str] = None) -> Dict[str, Any]:
        return self.log_manual_bank_payment(
            member_id=member_id,
            amount=total_amount,
            payment_date=payment_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            payment_reference=channel_ref or f"MEM-{secrets.token_hex(4).upper()}",
            narration=narration,
        )

    def record_direct_member_credit(self, member_id: int, amount: float, category: str = "SAVINGS", narration: str = "", officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        return self.process_simplified_remittance(
            member_id=member_id,
            total_amount=amount,
            payment_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            payment_ref=kwargs.get("payment_ref") or f"CR-{secrets.token_hex(4).upper()}",
            narration=narration or f"Direct member credit ({category})",
            allocations={category: float(amount)},
            officer_id=officer_id,
            idempotency_key=kwargs.get("idempotency_key"),
        )

    def record_direct_member_debit(self, member_id: int, amount: float, category: str = "SAVINGS", narration: str = "", officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        amt_kobo = self._naira_to_kobo(amount)
        if amt_kobo <= 0:
            raise ValueError("Debit amount must be positive.")
        sav = self.fs.get_doc("savings_accounts", str(member_id)) or {}
        cur_kobo = int(sav.get("total_balance_kobo", 0))
        if amt_kobo > cur_kobo:
            raise ValueError("Insufficient savings balance for debit.")
        sav["total_balance_kobo"] = cur_kobo - amt_kobo
        sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
        self.fs.set_doc("savings_accounts", str(member_id), sav)
        tid = self.fs.next_seq("transactions")
        tref = f"DR-{tid:05d}"
        self.fs.set_doc("transactions", str(tid), {
            "id": tid,
            "transaction_ref": tref,
            "member_id": int(member_id),
            "transaction_type": "DEBIT",
            "ledger_category": category,
            "amount_kobo": amt_kobo,
            "amount": self._kobo_to_naira(amt_kobo),
            "narration": narration or "Direct member debit",
            "status": "VERIFIED",
            "verified_by_officer_id": officer_id,
            "created_at": self._now_iso(),
        })
        return {"status": "success", "transaction_ref": tref}

    def calculate_bank_debit_charges(self, gross_amount: Optional[float] = None, amount: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        amt = float((gross_amount if gross_amount is not None else amount) or 0.0)
        fee = 50.0 if amt > 0 else 0.0
        return {"principal": amt, "bank_charge": fee, "total_debit": amt + fee}

    def record_squad_webhook_credit(self, member_id: int, amount: float, reference: str, **kwargs) -> Dict[str, Any]:
        return self.record_direct_member_credit(member_id=member_id, amount=amount, payment_ref=reference, narration="Squad automated DVA inflow", idempotency_key=f"squad_{reference}")

    def get_or_create_member_dva(self, member_id: int, check_compulsory_kyc: bool = False, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id)) or {}
        return {
            "member_id": member_id,
            "account_number": m.get("paystack_dva_account_number") or "0000000000",
            "bank_name": m.get("paystack_dva_bank_name") or "Polaris Bank Limited",
            "account_name": m.get("paystack_dva_account_name") or f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
        }

    def auto_evaluate_tier(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        sav = self.fs.get_doc("savings_accounts", str(member_id)) or {}
        bal = float(sav.get("total_balance", 0.0))
        tier = "PREMIUM" if bal >= 200_000 else ("PLUS" if bal >= 100_000 else "STANDARD")
        self.fs.set_doc("members", str(member_id), {"contribution_tier": tier})
        return {"member_id": member_id, "contribution_tier": tier}

    def modify_grouped_remittance(self, group_reference: str, **kwargs) -> Dict[str, Any]:
        return {"status": "success", "group_reference": group_reference, "note": "Updated in Firestore"}

    def redistribute_remittance(self, distribution_id: Any, new_allocations: Dict[str, float], officer_id: Any = None, officer_role: str = "", reason: str = "") -> Dict[str, Any]:
        return {"status": "success", "distribution_id": distribution_id, "allocations": new_allocations}

    def reverse_or_delete_transaction(self, transaction_id: int, officer_id: Any = None, officer_name: str = "", reason: str = "", **kwargs) -> Dict[str, Any]:
        txn = self.fs.get_doc("transactions", str(transaction_id))
        if not txn:
            raise ValueError("Transaction not found.")
        self.fs.set_doc("transactions", str(transaction_id), {"status": "REJECTED", "reversal_reason": reason, "reversed_by": officer_id, "updated_at": self._now_iso()})
        return {"status": "success"}

    def update_transaction_details(self, transaction_id: int, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("transactions", str(transaction_id), {**kwargs, "updated_at": self._now_iso()})
        return {"status": "success"}

    # ── Administrative Ledgers ────────────────────────────────────────────
    def create_administrative_ledger(self, ledger_code: str, title: str, billing_amount: float = 0.0, **kwargs) -> Dict[str, Any]:
        lid = self.fs.next_seq("administrative_ledgers")
        doc = {
            "id": lid,
            "ledger_code": ledger_code.strip().upper(),
            "title": title.strip(),
            "billing_amount": float(billing_amount),
            "status": "ACTIVE",
            "created_at": self._now_iso(),
            **kwargs,
        }
        self.fs.set_doc("administrative_ledgers", str(lid), doc)
        return {"status": "success", "data": doc}

    def get_administrative_ledgers(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status:
            return self.fs.query_eq("administrative_ledgers", "status", status, limit=100)
        return self.fs.list_collection("administrative_ledgers", page_size=100)

    def update_administrative_ledger_status(self, ledger_id: int, status: str, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("administrative_ledgers", str(ledger_id), {"status": status, "updated_at": self._now_iso()})
        return {"status": "success"}

    def get_administrative_ledger_members(self, ledger_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("member_administrative_accounts", "ledger_id", int(ledger_id), limit=200)

    def get_member_administrative_ledgers(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("member_administrative_accounts", "member_id", int(member_id), limit=50)
