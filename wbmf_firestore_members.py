"""
WEALTHBRIDGE — Firestore Members, Onboarding, KYC & RBAC Mixin
============================================================
Covers member registration, KYC dossier & 4-gate admission checklist,
admin member directory/CSV import-export, contact-change approvals,
registration payments, and admin/RBAC role management.
"""
import csv
import io
import os
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _initial_credential() -> str:
    """Returns a fresh per-entity temporary password for a member/admin.

    Always a strong random value so that no two accounts ever share a static,
    well-known default (e.g. the old shared 'Wealthbridge@2026'). Callers surface
    the value in the API response / credential email and force a change on first
    sign-in.
    """
    return secrets.token_urlsafe(12)


class FirestoreMembersMixin:
    """Mixin providing Member, KYC, Onboarding, and RBAC methods for WealthbridgeFirestoreDB."""

    def _safe_member(self, m: Dict[str, Any]) -> Dict[str, Any]:
        out = {k: v for k, v in m.items() if k != "password_hash"}
        out.setdefault("full_name", f"{m.get('first_name', '')} {m.get('last_name', '')}".strip())
        return out

    # ── Onboarding & KYC ──────────────────────────────────────────────────
    def register_new_member(self, data: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        payload = {**(data or {}), **kwargs}
        email = str(payload.get("email") or "").strip().lower()
        if not email:
            raise ValueError("Email address is required.")
        if self.fs.query_eq("members", "email", email, limit=1):
            raise ValueError(f"A member with email '{email}' already exists.")

        mid = self.fs.next_seq("members")
        year = datetime.now(timezone.utc).year
        mcode = str(payload.get("member_code") or f"WMC-{year}-{mid:03d}").upper()
        pw = payload.get("password") or _initial_credential()
        now_iso = self._now_iso()

        sponsor_phone_raw = str(payload.get("sponsor_phone") or "").strip()
        sponsor_mid = payload.get("referred_by_member_id") or payload.get("sponsor_member_id")
        sponsor_email = None
        if sponsor_phone_raw and not sponsor_mid:
            sp = self._find_sponsor_by_phone(sponsor_phone_raw)
            if not sp:
                raise ValueError("Sponsor phone number not found among existing members. Leave blank if you were not referred.")
            sponsor_mid = int(sp["id"])
            sponsor_email = sp.get("email")

        doc = {
            "id": mid,
            "member_code": mcode,
            "first_name": str(payload.get("first_name") or "").strip(),
            "last_name": str(payload.get("last_name") or "").strip(),
            "other_names": payload.get("other_names"),
            "email": email,
            "phone": str(payload.get("phone") or "").strip(),
            "password_hash": self._hash_password(pw),
            "gender": payload.get("gender") or "MALE",
            "marital_status": payload.get("marital_status") or "SINGLE",
            "date_of_birth": payload.get("date_of_birth"),
            "residential_address": payload.get("residential_address") or "",
            "identification_type": payload.get("identification_type") or "NIN",
            "identification_number": payload.get("identification_number") or "",
            "employment_status": payload.get("employment_status") or "SALARY_EARNER",
            "employer_or_business_name": payload.get("employer_or_business_name"),
            "contribution_tier": payload.get("contribution_tier") or "STANDARD",
            "preferred_monthly_savings": float(payload.get("preferred_monthly_savings") or 0.0),
            "dividend_payout_preference": payload.get("dividend_payout_preference") or "SAVINGS_CREDIT",
            "status": "PENDING_KYC",
            "must_change_password": True,
            "registration_fee_paid": False,
            "registration_verification_status": "UNPAID",
            "kyc_completion_percent": 40,
            "next_of_kin": payload.get("next_of_kin") or {},
            "referred_by_member_id": int(sponsor_mid) if sponsor_mid else None,
            "sponsor_member_id": int(sponsor_mid) if sponsor_mid else None,
            "sponsor_phone": sponsor_phone_raw or None,
            "admission_date": now_iso[:10],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("members", str(mid), doc)
        self.fs.set_doc("savings_accounts", str(mid), {"member_id": mid, "total_balance_kobo": 0, "total_balance": 0.0, "encumbered_balance_kobo": 0, "encumbered_balance": 0.0})
        self.fs.set_doc("share_accounts", str(mid), {"member_id": mid, "units_held": 0, "paid_up_amount_kobo": 0, "paid_up_amount": 0.0, "is_minimum_met": False, "benefits_qualified": False})
        self.fs.set_doc("welfare_accounts", str(mid), {"member_id": mid, "total_contributed_kobo": 0, "total_contributed": 0.0})
        return {"status": "success", "member_id": mid, "member_code": mcode, "default_password": pw, "sponsor_email": sponsor_email, "data": self._safe_member(doc)}

    def _find_sponsor_by_phone(self, phone_raw: str, exclude_member_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        digits = "".join(ch for ch in str(phone_raw or "") if ch.isdigit())
        if len(digits) < 7:
            return None
        tail10 = digits[-10:] if len(digits) >= 10 else digits
        for existing_m in self.fs.list_collection("members", page_size=500):
            if exclude_member_id is not None and int(existing_m.get("id") or 0) == int(exclude_member_id):
                continue
            ep = "".join(ch for ch in str(existing_m.get("phone") or "") if ch.isdigit())
            if ep and tail10 and (ep == digits or (len(ep) >= 10 and ep[-10:] == tail10)):
                return existing_m
        return None

    def verify_sponsor_phone(self, phone: str, exclude_member_id: Optional[int] = None) -> Dict[str, Any]:
        sp = self._find_sponsor_by_phone(phone, exclude_member_id=exclude_member_id)
        return {"matched": bool(sp)}

    def get_pending_members(self) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("members", "status", "PENDING_KYC", limit=200)
        return [self._safe_member(r) for r in rows]

    def get_applicant_dossier(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Applicant not found.")
        return {"member": self._safe_member(m), "checklist": self.get_member_admission_checklist(member_id)}

    def get_member_admission_checklist(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        kyc_eval = self.evaluate_compulsory_kyc(member_id)
        kyc_pct = int(m.get("kyc_completion_percent") or kyc_eval.get("kyc_completion_percent") or 0)
        threshold_met = kyc_pct >= 50

        g1_core = bool(m.get("first_name") and m.get("last_name") and (m.get("email") or m.get("phone")))
        g1_ok = g1_core and threshold_met
        g2_ok = bool(m.get("identification_number") or m.get("bvn")) or threshold_met
        g3_ok = bool(m.get("registration_fee_paid") or str(m.get("registration_verification_status") or "").upper() == "CONFIRMED")
        g4_ok = bool(m.get("next_of_kin_name")) or threshold_met

        full_name = str(m.get("full_name") or f"{m.get('first_name', '')} {m.get('last_name', '')}").strip()
        return {
            "member_id": member_id,
            "member_code": m.get("member_code") or f"WMC-PENDING-{member_id}",
            "full_name": full_name,
            "tier": str(m.get("contribution_tier") or "STANDARD").upper(),
            "kyc_completion_percent": kyc_pct,
            "gate_1_biodata": g1_ok,
            "gate_2_kyc_docs": g2_ok,
            "gate_3_registration_fee": g3_ok,
            "gate_4_executive_approval": m.get("status") == "ACTIVE",
            "ready_for_approval": g1_ok and g3_ok,
            "all_satisfied": g1_ok and g2_ok and g3_ok and g4_ok,
            "gates": {
                "biodata": {
                    "satisfied": g1_ok,
                    "summary": f"KYC at {kyc_pct}% (≥50% threshold {'met' if g1_ok else 'not yet met'})",
                },
                "identity": {
                    "satisfied": g2_ok,
                    "summary": (
                        f"ID recorded ({m.get('identification_number') or m.get('bvn')})"
                        if (m.get("identification_number") or m.get("bvn"))
                        else ("Admissible under ≥50% KYC gateway (complete ID post-admission)" if threshold_met else "NIN/BVN or ≥50% KYC required")
                    ),
                },
                "registration_fee": {
                    "satisfied": g3_ok,
                    "summary": "Registration fee confirmed" if g3_ok else "Awaiting registration fee confirmation (or Chairman Override)",
                    "details": {
                        "receipt_url": m.get("registration_receipt_url"),
                        "payment_reference": m.get("registration_payment_reference"),
                        "payment_date": m.get("registration_payment_date"),
                    },
                },
                "compliance": {
                    "satisfied": g4_ok,
                    "summary": (
                        f"Next of Kin: {m.get('next_of_kin_name')}"
                        if m.get("next_of_kin_name")
                        else ("Admissible under ≥50% KYC gateway (complete NOK post-admission)" if threshold_met else "Next of Kin or ≥50% KYC required")
                    ),
                },
            },
        }

    def evaluate_compulsory_kyc(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        required = ("first_name", "last_name", "email", "phone", "residential_address", "identification_number")
        missing = [f for f in required if not m.get(f)]
        calc_pct = int(((len(required) - len(missing)) / len(required)) * 100)
        pct = max(int(m.get("kyc_completion_percent") or 0), calc_pct)
        if pct != int(m.get("kyc_completion_percent") or 0):
            self.fs.set_doc("members", str(member_id), {"kyc_completion_percent": pct, "updated_at": self._now_iso()})
        return {"member_id": member_id, "kyc_completion_percent": pct, "missing_fields": missing, "is_complete": len(missing) == 0}

    def approve_member_kyc(self, member_id: int, officer_id: Any = None, chairman_override: bool = False, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        kyc_eval = self.evaluate_compulsory_kyc(member_id)
        kyc_pct = int(m.get("kyc_completion_percent") or kyc_eval.get("kyc_completion_percent") or 0)
        if kyc_pct < 50 and not chairman_override:
            raise ValueError(f"Member KYC completion is {kyc_pct}%. At least 50% KYC is required for Secretariat admission (or use Chairman Override).")
        reg_paid = bool(m.get("registration_fee_paid") or str(m.get("registration_verification_status") or "").upper() == "CONFIRMED")
        if not reg_paid and not chairman_override:
            raise ValueError("Registration fee must be confirmed before admission (or use Chairman Override).")
        now_iso = self._now_iso()
        self.fs.set_doc("members", str(member_id), {
            "status": "ACTIVE",
            "kyc_completion_percent": max(kyc_pct, 50),
            "approved_by": officer_id,
            "admission_date": m.get("admission_date") or now_iso[:10],
            "updated_at": now_iso,
        })
        ref_mid = m.get("referred_by_member_id") or m.get("sponsor_member_id")
        if ref_mid and hasattr(self, "record_toc_point_event"):
            try:
                self.record_toc_point_event(int(ref_mid), "verified_referral", str(member_id), f"Referred member {m.get('member_code') or member_id} activated")
            except Exception:
                pass
        return {"status": "success", "member_id": member_id, "membership_status": "ACTIVE", "message": f"Member admitted at {kyc_pct}% KYC."}

    def reject_member_kyc(self, member_id: int, reason: str = "", officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        self.fs.set_doc("members", str(member_id), {"status": "SUSPENDED", "rejection_reason": reason, "rejected_by": officer_id, "updated_at": self._now_iso()})
        return {"status": "success", "member_id": member_id, "membership_status": "SUSPENDED"}

    # ── Admin Member Management & Bulk Import/Export ──────────────────────
    def admin_add_member(self, data: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        res = self.register_new_member(data, **kwargs)
        self.fs.set_doc("members", str(res["member_id"]), {"status": "ACTIVE", "registration_fee_paid": True, "registration_verification_status": "CONFIRMED"})
        res["data"]["status"] = "ACTIVE"
        return res

    def admin_update_member_biodata(self, member_id: int, updates: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        patch = {**(updates or {}), **kwargs}
        patch.pop("password_hash", None)
        patch.pop("id", None)
        patch["updated_at"] = self._now_iso()
        self.fs.set_doc("members", str(member_id), patch)
        m.update(patch)
        return {"status": "success", "data": self._safe_member(m)}

    def correct_member_admission_date(self, member_id: int, new_admission_date: str,
                                      officer_id: Any = None, officer_name: str = "",
                                      officer_role: str = "", reason: str = "", **kwargs) -> Dict[str, Any]:
        """Secretariat correction: sets a member's admission (join) date so that
        compulsory dues accrue from the correct month (bylaw: dues start the month a
        member joined). The before/after values are written to the audit trail."""
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        nd = str(new_admission_date or "").strip()
        if len(nd) < 10 or nd[4] != "-" or nd[7] != "-":
            raise ValueError("admission_date must be in YYYY-MM-DD format.")
        try:
            datetime(int(nd[:4]), int(nd[5:7]), int(nd[8:10]))
        except Exception:
            raise ValueError("admission_date is not a valid calendar date.")
        old = str(m.get("admission_date") or m.get("created_at") or "")[:10]
        patch = {"admission_date": nd, "updated_at": self._now_iso()}
        self.fs.set_doc("members", str(member_id), patch)
        m.update(patch)
        try:
            self.log_audit_event(
                user_id=officer_id,
                actor_name=officer_name or str(officer_id or "Secretariat"),
                actor_role=officer_role or "SECRETARIAT",
                action="CORRECT_ADMISSION_DATE",
                resource_type="members",
                resource_id=str(member_id),
                details_before={"admission_date": old},
                details_after={"admission_date": nd, "reason": reason},
            )
        except Exception:
            pass
        return {
            "status": "success",
            "member_id": member_id,
            "previous_admission_date": old,
            "admission_date": nd,
            "data": self._safe_member(m),
        }

    def admin_reset_member_password(self, member_id: int, reset_by: Any = None, new_password: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        pw = str(new_password).strip() if new_password and str(new_password).strip() else _initial_credential()
        self.fs.set_doc("members", str(member_id), {
            "password_hash": self._hash_password(pw),
            "must_change_password": True,
            "reset_by": reset_by,
            "updated_at": self._now_iso(),
        })

        member_email = str(m.get("email") or "").strip()
        full_name = str(m.get("full_name") or "").strip() or f"{m.get('first_name', '')} {m.get('last_name', '')}".strip() or "Member"
        member_code = str(m.get("member_code") or f"WMC-{member_id}")
        email_sent = False
        if member_email:
            try:
                from email_service import dispatch_credentials_email
                email_sent = bool(dispatch_credentials_email(
                    db=self,
                    email=member_email,
                    full_name=full_name,
                    member_code=member_code,
                    password=pw,
                    reason="reset",
                ))
            except Exception:
                email_sent = False

        return {
            "status": "success",
            "default_password": pw,
            "email_sent": email_sent,
            "message": f"Password reset to a new temporary credential{' and emailed to ' + member_email if email_sent else ''}; member must change it on next login.",
        }

    def admin_get_member_full(self, member_id: int, viewer_roles: Optional[List[str]] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        stmt = self.get_member_statement(member_id)
        return {**self._safe_member(m), "statement": stmt}

    def bulk_import_members(self, cooperator_rows: List[Dict[str, Any]], admin_id: Any = None) -> Dict[str, Any]:
        imported, skipped, issued = 0, [], []
        for row in cooperator_rows or []:
            try:
                res = self.admin_add_member(row)
                imported += 1
                if res.get("default_password"):
                    issued.append({
                        "email": row.get("email"),
                        "member_code": res.get("member_code"),
                        "default_password": res.get("default_password"),
                    })
            except Exception as exc:
                skipped.append({"email": row.get("email"), "reason": str(exc)})
        return {
            "status": "success",
            "imported_count": imported,
            "skipped_count": len(skipped),
            "skipped": skipped,
            "issued_credentials": issued,
        }

    def export_members_directory_csv(self) -> str:
        members = self.list_members()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["ID", "Member Code", "First Name", "Last Name", "Email", "Phone", "Tier", "Status"])
        for m in members:
            writer.writerow([m.get("id"), m.get("member_code"), m.get("first_name"), m.get("last_name"), m.get("email"), m.get("phone"), m.get("contribution_tier"), m.get("status")])
        return buf.getvalue()

    # ── Contact Changes, Registration Fees & Preferences ──────────────────
    def get_pending_contact_changes(self) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("members", page_size=300)
        pending = []
        for r in rows:
            st = str(r.get("contact_change_status") or "").upper()
            if st not in ("PENDING", "PENDING_APPROVAL"):
                continue
            pending.append({
                "id": r.get("id"),
                "member_code": r.get("member_code", ""),
                "full_name": f"{r.get('first_name', '')} {r.get('last_name', '')}".strip(),
                "current_email": r.get("email"),
                "pending_email": r.get("pending_email"),
                "current_phone": r.get("phone"),
                "pending_phone": r.get("pending_phone"),
                "current_address": r.get("residential_address"),
                "pending_address": r.get("pending_address"),
                "current_bank_name": r.get("bank_name"),
                "pending_bank_name": r.get("pending_bank_name"),
                "current_bank_account_number": r.get("bank_account_number"),
                "pending_bank_account_number": r.get("pending_bank_account_number"),
                "current_bank_account_name": r.get("bank_account_name"),
                "pending_bank_account_name": r.get("pending_bank_account_name"),
                "contact_change_requested_at": r.get("contact_change_requested_at") or r.get("updated_at"),
                "approvals_recorded": r.get("contact_change_approvals") or [],
            })
        return pending

    def approve_contact_change(self, member_id: int, officer_id: Any = None, officer_roles: Optional[List[str]] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m or str(m.get("contact_change_status") or "").upper() not in ("PENDING", "PENDING_APPROVAL"):
            raise ValueError("No pending sensitive data / contact change request found for this member.")
        allowed_roles = {"PRESIDENT", "GENERAL_SECRETARY"}
        roles = {str(r).strip().upper() for r in (officer_roles or [])}
        approver_roles = allowed_roles.intersection(roles)
        if not approver_roles:
            raise ValueError("Only the President or General Secretary may approve sensitive contact/bank changes.")

        portfolio = "PRESIDENT" if "PRESIDENT" in approver_roles else "GENERAL_SECRETARY"
        recorded = {str(x).upper() for x in (m.get("contact_change_approvals") or [])}
        recorded.add(portfolio)
        if recorded != allowed_roles:
            remaining = sorted(allowed_roles - recorded)[0].replace("_", " ").title()
            self.fs.set_doc("members", str(member_id), {
                "contact_change_approvals": sorted(recorded),
                "updated_at": self._now_iso(),
            })
            return {
                "status": "PENDING_SECOND_APPROVAL",
                "message": f"First approval recorded ({portfolio.replace('_', ' ').title()}). Approval from the {remaining} is still required.",
            }

        patch: Dict[str, Any] = {
            "contact_change_status": "APPROVED",
            "contact_change_approvals": [],
            "contact_change_reviewed_by": officer_id,
            "contact_change_reviewed_at": self._now_iso(),
            "updated_at": self._now_iso(),
        }
        for live_key, pending_key in (
            ("email", "pending_email"),
            ("phone", "pending_phone"),
            ("residential_address", "pending_address"),
            ("bank_name", "pending_bank_name"),
            ("bank_account_number", "pending_bank_account_number"),
            ("bank_account_name", "pending_bank_account_name"),
        ):
            if m.get(pending_key):
                val = str(m[pending_key]).strip()
                patch[live_key] = val.lower() if live_key == "email" else val
                patch[pending_key] = None
        self.fs.set_doc("members", str(member_id), patch)
        return {
            "status": "SUCCESS",
            "message": f"Sensitive data modification for {m.get('first_name', '')} {m.get('last_name', '')} ({m.get('member_code', '')}) approved and live.",
        }

    def reject_contact_change(self, member_id: int, officer_id: Any = None, reason: str = "", **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("members", str(member_id), {
            "contact_change_status": "REJECTED",
            "contact_change_approvals": [],
            "pending_email": None,
            "pending_phone": None,
            "pending_address": None,
            "pending_bank_name": None,
            "pending_bank_account_number": None,
            "pending_bank_account_name": None,
            "contact_change_reviewed_by": officer_id,
            "contact_change_reviewed_at": self._now_iso(),
            "updated_at": self._now_iso(),
        })
        return {"status": "SUCCESS", "message": f"Modification request rejected. Reason: {reason or 'Failed verification.'}"}

    def upload_registration_receipt(self, member_id: int, receipt_url: str, payment_reference: str = "", **kwargs) -> Dict[str, Any]:
        reg_doc = {
            "registration_receipt_url": receipt_url,
            "registration_payment_reference": payment_reference,
            "registration_verification_status": "RECEIPT_UPLOADED",
            "updated_at": self._now_iso(),
        }
        if kwargs.get("bank_name"):
            reg_doc["registration_bank_name"] = str(kwargs["bank_name"]).strip()
        self.fs.set_doc("members", str(member_id), reg_doc)
        return {"status": "success", "registration_verification_status": "RECEIPT_UPLOADED"}

    def verify_registration_payment(self, member_id: int, admin_id: Any = None, action: str = None, notes: str = None, officer_id: Any = None, approved: Optional[bool] = None, **kwargs) -> Dict[str, Any]:
        # Accept both calling conventions:
        #   SQL-style:       verify_registration_payment(member_id, admin_id, action="APPROVE"/"REJECT", notes)
        #   Firestore-style: verify_registration_payment(member_id, officer_id=..., approved=True/False)
        if approved is None:
            approved = str(action or "APPROVE").strip().upper() not in ("REJECT", "REJECTED", "DECLINE", "DENY")
        eff_officer = officer_id if officer_id is not None else admin_id
        patch = {
            "registration_fee_paid": bool(approved),
            "registration_verification_status": "CONFIRMED" if approved else "REJECTED",
            "registration_verified_by": eff_officer,
            "registration_paid_at": self._now_iso() if approved else None,
            "updated_at": self._now_iso(),
        }
        self.fs.set_doc("members", str(member_id), patch)
        return {"status": "success", "member_id": member_id, **patch}

    def get_pending_registration_payments(self) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("members", "registration_verification_status", "RECEIPT_UPLOADED", limit=100)
        return [self._safe_member(r) for r in rows]

    def get_registration_payment_status(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id)) or {}
        is_active = (m.get("status") == "ACTIVE")
        reg_status = m.get("registration_verification_status")
        reg_paid = bool(
            m.get("registration_fee_paid", False)
            or (is_active and reg_status not in ("UNPAID", "REJECTED", "RECEIPT_UPLOADED"))
        )
        return {
            "member_id": member_id,
            "registration_fee_paid": reg_paid,
            "registration_verification_status": reg_status or ("CONFIRMED" if reg_paid else "UNPAID"),
            "registration_receipt_url": m.get("registration_receipt_url"),
        }

    def confirm_squad_registration_payment(self, member_id: int, reference: str = "", **kwargs) -> Dict[str, Any]:
        return self.verify_registration_payment(member_id, officer_id=0, approved=True, payment_reference=reference)

    def update_member_preferred_savings(self, member_id: int, preferred_amount: float = 0.0, updated_by: Any = None, amount: Optional[float] = None, **kwargs) -> Dict[str, Any]:
        val = max(0.0, float((amount if amount is not None else preferred_amount) or 0.0))
        self.fs.set_doc("members", str(member_id), {"preferred_monthly_savings": val, "updated_at": self._now_iso()})
        return {"status": "success", "preferred_monthly_savings": val}

    def update_member_dividend_payout_preference(self, member_id: int, payout_preference: str = "", preference: str = "", **kwargs) -> Dict[str, Any]:
        pref = payout_preference or preference
        self.fs.set_doc("members", str(member_id), {"dividend_payout_preference": pref, "updated_at": self._now_iso()})
        return {"status": "success", "dividend_payout_preference": pref}

    def get_active_signatories(self) -> List[Dict[str, Any]]:
        return self.fs.query_eq("admin_users", "is_active", True, limit=25)

    def get_compulsory_dues(self, active_only: bool = True, **kwargs) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("administrative_ledgers", page_size=100)
        if active_only:
            rows = [r for r in rows if str(r.get("status", "ACTIVE")).upper() == "ACTIVE"]
        accts = self.fs.list_collection("member_administrative_accounts", page_size=500)
        for r in rows:
            lid = r.get("id")
            sub = [a for a in accts if str(a.get("ledger_id")) == str(lid)]
            tb = round(sum(float(a.get("total_billed") or 0.0) for a in sub), 2)
            tc = round(sum(float(a.get("total_paid") or 0.0) for a in sub), 2)
            r["enrolled_members_count"] = len(sub)
            r["total_billed_sum"] = tb
            r["total_collected_sum"] = tc
            r["total_arrears_sum"] = round(max(0.0, tb - tc), 2)
        if not rows:
            rows = self.fs.list_collection("compulsory_dues", page_size=50)
        return rows

    def update_compulsory_due(self, due_id: Any, amount: float, **kwargs) -> Dict[str, Any]:
        doc = {"id": due_id, "amount": float(amount), "amount_kobo": self._naira_to_kobo(amount), "updated_at": self._now_iso(), **kwargs}
        self.fs.set_doc("compulsory_dues", str(due_id), doc)
        return {"status": "success", "data": doc}

    # ── Admin Users & RBAC Roles ──────────────────────────────────────────
    def create_admin_user(self, creator_admin_id: Any = None, username: str = "", email: str = "", full_name: str = "", role: str = "ADMIN", password: str = None, linked_member_id: Optional[int] = None, extra_permissions: Optional[List[str]] = None, permissions: Optional[List[str]] = None, created_by: Any = None, **kwargs) -> Dict[str, Any]:
        uname = username.strip().lower()
        if self.fs.query_eq("admin_users", "username", uname, limit=1):
            raise ValueError(f"Username '{uname}' already exists.")
        password = password or _initial_credential()
        aid = self.fs.next_seq("admin_users")
        doc = {
            "id": aid,
            "username": uname,
            "email": email.strip().lower(),
            "full_name": full_name.strip(),
            "role": role,
            "password_hash": self._hash_password(password),
            "is_active": True,
            "must_change_password": True,
            "linked_member_id": linked_member_id,
            "permissions": extra_permissions or permissions or [],
            "created_by_admin_id": creator_admin_id or created_by,
            "created_at": self._now_iso(),
        }
        self.fs.set_doc("admin_users", str(aid), doc)
        return {"status": "success", "default_password": password, "data": {k: v for k, v in doc.items() if k != "password_hash"}}

    def update_admin_user(self, actor_admin_id: Any = None, target_admin_id: Any = None,
                          admin_id: Any = None, updates: Dict[str, Any] = None, **kwargs) -> Dict[str, Any]:
        tid = target_admin_id if target_admin_id is not None else (admin_id if admin_id is not None else actor_admin_id)
        patch = {**(updates or {}), **kwargs}
        patch.pop("password_hash", None)
        if "extra_permissions" in patch:
            ep = patch.pop("extra_permissions")
            if ep is not None:
                patch["permissions"] = list(ep)
        patch = {k: v for k, v in patch.items() if v is not None}
        patch["updated_at"] = self._now_iso()
        self.fs.set_doc("admin_users", str(tid), patch)
        return {"status": "success"}

    def delete_admin_user(self, actor_admin_id: Any = None, target_admin_id: Any = None, admin_id: Any = None, **kwargs) -> Dict[str, Any]:
        tid = target_admin_id if target_admin_id is not None else (admin_id if admin_id is not None else actor_admin_id)
        self.fs.set_doc("admin_users", str(tid), {"is_active": False, "updated_at": self._now_iso()})
        return {"status": "success"}

    def reset_admin_password(self, actor_admin_id: Any = None, target_admin_id: Any = None, new_password: str = None, admin_id: Any = None, **kwargs) -> Dict[str, Any]:
        tid = target_admin_id if target_admin_id is not None else (admin_id if admin_id is not None else actor_admin_id)
        new_password = new_password or _initial_credential()
        self.fs.set_doc("admin_users", str(tid), {"password_hash": self._hash_password(new_password), "must_change_password": True})
        return {"status": "success", "default_password": new_password}

    def link_member_to_admin(self, admin_id: int, member_code_or_id: Any = None, member_password: str = "", member_id: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        mid = member_id if member_id is not None else member_code_or_id
        self.fs.set_doc("admin_users", str(admin_id), {"linked_member_id": mid})
        return {"status": "success"}

    def unlink_member_from_admin(self, admin_id: int, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("admin_users", str(admin_id), {"linked_member_id": None})
        return {"status": "success"}

    def switch_admin_to_member_session(self, admin_id: int, **kwargs) -> Dict[str, Any]:
        au = self.fs.get_doc("admin_users", str(admin_id))
        if not au or not au.get("linked_member_id"):
            raise ValueError("No linked member account found for this executive.")
        return self.get_member_authorization_context(int(au["linked_member_id"]))

    def get_all_roles(self, **kwargs) -> List[Dict[str, Any]]:
        return self.fs.list_collection("roles", page_size=100)

    def get_all_permissions(self, **kwargs) -> List[Dict[str, Any]]:
        return self.fs.list_collection("permissions", page_size=200)

    def create_custom_role(self, role_code: str = "", role_name: str = "", description: str = "", permission_keys: Optional[List[str]] = None, created_by: Any = None, name: str = "", permissions: Optional[List[str]] = None, **kwargs) -> Dict[str, Any]:
        rid = self.fs.next_seq("roles")
        rname = (role_name or name or role_code).strip().upper()
        doc = {"id": rid, "role_code": role_code or rname, "role_name": rname, "name": rname, "description": description, "permissions": permission_keys or permissions or [], "created_by": created_by, "created_at": self._now_iso()}
        self.fs.set_doc("roles", str(rid), doc)
        return {"status": "success", "data": doc}

    def update_custom_role(self, role_id: int, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("roles", str(role_id), {**kwargs, "updated_at": self._now_iso()})
        return {"status": "success"}

    def delete_custom_role(self, role_id: int, deleted_by: Any = None, **kwargs) -> Dict[str, Any]:
        self.fs.set_doc("roles", str(role_id), {"is_active": False, "deleted_by": deleted_by})
        return {"status": "success"}

    def update_role_permissions(self, role_id: int, permission_keys: Optional[List[str]] = None, updated_by: Any = None, permissions: Optional[List[str]] = None, **kwargs) -> Dict[str, Any]:
        perms = list(permission_keys if permission_keys is not None else (permissions or []))
        self.fs.set_doc("roles", str(role_id), {"permissions": perms, "updated_by": updated_by})
        return {"status": "success"}

    def get_member_roles(self, member_id: int, **kwargs) -> List[Dict[str, Any]]:
        m = self.fs.get_doc("members", str(member_id)) or {}
        raw_roles = m.get("roles") or []
        role_docs = self.fs.list_collection("roles", page_size=100)
        by_id: Dict[str, Dict[str, Any]] = {}
        by_key: Dict[str, Dict[str, Any]] = {}
        for r in role_docs:
            if r.get("id") is not None:
                by_id[str(r["id"])] = r
            for field in ("role_code", "role_name"):
                val = str(r.get(field) or "").strip().upper()
                if val:
                    by_key[val] = r
                    by_key[val.replace("_", " ")] = r
                    by_key[val.replace(" ", "_")] = r

        result: List[Dict[str, Any]] = []
        seen_ids = set()
        for rr in raw_roles:
            key = str(rr).strip()
            ukey = key.upper()
            if not key or ukey == "MEMBER":
                continue
            r = by_id.get(key) or by_key.get(ukey) or by_key.get(ukey.replace("_", " "))
            if r and r.get("id") is not None:
                rid = int(r["id"])
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
                result.append({
                    "id": rid,
                    "role_code": r.get("role_code", ""),
                    "role_name": r.get("role_name", ""),
                    "description": r.get("description", ""),
                    "is_system_role": bool(r.get("is_system_role", True)),
                    "assigned_at": str(r.get("assigned_at") or ""),
                })
        return result

    def assign_role_to_member(self, member_id: int, role_id: Any = None, assigned_by: Any = None, role_name: str = "", **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        role = self.fs.get_doc("roles", str(role_id)) if role_id is not None else None
        rlabel = str(role["id"]) if (role and role.get("id") is not None) else str(role_name or role_id).strip().upper()
        raw_roles = [str(r).strip() for r in (m.get("roles") or ["MEMBER"]) if str(r).strip()]
        if "MEMBER" not in [r.upper() for r in raw_roles]:
            raw_roles.append("MEMBER")
        if rlabel not in raw_roles:
            raw_roles.append(rlabel)
        self.fs.set_doc("members", str(member_id), {"roles": raw_roles})
        return {
            "status": "SUCCESS",
            "member_id": member_id,
            "role_id": int(role["id"]) if (role and role.get("id") is not None) else role_id,
            "role_code": (role or {}).get("role_code", ""),
            "role_name": (role or {}).get("role_name", rlabel),
            "roles": raw_roles,
            "message": f"Role '{(role or {}).get('role_name', rlabel)}' assigned successfully.",
        }

    def revoke_role_from_member(self, member_id: int, role_id: Any = None, revoked_by: Any = None, role_name: str = "", **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id)) or {}
        role = self.fs.get_doc("roles", str(role_id)) if role_id is not None else None
        targets = set()
        for candidate in (
            role_id,
            role_name,
            (role or {}).get("id"),
            (role or {}).get("role_code"),
            (role or {}).get("role_name"),
        ):
            if candidate is not None and str(candidate).strip():
                u = str(candidate).strip().upper()
                targets.add(u)
                targets.add(u.replace("_", " "))
                targets.add(u.replace(" ", "_"))

        kept = []
        for r in (m.get("roles") or ["MEMBER"]):
            u = str(r).strip().upper()
            if not u or u in targets or u.replace("_", " ") in targets:
                continue
            kept.append(str(r).strip())
        if "MEMBER" not in [r.upper() for r in kept]:
            kept.append("MEMBER")
        self.fs.set_doc("members", str(member_id), {"roles": kept})
        return {
            "status": "SUCCESS",
            "message": "Role assignment revoked successfully.",
            "roles": kept,
        }

    def submit_member_dispute(
        self,
        member_id: int,
        category: str,
        subject: str,
        description: str,
        reference_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        did = self.fs.next_seq("member_disputes")
        now_iso = self._now_iso()
        ref = f"DSP-{now_iso[:4]}-{did:04d}"
        full_name = str(m.get("full_name") or f"{m.get('first_name') or ''} {m.get('last_name') or ''}").strip()
        doc = {
            "id": did,
            "dispute_ref": ref,
            "member_id": int(member_id),
            "member_code": m.get("member_code") or f"ID-{member_id}",
            "member_name": full_name or f"Member #{member_id}",
            "member_email": m.get("email") or "",
            "member_phone": m.get("phone") or "",
            "category": str(category or "OTHER").strip().upper(),
            "subject": str(subject).strip(),
            "description": str(description).strip(),
            "reference_code": str(reference_code or "").strip() or None,
            "status": "OPEN",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("member_disputes", str(did), doc)
        return doc

    def get_member_disputes(self, member_id: int) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("member_disputes", "member_id", int(member_id), limit=50)
        rows.sort(key=lambda x: int(x.get("id") or 0), reverse=True)
        return rows
