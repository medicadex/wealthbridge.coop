"""
WEALTHBRIDGE — Firestore Credit, Fines, Exits, Dividends & Member Reports Mixin
=============================================================================
Covers Loan Products, Guarantors, Offer Schedule, Loan Foreclosure Offset,
Disciplinary Fines, Member Exit Settlement, Dividend Periods/Simulation/Posting,
and Member Financial Health / Statements / Passbook / Unified Ledger.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class FirestoreCreditReportsMixin:
    """Mixin providing Credit, Fines, Exits, Dividends, and Member Reports methods."""

    # ── Loan Products & Guarantors ────────────────────────────────────────
    def create_loan_product(self, product_name: str, product_code: str, max_principal_ceiling: float, admin_cost_fee_percent: float = 5.0, **kwargs) -> Dict[str, Any]:
        pid = self.fs.next_seq("loan_products")
        doc = {
            "id": pid,
            "product_name": product_name.strip(),
            "product_code": product_code.strip().upper(),
            "max_principal_ceiling": float(max_principal_ceiling),
            "max_principal_ceiling_kobo": self._naira_to_kobo(max_principal_ceiling),
            "admin_cost_fee_percent": float(admin_cost_fee_percent),
            "max_multiplier_of_savings": float(kwargs.get("max_multiplier_of_savings", 2.0)),
            "min_tenure_months": int(kwargs.get("min_tenure_months", 1)),
            "max_tenure_months": int(kwargs.get("max_tenure_months", 12)),
            "form_fee": float(kwargs.get("form_fee", 1000.0)),
            "is_active": True,
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("loan_products", str(pid), doc)
        return {"status": "success", "data": doc}

    def update_loan_product(self, product_id: int, **kwargs) -> Dict[str, Any]:
        patch = {**kwargs, "updated_at": self._now_iso()}
        if "max_principal_ceiling" in patch:
            patch["max_principal_ceiling_kobo"] = self._naira_to_kobo(patch["max_principal_ceiling"])
        self.fs.set_doc("loan_products", str(product_id), patch)
        return {"status": "success"}

    def get_active_guarantor_candidates(self, exclude_member_id: Optional[int] = None, member_id: Optional[int] = None, **kwargs) -> List[Dict[str, Any]]:
        ex_id = exclude_member_id if exclude_member_id is not None else member_id
        members = self.fs.query_eq("members", "status", "ACTIVE", limit=200)
        return [self._safe_member(m) for m in members if ex_id is None or int(m.get("id", -1)) != int(ex_id)]

    def get_member_guarantor_requests(self, member_id: int) -> List[Dict[str, Any]]:
        loans = self.fs.list_collection("loans", page_size=200)
        out = []
        for l in loans:
            for g in (l.get("guarantors") or []):
                if int(g.get("guarantor_member_id", g.get("member_id", -1))) == int(member_id):
                    out.append({"loan_id": l["id"], "loan_reference": l["loan_reference"], "borrower_member_id": l["member_id"], "principal_amount": l.get("principal_amount"), **g})
        return out

    def respond_to_guarantor_request(self, loan_id: int, guarantor_member_id: int, decision: str, **kwargs) -> Dict[str, Any]:
        loan = self.fs.get_doc("loans", str(loan_id))
        if not loan:
            raise ValueError("Loan not found.")
        updated = []
        for g in (loan.get("guarantors") or []):
            if int(g.get("guarantor_member_id", g.get("member_id", -1))) == int(guarantor_member_id):
                g["status"] = decision.upper()
                g["responded_at"] = self._now_iso()
            updated.append(g)
        loan["guarantors"] = updated
        self.fs.set_doc("loans", str(loan_id), loan)
        return {"status": "success"}

    def get_loan_offer_schedule_data(self, loan_id: int) -> Dict[str, Any]:
        loan = self.fs.get_doc("loans", str(loan_id))
        if not loan:
            raise ValueError("Loan not found.")
        member = self.fs.get_doc("members", str(loan["member_id"])) or {}
        principal = float(loan.get("principal_amount") or 0.0)
        tenure = max(1, int(loan.get("tenure_months") or 1))
        monthly = round(principal / tenure, 2)
        schedule = [{"installment_no": i, "amount": monthly} for i in range(1, tenure + 1)]
        return {"loan": loan, "member": self._safe_member(member), "schedule": schedule}

    def execute_loan_foreclosure_offset(self, loan_id: int, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        loan = self.fs.get_doc("loans", str(loan_id))
        if not loan:
            raise ValueError("Loan not found.")
        loan["status"] = "SETTLED_FORECLOSED"
        loan["foreclosed_by"] = self._clean_officer_id(officer_id)
        loan["updated_at"] = self._now_iso()
        self.fs.set_doc("loans", str(loan_id), loan)
        return {"status": "success", "data": loan}

    # ── Disciplinary Fines & Member Exit Settlement ───────────────────────
    def issue_disciplinary_fine(self, member_id: int, amount: float, reason: str, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        fid = self.fs.next_seq("disciplinary_fines")
        amt_kobo = self._naira_to_kobo(amount)
        doc = {
            "id": fid,
            "member_id": int(member_id),
            "amount": self._kobo_to_naira(amt_kobo),
            "amount_kobo": amt_kobo,
            "reason": reason,
            "status": "UNPAID",
            "issued_by": self._clean_officer_id(officer_id),
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("disciplinary_fines", str(fid), doc)
        return {"status": "success", "data": doc}

    def approve_member_exit_settlement(self, exit_id: int, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        ex = self.fs.get_doc("member_exits", str(exit_id))
        if not ex:
            raise ValueError("Exit request not found.")
        mid = int(ex["member_id"])
        stmt = self.get_member_statement(mid)
        net_payout = round(float(stmt.get("savings_balance", 0.0)) + float(stmt.get("share_capital", 0.0)), 2)
        ex.update({"status": "SETTLED", "net_payout": net_payout, "approved_by": self._clean_officer_id(officer_id), "settled_at": self._now_iso()})
        self.fs.set_doc("member_exits", str(exit_id), ex)
        self.fs.set_doc("members", str(mid), {"status": "EXITED", "exit_date": self._now_iso()[:10]})
        return {"status": "success", "data": ex}

    # ── Dividends ─────────────────────────────────────────────────────────
    def save_dividend_period(self, financial_year: int, distributable_surplus: float, **kwargs) -> Dict[str, Any]:
        did = self.fs.next_seq("dividend_periods")
        kobo = self._naira_to_kobo(distributable_surplus)
        doc = {
            "id": did,
            "financial_year": int(financial_year),
            "distributable_surplus": self._kobo_to_naira(kobo),
            "distributable_surplus_kobo": kobo,
            "status": "DRAFT",
            "created_at": self._now_iso(),
            **kwargs,
        }
        self.fs.set_doc("dividend_periods", str(did), doc)
        return {"status": "success", "data": doc}

    def get_dividend_period_details(self, period_id: int) -> Dict[str, Any]:
        p = self.fs.get_doc("dividend_periods", str(period_id))
        if not p:
            raise ValueError("Dividend period not found.")
        allocs = self.fs.query_eq("dividend_allocations", "period_id", int(period_id), limit=500)
        return {"period": p, "allocations": allocs}

    def simulate_dividend_distribution(self, period_id: Optional[int] = None, period_name: str = "", financial_year_start: str = "", financial_year_end: str = "", net_surplus: float = 0.0, statutory_reserve_pct: float = 25.0, education_fund_pct: float = 5.0, honorarium_pct: float = 10.0, weight_share_pct: float = 50.0, weight_savings_pct: float = 30.0, weight_patronage_pct: float = 20.0, min_shares: int = 5, min_months: int = 6, disqualify_arrears: bool = True, simulated_by: Any = None, **kwargs) -> Dict[str, Any]:
        gross_kobo = self._naira_to_kobo(net_surplus)
        res_kobo = int(round(gross_kobo * (float(statutory_reserve_pct) / 100.0)))
        edu_kobo = int(round(gross_kobo * (float(education_fund_pct) / 100.0)))
        hon_kobo = int(round(gross_kobo * (float(honorarium_pct) / 100.0)))
        net_dist_kobo = max(0, gross_kobo - res_kobo - edu_kobo - hon_kobo)
        p = self.fs.get_doc("dividend_periods", str(period_id)) if period_id is not None else {
            "period_name": period_name,
            "net_surplus": round(float(net_surplus), 2),
            "statutory_reserve_pct": float(statutory_reserve_pct),
            "statutory_reserve_amount": self._kobo_to_naira(res_kobo),
            "education_fund_pct": float(education_fund_pct),
            "education_fund_amount": self._kobo_to_naira(edu_kobo),
            "honorarium_pct": float(honorarium_pct),
            "honorarium_amount": self._kobo_to_naira(hon_kobo),
            "distributable_surplus_kobo": net_dist_kobo,
            "distributable_surplus": self._kobo_to_naira(net_dist_kobo),
        }
        if not p:
            raise ValueError("Dividend period not found.")
        shrs = self.fs.list_collection("share_accounts", page_size=500)
        qualified_shrs = [s for s in shrs if int(s.get("units_held") or 0) >= int(min_shares or 5) or s.get("benefits_qualified")]
        total_paid_kobo = sum(int(s.get("paid_up_amount_kobo", 0)) for s in qualified_shrs)
        surplus_kobo = int(p.get("distributable_surplus_kobo") or net_dist_kobo)
        allocs = []
        for s in qualified_shrs:
            if total_paid_kobo <= 0:
                continue
            share_kobo = int(s.get("paid_up_amount_kobo", 0))
            div_kobo = (surplus_kobo * share_kobo) // total_paid_kobo
            allocs.append({"member_id": s["member_id"], "dividend_kobo": div_kobo, "dividend_amount": self._kobo_to_naira(div_kobo)})
        return {"period": p, "allocations": allocs}

    def approve_and_post_dividend(self, period_id: int, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        sim = self.simulate_dividend_distribution(period_id)
        for a in sim["allocations"]:
            aid = self.fs.next_seq("dividend_allocations")
            self.fs.set_doc("dividend_allocations", str(aid), {"id": aid, "period_id": int(period_id), **a, "posted_at": self._now_iso()})
        self.fs.set_doc("dividend_periods", str(period_id), {"status": "POSTED", "approved_by": self._clean_officer_id(officer_id)})
        return {"status": "success", "allocated_members": len(sim["allocations"])}

    # ── Member Financial Health, Statements, Passbook & Unified Ledger ────
    def get_member_financial_health(self, member_id: int, fiscal_year: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        import calendar
        from datetime import date as dt_date

        stmt = self.get_member_statement(member_id)
        loans = self.get_member_loans(member_id)
        active_loans = [l for l in loans if l.get("status") not in ("DECLINED", "SETTLED_FORECLOSED", "PAID_OFF")]
        out_loans = round(sum(float(l.get("outstanding_balance") or 0.0) for l in active_loans), 2)
        tgts = self.fs.query_eq("target_savings_accounts", "member_id", int(member_id), limit=50)
        tgt_bal = round(sum(float(t.get("current_balance") or 0.0) for t in tgts), 2)
        sav = float(stmt.get("savings_balance") or 0.0)
        avail = float(stmt.get("available_savings_balance") or 0.0)
        enc = float(stmt.get("encumbered_balance") or 0.0)
        shr = float(stmt.get("share_capital") or 0.0)
        units = int(stmt.get("share_units") or 0)
        wlf = float(stmt.get("welfare_balance") or 0.0)
        tot_assets = round(sav + tgt_bal + shr, 2)
        nw_amt = round(tot_assets - out_loans, 2)

        cfg = self.get_system_config() if hasattr(self, "get_system_config") else {}
        fy_start_month = int((cfg or {}).get("FINANCIAL_YEAR_START_MONTH", 10))
        today = datetime.now(timezone.utc).date()
        current_fy = today.year + 1 if today.month >= fy_start_month else today.year
        sel_fy = int(fiscal_year or current_fy)

        txns = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        # Map refunded original references so refunded credits are excluded from credit totals & counts
        # without treating Squad refunds as regular member debits.
        refunded_by_orig_ref: Dict[str, float] = {}
        for t in txns:
            if (
                str(t.get("payment_method") or "").upper() == "SQUAD_REFUND"
                and str(t.get("status") or "").upper() != "REVERSED"
            ):
                ch = str(t.get("channel_reference") or "").strip()
                orig_ref = ch[7:] if ch.upper().startswith("REFUND-") else ch
                if orig_ref:
                    refunded_by_orig_ref[orig_ref] = round(
                        refunded_by_orig_ref.get(orig_ref, 0.0) + float(t.get("amount") or 0.0), 2
                    )

        raw_credits = [
            t for t in txns
            if str(t.get("transaction_type") or "").upper() == "CREDIT"
            and str(t.get("status") or "").upper() != "REVERSED"
        ]
        credit_by_ref: Dict[str, float] = {}
        for t in raw_credits:
            rk = str(t.get("channel_reference") or "").strip() or str(t.get("transaction_ref") or t.get("id"))
            credit_by_ref[rk] = round(credit_by_ref.get(rk, 0.0) + float(t.get("amount") or 0.0), 2)

        fully_refunded_refs = {
            rk for rk, ref_amt in refunded_by_orig_ref.items()
            if ref_amt >= credit_by_ref.get(rk, 0.0) > 0.0
        }
        credit_txns = [
            t for t in raw_credits
            if (str(t.get("channel_reference") or "").strip() or str(t.get("transaction_ref") or t.get("id"))) not in fully_refunded_refs
        ]

        month_names = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        monthly_matrix: List[Dict[str, Any]] = []
        for i in range(12):
            m_num = ((fy_start_month - 1 + i) % 12) + 1
            c_year = sel_fy - 1 if m_num >= fy_start_month else sel_fy
            m_name = month_names[m_num]
            ym_prefix = f"{c_year:04d}-{m_num:02d}"
            start_dt = dt_date(c_year, m_num, 1)
            is_future = start_dt > today
            is_current = (c_year == today.year and m_num == today.month)

            m_txns = [
                t for t in credit_txns
                if str(t.get("transaction_date") or t.get("created_at") or "").startswith(ym_prefix)
            ]
            amt_paid = round(sum(float(t.get("amount") or 0.0) for t in m_txns), 2)
            distinct_refs = {
                str(t.get("channel_reference") or "").strip() or str(t.get("transaction_ref") or t.get("id"))
                for t in m_txns
            }
            # Subtract any partial refunds belonging to credits in this month
            for rk in distinct_refs:
                if rk in refunded_by_orig_ref and rk not in fully_refunded_refs:
                    amt_paid = max(0.0, round(amt_paid - refunded_by_orig_ref[rk], 2))
            # Count CONSOLIDATED payments (one per actual remittance), not raw ledger lines.
            pay_count = len({self._consolidated_payment_key(t, member_id=member_id) for t in m_txns}) if amt_paid > 0 else 0

            if is_future:
                m_status = "UPCOMING"
            elif amt_paid > 0:
                m_status = "PAID"
            else:
                m_status = "MISSED"

            monthly_matrix.append({
                "fiscal_month_index": i + 1,
                "calendar_month": m_num,
                "calendar_year": c_year,
                "month_name": m_name,
                "period_label": f"{m_name} {c_year}",
                "is_future": is_future,
                "is_current": is_current,
                "status": m_status,
                "total_paid": amt_paid,
                "payment_count": pay_count,
                "transactions_count": pay_count,
            })

        years = sorted(list({current_fy, current_fy - 1, *( [current_fy - 2] if current_fy - 2 >= 2025 else [] )}), reverse=True)
        return {
            **stmt,
            "active_loans_count": len(active_loans),
            "borrowing_power": round(sav * 2.0, 2),
            "member": stmt,
            "fiscal_year": sel_fy,
            "current_fiscal_year": current_fy,
            "available_fiscal_years": years,
            "fiscal_period_label": f"FY {sel_fy} (Oct {sel_fy - 1} - Sep {sel_fy})",
            "monthly_matrix": monthly_matrix,
            "ledger_balances": {
                "savings": {"account_name": "Ordinary / Regular Co-op Savings", "total_balance": sav, "available_balance": avail, "encumbered_balance": enc},
                "shares": {"account_name": "Cooperative Share Capital (Equity)", "total_value": shr, "units_held": units, "is_minimum_met": bool(stmt.get("benefits_qualified"))},
                "loans": {"total_outstanding": out_loans, "active_count": len(active_loans), "items": active_loans},
                "targets": {"total_balance": tgt_bal, "count": len(tgts), "items": tgts},
                "welfare": {"account_name": "Welfare Solidarity Pool (Art. 13)", "total_contributed": wlf},
            },
            "net_worth": {
                "regular_savings": sav,
                "target_savings": tgt_bal,
                "share_equity": shr,
                "share_units": units,
                "total_assets": tot_assets,
                "outstanding_loans": out_loans,
                "unpaid_fines": 0.0,
                "total_liabilities": out_loans,
                "net_worth_amount": nw_amt,
                "status": "POSITIVE" if nw_amt >= 0 else "NEGATIVE",
                "takeaway_label": f"{'+' if nw_amt >= 0 else ''}₦{nw_amt:,.2f}",
            },
        }

    def get_member_credits_statement(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        stmt = self.get_member_statement(member_id)
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        raw_txs = [
            r for r in rows
            if r.get("transaction_type") == "CREDIT"
            and r.get("status") != "REVERSED"
            and (not year or str(r.get("created_at", "")).startswith(str(year)))
        ]
        raw_txs.sort(key=lambda x: (str(x.get("created_at", "")), int(x.get("id") or 0)), reverse=True)

        total_remitted = 0.0
        cat_totals: Dict[str, float] = {
            "SAVINGS": 0.0,
            "SHARE_CAPITAL": 0.0,
            "WELFARE_FUND": 0.0,
            "REGISTRATION_FEE": 0.0,
            "LOAN_REPAYMENT": 0.0,
            "DISCIPLINARY_FINE": 0.0,
            "ADMINISTRATIVE_LEVY": 0.0,
            "OTHER": 0.0,
        }
        method_totals: Dict[str, float] = {}
        grouped: Dict[str, Dict[str, Any]] = {}

        for tx in raw_txs:
            amt = round(float(tx.get("amount") or 0.0), 2)
            total_remitted += amt
            cat = str(tx.get("ledger_category") or "OTHER")
            cat_totals[cat if cat in cat_totals else "OTHER"] += amt
            pm = str(tx.get("payment_method") or "UNKNOWN")
            method_totals[pm] = method_totals.get(pm, 0.0) + amt

            g_key = self._consolidated_payment_key(tx, member_id=member_id)
            if g_key not in grouped:
                _cref = str(tx.get("channel_reference") or "").strip()
                _tref = str(tx.get("transaction_ref") or "").strip()
                _display_ref = _cref if (_cref and not _cref.startswith("TXN-")) else (_tref or g_key)
                grouped[g_key] = {
                    "id": tx.get("id"),
                    "transaction_ref": _display_ref,
                    "transaction_date": str(tx.get("transaction_date") or tx.get("created_at") or "")[:16].replace("T", " "),
                    "ledger_category": "CONSOLIDATED_REMITTANCE",
                    "amount": amt,
                    "payment_method": pm,
                    "channel_reference": tx.get("channel_reference") or _display_ref,
                    "narration": tx.get("narration") or "Inward Remittance Lodgement",
                    "status": tx.get("status", "VERIFIED"),
                    "distribution": {
                        "savings": 0.0, "shares": 0.0, "welfare": 0.0,
                        "registration": 0.0, "loan": 0.0, "fines": 0.0, "admin_levy": 0.0,
                    },
                    "breakdown_items": [],
                }
            else:
                grouped[g_key]["amount"] = round(grouped[g_key]["amount"] + amt, 2)

            d = grouped[g_key]["distribution"]
            if cat == "SAVINGS": d["savings"] += amt
            elif cat == "SHARE_CAPITAL": d["shares"] += amt
            elif cat == "WELFARE_FUND": d["welfare"] += amt
            elif cat == "REGISTRATION_FEE": d["registration"] += amt
            elif cat == "LOAN_REPAYMENT": d["loan"] += amt
            elif cat == "DISCIPLINARY_FINE": d["fines"] += amt
            elif cat == "ADMINISTRATIVE_LEVY": d["admin_levy"] += amt
            grouped[g_key]["breakdown_items"].append({
                "id": tx.get("id"),
                "ref": tx.get("transaction_ref"),
                "category": cat,
                "amount": amt,
            })

        entries = list(grouped.values())
        return {
            "report_type": "ALL_CREDITS",
            "financial_year": year if year else "ALL_TIME",
            "period_label": f"Financial Year {year}" if year else "All Time (Cumulative)",
            "generated_at": self._now_iso(),
            "member": stmt,
            "summary": {
                "total_remitted": round(total_remitted, 2),
                "remittance_count": len(entries),
                "category_breakdown": {k: round(v, 2) for k, v in cat_totals.items()},
                "method_breakdown": {k: round(v, 2) for k, v in method_totals.items()},
            },
            "entries": entries,
        }

    def get_member_debits_statement(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        stmt = self.get_member_statement(member_id)
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        raw_txs = [
            r for r in rows
            if r.get("transaction_type") == "DEBIT"
            and r.get("status") != "REVERSED"
            and (not year or str(r.get("created_at", "")).startswith(str(year)))
        ]
        raw_txs.sort(key=lambda x: (str(x.get("created_at", "")), int(x.get("id") or 0)), reverse=True)

        total_disbursed = 0.0
        cat_totals: Dict[str, float] = {"SAVINGS": 0.0, "LOAN_DISBURSEMENT": 0.0, "WELFARE_GRANT": 0.0, "OTHER": 0.0}
        entries = []
        for tx in raw_txs:
            amt = round(float(tx.get("amount") or 0.0), 2)
            total_disbursed += amt
            cat = str(tx.get("ledger_category") or "OTHER")
            cat_totals[cat if cat in cat_totals else "OTHER"] += amt
            entries.append({
                "id": tx.get("id"),
                "transaction_ref": tx.get("transaction_ref"),
                "transaction_date": str(tx.get("transaction_date") or tx.get("created_at") or "")[:16].replace("T", " "),
                "ledger_category": cat,
                "amount": amt,
                "payment_method": tx.get("payment_method"),
                "channel_reference": tx.get("channel_reference"),
                "narration": tx.get("narration"),
                "status": tx.get("status", "VERIFIED"),
            })

        return {
            "report_type": "ALL_DEBITS",
            "financial_year": year if year else "ALL_TIME",
            "period_label": f"Financial Year {year}" if year else "All Time (Cumulative)",
            "generated_at": self._now_iso(),
            "member": stmt,
            "summary": {
                "total_disbursed": round(total_disbursed, 2),
                "disbursement_count": len(entries),
                "category_breakdown": {k: round(v, 2) for k, v in cat_totals.items()},
            },
            "entries": entries,
        }

    def get_member_loans_statement(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        stmt = self.get_member_statement(member_id)
        loans = [l for l in self.get_member_loans(member_id) if not year or str(l.get("created_at", "")).startswith(str(year))]
        tot_p = round(sum(float(l.get("principal_amount") or 0.0) for l in loans), 2)
        tot_r = round(sum(float(l.get("amount_repaid") or 0.0) for l in loans), 2)
        tot_o = round(sum(float(l.get("outstanding_balance") or 0.0) for l in loans), 2)
        return {
            "report_type": "LOANS_STATEMENT",
            "generated_at": self._now_iso(),
            "member": stmt,
            "summary": {
                "total_loans_count": len(loans),
                "total_principal_borrowed": tot_p,
                "total_repaid": tot_r,
                "total_outstanding_balance": tot_o,
                "statutory_interest_rate": "0.0% (Zero Compounding Interest)",
                "admin_fee_rate": "5.0% Flat Cost Allocation",
            },
            "loans": loans,
        }

    def get_member_passbook_ledger(self, member_id: int, year: Optional[int] = None) -> Dict[str, Any]:
        stmt = self.get_member_statement(member_id)
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        rows = [
            r for r in rows
            if r.get("status") != "REVERSED"
            and (not year or str(r.get("transaction_date") or r.get("created_at") or "").startswith(str(year)))
        ]
        rows.sort(key=lambda x: (str(x.get("transaction_date") or x.get("created_at") or ""), int(x.get("id") or 0)))

        run_sav = run_shr = run_wlf = 0.0
        cred_sav = cred_shr = cred_wlf = cred_oth = 0.0
        deb_sav = deb_oth = 0.0
        entries = []
        for tx in rows:
            ttype = str(tx.get("transaction_type") or "CREDIT").upper()
            cat = str(tx.get("ledger_category") or "SAVINGS").upper()
            amt = round(float(tx.get("amount") or 0.0), 2)
            if ttype == "CREDIT":
                if cat == "SAVINGS":
                    run_sav = round(run_sav + amt, 2)
                    cred_sav = round(cred_sav + amt, 2)
                elif cat == "SHARE_CAPITAL":
                    run_shr = round(run_shr + amt, 2)
                    cred_shr = round(cred_shr + amt, 2)
                elif cat == "WELFARE_FUND":
                    run_wlf = round(run_wlf + amt, 2)
                    cred_wlf = round(cred_wlf + amt, 2)
                else:
                    cred_oth = round(cred_oth + amt, 2)
            else:
                if cat == "SAVINGS":
                    run_sav = round(run_sav - amt, 2)
                    deb_sav = round(deb_sav + amt, 2)
                else:
                    deb_oth = round(deb_oth + amt, 2)
            run_tot = round(run_sav + run_shr + run_wlf, 2)
            tx_date_str = str(tx.get("transaction_date") or tx.get("created_at") or "")[:16].replace("T", " ")
            entries.append({
                "id": tx.get("id"),
                "transaction_ref": tx.get("transaction_ref"),
                "transaction_date": tx_date_str,
                "transaction_type": ttype,
                "ledger_category": cat,
                "amount": amt,
                "payment_method": tx.get("payment_method") or "POLARIS_BANK_TRANSFER",
                "channel_reference": tx.get("channel_reference") or tx.get("transaction_ref"),
                "narration": tx.get("narration") or "",
                "status": tx.get("status", "VERIFIED"),
                "running_savings": run_sav,
                "running_shares": run_shr,
                "running_welfare": run_wlf,
                "running_total": run_tot,
            })

        tot_cred = round(cred_sav + cred_shr + cred_wlf + cred_oth, 2)
        tot_deb = round(deb_sav + deb_oth, 2)
        closing_sav = float(stmt.get("savings_balance") or run_sav)
        closing_shr = float(stmt.get("share_capital") or run_shr)
        closing_wlf = float(stmt.get("welfare_balance") or run_wlf)
        closing_tot = round(closing_sav + closing_shr + closing_wlf, 2)
        return {
            "report_type": "PASSBOOK_LEDGER",
            "financial_year": year if year else "ALL_TIME",
            "period_label": f"Financial Year {year}" if year else "All Time (Cumulative)",
            "generated_at": self._now_iso(),
            "member": stmt,
            "opening_balances": {"regular_savings": 0.0, "share_capital": 0.0, "welfare_fund": 0.0, "total_equity": 0.0},
            "period_movements": {
                "total_credits": tot_cred,
                "total_debits": tot_deb,
                "net_movement": round(tot_cred - tot_deb, 2),
                "credits_savings": cred_sav,
                "credits_shares": cred_shr,
                "credits_welfare": cred_wlf,
                "credits_other": cred_oth,
                "debits_savings": deb_sav,
                "debits_other": deb_oth,
                "transaction_count": len(entries),
            },
            "closing_balances": {
                "regular_savings": closing_sav,
                "share_capital": closing_shr,
                "share_units": int(closing_shr // 1000),
                "welfare_fund": closing_wlf,
                "total_equity": closing_tot,
                "ordinary_loan_capacity_2x": round(closing_sav * 2.0, 2),
            },
            "entries": entries,
        }

    def get_member_unified_ledger(self, member_id: int, limit: int = 200, offset: int = 0, year: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        stmt = self.get_member_statement(member_id)
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        rows = [
            r for r in rows
            if r.get("status") != "REVERSED"
            and (not year or str(r.get("transaction_date") or r.get("created_at") or "").startswith(str(year)))
        ]
        rows.sort(key=lambda x: (str(x.get("transaction_date") or x.get("created_at") or ""), int(x.get("id") or 0)), reverse=True)

        grouped_txns: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            g_key = self._consolidated_payment_key(r, member_id=member_id)
            t_date_str = str(r.get("transaction_date") or r.get("created_at") or "")[:16].replace("T", " ")
            ttype = str(r.get("transaction_type") or "CREDIT").upper()
            cat = str(r.get("ledger_category") or "SAVINGS").upper()
            amt = round(float(r.get("amount") or 0.0), 2)
            pm = r.get("payment_method") or "POLARIS_BANK_TRANSFER"
            if r.get("bank_name") and not str(pm).startswith("DIRECT_TRANSFER:"):
                pm = f"DIRECT_TRANSFER: {r['bank_name']}"
            # Historical Squad/DVA credits were written with the generic Polaris
            # channel before per-channel tagging; recover the true channel from the
            # narration / reference so older rows correlate with new ones.
            if str(pm).strip().upper() in ("", "POLARIS_BANK_TRANSFER"):
                _narr = str(r.get("narration") or "").lower()
                _cref = str(r.get("channel_reference") or "").strip().upper()
                if ("squad" in _narr) or _cref.startswith("WMC-SQD") or _cref.startswith("SQD"):
                    pm = "SQUAD_DVA" if ("dva" in _narr or "inward" in _narr or "inflow" in _narr) else "SQUAD_ONLINE"

            if g_key not in grouped_txns:
                display_ref = str(r.get("channel_reference") or "").strip() or str(r.get("transaction_ref") or g_key)
                grouped_txns[g_key] = {
                    "id": r.get("id"),
                    "transaction_ref": display_ref,
                    "channel_reference": r.get("channel_reference") or display_ref,
                    "date": t_date_str,
                    "type": ttype,
                    "direction": "INFLOW" if ttype == "CREDIT" else "OUTFLOW",
                    "channel": pm,
                    "category": "CONSOLIDATED_REMITTANCE",
                    "amount": amt,
                    "narration": r.get("narration") or "Inward Remittance Lodgement",
                    "status": r.get("status", "VERIFIED"),
                    "distribution": {
                        "savings": 0.0,
                        "shares": 0.0,
                        "welfare": 0.0,
                        "admin_levy": 0.0,
                        "loan": 0.0,
                        "fines": 0.0,
                        "registration": 0.0,
                    },
                    "breakdown_items": [],
                }
            else:
                grouped_txns[g_key]["amount"] = round(grouped_txns[g_key]["amount"] + amt, 2)

            d = grouped_txns[g_key]["distribution"]
            if cat == "SAVINGS": d["savings"] = round(d["savings"] + amt, 2)
            elif cat == "SHARE_CAPITAL": d["shares"] = round(d["shares"] + amt, 2)
            elif cat == "WELFARE_FUND": d["welfare"] = round(d["welfare"] + amt, 2)
            elif cat == "REGISTRATION_FEE": d["registration"] = round(d["registration"] + amt, 2)
            elif cat == "LOAN_REPAYMENT": d["loan"] = round(d["loan"] + amt, 2)
            elif cat == "DISCIPLINARY_FINE": d["fines"] = round(d["fines"] + amt, 2)
            elif cat == "ADMINISTRATIVE_LEVY": d["admin_levy"] = round(d["admin_levy"] + amt, 2)

            grouped_txns[g_key]["breakdown_items"].append({
                "id": r.get("id"),
                "ref": r.get("transaction_ref"),
                "category": cat,
                "amount": amt,
            })

        items = list(grouped_txns.values())
        sliced = items[offset:offset + limit]
        ls = self.get_member_loans_statement(member_id, year=year)
        sav = float(stmt.get("savings_balance") or 0.0)
        shr = float(stmt.get("share_capital") or 0.0)
        wlf = float(stmt.get("welfare_balance") or 0.0)
        out_l = float((ls.get("summary") or {}).get("total_outstanding_balance") or 0.0)
        return {
            "member": stmt,
            "balances": {
                "savings": sav,
                "shares": shr,
                "share_units": int(stmt.get("share_units") or 0),
                "welfare": wlf,
                "targets": 0.0,
                "active_loan": out_l,
                "admin_dues_arrears": 0.0,
                "net_equity": round(sav + shr + wlf, 2),
            },
            "entries": sliced,
            "total_count": len(items),
            "statement": stmt,
            "transactions": sliced,
            "loans": ls.get("loans", []),
        }

    def get_member_report_years(self, member_id: int) -> List[int]:
        rows = self.fs.query_eq("transactions", "member_id", int(member_id), limit=500)
        years = {int(str(r["created_at"])[:4]) for r in rows if r.get("created_at") and str(r["created_at"])[:4].isdigit()}
        if not years:
            years.add(datetime.now(timezone.utc).year)
        return sorted(years, reverse=True)
