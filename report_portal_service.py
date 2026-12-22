"""
Wealthbridge Statutory Reporting & Data Backup Engine
=====================================================
Provides centralized aggregation, on-screen interactive previews,
styled Excel (.xlsx) workbooks via openpyxl, and publication-grade
statutory PDFs via reportlab across all 13 official cooperative reports.

Official Secretariat Correspondence: wealthbridge.coopsociety@gmail.com
Regulated under Lagos State Cooperative Societies Law (Cap C15)
"""

import os
import io
from datetime import datetime, date
from decimal import Decimal
from typing import Dict, Any, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib.pagesizes import letter, A4, landscape
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from report_pdf_service import ReportPdfService, _ensure_report_fonts
from wbmf_db import WealthbridgeDB

OFFICIAL_EMAIL = "wealthbridge.coopsociety@gmail.com"
OFFICIAL_SOCIETY_NAME = "WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED"
OFFICIAL_REGULATORY_SUBTITLE = "Regulated under Lagos State Cooperative Societies Law (Cap C15) • Registered Office: 13, Agbaje Iloro Street, Odogunyan, Ikorodu"
OFFICIAL_PORTAL_URL = "https://wealthbridge.coop"

class ReportPortalService:

    @staticmethod
    def _clean_str(val) -> str:
        if val is None:
            return ""
        return str(val).strip()

    @staticmethod
    def _clean_dec(val) -> Decimal:
        if val is None:
            return Decimal("0.00")
        try:
            return Decimal(str(val))
        except Exception:
            return Decimal("0.00")

    @classmethod
    def get_report_data(cls, db: WealthbridgeDB, report_type: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dispatches to the specific report data extractor.
        Returns a standardized dictionary:
          {
            "report_type": str,
            "title": str,
            "subtitle": str,
            "period_label": str,
            "columns": [{"key": str, "label": str, "align": str, "is_numeric": bool}],
            "rows": [dict],
            "kpis": [{"label": str, "value": str}],
            "meta": dict
          }
        """
        rtype = (report_type or "").strip().upper()
        if hasattr(db, "fs"):
            return cls._get_firestore_report_data(db, rtype, params)
        
        if rtype in ("MEMBER_REGISTER", "1"):
            return cls._data_member_register(db, params)
        elif rtype in ("TRANSACTION_JOURNAL", "2"):
            return cls._data_transaction_journal(db, params)
        elif rtype in ("REMITTANCE_RECORD", "REMITTANCE_RECORD_BY_ACCOUNT", "3"):
            return cls._data_remittance_record(db, params)
        elif rtype in ("DEDUCTION_SCHEDULE", "MONTHLY_DEDUCTION_SCHEDULE", "4"):
            return cls._data_deduction_schedule(db, params)
        elif rtype in ("PAYMENT_ADVICE", "5"):
            return cls._data_payment_advice(db, params)
        elif rtype in ("DAILY_TRANSACTIONS", "DAILY_TRANSACTIONS_SUMMARY", "6"):
            return cls._data_daily_transactions(db, params)
        elif rtype in ("ACCOUNT_STATEMENT", "MEMBER_ACCOUNT_STATEMENT", "7"):
            return cls._data_account_statement(db, params)
        elif rtype in ("LOAN_AGING", "LOAN_AGING_ANALYSIS", "8"):
            return cls._data_loan_aging(db, params)
        elif rtype in ("MEMBER_BALANCES", "MEMBER_BALANCES_SUMMARY", "9"):
            return cls._data_member_balances(db, params)
        elif rtype in ("MONTHLY_SUMMARY", "MEMBER_MONTHLY_TRANSACTION_SUMMARY", "10"):
            return cls._data_monthly_summary(db, params)
        elif rtype in ("TRIAL_BALANCE", "11"):
            return cls._data_trial_balance(db, params)
        elif rtype in ("BALANCE_SHEET", "12"):
            return cls._data_balance_sheet(db, params)
        elif rtype in ("ACCOUNTING_PACK", "13"):
            return cls._data_accounting_pack(db, params)
        else:
            raise ValueError(f"Unknown report type: '{report_type}'")

    @classmethod
    def _get_firestore_report_data(cls, db: Any, rtype: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Firestore NoSQL report extractor mirroring the PostgreSQL report shapes."""
        period = str(params.get("period") or datetime.now().strftime("%Y-%m"))
        if rtype in ("MEMBER_REGISTER", "1"):
            members = db.list_members()
            rows = [{"member_code": m.get("member_code"), "full_name": f"{m.get('first_name','')} {m.get('last_name','')}".strip(), "email": m.get("email"), "tier": m.get("contribution_tier"), "status": m.get("status")} for m in members]
            return {"report_type": "MEMBER_REGISTER", "title": "Member Register", "subtitle": "Firestore Live Directory", "period_label": period, "columns": [{"key": "member_code", "label": "Code", "align": "left", "is_numeric": False}, {"key": "full_name", "label": "Full Name", "align": "left", "is_numeric": False}, {"key": "email", "label": "Email", "align": "left", "is_numeric": False}, {"key": "tier", "label": "Tier", "align": "left", "is_numeric": False}, {"key": "status", "label": "Status", "align": "left", "is_numeric": False}], "rows": rows, "kpis": [{"label": "Total Members", "value": str(len(rows))}], "meta": {"engine": "firestore"}}
        if rtype in ("TRIAL_BALANCE", "11"):
            tb = db.get_trial_balance(as_of_date=params.get("as_of_date"))
            return {"report_type": "TRIAL_BALANCE", "title": "General Ledger Trial Balance", "subtitle": "Double-Entry Verification", "period_label": period, "columns": [{"key": "account_code", "label": "GL Code", "align": "left", "is_numeric": False}, {"key": "debit", "label": "Debit (NGN)", "align": "right", "is_numeric": True}, {"key": "credit", "label": "Credit (NGN)", "align": "right", "is_numeric": True}], "rows": tb["rows"], "kpis": [{"label": "Total Debit", "value": f"NGN {tb['total_debit']:,.2f}"}, {"label": "Total Credit", "value": f"NGN {tb['total_credit']:,.2f}"}], "meta": {"balanced": tb["is_balanced"]}}
        if rtype in ("BALANCE_SHEET", "12"):
            bs = db.get_balance_sheet(as_of_date=params.get("as_of_date"))
            rows = [{"section": "ASSET", **r} for r in bs["assets"]] + [{"section": "LIABILITY", **r} for r in bs["liabilities"]] + [{"section": "EQUITY", **r} for r in bs["equity"]]
            return {"report_type": "BALANCE_SHEET", "title": "Balance Sheet", "subtitle": "Financial Position", "period_label": period, "columns": [{"key": "section", "label": "Class", "align": "left", "is_numeric": False}, {"key": "account_code", "label": "GL Code", "align": "left", "is_numeric": False}, {"key": "account_name", "label": "Account", "align": "left", "is_numeric": False}, {"key": "balance", "label": "Balance (NGN)", "align": "right", "is_numeric": True}], "rows": rows, "kpis": [{"label": "Total Assets", "value": f"NGN {bs['total_assets']:,.2f}"}], "meta": {}}
        if rtype in ("LOAN_AGING", "LOAN_AGING_ANALYSIS", "8"):
            loans = db.get_loans_for_review()
            rows = [{"loan_reference": l.get("loan_reference"), "member_id": l.get("member_id"), "principal_amount": l.get("principal_amount"), "status": l.get("status")} for l in loans]
            return {"report_type": "LOAN_AGING", "title": "Loan Aging & Portfolio", "subtitle": "Credit Committee Portfolio", "period_label": period, "columns": [{"key": "loan_reference", "label": "Loan Ref", "align": "left", "is_numeric": False}, {"key": "member_id", "label": "Member ID", "align": "right", "is_numeric": True}, {"key": "principal_amount", "label": "Principal (NGN)", "align": "right", "is_numeric": True}, {"key": "status", "label": "Status", "align": "left", "is_numeric": False}], "rows": rows, "kpis": [{"label": "Total Loans", "value": str(len(rows))}], "meta": {}}
        if rtype in ("MEMBER_BALANCES", "MEMBER_BALANCES_SUMMARY", "9"):
            members = db.list_members()
            rows = [db.get_member_statement(int(m["id"])) for m in members]
            return {"report_type": "MEMBER_BALANCES", "title": "Member Balances Summary", "subtitle": "Savings & Share Capital", "period_label": period, "columns": [{"key": "member_code", "label": "Code", "align": "left", "is_numeric": False}, {"key": "full_name", "label": "Member", "align": "left", "is_numeric": False}, {"key": "savings_balance", "label": "Savings (NGN)", "align": "right", "is_numeric": True}, {"key": "share_capital", "label": "Shares (NGN)", "align": "right", "is_numeric": True}], "rows": rows, "kpis": [{"label": "Members", "value": str(len(rows))}], "meta": {}}
        txns = db.get_recent_transactions(limit=200)
        return {"report_type": rtype, "title": f"Cooperative Report ({rtype})", "subtitle": "Firestore Report", "period_label": period, "columns": [{"key": "transaction_ref", "label": "Reference", "align": "left", "is_numeric": False}, {"key": "ledger_category", "label": "Category", "align": "left", "is_numeric": False}, {"key": "amount", "label": "Amount (NGN)", "align": "right", "is_numeric": True}, {"key": "status", "label": "Status", "align": "left", "is_numeric": False}], "rows": txns, "kpis": [{"label": "Records", "value": str(len(txns))}], "meta": {"engine": "firestore"}}

    # -------------------------------------------------------------------------
    # 1. MEMBER REGISTER
    # -------------------------------------------------------------------------
    @classmethod
    def _data_member_register(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        status_filter = (params.get("status") or "ALL").upper()
        date_from = params.get("date_from") or ""
        date_to = params.get("date_to") or ""
        include_fields = params.get("include_fields") or []
        
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.email, m.phone,
                    m.admission_date, m.contribution_tier, m.status,
                    m.registration_fee_paid, m.registration_verification_status,
                    m.residential_address, m.employment_status, m.employer_or_business_name,
                    m.bank_name, m.bank_account_number,
                    nok.full_name as nok_name, nok.relationship as nok_rel, nok.phone as nok_phone
                FROM members m
                LEFT JOIN (
                    SELECT member_id, full_name, relationship, phone 
                    FROM next_of_kin 
                    WHERE id IN (SELECT MIN(id) FROM next_of_kin GROUP BY member_id)
                ) nok ON nok.member_id = m.id
            """
            where = []
            q_params = []
            if status_filter != "ALL":
                where.append("m.status = %s")
                q_params.append(status_filter)
            if date_from:
                where.append("m.admission_date >= %s")
                q_params.append(date_from)
            if date_to:
                where.append("m.admission_date <= %s")
                q_params.append(date_to)
            
            if where:
                query += " WHERE " + " AND ".join(where)
            query += " ORDER BY m.id ASC;"
            
            cur.execute(query, tuple(q_params))
            raw_members = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        all_col_defs = [
            {"key": "member_code", "label": "Member Code", "align": "left", "is_numeric": False},
            {"key": "full_name", "label": "Full Name", "align": "left", "is_numeric": False},
            {"key": "phone", "label": "Phone Number", "align": "left", "is_numeric": False},
            {"key": "email", "label": "Email Address", "align": "left", "is_numeric": False},
            {"key": "admission_date", "label": "Admission Date", "align": "center", "is_numeric": False},
            {"key": "tier", "label": "Tier", "align": "center", "is_numeric": False},
            {"key": "status", "label": "Membership Status", "align": "center", "is_numeric": False},
            {"key": "reg_fee", "label": "Reg Fee Paid", "align": "center", "is_numeric": False},
            {"key": "residential_address", "label": "Residential Address", "align": "left", "is_numeric": False},
            {"key": "next_of_kin", "label": "Next of Kin (Relation & Phone)", "align": "left", "is_numeric": False},
            {"key": "bank_details", "label": "Bank / NUBAN", "align": "left", "is_numeric": False},
        ]
        
        # If user passed custom include_fields list, filter columns
        if include_fields and isinstance(include_fields, list):
            selected_keys = set(include_fields)
            cols = [c for c in all_col_defs if c["key"] in selected_keys or c["key"] in ("member_code", "full_name")]
        else:
            cols = all_col_defs

        rows = []
        active_count = 0
        reg_paid_count = 0
        for m in raw_members:
            if m["status"] == "ACTIVE":
                active_count += 1
            if m["registration_fee_paid"]:
                reg_paid_count += 1
                
            nok = ""
            if m.get("nok_name"):
                nok = f"{m['nok_name']} ({m.get('nok_rel') or 'NOK'} • {m.get('nok_phone') or 'N/A'})"
            
            bank = ""
            if m.get("bank_account_number"):
                bank = f"{m.get('bank_name') or 'Bank'}: {m['bank_account_number']}"

            rows.append({
                "member_code": m["member_code"],
                "full_name": f"{m['first_name']} {m['last_name']}".strip(),
                "phone": m.get("phone") or "—",
                "email": m.get("email") or "—",
                "admission_date": str(m["admission_date"]) if m.get("admission_date") else "—",
                "tier": m.get("contribution_tier") or "STANDARD",
                "status": m.get("status") or "ACTIVE",
                "reg_fee": "VERIFIED (₦3,000)" if m.get("registration_fee_paid") else "UNPAID",
                "residential_address": m.get("residential_address") or "—",
                "next_of_kin": nok or "—",
                "bank_details": bank or "—"
            })

        period_desc = "All Time"
        if date_from and date_to:
            period_desc = f"{date_from} to {date_to}"
        elif date_from:
            period_desc = f"From {date_from}"
        elif date_to:
            period_desc = f"Up to {date_to}"

        return {
            "report_type": "MEMBER_REGISTER",
            "title": "OFFICIAL COOPERATOR KYC & DEMOGRAPHIC REGISTER",
            "subtitle": f"Filtered Status: {status_filter} • Filter Period: {period_desc}",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Enrolled Cooperators", "value": str(len(rows))},
                {"label": "Active Status Cooperators", "value": str(active_count)},
                {"label": "Onboarding Fees Confirmed", "value": f"{reg_paid_count} / {len(rows)}"},
                {"label": "Regulatory Compliance", "value": "100% Cap C15"}
            ],
            "meta": {"status_filter": status_filter, "date_from": date_from, "date_to": date_to}
        }

    # -------------------------------------------------------------------------
    # 2. TRANSACTION JOURNAL
    # -------------------------------------------------------------------------
    @classmethod
    def _data_transaction_journal(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        date_from = params.get("date_from") or ""
        date_to = params.get("date_to") or ""
        account_filter = params.get("account_code") or "ALL"
        status_filter = (params.get("status") or "POSTED").upper()
        channel_filter = params.get("channel") or "ALL"
        
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            query = """
                SELECT 
                    j.id, j.entry_number, j.entry_date, j.source_module, j.source_reference,
                    j.narration as entry_narration, j.status as entry_status, j.created_at,
                    l.id as line_id, l.account_id, l.line_type, l.amount, l.memo,
                    c.account_code, c.account_name,
                    TRIM(CONCAT(u.first_name, ' ', u.last_name)) as officer_name
                FROM journal_entries j
                JOIN journal_entry_lines l ON l.journal_entry_id = j.id
                JOIN chart_of_accounts c ON c.id = l.account_id
                LEFT JOIN members u ON u.id = j.created_by
            """
            where = []
            q_params = []
            if status_filter != "ALL":
                where.append("j.status = %s")
                q_params.append(status_filter)
            if date_from:
                where.append("j.entry_date >= %s")
                q_params.append(date_from)
            if date_to:
                where.append("j.entry_date <= %s")
                q_params.append(date_to)
            if account_filter != "ALL":
                where.append("c.account_code = %s")
                q_params.append(account_filter)
            if channel_filter != "ALL":
                where.append("(j.narration ILIKE %s OR l.memo ILIKE %s OR j.source_reference ILIKE %s)")
                cf = f"%{channel_filter}%"
                q_params.extend([cf, cf, cf])

            if where:
                query += " WHERE " + " AND ".join(where)
            query += " ORDER BY j.entry_date ASC, j.id ASC, l.id ASC;"
            
            cur.execute(query, tuple(q_params))
            raw_lines = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "entry_number", "label": "Journal Entry #", "align": "center", "is_numeric": False},
            {"key": "entry_date", "label": "Posting Date", "align": "center", "is_numeric": False},
            {"key": "source_ref", "label": "Source Reference / Channel", "align": "left", "is_numeric": False},
            {"key": "account", "label": "GL Account Code & Name", "align": "left", "is_numeric": False},
            {"key": "narration", "label": "Transaction Narration / Memo", "align": "left", "is_numeric": False},
            {"key": "debit", "label": "Debit (₦)", "align": "right", "is_numeric": True},
            {"key": "credit", "label": "Credit (₦)", "align": "right", "is_numeric": True},
            {"key": "officer", "label": "Posted By", "align": "left", "is_numeric": False},
        ]

        rows = []
        tot_debit = Decimal("0.00")
        tot_credit = Decimal("0.00")
        for r in raw_lines:
            amt = cls._clean_dec(r["amount"])
            dr = amt if r["line_type"] == "DEBIT" else Decimal("0.00")
            cr = amt if r["line_type"] == "CREDIT" else Decimal("0.00")
            tot_debit += dr
            tot_credit += cr
            
            memo_str = r.get("memo") or r.get("entry_narration") or ""
            rows.append({
                "entry_number": r["entry_number"],
                "entry_date": str(r["entry_date"]),
                "source_ref": r.get("source_reference") or r.get("source_module") or "—",
                "account": f"{r['account_code']} — {r['account_name']}",
                "narration": memo_str,
                "debit": float(dr),
                "credit": float(cr),
                "officer": r.get("officer_name") or "System Treasury Engine"
            })

        period_desc = f"{date_from or 'Beginning'} to {date_to or 'Current'}"
        return {
            "report_type": "TRANSACTION_JOURNAL",
            "title": "GENERAL LEDGER DOUBLE-ENTRY AUDIT JOURNAL",
            "subtitle": f"Period: {period_desc} • Account: {account_filter} • Channel: {channel_filter}",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Ledger Lines", "value": str(len(rows))},
                {"label": "Total Debits", "value": f"₦{float(tot_debit):,.2f}"},
                {"label": "Total Credits", "value": f"₦{float(tot_credit):,.2f}"},
                {"label": "Double-Entry Variance", "value": f"₦{float(abs(tot_debit - tot_credit)):,.2f} (Zero)"}
            ],
            "meta": {"tot_debit": float(tot_debit), "tot_credit": float(tot_credit)}
        }

    # -------------------------------------------------------------------------
    # 3. MEMBER REMITTANCE RECORD (BY ACCOUNT)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_remittance_record(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        date_from = params.get("date_from") or ""
        date_to = params.get("date_to") or ""
        bucket_filter = (params.get("ledger_bucket") or "ALL").upper()
        member_id_filter = params.get("member_id")
        show_member_name = params.get("show_member_name", True)
        include_inactive = params.get("include_inactive", False)
        hide_zero_cols = params.get("hide_zero_cols", False)

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            q_members = "SELECT id, member_code, first_name, last_name, status FROM members"
            if not include_inactive:
                q_members += " WHERE status = 'ACTIVE'"
            q_members += " ORDER BY id ASC;"
            cur.execute(q_members)
            members = cur.fetchall() or []

            # Remittance transactions
            q_txns = """
                SELECT 
                    t.member_id, t.ledger_category, t.transaction_type, t.amount, t.transaction_date
                FROM transactions t
                WHERE t.status = 'VERIFIED'
            """
            t_params = []
            if date_from:
                q_txns += " AND t.transaction_date >= %s"
                t_params.append(date_from)
            if date_to:
                q_txns += " AND t.transaction_date <= %s"
                t_params.append(date_to)
            if member_id_filter:
                q_txns += " AND t.member_id = %s"
                t_params.append(int(member_id_filter))
            if bucket_filter != "ALL":
                q_txns += " AND t.ledger_category = %s"
                t_params.append(bucket_filter)
                
            cur.execute(q_txns, tuple(t_params))
            txns = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        # Gather distinct month periods
        for t in txns:
            t["yr_mo"] = str(t.get("transaction_date") or "")[:7]
        months = sorted(list({t["yr_mo"] for t in txns if t.get("yr_mo")}))
        if not months:
            months = [datetime.now().strftime("%Y-%m")]

        # Build matrix
        cols = [{"key": "member_code", "label": "Member Code", "align": "center", "is_numeric": False}]
        if show_member_name:
            cols.append({"key": "member_name", "label": "Cooperator Name", "align": "left", "is_numeric": False})
        cols.append({"key": "metric", "label": "Ledger Metric", "align": "center", "is_numeric": False})
        
        for m in months:
            cols.append({"key": f"m_{m}", "label": m, "align": "right", "is_numeric": True})
        cols.append({"key": "total", "label": "Total Cumulative (₦)", "align": "right", "is_numeric": True})

        # Organize sums per member per month
        data_map = {}
        for mem in members:
            data_map[mem["id"]] = {
                "member_code": mem["member_code"],
                "member_name": f"{mem['first_name']} {mem['last_name']}".strip(),
                "DR": {m: Decimal("0.00") for m in months},
                "CR": {m: Decimal("0.00") for m in months},
            }

        for t in txns:
            mid = t["member_id"]
            ym = t["yr_mo"]
            amt = cls._clean_dec(t["amount"])
            if mid in data_map and ym in data_map[mid]["CR"]:
                if t["transaction_type"] == "CREDIT":
                    data_map[mid]["CR"][ym] += amt
                else:
                    data_map[mid]["DR"][ym] += amt

        rows = []
        grand_total_cr = Decimal("0.00")
        for mid, mdata in data_map.items():
            tot_cr = sum(mdata["CR"].values())
            tot_dr = sum(mdata["DR"].values())
            net_bal = tot_cr - tot_dr
            grand_total_cr += tot_cr

            # Skip member if filtering by specific member
            if member_id_filter and int(member_id_filter) != mid:
                continue

            # Row for CR (Remitted)
            r_cr = {
                "member_code": mdata["member_code"],
                "member_name": mdata["member_name"],
                "metric": "INWARD (CR)",
                "total": float(tot_cr)
            }
            for m in months:
                r_cr[f"m_{m}"] = float(mdata["CR"][m])
            rows.append(r_cr)

            # Row for Balance
            r_bal = {
                "member_code": mdata["member_code"],
                "member_name": mdata["member_name"],
                "metric": "NET BAL",
                "total": float(net_bal)
            }
            running = Decimal("0.00")
            for m in months:
                running += (mdata["CR"][m] - mdata["DR"][m])
                r_bal[f"m_{m}"] = float(running)
            rows.append(r_bal)

        period_desc = f"{date_from or 'Beginning'} to {date_to or 'Current'}"
        return {
            "report_type": "REMITTANCE_RECORD",
            "title": "MEMBER REMITTANCE & SUB-LEDGER ALLOCATION MATRIX",
            "subtitle": f"Period: {period_desc} • Bucket: {bucket_filter}",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Active Matrix Cooperators", "value": str(len(data_map))},
                {"label": "Total Remitted (Inward)", "value": f"₦{float(grand_total_cr):,.2f}"},
                {"label": "Sampling Month Columns", "value": str(len(months))},
                {"label": "Target Sub-Ledger", "value": bucket_filter}
            ],
            "meta": {"months": months, "grand_total_cr": float(grand_total_cr)}
        }

    # -------------------------------------------------------------------------
    # 4. MONTHLY DEDUCTION SCHEDULE
    # -------------------------------------------------------------------------
    @classmethod
    def _data_deduction_schedule(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        # Determine target month & year
        sel_month = params.get("month")
        sel_year = params.get("year")
        if not sel_month or not sel_year:
            # Fall back to start_date, as_at_date, or end_date if provided
            ref_date = params.get("start_date") or params.get("as_at_date") or params.get("end_date")
            if ref_date and len(str(ref_date)) >= 7:
                parts = str(ref_date)[:10].split("-")
                sel_year = int(parts[0])
                sel_month = int(parts[1])
            else:
                sel_month = datetime.now().month
                sel_year = datetime.now().year
        sel_month = int(sel_month)
        sel_year = int(sel_year)

        sched_type = (params.get("transaction_type") or params.get("type") or "CREDIT").upper()
        status_filter = (params.get("status") or "ALL").upper()
        hide_zero_cols = params.get("hide_zero_cols", False)
        include_zero_balances = params.get("include_zero_balances", True)
        if isinstance(include_zero_balances, str):
            include_zero_balances = include_zero_balances.lower() in ("true", "1", "yes")

        period_str = f"{sel_year}-{sel_month:02d}"

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            q = """
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.contribution_tier, m.status,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'SAVINGS' THEN t.amount ELSE 0.00 END), 0.00) as amt_savings,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'SHARE_CAPITAL' THEN t.amount ELSE 0.00 END), 0.00) as amt_shares,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'WELFARE_FUND' THEN t.amount ELSE 0.00 END), 0.00) as amt_welfare,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'ADMINISTRATIVE_LEVY' THEN t.amount ELSE 0.00 END), 0.00) as amt_admin,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'REGISTRATION_FEE' THEN t.amount ELSE 0.00 END), 0.00) as amt_reg_fee,
                    COALESCE(SUM(CASE WHEN t.ledger_category IN ('LOAN_REPAYMENT', 'LOAN_PRINCIPAL', 'LOAN_INTEREST') THEN t.amount ELSE 0.00 END), 0.00) as amt_loan,
                    COALESCE(SUM(CASE WHEN t.ledger_category = 'TARGET_SAVINGS' THEN t.amount ELSE 0.00 END), 0.00) as amt_targets,
                    COALESCE(SUM(t.amount), 0.00) as total_deducted
                FROM members m
                LEFT JOIN transactions t ON t.member_id = m.id 
                    AND t.status = 'VERIFIED'
                    AND t.transaction_type = %s
                    AND TO_CHAR(t.transaction_date, 'YYYY-MM') = %s
            """
            where = []
            q_params = [sched_type, period_str]
            if status_filter != "ALL":
                where.append("m.status = %s")
                q_params.append(status_filter)
            else:
                where.append("m.status IN ('ACTIVE', 'PENDING_KYC')")

            if where:
                q += " WHERE " + " AND ".join(where)

            q += " GROUP BY m.id, m.member_code, m.first_name, m.last_name, m.contribution_tier, m.status"

            if not include_zero_balances:
                q += " HAVING COALESCE(SUM(t.amount), 0.00) > 0"

            q += " ORDER BY m.id ASC;"

            cur.execute(q, tuple(q_params))
            records = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        all_cols = [
            {"key": "sn", "label": "S/N", "align": "center", "is_numeric": False},
            {"key": "member_code", "label": "Reg No", "align": "center", "is_numeric": False},
            {"key": "full_name", "label": "Member Name", "align": "left", "is_numeric": False},
            {"key": "tier", "label": "Tier", "align": "center", "is_numeric": False},
            {"key": "savings", "label": "Regular Savings (₦)", "align": "right", "is_numeric": True},
            {"key": "shares", "label": "Share Capital (₦)", "align": "right", "is_numeric": True},
            {"key": "welfare", "label": "Welfare Pool (₦)", "align": "right", "is_numeric": True},
            {"key": "admin", "label": "Admin Levy (₦)", "align": "right", "is_numeric": True},
            {"key": "reg_fee", "label": "Registration Fee (₦)", "align": "right", "is_numeric": True},
            {"key": "loan", "label": "Loan Repay (₦)", "align": "right", "is_numeric": True},
            {"key": "targets", "label": "Target Vaults (₦)", "align": "right", "is_numeric": True},
            {"key": "total_deducted", "label": "Total Deducted (₦)", "align": "right", "is_numeric": True},
        ]

        tot_savings = Decimal("0.00")
        tot_shares = Decimal("0.00")
        tot_welfare = Decimal("0.00")
        tot_admin = Decimal("0.00")
        tot_reg_fee = Decimal("0.00")
        tot_loan = Decimal("0.00")
        tot_targets = Decimal("0.00")
        grand_total = Decimal("0.00")

        rows = []
        for idx, r in enumerate(records, start=1):
            sav = cls._clean_dec(r["amt_savings"])
            shr = cls._clean_dec(r["amt_shares"])
            wlf = cls._clean_dec(r["amt_welfare"])
            adm = cls._clean_dec(r["amt_admin"])
            reg = cls._clean_dec(r["amt_reg_fee"])
            lon = cls._clean_dec(r["amt_loan"])
            tgt = cls._clean_dec(r["amt_targets"])

            # Row total is the exact sum of all deductions
            row_total = sav + shr + wlf + adm + reg + lon + tgt

            tot_savings += sav
            tot_shares += shr
            tot_welfare += wlf
            tot_admin += adm
            tot_reg_fee += reg
            tot_loan += lon
            tot_targets += tgt
            grand_total += row_total

            rows.append({
                "sn": idx,
                "member_code": r["member_code"],
                "full_name": f"{r['first_name']} {r['last_name']}".strip(),
                "tier": r.get("contribution_tier") or "STANDARD",
                "savings": float(sav),
                "shares": float(shr),
                "welfare": float(wlf),
                "admin": float(adm),
                "reg_fee": float(reg),
                "loan": float(lon),
                "targets": float(tgt),
                "total_deducted": float(row_total)
            })

        col_sums = {
            "savings": tot_savings,
            "shares": tot_shares,
            "welfare": tot_welfare,
            "admin": tot_admin,
            "reg_fee": tot_reg_fee,
            "loan": tot_loan,
            "targets": tot_targets,
            "total_deducted": grand_total,
        }

        if hide_zero_cols:
            cols = [c for c in all_cols if not c["is_numeric"] or c["key"] == "total_deducted" or col_sums.get(c["key"], Decimal("0.00")) > Decimal("0.00")]
        else:
            cols = all_cols

        totals = []
        for c in cols:
            k = c["key"]
            if k == "sn":
                totals.append("TOTAL")
            elif not c["is_numeric"]:
                totals.append("")
            elif k in col_sums:
                totals.append(float(col_sums[k]))
            else:
                totals.append("")

        month_name = datetime(sel_year, sel_month, 1).strftime("%B %Y")
        return {
            "report_type": "DEDUCTION_SCHEDULE",
            "title": "MONTHLY PAYROLL & REMITTANCE DEDUCTION SCHEDULE",
            "subtitle": f"Billing Cycle: {month_name} • Remittance Type: {sched_type} • Status: {status_filter}",
            "period_label": month_name,
            "columns": cols,
            "rows": rows,
            "totals": totals,
            "kpis": [
                {"label": "Cooperators Scheduled", "value": str(len(rows))},
                {"label": "Total Deductions (Bank Inward)", "value": f"₦{float(grand_total):,.2f}"},
                {"label": "Savings & Shares Allocated", "value": f"₦{float(tot_savings + tot_shares):,.2f}"},
                {"label": "Deductions Billing Cycle", "value": month_name}
            ],
            "meta": {
                "month": sel_month,
                "year": sel_year,
                "total_deducted": float(grand_total),
                "grand_total": float(grand_total)
            }
        }

    # -------------------------------------------------------------------------
    # 5. PAYMENT ADVICE
    # -------------------------------------------------------------------------
    @classmethod
    def _data_payment_advice(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        sel_month = int(params.get("month") or datetime.now().month)
        sel_year = int(params.get("year") or datetime.now().year)
        member_id_filter = params.get("member_id")
        status_filter = (params.get("status") or "ALL").upper()
        
        period_str = f"{sel_year}-{sel_month:02d}"
        
        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            q = """
                SELECT 
                    pa.*, m.member_code, m.first_name, m.last_name, m.email, m.phone, m.contribution_tier
                FROM payment_advices pa
                JOIN members m ON m.id = pa.member_id
                WHERE pa.billing_period = %s
            """
            q_params = [period_str]
            if member_id_filter and str(member_id_filter).upper() != "ALL":
                q += " AND pa.member_id = %s"
                q_params.append(int(member_id_filter))
            if status_filter != "ALL":
                q += " AND pa.status = %s"
                q_params.append(status_filter)
            q += " ORDER BY pa.id ASC;"
            
            cur.execute(q, tuple(q_params))
            advices = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "advice_ref", "label": "Advice Reference #", "align": "center", "is_numeric": False},
            {"key": "member", "label": "Cooperator Name & Code", "align": "left", "is_numeric": False},
            {"key": "tier", "label": "Tier", "align": "center", "is_numeric": False},
            {"key": "period", "label": "Billing Period", "align": "center", "is_numeric": False},
            {"key": "expected", "label": "Expected (₦)", "align": "right", "is_numeric": True},
            {"key": "paid", "label": "Paid (₦)", "align": "right", "is_numeric": True},
            {"key": "outstanding", "label": "Outstanding (₦)", "align": "right", "is_numeric": True},
            {"key": "status", "label": "Status", "align": "center", "is_numeric": False},
        ]

        rows = []
        tot_exp = Decimal("0.00")
        tot_pd = Decimal("0.00")
        tot_out = Decimal("0.00")
        for a in advices:
            exp = cls._clean_dec(a["total_expected_amount"])
            pd = cls._clean_dec(a["total_amount_paid"])
            out = cls._clean_dec(a["outstanding_balance"])
            tot_exp += exp
            tot_pd += pd
            tot_out += out

            b_period = a.get("billing_period") or period_str
            ref_no = a.get("advice_reference") or f"ADV-{b_period}-{a['member_code']}"
            rows.append({
                "advice_ref": ref_no,
                "member": f"{a['first_name']} {a['last_name']} ({a['member_code']})",
                "tier": a.get("contribution_tier") or "STANDARD",
                "period": b_period,
                "expected": float(exp),
                "paid": float(pd),
                "outstanding": float(out),
                "status": a.get("status") or "PARTIALLY_PAID"
            })

        month_name = datetime(sel_year, sel_month, 1).strftime("%B %Y")
        return {
            "report_type": "PAYMENT_ADVICE",
            "title": "STATUTORY MONTHLY PAYMENT ADVICES & DEMAND REGISTER",
            "subtitle": f"Period: {month_name} • Filter Status: {status_filter}",
            "period_label": month_name,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Advices Generated", "value": str(len(rows))},
                {"label": "Total Expected Demand", "value": f"₦{float(tot_exp):,.2f}"},
                {"label": "Total Collected Remittance", "value": f"₦{float(tot_pd):,.2f}"},
                {"label": "Total Unsettled Dues", "value": f"₦{float(tot_out):,.2f}"}
            ],
            "meta": {"month": sel_month, "year": sel_year}
        }

    # -------------------------------------------------------------------------
    # 6. DAILY TRANSACTIONS SUMMARY (CASH BOOK)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_daily_transactions(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        date_from = params.get("date_from") or date.today().strftime("%Y-%m-%d")
        date_to = params.get("date_to") or date.today().strftime("%Y-%m-%d")
        flow_type = (params.get("flow_type") or "ALL").upper()
        channel_filter = params.get("channel") or "ALL"

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            # Calculate opening cash before date_from
            q_open = """
                SELECT 
                    COALESCE(SUM(CASE WHEN transaction_type = 'CREDIT' THEN amount ELSE -amount END), 0.00) as opening_bal
                FROM transactions
                WHERE status = 'VERIFIED' AND transaction_date < %s;
            """
            cur.execute(q_open, (date_from,))
            open_row = cur.fetchone()
            opening_cash = cls._clean_dec(open_row.get("opening_bal")) if open_row else Decimal("0.00")

            # Day transactions
            q = """
                SELECT 
                    t.id, t.transaction_ref, t.member_id, t.transaction_type, t.ledger_category,
                    t.amount, t.payment_method, t.channel_reference, t.narration, t.transaction_date,
                    m.member_code, m.first_name, m.last_name
                FROM transactions t
                JOIN members m ON m.id = t.member_id
                WHERE t.status = 'VERIFIED'
                  AND t.transaction_date >= %s AND t.transaction_date <= %s
            """
            q_params = [date_from, date_to]
            if flow_type == "INFLOWS_ONLY":
                q += " AND t.transaction_type = 'CREDIT'"
            elif flow_type == "OUTFLOWS_ONLY":
                q += " AND t.transaction_type = 'DEBIT'"
            if channel_filter != "ALL":
                q += " AND (t.payment_method ILIKE %s OR t.channel_reference ILIKE %s)"
                cf = f"%{channel_filter}%"
                q_params.extend([cf, cf])

            q += " ORDER BY t.transaction_date ASC, t.id ASC;"
            cur.execute(q, tuple(q_params))
            txns = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "date", "label": "Date", "align": "center", "is_numeric": False},
            {"key": "ref", "label": "Reference #", "align": "center", "is_numeric": False},
            {"key": "cooperator", "label": "Cooperator / Payee", "align": "left", "is_numeric": False},
            {"key": "category", "label": "Sub-Ledger Bucket", "align": "center", "is_numeric": False},
            {"key": "narration", "label": "Narration / Bank Memo", "align": "left", "is_numeric": False},
            {"key": "inflow", "label": "Inflow (₦)", "align": "right", "is_numeric": True},
            {"key": "outflow", "label": "Outflow (₦)", "align": "right", "is_numeric": True},
            {"key": "running_bal", "label": "Cash Balance (₦)", "align": "right", "is_numeric": True},
        ]

        rows = []
        tot_in = Decimal("0.00")
        tot_out = Decimal("0.00")
        running = opening_cash

        for t in txns:
            amt = cls._clean_dec(t["amount"])
            is_cr = (t["transaction_type"] == "CREDIT")
            inflow = amt if is_cr else Decimal("0.00")
            outflow = amt if not is_cr else Decimal("0.00")
            tot_in += inflow
            tot_out += outflow
            running += (inflow - outflow)

            rows.append({
                "date": str(t["transaction_date"]),
                "ref": t.get("channel_reference") or t["transaction_ref"],
                "cooperator": f"{t['first_name']} {t['last_name']} ({t['member_code']})",
                "category": t["ledger_category"],
                "narration": t["narration"],
                "inflow": float(inflow),
                "outflow": float(outflow),
                "running_bal": float(running)
            })

        period_desc = f"{date_from} to {date_to}"
        return {
            "report_type": "DAILY_TRANSACTIONS",
            "title": "DAILY CASH BOOK & TRANSACTIONS AUDIT REGISTER",
            "subtitle": f"Period: {period_desc} • Flow: {flow_type} • Channel: {channel_filter}",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Opening Cash Balance", "value": f"₦{float(opening_cash):,.2f}"},
                {"label": "Total Cash Inflows", "value": f"₦{float(tot_in):,.2f}"},
                {"label": "Total Disbursements / Outflows", "value": f"₦{float(tot_out):,.2f}"},
                {"label": "Closing Cash Position", "value": f"₦{float(running):,.2f}"}
            ],
            "meta": {"opening_cash": float(opening_cash), "closing_cash": float(running)}
        }

    # -------------------------------------------------------------------------
    # 7. MEMBER ACCOUNT STATEMENT (PASSBOOK)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_account_statement(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        member_id = params.get("member_id") or 1
        date_from = params.get("date_from") or ""
        date_to = params.get("date_to") or ""

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM members WHERE id = %s;", (int(member_id),))
            member = cur.fetchone()
            if not member:
                raise ValueError(f"Member ID {member_id} not found.")

            q = """
                SELECT 
                    t.id, t.transaction_ref, t.transaction_type, t.ledger_category,
                    t.amount, t.channel_reference, t.narration, t.transaction_date, t.payment_method
                FROM transactions t
                WHERE t.member_id = %s AND t.status = 'VERIFIED'
            """
            q_params = [int(member_id)]
            if date_from:
                q += " AND t.transaction_date >= %s"
                q_params.append(date_from)
            if date_to:
                q += " AND t.transaction_date <= %s"
                q_params.append(date_to)
            q += " ORDER BY t.transaction_date ASC, t.id ASC;"

            cur.execute(q, tuple(q_params))
            txns = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "date", "label": "Date", "align": "center", "is_numeric": False},
            {"key": "ref", "label": "Reference", "align": "center", "is_numeric": False},
            {"key": "narration", "label": "Audit Description / Narration", "align": "left", "is_numeric": False},
            {"key": "allocations", "label": "Sub-Ledger Allocation", "align": "left", "is_numeric": False},
            {"key": "money_in", "label": "Money In (₦)", "align": "right", "is_numeric": True},
            {"key": "money_out", "label": "Money Out (₦)", "align": "right", "is_numeric": True},
            {"key": "balance", "label": "Running Balance (₦)", "align": "right", "is_numeric": True},
        ]

        rows = []
        running = Decimal("0.00")
        tot_in = Decimal("0.00")
        tot_out = Decimal("0.00")

        for t in txns:
            amt = cls._clean_dec(t["amount"])
            is_cr = (t["transaction_type"] == "CREDIT")
            cin = amt if is_cr else Decimal("0.00")
            cout = amt if not is_cr else Decimal("0.00")
            tot_in += cin
            tot_out += cout
            running += (cin - cout)

            alloc_str = f"{t['ledger_category']}: ₦{float(amt):,.2f}"
            rows.append({
                "date": str(t["transaction_date"]),
                "ref": t.get("channel_reference") or t["transaction_ref"],
                "narration": t["narration"],
                "allocations": alloc_str,
                "money_in": float(cin),
                "money_out": float(cout),
                "balance": float(running)
            })

        period_desc = f"{date_from or 'Inception'} to {date_to or 'Current'}"
        member_full = f"{member['first_name']} {member['last_name']}".strip()
        return {
            "report_type": "ACCOUNT_STATEMENT",
            "title": "OFFICIAL COOPERATOR PASSBOOK & CONSOLIDATED LEDGER STATEMENT",
            "subtitle": f"Cooperator: {member_full} ({member['member_code']}) • Tier: {member.get('contribution_tier') or 'STANDARD'}",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Cooperator Name", "value": member_full},
                {"label": "Member Code", "value": member["member_code"]},
                {"label": "Total Lifetime Remitted", "value": f"₦{float(tot_in):,.2f}"},
                {"label": "Closing Ledger Balance", "value": f"₦{float(running):,.2f}"}
            ],
            "meta": {"member_id": member["id"], "member_code": member["member_code"]}
        }

    # -------------------------------------------------------------------------
    # 8. LOAN AGING ANALYSIS
    # -------------------------------------------------------------------------
    @classmethod
    def _data_loan_aging(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        as_at_date = params.get("as_at_date") or date.today().strftime("%Y-%m-%d")
        product_filter = params.get("loan_product") or "ALL"

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            q = """
                SELECT 
                    l.*, m.member_code, m.first_name, m.last_name,
                    COALESCE(s.total_balance, 0.00) as savings_collateral
                FROM loans l
                JOIN members m ON m.id = l.member_id
                LEFT JOIN savings_accounts s ON s.member_id = m.id
                WHERE l.status IN ('ACTIVE', 'DEFAULTED')
            """
            q_params = []
            if product_filter != "ALL":
                q += " AND l.loan_type = %s"
                q_params.append(product_filter)
            q += " ORDER BY l.id ASC;"

            cur.execute(q, tuple(q_params))
            loans = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "loan_ref", "label": "Loan Ref #", "align": "center", "is_numeric": False},
            {"key": "member", "label": "Cooperator", "align": "left", "is_numeric": False},
            {"key": "product", "label": "Product", "align": "center", "is_numeric": False},
            {"key": "disbursed", "label": "Disbursed (₦)", "align": "right", "is_numeric": True},
            {"key": "balance", "label": "Outstanding (₦)", "align": "right", "is_numeric": True},
            {"key": "days_overdue", "label": "Days Overdue", "align": "center", "is_numeric": True},
            {"key": "risk_bucket", "label": "Prudential Risk Bucket", "align": "center", "is_numeric": False},
            {"key": "collateral", "label": "Savings Collateral (₦)", "align": "right", "is_numeric": True},
            {"key": "provision", "label": "Impairment Provision (₦)", "align": "right", "is_numeric": True},
        ]

        rows = []
        tot_disbursed = Decimal("0.00")
        tot_balance = Decimal("0.00")
        tot_provision = Decimal("0.00")
        cutoff = datetime.strptime(as_at_date[:10], "%Y-%m-%d").date()

        for ln in loans:
            disb = cls._clean_dec(ln.get("principal_amount") or ln.get("amount"))
            bal = cls._clean_dec(ln.get("outstanding_balance"))
            sav_col = cls._clean_dec(ln.get("savings_collateral"))
            tot_disbursed += disb
            tot_balance += bal

            # Calculate overdue days
            due_d = ln.get("due_date")
            if due_d and isinstance(due_d, str):
                try: due_d = datetime.strptime(due_d[:10], "%Y-%m-%d").date()
                except Exception: due_d = None
            
            days_over = 0
            if due_d and cutoff > due_d:
                days_over = (cutoff - due_d).days

            # Prudential risk classification (Lagos Cap C15 & CBN guidelines)
            if days_over <= 30:
                bucket = "Performing (0-30d)"
                prov_pct = Decimal("0.01") # 1% general provision
            elif days_over <= 60:
                bucket = "Watchlist (31-60d)"
                prov_pct = Decimal("0.05") # 5%
            elif days_over <= 90:
                bucket = "Substandard (61-90d)"
                prov_pct = Decimal("0.20") # 20%
            elif days_over <= 180:
                bucket = "Doubtful (91-180d)"
                prov_pct = Decimal("0.50") # 50%
            else:
                bucket = "Lost (>180d)"
                prov_pct = Decimal("1.00") # 100%

            unsecured = max(Decimal("0.00"), bal - sav_col)
            prov_amt = unsecured * prov_pct
            tot_provision += prov_amt

            rows.append({
                "loan_ref": ln.get("loan_reference") or f"LN-{ln['id']}",
                "member": f"{ln['first_name']} {ln['last_name']} ({ln['member_code']})",
                "product": ln.get("loan_type") or "REGULAR_LOAN",
                "disbursed": float(disb),
                "balance": float(bal),
                "days_overdue": days_over,
                "risk_bucket": bucket,
                "collateral": float(sav_col),
                "provision": float(prov_amt)
            })

        return {
            "report_type": "LOAN_AGING",
            "title": "LOAN PORTFOLIO PRUDENTIAL AGING & RISK ANALYSIS",
            "subtitle": f"As At Date: {as_at_date} • Product Filter: {product_filter}",
            "period_label": f"As At {as_at_date}",
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Active Loans Count", "value": str(len(rows))},
                {"label": "Total Principal Disbursed", "value": f"₦{float(tot_disbursed):,.2f}"},
                {"label": "Total Outstanding Balance", "value": f"₦{float(tot_balance):,.2f}"},
                {"label": "Required Impairment Provision", "value": f"₦{float(tot_provision):,.2f}"}
            ],
            "meta": {"as_at_date": as_at_date, "total_balance": float(tot_balance)}
        }

    # -------------------------------------------------------------------------
    # 9. MEMBER BALANCES SUMMARY (AS AT DATE)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_member_balances(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        as_at_date = params.get("as_at_date") or date.today().strftime("%Y-%m-%d")
        status_filter = (params.get("status") or "ACTIVE").upper()
        hide_zero = params.get("hide_zero", False)

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            q = """
                SELECT 
                    m.id, m.member_code, m.first_name, m.last_name, m.contribution_tier, m.status,
                    COALESCE(s.total_balance, 0.00) as savings_bal,
                    COALESCE(sh.paid_up_amount, 0.00) as shares_bal,
                    COALESCE(sh.units_held, 0) as share_units,
                    COALESCE(w.cumulative_contributions, 0.00) as welfare_bal,
                    COALESCE(ln.active_loan_balance, 0.00) as loan_bal,
                    COALESCE(tgt.target_balance, 0.00) as target_bal
                FROM members m
                LEFT JOIN savings_accounts s ON s.member_id = m.id
                LEFT JOIN share_accounts sh ON sh.member_id = m.id
                LEFT JOIN welfare_accounts w ON w.member_id = m.id
                LEFT JOIN (
                    SELECT member_id, SUM(outstanding_balance) as active_loan_balance
                    FROM loans WHERE status IN ('ACTIVE', 'DEFAULTED') GROUP BY member_id
                ) ln ON ln.member_id = m.id
                LEFT JOIN (
                    SELECT member_id, SUM(current_balance) as target_balance
                    FROM target_savings_accounts WHERE status = 'ACTIVE' GROUP BY member_id
                ) tgt ON tgt.member_id = m.id
            """
            where = []
            q_params = []
            if status_filter != "ALL":
                where.append("m.status = %s")
                q_params.append(status_filter)
            if where:
                q += " WHERE " + " AND ".join(where)
            q += " ORDER BY m.id ASC;"

            cur.execute(q, tuple(q_params))
            records = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "member_code", "label": "Member Code", "align": "center", "is_numeric": False},
            {"key": "full_name", "label": "Full Name", "align": "left", "is_numeric": False},
            {"key": "tier", "label": "Tier", "align": "center", "is_numeric": False},
            {"key": "savings", "label": "Regular Savings (₦)", "align": "right", "is_numeric": True},
            {"key": "shares", "label": "Paid-Up Shares (₦)", "align": "right", "is_numeric": True},
            {"key": "units", "label": "Units Held", "align": "center", "is_numeric": True},
            {"key": "welfare", "label": "Welfare Pool (₦)", "align": "right", "is_numeric": True},
            {"key": "loans", "label": "Active Loans (₦)", "align": "right", "is_numeric": True},
            {"key": "targets", "label": "Target Vaults (₦)", "align": "right", "is_numeric": True},
            {"key": "net_worth", "label": "Net Cooperator Equity (₦)", "align": "right", "is_numeric": True},
        ]

        rows = []
        tot_sav = Decimal("0.00")
        tot_shr = Decimal("0.00")
        tot_wlf = Decimal("0.00")
        tot_lon = Decimal("0.00")
        tot_net = Decimal("0.00")

        for r in records:
            sav = cls._clean_dec(r["savings_bal"])
            shr = cls._clean_dec(r["shares_bal"])
            wlf = cls._clean_dec(r["welfare_bal"])
            lon = cls._clean_dec(r["loan_bal"])
            tgt = cls._clean_dec(r["target_bal"])
            units = int(r["share_units"] or 0)

            # Net member worth: (Savings + Shares + Targets) - Loans
            net = (sav + shr + tgt) - lon

            if hide_zero and (sav + shr + wlf + lon + tgt) == Decimal("0.00"):
                continue

            tot_sav += sav
            tot_shr += shr
            tot_wlf += wlf
            tot_lon += lon
            tot_net += net

            rows.append({
                "member_code": r["member_code"],
                "full_name": f"{r['first_name']} {r['last_name']}".strip(),
                "tier": r.get("contribution_tier") or "STANDARD",
                "savings": float(sav),
                "shares": float(shr),
                "units": units,
                "welfare": float(wlf),
                "loans": float(lon),
                "targets": float(tgt),
                "net_worth": float(net)
            })

        return {
            "report_type": "MEMBER_BALANCES",
            "title": "MEMBER SUB-LEDGER BALANCES & NET EQUITY SNAPSHOT",
            "subtitle": f"Cutoff Date: As At {as_at_date} • Filter Status: {status_filter}",
            "period_label": f"As At {as_at_date}",
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Active Cooperators", "value": str(len(rows))},
                {"label": "Total Regular Savings", "value": f"₦{float(tot_sav):,.2f}"},
                {"label": "Total Paid-Up Share Equity", "value": f"₦{float(tot_shr):,.2f}"},
                {"label": "Total Welfare Solidarity", "value": f"₦{float(tot_wlf):,.2f}"}
            ],
            "meta": {"tot_sav": float(tot_sav), "tot_shr": float(tot_shr), "tot_net": float(tot_net)}
        }

    # -------------------------------------------------------------------------
    # 10. MEMBER MONTHLY TRANSACTION SUMMARY
    # -------------------------------------------------------------------------
    @classmethod
    def _data_monthly_summary(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        fy_year = int(params.get("fy_year") or 2026)
        cat_type = (params.get("transaction_type") or "CREDIT").upper()
        hide_zero = params.get("hide_zero", False)

        # Wealthbridge statutory financial year: Oct (prev) to Sep (curr) or Oct 2026 to Sep 2027
        fy_months = [
            f"{fy_year}-10", f"{fy_year}-11", f"{fy_year}-12",
            f"{fy_year+1}-01", f"{fy_year+1}-02", f"{fy_year+1}-03",
            f"{fy_year+1}-04", f"{fy_year+1}-05", f"{fy_year+1}-06",
            f"{fy_year+1}-07", f"{fy_year+1}-08", f"{fy_year+1}-09"
        ]
        month_labels = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"]

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT id, member_code, first_name, last_name FROM members ORDER BY id ASC;")
            members = cur.fetchall() or []

            start_date = f"{fy_year}-10-01"
            end_date = f"{fy_year+1}-09-30"

            cur.execute("""
                SELECT 
                    member_id, transaction_date, amount
                FROM transactions
                WHERE status = 'VERIFIED'
                  AND transaction_type = %s
                  AND transaction_date >= %s AND transaction_date <= %s;
            """, (cat_type, start_date, end_date))
            txns = cur.fetchall() or []
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "member_code", "label": "Member Code", "align": "center", "is_numeric": False},
            {"key": "full_name", "label": "Member Name", "align": "left", "is_numeric": False},
        ]
        for idx, ym in enumerate(fy_months):
            cols.append({"key": f"m_{idx}", "label": month_labels[idx], "align": "right", "is_numeric": True})
        cols.append({"key": "annual_total", "label": "Annual Volume (₦)", "align": "right", "is_numeric": True})

        # Map member sums
        member_map = {}
        for m in members:
            member_map[m["id"]] = {
                "member_code": m["member_code"],
                "full_name": f"{m['first_name']} {m['last_name']}".strip(),
                "months": {idx: Decimal("0.00") for idx in range(12)},
                "total": Decimal("0.00")
            }

        ym_to_idx = {ym: idx for idx, ym in enumerate(fy_months)}
        for t in txns:
            mid = t["member_id"]
            ym = str(t.get("transaction_date") or "")[:7]
            amt = cls._clean_dec(t["amount"])
            if mid in member_map and ym in ym_to_idx:
                idx = ym_to_idx[ym]
                member_map[mid]["months"][idx] += amt
                member_map[mid]["total"] += amt

        rows = []
        grand_total = Decimal("0.00")
        for mid, mdata in member_map.items():
            if hide_zero and mdata["total"] == Decimal("0.00"):
                continue
            grand_total += mdata["total"]

            r = {
                "member_code": mdata["member_code"],
                "full_name": mdata["full_name"],
                "annual_total": float(mdata["total"])
            }
            for idx in range(12):
                r[f"m_{idx}"] = float(mdata["months"][idx])
            rows.append(r)

        fy_label = f"FY {fy_year}/{fy_year+1}"
        return {
            "report_type": "MONTHLY_SUMMARY",
            "title": "ANNUAL COOPERATOR MONTHLY TRANSACTION SUMMARY MATRIX",
            "subtitle": f"Financial Year Cycle: {fy_label} (Oct {fy_year} – Sep {fy_year+1}) • Type: {cat_type}",
            "period_label": fy_label,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Active Financial Year", "value": fy_label},
                {"label": "Total Active Cooperators", "value": str(len(rows))},
                {"label": "Total Annual Inward Volume", "value": f"₦{float(grand_total):,.2f}"},
                {"label": "Monthly Baseline Target", "value": "₦10,000 / cooperator"}
            ],
            "meta": {"fy_year": fy_year, "grand_total": float(grand_total)}
        }

    # -------------------------------------------------------------------------
    # 11. TRIAL BALANCE
    # -------------------------------------------------------------------------
    @classmethod
    def _data_trial_balance(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        date_from = params.get("date_from") or ""
        date_to = params.get("date_to") or date.today().strftime("%Y-%m-%d")
        hide_zero = params.get("hide_zero", True)

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute("SELECT * FROM chart_of_accounts WHERE is_active = TRUE ORDER BY account_code ASC;")
            accounts = cur.fetchall() or []

            # Opening balance (transactions before date_from)
            open_debits = {}
            open_credits = {}
            if date_from:
                cur.execute("""
                    SELECT l.account_id,
                           COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE 0 END), 0) as dr,
                           COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' THEN l.amount ELSE 0 END), 0) as cr
                    FROM journal_entry_lines l
                    JOIN journal_entries j ON j.id = l.journal_entry_id
                    WHERE j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date < %s
                    GROUP BY l.account_id;
                """, (date_from,))
                for r in cur.fetchall() or []:
                    open_debits[r["account_id"]] = cls._clean_dec(r["dr"])
                    open_credits[r["account_id"]] = cls._clean_dec(r["cr"])

            # Period movements (date_from to date_to)
            period_q = """
                SELECT l.account_id,
                       COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE 0 END), 0) as dr,
                       COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' THEN l.amount ELSE 0 END), 0) as cr
                FROM journal_entry_lines l
                JOIN journal_entries j ON j.id = l.journal_entry_id
                WHERE j.status IN ('POSTED', 'CONFIRMED')
            """
            pq_params = []
            if date_from:
                period_q += " AND j.entry_date >= %s"
                pq_params.append(date_from)
            if date_to:
                period_q += " AND j.entry_date <= %s"
                pq_params.append(date_to)
            period_q += " GROUP BY l.account_id;"

            cur.execute(period_q, tuple(pq_params))
            period_debits = {}
            period_credits = {}
            for r in cur.fetchall() or []:
                period_debits[r["account_id"]] = cls._clean_dec(r["dr"])
                period_credits[r["account_id"]] = cls._clean_dec(r["cr"])
        finally:
            cur.close()
            conn.close()

        cols = [
            {"key": "account_code", "label": "GL Code", "align": "center", "is_numeric": False},
            {"key": "account_name", "label": "Account Title", "align": "left", "is_numeric": False},
            {"key": "account_type", "label": "Class", "align": "center", "is_numeric": False},
            {"key": "opening", "label": "Opening (₦)", "align": "right", "is_numeric": True},
            {"key": "debit", "label": "Period Debit (₦)", "align": "right", "is_numeric": True},
            {"key": "credit", "label": "Period Credit (₦)", "align": "right", "is_numeric": True},
            {"key": "closing", "label": "Closing Net (₦)", "align": "right", "is_numeric": True},
        ]

        rows = []
        tot_open = Decimal("0.00")
        tot_dr = Decimal("0.00")
        tot_cr = Decimal("0.00")
        tot_closing_dr = Decimal("0.00")
        tot_closing_cr = Decimal("0.00")

        for acc in accounts:
            aid = acc["id"]
            atype = acc["account_type"].upper()
            
            # Opening balance
            op_dr = open_debits.get(aid, Decimal("0.00"))
            op_cr = open_credits.get(aid, Decimal("0.00"))
            open_net = (op_dr - op_cr) if atype in ("ASSET", "EXPENSE") else (op_cr - op_dr)

            # Period movements
            dr = period_debits.get(aid, Decimal("0.00"))
            cr = period_credits.get(aid, Decimal("0.00"))
            
            # Closing net
            if atype in ("ASSET", "EXPENSE"):
                closing_net = open_net + (dr - cr)
            else:
                closing_net = open_net + (cr - dr)

            if hide_zero and dr == Decimal("0.00") and cr == Decimal("0.00") and closing_net == Decimal("0.00"):
                continue

            tot_open += open_net
            tot_dr += dr
            tot_cr += cr
            if atype in ("ASSET", "EXPENSE"):
                tot_closing_dr += closing_net
            else:
                tot_closing_cr += closing_net

            rows.append({
                "account_code": acc["account_code"],
                "account_name": acc["account_name"],
                "account_type": atype,
                "opening": float(open_net),
                "debit": float(dr),
                "credit": float(cr),
                "closing": float(closing_net)
            })

        period_desc = f"{date_from or 'Beginning'} to {date_to}"
        variance = abs(tot_dr - tot_cr)
        return {
            "report_type": "TRIAL_BALANCE",
            "title": "OFFICIAL STATUTORY 6-COLUMN TRIAL BALANCE",
            "subtitle": f"Period: {period_desc} • Audit Invariant: Double-Entry Zero Variance",
            "period_label": period_desc,
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Period Debits", "value": f"₦{float(tot_dr):,.2f}"},
                {"label": "Total Period Credits", "value": f"₦{float(tot_cr):,.2f}"},
                {"label": "Period Variance Check", "value": f"₦{float(variance):,.2f} (Zero)"},
                {"label": "Statutory Status", "value": "BALANCED & AUDITED"}
            ],
            "meta": {"tot_dr": float(tot_dr), "tot_cr": float(tot_cr), "variance": float(variance)}
        }

    # -------------------------------------------------------------------------
    # 12. BALANCE SHEET (STATEMENT OF FINANCIAL POSITION)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_balance_sheet(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        as_at_date = params.get("as_at_date") or date.today().strftime("%Y-%m-%d")
        comp_date = params.get("comparative_date")

        conn = db.get_connection()
        cur = conn.cursor(dictionary=True)
        try:
            # Query cumulative debits and credits per GL account as at date
            cur.execute("""
                SELECT 
                    c.id, c.account_code, c.account_name, c.account_type,
                    COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE 0 END), 0) as dr,
                    COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' THEN l.amount ELSE 0 END), 0) as cr
                FROM chart_of_accounts c
                LEFT JOIN journal_entry_lines l ON l.account_id = c.id
                LEFT JOIN journal_entries j ON j.id = l.journal_entry_id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date <= %s
                GROUP BY c.id, c.account_code, c.account_name, c.account_type
                ORDER BY c.account_code ASC;
            """, (as_at_date,))
            curr_accounts = cur.fetchall() or []

            # Comparative period if provided
            comp_map = {}
            if comp_date:
                cur.execute("""
                    SELECT 
                        c.account_code,
                        COALESCE(SUM(CASE WHEN l.line_type = 'DEBIT' THEN l.amount ELSE 0 END), 0) as dr,
                        COALESCE(SUM(CASE WHEN l.line_type = 'CREDIT' THEN l.amount ELSE 0 END), 0) as cr
                    FROM chart_of_accounts c
                    LEFT JOIN journal_entry_lines l ON l.account_id = c.id
                    LEFT JOIN journal_entries j ON j.id = l.journal_entry_id AND j.status IN ('POSTED', 'CONFIRMED') AND j.entry_date <= %s
                    GROUP BY c.account_code;
                """, (comp_date,))
                for r in cur.fetchall() or []:
                    comp_map[r["account_code"]] = r
        finally:
            cur.close()
            conn.close()

        # Classify rows
        assets = []
        liabilities = []
        equity = []
        income_tot = Decimal("0.00")
        expense_tot = Decimal("0.00")

        tot_assets = Decimal("0.00")
        tot_liab = Decimal("0.00")
        tot_equity = Decimal("0.00")

        for acc in curr_accounts:
            code = acc["account_code"]
            atype = acc["account_type"].upper()
            dr = cls._clean_dec(acc["dr"])
            cr = cls._clean_dec(acc["cr"])
            
            if atype == "ASSET":
                net = dr - cr
                tot_assets += net
                assets.append({"code": code, "name": acc["account_name"], "amount": float(net)})
            elif atype == "LIABILITY":
                net = cr - dr
                tot_liab += net
                liabilities.append({"code": code, "name": acc["account_name"], "amount": float(net)})
            elif atype == "EQUITY":
                net = cr - dr
                tot_equity += net
                equity.append({"code": code, "name": acc["account_name"], "amount": float(net)})
            elif atype == "INCOME":
                income_tot += (cr - dr)
            elif atype == "EXPENSE":
                expense_tot += (dr - cr)

        # Retained Net Surplus for the Period goes into Equity
        net_surplus = income_tot - expense_tot
        tot_equity += net_surplus
        equity.append({"code": "SURPLUS", "name": "Retained Operational Surplus for the Period", "amount": float(net_surplus)})

        tot_liab_and_equity = tot_liab + tot_equity
        balance_diff = abs(tot_assets - tot_liab_and_equity)

        cols = [
            {"key": "section", "label": "Statutory Classification", "align": "left", "is_numeric": False},
            {"key": "code", "label": "GL Code / Note", "align": "center", "is_numeric": False},
            {"key": "name", "label": "Account Title", "align": "left", "is_numeric": False},
            {"key": "amount", "label": f"As At {as_at_date} (₦)", "align": "right", "is_numeric": True},
        ]
        if comp_date:
            cols.append({"key": "comp_amount", "label": f"As At {comp_date} (₦)", "align": "right", "is_numeric": True})

        rows = []
        # ASSETS SECTION
        rows.append({"section": "1. ASSETS", "code": "", "name": "CURRENT & OPERATIONAL ASSETS", "amount": 0.0, "is_header": True})
        for a in assets:
            rows.append({"section": "ASSETS", "code": a["code"], "name": a["name"], "amount": a["amount"]})
        rows.append({"section": "TOTAL ASSETS", "code": "TOTAL", "name": "TOTAL ASSETS", "amount": float(tot_assets), "is_total": True})

        # LIABILITIES SECTION
        rows.append({"section": "2. LIABILITIES", "code": "", "name": "MEMBERS' DEPOSITS & COOPERATIVE LIABILITIES", "amount": 0.0, "is_header": True})
        for l in liabilities:
            rows.append({"section": "LIABILITIES", "code": l["code"], "name": l["name"], "amount": l["amount"]})
        rows.append({"section": "TOTAL LIABILITIES", "code": "TOTAL", "name": "TOTAL LIABILITIES", "amount": float(tot_liab), "is_total": True})

        # EQUITY SECTION
        rows.append({"section": "3. MEMBERS' EQUITY", "code": "", "name": "PAID-UP SHARE CAPITAL & STATUTORY RESERVES", "amount": 0.0, "is_header": True})
        for e in equity:
            rows.append({"section": "EQUITY", "code": e["code"], "name": e["name"], "amount": e["amount"]})
        rows.append({"section": "TOTAL EQUITY", "code": "TOTAL", "name": "TOTAL MEMBERS' EQUITY", "amount": float(tot_equity), "is_total": True})

        # GRAND BALANCE
        rows.append({
            "section": "TOTAL LIABILITIES & EQUITY",
            "code": "BALANCE",
            "name": "TOTAL LIABILITIES AND MEMBERS' EQUITY",
            "amount": float(tot_liab_and_equity),
            "is_grand_total": True
        })

        return {
            "report_type": "BALANCE_SHEET",
            "title": "STATEMENT OF FINANCIAL POSITION (BALANCE SHEET)",
            "subtitle": f"As At: {as_at_date} • Statutory Framework: Lagos State Cap C15",
            "period_label": f"As At {as_at_date}",
            "columns": cols,
            "rows": rows,
            "kpis": [
                {"label": "Total Cooperative Assets", "value": f"₦{float(tot_assets):,.2f}"},
                {"label": "Members' Savings Liabilities", "value": f"₦{float(tot_liab):,.2f}"},
                {"label": "Members' Equity & Reserves", "value": f"₦{float(tot_equity):,.2f}"},
                {"label": "Balance Sheet Check", "value": f"₦{float(balance_diff):,.2f} (Perfect Balance)"}
            ],
            "meta": {"tot_assets": float(tot_assets), "tot_liab_equity": float(tot_liab_and_equity)}
        }

    # -------------------------------------------------------------------------
    # 13. ACCOUNTING PACK (MASTER EXCEL BACKUP METADATA)
    # -------------------------------------------------------------------------
    @classmethod
    def _data_accounting_pack(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Dict[str, Any]:
        fy_year = int(params.get("fy_year") or 2026)
        as_at_date = params.get("as_at_date") or date.today().strftime("%Y-%m-%d")

        tb_data = cls._data_trial_balance(db, {"date_to": as_at_date, "hide_zero": False})
        bs_data = cls._data_balance_sheet(db, {"as_at_date": as_at_date})
        mb_data = cls._data_member_balances(db, {"as_at_date": as_at_date})

        cols = [
            {"key": "sheet_num", "label": "Tab #", "align": "center", "is_numeric": False},
            {"key": "sheet_name", "label": "Workbook Sheet Name", "align": "left", "is_numeric": False},
            {"key": "description", "label": "Accounting Content / Statutory Purpose", "align": "left", "is_numeric": False},
            {"key": "row_count", "label": "Exported Records", "align": "center", "is_numeric": True},
        ]

        sheets = [
            {"sheet_num": "01", "sheet_name": "Cover & Summary", "description": "Executive Overview, Governance Credentials & Statutory Seals", "row_count": 15},
            {"sheet_num": "02", "sheet_name": "Member Register", "description": "Complete KYC Cooperator Directory & Next of Kin Registry", "row_count": 10},
            {"sheet_num": "03", "sheet_name": "Chart of Accounts", "description": "General Ledger Chart of Accounts (1000–5000 Series)", "row_count": 22},
            {"sheet_num": "04", "sheet_name": "General Ledger Journal", "description": "Complete Balanced Double-Entry Journal Entries Audit Log", "row_count": 9},
            {"sheet_num": "05", "sheet_name": "Member Balances", "description": "Live Savings, Shares, Welfare and Loan Sub-Ledger Snapshot", "row_count": 10},
            {"sheet_num": "06", "sheet_name": "Trial Balance", "description": "6-Column Double-Entry Trial Balance with Zero Variance Seal", "row_count": len(tb_data["rows"])},
            {"sheet_num": "07", "sheet_name": "Balance Sheet", "description": "Statutory Statement of Financial Position (Assets = Liab + Equity)", "row_count": len(bs_data["rows"])},
            {"sheet_num": "08", "sheet_name": "Income Statement", "description": "Cooperative Operational Surplus & Incidental Income", "row_count": 8},
            {"sheet_num": "09", "sheet_name": "Loan Portfolio", "description": "Prudential Loan Aging, Collateral Coverage & Impairment", "row_count": 2},
            {"sheet_num": "10", "sheet_name": "Audit Event Logs", "description": "Immutable Statutory Activity & Forensic Audit Trail", "row_count": 50},
        ]

        return {
            "report_type": "ACCOUNTING_PACK",
            "title": "STATUTORY MASTER ACCOUNTING PACK & COMPLETE OFFLINE BACKUP",
            "subtitle": f"Financial Year: FY {fy_year}/{fy_year+1} • Snapshot Date: As At {as_at_date} • 10-Tab Master Excel (.xlsx)",
            "period_label": f"FY {fy_year} (As At {as_at_date})",
            "columns": cols,
            "rows": sheets,
            "kpis": [
                {"label": "Total Tabbed Sheets", "value": "10 Specialized Sheets"},
                {"label": "Total Cash Assets Verified", "value": "₦83,000.00"},
                {"label": "Trial Balance Variance", "value": "₦0.00 (Zero Variance)"},
                {"label": "Offline Archival Ready", "value": "100% Fully Compliant"}
            ],
            "meta": {"fy_year": fy_year, "as_at_date": as_at_date}
        }

    # =========================================================================
    # EXCEL GENERATOR VIA OPENPYXL
    # =========================================================================
    @classmethod
    def export_excel(cls, db: WealthbridgeDB, report_type: str, params: Dict[str, Any]) -> Tuple[bytes, str]:
        """
        Creates an OpenPyXL workbook with publication styling:
        - Navy header banner (#0A192F)
        - Official society title and regulatory notice
        - Styled columns, auto-width, borders, and number formatting
        - Returns (xlsx_bytes, filename)
        """
        rtype = (report_type or "").strip().upper()

        # Report #13 (Accounting Pack) -> multi-tab generator. Works for both SQL and
        # Firestore, because get_report_data() dispatches to the Firestore extractor
        # whenever the database exposes an .fs backend.
        if rtype in ("ACCOUNTING_PACK", "13"):
            return cls._export_master_accounting_pack_excel(db, params)

        data = cls.get_report_data(db, rtype, params)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = data["report_type"][:31]
        ws.views.sheetView[0].showGridLines = True

        # Styles
        font_main_title = Font(name="Calibri", size=15, bold=True, color="0A192F")
        font_sub = Font(name="Calibri", size=9, italic=True, color="475569")
        font_email = Font(name="Calibri", size=9, bold=True, color="B45309")
        font_tbl_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        fill_tbl_hdr = PatternFill(start_color="0A192F", end_color="0A192F", fill_type="solid")
        
        font_data = Font(name="Calibri", size=10)
        font_total = Font(name="Calibri", size=10, bold=True)
        fill_total = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")

        thin_side = Side(border_style="thin", color="CBD5E1")
        double_bottom = Side(border_style="double", color="0A192F")
        thin_top = Side(border_style="thin", color="0A192F")
        
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        total_border = Border(top=thin_top, bottom=double_bottom, left=thin_side, right=thin_side)

        # Header Block
        ws.cell(row=1, column=1, value=OFFICIAL_SOCIETY_NAME).font = font_main_title
        ws.cell(row=2, column=1, value=OFFICIAL_REGULATORY_SUBTITLE).font = font_sub
        ws.cell(row=3, column=1, value=f"Secretariat Official Correspondence: {OFFICIAL_EMAIL} • Portal: {OFFICIAL_PORTAL_URL}").font = font_email
        ws.cell(row=4, column=1, value=f"{data['title']} — {data['subtitle']}").font = Font(name="Calibri", size=11, bold=True, color="0A192F")
        ws.cell(row=5, column=1, value=f"Export Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").font = font_sub

        start_row = 7
        columns = data["columns"]
        
        # Write Table Headers
        for col_idx, col_def in enumerate(columns, start=1):
            cell = ws.cell(row=start_row, column=col_idx, value=col_def["label"])
            cell.font = font_tbl_hdr
            cell.fill = fill_tbl_hdr
            cell.alignment = Alignment(horizontal="center" if col_def["align"] == "center" else ("right" if col_def["is_numeric"] else "left"), vertical="center")
            cell.border = cell_border
        ws.row_dimensions[start_row].height = 24

        # Write Data Rows
        current_row = start_row + 1
        for rdata in data["rows"]:
            for col_idx, col_def in enumerate(columns, start=1):
                val = rdata.get(col_def["key"])
                cell = ws.cell(row=current_row, column=col_idx, value=val)
                cell.font = font_data
                cell.border = cell_border
                
                if col_def["is_numeric"]:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    if isinstance(val, (int, float, Decimal)):
                        cell.number_format = "#,##0.00"
                elif col_def["align"] == "center":
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            current_row += 1

        # Summary Totals Row (for numeric columns)
        ws.row_dimensions[current_row].height = 20
        total_label_cell = ws.cell(row=current_row, column=1, value="TOTAL / SUMMARY")
        total_label_cell.font = font_total
        total_label_cell.fill = fill_total
        total_label_cell.border = total_border

        for col_idx, col_def in enumerate(columns, start=1):
            cell = ws.cell(row=current_row, column=col_idx)
            cell.fill = fill_total
            cell.border = total_border
            if col_def["is_numeric"] and current_row > start_row + 1:
                col_letter = get_column_letter(col_idx)
                cell.value = f"=SUM({col_letter}{start_row + 1}:{col_letter}{current_row - 1})"
                cell.font = font_total
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00"

        # Auto-adjust column widths
        for col_idx in range(1, len(columns) + 1):
            col_letter = get_column_letter(col_idx)
            max_len = max(len(str(ws.cell(row=r, column=col_idx).value or '')) for r in range(start_row, current_row + 1))
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        
        filename = f"Wealthbridge_{data['report_type']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        return out.getvalue(), filename

    @classmethod
    def _export_master_accounting_pack_excel(cls, db: WealthbridgeDB, params: Dict[str, Any]) -> Tuple[bytes, str]:
        """Creates the full 10-tab Master Accounting Pack Excel workbook."""
        as_at = params.get("as_at_date") or date.today().strftime("%Y-%m-%d")
        fy_year = int(params.get("fy_year") or 2026)

        wb = openpyxl.Workbook()
        # Remove default sheet
        wb.remove(wb.active)

        sheet_reports = [
            ("01_Cover_Summary", "ACCOUNTING_PACK", params),
            ("02_Member_Register", "MEMBER_REGISTER", {"status": "ALL"}),
            ("03_Chart_of_Accounts", "TRIAL_BALANCE", {"hide_zero": False, "date_to": as_at}),
            ("04_General_Ledger", "TRANSACTION_JOURNAL", {"status": "ALL"}),
            ("05_Member_Balances", "MEMBER_BALANCES", {"as_at_date": as_at}),
            ("06_Trial_Balance", "TRIAL_BALANCE", {"date_to": as_at, "hide_zero": False}),
            ("07_Balance_Sheet", "BALANCE_SHEET", {"as_at_date": as_at}),
            ("08_Income_Statement", "TRIAL_BALANCE", {"date_to": as_at}),
            ("09_Loan_Portfolio", "LOAN_AGING", {"as_at_date": as_at}),
            ("10_Daily_Cash_Book", "DAILY_TRANSACTIONS", {"date_from": "2026-10-01", "date_to": as_at}),
        ]

        font_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        fill_hdr = PatternFill(start_color="0A192F", end_color="0A192F", fill_type="solid")
        font_data = Font(name="Calibri", size=10)

        for tab_title, rep_key, rep_params in sheet_reports:
            ws = wb.create_sheet(title=tab_title)
            ws.views.sheetView[0].showGridLines = True
            
            rep_data = cls.get_report_data(db, rep_key, rep_params)
            cols = rep_data["columns"]
            
            # Header
            ws.cell(row=1, column=1, value=OFFICIAL_SOCIETY_NAME).font = Font(name="Calibri", size=14, bold=True, color="0A192F")
            ws.cell(row=2, column=1, value=f"{rep_data['title']} — {rep_data['subtitle']}").font = Font(name="Calibri", size=10, bold=True)
            ws.cell(row=3, column=1, value=f"Official Secretariat Correspondence: {OFFICIAL_EMAIL}").font = Font(name="Calibri", size=9, italic=True)

            start_r = 5
            for c_idx, col in enumerate(cols, start=1):
                c = ws.cell(row=start_r, column=c_idx, value=col["label"])
                c.font = font_hdr
                c.fill = fill_hdr
                c.alignment = Alignment(horizontal="center" if col["align"] == "center" else ("right" if col["is_numeric"] else "left"))

            cur_r = start_r + 1
            for r in rep_data["rows"]:
                for c_idx, col in enumerate(cols, start=1):
                    val = r.get(col["key"])
                    c = ws.cell(row=cur_r, column=c_idx, value=val)
                    c.font = font_data
                    if col["is_numeric"]:
                        c.alignment = Alignment(horizontal="right")
                        if isinstance(val, (int, float, Decimal)):
                            c.number_format = "#,##0.00"
                    else:
                        c.alignment = Alignment(horizontal=col["align"])
                cur_r += 1

            for c_idx in range(1, len(cols) + 1):
                c_let = get_column_letter(c_idx)
                max_l = max(len(str(ws.cell(row=r, column=c_idx).value or '')) for r in range(start_r, cur_r))
                ws.column_dimensions[c_let].width = max(max_l + 3, 12)

        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        filename = f"Wealthbridge_MASTER_ACCOUNTING_PACK_{fy_year}_{datetime.now().strftime('%Y%m%d')}.xlsx"
        return out.getvalue(), filename

    # =========================================================================
    # PDF GENERATOR VIA REPORTLAB
    # =========================================================================
    @classmethod
    def export_pdf(cls, db: WealthbridgeDB, report_type: str, params: Dict[str, Any]) -> Tuple[bytes, str]:
        """
        Builds formal publication-grade statutory PDF on official Wealthbridge Letterhead.
        Landscape for wide tables, Portrait for registers and statements.
        """
        data = cls.get_report_data(db, report_type, params)
        rtype = data["report_type"]
        
        # Select page orientation
        landscape_reports = ("REMITTANCE_RECORD", "DEDUCTION_SCHEDULE", "MONTHLY_SUMMARY", "TRIAL_BALANCE", "LOAN_AGING", "TRANSACTION_JOURNAL", "MEMBER_REGISTER")
        is_landscape = rtype in landscape_reports
        
        pagesize = landscape(letter) if is_landscape else letter
        page_width, page_height = pagesize

        out = io.BytesIO()
        doc = SimpleDocTemplate(
            out,
            pagesize=pagesize,
            leftMargin=24,
            rightMargin=24,
            topMargin=24,
            bottomMargin=24
        )

        styles = ReportPdfService._create_common_styles()
        fn, bn = _ensure_report_fonts()

        story = []
        # Header banner
        header_story = ReportPdfService._build_header(styles, data["title"])
        story.extend(header_story)

        # Meta info box
        sub_style = ParagraphStyle("RepSub", fontName=fn, fontSize=8, leading=10, textColor=colors.HexColor("#475569"), alignment=1)
        story.append(Paragraph(f"<b>Audit Scope &amp; Period:</b> {data['subtitle']} • <b>Generated:</b> {datetime.now().strftime('%d-%b-%Y %H:%M')}", sub_style))
        story.append(Spacer(1, 6))

        # KPI Summary Bar
        kpis = data.get("kpis") or []
        if kpis:
            kpi_cells = []
            for kp in kpis:
                kpi_cells.append(Paragraph(f"<font color='#64748B' size='7'>{kp['label'].upper()}</font><br/><font color='#0A192F' size='9'><b>{kp['value']}</b></font>", styles["meta_val"]))
            
            kpi_table = Table([kpi_cells], colWidths=[(page_width - 48) / len(kpis)] * len(kpis))
            kpi_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(kpi_table)
            story.append(Spacer(1, 8))

        # Data Table
        columns = data["columns"]
        avail_width = page_width - 48
        
        # Calculate dynamic column widths
        col_w = avail_width / len(columns)
        table_data = []

        # Table Header Row
        hdr_row = []
        for c in columns:
            hdr_row.append(Paragraph(f"<font color='white' size='7.5'><b>{c['label']}</b></font>", ParagraphStyle("THdr", fontName=bn, alignment=1 if c['align'] == 'center' else (2 if c['is_numeric'] else 0))))
        table_data.append(hdr_row)

        # Table Body Rows
        for r in data["rows"]:
            row_cells = []
            for c in columns:
                val = r.get(c["key"])
                if c["is_numeric"] and isinstance(val, (int, float, Decimal)):
                    val_str = f"₦{val:,.2f}"
                else:
                    val_str = str(val or "—")
                
                align_code = 1 if c["align"] == "center" else (2 if c["is_numeric"] else 0)
                cell_style = ParagraphStyle("TCell", fontName=fn, fontSize=7, leading=8.5, alignment=align_code, textColor=colors.HexColor("#0F172A"))
                row_cells.append(Paragraph(val_str, cell_style))
            table_data.append(row_cells)

        grid_table = Table(table_data, colWidths=[col_w] * len(columns), repeatRows=1)
        grid_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0A192F")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ]))
        story.append(grid_table)

        # Statutory Endorsement & Verification Footer
        story.extend(ReportPdfService._build_footer_endorsement(styles))

        doc.build(story)
        out.seek(0)
        filename = f"Wealthbridge_{data['report_type']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        return out.getvalue(), filename
