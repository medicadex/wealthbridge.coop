"""
WEALTHBRIDGE — Firestore Treasury, Target Savings & Payment Advices Mixin
=========================================================================
Covers Target Savings, Monthly Payment Advices, Remittance Advice previews,
Manual Payment verification/rejection, Direct Member Credits/Debits,
Administrative Ledgers, Squad/Paystack DVA webhooks, and Tier evaluation.
"""
import secrets
import time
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
            try:
                from email_service import dispatch_transaction_alert_email
                dispatch_transaction_alert_email(
                    db=self,
                    member_id=int(member_id),
                    direction="CREDIT",
                    total_amount=self._kobo_to_naira(amt_kobo),
                    reference=channel_reference or f"TGT-{target_id}",
                    narration=f"Target Savings Deposit ({acct.get('plan_name') or 'Vault'})",
                    breakdown={"TARGET_SAVINGS": self._kobo_to_naira(amt_kobo)},
                )
            except Exception:
                pass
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
            try:
                from email_service import dispatch_transaction_alert_email
                dispatch_transaction_alert_email(
                    db=self,
                    member_id=int(member_id),
                    direction="DEBIT",
                    total_amount=self._kobo_to_naira(amt_kobo),
                    reference=f"TGT-DR-{target_id}",
                    narration=f"Target Savings Withdrawal ({acct.get('plan_name') or 'Vault'})",
                    breakdown={"TARGET_SAVINGS": self._kobo_to_naira(amt_kobo)},
                )
            except Exception:
                pass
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
    @staticmethod
    def _ym_range(start_ym: str, end_ym_exclusive: str) -> List[str]:
        """Generates YYYY-MM strings from start_ym (inclusive) up to end_ym_exclusive (exclusive)."""
        try:
            sy, sm = int(start_ym[:4]), int(start_ym[5:7])
            ey, em = int(end_ym_exclusive[:4]), int(end_ym_exclusive[5:7])
        except Exception:
            return []
        months: List[str] = []
        y, m = sy, sm
        while (y, m) < (ey, em) and len(months) < 36:
            months.append(f"{y:04d}-{m:02d}")
            m += 1
            if m > 12:
                m = 1
                y += 1
        return months

    def _member_reg_ym(self, m: Dict[str, Any], fallback_period: str) -> str:
        raw = str(m.get("admission_date") or m.get("created_at") or "").strip()
        if len(raw) >= 7 and raw[4] == "-":
            return raw[:7]
        return fallback_period

    def _monthly_compulsory_dues_rates(self) -> Dict[str, float]:
        welfare = 1000.0
        admin_levy = 0.0
        try:
            cfg = self.get_system_config() if hasattr(self, "get_system_config") else {}
            if cfg and cfg.get("WELFARE_MONTHLY_LEVY") is not None:
                welfare = float(cfg["WELFARE_MONTHLY_LEVY"])
        except Exception:
            pass
        try:
            for al in self.fs.list_collection("administrative_ledgers", page_size=100):
                if str(al.get("status") or "").upper() == "ACTIVE" and al.get("is_mandatory"):
                    admin_levy += float(al.get("billing_amount") or 0.0)
        except Exception:
            pass
        return {"welfare": round(welfare, 2), "admin_levy": round(admin_levy, 2)}

    def _monthly_target_savings_rate(self, member_id: int) -> float:
        total = 0.0
        try:
            tgts = self.fs.query_eq("target_savings_accounts", "member_id", int(member_id), limit=50)
            for t in tgts:
                if str(t.get("status") or "").upper() == "ACTIVE":
                    total += float(t.get("auto_save_amount") or 0.0)
        except Exception:
            pass
        try:
            grows = self.fs.query_eq("group_target_members", "member_id", int(member_id), limit=50)
            for gr in grows:
                if str(gr.get("status") or "").upper() == "ACCEPTED" and gr.get("include_in_advice") and float(gr.get("monthly_pledge") or 0.0) > 0:
                    grp = self.fs.get_doc("group_target_savings", str(gr.get("group_id")))
                    if grp and str(grp.get("status") or "").upper() == "ACTIVE":
                        total += float(gr.get("monthly_pledge") or 0.0)
        except Exception:
            pass
        return round(total, 2)

    def _compute_prior_unpaid_dues_and_targets(
        self,
        member_id: int,
        reg_ym: str,
        current_period: str,
        rates: Dict[str, float],
        target_rate: float,
        advice_by_period: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, float]:
        """Sums unpaid prior-month compulsory dues (Welfare + Admin Levy) and Target Savings per bucket. Savings/Shares do NOT carry over."""
        prior_months = self._ym_range(reg_ym, current_period)
        if not prior_months:
            return {"welfare": 0.0, "admin_levy": 0.0, "target_savings": 0.0}
        txns = [
            t for t in self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
            if str(t.get("transaction_type") or "").upper() == "CREDIT"
            and str(t.get("status") or "").upper() != "REVERSED"
        ]
        if advice_by_period is None:
            adv_rows = self.fs.query_eq("payment_advices", "member_id", int(member_id), limit=100)
            advice_by_period = {str(a.get("billing_period") or ""): a for a in adv_rows if a.get("billing_period")}
        # Track cumulative billed vs cumulative paid across prior months so payments recorded in any prior month offset cleanly
        exp_wlf = exp_adm = exp_tgt = 0.0
        paid_wlf = paid_adm = paid_tgt = 0.0
        for ym in prior_months:
            adv = advice_by_period.get(ym)
            exp_wlf += float(adv.get("base_welfare")) if (adv and adv.get("base_welfare") is not None) else (float(adv.get("amount_welfare")) if (adv and adv.get("amount_welfare") is not None and not adv.get("rolled_dues_in")) else rates["welfare"])
            exp_adm += float(adv.get("base_admin_levy")) if (adv and adv.get("base_admin_levy") is not None) else (float(adv.get("amount_admin_levy")) if (adv and adv.get("amount_admin_levy") is not None and not adv.get("rolled_dues_in")) else rates["admin_levy"])
            exp_tgt += float(adv.get("base_target_savings")) if (adv and adv.get("base_target_savings") is not None) else (float(adv.get("amount_target_savings")) if (adv and adv.get("amount_target_savings") is not None and not adv.get("rolled_dues_in")) else target_rate)
            ym_txns = [t for t in txns if str(t.get("transaction_date") or t.get("created_at") or "").startswith(ym)]
            tx_w = sum(float(t.get("amount") or 0.0) for t in ym_txns if str(t.get("ledger_category") or "").upper() == "WELFARE_FUND")
            tx_a = sum(float(t.get("amount") or 0.0) for t in ym_txns if str(t.get("ledger_category") or "").upper() == "ADMINISTRATIVE_LEVY")
            tx_t = sum(float(t.get("amount") or 0.0) for t in ym_txns if str(t.get("ledger_category") or "").upper() == "TARGET_SAVINGS")
            paid_wlf += max(float(adv.get("paid_welfare") or 0.0) if adv else 0.0, tx_w)
            paid_adm += max(float(adv.get("paid_admin_levy") or 0.0) if adv else 0.0, tx_a)
            paid_tgt += max(float(adv.get("paid_targets") or 0.0) if adv else 0.0, tx_t)
        return {
            "welfare": max(0.0, round(exp_wlf - paid_wlf, 2)),
            "admin_levy": max(0.0, round(exp_adm - paid_adm, 2)),
            "target_savings": max(0.0, round(exp_tgt - paid_tgt, 2)),
        }

    # Ledger categories mapped to the advice's paid_* counters.
    _LEDGER_PAID_KEYS = {
        "WELFARE_FUND": "paid_welfare",
        "ADMINISTRATIVE_LEVY": "paid_admin_levy",
        "TARGET_SAVINGS": "paid_targets",
        "SHARE_CAPITAL": "paid_shares",
        "SAVINGS": "paid_savings",
        "REGISTRATION_FEE": "paid_registration",
        "LOAN_REPAYMENT": "paid_loan",
        "DISCIPLINARY_FINE": "paid_fines",
    }

    @staticmethod
    def _advice_doc_id(adv: Dict[str, Any], member_id: Any) -> str:
        """Returns an advice's real Firestore document path. Advice documents are keyed
        ``{member_id}__{period}``; the stored ``id`` field is a legacy numeric sequence
        and must never be used as a document path (writing to it updates the wrong doc)."""
        return str(adv.get("_doc_id") or f"{member_id}__{adv.get('billing_period')}")

    def _reconcile_advice_paid_from_ledger(self, advice: Dict[str, Any], member_id: int) -> bool:
        """Keeps an advice's paid counters truthful when a payment reaches the ledger
        through a channel that did not also update the advice document (Squad webhook,
        manual verification, direct credit). Re-derives each paid_* bucket from the
        member's non-reversed CREDIT transactions dated in the billing month and adopts
        the larger figure, so a genuine recorded payment is never lost."""
        period = str(advice.get("billing_period") or "")
        if len(period) != 7:
            return False
        all_month_txns = [
            t for t in self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
            if str(t.get("transaction_type") or "").upper() == "CREDIT"
            and str(t.get("transaction_date") or t.get("created_at") or "")[:7] == period
        ]
        txns = [t for t in all_month_txns if str(t.get("status") or "").upper() != "REVERSED"]
        has_reversed = len(txns) < len(all_month_txns)
        if not txns and not has_reversed:
            return False
        changed = False
        bucket_total = 0.0
        for cat, key in self._LEDGER_PAID_KEYS.items():
            tx_sum = round(sum(float(t.get("amount") or 0.0) for t in txns
                               if str(t.get("ledger_category") or "").upper() == cat), 2)
            current = float(advice.get(key) or 0.0)
            if has_reversed:
                effective = tx_sum
                if abs(effective - current) > 0.01:
                    advice[key] = effective
                    changed = True
            else:
                effective = tx_sum if tx_sum > current else current
                if tx_sum > current + 0.01:
                    advice[key] = tx_sum
                    changed = True
            bucket_total += effective
        bucket_total = round(bucket_total, 2)
        cur_tot_paid = float(advice.get("total_amount_paid") or 0.0)
        if (has_reversed and abs(bucket_total - cur_tot_paid) > 0.01) or (bucket_total > cur_tot_paid + 0.01):
            advice["total_amount_paid"] = bucket_total
            changed = True
        if not changed:
            return False
        tot_exp = float(advice.get("total_expected_amount") or advice.get("total_amount") or 0.0)
        tot_paid = float(advice["total_amount_paid"])
        out_bal = max(0.0, round(tot_exp - tot_paid, 2))
        advice["outstanding_balance"] = out_bal
        advice["status"] = "FULLY_SETTLED" if out_bal <= 0.01 else ("PARTIALLY_PAID" if tot_paid > 0 else "DUE")
        advice["updated_at"] = self._now_iso()
        docid = self._advice_doc_id(advice, member_id)
        # ``_doc_id`` is injected on read, not a real field — never persist it, and
        # keep the stored ``id`` aligned with the canonical document path.
        advice.pop("_doc_id", None)
        advice["id"] = docid
        self.fs.set_doc("payment_advices", docid, advice)
        return True

    # ── Compulsory Dues Audit (Secretariat reconciliation desk) ───────────
    @staticmethod
    def _dues_audit_months(reg_ym: str, period_ym: str) -> List[str]:
        """Inclusive list of YYYY-MM strings from reg_ym through period_ym (no 36-month cap)."""
        try:
            y, m = int(reg_ym[:4]), int(reg_ym[5:7])
            ey, em = int(period_ym[:4]), int(period_ym[5:7])
        except Exception:
            return []
        months: List[str] = []
        while (y, m) <= (ey, em):
            months.append(f"{y:04d}-{m:02d}")
            m += 1
            if m > 12:
                m = 1
                y += 1
        return months

    @staticmethod
    def _sum_dues_credits(txns: List[Dict[str, Any]], category: str, before_ym: Optional[str] = None) -> float:
        """Sums non-reversed CREDIT transactions whose ledger_category matches `category`.
        When `before_ym` is given, only transactions dated strictly before that month count."""
        total = 0.0
        for t in txns:
            if str(t.get("transaction_type") or "").upper() != "CREDIT":
                continue
            if str(t.get("status") or "").upper() == "REVERSED":
                continue
            if str(t.get("ledger_category") or "").upper() != category:
                continue
            if before_ym:
                tdate = str(t.get("transaction_date") or t.get("created_at") or "")
                if not (len(tdate) >= 7 and tdate[:7] < before_ym):
                    continue
            total += float(t.get("amount") or 0.0)
        return round(total, 2)

    def _audit_member_dues_row(
        self,
        m: Dict[str, Any],
        period: str,
        welfare_rate: float,
        admin_rate: float,
        member_txns: List[Dict[str, Any]],
        member_adv: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        mid = m.get("id")
        first = str(m.get("first_name") or "").strip()
        last = str(m.get("last_name") or "").strip()
        name = str(m.get("full_name") or "").strip() or f"{first} {last}".strip() or f"Member #{mid}"
        status_val = str(m.get("status") or m.get("membership_status") or "").upper()
        raw_reg = str(m.get("admission_date") or m.get("created_at") or "").strip()
        reg_ym = raw_reg[:7] if (len(raw_reg) >= 7 and raw_reg[4] == "-") else ""
        # Dues only accrue for members actually on the register (active/suspended).
        applicable = status_val in ("ACTIVE", "SUSPENDED")

        paid_w = self._sum_dues_credits(member_txns, "WELFARE_FUND")
        paid_a = self._sum_dues_credits(member_txns, "ADMINISTRATIVE_LEVY")
        # Some payments were posted on advice rows without a matching ledger-category
        # transaction; take the larger of the two so nothing is double-counted.
        paid_w = max(paid_w, round(sum(float(a.get("paid_welfare") or 0.0) for a in member_adv), 2))
        paid_a = max(paid_a, round(sum(float(a.get("paid_admin_levy") or 0.0) for a in member_adv), 2))

        months = self._dues_audit_months(reg_ym, period) if (reg_ym and applicable) else []
        month_count = len(months)
        exp_w = round(welfare_rate * month_count, 2)
        exp_a = round(admin_rate * month_count, 2)

        missing_w = round(max(0.0, exp_w - paid_w), 2) if applicable else 0.0
        missing_a = round(max(0.0, exp_a - paid_a), 2) if applicable else 0.0
        over_w = round(max(0.0, paid_w - exp_w), 2) if applicable else 0.0
        over_a = round(max(0.0, paid_a - exp_a), 2) if applicable else 0.0

        # Anomaly: an advice was issued (and billed) for a month before the member joined.
        pre_join_advice_months: List[str] = []
        if reg_ym:
            for a in member_adv:
                bp = str(a.get("billing_period") or "")
                if bp and bp < reg_ym:
                    billed = float(a.get("amount_welfare") or 0.0) + float(a.get("amount_admin_levy") or 0.0)
                    if billed > 0.01:
                        pre_join_advice_months.append(bp)
        # Anomaly: dues actually paid for a month before the member joined.
        pre_join_paid = 0.0
        if reg_ym:
            pre_join_paid = round(
                self._sum_dues_credits(member_txns, "WELFARE_FUND", before_ym=reg_ym)
                + self._sum_dues_credits(member_txns, "ADMINISTRATIVE_LEVY", before_ym=reg_ym),
                2,
            )

        return {
            "member_id": mid,
            "member_code": m.get("member_code") or "",
            "member_name": name,
            "membership_status": status_val or "UNKNOWN",
            "contribution_tier": m.get("contribution_tier") or "STANDARD",
            "dues_applicable": applicable,
            "registration_date": raw_reg[:10],
            "registration_month": reg_ym,
            "months_accrued": month_count,
            "welfare": {"rate": welfare_rate, "expected": exp_w, "paid": paid_w, "missing": missing_w, "overpaid": over_w},
            "admin_levy": {"rate": admin_rate, "expected": exp_a, "paid": paid_a, "missing": missing_a, "overpaid": over_a},
            "total_missing": round(missing_w + missing_a, 2),
            "total_overpaid": round(over_w + over_a, 2),
            "pre_join_advice_months": sorted(pre_join_advice_months),
            "pre_join_paid": pre_join_paid,
        }

    def run_member_dues_audit(
        self,
        as_of_period: Optional[str] = None,
        member_id: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Audits every member's compulsory dues against the bylaw rule that dues
        accrue monthly from the member's admission (join) month.

        Establishes, per member: the registration/dues-start month, the expected
        vs collected Welfare Fund and Development/Administrative Levy ("dev due"),
        arrears (missing), overpayments, and any pre-join billing/payment anomalies.
        """
        period = str(as_of_period or "").strip() or datetime.now(timezone.utc).strftime("%Y-%m")
        try:
            int(period[:4]); int(period[5:7])
        except Exception:
            period = datetime.now(timezone.utc).strftime("%Y-%m")

        rates = self._monthly_compulsory_dues_rates()
        welfare_rate = float(rates.get("welfare") or 0.0)
        admin_rate = float(rates.get("admin_levy") or 0.0)

        if member_id:
            one = self.fs.get_doc("members", str(member_id))
            members = [one] if one else []
        else:
            members = self.fs.list_collection("members", page_size=10000)

        # Index advices and transactions by member in one full read each
        # (quota-friendly: 2 collection scans instead of per-member queries).
        adv_by_member: Dict[str, List[Dict[str, Any]]] = {}
        for a in self.fs.list_collection("payment_advices", page_size=10000):
            adv_by_member.setdefault(str(a.get("member_id")), []).append(a)
        txn_by_member: Dict[str, List[Dict[str, Any]]] = {}
        for t in self.fs.list_collection("transactions", page_size=10000):
            txn_by_member.setdefault(str(t.get("member_id")), []).append(t)

        rows = [
            self._audit_member_dues_row(
                m, period, welfare_rate, admin_rate,
                txn_by_member.get(str(m.get("id")), []),
                adv_by_member.get(str(m.get("id")), []),
            )
            for m in members
        ]
        rows.sort(key=lambda r: (r["total_missing"] + r["total_overpaid"], r["pre_join_paid"]), reverse=True)

        summary = {
            "as_of_period": period,
            "welfare_monthly_rate": welfare_rate,
            "admin_levy_monthly_rate": admin_rate,
            "total_members": len(rows),
            "members_with_arrears": sum(1 for r in rows if r["total_missing"] > 0.01),
            "members_with_overpayment": sum(1 for r in rows if r["total_overpaid"] > 0.01),
            "members_with_prejoin_billing": sum(1 for r in rows if r["pre_join_advice_months"]),
            "members_with_prejoin_payment": sum(1 for r in rows if r["pre_join_paid"] > 0.01),
            "total_welfare_missing": round(sum(r["welfare"]["missing"] for r in rows), 2),
            "total_admin_missing": round(sum(r["admin_levy"]["missing"] for r in rows), 2),
            "total_welfare_overpaid": round(sum(r["welfare"]["overpaid"] for r in rows), 2),
            "total_admin_overpaid": round(sum(r["admin_levy"]["overpaid"] for r in rows), 2),
            "total_missing": round(sum(r["total_missing"] for r in rows), 2),
            "total_overpaid": round(sum(r["total_overpaid"] for r in rows), 2),
        }
        return {"status": "success", "summary": summary, "members": rows}

    def generate_or_get_monthly_advice(self, member_id: int, billing_period: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        period = billing_period or datetime.now(timezone.utc).strftime("%Y-%m")
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")

        reg_ym = self._member_reg_ym(m, period)
        rates = self._monthly_compulsory_dues_rates()
        target_rate = self._monthly_target_savings_rate(member_id)
        is_before_reg = period < reg_ym

        doc_id = f"{member_id}__{period}"
        adv_rows = self.fs.query_eq("payment_advices", "member_id", int(member_id), limit=100)
        # Advice documents are canonically keyed ``{member_id}__{period}``. Legacy
        # duplicates named by the old numeric sequence id may still exist; always
        # prefer the canonical document so reads and writes stay on one record.
        advice_by_period: Dict[str, Dict[str, Any]] = {}
        for a in adv_rows:
            per = str(a.get("billing_period") or "")
            if not per:
                continue
            if per not in advice_by_period or str(a.get("_doc_id") or "") == f"{member_id}__{per}":
                advice_by_period[per] = a
        existing = self.fs.get_doc("payment_advices", doc_id) or advice_by_period.get(period)
        if existing:
            # Re-derive paid counters from the ledger first: a payment posted through a
            # channel that bypassed the advice document would otherwise make this advice
            # (and the rolling arrears it feeds) understate what the member has paid.
            self._reconcile_advice_paid_from_ledger(existing, member_id)
            if not is_before_reg and existing.get("status") != "FULLY_SETTLED":
                prior = self._compute_prior_unpaid_dues_and_targets(member_id, reg_ym, period, rates, target_rate, advice_by_period=advice_by_period)
                base_w = float(existing.get("base_welfare") if existing.get("base_welfare") is not None else rates["welfare"])
                base_a = float(existing.get("base_admin_levy") if existing.get("base_admin_levy") is not None else rates["admin_levy"])
                base_t = float(existing.get("base_target_savings") if existing.get("base_target_savings") is not None else target_rate)
                new_w = round(base_w + prior["welfare"], 2)
                new_a = round(base_a + prior["admin_levy"], 2)
                new_t = round(base_t + prior["target_savings"], 2)
                if (
                    abs(new_w - float(existing.get("amount_welfare") or 0.0)) > 0.01
                    or abs(new_a - float(existing.get("amount_admin_levy") or 0.0)) > 0.01
                    or abs(new_t - float(existing.get("amount_target_savings") or 0.0)) > 0.01
                    or float(existing.get("amount_arrears") or 0.0) != 0.0
                ):
                    existing["base_welfare"] = base_w
                    existing["base_admin_levy"] = base_a
                    existing["base_target_savings"] = base_t
                    existing["rolled_dues_in"] = True
                    existing["amount_welfare"] = new_w
                    existing["amount_admin_levy"] = new_a
                    existing["amount_target_savings"] = new_t
                    existing["amount_arrears"] = 0.0
                    tot_exp = round(
                        float(existing.get("amount_fines") or 0.0)
                        + float(existing.get("amount_registration_fee") or 0.0)
                        + float(existing.get("amount_loan_repayment") or 0.0)
                        + new_w + new_a + new_t
                        + float(existing.get("amount_share_capital") or 0.0)
                        + float(existing.get("amount_regular_savings") or 0.0),
                        2,
                    )
                    tot_paid = float(existing.get("total_amount_paid") or 0.0)
                    existing["total_expected_amount"] = tot_exp
                    existing["total_amount"] = tot_exp
                    existing["outstanding_balance"] = max(0.0, round(tot_exp - tot_paid, 2))
                    existing["updated_at"] = self._now_iso()
                    self.fs.set_doc("payment_advices", doc_id, existing)
            return existing

        if is_before_reg:
            pref_sav = shares = base_w = base_a = base_t = welfare = admin_levy = target_savings = reg_fee = 0.0
        else:
            prior = self._compute_prior_unpaid_dues_and_targets(member_id, reg_ym, period, rates, target_rate, advice_by_period=advice_by_period)
            pref_sav = float(m.get("preferred_monthly_savings") or 10000.0)
            base_w = rates["welfare"]
            base_a = rates["admin_levy"]
            base_t = target_rate
            welfare = round(base_w + prior["welfare"], 2)
            admin_levy = round(base_a + prior["admin_levy"], 2)
            target_savings = round(base_t + prior["target_savings"], 2)
            shares = round((pref_sav * 0.10 + 499) // 500 * 500, 2)
            reg_fee = 0.0
            if not m.get("registration_fee_paid"):
                try:
                    cfg = self.get_system_config() if hasattr(self, "get_system_config") else {}
                    reg_fee = float((cfg or {}).get("REGISTRATION_FEE") or 2000.0) + float((cfg or {}).get("PASSBOOK_FEE") or 1000.0)
                except Exception:
                    reg_fee = 3000.0

        total = round(pref_sav + welfare + admin_levy + target_savings + shares + reg_fee, 2)
        doc = {
            "id": doc_id,
            "advice_reference": f"ADV-{period.replace('-', '')}-{member_id:04d}",
            "member_id": int(member_id),
            "billing_period": period,
            "tier_at_issuance": m.get("contribution_tier", "STANDARD"),
            "base_welfare": base_w,
            "base_admin_levy": base_a,
            "base_target_savings": base_t,
            "rolled_dues_in": True,
            "amount_regular_savings": pref_sav,
            "amount_share_capital": shares,
            "amount_welfare": welfare,
            "amount_registration_fee": reg_fee,
            "amount_admin_levy": admin_levy,
            "amount_arrears": 0.0,
            "amount_fines": 0.0,
            "amount_loan_repayment": 0.0,
            "amount_target_savings": target_savings,
            "paid_fines": 0.0,
            "paid_registration": 0.0,
            "paid_loan": 0.0,
            "paid_welfare": 0.0,
            "paid_admin_levy": 0.0,
            "paid_arrears": 0.0,
            "paid_shares": 0.0,
            "paid_savings": 0.0,
            "paid_targets": 0.0,
            "total_amount_paid": 0.0,
            "total_expected_amount": total,
            "total_amount": total,
            "outstanding_balance": total,
            "status": "FULLY_SETTLED" if total <= 0 else "DUE",
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("payment_advices", doc_id, doc)
        # A member may have already paid this month before the advice was first issued;
        # fold those ledger payments into the fresh advice so it is not shown as unpaid.
        self._reconcile_advice_paid_from_ledger(doc, member_id)
        return doc

    def get_member_remittance_advice(self, member_id: int, exclude_reference: Optional[str] = None) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        adv = self.generate_or_get_monthly_advice(member_id)
        safe_m = self._safe_member(m)
        safe_m.pop("passport_photo", None)
        safe_m["tier"] = str(m.get("contribution_tier") or "STANDARD").upper()

        loans = self.fs.query_eq("loans", "member_id", int(member_id), limit=50)
        approved_loans = [
            {
                "id": l.get("id"),
                "loan_reference": l.get("loan_reference") or f"LN-{l.get('id')}",
                "status": l.get("status"),
                "outstanding_balance": round(float(l.get("outstanding_balance") or l.get("principal_amount") or 0.0), 2),
                "monthly_repayment": round(float(l.get("monthly_repayment") or 0.0), 2),
            }
            for l in loans
            if str(l.get("status") or "").upper() in ("ACTIVE", "DISBURSED", "APPROVED")
        ]

        def _due(exp_key: str, paid_key: str) -> tuple[float, float]:
            exp = float(adv.get(exp_key) or 0.0)
            paid = float(adv.get(paid_key) or 0.0)
            return max(0.0, round(exp - paid, 2)), round(paid, 2)

        f_due, f_paid = _due("amount_fines", "paid_fines")
        r_due, r_paid = _due("amount_registration_fee", "paid_registration")
        l_due, l_paid = _due("amount_loan_repayment", "paid_loan")
        w_due, w_paid = _due("amount_welfare", "paid_welfare")
        a_due, a_paid = _due("amount_admin_levy", "paid_admin_levy")
        t_due, t_paid = _due("amount_target_savings", "paid_targets")
        sh_due, sh_paid = _due("amount_share_capital", "paid_shares")
        sv_due, sv_paid = _due("amount_regular_savings", "paid_savings")

        items = [
            {"key": "fines", "label": "Disciplinary Fines", "account_code": "4030", "priority": 1, "due": f_due, "paid": f_paid},
            {"key": "registration_fee", "label": "Registration & Onboarding Fee", "account_code": "4020", "priority": 2, "due": r_due, "paid": r_paid},
            {"key": "loan", "label": "Loan Repayment", "account_code": "1110", "priority": 3, "due": l_due, "paid": l_paid},
            {"key": "welfare", "label": "Welfare Solidarity Pool", "account_code": "2030", "priority": 4, "due": w_due, "paid": w_paid},
            {"key": "admin_levy", "label": "Administrative Dues", "account_code": "4070", "priority": 5, "due": a_due, "paid": a_paid},
            {"key": "target_savings", "label": "Target Savings", "account_code": "2020", "priority": 6, "due": t_due, "paid": t_paid},
            {"key": "shares", "label": "Share Capital Equity", "account_code": "3010", "priority": 7, "due": sh_due, "paid": sh_paid},
            {"key": "savings", "label": "Regular Savings", "account_code": "2010", "priority": 8, "due": sv_due, "paid": sv_paid},
        ]

        return {
            "member": safe_m,
            "advice": adv,
            "approved_loans": approved_loans,
            "items": items,
            "line_items": [
                {"category": "ARREARS", "expected": adv.get("amount_arrears", 0.0), "paid": adv.get("paid_arrears", 0.0)},
                {"category": "WELFARE_FUND", "expected": adv.get("amount_welfare", 0.0), "paid": adv.get("paid_welfare", 0.0)},
                {"category": "ADMINISTRATIVE_LEVY", "expected": adv.get("amount_admin_levy", 0.0), "paid": adv.get("paid_admin_levy", 0.0)},
                {"category": "SHARE_CAPITAL", "expected": adv.get("amount_share_capital", 0.0), "paid": adv.get("paid_shares", 0.0)},
                {"category": "SAVINGS", "expected": adv.get("amount_regular_savings", 0.0), "paid": adv.get("paid_savings", 0.0)},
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

    def _format_advice_doc(self, a: Dict[str, Any], member_map: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
        mid = str(a.get("member_id", ""))
        m = (member_map or {}).get(mid) or {}
        if not m and mid:
            m = self.fs.get_doc("members", mid) or {}
        reg_exp = float(a.get("amount_registration_fee") or 0.0)
        reg_paid = float(a.get("paid_registration") or 0.0)
        loan_exp = float(a.get("amount_loan_repayment") or 0.0)
        loan_paid = float(a.get("paid_loan") or 0.0)
        fine_exp = float(a.get("amount_fines") or 0.0)
        fine_paid = float(a.get("paid_fines") or 0.0)
        wlf_exp = float(a.get("amount_welfare") or 0.0)
        wlf_paid = float(a.get("paid_welfare") or 0.0)
        adm_exp = float(a.get("amount_admin_levy") or 0.0)
        adm_paid = float(a.get("paid_admin_levy") or 0.0)
        shr_exp = float(a.get("amount_share_capital") or 0.0)
        shr_paid = float(a.get("paid_shares") or 0.0)
        sav_exp = float(a.get("amount_regular_savings") or 0.0)
        sav_paid = float(a.get("paid_savings") or 0.0)
        tgt_exp = float(a.get("amount_target_savings") or 0.0)
        tgt_paid = float(a.get("paid_targets") or 0.0)
        arr_exp = float(a.get("amount_arrears") or 0.0)
        tot_exp = float(a.get("total_expected_amount") or 0.0)
        tot_paid = float(a.get("total_amount_paid") or 0.0)
        out_bal = float(a.get("outstanding_balance") if a.get("outstanding_balance") is not None else max(0.0, round(tot_exp - tot_paid, 2)))
        prog = round(min(100.0, (tot_paid / tot_exp) * 100.0), 1) if tot_exp > 0 else 100.0
        full_name = f"{m.get('first_name', '')} {m.get('last_name', '')}".strip() or a.get("member_name") or f"Member #{mid}"
        return {
            "id": str(a.get("_doc_id") or a.get("id") or ""),
            "advice_reference": a.get("advice_reference"),
            "member_id": a.get("member_id"),
            "member_code": m.get("member_code") or a.get("member_code") or "",
            "member_name": full_name,
            "billing_period": a.get("billing_period"),
            "issue_date": a.get("issue_date"),
            "due_date": a.get("due_date"),
            "tier": a.get("tier_at_issuance") or m.get("contribution_tier") or "STANDARD",
            "status": a.get("status", "DUE"),
            "progress_percent": prog,
            "breakdown": {
                "fines": {"expected": fine_exp, "paid": fine_paid, "remaining": max(0.0, round(fine_exp - fine_paid, 2))},
                "registration_fee": {"expected": reg_exp, "paid": reg_paid, "remaining": max(0.0, round(reg_exp - reg_paid, 2))},
                "loan_repayment": {"expected": loan_exp, "paid": loan_paid, "remaining": max(0.0, round(loan_exp - loan_paid, 2))},
                "welfare": {"expected": wlf_exp, "paid": wlf_paid, "remaining": max(0.0, round(wlf_exp - wlf_paid, 2))},
                "admin_levies": {"expected": adm_exp, "paid": adm_paid, "remaining": max(0.0, round(adm_exp - adm_paid, 2)), "items": []},
                "share_capital": {"expected": shr_exp, "paid": shr_paid, "remaining": max(0.0, round(shr_exp - shr_paid, 2))},
                "regular_savings": {"expected": sav_exp, "paid": sav_paid, "remaining": max(0.0, round(sav_exp - sav_paid, 2))},
                "target_savings": {"expected": tgt_exp, "paid": tgt_paid, "remaining": max(0.0, round(tgt_exp - tgt_paid, 2))},
                "arrears": {"expected": arr_exp},
            },
            "totals": {
                "total_expected": tot_exp,
                "total_paid": tot_paid,
                "outstanding_balance": out_bal,
            },
            "active_dues": [],
            "admin_notes": a.get("admin_notes"),
            "created_at": a.get("created_at"),
        }

    def get_member_payment_advices(self, member_id: int, since: Optional[str] = None) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("payment_advices", "member_id", int(member_id), limit=50)
        if since and since.strip():
            s = since.strip()
            rows = [r for r in rows if str(r.get("updated_at") or r.get("created_at") or "") > s]
        rows.sort(key=lambda x: str(x.get("billing_period", "")), reverse=True)
        m = self.fs.get_doc("members", str(member_id)) or {}
        mmap = {str(member_id): m}
        return [self._format_advice_doc(r, mmap) for r in rows]

    def get_all_payment_advices_summary(self, billing_period: Optional[str] = None) -> Dict[str, Any]:
        rows = (
            self.fs.query_eq("payment_advices", "billing_period", billing_period, limit=500)
            if billing_period
            else self.fs.list_collection("payment_advices", page_size=500)
        )
        if hasattr(self, "_get_member_label_map"):
            lmap = self._get_member_label_map()
            mmap = {
                str(mid): {"id": mid, "full_name": info.get("member_name"), "member_code": info.get("member_code")}
                for mid, info in lmap.items()
            }
        else:
            members = self.fs.list_collection("members", page_size=300)
            mmap = {str(m.get("id", m.get("_doc_id"))): m for m in members}
        advices = [self._format_advice_doc(r, mmap) for r in rows]
        advices.sort(key=lambda x: (str(x.get("billing_period", "")), int(x.get("member_id") or 0), str(x.get("id") or "")), reverse=True)
        tot_exp = round(sum(a["totals"]["total_expected"] for a in advices), 2)
        tot_col = round(sum(a["totals"]["total_paid"] for a in advices), 2)
        tot_out = round(sum(a["totals"]["outstanding_balance"] for a in advices), 2)
        return {
            "billing_period": billing_period or (advices[0]["billing_period"] if advices else datetime.now(timezone.utc).strftime("%Y-%m")),
            "totals": {
                "total_advices": len(advices),
                "total_expected": tot_exp,
                "total_collected": tot_col,
                "total_outstanding": tot_out,
                "fully_settled_count": sum(1 for a in advices if a["status"] == "FULLY_SETTLED"),
                "partially_paid_count": sum(1 for a in advices if a["status"] == "PARTIALLY_PAID"),
                "due_count": sum(1 for a in advices if a["status"] == "DUE"),
                "overdue_count": sum(1 for a in advices if a["status"] == "OVERDUE"),
                "collection_rate_percent": round((tot_col / tot_exp) * 100.0, 2) if tot_exp > 0 else 0.0,
            },
            "advices": advices,
        }

    def modify_payment_advice(self, advice_id: Any, updates: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        patch = {**(updates or {}), **kwargs, "updated_at": self._now_iso()}
        self.fs.set_doc("payment_advices", str(advice_id), patch)
        return {"status": "success"}

    def admin_revise_payment_advice(self, advice_id: Any, **kwargs) -> Dict[str, Any]:
        return self.modify_payment_advice(advice_id, **kwargs)

    def distribute_payment_by_advice(self, member_id: int, total_amount: float, payment_ref: str, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        payment_date = str(kwargs.get("payment_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        billing_period = kwargs.get("billing_period")
        if not billing_period and len(payment_date) >= 7 and payment_date[4] == "-":
            billing_period = payment_date[:7]
        adv = self.generate_or_get_monthly_advice(member_id, billing_period=billing_period)
        remaining = round(float(total_amount or 0.0), 2)
        if remaining <= 0:
            raise ValueError("Total payment amount must be greater than zero.")

        # Rule 2 & 4: Compulsory dues (arrears + current month) are prioritized over Shares & Savings,
        # and each compulsory bucket is billed at most once per month (using remaining = expected - paid).
        alloc: Dict[str, float] = {}
        paid_updates: Dict[str, float] = {}

        # Priority 1: Fines, Registration, Prior Unpaid Compulsory Arrears, Current Compulsory Dues, Loan
        rem_fines = max(0.0, round(float(adv.get("amount_fines") or 0.0) - float(adv.get("paid_fines") or 0.0), 2))
        rem_reg = max(0.0, round(float(adv.get("amount_registration_fee") or 0.0) - float(adv.get("paid_registration") or 0.0), 2))
        rem_welfare = max(0.0, round(float(adv.get("amount_welfare") or 0.0) - float(adv.get("paid_welfare") or 0.0), 2))
        rem_admin = max(0.0, round(float(adv.get("amount_admin_levy") or 0.0) - float(adv.get("paid_admin_levy") or 0.0), 2))
        rem_loan = max(0.0, round(float(adv.get("amount_loan_repayment") or 0.0) - float(adv.get("paid_loan") or 0.0), 2))
        rem_targets = max(0.0, round(float(adv.get("amount_target_savings") or 0.0) - float(adv.get("paid_targets") or 0.0), 2))

        for cat, rem_val, paid_key in (
            ("DISCIPLINARY_FINE", rem_fines, "paid_fines"),
            ("REGISTRATION_FEE", rem_reg, "paid_registration"),
            ("WELFARE_FUND", rem_welfare, "paid_welfare"),
            ("ADMINISTRATIVE_LEVY", rem_admin, "paid_admin_levy"),
            ("LOAN_REPAYMENT", rem_loan, "paid_loan"),
            ("TARGET_SAVINGS", rem_targets, "paid_targets"),
        ):
            take = round(min(remaining, rem_val), 2)
            if take > 0:
                alloc[cat] = round(alloc.get(cat, 0.0) + take, 2)
                paid_updates[paid_key] = round(float(adv.get(paid_key) or 0.0) + take, 2)
                remaining = round(remaining - take, 2)

        # Priority 2: Share Capital & Regular Savings from remaining balance
        rem_shares = max(0.0, round(float(adv.get("amount_share_capital") or 0.0) - float(adv.get("paid_shares") or 0.0), 2))
        if remaining > 0 and rem_shares > 0:
            take_sh = round(min(remaining, rem_shares), 2)
            if take_sh > 0:
                alloc["SHARE_CAPITAL"] = round(alloc.get("SHARE_CAPITAL", 0.0) + take_sh, 2)
                paid_updates["paid_shares"] = round(float(adv.get("paid_shares") or 0.0) + take_sh, 2)
                remaining = round(remaining - take_sh, 2)

        if remaining > 0:
            alloc["SAVINGS"] = round(alloc.get("SAVINGS", 0.0) + remaining, 2)
            paid_updates["paid_savings"] = round(float(adv.get("paid_savings") or 0.0) + remaining, 2)

        res = self.process_simplified_remittance(
            member_id=member_id,
            source=kwargs.get("source") or "BANK_TRANSFER",
            bank_name=kwargs.get("bank_name"),
            total_amount=float(total_amount),
            payment_date=kwargs.get("payment_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            payment_ref=payment_ref,
            narration=kwargs.get("narration") or f"Advice-based distribution ({adv['advice_reference']})",
            allocations=alloc,
            officer_id=officer_id,
            idempotency_key=kwargs.get("idempotency_key"),
        )

        # Update advice paid counters so subsequent payments in the same month never re-bill compulsory dues
        doc_id = self._advice_doc_id(adv, member_id)
        tot_paid = round(float(adv.get("total_amount_paid") or 0.0) + float(total_amount), 2)
        tot_exp = float(adv.get("total_expected_amount") or adv.get("total_amount") or 0.0)
        out_bal = max(0.0, round(tot_exp - tot_paid, 2))
        paid_updates["total_amount_paid"] = tot_paid
        paid_updates["outstanding_balance"] = out_bal
        paid_updates["status"] = "FULLY_SETTLED" if out_bal <= 0 else "PARTIALLY_PAID"
        paid_updates["updated_at"] = self._now_iso()
        self.fs.set_doc("payment_advices", doc_id, paid_updates)
        return res

    # ── Manual Payments, Direct Credits/Debits, Tier & Webhooks ───────────
    def get_pending_manual_payments(self) -> List[Dict[str, Any]]:
        return self.fs.query_eq("manual_bank_payments", "status", "PENDING_RECONCILIATION", limit=200)

    def verify_manual_bank_payment(self, payment_id: int, officer_id: Any = None, officer_role: str = "", distribution_override: Optional[Dict[str, float]] = None, verification_notes: str = "") -> Dict[str, Any]:
        # Synthetic negative IDs (-<member_id>) are member registration / passbook
        # receipt uploads surfaced in the inward-upload queue. They are not real
        # manual_bank_payments rows, so confirm the registration instead of failing.
        if int(payment_id) < 0:
            member_id = abs(int(payment_id))
            reg = self.verify_registration_payment(member_id=member_id, officer_id=officer_id, approved=True)
            return {"status": "success", "member_id": member_id, "amount": 0.0, "registration": reg}
        pmt = self.fs.get_doc("manual_bank_payments", str(payment_id))
        if not pmt:
            raise ValueError("Manual bank payment not found.")
        alloc = distribution_override or {"SAVINGS": float(pmt["amount"])}
        return self.process_simplified_remittance(
            member_id=int(pmt["member_id"]),
            source="BANK_TRANSFER",
            bank_name=pmt.get("bank_name") or "Polaris Bank Limited",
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
        # Synthetic negative IDs (-<member_id>) are member registration / passbook
        # receipt uploads shown in the inward-upload queue. Reject the registration
        # rather than looking up a non-existent manual_bank_payments document.
        if int(payment_id) < 0:
            member_id = abs(int(payment_id))
            reg = self.verify_registration_payment(member_id=member_id, officer_id=officer_id, approved=False)
            return {"status": "success", "member_id": member_id, "amount": 0.0, "registration": reg}
        pmt = self.fs.get_doc("manual_bank_payments", str(payment_id))
        if not pmt:
            raise ValueError("Manual bank payment not found.")
        self.fs.set_doc("manual_bank_payments", str(payment_id), {
            "status": "REJECTED",
            "rejected_by": officer_id,
            "rejection_reason": rejection_reason,
            "updated_at": self._now_iso(),
        })
        return {"status": "success", "member_id": pmt.get("member_id"), "amount": pmt.get("amount")}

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
            source=kwargs.get("source") or "BANK_TRANSFER",
            bank_name=kwargs.get("bank_name"),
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
        try:
            from email_service import dispatch_transaction_alert_email
            dispatch_transaction_alert_email(
                db=self,
                member_id=int(member_id),
                direction="DEBIT",
                total_amount=self._kobo_to_naira(amt_kobo),
                reference=tref,
                narration=narration or "Direct member debit",
                breakdown={str(category or "SAVINGS"): self._kobo_to_naira(amt_kobo)},
            )
        except Exception:
            pass
        return {"status": "success", "transaction_ref": tref}

    def calculate_bank_debit_charges(self, gross_amount: Optional[float] = None, amount: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        amt = float((gross_amount if gross_amount is not None else amount) or 0.0)
        fee = 50.0 if amt > 0 else 0.0
        return {"principal": amt, "bank_charge": fee, "total_debit": amt + fee}

    def record_squad_webhook_credit(self, event_type: Any, data: Optional[Dict[str, Any]] = None, reference: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        # Support legacy 3-arg call (member_id, amount, reference) as well as (event_type, data)
        if isinstance(event_type, int) and not isinstance(data, dict):
            member_id = int(event_type)
            amount_ngn = float(data or 0.0)
            ref = str(reference or f"SQD-REF-{int(time.time() * 1000)}")
            return self.record_direct_member_credit(
                member_id=member_id,
                amount=amount_ngn,
                payment_ref=ref,
                narration="Squad automated DVA inflow",
                idempotency_key=f"squad_{ref}",
            )

        payload = data if isinstance(data, dict) else {}
        ref = str(
            payload.get("transaction_ref")
            or payload.get("transaction_reference")
            or payload.get("reference")
            or f"SQD-REF-{int(time.time() * 1000)}"
        )
        existing = self.fs.get_doc("paystack_webhook_logs", ref)
        idem_lock = self.fs.get_doc("_unique_locks", f"squad_{ref}")
        if existing and (existing.get("credited") or idem_lock):
            return {
                "status": "ALREADY_PROCESSED",
                "message": f"Webhook reference '{ref}' was already credited.",
                "reference": ref,
            }

        # Squad sends two amount/unit families:
        #  - Card / hosted-checkout ("charge_successful"): integer KOBO in
        #    amount / transaction_amount / merchant_amount.
        #  - Dedicated virtual-account deposit ("virtual_account_success"): decimal NAIRA in
        #    principal_amount / settled_amount / fee_charged, alongside virtual_account_number.
        is_va_event = bool(payload.get("virtual_account_number")) or payload.get("principal_amount") is not None
        if is_va_event:
            gross_ngn = float(payload.get("principal_amount") or payload.get("amount") or 0)
            amount_ngn = float(
                payload.get("settled_amount")
                or payload.get("principal_amount")
                or payload.get("amount")
                or 0
            )
            fee_ngn = float(payload.get("fee_charged") or max(0.0, gross_ngn - amount_ngn))
        else:
            gross_kobo = float(payload.get("transaction_amount") or payload.get("amount") or 0)
            amount_kobo = float(payload.get("merchant_amount") or gross_kobo)
            fee_kobo = max(0.0, gross_kobo - amount_kobo) if gross_kobo > 0 else float(payload.get("charge_amount") or 0)
            amount_ngn = amount_kobo / 100.0
            gross_ngn = gross_kobo / 100.0
            fee_ngn = fee_kobo / 100.0
        customer = payload.get("customer") or {}
        cust_email = str(
            (customer.get("email") if isinstance(customer, dict) else "")
            or payload.get("email")
            or ""
        ).strip().lower()
        dedicated = payload.get("dedicated_account") or {}
        dva_num = (dedicated.get("account_number") if isinstance(dedicated, dict) else None) \
            or payload.get("virtual_account_number") \
            or payload.get("account_number")
        metadata = payload.get("metadata") or payload.get("meta") or {}

        member_id = None
        member_code = "UNKNOWN"
        if isinstance(metadata, dict) and metadata.get("member_id"):
            try:
                m = self.fs.get_doc("members", str(int(metadata["member_id"])))
                if m:
                    member_id = int(m.get("id", metadata["member_id"]))
                    member_code = m.get("member_code") or "UNKNOWN"
            except Exception:
                pass

        if member_id is None and dva_num:
            matches = self.fs.query_eq("members", "paystack_dva_account_number", str(dva_num), limit=1)
            if matches:
                member_id = int(matches[0]["id"])
                member_code = matches[0].get("member_code") or "UNKNOWN"

        if member_id is None and cust_email:
            matches = self.fs.query_eq("members", "email", cust_email, limit=1)
            if matches:
                member_id = int(matches[0]["id"])
                member_code = matches[0].get("member_code") or "UNKNOWN"

        dist_res = None
        if member_id is not None and amount_ngn > 0:
            is_dva = bool(dva_num)
            fee_note = f" (Gross NGN {gross_ngn:,.2f}, Squad Fee NGN {fee_ngn:,.2f})" if fee_ngn > 0 else ""
            dist_res = self.distribute_payment_by_advice(
                member_id=member_id,
                total_amount=amount_ngn,
                payment_ref=ref,
                source="SQUAD_DVA" if is_dva else "SQUAD_ONLINE",
                narration=f"Squad {'DVA Inward' if is_dva else 'Online'} Settlement: {ref}{fee_note}",
                idempotency_key=f"squad_{ref}",
            )

        self.fs.set_doc("paystack_webhook_logs", ref, {
            "event_type": str(event_type),
            "reference": ref,
            "member_id": member_id,
            "amount": amount_ngn,
            "gross_amount": gross_ngn,
            "squad_fee": fee_ngn,
            "channel": "squad_online",
            "credited": bool(dist_res),
            "status": "PROCESSED" if dist_res else "UNMATCHED",
            "created_at": self._now_iso(),
        })

        return {
            "status": "SUCCESS" if member_id is not None else "UNMATCHED",
            "reference": ref,
            "amount_ngn": amount_ngn,
            "member_id": member_id,
            "member_code": member_code,
            "distribution": dist_res,
            "credited": bool(dist_res),
            "message": (
                f"Processed Squad credit of NGN {amount_ngn:,.2f} for member {member_code}."
                if member_id is not None
                else f"Squad payment {ref} received but no cooperator could be matched; awaiting manual reclaim."
            ),
        }

    record_paystack_webhook_credit = record_squad_webhook_credit

    # ── Squad pending-payment reconciliation store ─────────────────────────
    def record_squad_pending_payment(self, reference: str, member_id: Optional[int] = None,
                                     member_code: Optional[str] = None, amount_ngn: Optional[float] = None,
                                     purpose: Optional[str] = None, source: str = "INIT",
                                     note: Optional[str] = None) -> Dict[str, Any]:
        """Registers/updates a Squad reference awaiting settlement so a scheduled
        reconciliation job can re-verify and credit it if the webhook never lands."""
        ref = str(reference or "").strip()
        if not ref:
            return {"status": "ERROR", "message": "reference is required."}
        try:
            existing = self.fs.get_doc("squad_pending_payments", ref) or {}
            if str(existing.get("status")) == "CREDITED":
                return {"status": "ALREADY_RESOLVED", "reference": ref}
            doc = {
                "reference": ref,
                "member_id": int(member_id) if member_id is not None else existing.get("member_id"),
                "member_code": member_code or existing.get("member_code"),
                "amount_ngn": float(amount_ngn) if amount_ngn is not None else existing.get("amount_ngn"),
                "purpose": purpose or existing.get("purpose"),
                "source": source or existing.get("source") or "INIT",
                "status": existing.get("status") or "PENDING",
                "attempts": int(existing.get("attempts") or 0),
                "note": note or existing.get("note"),
                "created_at": existing.get("created_at") or self._now_iso(),
                "last_checked_at": existing.get("last_checked_at"),
                "resolved_at": existing.get("resolved_at"),
            }
            self.fs.set_doc("squad_pending_payments", ref, doc)
            return {"status": "SUCCESS", "reference": ref}
        except Exception as e:
            print(f"[Squad Pending] record notice: {e}")
            return {"status": "ERROR", "reference": ref, "message": str(e)}

    def list_squad_pending_payments(self, statuses: Any = ("PENDING", "UNMATCHED"),
                                    limit: int = 100) -> List[Dict[str, Any]]:
        """Returns pending Squad references (oldest first) for reconciliation."""
        sts = [str(s) for s in (statuses or ("PENDING", "UNMATCHED"))]
        cap = int(max(1, min(int(limit), 500)))
        try:
            out: List[Dict[str, Any]] = []
            for st in sts:
                out.extend(self.fs.query_eq("squad_pending_payments", "status", st, limit=cap))
            out.sort(key=lambda d: str(d.get("created_at") or ""))
            return out[:cap]
        except Exception as e:
            print(f"[Squad Pending] list notice: {e}")
            return []

    def mark_squad_pending_payment(self, reference: str, status: str,
                                   member_id: Optional[int] = None, amount_ngn: Optional[float] = None,
                                   note: Optional[str] = None, increment_attempts: bool = False) -> Dict[str, Any]:
        """Updates the state of a pending Squad reference after a reconciliation attempt."""
        ref = str(reference or "").strip()
        if not ref:
            return {"status": "ERROR", "message": "reference is required."}
        try:
            existing = self.fs.get_doc("squad_pending_payments", ref) or {}
            doc = dict(existing)
            doc.update({
                "reference": ref,
                "status": status,
                "attempts": int(existing.get("attempts") or 0) + (1 if increment_attempts else 0),
                "last_checked_at": self._now_iso(),
                "created_at": existing.get("created_at") or self._now_iso(),
            })
            if member_id is not None:
                doc["member_id"] = int(member_id)
            if amount_ngn is not None:
                doc["amount_ngn"] = float(amount_ngn)
            if note:
                doc["note"] = str(note)[:500]
            if str(status) in ("CREDITED", "FAILED", "ABANDONED"):
                doc["resolved_at"] = self._now_iso()
            self.fs.set_doc("squad_pending_payments", ref, doc)
            return {"status": "SUCCESS", "reference": ref}
        except Exception as e:
            print(f"[Squad Pending] mark notice: {e}")
            return {"status": "ERROR", "reference": ref, "message": str(e)}

    def record_squad_refund_debit(self, event_type: str, data: Optional[Dict[str, Any]] = None, **kwargs) -> Dict[str, Any]:
        """
        Idempotently reverses a refunded Squad payment across member savings/shares/welfare
        and posts a balancing GL reversal (Debit member liability / Credit Bank 1010).
        """
        payload = data if isinstance(data, dict) else {}
        ref = str(
            payload.get("transaction_ref")
            or payload.get("transaction_reference")
            or payload.get("reference")
            or ""
        ).strip()
        if not ref:
            raise ValueError("Transaction reference is required to process Squad refund.")

        refund_log_id = f"refund_{ref}"
        lock_id = f"squad_refund_{ref}"
        existing = self.fs.get_doc("paystack_webhook_logs", refund_log_id)
        if existing and (existing.get("debited") or self.fs.get_doc("_unique_locks", lock_id)):
            return {
                "status": "ALREADY_PROCESSED",
                "message": f"Refund for reference '{ref}' was already processed.",
                "reference": ref,
            }

        orig_txns = [
            t for t in self.fs.query_eq("transactions", "channel_reference", ref, limit=50)
            if str(t.get("transaction_type") or "").upper() == "CREDIT" and str(t.get("status") or "").upper() != "REVERSED"
        ]
        log_doc = self.fs.get_doc("paystack_webhook_logs", ref) or {}
        member_id = None
        if orig_txns:
            member_id = int(orig_txns[0]["member_id"])
        elif log_doc.get("member_id") is not None:
            member_id = int(log_doc["member_id"])

        if member_id is None:
            self.fs.set_doc("paystack_webhook_logs", refund_log_id, {
                "event_type": str(event_type),
                "reference": ref,
                "member_id": None,
                "amount": float(payload.get("refund_amount") or payload.get("amount") or 0) / 100.0,
                "channel": "squad_refund",
                "debited": False,
                "status": "UNMATCHED",
                "created_at": self._now_iso(),
            })
            return {"status": "UNMATCHED", "reference": ref, "message": "No original credited member found for refund."}

        req_refund_kobo = int(float(payload.get("refund_amount") or payload.get("amount") or 0))
        cat_gl = {
            "SAVINGS": "2010",
            "TARGET_SAVINGS": "2020",
            "WELFARE_FUND": "2030",
            "SHARE_CAPITAL": "3010",
            "ADMINISTRATIVE_LEVY": "4070",
            "REGISTRATION_FEE": "4020",
        }

        buckets_kobo: Dict[str, int] = {}
        if orig_txns:
            for t in orig_txns:
                c = str(t.get("ledger_category") or "SAVINGS").upper()
                k = int(t.get("amount_kobo") or self._naira_to_kobo(t.get("amount") or 0))
                if k > 0:
                    buckets_kobo[c] = buckets_kobo.get(c, 0) + k
        elif req_refund_kobo > 0:
            buckets_kobo["SAVINGS"] = req_refund_kobo

        if req_refund_kobo > 0 and sum(buckets_kobo.values()) > req_refund_kobo:
            # Partial refund: trim starting from SAVINGS, then SHARE_CAPITAL, then WELFARE_FUND
            rem = req_refund_kobo
            trimmed: Dict[str, int] = {}
            for c in ("SAVINGS", "SHARE_CAPITAL", "WELFARE_FUND", *list(buckets_kobo.keys())):
                if c in buckets_kobo and c not in trimmed and rem > 0:
                    take = min(rem, buckets_kobo[c])
                    if take > 0:
                        trimmed[c] = take
                        rem -= take
            buckets_kobo = trimmed

        total_rev_kobo = sum(buckets_kobo.values())
        if total_rev_kobo <= 0:
            return {"status": "NO_BALANCE_TO_REVERSE", "reference": ref, "member_id": member_id}

        tx = self.fs.begin_transaction()
        try:
            if self.fs.get_doc("_unique_locks", lock_id, transaction=tx):
                self.fs.rollback_transaction(tx)
                return {"status": "ALREADY_PROCESSED", "reference": ref}

            sav = self.fs.get_doc("savings_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "total_balance_kobo": 0, "encumbered_balance_kobo": 0}
            shr = self.fs.get_doc("share_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "units_held": 0, "paid_up_amount_kobo": 0, "is_minimum_met": False, "benefits_qualified": False}
            wlf = self.fs.get_doc("welfare_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "total_contributed_kobo": 0}

            writes: List[Dict[str, Any]] = []
            gl_lines: List[Dict[str, Any]] = []
            created_txns: List[str] = []
            now_iso = self._now_iso()
            pay_date = now_iso[:10]

            for cat, amt_kobo in buckets_kobo.items():
                if cat == "SAVINGS":
                    sav["total_balance_kobo"] = max(0, int(sav.get("total_balance_kobo", 0)) - amt_kobo)
                    sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                elif cat == "SHARE_CAPITAL":
                    shr["paid_up_amount_kobo"] = max(0, int(shr.get("paid_up_amount_kobo", 0)) - amt_kobo)
                    shr["paid_up_amount"] = self._kobo_to_naira(shr["paid_up_amount_kobo"])
                    shr["units_held"] = int(shr["paid_up_amount_kobo"] // 100_000)
                    shr["is_minimum_met"] = shr["units_held"] >= 5
                    shr["benefits_qualified"] = shr["is_minimum_met"]
                elif cat == "WELFARE_FUND":
                    wlf["total_contributed_kobo"] = max(0, int(wlf.get("total_contributed_kobo", 0)) - amt_kobo)
                    wlf["total_contributed"] = self._kobo_to_naira(wlf["total_contributed_kobo"])

                gl_lines.append({
                    "account_code": cat_gl.get(cat, "2010"),
                    "entry_type": "DEBIT",
                    "amount_kobo": amt_kobo,
                    "amount": self._kobo_to_naira(amt_kobo),
                })

                tid = self.fs.next_seq("transactions")
                tref = f"TXN-REFUND-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{tid:05d}"
                created_txns.append(tref)
                txn_doc = {
                    "id": tid,
                    "transaction_ref": tref,
                    "member_id": member_id,
                    "transaction_type": "DEBIT",
                    "ledger_category": cat,
                    "amount_kobo": amt_kobo,
                    "amount": self._kobo_to_naira(amt_kobo),
                    "payment_method": "SQUAD_REFUND",
                    "channel_reference": f"REFUND-{ref}",
                    "narration": f"Squad Refund Reversal ({ref}): {payload.get('reason_for_refund') or 'Customer requested refund'}"[:255],
                    "status": "VERIFIED",
                    "transaction_date": pay_date,
                    "created_at": now_iso,
                }
                writes.append({"update": {"name": self.fs.doc_path("transactions", str(tid)), "fields": self._encode_fields(txn_doc)}})

            gl_lines.append({
                "account_code": "1010",
                "entry_type": "CREDIT",
                "amount_kobo": total_rev_kobo,
                "amount": self._kobo_to_naira(total_rev_kobo),
            })

            je_id = self.fs.next_seq("journal_entries")
            je_ref = f"JE-REFUND-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{je_id:05d}"
            je_doc = {
                "id": je_id,
                "entry_ref": je_ref,
                "entry_number": je_ref,
                "entry_date": pay_date,
                "description": f"Squad Refund Reversal for {ref}",
                "source": "SQUAD_REFUND",
                "source_module": "SQUAD_REFUND",
                "status": "POSTED",
                "total_debit_kobo": total_rev_kobo,
                "total_credit_kobo": total_rev_kobo,
                "total_debit": self._kobo_to_naira(total_rev_kobo),
                "total_credit": self._kobo_to_naira(total_rev_kobo),
                "is_balanced": True,
                "lines": gl_lines,
                "created_at": now_iso,
            }
            writes.append({"update": {"name": self.fs.doc_path("journal_entries", str(je_id)), "fields": self._encode_fields(je_doc)}})
            writes.append({"update": {"name": self.fs.doc_path("savings_accounts", str(member_id)), "fields": self._encode_fields(sav)}})
            writes.append({"update": {"name": self.fs.doc_path("share_accounts", str(member_id)), "fields": self._encode_fields(shr)}})
            writes.append({"update": {"name": self.fs.doc_path("welfare_accounts", str(member_id)), "fields": self._encode_fields(wlf)}})
            writes.append({
                "update": {"name": self.fs.doc_path("_unique_locks", lock_id), "fields": self._encode_fields({"reference": ref, "created_at": now_iso})},
                "currentDocument": {"exists": False},
            })
            self.fs.commit_transaction(tx, writes)
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

        self.fs.set_doc("paystack_webhook_logs", refund_log_id, {
            "event_type": str(event_type),
            "reference": ref,
            "member_id": member_id,
            "amount": self._kobo_to_naira(total_rev_kobo),
            "channel": "squad_refund",
            "debited": True,
            "status": "PROCESSED",
            "reversed_txns": created_txns,
            "created_at": self._now_iso(),
        })
        try:
            from email_service import dispatch_transaction_alert_email
            dispatch_transaction_alert_email(
                db=self,
                member_id=int(member_id),
                direction="DEBIT",
                total_amount=self._kobo_to_naira(total_rev_kobo),
                reference=f"REFUND-{ref}",
                narration=f"Squad Refund Reversal ({ref})",
                breakdown={k: self._kobo_to_naira(v) for k, v in buckets_kobo.items()},
            )
        except Exception:
            pass
        return {
            "status": "SUCCESS",
            "reference": ref,
            "member_id": member_id,
            "refunded_ngn": self._kobo_to_naira(total_rev_kobo),
            "reversed_txns": created_txns,
            "journal_entry_ref": je_ref,
        }

    def get_or_create_member_dva(self, member_id: int, check_compulsory_kyc: bool = False, **kwargs) -> Dict[str, Any]:
        from squad_service import SquadService
        m = self.fs.get_doc("members", str(member_id)) or {}
        if not m:
            raise ValueError("Member not found.")
        acct_name = m.get("paystack_dva_account_name") or f"Wealthbridge / {m.get('first_name', '')} {m.get('last_name', '')}".strip()
        existing_acct = str(m.get("paystack_dva_account_number") or "").strip()
        is_existing_live = (
            bool(m.get("paystack_dva_live"))
            or (len(existing_acct) == 10 and existing_acct.isdigit() and existing_acct != "0000000000" and not existing_acct.startswith("9926"))
        )
        if is_existing_live:
            return {
                "member_id": member_id,
                "account_number": existing_acct,
                "bank_name": m.get("paystack_dva_bank_name") or "Guaranty Trust Bank (Squad DVA)",
                "account_name": acct_name,
                "is_live": True,
                "note": "Live GTBank Dedicated Virtual Account active.",
            }

        if SquadService.is_live_mode():
            dva_res = SquadService.generate_dedicated_virtual_account(m)
            if dva_res.get("is_live") and dva_res.get("account_number"):
                self.fs.set_doc("members", str(member_id), {
                    "paystack_dva_account_number": dva_res["account_number"],
                    "paystack_dva_bank_name": dva_res.get("bank_name") or "Guaranty Trust Bank (Squad DVA)",
                    "paystack_dva_account_name": dva_res.get("account_name") or acct_name,
                    "paystack_customer_code": dva_res.get("customer_code") or "",
                    "paystack_dva_live": True,
                    "updated_at": self._now_iso(),
                })
                try:
                    from email_service import dispatch_dva_created_email
                    bank_label = dva_res.get("bank_name") or "Guaranty Trust Bank (Squad DVA)"
                    name_label = dva_res.get("account_name") or acct_name
                    if hasattr(self, "create_notification"):
                        self.create_notification(
                            recipient_type="MEMBER",
                            recipient_id=int(member_id),
                            category="DVA",
                            title="Dedicated Virtual Account (DVA) Generated",
                            message=f"Your live DVA is ready: {bank_label} — {dva_res['account_number']} ({name_label}).",
                            severity="SUCCESS",
                            reference_type="MEMBER",
                            reference_id=str(member_id),
                            action_route="dues",
                        )
                    dispatch_dva_created_email(
                        db=self,
                        member_id=int(member_id),
                        account_number=dva_res["account_number"],
                        bank_name=bank_label,
                        account_name=name_label,
                    )
                except Exception:
                    pass
                return {
                    "member_id": member_id,
                    "account_number": dva_res["account_number"],
                    "bank_name": dva_res.get("bank_name") or "Guaranty Trust Bank (Squad DVA)",
                    "account_name": dva_res.get("account_name") or acct_name,
                    "is_live": True,
                    "note": dva_res.get("note", ""),
                }
            return {
                "member_id": member_id,
                "account_number": "",
                "bank_name": "Guaranty Trust Bank (Squad DVA)",
                "account_name": acct_name,
                "is_live": False,
                "missing_dva_fields": dva_res.get("missing_dva_fields", []),
                "note": dva_res.get("note", "Live DVA not yet provisioned. Use Pay Online or Polaris Bank (1140591312)."),
            }

        return {
            "member_id": member_id,
            "account_number": existing_acct or "0000000000",
            "bank_name": m.get("paystack_dva_bank_name") or "Guaranty Trust Bank (Squad DVA - Test)",
            "account_name": acct_name,
            "is_live": False,
            "note": "Sandbox test mode.",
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

    # ── Remittance Modification / Redistribution / Reversal ───────────────
    # Maps a ledger category to the human-facing bucket key used by the
    # payment-advice allocation model.
    _REMITTANCE_CATEGORY_KEYS = {
        "DISCIPLINARY_FINE": "fines",
        "FINE": "fines",
        "REGISTRATION_FEE": "registration_fee",
        "LOAN_REPAYMENT": "loan_repayment",
        "WELFARE_FUND": "welfare",
        "ADMINISTRATIVE_LEVY": "admin_levies",
        "SHARE_CAPITAL": "shares",
        "SAVINGS": "savings",
        "TARGET_SAVINGS": "target_savings",
    }
    # Accepts either canonical categories or the legacy `allocated_*` bucket keys.
    _ALLOCATION_KEY_TO_CATEGORY = {
        "DISCIPLINARY_FINE": "DISCIPLINARY_FINE", "FINE": "DISCIPLINARY_FINE", "FINES": "DISCIPLINARY_FINE",
        "allocated_fines": "DISCIPLINARY_FINE", "fines": "DISCIPLINARY_FINE",
        "REGISTRATION_FEE": "REGISTRATION_FEE", "allocated_registration_fee": "REGISTRATION_FEE", "registration_fee": "REGISTRATION_FEE",
        "LOAN_REPAYMENT": "LOAN_REPAYMENT", "LOAN": "LOAN_REPAYMENT", "allocated_loan": "LOAN_REPAYMENT", "loan": "LOAN_REPAYMENT", "loan_repayment": "LOAN_REPAYMENT",
        "WELFARE_FUND": "WELFARE_FUND", "WELFARE": "WELFARE_FUND", "allocated_welfare": "WELFARE_FUND", "welfare": "WELFARE_FUND",
        "ADMINISTRATIVE_LEVY": "ADMINISTRATIVE_LEVY", "ADMIN_LEVY": "ADMINISTRATIVE_LEVY", "allocated_admin_levy": "ADMINISTRATIVE_LEVY", "admin_levies": "ADMINISTRATIVE_LEVY",
        "SHARE_CAPITAL": "SHARE_CAPITAL", "SHARES": "SHARE_CAPITAL", "allocated_shares": "SHARE_CAPITAL", "shares": "SHARE_CAPITAL",
        "SAVINGS": "SAVINGS", "REGULAR_SAVINGS": "SAVINGS", "allocated_savings": "SAVINGS",
        "TARGET_SAVINGS": "TARGET_SAVINGS", "allocated_targets": "TARGET_SAVINGS", "targets": "TARGET_SAVINGS",
    }

    def _find_remittance_group_lines(self, member_id: int, group_reference: str) -> List[Dict[str, Any]]:
        """Return the live (non-reversed) ledger lines that form one actual payment group."""
        ref = str(group_reference or "").strip()
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        matched = [
            r for r in rows
            if str(r.get("status") or "").upper() != "REVERSED"
            and (str(r.get("channel_reference") or "").strip() == ref or self._consolidated_payment_key(r) == ref)
        ]
        matched.sort(key=lambda x: int(x.get("id") or 0))
        return matched

    def _reverse_lines_into_accounts(self, lines: List[Dict[str, Any]], member_id: int) -> Dict[str, Any]:
        """Unwind, in memory, the member sub-ledger impact of the given posted lines.

        Mirrors wbmf_db._reverse_transaction_balance_with_cursor. Returns the loaded
        documents plus the previous split so the caller can persist and audit it.
        """
        now_iso = self._now_iso()
        sav = self.fs.get_doc("savings_accounts", str(member_id)) or {"member_id": member_id, "total_balance_kobo": 0, "encumbered_balance_kobo": 0}
        shr = self.fs.get_doc("share_accounts", str(member_id)) or {"member_id": member_id, "units_held": 0, "paid_up_amount_kobo": 0, "is_minimum_met": False, "benefits_qualified": False}
        wlf = self.fs.get_doc("welfare_accounts", str(member_id)) or {"member_id": member_id, "total_contributed_kobo": 0}
        m_doc = self.fs.get_doc("members", str(member_id))

        loans = [
            ln for ln in self.fs.query_eq("loans", "member_id", member_id, limit=50)
            if str(ln.get("status") or "").upper() in ("ACTIVE", "COMPLETED")
        ]
        loans.sort(key=lambda x: int(x.get("id") or 0))
        loan_doc = loans[-1] if loans else None

        vaults = [
            v for v in self.fs.query_eq("target_savings_accounts", "member_id", member_id, limit=50)
            if str(v.get("status") or "").upper() == "ACTIVE"
        ]
        vaults.sort(key=lambda x: int(x.get("id") or 0))

        old_alloc: Dict[str, float] = {}
        old_total_kobo = 0
        je_refs: List[str] = []
        changed = 0

        for ln in lines:
            amt_kobo = int(ln.get("amount_kobo") or self._naira_to_kobo(ln.get("amount") or 0))
            if amt_kobo <= 0:
                continue
            old_total_kobo += amt_kobo
            cat = str(ln.get("ledger_category") or "SAVINGS").upper()
            ttype = str(ln.get("transaction_type") or "CREDIT").upper()
            bucket = self._REMITTANCE_CATEGORY_KEYS.get(cat)
            if bucket:
                old_alloc[bucket] = round(old_alloc.get(bucket, 0.0) + self._kobo_to_naira(amt_kobo), 2)
            cref = str(ln.get("channel_reference") or "").strip()
            if cref and cref not in je_refs:
                je_refs.append(cref)

            if ttype == "CREDIT":
                if cat == "SAVINGS":
                    sav["total_balance_kobo"] = max(0, int(sav.get("total_balance_kobo", 0)) - amt_kobo)
                    sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                    enc_kobo = int(sav.get("encumbered_balance_kobo") or 0)
                    sav["available_balance"] = self._kobo_to_naira(max(0, sav["total_balance_kobo"] - enc_kobo))
                    sav["last_updated"] = now_iso
                    changed += 1
                elif cat == "SHARE_CAPITAL":
                    shr["paid_up_amount_kobo"] = max(0, int(shr.get("paid_up_amount_kobo", 0)) - amt_kobo)
                    shr["paid_up_amount"] = self._kobo_to_naira(shr["paid_up_amount_kobo"])
                    units = shr["paid_up_amount_kobo"] // 100_000
                    shr["units_held"] = units
                    shr["is_minimum_met"] = units >= 5
                    shr["benefits_qualified"] = units >= 5
                    shr["last_updated"] = now_iso
                    changed += 1
                elif cat == "WELFARE_FUND":
                    wlf["total_contributed_kobo"] = max(0, int(wlf.get("total_contributed_kobo", 0)) - amt_kobo)
                    wlf["total_contributed"] = self._kobo_to_naira(wlf["total_contributed_kobo"])
                    wlf["cumulative_contributions"] = wlf["total_contributed"]
                    wlf["last_updated"] = now_iso
                    changed += 1
                elif cat == "REGISTRATION_FEE" and m_doc:
                    m_doc["registration_fee_paid"] = False
                    m_doc["registration_verification_status"] = "RECEIPT_UPLOADED"
                    m_doc["updated_at"] = now_iso
                    changed += 1
                elif cat == "LOAN_REPAYMENT" and loan_doc:
                    amt_naira = self._kobo_to_naira(amt_kobo)
                    loan_doc["outstanding_balance"] = round(float(loan_doc.get("outstanding_balance") or 0.0) + amt_naira, 2)
                    loan_doc["total_paid"] = round(max(0.0, float(loan_doc.get("total_paid") or 0.0) - amt_naira), 2)
                    loan_doc["status"] = "ACTIVE"
                    loan_doc["updated_at"] = now_iso
                    changed += 1
                elif cat == "TARGET_SAVINGS":
                    amt_naira = self._kobo_to_naira(amt_kobo)
                    tot_bal = sum(float(v.get("current_balance") or 0.0) for v in vaults)
                    if vaults and tot_bal > 0:
                        for v in vaults:
                            share = (float(v.get("current_balance") or 0.0) / tot_bal) * amt_naira
                            new_bal = round(max(0.0, float(v.get("current_balance") or 0.0) - share), 2)
                            v["current_balance"] = new_bal
                            v["current_balance_kobo"] = self._naira_to_kobo(new_bal)
                            v["updated_at"] = now_iso
                        changed += 1
                    else:
                        sav["total_balance_kobo"] = max(0, int(sav.get("total_balance_kobo", 0)) - amt_kobo)
                        sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                        changed += 1
            else:  # DEBIT (money was deducted; reversal adds it back)
                if cat == "SAVINGS":
                    sav["total_balance_kobo"] = int(sav.get("total_balance_kobo", 0)) + amt_kobo
                    sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                    changed += 1

        return {
            "savings": sav, "shares": shr, "welfare": wlf, "member": m_doc,
            "loan": loan_doc, "vaults": vaults, "je_refs": je_refs,
            "total_kobo": old_total_kobo, "allocations": old_alloc, "changed": changed,
        }

    def _rollback_advice_paid(self, member_id: int, old_total_kobo: int, old_alloc: Dict[str, float], now_iso: str) -> Optional[Dict[str, Any]]:
        """Reduce a member's latest payment-advice paid counters by the reversed amounts."""
        advs = self.fs.query_eq("payment_advices", "member_id", int(member_id), limit=100)
        if not advs:
            return None
        advs.sort(key=lambda x: str(x.get("billing_period") or ""), reverse=True)
        adv = advs[0]
        col_map = {
            "fines": "paid_fines", "registration_fee": "paid_registration",
            "loan_repayment": "paid_loan", "welfare": "paid_welfare",
            "admin_levies": "paid_admin_levy", "shares": "paid_shares",
            "savings": "paid_savings", "target_savings": "paid_targets",
        }
        patch: Dict[str, Any] = {}
        for bucket, col in col_map.items():
            if bucket in old_alloc:
                patch[col] = round(max(0.0, float(adv.get(col) or 0.0) - old_alloc.get(bucket, 0.0)), 2)
        new_tot_paid = round(max(0.0, float(adv.get("total_amount_paid") or 0.0) - self._kobo_to_naira(old_total_kobo)), 2)
        tot_exp = float(adv.get("total_expected_amount") or adv.get("total_amount") or 0.0)
        new_out = round(max(0.0, tot_exp - new_tot_paid), 2)
        patch["total_amount_paid"] = new_tot_paid
        patch["outstanding_balance"] = new_out
        patch["status"] = "FULLY_SETTLED" if new_out <= 0.01 else ("PARTIALLY_PAID" if new_tot_paid > 0 else "DUE")
        patch["updated_at"] = now_iso
        adv_doc_id = self._advice_doc_id(adv, member_id)
        return {"doc_id": adv_doc_id, "patch": patch}

    def _reverse_and_repost_remittance(self, group_reference: str, member_id: int, source: str, transaction_type: str,
                                        payment_date: str, total_amount: float, payment_ref: Optional[str],
                                        narration: Optional[str], allocations: Dict[str, float],
                                        officer_id: Any, officer_name: str, reason: str,
                                        action: str, actor_role: str) -> Dict[str, Any]:
        """Atomic reverse & repost of a remittance group under the same reference.

        Mirrors wbmf_db.modify_grouped_remittance: unwinds the old ledger lines,
        removes their journal entries, rolls back the payment advice, then reposts
        the corrected remittance via process_simplified_remittance.
        """
        member_id = int(member_id)
        lines = self._find_remittance_group_lines(member_id, group_reference)
        if not lines:
            raise ValueError(
                f"No live remittance ledger lines found for reference '{group_reference}' "
                f"(member #{member_id}). It may already be reversed."
            )

        rev = self._reverse_lines_into_accounts(lines, member_id)
        now_iso = self._now_iso()
        writes: List[Dict[str, Any]] = [
            {"update": {"name": self.fs.doc_path("savings_accounts", str(member_id)), "fields": self._encode_fields(rev["savings"])}},
            {"update": {"name": self.fs.doc_path("share_accounts", str(member_id)), "fields": self._encode_fields(rev["shares"])}},
            {"update": {"name": self.fs.doc_path("welfare_accounts", str(member_id)), "fields": self._encode_fields(rev["welfare"])}},
        ]
        if rev["member"]:
            writes.append({"update": {"name": self.fs.doc_path("members", str(member_id)), "fields": self._encode_fields(rev["member"])}})
        if rev["loan"]:
            writes.append({"update": {"name": self.fs.doc_path("loans", str(rev["loan"].get("id"))), "fields": self._encode_fields(rev["loan"])}})
        for v in rev["vaults"]:
            writes.append({"update": {"name": self.fs.doc_path("target_savings_accounts", str(v.get("id"))), "fields": self._encode_fields(v)}})

        # Roll back the payment advice paid counters (credit remittances only).
        if str(lines[0].get("transaction_type") or "CREDIT").upper() == "CREDIT":
            adv_rb = self._rollback_advice_paid(member_id, rev["total_kobo"], rev["allocations"], now_iso)
            if adv_rb:
                writes.append({
                    "update": {"name": self.fs.doc_path("payment_advices", adv_rb["doc_id"]), "fields": self._encode_fields(adv_rb["patch"])},
                    "updateMask": {"fieldPaths": list(adv_rb["patch"].keys())},
                })

        # Remove the old ledger lines and the journal entries that funded them.
        for ln in lines:
            writes.append({"delete": self.fs.doc_path("transactions", str(ln.get("id")))})
        for ref in rev["je_refs"]:
            for je in self.fs.query_eq("journal_entries", "source_reference", ref, limit=100):
                if str(je.get("source_module") or "") == "REMITTANCE_WATERFALL":
                    writes.append({"delete": self.fs.doc_path("journal_entries", str(je.get("id")))})

        tx = self.fs.begin_transaction()
        try:
            self.fs.commit_transaction(tx, writes)
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

        # Repost the corrected split. The reversal above is already committed, so
        # the repost must not be left to a single attempt: retry transient Firestore
        # failures (e.g. HTTP 429 rate limiting) with exponential backoff.
        repost: Optional[Dict[str, Any]] = None
        last_err: Optional[Exception] = None
        for attempt in range(6):
            try:
                repost = self.process_simplified_remittance(
                    member_id=member_id,
                    source=source or "POLARIS_BANK_TRANSFER",
                    transaction_type="CREDIT",
                    payment_date=payment_date or now_iso[:10],
                    total_amount=float(total_amount),
                    payment_ref=(str(payment_ref).strip() if payment_ref else group_reference),
                    narration=narration or f"Remittance modification ({group_reference})",
                    allocations=allocations or {},
                    linked_payment_id=None,
                    officer_id=self._clean_officer_id(officer_id),
                    _allow_existing_ref=True,
                )
                break
            except Exception as exc:  # noqa: BLE001 - retry transient Firestore errors
                last_err = exc
                if attempt < 5:
                    time.sleep(min(0.5 * (2 ** attempt), 8.0))
        if repost is None:
            raise RuntimeError(
                f"Remittance {group_reference} was reversed but the corrected repost failed "
                f"after retries: {last_err}. The member's sub-ledger has been unwound; "
                f"re-post the corrected split before serving further requests."
            )

        self.log_audit_event(
            user_id=self._clean_officer_id(officer_id),
            actor_name=officer_name or "Treasury Officer",
            actor_role=actor_role,
            action=action,
            resource_type="REMITTANCE",
            resource_id=str(group_reference),
            details_before={"total": self._kobo_to_naira(rev["total_kobo"]), "allocations": rev["allocations"]},
            details_after={"total": round(float(total_amount or 0.0), 2), "allocations": allocations, "reason": reason},
            summary=f"{action} for {group_reference} (member #{member_id}). Reason: {reason}",
        )

        return {
            "status": "SUCCESS",
            "group_reference": group_reference,
            "member_id": member_id,
            "removed_lines": len(lines),
            "mutated": len(lines),
            "previous_allocations": rev["allocations"],
            "repost": repost,
            "message": f"Remittance {group_reference} reversed and reposted successfully.",
        }

    def modify_grouped_remittance(self, group_reference: str, member_id: int, source: str = "",
                                  transaction_type: str = "CREDIT", payment_date: Optional[str] = None,
                                  total_amount: float = 0.0, payment_ref: Optional[str] = None,
                                  narration: Optional[str] = None, allocations: Optional[Dict[str, float]] = None,
                                  officer_id: Any = None, officer_name: str = "", reason: str = "",
                                  **kwargs) -> Dict[str, Any]:
        return self._reverse_and_repost_remittance(
            group_reference=group_reference, member_id=member_id, source=source,
            transaction_type=transaction_type, payment_date=payment_date, total_amount=total_amount,
            payment_ref=payment_ref, narration=narration, allocations=allocations or {},
            officer_id=officer_id, officer_name=officer_name,
            reason=reason or "Chairman modification (reverse & repost)",
            action="REMITTANCE_MODIFIED", actor_role="CHAIRMAN_PRESIDENT",
        )

    def redistribute_remittance(self, distribution_id: Any, new_allocations: Dict[str, float],
                                officer_id: Any = None, officer_role: str = "", reason: str = "") -> Dict[str, Any]:
        """Reallocate an already-posted remittance across member ledgers.

        In the Firestore model a remittance's split is stored as its child ledger
        rows, so `distribution_id` identifies the group through any one of its
        transaction ids. The new split must total the same amount that was received.
        """
        anchor = self.fs.get_doc("transactions", str(distribution_id))
        if not anchor:
            raise ValueError(f"Remittance distribution '{distribution_id}' not found.")
        member_id = int(anchor.get("member_id"))
        group_reference = str(anchor.get("channel_reference") or "").strip() or self._consolidated_payment_key(anchor)

        lines = self._find_remittance_group_lines(member_id, group_reference)
        if not lines:
            raise ValueError(f"No live ledger lines found for remittance '{group_reference}'.")

        received = round(sum(self._kobo_to_naira(ln.get("amount_kobo") or self._naira_to_kobo(ln.get("amount") or 0)) for ln in lines), 2)
        mapped: Dict[str, float] = {}
        for raw_key, amount in (new_allocations or {}).items():
            cat = self._ALLOCATION_KEY_TO_CATEGORY.get(str(raw_key or "").strip())
            if not cat:
                cat = str(raw_key or "").strip().upper()
            mapped[cat] = round(mapped.get(cat, 0.0) + float(amount or 0.0), 2)
        mapped = {k: v for k, v in mapped.items() if v > 0}
        total_new = round(sum(mapped.values()), 2)
        if abs(total_new - received) > 0.05:
            raise ValueError(
                f"Redistributed sum (NGN {total_new:,.2f}) must match total received (NGN {received:,.2f})."
            )

        res = self._reverse_and_repost_remittance(
            group_reference=group_reference, member_id=member_id,
            source=str(anchor.get("payment_method") or "POLARIS_BANK_TRANSFER"),
            transaction_type="CREDIT", payment_date=str(anchor.get("transaction_date") or ""),
            total_amount=received, payment_ref=group_reference,
            narration=f"Redistributed by {officer_role or 'Treasury'}: {reason or 'Adjusted split'}",
            allocations=mapped, officer_id=officer_id, officer_name=officer_role,
            reason=reason or "Adjusted split",
            action="REMITTANCE_REDISTRIBUTED", actor_role=officer_role or "TREASURY",
        )
        res["distribution_id"] = distribution_id
        res["allocations"] = mapped
        return res

    def reverse_or_delete_transaction(self, transaction_id: int, officer_id: Any = None,
                                      officer_name: str = "", reason: str = "", **kwargs) -> Dict[str, Any]:
        """Reverse one posted ledger line: unwinds its balance impact, flags it REVERSED."""
        txn = self.fs.get_doc("transactions", str(transaction_id))
        if not txn:
            raise ValueError(f"Transaction #{transaction_id} not found.")
        if str(txn.get("status") or "").upper() == "REVERSED":
            raise ValueError(f"Transaction #{transaction_id} is already reversed.")

        member_id = int(txn.get("member_id"))
        rev = self._reverse_lines_into_accounts([txn], member_id)
        now_iso = self._now_iso()

        writes: List[Dict[str, Any]] = [
            {"update": {"name": self.fs.doc_path("savings_accounts", str(member_id)), "fields": self._encode_fields(rev["savings"])}},
            {"update": {"name": self.fs.doc_path("share_accounts", str(member_id)), "fields": self._encode_fields(rev["shares"])}},
            {"update": {"name": self.fs.doc_path("welfare_accounts", str(member_id)), "fields": self._encode_fields(rev["welfare"])}},
        ]
        if rev["member"]:
            writes.append({"update": {"name": self.fs.doc_path("members", str(member_id)), "fields": self._encode_fields(rev["member"])}})
        if rev["loan"]:
            writes.append({"update": {"name": self.fs.doc_path("loans", str(rev["loan"].get("id"))), "fields": self._encode_fields(rev["loan"])}})
        for v in rev["vaults"]:
            writes.append({"update": {"name": self.fs.doc_path("target_savings_accounts", str(v.get("id"))), "fields": self._encode_fields(v)}})

        new_narration = (str(txn.get("narration") or "") + f" [REVERSED: {reason}]")[:500]
        writes.append({
            "update": {"name": self.fs.doc_path("transactions", str(transaction_id)), "fields": self._encode_fields({
                "status": "REVERSED",
                "narration": new_narration,
                "reversal_reason": reason,
                "reversed_by": self._clean_officer_id(officer_id),
                "updated_at": now_iso,
            })},
            "updateMask": {"fieldPaths": ["status", "narration", "reversal_reason", "reversed_by", "updated_at"]},
        })

        tx = self.fs.begin_transaction()
        try:
            self.fs.commit_transaction(tx, writes)
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

        self.log_audit_event(
            user_id=self._clean_officer_id(officer_id),
            actor_name=officer_name or "Treasury Officer",
            actor_role="CHAIRMAN_PRESIDENT",
            action="TRANSACTION_REVERSED",
            resource_type="TRANSACTION",
            resource_id=str(transaction_id),
            details_before={"amount": float(txn.get("amount") or 0.0), "category": txn.get("ledger_category"), "type": txn.get("transaction_type"), "status": txn.get("status")},
            details_after={"status": "REVERSED", "reason": reason},
            summary=f"Reversed Transaction #{transaction_id} ({txn.get('transaction_ref')}) of NGN {float(txn.get('amount') or 0.0):,.2f}. Reason: {reason}",
        )
        return {
            "status": "SUCCESS",
            "mutated": 1,
            "transaction_id": transaction_id,
            "message": f"Transaction #{transaction_id} reversed successfully.",
        }

    def update_transaction_details(self, transaction_id: int, officer_id: Any = None, officer_name: str = "",
                                   new_amount: Optional[float] = None, new_narration: Optional[str] = None,
                                   new_payment_method: Optional[str] = None, new_bank_name: Optional[str] = None,
                                   **kwargs) -> Dict[str, Any]:
        """Adjust a posted ledger line's amount/narration and reconcile the balance variance."""
        txn = self.fs.get_doc("transactions", str(transaction_id))
        if not txn:
            raise ValueError(f"Transaction #{transaction_id} not found.")
        if str(txn.get("status") or "").upper() == "REVERSED":
            raise ValueError(f"Cannot modify already REVERSED transaction #{transaction_id}.")

        member_id = int(txn.get("member_id"))
        cat = str(txn.get("ledger_category") or "SAVINGS").upper()
        ttype = str(txn.get("transaction_type") or "CREDIT").upper()
        old_amount = round(float(txn.get("amount") or 0.0), 2)
        now_iso = self._now_iso()

        patch: Dict[str, Any] = {}
        if new_narration is not None:
            patch["narration"] = str(new_narration).strip()
        if new_bank_name is not None:
            _bn = str(new_bank_name).strip()
            patch["bank_name"] = _bn or None
            if new_payment_method is None and _bn:
                patch["payment_method"] = f"DIRECT_TRANSFER: {_bn}"
        if new_payment_method is not None:
            _pm = str(new_payment_method).strip()
            if _pm:
                patch["payment_method"] = _pm
        balance_writes: List[Dict[str, Any]] = []

        diff = round(float(new_amount) - old_amount, 2) if new_amount is not None else 0.0
        if abs(diff) > 0.001:
            delta_kobo = self._naira_to_kobo(diff)
            if ttype == "DEBIT":
                delta_kobo = -delta_kobo
            if cat == "SAVINGS":
                acc = self.fs.get_doc("savings_accounts", str(member_id)) or {"member_id": member_id, "total_balance_kobo": 0}
                acc["total_balance_kobo"] = max(0, int(acc.get("total_balance_kobo", 0)) + delta_kobo)
                acc["total_balance"] = self._kobo_to_naira(acc["total_balance_kobo"])
                enc_kobo = int(acc.get("encumbered_balance_kobo") or 0)
                acc["available_balance"] = self._kobo_to_naira(max(0, acc["total_balance_kobo"] - enc_kobo))
                acc["last_updated"] = now_iso
                balance_writes = [{"update": {"name": self.fs.doc_path("savings_accounts", str(member_id)), "fields": self._encode_fields(acc)}}]
            elif cat == "SHARE_CAPITAL" and ttype == "CREDIT":
                acc = self.fs.get_doc("share_accounts", str(member_id)) or {"member_id": member_id, "paid_up_amount_kobo": 0}
                acc["paid_up_amount_kobo"] = max(0, int(acc.get("paid_up_amount_kobo", 0)) + delta_kobo)
                acc["paid_up_amount"] = self._kobo_to_naira(acc["paid_up_amount_kobo"])
                units = acc["paid_up_amount_kobo"] // 100_000
                acc["units_held"] = units
                acc["is_minimum_met"] = units >= 5
                acc["benefits_qualified"] = units >= 5
                acc["last_updated"] = now_iso
                balance_writes = [{"update": {"name": self.fs.doc_path("share_accounts", str(member_id)), "fields": self._encode_fields(acc)}}]
            elif cat == "WELFARE_FUND" and ttype == "CREDIT":
                acc = self.fs.get_doc("welfare_accounts", str(member_id)) or {"member_id": member_id, "total_contributed_kobo": 0}
                acc["total_contributed_kobo"] = max(0, int(acc.get("total_contributed_kobo", 0)) + delta_kobo)
                acc["total_contributed"] = self._kobo_to_naira(acc["total_contributed_kobo"])
                acc["cumulative_contributions"] = acc["total_contributed"]
                acc["last_updated"] = now_iso
                balance_writes = [{"update": {"name": self.fs.doc_path("welfare_accounts", str(member_id)), "fields": self._encode_fields(acc)}}]
            patch["amount_kobo"] = self._naira_to_kobo(new_amount)
            patch["amount"] = round(float(new_amount), 2)

        if not patch:
            raise ValueError("No changes supplied.")

        patch["status"] = "MODIFIED"
        patch["updated_at"] = now_iso
        writes = balance_writes + [{
            "update": {"name": self.fs.doc_path("transactions", str(transaction_id)), "fields": self._encode_fields(patch)},
            "updateMask": {"fieldPaths": list(patch.keys())},
        }]

        tx = self.fs.begin_transaction()
        try:
            self.fs.commit_transaction(tx, writes)
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

        self.log_audit_event(
            user_id=self._clean_officer_id(officer_id),
            actor_name=officer_name or "Chairman",
            actor_role="CHAIRMAN_PRESIDENT",
            action="TRANSACTION_MODIFIED",
            resource_type="TRANSACTION",
            resource_id=str(transaction_id),
            details_before={"amount": old_amount, "narration": txn.get("narration")},
            details_after={"amount": float(new_amount or old_amount), "narration": new_narration or txn.get("narration")},
            summary=f"Modified Transaction #{transaction_id} ({txn.get('transaction_ref')}). New amount: NGN {float(new_amount or old_amount):,.2f}",
        )
        return {
            "status": "SUCCESS",
            "mutated": 1,
            "transaction_id": transaction_id,
            "message": f"Transaction #{transaction_id} updated successfully.",
        }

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
        rows = (
            self.fs.query_eq("administrative_ledgers", "status", status, limit=100)
            if status
            else self.fs.list_collection("administrative_ledgers", page_size=100)
        )
        accts = self.fs.list_collection("member_administrative_accounts", page_size=500)
        for r in rows:
            lid = r.get("id")
            sub = [a for a in accts if str(a.get("ledger_id")) == str(lid)]
            tb = round(sum(float(a.get("total_billed") or 0.0) for a in sub), 2)
            tc = round(sum(float(a.get("total_paid") or 0.0) for a in sub), 2)
            to = round(max(0.0, tb - tc), 2)
            r["enrolled_members"] = len(sub)
            r["total_billed"] = tb
            r["total_collected"] = tc
            r["total_outstanding"] = to
            r["collection_percent"] = round((tc / tb) * 100.0, 2) if tb > 0 else 0.0
        return rows

    def update_administrative_ledger_status(self, ledger_id: int, status: str, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("administrative_ledgers", str(ledger_id), {"status": status, "updated_at": self._now_iso()})
        return {"status": "success"}

    def get_administrative_ledger_members(self, ledger_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("member_administrative_accounts", "ledger_id", int(ledger_id), limit=200)

    def get_member_administrative_ledgers(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("member_administrative_accounts", "member_id", int(member_id), limit=50)
