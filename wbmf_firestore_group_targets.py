"""
WEALTHBRIDGE — Firestore Group Target Savings Mixin
=================================================
Covers collaborative Group Target Savings with:
- Minimum 5 accepted members before President (Chairman) approval
- Shareable join links & optional "Open to Cooperative Members" discovery
- In-app & email notifications for invites, approvals, and join requests
- Per-member contribution tracking & Payment Advice integration
- Individual 10% early-exit penalty (member's own share only) & maturity payout
"""
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class FirestoreGroupTargetsMixin:
    """Mixin providing Group Target Savings lifecycle and accounting methods."""

    MIN_GROUP_MEMBERS = 5

    def _notify_group_target_event(
        self,
        *,
        recipient_type: str,
        title: str,
        message: str,
        recipient_id: Any = None,
        target_roles: Optional[List[str]] = None,
        severity: str = "INFO",
        reference_id: Optional[str] = None,
        action_route: str = "/#/targets",
    ) -> None:
        """Dispatches both in-app notification and email notification safely."""
        try:
            self.create_notification(
                recipient_type=recipient_type,
                recipient_id=recipient_id,
                target_roles=target_roles,
                category="SAVINGS",
                title=title,
                message=message,
                severity=severity,
                reference_type="GROUP_TARGET_SAVINGS",
                reference_id=reference_id,
                action_route=action_route,
            )
        except Exception:
            pass
        try:
            from email_service import dispatch_notification_email
            dispatch_notification_email(
                db=self,
                recipient_type=recipient_type,
                recipient_id=recipient_id,
                target_roles=target_roles,
                category="SAVINGS",
                title=title,
                message=message,
                severity=severity,
                action_route=action_route,
            )
        except Exception:
            pass

    def _group_member_doc_id(self, group_id: int, member_id: int) -> str:
        return f"{int(group_id)}__{int(member_id)}"

    def _member_display_name(self, member_id: int) -> str:
        m = self.fs.get_doc("members", str(int(member_id)))
        if not m:
            return f"Member #{member_id}"
        fname = str(m.get("full_name") or "").strip() or f"{m.get('first_name') or ''} {m.get('last_name') or ''}".strip()
        return fname or str(m.get("member_code") or f"Member #{member_id}")

    def _get_group_members_list(self, group_id: int) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("group_target_members", "group_id", int(group_id), limit=200)
        rows.sort(key=lambda r: (0 if r.get("role") == "CREATOR" else 1, str(r.get("invited_at") or "")))
        return rows

    def _recompute_group_accepted_count(self, group_id: int) -> Dict[str, Any]:
        grp = self.fs.get_doc("group_target_savings", str(int(group_id)))
        if not grp:
            raise ValueError("Group target savings not found.")
        members = self._get_group_members_list(group_id)
        accepted = [m for m in members if str(m.get("status") or "").upper() == "ACCEPTED"]
        cnt = len(accepted)
        grp["accepted_count"] = cnt
        grp["updated_at"] = self._now_iso()
        min_req = int(grp.get("min_members") or self.MIN_GROUP_MEMBERS)
        moved_to_pending = False
        if str(grp.get("status") or "").upper() == "FORMING" and cnt >= min_req:
            grp["status"] = "PENDING_ADMIN_APPROVAL"
            grp["submitted_for_approval_at"] = grp["updated_at"]
            moved_to_pending = True
        self.fs.set_doc("group_target_savings", str(int(group_id)), grp)
        if moved_to_pending:
            self._notify_group_target_event(
                recipient_type="ADMIN",
                target_roles=["PRESIDENT", "SUPER_ADMIN"],
                title="Group Target Savings Ready for Approval",
                message=(
                    f"Group Target '{grp.get('title')}' created by {grp.get('creator_name')} "
                    f"has reached {cnt} accepted members and requires Chairman approval."
                ),
                severity="INFO",
                reference_id=str(group_id),
                action_route="/#/exec-targets",
            )
            self._notify_group_target_event(
                recipient_type="MEMBER",
                recipient_id=int(grp["creator_member_id"]),
                title="Group Target Submitted for Chairman Approval",
                message=(
                    f"Your Group Target '{grp.get('title')}' has reached {cnt} accepted members "
                    f"and has been forwarded to the President (Chairman) for approval."
                ),
                severity="SUCCESS",
                reference_id=str(group_id),
                action_route="/#/targets",
            )
        return grp

    def _hydrate_group_target(self, grp: Dict[str, Any], viewer_member_id: Optional[int] = None) -> Dict[str, Any]:
        gid = int(grp["id"])
        members = self._get_group_members_list(gid)
        my_row = next((m for m in members if viewer_member_id is not None and int(m.get("member_id", -1)) == int(viewer_member_id)), None)
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        is_matured = bool(grp.get("maturity_date") and str(grp["maturity_date"]) <= today_str)
        if str(grp.get("status") or "").upper() == "ACTIVE" and is_matured:
            grp["status"] = "MATURED"
            grp["updated_at"] = self._now_iso()
            try:
                self.fs.set_doc("group_target_savings", str(gid), grp)
            except Exception:
                pass
        return {
            **grp,
            "members": members,
            "my_membership": my_row,
            "is_matured": is_matured,
            "join_path": f"/#/targets?join={grp.get('invite_code')}",
        }

    def create_group_target(
        self,
        creator_member_id: int,
        title: str,
        target_type: str,
        target_amount: float,
        maturity_date: str,
        invitee_member_ids: List[int],
        suggested_monthly_amount: float = 0.0,
        include_in_advice: bool = False,
        payout_mode: str = "INDIVIDUAL_PRO_RATA",
        beneficiary_details: Optional[Dict[str, Any]] = None,
        is_open_to_coop: bool = False,
        description: str = "",
    ) -> Dict[str, Any]:
        creator_id = int(creator_member_id)
        unique_invitees = []
        for mid in (invitee_member_ids or []):
            try:
                imid = int(mid)
                if imid != creator_id and imid not in unique_invitees:
                    unique_invitees.append(imid)
            except Exception:
                continue

        if not is_open_to_coop and len(unique_invitees) < (self.MIN_GROUP_MEMBERS - 1):
            raise ValueError(
                f"Invite at least {self.MIN_GROUP_MEMBERS - 1} cooperative members (5 total including you), "
                "or enable 'Open to Cooperative Members' so others can join via link."
            )

        pmode = str(payout_mode or "INDIVIDUAL_PRO_RATA").upper()
        if pmode not in ("INDIVIDUAL_PRO_RATA", "DESIGNATED_BENEFICIARY"):
            pmode = "INDIVIDUAL_PRO_RATA"

        target_kobo = self._naira_to_kobo(target_amount)
        if target_kobo <= 0:
            raise ValueError("Target amount must be greater than zero.")
        monthly_kobo = self._naira_to_kobo(suggested_monthly_amount or 0.0)
        now_iso = self._now_iso()
        gid = self.fs.next_seq("group_target_savings")
        invite_code = f"GRP-{gid}-{secrets.token_hex(3).upper()}"
        creator_name = self._member_display_name(creator_id)

        grp_doc = {
            "id": gid,
            "invite_code": invite_code,
            "creator_member_id": creator_id,
            "creator_name": creator_name,
            "title": str(title or "").strip() or f"{target_type} Group Target",
            "target_type": str(target_type or "OTHERS").upper(),
            "description": str(description or "").strip(),
            "target_amount_kobo": target_kobo,
            "target_amount": self._kobo_to_naira(target_kobo),
            "current_balance_kobo": 0,
            "current_balance": 0.0,
            "suggested_monthly_amount_kobo": monthly_kobo,
            "suggested_monthly_amount": self._kobo_to_naira(monthly_kobo),
            "include_in_advice": bool(include_in_advice and monthly_kobo > 0),
            "maturity_date": str(maturity_date),
            "payout_mode": pmode,
            "beneficiary_details": beneficiary_details or {},
            "is_open_to_coop": bool(is_open_to_coop),
            "min_members": self.MIN_GROUP_MEMBERS,
            "accepted_count": 1,
            "status": "FORMING",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("group_target_savings", str(gid), grp_doc)

        creator_row = {
            "id": self._group_member_doc_id(gid, creator_id),
            "group_id": gid,
            "member_id": creator_id,
            "member_name": creator_name,
            "role": "CREATOR",
            "status": "ACCEPTED",
            "contributed_kobo": 0,
            "contributed_amount": 0.0,
            "monthly_pledge_kobo": monthly_kobo if include_in_advice else 0,
            "monthly_pledge": self._kobo_to_naira(monthly_kobo if include_in_advice else 0),
            "include_in_advice": bool(include_in_advice and monthly_kobo > 0),
            "invited_by": creator_id,
            "invited_at": now_iso,
            "responded_at": now_iso,
        }
        self.fs.set_doc("group_target_members", creator_row["id"], creator_row)

        if unique_invitees:
            self.invite_to_group_target(gid, creator_id, unique_invitees, _skip_auth=True, _grp=grp_doc)

        return {"status": "success", "data": self._hydrate_group_target(grp_doc, viewer_member_id=creator_id)}

    def invite_to_group_target(
        self,
        group_id: int,
        inviter_member_id: int,
        invitee_member_ids: List[int],
        _skip_auth: bool = False,
        _grp: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        gid = int(group_id)
        grp = _grp or self.fs.get_doc("group_target_savings", str(gid))
        if not grp:
            raise ValueError("Group target savings not found.")
        if str(grp.get("status") or "").upper() in ("REJECTED", "COMPLETED"):
            raise ValueError("Cannot invite members to a closed or rejected group.")

        if not _skip_auth:
            inviter_doc = self.fs.get_doc("group_target_members", self._group_member_doc_id(gid, inviter_member_id))
            if not inviter_doc or str(inviter_doc.get("status") or "").upper() != "ACCEPTED":
                raise ValueError("Only active group members can invite other members.")

        now_iso = self._now_iso()
        inviter_name = self._member_display_name(int(inviter_member_id))
        added = []
        for mid in (invitee_member_ids or []):
            try:
                imid = int(mid)
            except Exception:
                continue
            doc_id = self._group_member_doc_id(gid, imid)
            existing = self.fs.get_doc("group_target_members", doc_id)
            if existing and str(existing.get("status") or "").upper() in ("ACCEPTED", "INVITED"):
                continue
            m_doc = self.fs.get_doc("members", str(imid))
            if not m_doc:
                continue
            m_name = str(m_doc.get("full_name") or "").strip() or f"{m_doc.get('first_name') or ''} {m_doc.get('last_name') or ''}".strip()
            row = {
                "id": doc_id,
                "group_id": gid,
                "member_id": imid,
                "member_name": m_name or str(m_doc.get("member_code") or f"Member #{imid}"),
                "role": "MEMBER",
                "status": "INVITED",
                "contributed_kobo": int((existing or {}).get("contributed_kobo") or 0),
                "contributed_amount": float((existing or {}).get("contributed_amount") or 0.0),
                "monthly_pledge_kobo": int(grp.get("suggested_monthly_amount_kobo") or 0) if grp.get("include_in_advice") else 0,
                "monthly_pledge": float(grp.get("suggested_monthly_amount") or 0.0) if grp.get("include_in_advice") else 0.0,
                "include_in_advice": bool(grp.get("include_in_advice")),
                "invited_by": int(inviter_member_id),
                "invited_at": now_iso,
            }
            self.fs.set_doc("group_target_members", doc_id, row)
            added.append(imid)
            self._notify_group_target_event(
                recipient_type="MEMBER",
                recipient_id=imid,
                title=f"Group Target Invite: {grp.get('title')}",
                message=(
                    f"{inviter_name} invited you to join the Group Target Savings '{grp.get('title')}' "
                    f"(Goal: NGN {float(grp.get('target_amount') or 0):,.2f}, Maturity: {grp.get('maturity_date')}). "
                    f"Open Target Savings or use join code {grp.get('invite_code')} to accept or decline."
                ),
                severity="INFO",
                reference_id=str(gid),
                action_route=f"/#/targets?join={grp.get('invite_code')}",
            )
        return {"status": "success", "invited_count": len(added), "invited_member_ids": added}

    def respond_group_target_invite(self, group_id: int, member_id: int, accept: bool) -> Dict[str, Any]:
        gid = int(group_id)
        mid = int(member_id)
        doc_id = self._group_member_doc_id(gid, mid)
        row = self.fs.get_doc("group_target_members", doc_id)
        if not row:
            raise ValueError("Invitation not found.")
        if str(row.get("status") or "").upper() == "ACCEPTED" and accept:
            grp = self.fs.get_doc("group_target_savings", str(gid))
            return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=mid)}
        row["status"] = "ACCEPTED" if accept else "DECLINED"
        row["responded_at"] = self._now_iso()
        self.fs.set_doc("group_target_members", doc_id, row)
        grp = self._recompute_group_accepted_count(gid)
        if accept:
            self._notify_group_target_event(
                recipient_type="MEMBER",
                recipient_id=int(grp["creator_member_id"]),
                title=f"Member Joined: {grp.get('title')}",
                message=f"{row.get('member_name')} accepted the invitation to '{grp.get('title')}' ({grp.get('accepted_count')}/{grp.get('min_members')} members).",
                severity="SUCCESS",
                reference_id=str(gid),
                action_route="/#/targets",
            )
        return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=mid)}

    def get_group_target_by_code(self, invite_code: str, viewer_member_id: Optional[int] = None) -> Dict[str, Any]:
        code = str(invite_code or "").strip().upper()
        matches = self.fs.query_eq("group_target_savings", "invite_code", code, limit=5)
        if not matches:
            raise ValueError("Invalid or expired group invite link.")
        return self._hydrate_group_target(matches[0], viewer_member_id=viewer_member_id)

    def join_group_target(self, member_id: int, group_id: Optional[int] = None, invite_code: Optional[str] = None) -> Dict[str, Any]:
        mid = int(member_id)
        grp = None
        via_code = False
        if invite_code and str(invite_code).strip():
            code = str(invite_code).strip().upper()
            matches = self.fs.query_eq("group_target_savings", "invite_code", code, limit=5)
            if not matches:
                raise ValueError("Invalid group invite code.")
            grp = matches[0]
            via_code = True
        elif group_id is not None:
            grp = self.fs.get_doc("group_target_savings", str(int(group_id)))
        if not grp:
            raise ValueError("Group target savings not found.")
        gid = int(grp["id"])
        if str(grp.get("status") or "").upper() in ("REJECTED", "COMPLETED"):
            raise ValueError("This group target is no longer accepting members.")

        doc_id = self._group_member_doc_id(gid, mid)
        existing = self.fs.get_doc("group_target_members", doc_id)
        now_iso = self._now_iso()
        member_name = self._member_display_name(mid)

        if existing and str(existing.get("status") or "").upper() == "ACCEPTED":
            return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=mid)}

        if via_code or (existing and str(existing.get("status") or "").upper() == "INVITED"):
            new_status = "ACCEPTED"
        elif grp.get("is_open_to_coop"):
            new_status = "REQUESTED"
        else:
            raise ValueError("This group is invite-only. Ask a member for the join link.")

        row = {
            "id": doc_id,
            "group_id": gid,
            "member_id": mid,
            "member_name": member_name,
            "role": (existing or {}).get("role") or "MEMBER",
            "status": new_status,
            "contributed_kobo": int((existing or {}).get("contributed_kobo") or 0),
            "contributed_amount": float((existing or {}).get("contributed_amount") or 0.0),
            "monthly_pledge_kobo": int(grp.get("suggested_monthly_amount_kobo") or 0) if grp.get("include_in_advice") else 0,
            "monthly_pledge": float(grp.get("suggested_monthly_amount") or 0.0) if grp.get("include_in_advice") else 0.0,
            "include_in_advice": bool(grp.get("include_in_advice")),
            "invited_by": (existing or {}).get("invited_by") or grp.get("creator_member_id"),
            "invited_at": (existing or {}).get("invited_at") or now_iso,
            "responded_at": now_iso,
        }
        self.fs.set_doc("group_target_members", doc_id, row)
        if new_status == "ACCEPTED":
            grp = self._recompute_group_accepted_count(gid)
        else:
            self._notify_group_target_event(
                recipient_type="MEMBER",
                recipient_id=int(grp["creator_member_id"]),
                title=f"Join Request: {grp.get('title')}",
                message=f"{member_name} requested to join your open Group Target '{grp.get('title')}'.",
                severity="INFO",
                reference_id=str(gid),
                action_route="/#/targets",
            )
        return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=mid)}

    def review_group_join_request(self, group_id: int, target_member_id: int, reviewer_member_id: int, approve: bool) -> Dict[str, Any]:
        gid = int(group_id)
        grp = self.fs.get_doc("group_target_savings", str(gid))
        if not grp:
            raise ValueError("Group target savings not found.")
        if int(grp.get("creator_member_id", -1)) != int(reviewer_member_id):
            raise ValueError("Only the group creator can approve or decline join requests.")
        doc_id = self._group_member_doc_id(gid, int(target_member_id))
        row = self.fs.get_doc("group_target_members", doc_id)
        if not row or str(row.get("status") or "").upper() != "REQUESTED":
            raise ValueError("Pending join request not found.")
        row["status"] = "ACCEPTED" if approve else "DECLINED"
        row["responded_at"] = self._now_iso()
        self.fs.set_doc("group_target_members", doc_id, row)
        grp = self._recompute_group_accepted_count(gid)
        self._notify_group_target_event(
            recipient_type="MEMBER",
            recipient_id=int(target_member_id),
            title=f"Group Join Request {'Approved' if approve else 'Declined'}",
            message=(
                f"Your request to join '{grp.get('title')}' was {'approved' if approve else 'declined'} by the group creator."
            ),
            severity="SUCCESS" if approve else "WARNING",
            reference_id=str(gid),
            action_route="/#/targets",
        )
        return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=int(reviewer_member_id))}

    def get_member_group_targets(self, member_id: int) -> List[Dict[str, Any]]:
        mid = int(member_id)
        my_rows = self.fs.query_eq("group_target_members", "member_id", mid, limit=100)
        gids = {int(r["group_id"]) for r in my_rows if str(r.get("status") or "").upper() != "DECLINED"}
        out: List[Dict[str, Any]] = []
        for gid in sorted(gids, reverse=True):
            grp = self.fs.get_doc("group_target_savings", str(gid))
            if grp:
                out.append(self._hydrate_group_target(grp, viewer_member_id=mid))
        return out

    def get_open_group_targets(self, member_id: int) -> List[Dict[str, Any]]:
        all_groups = self.fs.list_collection("group_target_savings", page_size=200)
        out: List[Dict[str, Any]] = []
        for grp in all_groups:
            if grp.get("is_open_to_coop") and str(grp.get("status") or "").upper() in ("FORMING", "PENDING_ADMIN_APPROVAL", "ACTIVE"):
                out.append(self._hydrate_group_target(grp, viewer_member_id=int(member_id)))
        out.sort(key=lambda g: int(g.get("id") or 0), reverse=True)
        return out

    def get_all_group_targets_admin(self) -> List[Dict[str, Any]]:
        all_groups = self.fs.list_collection("group_target_savings", page_size=200)
        out = [self._hydrate_group_target(g) for g in all_groups]
        out.sort(key=lambda g: (0 if g.get("status") == "PENDING_ADMIN_APPROVAL" else 1, -int(g.get("id") or 0)))
        return out

    def admin_review_group_target(self, group_id: int, officer_id: Any, approve: bool, reason: str = "") -> Dict[str, Any]:
        gid = int(group_id)
        grp = self.fs.get_doc("group_target_savings", str(gid))
        if not grp:
            raise ValueError("Group target savings not found.")
        if str(grp.get("status") or "").upper() != "PENDING_ADMIN_APPROVAL":
            raise ValueError(f"Group is currently '{grp.get('status')}' and cannot be reviewed.")
        if approve and int(grp.get("accepted_count") or 0) < int(grp.get("min_members") or self.MIN_GROUP_MEMBERS):
            raise ValueError(f"Group requires at least {self.MIN_GROUP_MEMBERS} accepted members before approval.")

        now_iso = self._now_iso()
        grp["status"] = "ACTIVE" if approve else "REJECTED"
        grp["approved_by"] = officer_id
        grp["approved_at"] = now_iso
        if not approve:
            grp["rejection_reason"] = str(reason or "").strip() or "Declined by Chairman"
        grp["updated_at"] = now_iso
        self.fs.set_doc("group_target_savings", str(gid), grp)

        members = self._get_group_members_list(gid)
        for m in members:
            if str(m.get("status") or "").upper() == "ACCEPTED":
                self._notify_group_target_event(
                    recipient_type="MEMBER",
                    recipient_id=int(m["member_id"]),
                    title=f"Group Target {'Approved' if approve else 'Rejected'}: {grp.get('title')}",
                    message=(
                        f"Group Target '{grp.get('title')}' has been {'approved by the Chairman and is now ACTIVE for deposits' if approve else 'rejected (' + grp.get('rejection_reason', '') + ')'}."
                    ),
                    severity="SUCCESS" if approve else "WARNING",
                    reference_id=str(gid),
                    action_route="/#/targets",
                )
        return {"status": "success", "data": self._hydrate_group_target(grp)}

    def deposit_group_target(
        self,
        group_id: int,
        member_id: int,
        amount: float,
        channel_reference: str = "",
        payment_method: str = "POLARIS_BANK_TRANSFER",
        narration: Optional[str] = None,
    ) -> Dict[str, Any]:
        gid = int(group_id)
        mid = int(member_id)
        amt_kobo = self._naira_to_kobo(amount)
        if amt_kobo <= 0:
            raise ValueError("Deposit amount must be positive.")

        doc_id = self._group_member_doc_id(gid, mid)
        now_iso = self._now_iso()
        ref = (channel_reference or "").strip() or f"GRP-{gid}-{mid}-{secrets.token_hex(3).upper()}"

        tx = self.fs.begin_transaction()
        try:
            grp = self.fs.get_doc("group_target_savings", str(gid), transaction=tx)
            if not grp:
                raise ValueError("Group target savings not found.")
            if str(grp.get("status") or "").upper() not in ("ACTIVE", "MATURED"):
                raise ValueError("Group target must be approved (ACTIVE) before accepting deposits.")
            mrow = self.fs.get_doc("group_target_members", doc_id, transaction=tx)
            if not mrow or str(mrow.get("status") or "").upper() != "ACCEPTED":
                raise ValueError("You must be an accepted member of this group to deposit.")

            new_grp_kobo = int(grp.get("current_balance_kobo") or 0) + amt_kobo
            new_mem_kobo = int(mrow.get("contributed_kobo") or 0) + amt_kobo
            grp["current_balance_kobo"] = new_grp_kobo
            grp["current_balance"] = self._kobo_to_naira(new_grp_kobo)
            grp["updated_at"] = now_iso
            mrow["contributed_kobo"] = new_mem_kobo
            mrow["contributed_amount"] = self._kobo_to_naira(new_mem_kobo)
            mrow["updated_at"] = now_iso

            txn_id = self.fs.next_seq("transactions")
            txn_doc = {
                "id": txn_id,
                "member_id": mid,
                "transaction_ref": ref,
                "channel_reference": ref,
                "transaction_type": "CREDIT",
                "ledger_category": "TARGET_SAVINGS",
                "group_target_id": gid,
                "amount_kobo": amt_kobo,
                "amount": self._kobo_to_naira(amt_kobo),
                "payment_channel": str(payment_method or "POLARIS_BANK_TRANSFER").upper(),
                "narration": narration or f"Group Target Deposit: {grp.get('title')}",
                "status": "VERIFIED",
                "transaction_date": now_iso[:10],
                "created_at": now_iso,
            }

            writes = [
                {"update": {"name": self.fs.doc_path("group_target_savings", str(gid)), "fields": self._encode_fields(grp)}},
                {"update": {"name": self.fs.doc_path("group_target_members", doc_id), "fields": self._encode_fields(mrow)}},
                {"update": {"name": self.fs.doc_path("transactions", str(txn_id)), "fields": self._encode_fields(txn_doc)}},
            ]
            self.fs.commit_transaction(tx, writes)

            try:
                from email_service import dispatch_transaction_alert_email
                dispatch_transaction_alert_email(
                    db=self,
                    member_id=mid,
                    direction="CREDIT",
                    total_amount=self._kobo_to_naira(amt_kobo),
                    reference=ref,
                    narration=f"Group Target Deposit ({grp.get('title')})",
                    breakdown={"TARGET_SAVINGS": self._kobo_to_naira(amt_kobo)},
                )
            except Exception:
                pass
            return {"status": "success", "data": self._hydrate_group_target(grp, viewer_member_id=mid)}
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def break_group_target_member(
        self,
        group_id: int,
        member_id: int,
        destination: str = "SAVINGS",
        bank_details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        gid = int(group_id)
        mid = int(member_id)
        doc_id = self._group_member_doc_id(gid, mid)
        now_iso = self._now_iso()
        today_str = now_iso[:10]

        tx = self.fs.begin_transaction()
        try:
            grp = self.fs.get_doc("group_target_savings", str(gid), transaction=tx)
            if not grp:
                raise ValueError("Group target savings not found.")
            mrow = self.fs.get_doc("group_target_members", doc_id, transaction=tx)
            if not mrow or str(mrow.get("status") or "").upper() != "ACCEPTED":
                raise ValueError("Active membership not found.")

            contrib_kobo = int(mrow.get("contributed_kobo") or 0)
            is_matured = bool(grp.get("maturity_date") and str(grp["maturity_date"]) <= today_str)
            penalty_kobo = 0 if is_matured else (contrib_kobo // 10)
            net_kobo = contrib_kobo - penalty_kobo

            grp["current_balance_kobo"] = max(0, int(grp.get("current_balance_kobo") or 0) - contrib_kobo)
            grp["current_balance"] = self._kobo_to_naira(grp["current_balance_kobo"])
            grp["accepted_count"] = max(0, int(grp.get("accepted_count") or 1) - 1)
            grp["updated_at"] = now_iso

            mrow["status"] = "EXITED"
            mrow["contributed_kobo"] = 0
            mrow["contributed_amount"] = 0.0
            mrow["exited_at"] = now_iso

            writes = [
                {"update": {"name": self.fs.doc_path("group_target_savings", str(gid)), "fields": self._encode_fields(grp)}},
                {"update": {"name": self.fs.doc_path("group_target_members", doc_id), "fields": self._encode_fields(mrow)}},
            ]

            dest = str(destination or "SAVINGS").upper()
            if net_kobo > 0 and dest == "SAVINGS":
                sav = self.fs.get_doc("savings_accounts", str(mid), transaction=tx) or {
                    "member_id": mid,
                    "total_balance_kobo": 0,
                    "encumbered_balance_kobo": 0,
                }
                sav["total_balance_kobo"] = int(sav.get("total_balance_kobo") or 0) + net_kobo
                sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                sav["updated_at"] = now_iso
                writes.append({"update": {"name": self.fs.doc_path("savings_accounts", str(mid)), "fields": self._encode_fields(sav)}})

            if contrib_kobo > 0:
                txn_id = self.fs.next_seq("transactions")
                ref = f"GRP-BRK-{gid}-{mid}-{secrets.token_hex(2).upper()}"
                writes.append({
                    "update": {
                        "name": self.fs.doc_path("transactions", str(txn_id)),
                        "fields": self._encode_fields({
                            "id": txn_id,
                            "member_id": mid,
                            "transaction_ref": ref,
                            "transaction_type": "DEBIT",
                            "ledger_category": "TARGET_SAVINGS",
                            "group_target_id": gid,
                            "amount_kobo": contrib_kobo,
                            "amount": self._kobo_to_naira(contrib_kobo),
                            "payment_channel": dest,
                            "narration": f"Group Target {'Maturity' if is_matured else 'Early Exit (10% Penalty)'}: {grp.get('title')} (Net: NGN {self._kobo_to_naira(net_kobo):,.2f})",
                            "status": "VERIFIED",
                            "transaction_date": today_str,
                            "created_at": now_iso,
                        }),
                    }
                })

            self.fs.commit_transaction(tx, writes)
            return {
                "status": "success",
                "gross_amount": self._kobo_to_naira(contrib_kobo),
                "penalty_amount": self._kobo_to_naira(penalty_kobo),
                "net_payout": self._kobo_to_naira(net_kobo),
                "destination": dest,
                "bank_details": bank_details,
                "data": self._hydrate_group_target(grp, viewer_member_id=mid),
            }
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def payout_matured_group_target(self, group_id: int, officer_id: Any, destination: str = "SAVINGS") -> Dict[str, Any]:
        gid = int(group_id)
        grp = self.fs.get_doc("group_target_savings", str(gid))
        if not grp:
            raise ValueError("Group target savings not found.")
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if str(grp.get("maturity_date") or "") > today_str:
            raise ValueError("Group target has not reached its maturity date yet.")

        members = self._get_group_members_list(gid)
        pmode = str(grp.get("payout_mode") or "INDIVIDUAL_PRO_RATA").upper()
        now_iso = self._now_iso()
        total_paid_kobo = 0

        if pmode == "INDIVIDUAL_PRO_RATA":
            for m in members:
                ck = int(m.get("contributed_kobo") or 0)
                if ck <= 0 or str(m.get("status") or "").upper() != "ACCEPTED":
                    continue
                mid = int(m["member_id"])
                if str(destination or "SAVINGS").upper() == "SAVINGS":
                    sav = self.fs.get_doc("savings_accounts", str(mid)) or {
                        "member_id": mid,
                        "total_balance_kobo": 0,
                        "encumbered_balance_kobo": 0,
                    }
                    sav["total_balance_kobo"] = int(sav.get("total_balance_kobo") or 0) + ck
                    sav["total_balance"] = self._kobo_to_naira(sav["total_balance_kobo"])
                    sav["updated_at"] = now_iso
                    self.fs.set_doc("savings_accounts", str(mid), sav)
                m["contributed_kobo"] = 0
                m["contributed_amount"] = 0.0
                m["status"] = "COMPLETED"
                self.fs.set_doc("group_target_members", m["id"], m)
                total_paid_kobo += ck
        else:
            total_paid_kobo = int(grp.get("current_balance_kobo") or 0)
            for m in members:
                if str(m.get("status") or "").upper() == "ACCEPTED":
                    m["status"] = "COMPLETED"
                    self.fs.set_doc("group_target_members", m["id"], m)

        grp["current_balance_kobo"] = 0
        grp["current_balance"] = 0.0
        grp["status"] = "COMPLETED"
        grp["completed_at"] = now_iso
        grp["completed_by"] = officer_id
        grp["updated_at"] = now_iso
        self.fs.set_doc("group_target_savings", str(gid), grp)
        return {"status": "success", "total_disbursed": self._kobo_to_naira(total_paid_kobo), "payout_mode": pmode, "data": grp}
