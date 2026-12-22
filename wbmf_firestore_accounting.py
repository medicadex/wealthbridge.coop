"""
WEALTHBRIDGE — Firestore Accounting, Bank Reconciliation & GL Statements Mixin
============================================================================
Covers Cooperative Bank Accounts, Bank Statements & Suspense Deposits,
Chart of Accounts, Fee Rules, Manual/Auto Journal Entries, Balance Sheet,
Income & Expenditure, Cash Flow, and Executive Metrics / Adjustments.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class FirestoreAccountingMixin:
    """Mixin providing Accounting, Bank Reconciliation, and GL Reporting methods."""

    def _clean_officer_id(self, val: Any = None, default: Optional[int] = None, officer_id: Any = None, **kwargs) -> Optional[int]:
        raw = val if val is not None else officer_id
        if raw is None:
            return default
        if isinstance(raw, str) and raw.startswith("admin-"):
            try:
                return int(raw.split("-", 1)[1])
            except ValueError:
                return default
        try:
            return int(raw)
        except (ValueError, TypeError):
            return default

    # ── Cooperative Bank Accounts ─────────────────────────────────────────
    def get_cooperative_bank_accounts(self, is_active_only: bool = True, **kwargs) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("cooperative_bank_accounts", page_size=50)
        if is_active_only:
            rows = [r for r in rows if r.get("is_active", True)]
        return rows

    def get_primary_cooperative_bank_account(self) -> Optional[Dict[str, Any]]:
        accts = self.get_cooperative_bank_accounts()
        for a in accts:
            if a.get("is_primary"):
                return a
        return accts[0] if accts else None

    def add_cooperative_bank_account(self, bank_name: str, account_number: str, account_name: str, is_primary: bool = False, **kwargs) -> Dict[str, Any]:
        bid = self.fs.next_seq("cooperative_bank_accounts")
        doc = {
            "id": bid,
            "bank_name": bank_name,
            "account_number": account_number,
            "account_name": account_name,
            "is_primary": bool(is_primary),
            "is_active": True,
            "created_at": self._now_iso(),
            **kwargs,
        }
        self.fs.set_doc("cooperative_bank_accounts", str(bid), doc)
        return {"status": "success", "data": doc}

    def update_cooperative_bank_account(self, account_id: int, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("cooperative_bank_accounts", str(account_id), {**kwargs, "updated_at": self._now_iso()})
        return {"status": "success"}

    def delete_cooperative_bank_account(self, account_id: int) -> Dict[str, Any]:
        self.fs.set_doc("cooperative_bank_accounts", str(account_id), {"is_active": False})
        return {"status": "success"}

    # ── Bank Statements & Floating Suspense ───────────────────────────────
    def get_bank_statements(self) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("bank_statements", page_size=100)
        rows.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        return rows

    def get_bank_statement_details(self, statement_id: int) -> Dict[str, Any]:
        stmt = self.fs.get_doc("bank_statements", str(statement_id))
        if not stmt:
            raise ValueError("Bank statement not found.")
        lines = self.fs.query_eq("bank_statement_lines", "statement_id", int(statement_id), limit=500)
        return {"statement": stmt, "lines": lines}

    def delete_bank_statement(self, statement_id: int, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        """Purges a bank statement, its lines, and its unallocated floating suspense
        entries from the archive (mirrors the SQL implementation)."""
        stmt = self.fs.get_doc("bank_statements", str(statement_id))
        if not stmt:
            raise ValueError(f"Bank statement #{statement_id} not found.")

        lines = self.fs.query_eq("bank_statement_lines", "statement_id", int(statement_id), limit=1000)
        line_ids = {int(l.get("id")) for l in lines if l.get("id") is not None}

        if line_ids:
            for s in self.fs.list_collection("floating_suspense_deposits", page_size=500):
                if int(s.get("statement_line_id") or 0) in line_ids:
                    if str(s.get("status") or "").upper() == "FLOATING":
                        self.fs.delete_doc("floating_suspense_deposits", str(s.get("id")))
                    else:
                        self.fs.set_doc("floating_suspense_deposits", str(s.get("id")), {"statement_line_id": None})

        for l in lines:
            self.fs.delete_doc("bank_statement_lines", str(l.get("id")))
        self.fs.delete_doc("bank_statements", str(statement_id))

        return {
            "status": "success",
            "statement_id": statement_id,
            "filename": stmt.get("filename"),
            "deleted_lines": len(lines),
            "message": f"Successfully purged statement '{stmt.get('filename')}' ({len(lines)} lines) from archive.",
        }

    def process_and_reconcile_statement(
        self,
        filename: str = "",
        parsed_rows: Optional[List[Dict[str, Any]]] = None,
        bank_name: str = "Polaris Bank Limited",
        account_number: str = "",
        uploaded_by: Any = 1,
        rows: Optional[List[Dict[str, Any]]] = None,
        officer_id: Any = None,
        **kwargs,
    ) -> Dict[str, Any]:
        items = parsed_rows if parsed_rows is not None else (rows or [])
        sid = self.fs.next_seq("bank_statements")
        now_iso = self._now_iso()
        clean_off = self._clean_officer_id(uploaded_by if uploaded_by is not None else officer_id) or 1

        members = self.fs.list_collection("members", page_size=300)
        txns = self.fs.list_collection("transactions", page_size=500)
        jes = [
            j for j in self.fs.list_collection("journal_entries", page_size=500)
            if str(j.get("status", "")).upper() in ("POSTED", "CONFIRMED")
        ]

        tot_cr = 0.0
        tot_dr = 0.0
        rec_cnt = 0
        line_docs = []

        for idx, r in enumerate(items, start=1):
            lid = self.fs.next_seq("bank_statement_lines")
            dep = float(r.get("deposit_amount") if r.get("deposit_amount") is not None else (r.get("amount") or 0.0))
            wth = float(r.get("withdrawal_amount") or 0.0)
            t_date = str(r.get("transaction_date") or now_iso[:10])[:10]
            ref = str(r.get("reference") or r.get("reference_number") or "").strip()
            narr = str(r.get("narration") or "").strip()
            tot_cr += dep
            tot_dr += wth

            match_status = "UNMATCHED"
            matched_member_id = None
            matched_ref = None
            rec_notes = None

            if dep <= 0 and wth > 0:
                match_status = "DEBIT_OUTFLOW"
            else:
                # 1) Check exact ref or same-date+amount in transactions/journal_entries
                for je in jes:
                    je_amt = float(je.get("total_debit") or 0.0)
                    if ref and (je.get("source_reference") == ref or je.get("entry_number") == ref):
                        match_status = "ALREADY_RECONCILED"
                        matched_ref = je.get("entry_number") or ref
                        rec_notes = f"Matched existing JE {matched_ref}"
                        break
                    if str(je.get("entry_date") or "")[:10] == t_date and abs(je_amt - dep) < 0.01:
                        match_status = "ALREADY_RECONCILED"
                        matched_ref = je.get("entry_number") or je.get("source_reference")
                        rec_notes = f"Date+amount match with JE {matched_ref}"
                        break
                if match_status == "UNMATCHED":
                    nl = narr.lower()
                    for m in members:
                        mc = str(m.get("member_code") or "").lower()
                        fn = f"{m.get('first_name', '')} {m.get('last_name', '')}".strip().lower()
                        if (mc and mc in nl) or (len(fn) > 4 and fn in nl):
                            match_status = "SUGGESTED_MATCH"
                            matched_member_id = m.get("id")
                            break

            if match_status in ("ALREADY_RECONCILED", "RECONCILED"):
                rec_cnt += 1

            doc = {
                "id": lid,
                "statement_id": sid,
                "line_no": idx,
                "transaction_date": t_date,
                "reference_number": ref,
                "reference": ref,
                "narration": narr,
                "deposit_amount": round(dep, 2),
                "withdrawal_amount": round(wth, 2),
                "amount": round(dep if dep > 0 else wth, 2),
                "amount_kobo": self._naira_to_kobo(dep if dep > 0 else wth),
                "balance": float(r.get("balance")) if r.get("balance") is not None else None,
                "match_status": match_status,
                "matched_member_id": matched_member_id,
                "matched_transaction_ref": matched_ref,
                "reconciliation_notes": rec_notes,
            }
            self.fs.set_doc("bank_statement_lines", str(lid), doc)
            line_docs.append(doc)

        stmt = {
            "id": sid,
            "filename": filename or "statement.csv",
            "bank_name": bank_name,
            "account_number": account_number,
            "line_count": len(items),
            "total_transactions": len(items),
            "total_credits": round(tot_cr, 2),
            "total_debits": round(tot_dr, 2),
            "reconciled_count": rec_cnt,
            "unreconciled_count": max(0, len(items) - rec_cnt),
            "status": "PROCESSED",
            "uploaded_by": clean_off,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("bank_statements", str(sid), stmt)
        return {"status": "success", "statement_id": sid, "lines_imported": len(items), "statement": stmt}

    def get_candidate_ledger_entries_for_line(self, line_id: int) -> Dict[str, Any]:
        line = self.fs.get_doc("bank_statement_lines", str(line_id))
        if not line:
            raise ValueError("Statement line not found.")
        dep = float(line.get("deposit_amount") or 0.0)
        wth = float(line.get("withdrawal_amount") or 0.0)
        target_amt = dep if dep > 0 else wth
        if target_amt <= 0:
            target_amt = float(line.get("amount") or 0.0)
        t_str = str(line.get("transaction_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
        try:
            t_dt = datetime.strptime(t_str, "%Y-%m-%d").date()
        except Exception:
            t_dt = datetime.now(timezone.utc).date()

        entries = [
            je for je in self.fs.list_collection("journal_entries", page_size=500)
            if str(je.get("status", "")).upper() in ("POSTED", "CONFIRMED")
        ]
        scored = []
        for je in entries:
            ed_str = str(je.get("entry_date") or "")[:10]
            try:
                ed_dt = datetime.strptime(ed_str, "%Y-%m-%d").date()
            except Exception:
                continue
            day_diff = abs((ed_dt - t_dt).days)
            if day_diff > 7:
                continue
            td = float(je.get("total_debit") or 0.0)
            amt_diff = abs(td - target_amt)
            scored.append((0 if amt_diff < 0.01 else 1, day_diff, amt_diff, -int(je.get("id") or 0), {
                "id": je.get("id"),
                "entry_number": je.get("entry_number"),
                "entry_date": ed_str,
                "source_module": je.get("source_module"),
                "source_reference": je.get("source_reference"),
                "narration": je.get("narration"),
                "total_debit": td,
                "total_credit": float(je.get("total_credit") or 0.0),
                "status": je.get("status"),
            }))
        scored.sort(key=lambda x: x[:4])
        return {"line_id": line_id, "target_amount": target_amt, "candidates": [x[4] for x in scored[:50]]}

    def approve_statement_match(
        self,
        line_id: int,
        member_id: Optional[int] = None,
        officer_id: Any = 1,
        notes: Optional[str] = None,
        is_administrative: bool = False,
        admin_gl_code: Optional[str] = None,
        is_already_recorded: bool = False,
        linked_journal_entry_id: Optional[int] = None,
        linked_reference: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        clean_off = self._clean_officer_id(officer_id) or 1
        line = self.fs.get_doc("bank_statement_lines", str(line_id))
        if not line:
            raise ValueError("Statement line not found.")
        if line.get("match_status") in ("ALREADY_RECONCILED", "RECONCILED"):
            raise ValueError(f"Statement line is already {line.get('match_status')}.")

        dep_amt = float(line.get("deposit_amount") or 0.0)
        wth_amt = float(line.get("withdrawal_amount") or 0.0)
        if dep_amt <= 0 and wth_amt <= 0:
            dep_amt = float(line.get("amount") or 0.0)
        t_date = str(line.get("transaction_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:10]
        stmt_id = line.get("statement_id")

        def _bump_stmt():
            if stmt_id is None:
                return
            st = self.fs.get_doc("bank_statements", str(stmt_id)) or {}
            rec_c = int(st.get("reconciled_count") or 0) + 1
            unrec_c = max(0, int(st.get("unreconciled_count") or 0) - 1)
            self.fs.set_doc("bank_statements", str(stmt_id), {"reconciled_count": rec_c, "unreconciled_count": unrec_c, "updated_at": self._now_iso()})

        if is_already_recorded:
            linked_je = self.fs.get_doc("journal_entries", str(linked_journal_entry_id)) if linked_journal_entry_id else None
            if not linked_je and not linked_reference:
                raise ValueError("Please select the existing ledger transaction that matches this bank statement line.")
            matched_ref = (linked_je.get("entry_number") if linked_je else None) or linked_reference or (linked_je.get("source_reference") if linked_je else None)
            rec_note = notes or f"Manually confirmed against existing ledger entry ({matched_ref}). Duplicate prevented."
            self.fs.set_doc("bank_statement_lines", str(line_id), {
                "match_status": "ALREADY_RECONCILED",
                "matched_transaction_ref": matched_ref,
                "reconciliation_notes": rec_note,
                "reconciled_by": clean_off,
                "reconciled_at": self._now_iso(),
            })
            if linked_je and str(linked_je.get("status", "")).upper() == "POSTED":
                self.fs.set_doc("journal_entries", str(linked_je["id"]), {"status": "CONFIRMED"})
            elif matched_ref:
                for je in self.fs.list_collection("journal_entries", page_size=500):
                    if str(je.get("status", "")).upper() == "POSTED" and (je.get("entry_number") == matched_ref or je.get("source_reference") == matched_ref):
                        self.fs.set_doc("journal_entries", str(je["id"]), {"status": "CONFIRMED"})
            _bump_stmt()
            return {"status": "success", "line_id": line_id, "is_already_recorded": True, "linked_reference": matched_ref}

        if is_administrative:
            if not admin_gl_code:
                raise ValueError("Administrative / GL account code is required.")
            if dep_amt > 0:
                ttype, amount, default_ref = "CREDIT", dep_amt, f"STMT-GL-CR-{line_id}"
            elif wth_amt > 0:
                ttype, amount, default_ref = "DEBIT", wth_amt, f"STMT-GL-DR-{line_id}"
            else:
                raise ValueError("Statement line has zero amount.")
            ref = (line.get("reference") or "").strip() or default_ref
            dist_res = self.process_simplified_remittance(
                member_id=None,
                source="Polaris Bank Limited",
                transaction_type=ttype,
                payment_date=t_date,
                total_amount=amount,
                payment_ref=ref,
                narration=(notes or line.get("narration") or f"Bank statement GL {ttype}")[:200],
                allocations={},
                officer_id=clean_off,
                is_administrative=True,
                admin_gl_code=admin_gl_code,
            )
        else:
            if not member_id:
                raise ValueError("Member ID is required for member allocation.")
            if dep_amt <= 0:
                raise ValueError("Cannot allocate zero or debit line to member waterfall. Use Administrative / GL matching for debit lines.")
            amount = dep_amt
            ref = (line.get("reference") or "").strip() or f"STMT-DEP-{line_id}"
            dist_res = self.distribute_payment_by_advice(
                member_id=member_id,
                total_amount=amount,
                payment_ref=ref,
                officer_id=clean_off,
                payment_date=t_date,
                payment_method="BANK_TRANSFER",
                narration=f"Bank statement remittance ({ref}): {str(line.get('narration') or '')[:50]}",
            )

        rec_note = notes or (f"Posted to Administrative GL {admin_gl_code}." if is_administrative else "Reconciled and allocated via statement match.")
        self.fs.set_doc("bank_statement_lines", str(line_id), {
            "match_status": "RECONCILED",
            "matched_member_id": None if is_administrative else member_id,
            "matched_transaction_ref": ref,
            "reconciliation_notes": rec_note,
            "reconciled_by": clean_off,
            "reconciled_at": self._now_iso(),
        })
        for je in self.fs.query_eq("journal_entries", "source_reference", ref, limit=10):
            if str(je.get("status", "")).upper() == "POSTED":
                self.fs.set_doc("journal_entries", str(je["id"]), {"status": "CONFIRMED"})
        if line.get("matched_payment_id"):
            self.fs.set_doc("manual_bank_payments", str(line["matched_payment_id"]), {"status": "VERIFIED", "updated_at": self._now_iso()})
        _bump_stmt()
        return {
            "status": "success",
            "line_id": line_id,
            "member_id": None if is_administrative else member_id,
            "is_administrative": is_administrative,
            "admin_gl_code": admin_gl_code,
            "amount": amount,
            "distribution": dist_res,
        }

    def purge_statement_line(self, line_id: int, officer_id: Any = 1, comment: str = "") -> Dict[str, Any]:
        clean_comment = str(comment or "").strip()
        if len(clean_comment) < 3:
            raise ValueError("Please provide a brief comment/reason (at least 3 characters) to purge this statement line.")
        line = self.fs.get_doc("bank_statement_lines", str(line_id))
        if not line:
            raise ValueError("Statement line not found.")
        if line.get("match_status") in ("RECONCILED", "BOOKED_TO_SUSPENSE"):
            raise ValueError(f"Cannot purge line with status '{line.get('match_status')}' because it is already posted to the ledger.")
        stmt_id = line.get("statement_id")
        self.fs.delete_doc("bank_statement_lines", str(line_id))
        if stmt_id is not None:
            rem = self.fs.query_eq("bank_statement_lines", "statement_id", stmt_id, limit=500)
            tot_lines = len(rem)
            tot_cr = round(sum(float(x.get("deposit_amount") or 0.0) for x in rem), 2)
            tot_dr = round(sum(float(x.get("withdrawal_amount") or 0.0) for x in rem), 2)
            rec_cnt = sum(1 for x in rem if x.get("match_status") in ("ALREADY_RECONCILED", "RECONCILED"))
            self.fs.set_doc("bank_statements", str(stmt_id), {
                "total_transactions": tot_lines,
                "total_credits": tot_cr,
                "total_debits": tot_dr,
                "reconciled_count": rec_cnt,
                "unreconciled_count": max(0, tot_lines - rec_cnt),
                "updated_at": self._now_iso(),
            })
        return {"status": "success", "line_id": line_id, "statement_id": stmt_id, "comment": clean_comment}

    def book_statement_line_to_suspense(self, line_id: int, officer_id: Any = None, notes: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        clean_off = self._clean_officer_id(officer_id) or 1
        line = self.fs.get_doc("bank_statement_lines", str(line_id))
        if not line:
            raise ValueError("Statement line not found.")
        if line.get("match_status") in ("RECONCILED", "ALREADY_RECONCILED", "BOOKED_TO_SUSPENSE"):
            raise ValueError(f"Statement line is already {line.get('match_status')}.")
        amt = float(line.get("deposit_amount") or line.get("amount") or 0.0)
        if amt <= 0:
            raise ValueError("Only positive deposit lines can be booked to suspense.")
        stmt_id = line.get("statement_id")
        stmt = self.fs.get_doc("bank_statements", str(stmt_id)) if stmt_id else {}
        bank_name = (stmt or {}).get("bank_name") or "Polaris Bank Limited"
        dep_date = str(line.get("transaction_date") or self._now_iso()[:10])[:10]
        fid = self.fs.next_seq("floating_suspense_deposits")
        ref_num = (line.get("reference_number") or line.get("reference") or "").strip() or f"SUSP-{fid}"
        narr = line.get("narration") or "Unallocated suspense deposit"
        doc = {
            "id": fid,
            "statement_line_id": line_id,
            "deposit_date": dep_date,
            "bank_name": bank_name,
            "reference_number": ref_num,
            "reference": ref_num,
            "narration": narr,
            "amount": round(amt, 2),
            "amount_kobo": self._naira_to_kobo(amt),
            "status": "FLOATING",
            "notes": notes or "Booked to GL 2040 Floating Suspense",
            "booked_by": clean_off,
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("floating_suspense_deposits", str(fid), doc)
        self._post_journal_entry_with_cursor(
            None,
            entry_date=dep_date,
            source_module="FLOATING_SUSPENSE",
            source_reference=f"SUSP-{fid}",
            narration=f"Unallocated deposit booked to GL 2040 Suspense: {narr[:80]}",
            lines=[
                {"account_code": "1010", "entry_type": "DEBIT", "amount": round(amt, 2)},
                {"account_code": "2040", "entry_type": "CREDIT", "amount": round(amt, 2)},
            ],
            created_by=clean_off,
            approved_by=clean_off,
            status="CONFIRMED",
        )
        self.fs.set_doc("bank_statement_lines", str(line_id), {
            "match_status": "BOOKED_TO_SUSPENSE",
            "reconciliation_notes": notes or f"Booked to Floating Suspense ({ref_num})",
            "reconciled_by": clean_off,
            "reconciled_at": self._now_iso(),
        })
        if stmt_id is not None and stmt:
            self.fs.set_doc("bank_statements", str(stmt_id), {
                "reconciled_count": int(stmt.get("reconciled_count") or 0) + 1,
                "unreconciled_count": max(0, int(stmt.get("unreconciled_count") or 0) - 1),
                "updated_at": self._now_iso(),
            })
        return {"status": "success", "data": doc}

    def get_floating_suspense_deposits(self, status: Optional[str] = "FLOATING", **kwargs) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("floating_suspense_deposits", page_size=200)
        members = {str(m.get("id")): m for m in self.fs.list_collection("members", page_size=300)}
        out = []
        for r in rows:
            st = str(r.get("status") or "FLOATING").upper()
            if st == "UNALLOCATED":
                st = "FLOATING"
            elif st == "ALLOCATED":
                st = "CLAIMED"
            if status and str(status).upper() != "ALL" and st != str(status).upper():
                continue
            r["status"] = st
            r.setdefault("deposit_date", str(r.get("created_at") or "")[:10])
            r.setdefault("bank_name", "Polaris Bank Limited")
            r.setdefault("reference_number", r.get("reference") or f"SUSP-{r.get('id')}")
            cid = r.get("claimed_by_member_id") or r.get("allocated_member_id")
            if cid and str(cid) in members:
                cm = members[str(cid)]
                r.setdefault("claimed_by_name", f"{cm.get('first_name', '')} {cm.get('last_name', '')}".strip())
                r.setdefault("claimed_by_code", cm.get("member_code", ""))
            out.append(r)
        out.sort(key=lambda x: int(x.get("id") or 0), reverse=True)
        return out

    def allocate_floating_suspense_deposit(self, suspense_id: int, member_id: int, officer_id: Any = None, notes: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        clean_off = self._clean_officer_id(officer_id) or 1
        susp = self.fs.get_doc("floating_suspense_deposits", str(suspense_id))
        if not susp:
            raise ValueError("Suspense deposit not found.")
        if str(susp.get("status") or "").upper() not in ("FLOATING", "UNALLOCATED"):
            raise ValueError("This suspense deposit has already been claimed.")
        amt = float(susp.get("amount") or 0.0)
        ref = susp.get("reference_number") or susp.get("reference") or f"SUSP-{suspense_id}"
        res = self.distribute_payment_by_advice(
            member_id=member_id,
            total_amount=amt,
            payment_ref=f"ALLOC-{ref}",
            officer_id=clean_off,
            payment_date=str(susp.get("deposit_date") or self._now_iso()[:10])[:10],
            narration=notes or f"Claimed from GL 2040 Suspense ({ref})",
            idempotency_key=f"susp_{suspense_id}",
        )
        # Clear GL 2040 Suspense against 1010 (since distribute_payment_by_advice debited 1010)
        self._post_journal_entry_with_cursor(
            None,
            entry_date=str(susp.get("deposit_date") or self._now_iso()[:10])[:10],
            source_module="FLOATING_SUSPENSE_CLAIM",
            source_reference=f"SUSP-CLR-{suspense_id}",
            narration=f"Clear GL 2040 Suspense on allocation to Member #{member_id} ({ref})",
            lines=[
                {"account_code": "2040", "entry_type": "DEBIT", "amount": round(amt, 2)},
                {"account_code": "1010", "entry_type": "CREDIT", "amount": round(amt, 2)},
            ],
            created_by=clean_off,
            approved_by=clean_off,
            status="CONFIRMED",
        )
        m = self.fs.get_doc("members", str(member_id)) or {}
        self.fs.set_doc("floating_suspense_deposits", str(suspense_id), {
            "status": "CLAIMED",
            "claimed_by_member_id": member_id,
            "allocated_member_id": member_id,
            "claimed_by_name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
            "claimed_by_code": m.get("member_code", ""),
            "updated_at": self._now_iso(),
        })
        if susp.get("statement_line_id"):
            self.fs.set_doc("bank_statement_lines", str(susp["statement_line_id"]), {
                "match_status": "RECONCILED",
                "matched_member_id": member_id,
                "reconciled_by": clean_off,
                "reconciled_at": self._now_iso(),
            })
        return res

    # ── Chart of Accounts, Fee Rules & Journal Entries ────────────────────
    def create_chart_of_accounts_account(self, account_code: str, account_name: str, account_type: str, description: str = "", created_by_officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        code = str(account_code).strip()
        if self.fs.get_doc("chart_of_accounts", code):
            raise ValueError(f"GL account '{code}' already exists.")
        doc = {"account_code": code, "account_name": account_name.strip(), "account_type": account_type.upper(), "description": description, "is_active": True, "is_system_controlled": False}
        self.fs.set_doc("chart_of_accounts", code, doc)
        return {"status": "success", "data": doc}

    def create_ledger_fee_rule(self, rule_name: str, trigger_category: str, fee_gl_code: str, fee_value: float, **kwargs) -> Dict[str, Any]:
        rid = self.fs.next_seq("ledger_fee_rules")
        doc = {"id": rid, "rule_name": rule_name, "trigger_category": trigger_category, "fee_gl_code": fee_gl_code, "fee_value": float(fee_value), "is_active": True, **kwargs}
        self.fs.set_doc("ledger_fee_rules", str(rid), doc)
        return {"status": "success", "data": doc}

    def get_ledger_fee_rules(self, trigger_category: Optional[str] = None, active_only: bool = True, **kwargs) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("ledger_fee_rules", "is_active", True, limit=100) if active_only else self.fs.list_collection("ledger_fee_rules", page_size=100)
        if trigger_category:
            rows = [r for r in rows if r.get("trigger_category") == trigger_category]
        return rows

    def delete_ledger_fee_rule(self, rule_id: int) -> Dict[str, Any]:
        self.fs.set_doc("ledger_fee_rules", str(rule_id), {"is_active": False})
        return {"status": "success"}

    def _post_journal_entry_with_cursor(self, cursor, entry_date: str, source_module: str, source_reference: str, narration: str, lines: List[Dict[str, Any]], created_by: Any = None, status: str = "POSTED", approved_by: Any = None, supporting_doc_url: Optional[str] = None) -> Dict[str, Any]:
        debit_kobo = sum(self._naira_to_kobo(l["amount"]) for l in lines if str(l.get("entry_type")).upper() == "DEBIT")
        credit_kobo = sum(self._naira_to_kobo(l["amount"]) for l in lines if str(l.get("entry_type")).upper() == "CREDIT")
        if debit_kobo != credit_kobo or debit_kobo <= 0:
            raise ValueError("Journal entry must be balanced and non-zero.")
        je_id = self.fs.next_seq("journal_entries")
        norm_lines = [{**l, "amount_kobo": self._naira_to_kobo(l["amount"]), "amount": float(l["amount"])} for l in lines]
        doc = {
            "id": je_id,
            "entry_number": f"JE-{datetime.now(timezone.utc).year}-{je_id:05d}",
            "entry_date": entry_date,
            "source_module": source_module,
            "source_reference": source_reference,
            "narration": narration,
            "total_debit_kobo": debit_kobo,
            "total_credit_kobo": credit_kobo,
            "total_debit": self._kobo_to_naira(debit_kobo),
            "total_credit": self._kobo_to_naira(credit_kobo),
            "is_balanced": True,
            "status": status,
            "lines": norm_lines,
            "created_by": self._clean_officer_id(created_by),
            "approved_by": self._clean_officer_id(approved_by),
            "supporting_doc_url": supporting_doc_url,
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("journal_entries", str(je_id), doc)
        return doc

    def _reverse_journal_entry_with_cursor(self, cursor, source_reference: str, entry_date: str, narration: str, created_by: Any = None, source_module: str = "MANUAL_JOURNAL") -> Optional[Dict[str, Any]]:
        matches = self.fs.query_eq("journal_entries", "source_reference", source_reference, limit=1)
        if not matches:
            return None
        orig = matches[0]
        rev_lines = [{
            "account_code": l["account_code"],
            "entry_type": "CREDIT" if l["entry_type"] == "DEBIT" else "DEBIT",
            "amount": l["amount"],
        } for l in (orig.get("lines") or [])]
        return self._post_journal_entry_with_cursor(None, entry_date, source_module, f"REV-{source_reference}", narration, rev_lines, created_by=created_by)

    def submit_manual_journal_entry(self, entry_date: str, narration: str, lines: List[Dict[str, Any]], created_by: Any = None, supporting_doc_url: Optional[str] = None) -> Dict[str, Any]:
        doc = self._post_journal_entry_with_cursor(None, entry_date, "MANUAL_JOURNAL", f"MAN-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}", narration, lines, created_by=created_by, status="DRAFT", supporting_doc_url=supporting_doc_url)
        return {"status": "success", "data": doc}

    def approve_manual_journal_entry(self, entry_id: int, officer_id: Any = None, officer_role: str = "", action: str = "APPROVE", rejection_reason: str = "") -> Dict[str, Any]:
        je = self.fs.get_doc("journal_entries", str(entry_id))
        if not je:
            raise ValueError("Journal entry not found.")
        status = "POSTED" if action.upper() == "APPROVE" else "REJECTED"
        self.fs.set_doc("journal_entries", str(entry_id), {"status": status, "approved_by": self._clean_officer_id(officer_id), "rejection_reason": rejection_reason})
        return {"status": "success", "journal_status": status}

    def sync_transactions_to_general_ledger(self) -> Dict[str, Any]:
        return {"status": "success", "synced": 0, "detail": "Firestore postings write balanced GL entries atomically at source."}

    # ── Financial Statements & Executive Metrics ──────────────────────────
    def get_balance_sheet(self, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        tb = self.get_trial_balance(as_of_date=as_of_date)
        coa = self.get_chart_of_accounts()
        tb_map = {str(r["account_code"]): r for r in tb["rows"]}
        coa_map = {str(c["account_code"]): c for c in coa}
        assets, liabilities, equity = [], [], []
        tot_inc = 0.0
        tot_exp = 0.0
        for row in tb["rows"]:
            meta = coa_map.get(str(row["account_code"]), {})
            atype = str(meta.get("account_type", "")).upper()
            if atype == "INCOME":
                tot_inc += float(row["credit"] - row["debit"])
            elif atype == "EXPENSE":
                tot_exp += float(row["debit"] - row["credit"])
        for meta in sorted(coa, key=lambda c: str(c.get("account_code", ""))):
            code = str(meta.get("account_code", ""))
            atype = str(meta.get("account_type", "ASSET")).upper()
            if atype not in ("ASSET", "LIABILITY", "EQUITY"):
                continue
            row = tb_map.get(code, {"debit": 0.0, "credit": 0.0})
            net = round(row["debit"] - row["credit"], 2) if atype == "ASSET" else round(row["credit"] - row["debit"], 2)
            item = {"account_code": code, "account_name": meta.get("account_name", code), "balance": net}
            if atype == "ASSET":
                assets.append(item)
            elif atype == "LIABILITY":
                liabilities.append(item)
            elif atype == "EQUITY":
                equity.append(item)
        curr_surplus = round(tot_inc - tot_exp, 2)
        equity.append({
            "account_code": "SURPLUS_CURR",
            "account_name": "Current Operational Net Surplus / (Deficit)",
            "balance": curr_surplus,
        })
        tot_assets = round(sum(x["balance"] for x in assets), 2)
        tot_liab = round(sum(x["balance"] for x in liabilities), 2)
        tot_eq = round(sum(x["balance"] for x in equity), 2)
        tot_le = round(tot_liab + tot_eq, 2)
        diff = round(tot_assets - tot_le, 2)
        return {
            "as_of_date": as_of_date or tb.get("as_of_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "assets": assets,
            "liabilities": liabilities,
            "equity": equity,
            "total_assets": tot_assets,
            "total_liabilities": tot_liab,
            "total_equity": tot_eq,
            "total_liabilities_and_equity": tot_le,
            "difference": diff,
            "is_balanced": abs(diff) < 0.01,
        }

    def get_income_and_expenditure(self, date_from: Optional[str] = None, date_to: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        df = date_from or start_date
        dt = date_to or end_date
        tb = self.get_trial_balance(as_of_date=dt)
        coa = {c["account_code"]: c for c in self.get_chart_of_accounts()}
        income, expenses = [], []
        for row in tb["rows"]:
            meta = coa.get(row["account_code"], {})
            atype = meta.get("account_type")
            if atype == "INCOME":
                income.append({"account_code": row["account_code"], "account_name": meta.get("account_name", ""), "amount": round(row["credit"] - row["debit"], 2)})
            elif atype == "EXPENSE":
                expenses.append({"account_code": row["account_code"], "account_name": meta.get("account_name", ""), "amount": round(row["debit"] - row["credit"], 2)})
        tot_inc = round(sum(x["amount"] for x in income), 2)
        tot_exp = round(sum(x["amount"] for x in expenses), 2)
        net_surplus = round(tot_inc - tot_exp, 2)
        stat_res = round(max(0.0, net_surplus * 0.5), 2)
        dist_max = round(max(0.0, net_surplus - stat_res), 2)
        return {
            "period": {"start_date": df, "end_date": dt},
            "income_items": income,
            "expense_items": expenses,
            "income": income,
            "expenses": expenses,
            "total_income": tot_inc,
            "total_expenditure": tot_exp,
            "total_expenses": tot_exp,
            "net_surplus": net_surplus,
            "statutory_reserve_50pct": stat_res,
            "distributable_surplus_max": dist_max,
            "is_surplus": net_surplus >= 0,
        }

    def get_cash_flow_statement(self, date_from: Optional[str] = None, date_to: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        df = date_from or start_date
        dt = date_to or end_date
        tb = self.get_trial_balance(as_of_date=dt)
        cash_rows = [r for r in tb["rows"] if r["account_code"] in ("1010", "1020")]
        inflows = round(sum(r["debit"] for r in cash_rows), 2)
        outflows = round(sum(r["credit"] for r in cash_rows), 2)
        net = round(inflows - outflows, 2)
        op_acts = [{"activity": "Cooperative Cash & Bank Operations", "cash_in": inflows, "cash_out": outflows, "net": net}]
        return {
            "period": {"start_date": df, "end_date": dt},
            "opening_cash_balance": 0.0,
            "operating_activities": op_acts,
            "operating_net": net,
            "investing_activities": [],
            "investing_net": 0.0,
            "financing_activities": [],
            "financing_net": 0.0,
            "net_change_in_cash": net,
            "closing_cash_balance": net,
            "operating_inflows": inflows,
            "operating_outflows": outflows,
            "net_cash_flow": net,
        }

    def get_executive_metrics(self) -> Dict[str, Any]:
        members = self.fs.list_collection("members", page_size=500)
        savs = self.fs.list_collection("savings_accounts", page_size=500)
        shrs = self.fs.list_collection("share_accounts", page_size=500)
        wlfs = self.fs.list_collection("welfare_accounts", page_size=500)
        loans = self.fs.list_collection("loans", page_size=500)

        sav_kobo = sum(int(s.get("total_balance_kobo", self._naira_to_kobo(s.get("total_balance", 0)))) for s in savs)
        enc_kobo = sum(int(s.get("encumbered_balance_kobo", self._naira_to_kobo(s.get("encumbered_balance", 0)))) for s in savs)
        shr_kobo = sum(int(s.get("paid_up_amount_kobo", self._naira_to_kobo(s.get("paid_up_amount", 0)))) for s in shrs)
        shr_units = sum(int(s.get("units_held", 0)) for s in shrs)
        wlf_kobo = sum(self._naira_to_kobo(w.get("cumulative_contributions") or w.get("total_contributed") or 0) for w in wlfs)
        out_loan_kobo = sum(self._naira_to_kobo(l.get("outstanding_balance", 0)) for l in loans)
        tot_assets_kobo = sav_kobo + shr_kobo + wlf_kobo

        return {
            "society_name": "Wealthbridge Multipurpose Cooperative Society Limited",
            "official_email": "wealthbridge.coopsociety@gmail.com",
            "membership": {
                "total": len(members),
                "active": sum(1 for m in members if m.get("status") == "ACTIVE"),
                "pending_kyc": sum(1 for m in members if m.get("status") == "PENDING_KYC"),
            },
            "financial_pools": {
                "total_assets_under_management": self._kobo_to_naira(tot_assets_kobo),
                "ordinary_savings_balance": self._kobo_to_naira(sav_kobo),
                "encumbered_savings_collateral": self._kobo_to_naira(enc_kobo),
                "paid_up_share_equity": self._kobo_to_naira(shr_kobo),
                "total_share_units_held": shr_units,
                "welfare_solidarity_pool": self._kobo_to_naira(wlf_kobo),
                "polaris_bank_custody_estimate": self._kobo_to_naira(tot_assets_kobo - out_loan_kobo),
            },
            "loans": {
                "total_loans_count": len(loans),
                "current_outstanding_loan_balance": self._kobo_to_naira(out_loan_kobo),
            },
            "total_members": len(members),
            "active_members": sum(1 for m in members if m.get("status") == "ACTIVE"),
            "pending_kyc": sum(1 for m in members if m.get("status") == "PENDING_KYC"),
            "total_savings": self._kobo_to_naira(sav_kobo),
            "total_share_capital": self._kobo_to_naira(shr_kobo),
            "total_loans_count": len(loans),
        }

    def get_pending_executive_adjustments(self) -> List[Dict[str, Any]]:
        return self.fs.query_eq("executive_adjustment_requests", "status", "PENDING", limit=100)

    def review_executive_adjustment(self, request_id: int, officer_id: Any = None, action: str = "APPROVE", **kwargs) -> Dict[str, Any]:
        status = "APPROVED" if action.upper() == "APPROVE" else "REJECTED"
        self.fs.set_doc("executive_adjustment_requests", str(request_id), {"status": status, "reviewed_by": self._clean_officer_id(officer_id), "reviewed_at": self._now_iso()})
        return {"status": "success", "adjustment_status": status}
