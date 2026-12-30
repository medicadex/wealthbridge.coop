"""
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
FIRESTORE DATABASE ADAPTER FOUNDATION (wbmf_firestore.py)
-----------------------------------------------------------------------------
Implements core NoSQL (Google Cloud Firestore) persistence while preserving
all cooperative rules:
  1. Kobo-exact integer accounting (1 NGN = 100 kobo) to eliminate float drift.
  2. Atomic sequential counters (`_counters/{name}`) via Firestore transactions.
  3. Deterministic uniqueness & idempotency locks (`_unique_locks/{key}`) so
     emails, member codes, transaction refs, and loan idempotency keys are
     enforced atomically without SQL UNIQUE constraints.
  4. Zero extra SDK dependencies required: uses Firestore v1 REST API with
     RS256 service-account JWTs via `cryptography` + `requests`.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from wbmf_firestore_members import FirestoreMembersMixin
from wbmf_firestore_treasury import FirestoreTreasuryMixin
from wbmf_firestore_accounting import FirestoreAccountingMixin
from wbmf_firestore_credit_reports import FirestoreCreditReportsMixin
from wbmf_firestore_marketplace import FirestoreMarketplaceMixin
from wbmf_firestore_group_targets import FirestoreGroupTargetsMixin

logger = logging.getLogger("wealthbridge_firestore")

FIRESTORE_SCOPE = "https://www.googleapis.com/auth/datastore"
TOKEN_URI = "https://oauth2.googleapis.com/token"
DEFAULT_SALT = os.getenv("AUTH_SALT", "wealthbridge_coop_pbkdf2_salt_2026")


# ---------------------------------------------------------------------------
# System-notification collection snapshot (read-amplification guard)
# ---------------------------------------------------------------------------
# The client polls GET /api/notifications frequently (once per open tab). The
# historical implementation scanned the ENTIRE system_notifications collection on
# every call, which is a large, needless Firestore read sink capable of exhausting
# the daily free read quota. This module keeps ONE shared snapshot of the
# collection so that concurrent/repeated polls reuse a single read; refreshes are
# incremental (only documents created after the cached watermark) with a periodic
# full resync so in-place edits (read_by / cleared_by) are never missed.
def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


NOTIF_CACHE_TTL_SECONDS = _env_float("NOTIF_CACHE_TTL_SECONDS", 60.0)
NOTIF_FULL_RESYNC_SECONDS = _env_float("NOTIF_FULL_RESYNC_SECONDS", 900.0)
_NOTIF_SNAPSHOT: Dict[str, Any] = {"docs": {}, "watermark": "", "ts": 0.0, "last_full": 0.0}
_NOTIF_SNAPSHOT_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Exact Kobo Currency Helpers (No float drift in financial ledgers)
# ---------------------------------------------------------------------------
def naira_to_kobo(amount: Any) -> int:
    if amount is None or amount == "":
        return 0
    dec = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(dec * 100)


def kobo_to_naira(kobo: Any) -> float:
    if kobo is None:
        return 0.0
    return float((Decimal(int(kobo)) / Decimal(100)).quantize(Decimal("0.01")))


# ---------------------------------------------------------------------------
# Password Verification (compatible with wbmf_db.py PBKDF2 formats)
# ---------------------------------------------------------------------------
def verify_password(plain_password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash or not plain_password:
        return False
    if stored_hash.startswith("$pbkdf2-sha256$"):
        parts = stored_hash.split("$")
        if len(parts) >= 5:
            iterations = int(parts[2])
            user_salt = parts[3]
            expected_digest = parts[4]
            actual_digest = hashlib.pbkdf2_hmac(
                "sha256", plain_password.encode("utf-8"), user_salt.encode("utf-8"), iterations
            ).hex()
            return hmac.compare_digest(actual_digest, expected_digest)
        return False
    dk_legacy = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), DEFAULT_SALT.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(dk_legacy, stored_hash)


def hash_password(plain_password: str) -> str:
    salt = secrets.token_hex(16)
    iters = 100_000
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("utf-8"), iters).hex()
    return f"$pbkdf2-sha256${iters}${salt}${dk}"


# ---------------------------------------------------------------------------
# Firestore Value Encoding / Decoding
# ---------------------------------------------------------------------------
def _to_fs_value(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, Decimal):
        return {"doubleValue": float(val)}
    if isinstance(val, datetime):
        iso = val.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return {"timestampValue": iso}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_fs_value(x) for x in val]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {str(k): _to_fs_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def _from_fs_value(v: Dict[str, Any]) -> Any:
    if "nullValue" in v:
        return None
    if "booleanValue" in v:
        return bool(v["booleanValue"])
    if "integerValue" in v:
        return int(v["integerValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "timestampValue" in v:
        return v["timestampValue"]
    if "stringValue" in v:
        return v["stringValue"]
    if "arrayValue" in v:
        return [_from_fs_value(x) for x in v["arrayValue"].get("values", [])]
    if "mapValue" in v:
        return {k: _from_fs_value(val) for k, val in v["mapValue"].get("fields", {}).items()}
    return None


def _encode_fields(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {str(k): _to_fs_value(v) for k, v in doc.items()}


def _decode_doc(raw: Dict[str, Any]) -> Dict[str, Any]:
    fields = raw.get("fields") or {}
    out = {k: _from_fs_value(v) for k, v in fields.items()}
    if "name" in raw:
        doc_id = raw["name"].rsplit("/", 1)[-1]
        out["_doc_id"] = doc_id
        if "id" not in out:
            out["id"] = int(doc_id) if doc_id.isdigit() else doc_id
    return out


# ---------------------------------------------------------------------------
# Firestore REST Client (with ACID Transactions & Queries)
# ---------------------------------------------------------------------------
class FirestoreRestClient:
    def __init__(self, credentials_path: Optional[str] = None, database_id: str = "(default)"):
        raw_json = (os.getenv("FIRESTORE_CREDENTIALS_JSON") or "").strip()
        if raw_json.startswith("{"):
            self._sa = json.loads(raw_json)
        else:
            cred_path = (
                credentials_path
                or os.getenv("FIRESTORE_CREDENTIALS_PATH")
                or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
                or ""
            ).strip()
            if not cred_path or not Path(cred_path).exists():
                raise FileNotFoundError(
                    "Firestore credentials not found: set FIRESTORE_CREDENTIALS_JSON or FIRESTORE_CREDENTIALS_PATH."
                )
            self._sa = json.loads(Path(cred_path).read_text(encoding="utf-8"))
        self.project_id = self._sa["project_id"]
        self.database_id = database_id
        self.base_url = f"https://firestore.googleapis.com/v1/projects/{self.project_id}/databases/{self.database_id}"
        self.docs_url = f"{self.base_url}/documents"
        self._tok_lock = threading.Lock()
        self._tok: Optional[str] = None
        self._tok_exp: float = 0.0

    def _get_token(self) -> str:
        now = time.time()
        with self._tok_lock:
            if self._tok and now < self._tok_exp - 60:
                return self._tok
            b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")
            iat = int(now)
            hdr = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
            clm = b64(json.dumps({
                "iss": self._sa["client_email"],
                "scope": FIRESTORE_SCOPE,
                "aud": self._sa.get("token_uri") or TOKEN_URI,
                "iat": iat,
                "exp": iat + 3600,
            }).encode())
            pk = serialization.load_pem_private_key(self._sa["private_key"].encode(), password=None)
            sig = b64(pk.sign(f"{hdr}.{clm}".encode(), padding.PKCS1v15(), hashes.SHA256()))
            resp = requests.post(
                self._sa.get("token_uri") or TOKEN_URI,
                data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": f"{hdr}.{clm}.{sig}"},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            self._tok = data["access_token"]
            self._tok_exp = now + int(data.get("expires_in", 3600))
            return self._tok

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._get_token()}", "Content-Type": "application/json"}

    _RETRY_STATUS = (429, 500, 502, 503, 504)

    def _request(self, method: str, url: str, attempts: int = 6, **kwargs) -> requests.Response:
        """HTTP call with exponential backoff for transient Firestore failures.

        Firestore's REST endpoint intermittently returns 429 (rate limit) and 5xx
        under bursty multi-call flows (a single remittance posts many documents).
        Retrying transparently keeps reverse/repost and waterfall postings reliable.
        """
        kwargs.setdefault("timeout", 15)
        last_exc: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                resp = requests.request(method, url, headers=self._headers(), **kwargs)
            except requests.RequestException as exc:  # network hiccup
                last_exc = exc
                if attempt < attempts - 1:
                    time.sleep(min(0.5 * (2 ** attempt), 8.0))
                    continue
                raise
            if resp.status_code in self._RETRY_STATUS and attempt < attempts - 1:
                time.sleep(min(0.5 * (2 ** attempt), 8.0))
                continue
            return resp
        raise last_exc if last_exc else RuntimeError(f"{method} {url} failed after {attempts} attempts.")

    def doc_path(self, collection: str, doc_id: str) -> str:
        return f"projects/{self.project_id}/databases/{self.database_id}/documents/{collection}/{doc_id}"

    def get_doc(self, collection: str, doc_id: str, transaction: Optional[str] = None) -> Optional[Dict[str, Any]]:
        params = {"transaction": transaction} if transaction else None
        r = self._request("GET", f"{self.docs_url}/{collection}/{doc_id}", params=params)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return _decode_doc(r.json())

    def set_doc(self, collection: str, doc_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        if not data:
            return self.get_doc(collection, doc_id) or {}
        safe_data = dict(data)
        for k, v in list(safe_data.items()):
            if isinstance(v, str) and len(v) > 750_000 and v.startswith("data:image/"):
                try:
                    import base64, io
                    from PIL import Image
                    _, b64 = v.split(",", 1)
                    img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
                    img.thumbnail((600, 600))
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=75)
                    safe_data[k] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
                except Exception:
                    pass
        params = [
            ("updateMask.fieldPaths", k if str(k).replace("_", "").isalnum() else f"`{k}`")
            for k in safe_data.keys()
        ]
        r = self._request(
            "PATCH",
            f"{self.docs_url}/{collection}/{doc_id}",
            params=params,
            json={"fields": _encode_fields(safe_data)},
        )
        r.raise_for_status()
        return _decode_doc(r.json())

    def query_eq(self, collection: str, field: str, value: Any, limit: int = 50) -> List[Dict[str, Any]]:
        payload = {
            "structuredQuery": {
                "from": [{"collectionId": collection}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": field},
                        "op": "EQUAL",
                        "value": _to_fs_value(value),
                    }
                },
                "limit": limit,
            }
        }
        r = self._request("POST", f"{self.docs_url}:runQuery", json=payload)
        r.raise_for_status()
        out = []
        for item in r.json():
            if "document" in item:
                out.append(_decode_doc(item["document"]))
        return out

    def query_gt(self, collection: str, field: str, value: Any, limit: int = 50) -> List[Dict[str, Any]]:
        """Range query: returns documents whose `field` is strictly greater than `value`.

        Used for incremental / watermark refresh (e.g. only the notifications
        created after a known timestamp) so repeated polling does not re-read the
        whole collection. Firestore orders strings lexicographically, which is
        correct for the ISO-8601 `created_at` values used throughout the app. An
        explicit `orderBy` on the filtered field is required by Firestore for any
        inequality filter.
        """
        payload = {
            "structuredQuery": {
                "from": [{"collectionId": collection}],
                "where": {
                    "fieldFilter": {
                        "field": {"fieldPath": field},
                        "op": "GREATER_THAN",
                        "value": _to_fs_value(value),
                    }
                },
                "orderBy": [{"field": {"fieldPath": field}, "direction": "ASCENDING"}],
                "limit": limit,
            }
        }
        r = self._request("POST", f"{self.docs_url}:runQuery", json=payload)
        r.raise_for_status()
        out = []
        for item in r.json():
            if "document" in item:
                out.append(_decode_doc(item["document"]))
        return out

    def list_collection(self, collection: str, page_size: int = 200) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        page_token: Optional[str] = None
        while True:
            params: Dict[str, Any] = {"pageSize": page_size}
            if page_token:
                params["pageToken"] = page_token
            r = self._request(
                "GET",
                f"{self.docs_url}/{collection}",
                params=params,
            )
            if r.status_code == 404:
                return results
            r.raise_for_status()
            payload = r.json()
            results.extend(_decode_doc(d) for d in payload.get("documents", []))
            page_token = payload.get("nextPageToken")
            if not page_token or len(results) >= max(page_size, 500):
                break
        return results

    def delete_doc(self, collection: str, doc_id: str) -> None:
        r = self._request("DELETE", f"{self.docs_url}/{collection}/{doc_id}")
        if r.status_code not in (200, 404):
            r.raise_for_status()

    def begin_transaction(self) -> str:
        r = self._request(
            "POST",
            f"{self.docs_url}:beginTransaction",
            json={"options": {"readWrite": {}}},
        )
        r.raise_for_status()
        return r.json()["transaction"]

    def commit_transaction(self, transaction: str, writes: List[Dict[str, Any]]) -> Dict[str, Any]:
        r = self._request(
            "POST",
            f"{self.docs_url}:commit",
            json={"transaction": transaction, "writes": writes},
        )
        r.raise_for_status()
        return r.json()

    def rollback_transaction(self, transaction: str) -> None:
        try:
            requests.post(
                f"{self.docs_url}:rollback",
                headers=self._headers(),
                json={"transaction": transaction},
                timeout=10,
            )
        except Exception:
            pass

    def next_seq(self, counter_name: str) -> int:
        """Atomically increments and returns a 1-based integer ID inside a Firestore transaction."""
        for _ in range(5):
            tx = self.begin_transaction()
            try:
                doc = self.get_doc("_counters", counter_name, transaction=tx)
                next_val = (int(doc["value"]) + 1) if doc and "value" in doc else 1
                writes = [{
                    "update": {
                        "name": self.doc_path("_counters", counter_name),
                        "fields": _encode_fields({"value": next_val}),
                    }
                }]
                self.commit_transaction(tx, writes)
                return next_val
            except requests.HTTPError as e:
                self.rollback_transaction(tx)
                if e.response is not None and e.response.status_code in (409, 412):
                    time.sleep(0.1)
                    continue
                raise
        raise RuntimeError(f"Failed to increment Firestore counter '{counter_name}' after retries.")


# ---------------------------------------------------------------------------
# Core Cooperative Repository (Phase 1 Parity Methods)
# ---------------------------------------------------------------------------
class WealthbridgeFirestoreDB(
    FirestoreMembersMixin,
    FirestoreTreasuryMixin,
    FirestoreAccountingMixin,
    FirestoreCreditReportsMixin,
    FirestoreMarketplaceMixin,
    FirestoreGroupTargetsMixin,
):
    """Drop-in NoSQL repository preserving Wealthbridge cooperative invariants."""

    is_postgres = False

    def __init__(self, credentials_path: Optional[str] = None):
        self.fs = FirestoreRestClient(credentials_path=credentials_path)

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _naira_to_kobo(self, amount: Any) -> int:
        return naira_to_kobo(amount)

    def _kobo_to_naira(self, kobo: Any) -> float:
        return kobo_to_naira(kobo)

    def _hash_password(self, plain_password: str) -> str:
        return hash_password(plain_password)

    def _encode_fields(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        return _encode_fields(doc)

    def get_connection(self):
        raise RuntimeError("Direct SQL get_connection() is unavailable when DB_ENGINE=firestore; use WealthbridgeFirestoreDB repository methods.")

    def ensure_super_admin_exists(self, username: str = None, password: str = None, email: str = None, full_name: str = None):
        uname = (username or os.getenv("ADMIN_USERNAME") or "admin").strip().lower()
        if self.fs.query_eq("admin_users", "username", uname, limit=1):
            return
        # No hardcoded credential fallback: the password must come from an explicit
        # argument or the ADMIN_PASSWORD environment variable. If neither is set the
        # admin is NOT created, rather than falling back to a well-known password.
        pw = password or os.getenv("ADMIN_PASSWORD")
        if not pw:
            logger.error(
                "[RBAC] ADMIN_PASSWORD is not set (and no password was supplied). "
                "Refusing to create the super admin with a default credential. Set "
                "ADMIN_PASSWORD in the environment and restart to provision it."
            )
            return
        aid = self.fs.next_seq("admin_users")
        self.fs.set_doc("admin_users", str(aid), {
            "id": aid,
            "username": uname,
            "email": (email or os.getenv("ADMIN_EMAIL") or "admin@wealthbridge.ng").strip().lower(),
            "password_hash": hash_password(pw),
            "full_name": full_name or os.getenv("ADMIN_FULLNAME") or "System Super Administrator",
            "role": "SUPER_ADMIN",
            "is_active": True,
            "must_change_password": False,
            "permissions": ["desk:members", "desk:treasury", "desk:credit", "desk:accounting", "desk:governance"],
        })

    def ensure_remittance_gl_readiness(self, cursor=None) -> None:
        return None

    def health_check(self, deep: bool = False) -> Dict[str, Any]:
        """Liveness probe for the Firestore engine.

        Default (deep=False) performs NO Firestore read: the client connectivity
        heartbeat hits /health every 30s per device, so a read here would be a
        large, needless read sink. Pass deep=True for a real read-readiness check
        (ops / monitoring only), which does issue a Firestore query.
        """
        payload: Dict[str, Any] = {
            "status": "ok",
            "db_connected": True,
            "engine": "firestore",
            "project_id": self.fs.project_id,
        }
        if deep:
            admins = self.fs.query_eq("admin_users", "is_active", True, limit=100)
            payload["admin_users"] = len(admins)
            payload["deep"] = True
        return payload

    def authenticate_user(self, identifier: str, password: str) -> Dict[str, Any]:
        cleaned = (identifier or "").strip()
        if not cleaned or not password:
            raise ValueError("Identifier and password are required.")

        # 1. Admin / Executive lookup — by USERNAME only.
        #    Email sign-in is reserved for members so that an officer whose
        #    executive account shares their personal email still lands on the
        #    Member dashboard when signing in with that email. Executives reach
        #    the Executive Console via their executive username.
        matches = self.fs.query_eq("admin_users", "username", cleaned.lower(), limit=1)
        if matches:
            au = matches[0]
            if not au.get("is_active", True):
                raise ValueError("This executive account is disabled.")
            if not verify_password(password, au.get("password_hash")):
                raise ValueError("Incorrect password. Please verify your credentials.")
            ctx = self.get_member_authorization_context(f"admin-{au['id']}") or {}
            return {
                "token": None,
                "user": {
                    **ctx,
                    "username": au["username"],
                    "role": au.get("role", "SUPER_ADMIN"),
                    "must_change_password": bool(au.get("must_change_password", False)),
                },
            }

        # 2. Member lookup (member_code, email, phone)
        member = None
        for field, val in (("member_code", cleaned.upper()), ("email", cleaned.lower()), ("phone", cleaned)):
            rows = self.fs.query_eq("members", field, val, limit=1)
            if rows:
                member = rows[0]
                break
        if not member:
            raise ValueError(f"No account found matching '{cleaned}'.")
        if member.get("status") not in ("ACTIVE", "PENDING_KYC", "SUSPENDED"):
            raise ValueError(f"Account status '{member.get('status')}' cannot sign in.")
        if not verify_password(password, member.get("password_hash")):
            raise ValueError("Incorrect password. Please verify your credentials.")

        is_default = bool(password in ("Wealthbridge@2026", "Pass123*") or member.get("must_change_password", False))
        ctx = self.get_member_authorization_context(member["id"]) or {}
        return {
            "token": None,
            "user": {
                **ctx,
                "contribution_tier": member.get("contribution_tier", "STANDARD"),
                "phone": member.get("phone"),
                "must_change_password": is_default,
            },
        }

    def get_member_statement(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        sav = self.fs.get_doc("savings_accounts", str(member_id)) or {}
        shr = self.fs.get_doc("share_accounts", str(member_id)) or {}
        wlf = self.fs.get_doc("welfare_accounts", str(member_id)) or {}
        tot_sav = kobo_to_naira(sav.get("total_balance_kobo", 0)) if "total_balance_kobo" in sav else float(sav.get("total_balance") or 0.0)
        enc_sav = kobo_to_naira(sav.get("encumbered_balance_kobo", 0)) if "encumbered_balance_kobo" in sav else float(sav.get("encumbered_balance") or 0.0)
        avail_sav = max(0.0, round(tot_sav - enc_sav, 2))
        shr_paid = kobo_to_naira(shr.get("paid_up_amount_kobo", 0)) if "paid_up_amount_kobo" in shr else float(shr.get("paid_up_amount") or 0.0)
        units = int(shr.get("units_held") or 0)
        b_qual = bool(shr.get("benefits_qualified", False))
        wlf_bal = float(wlf.get("cumulative_contributions") or wlf.get("total_contributed") or 0.0)
        return {
            "member_id": m["id"],
            "member_code": m.get("member_code", ""),
            "full_name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
            "email": m.get("email"),
            "phone": m.get("phone"),
            "contribution_tier": m.get("contribution_tier", "STANDARD"),
            "membership_status": m.get("status"),
            "status": m.get("status"),
            "savings_balance": tot_sav,
            "total_savings_balance_ngn": tot_sav,
            "encumbered_balance": enc_sav,
            "available_savings_balance": avail_sav,
            "available_unencumbered_savings_ngn": avail_sav,
            "share_units": units,
            "units_held": units,
            "share_capital": shr_paid,
            "share_equity_paid": shr_paid,
            "total_share_equity_ngn": shr_paid,
            "benefits_qualified": b_qual,
            "is_benefits_qualified": b_qual,
            "welfare_balance": wlf_bal,
            "total_welfare_pool_contributed_ngn": wlf_bal,
            "welfare_active_months": int(wlf.get("active_months_count") or 0),
            "max_ordinary_loan_capacity_ngn": round(avail_sav * 2.0, 2),
            "toc_points": int(m.get("toc_points") or 0),
            "toc_tier": str(m.get("toc_tier") or "BRONZE"),
        }

    def apply_for_loan(
        self,
        member_id: int,
        principal_amount: float,
        tenure_months: int,
        purpose_narration: str,
        product_id: int = 1,
        guarantors: Optional[List[Dict[str, Any]]] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Applies for a cooperative loan inside a Firestore ACID transaction:
          - Enforces deterministic idempotency lock (`_unique_locks/loan_idem__{member_id}__{key}`)
          - Validates active savings balance (> 0 kobo) and 2x savings ceiling in integer kobo
        """
        principal_kobo = naira_to_kobo(principal_amount)
        if principal_kobo <= 0:
            raise ValueError("Principal amount must be greater than zero.")

        clean_idem = str(idempotency_key).strip() if idempotency_key and str(idempotency_key).strip() else None
        lock_id = f"loan_idem__{member_id}__{clean_idem}" if clean_idem else None

        tx = self.fs.begin_transaction()
        try:
            if lock_id:
                existing_lock = self.fs.get_doc("_unique_locks", lock_id, transaction=tx)
                if existing_lock:
                    raise ValueError(
                        f"Duplicate loan submission: idempotency key already exists "
                        f"(Ref: {existing_lock.get('loan_reference', 'UNKNOWN')})."
                    )

            sav = self.fs.get_doc("savings_accounts", str(member_id), transaction=tx) or {}
            sav_kobo = int(sav.get("total_balance_kobo", 0))
            if sav_kobo <= 0:
                raise ValueError("Cooperator must hold an active savings balance (> NGN 0.00) before qualifying for financing.")

            prod = self.fs.get_doc("loan_products", str(product_id), transaction=tx) or {
                "product_name": "Standard Cooperative Facility",
                "max_multiplier_of_savings": 2.0,
                "max_principal_ceiling_kobo": 500_000_000,
                "min_tenure_months": 1,
                "max_tenure_months": 24,
            }
            multiplier = Decimal(str(prod.get("max_multiplier_of_savings", 2.0)))
            max_borrow_kobo = int(Decimal(sav_kobo) * multiplier)
            if multiplier > 0 and principal_kobo > max_borrow_kobo:
                raise ValueError(
                    f"Requested amount (NGN {kobo_to_naira(principal_kobo):,.2f}) exceeds "
                    f"{multiplier}x savings borrowing capacity (NGN {kobo_to_naira(max_borrow_kobo):,.2f})."
                )

            loan_id = self.fs.next_seq("loans")
            loan_ref = f"L-WMC-{datetime.now(timezone.utc).year}-{secrets.token_hex(4).upper()}"
            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            loan_doc = {
                "id": loan_id,
                "loan_reference": loan_ref,
                "member_id": member_id,
                "product_id": product_id,
                "product_name": prod.get("product_name", "Cooperative Facility"),
                "principal_amount_kobo": principal_kobo,
                "principal_amount": kobo_to_naira(principal_kobo),
                "tenure_months": int(tenure_months),
                "purpose_narration": purpose_narration,
                "status": "STAGE_1_CREDIT_VETTING",
                "approval_progress": 0,
                "guarantors": guarantors or [],
                "idempotency_key": clean_idem,
                "application_date": now_iso,
                "created_at": now_iso,
            }

            writes = [{
                "update": {
                    "name": self.fs.doc_path("loans", str(loan_id)),
                    "fields": _encode_fields(loan_doc),
                }
            }]
            if lock_id:
                writes.append({
                    "update": {
                        "name": self.fs.doc_path("_unique_locks", lock_id),
                        "fields": _encode_fields({"loan_id": loan_id, "loan_reference": loan_ref, "created_at": now_iso}),
                    },
                    "currentDocument": {"exists": False},
                })
            self.fs.commit_transaction(tx, writes)
            return loan_doc
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def get_member_loans(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("loans", "member_id", member_id, limit=100)

    def get_member_authorization_context(self, member_id: Any) -> Optional[Dict[str, Any]]:
        from wbmf_db import ROLE_PERMISSIONS, ROLE_DESK_MAP
        if isinstance(member_id, str) and member_id.startswith("admin-"):
            aid = member_id.split("-", 1)[1]
            au = self.fs.get_doc("admin_users", aid)
            if not au or not au.get("is_active", True):
                return None
            raw_role = str(au.get("role") or "SUPER_ADMIN").upper()
            is_super = raw_role in ("SUPER_ADMIN", "TECHNOLOGY_SYSTEMS_LEAD")
            admin_roles = (
                [
                    "SUPER_ADMIN", "PRESIDENT", "GENERAL_SECRETARY",
                    "FINANCIAL_SECRETARY", "TREASURER",
                    "TECHNOLOGY_SYSTEMS_LEAD", "LEGAL_COMPLIANCE_LEAD",
                ]
                if is_super
                else [raw_role]
            )
            perms_set = set()
            for r_name in admin_roles:
                perms_set.update(ROLE_PERMISSIONS.get(r_name, []))
            custom_perms = au.get("permissions") or []
            if isinstance(custom_perms, str):
                custom_perms = json.loads(custom_perms)
            for cp in custom_perms:
                perms_set.add(cp)
            if raw_role in ("SUPER_ADMIN", "PRESIDENT"):
                perms_set.add("manage_admin_users")
                perms_set.add("manage_officers")

            linked_member = None
            if au.get("linked_member_id"):
                lm = self.fs.get_doc("members", str(au["linked_member_id"]))
                if lm:
                    linked_member = {
                        "id": lm.get("id"),
                        "member_code": lm.get("member_code"),
                        "first_name": lm.get("first_name"),
                        "last_name": lm.get("last_name"),
                        "email": lm.get("email"),
                        "status": lm.get("status"),
                    }

            authorized_desks = list(ROLE_DESK_MAP.get(raw_role, ["governance"]))
            for cp in custom_perms:
                if isinstance(cp, str) and cp.startswith("desk:"):
                    d_name = cp.split(":", 1)[1]
                    if d_name not in authorized_desks:
                        authorized_desks.append(d_name)

            fn_parts = (au.get("full_name") or "").split()
            return {
                "id": f"admin-{au['id']}",
                "admin_id": au["id"],
                "username": au.get("username"),
                "member_code": "ADMIN",
                "email": au.get("email"),
                "first_name": fn_parts[0] if fn_parts else "Executive",
                "last_name": " ".join(fn_parts[1:]) if len(fn_parts) > 1 else "Officer",
                "full_name": au.get("full_name"),
                "membership_status": "SYSTEM_ADMINISTRATOR",
                "is_admin_only": True,
                "primary_role": raw_role,
                "must_change_password": bool(au.get("must_change_password", False)),
                "is_executive": True,
                "roles": sorted(set(admin_roles)),
                "authorized_desks": authorized_desks,
                "linked_member": linked_member,
                "permissions": sorted(perms_set),
            }

        m = self.fs.get_doc("members", str(member_id))
        if not m:
            return None
        role_docs = {str(r.get("id")): r for r in self.fs.list_collection("roles", page_size=100)}
        raw_roles = m.get("roles") or ["MEMBER"]
        norm_roles = []
        perms_set = set(ROLE_PERMISSIONS.get("MEMBER", []))
        auth_desks: List[str] = []
        for rr in raw_roles:
            rr_str = str(rr)
            if rr_str.isdigit() and rr_str in role_docs:
                rname = str(role_docs[rr_str].get("role_name") or "MEMBER").upper()
            else:
                rname = rr_str.upper()
            norm_roles.append(rname)
            perms_set.update(ROLE_PERMISSIONS.get(rname, []))
            for cp in (role_docs.get(rr_str, {}).get("permissions") or []):
                perms_set.add(cp)
            for dk in ROLE_DESK_MAP.get(rname, []):
                if dk not in auth_desks:
                    auth_desks.append(dk)
        if "MEMBER" not in norm_roles:
            norm_roles.append("MEMBER")
        exec_roles = [r for r in norm_roles if r != "MEMBER"]
        primary_role = exec_roles[0] if exec_roles else "MEMBER"
        is_active = (m.get("status") == "ACTIVE")
        reg_status = m.get("registration_verification_status")
        reg_paid = bool(
            m.get("registration_fee_paid", False)
            or (is_active and reg_status not in ("UNPAID", "REJECTED", "RECEIPT_UPLOADED"))
        )
        kyc_pct = int(m.get("kyc_completion_percent") or (100 if is_active else 0))
        return {
            "id": m["id"],
            "member_code": m.get("member_code", ""),
            "email": m.get("email"),
            "first_name": m.get("first_name"),
            "last_name": m.get("last_name"),
            "full_name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
            "membership_status": m.get("status"),
            "admission_date": m.get("admission_date") or (str(m.get("created_at") or "")[:10] or None),
            "created_at": m.get("created_at"),
            "registration_fee_paid": reg_paid,
            "kyc_completion_percent": kyc_pct,
            "email_verified": bool(m.get("email_verified", False)),
            "firebase_uid": m.get("firebase_uid"),
            "must_change_password": bool(m.get("must_change_password", False)),
            "is_executive": bool(exec_roles),
            "is_admin_only": False,
            "primary_role": primary_role,
            "authorized_desks": auth_desks,
            "executive_portfolio": None,
            "roles": sorted(set(norm_roles)),
            "permissions": sorted(perms_set) if is_active else [],
        }

    def mark_firebase_email_verified(self, member_id: int, firebase_uid: str, email: str) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self.fs.set_doc("members", str(member_id), {
            "email_verified": True,
            "firebase_uid": str(firebase_uid or ""),
            "email_verified_at": now_iso,
            "updated_at": now_iso,
        })
        return {"status": "success", "email_verified": True, "firebase_uid": firebase_uid}

    def change_password(self, member_id: Any, old_password: str, new_password: str) -> Dict[str, Any]:
        if len(new_password or "") < 8:
            raise ValueError("New password must be at least 8 characters long.")
        if isinstance(member_id, str) and member_id.startswith("admin-"):
            aid = member_id.split("-", 1)[1]
            au = self.fs.get_doc("admin_users", aid)
            if not au or not verify_password(old_password, au.get("password_hash")):
                raise ValueError("Current password is incorrect.")
            self.fs.set_doc("admin_users", aid, {"password_hash": hash_password(new_password), "must_change_password": False})
            return {"status": "success", "message": "Executive password updated."}

        m = self.fs.get_doc("members", str(member_id))
        if not m or not verify_password(old_password, m.get("password_hash")):
            raise ValueError("Current password is incorrect.")
        self.fs.set_doc("members", str(member_id), {"password_hash": hash_password(new_password), "must_change_password": False})
        return {"status": "success", "message": "Member password updated."}

    def _get_member_label_map(self) -> Dict[int, Dict[str, Any]]:
        now = time.time()
        cache = getattr(self, "_member_label_cache", None)
        if cache and (now - cache.get("ts", 0)) < 120:
            return cache["data"]
        members: List[Dict[str, Any]] = []
        try:
            r = requests.post(
                f"{self.fs.docs_url}:runQuery",
                headers=self.fs._headers(),
                json={
                    "structuredQuery": {
                        "from": [{"collectionId": "members"}],
                        "select": {
                            "fields": [
                                {"fieldPath": "id"},
                                {"fieldPath": "full_name"},
                                {"fieldPath": "first_name"},
                                {"fieldPath": "last_name"},
                                {"fieldPath": "member_code"},
                            ]
                        },
                        "limit": 500,
                    }
                },
                timeout=15,
            )
            if r.status_code == 200:
                for item in r.json():
                    if "document" in item:
                        members.append(_decode_doc(item["document"]))
        except Exception:
            members = []
        member_map: Dict[int, Dict[str, Any]] = {}
        for m in members:
            try:
                mid = int(m.get("id") or 0)
            except Exception:
                continue
            fname = str(m.get("full_name") or "").strip() or f"{m.get('first_name') or ''} {m.get('last_name') or ''}".strip()
            member_map[mid] = {
                "member_name": fname or str(m.get("member_code") or f"Member #{mid}"),
                "member_code": str(m.get("member_code") or f"ID-{mid}"),
            }
        if member_map:
            self._member_label_cache = {"ts": now, "data": member_map}
        return member_map

    @staticmethod
    def _consolidated_payment_key(txn: Dict[str, Any], member_id: Any = None) -> str:
        """Canonical key that consolidates one actual payment into a single row.

        The ledger splits a single remittance across multiple bucket rows. Those
        rows share a real ``channel_reference``; when that reference is blank or
        is itself a generated ``TXN-`` ref they instead share the same
        ``created_at`` second, so we fall back to a batch key. This mirrors the
        grouping used by ``get_recent_transactions`` so that the Consolidated
        views, the mobile history, and Financial Health all agree on "one payment".
        """
        mid = member_id if member_id is not None else txn.get("member_id")
        ttype = str(txn.get("transaction_type") or "CREDIT").upper()
        cref = str(txn.get("channel_reference") or "").strip()
        tref = str(txn.get("transaction_ref") or "").strip()
        if not cref or cref == tref or cref.startswith("TXN-"):
            batch_ts = str(txn.get("created_at") or txn.get("transaction_date") or "")[:19]
            return f"BATCH|{mid}|{ttype}|{batch_ts}"
        return f"REF|{mid}|{ttype}|{cref}"

    def get_recent_transactions(self, limit: int = 15, consolidated: bool = False, search: Optional[str] = None, since: Optional[str] = None) -> List[Dict[str, Any]]:
        """Ledger audit trail. Pass `since` (ISO-8601) for offline-first PWA
        incremental delta sync so only rows created/updated after the last sync
        are returned."""
        txns = self.fs.list_collection("transactions", page_size=500)
        member_map = self._get_member_label_map()

        enriched: List[Dict[str, Any]] = []
        for t in txns:
            row = dict(t)
            try:
                mid = int(row.get("member_id") or 0)
            except Exception:
                mid = 0
            minfo = member_map.get(mid) or {}
            if not row.get("member_name"):
                row["member_name"] = minfo.get("member_name") or (f"Member #{mid}" if mid else "Society")
            if not row.get("member_code"):
                row["member_code"] = minfo.get("member_code") or (f"ID-{mid}" if mid else "-")
            _pm = str(row.get("payment_method") or "").strip()
            _bn = str(row.get("bank_name") or "").strip()
            if _bn and _pm.upper() in ("", "BANK_TRANSFER", "POLARIS_BANK_TRANSFER", "MANUAL_BANK_TRANSFER"):
                row["payment_method"] = f"DIRECT_TRANSFER: {_bn}"
            enriched.append(row)

        if since and since.strip():
            s = since.strip()
            enriched = [
                t for t in enriched
                if str(t.get("updated_at") or "") > s or str(t.get("created_at") or "") > s
            ]

        if search and search.strip():
            q = search.strip().lower()
            enriched = [
                t for t in enriched
                if q in str(t.get("transaction_ref", "")).lower()
                or q in str(t.get("channel_reference", "")).lower()
                or q in str(t.get("narration", "")).lower()
                or q in str(t.get("member_name", "")).lower()
                or q in str(t.get("member_code", "")).lower()
            ]

        enriched.sort(key=lambda x: (str(x.get("created_at", "")), int(x.get("id") or 0)), reverse=True)
        if not consolidated:
            return enriched[:limit]

        grouped: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for t in enriched:
            mid = int(t.get("member_id") or 0)
            cref = str(t.get("channel_reference") or "").strip()
            tref = str(t.get("transaction_ref") or "").strip()
            gkey = self._consolidated_payment_key(t, member_id=mid)

            amt_kobo = int(t.get("amount_kobo") or naira_to_kobo(t.get("amount") or 0.0))
            cat = str(t.get("ledger_category") or "SAVINGS").upper()
            if gkey not in grouped:
                grouped[gkey] = {
                    **t,
                    "group_key": gkey,
                    "channel_reference": cref if (cref and not cref.startswith("TXN-")) else (tref or gkey),
                    "amount_kobo": 0,
                    "amount": 0.0,
                    "distributions": [],
                    "child_transaction_ids": [],
                }
                order.append(gkey)
            grp = grouped[gkey]
            grp["amount_kobo"] += amt_kobo
            grp["amount"] = kobo_to_naira(grp["amount_kobo"])
            grp["child_transaction_ids"].append(t.get("id"))
            grp["distributions"].append({
                "id": t.get("id"),
                "transaction_ref": tref,
                "category": cat,
                "amount": kobo_to_naira(amt_kobo),
            })

        return [grouped[k] for k in order[:limit]]

    def log_manual_bank_payment(
        self,
        member_id: int,
        amount: float,
        payment_date: str,
        payment_reference: str,
        narration: str = "",
        receipt_file_path: Optional[str] = None,
        receipt_mime_type: Optional[str] = None,
        bank_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        amt_kobo = naira_to_kobo(amount)
        if amt_kobo <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        ref = (payment_reference or f"POL-{secrets.token_hex(4).upper()}").strip()
        lock_id = f"manual_pmt_ref__{ref}"

        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")

        tx = self.fs.begin_transaction()
        try:
            if self.fs.get_doc("_unique_locks", lock_id, transaction=tx):
                raise ValueError(f"Duplicate payment reference '{ref}'.")
            pid = self.fs.next_seq("manual_bank_payments")
            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            doc = {
                "id": pid,
                "member_id": member_id,
                "member_code": m["member_code"],
                "member_name": f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
                "phone": m.get("phone"),
                "amount_kobo": amt_kobo,
                "amount": kobo_to_naira(amt_kobo),
                "payment_date": payment_date,
                "bank_name": (bank_name or "Polaris Bank Limited").strip(),
                "payment_reference": ref,
                "narration": str(narration or "")[:255],
                "receipt_file_path": receipt_file_path,
                "receipt_mime_type": receipt_mime_type,
                "status": "PENDING_RECONCILIATION",
                "created_at": now_iso,
            }
            writes = [
                {"update": {"name": self.fs.doc_path("manual_bank_payments", str(pid)), "fields": _encode_fields(doc)}},
                {
                    "update": {
                        "name": self.fs.doc_path("_unique_locks", lock_id),
                        "fields": _encode_fields({"payment_id": pid, "created_at": now_iso}),
                    },
                    "currentDocument": {"exists": False},
                },
            ]
            self.fs.commit_transaction(tx, writes)
            return doc
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def get_inward_upload_queue(self) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("manual_bank_payments", "status", "PENDING_RECONCILIATION", limit=200)
        rows.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        seen_keys = set()
        for r in rows:
            r["raw_status"] = r.get("status")
            r["status"] = "UPLOADED"
            if not r.get("receipt_url") and r.get("receipt_file_path"):
                r["receipt_url"] = r.get("receipt_file_path")
            seen_keys.add((int(r.get("member_id") or 0), str(r.get("payment_reference") or "").strip().upper()))

        reg_members = self.fs.query_eq("members", "registration_verification_status", "RECEIPT_UPLOADED", limit=100)
        reg_fee_total = 3000.0
        if reg_members:
            try:
                cfg = self.get_system_config() if hasattr(self, "get_system_config") else {}
                reg_fee_total = float((cfg or {}).get("REGISTRATION_FEE") or 2000.0) + float((cfg or {}).get("PASSBOOK_FEE") or 1000.0)
            except Exception:
                reg_fee_total = 3000.0
        for m in reg_members:
            mid = int(m.get("id") or 0)
            ref = str(m.get("registration_payment_reference") or f"REG-{m.get('member_code') or mid}").strip()
            if (mid, ref.upper()) in seen_keys:
                continue
            fname = str(m.get("full_name") or "").strip() or f"{m.get('first_name') or ''} {m.get('last_name') or ''}".strip()
            rows.append({
                "id": -mid,
                "linked_payment_id": None,
                "is_registration_upload": True,
                "member_id": mid,
                "member_code": m.get("member_code") or f"WMC-{mid}",
                "member_name": fname or f"Member #{mid}",
                "phone": m.get("phone"),
                "amount": reg_fee_total,
                "payment_date": str(m.get("updated_at") or m.get("created_at") or "")[:10],
                "bank_name": str(m.get("registration_bank_name") or "").strip() or "Polaris Bank Limited (Registration)",
                "payment_reference": ref,
                "narration": "Statutory Registration & Passbook Onboarding Fee",
                "receipt_url": m.get("registration_receipt_url"),
                "status": "UPLOADED",
                "raw_status": "RECEIPT_UPLOADED",
                "created_at": m.get("updated_at") or m.get("created_at") or "",
            })
        return rows

    def process_simplified_remittance(
        self,
        member_id: int,
        source: str = "MANUAL",
        transaction_type: str = "CREDIT",
        payment_date: str = "",
        total_amount: float = 0.0,
        payment_ref: str = "",
        narration: str = "",
        allocations: Optional[Dict[str, float]] = None,
        linked_payment_id: Optional[int] = None,
        officer_id: Optional[int] = None,
        allow_registration_override: bool = False,
        _external_cursor=None,
        debit_category: Optional[str] = None,
        is_administrative: bool = False,
        admin_gl_code: Optional[str] = None,
        transfer_source_account: Optional[str] = None,
        transfer_dest_account: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        apply_bank_charges: bool = False,
        loan_id: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        ACID Firestore waterfall distribution + balanced double-entry GL posting:
          - Enforces exact sum(allocations_kobo) == total_kobo
          - Enforces idempotency lock when idempotency_key is provided
          - Updates savings_accounts / share_accounts / welfare_accounts atomically
          - Writes verified transactions + balanced journal_entry (debit_kobo == credit_kobo)
        """
        total_kobo = naira_to_kobo(total_amount)
        if total_kobo <= 0:
            raise ValueError("Total remittance amount must be greater than zero.")

        if is_administrative and admin_gl_code:
            ttype = str(transaction_type or "CREDIT").upper()
            amt = kobo_to_naira(total_kobo)
            lines = (
                [
                    {"account_code": "1010", "entry_type": "DEBIT", "amount": amt},
                    {"account_code": str(admin_gl_code), "entry_type": "CREDIT", "amount": amt},
                ]
                if ttype == "CREDIT"
                else [
                    {"account_code": str(admin_gl_code), "entry_type": "DEBIT", "amount": amt},
                    {"account_code": "1010", "entry_type": "CREDIT", "amount": amt},
                ]
            )
            je = self._post_journal_entry_with_cursor(
                None,
                entry_date=payment_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                source_module="ADMIN_GL_MATCH",
                source_reference=payment_ref or f"ADM-GL-{secrets.token_hex(4).upper()}",
                narration=narration or f"Administrative GL {ttype} ({admin_gl_code})",
                lines=lines,
                created_by=officer_id,
                approved_by=officer_id,
                status="POSTED",
            )
            return {"status": "success", "journal_entry_id": je["id"], "payment_ref": je["source_reference"], "is_administrative": True, "admin_gl_code": admin_gl_code}

        _cat_aliases = {
            "SAVINGS": "SAVINGS",
            "REGULAR_SAVINGS": "SAVINGS",
            "SHARES": "SHARE_CAPITAL",
            "SHARE_CAPITAL": "SHARE_CAPITAL",
            "WELFARE": "WELFARE_FUND",
            "WELFARE_FUND": "WELFARE_FUND",
            "ADMIN_LEVY": "ADMINISTRATIVE_LEVY",
            "ADMINISTRATIVE_LEVY": "ADMINISTRATIVE_LEVY",
            "TARGET_SAVINGS": "TARGET_SAVINGS",
            "REGISTRATION_FEE": "REGISTRATION_FEE",
            "LOAN": "LOAN_REPAYMENT",
            "LOAN_REPAYMENT": "LOAN_REPAYMENT",
            "FINES": "FINES",
        }
        alloc_kobo: Dict[str, int] = {}
        for raw_k, raw_v in (allocations or {}).items():
            vk = naira_to_kobo(raw_v)
            if vk <= 0:
                continue
            canon_k = _cat_aliases.get(str(raw_k or "").strip().upper(), str(raw_k or "").strip().upper())
            alloc_kobo[canon_k] = alloc_kobo.get(canon_k, 0) + vk
        if sum(alloc_kobo.values()) != total_kobo:
            raise ValueError("Allocation breakdown total does not match total remittance amount.")

        clean_idem = str(idempotency_key).strip() if idempotency_key and str(idempotency_key).strip() else None
        lock_id = f"remit_idem__{clean_idem}" if clean_idem else None
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        gl_credit_map = {
            "SAVINGS": "2010",
            "TARGET_SAVINGS": "2020",
            "WELFARE_FUND": "2030",
            "SHARE_CAPITAL": "3010",
            "ADMINISTRATIVE_LEVY": "4070",
            "REGISTRATION_FEE": "4020",
            "LOAN_REPAYMENT": "1110",
            "FINES": "4030",
        }

        tx = self.fs.begin_transaction()
        try:
            if lock_id and self.fs.get_doc("_unique_locks", lock_id, transaction=tx):
                raise ValueError(f"Duplicate remittance posting blocked (idempotency_key={clean_idem}).")
            clean_ref_u = str(payment_ref or "").strip().upper()
            if clean_ref_u and not is_administrative and not kwargs.get("_allow_existing_ref"):
                existing_txns = self.fs.query_eq("transactions", "member_id", int(member_id), limit=200)
                if any(
                    str(et.get("status") or "").upper() != "REVERSED"
                    and str(et.get("channel_reference") or "").strip().upper() == clean_ref_u
                    for et in existing_txns
                ):
                    raise ValueError(f"Duplicate payment reference '{payment_ref}' is already posted for this member.")

            sav = self.fs.get_doc("savings_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "total_balance_kobo": 0, "encumbered_balance_kobo": 0}
            shr = self.fs.get_doc("share_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "units_held": 0, "paid_up_amount_kobo": 0, "is_minimum_met": False, "benefits_qualified": False}
            wlf = self.fs.get_doc("welfare_accounts", str(member_id), transaction=tx) or {"member_id": member_id, "total_contributed_kobo": 0}

            writes: List[Dict[str, Any]] = []
            debit_gl = "2040" if str(source or "").upper() == "SUSPENSE_2040" else "1010"
            gl_lines: List[Dict[str, Any]] = [{
                "account_code": debit_gl,
                "entry_type": "DEBIT",
                "amount_kobo": total_kobo,
                "amount": kobo_to_naira(total_kobo),
            }]
            created_txns: List[str] = []

            # Derive the payment channel/method from the remittance source so that
            # every channel is reported accurately (Squad checkout, DVA inflow,
            # direct bank transfer with specific bank name, suspense clearing, etc.).
            _src_up = str(source or "").strip().upper()
            _bank_label = str(kwargs.get("bank_name") or "").strip()
            if "DVA" in _src_up:
                _pmethod = "SQUAD_DVA"
            elif "SQUAD" in _src_up or _src_up in ("ONLINE_GATEWAY", "ONLINE", "GATEWAY", "CHECKOUT", "WEB"):
                _pmethod = "SQUAD_ONLINE"
            elif _src_up in ("SUSPENSE_2040", "SUSPENSE"):
                _pmethod = "SUSPENSE_2040"
            elif "INTERNAL" in _src_up:
                _pmethod = "INTERNAL_SET_OFF"
            elif _src_up.startswith("DIRECT_DEBIT"):
                _pmethod = "DIRECT_DEBIT"
            elif _bank_label:
                _pmethod = f"DIRECT_TRANSFER: {_bank_label}"
            else:
                _pmethod = "POLARIS_BANK_TRANSFER"

            for cat, amt_kobo in alloc_kobo.items():
                tid = self.fs.next_seq("transactions")
                tref = f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{tid:05d}"
                created_txns.append(tref)
                txn_doc = {
                    "id": tid,
                    "transaction_ref": tref,
                    "member_id": member_id,
                    "transaction_type": "CREDIT",
                    "ledger_category": cat,
                    "amount_kobo": amt_kobo,
                    "amount": kobo_to_naira(amt_kobo),
                    "payment_method": _pmethod,
                    "bank_name": _bank_label or None,
                    "channel_reference": payment_ref,
                    "narration": str(narration or "")[:255],
                    "status": "VERIFIED",
                    "verified_by_officer_id": officer_id,
                    "transaction_date": payment_date,
                    "created_at": now_iso,
                }
                writes.append({"update": {"name": self.fs.doc_path("transactions", str(tid)), "fields": _encode_fields(txn_doc)}})

                if cat == "SAVINGS":
                    sav["total_balance_kobo"] = int(sav.get("total_balance_kobo", 0)) + amt_kobo
                    sav["total_balance"] = kobo_to_naira(sav["total_balance_kobo"])
                    enc_kobo = int(sav.get("encumbered_balance_kobo") or 0)
                    sav["available_balance"] = kobo_to_naira(max(0, sav["total_balance_kobo"] - enc_kobo))
                    sav["last_updated"] = now_iso
                elif cat == "SHARE_CAPITAL":
                    shr["paid_up_amount_kobo"] = int(shr.get("paid_up_amount_kobo", 0)) + amt_kobo
                    shr["paid_up_amount"] = kobo_to_naira(shr["paid_up_amount_kobo"])
                    shr["units_held"] = shr["paid_up_amount_kobo"] // 100_000  # NGN 1,000 per share unit
                    shr["is_minimum_met"] = shr["units_held"] >= 5
                    shr["benefits_qualified"] = shr["units_held"] >= 5
                    shr["last_updated"] = now_iso
                elif cat == "WELFARE_FUND":
                    base_wlf_kobo = max(int(wlf.get("total_contributed_kobo") or 0), naira_to_kobo(wlf.get("cumulative_contributions") or 0))
                    wlf["total_contributed_kobo"] = base_wlf_kobo + amt_kobo
                    wlf["total_contributed"] = kobo_to_naira(wlf["total_contributed_kobo"])
                    wlf["cumulative_contributions"] = wlf["total_contributed"]
                    wlf["last_updated"] = now_iso
                elif cat == "REGISTRATION_FEE":
                    m_reg = self.fs.get_doc("members", str(member_id), transaction=tx)
                    if m_reg:
                        m_reg["registration_fee_paid"] = True
                        m_reg["registration_verification_status"] = "CONFIRMED"
                        m_reg["registration_verified_by"] = officer_id
                        m_reg["registration_paid_at"] = now_iso
                        m_reg["updated_at"] = now_iso
                        writes.append({"update": {"name": self.fs.doc_path("members", str(member_id)), "fields": _encode_fields(m_reg)}})

                gl_lines.append({
                    "account_code": gl_credit_map.get(cat, "2040"),
                    "entry_type": "CREDIT",
                    "amount_kobo": amt_kobo,
                    "amount": kobo_to_naira(amt_kobo),
                })

            writes.append({"update": {"name": self.fs.doc_path("savings_accounts", str(member_id)), "fields": _encode_fields(sav)}})
            writes.append({"update": {"name": self.fs.doc_path("share_accounts", str(member_id)), "fields": _encode_fields(shr)}})
            writes.append({"update": {"name": self.fs.doc_path("welfare_accounts", str(member_id)), "fields": _encode_fields(wlf)}})

            # Balanced Double-Entry Journal Entry
            debit_sum = sum(l["amount_kobo"] for l in gl_lines if l["entry_type"] == "DEBIT")
            credit_sum = sum(l["amount_kobo"] for l in gl_lines if l["entry_type"] == "CREDIT")
            if debit_sum != credit_sum:
                raise RuntimeError("Double-entry imbalance detected.")

            je_id = self.fs.next_seq("journal_entries")
            je_doc = {
                "id": je_id,
                "entry_number": f"JE-{datetime.now(timezone.utc).year}-{je_id:05d}",
                "entry_date": payment_date,
                "source_module": "REMITTANCE_WATERFALL",
                "source_reference": payment_ref,
                "narration": narration,
                "total_debit_kobo": debit_sum,
                "total_credit_kobo": credit_sum,
                "total_debit": kobo_to_naira(debit_sum),
                "total_credit": kobo_to_naira(credit_sum),
                "is_balanced": True,
                "status": "POSTED",
                "lines": gl_lines,
                "created_by": officer_id,
                "created_at": now_iso,
            }
            writes.append({"update": {"name": self.fs.doc_path("journal_entries", str(je_id)), "fields": _encode_fields(je_doc)}})

            if linked_payment_id and int(linked_payment_id) > 0:
                pmt = self.fs.get_doc("manual_bank_payments", str(linked_payment_id), transaction=tx)
                if pmt:
                    pmt["status"] = "VERIFIED"
                    pmt["verified_by_officer_id"] = officer_id
                    pmt["verified_at"] = now_iso
                    writes.append({"update": {"name": self.fs.doc_path("manual_bank_payments", str(linked_payment_id)), "fields": _encode_fields(pmt)}})

            if lock_id:
                writes.append({
                    "update": {"name": self.fs.doc_path("_unique_locks", lock_id), "fields": _encode_fields({"je_id": je_id, "created_at": now_iso})},
                    "currentDocument": {"exists": False},
                })

            self.fs.commit_transaction(tx, writes)
            if str(transaction_type or "CREDIT").upper() == "CREDIT":
                try:
                    _pm_str = str(payment_date or now_iso)
                    _pm_month = _pm_str[:7]
                    _toc_cfg = self.get_toc_points_settings()
                    if float(allocations.get("SAVINGS") or 0.0) > 0:
                        _ev = "timely_savings" if self._is_payment_on_time_for_toc(_pm_str, _toc_cfg) else "late_savings"
                        self.record_toc_point_event(member_id, _ev, _pm_month, f"Monthly contribution ({payment_date})")
                    if float(allocations.get("LOAN_REPAYMENT") or 0.0) > 0:
                        self.record_toc_point_event(member_id, "on_time_loan", str(channel_ref or je_id), f"Loan repayment ({channel_ref or je_id})")
                except Exception:
                    pass
            # Synthetic negative linked IDs (-<member_id>) are registration/passbook
            # receipt uploads from the inward-upload queue: after crediting, confirm
            # the member's registration so the queue row is cleared.
            if linked_payment_id and int(linked_payment_id) < 0:
                try:
                    self.verify_registration_payment(member_id=abs(int(linked_payment_id)), officer_id=officer_id, approved=True)
                except Exception:
                    pass
            susp_id = kwargs.get("suspense_deposit_id")
            if susp_id:
                try:
                    susp_doc = self.fs.get_doc("floating_suspense_deposits", str(susp_id)) or {}
                    m_doc = self.fs.get_doc("members", str(member_id)) or {}
                    self.fs.set_doc("floating_suspense_deposits", str(susp_id), {
                        "status": "CLAIMED",
                        "claimed_by_member_id": member_id,
                        "allocated_member_id": member_id,
                        "claimed_by_name": f"{m_doc.get('first_name', '')} {m_doc.get('last_name', '')}".strip(),
                        "claimed_by_code": m_doc.get("member_code", ""),
                        "updated_at": now_iso,
                    })
                    if susp_doc.get("statement_line_id"):
                        self.fs.set_doc("bank_statement_lines", str(susp_doc["statement_line_id"]), {
                            "match_status": "RECONCILED",
                            "matched_member_id": member_id,
                            "matched_transaction_ref": payment_ref or je_doc["entry_number"],
                            "reconciled_at": now_iso,
                        })
                except Exception:
                    pass
            if not is_administrative and member_id:
                try:
                    from email_service import dispatch_transaction_alert_email
                    dispatch_transaction_alert_email(
                        db=self,
                        member_id=int(member_id),
                        direction=str(transaction_type or "CREDIT").upper(),
                        total_amount=kobo_to_naira(total_kobo),
                        reference=payment_ref or je_doc["entry_number"],
                        narration=narration,
                        breakdown={k: kobo_to_naira(v) for k, v in alloc_kobo.items()},
                        transaction_date=payment_date,
                    )
                except Exception:
                    pass
            return {"status": "success", "journal_entry": je_doc["entry_number"], "transactions": created_txns}
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    def submit_loan_appeal(
        self,
        loan_id: int,
        member_id: int,
        appeal_comments: str,
        attached_document_path: Optional[str] = None,
        document_name: Optional[str] = None,
        document_mime_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        if len((appeal_comments or "").strip()) < 10:
            raise ValueError("Appeal statement must be at least 10 characters.")
        loan = self.fs.get_doc("loans", str(loan_id))
        if not loan or int(loan.get("member_id", -1)) != int(member_id):
            raise ValueError("Loan application not found for this member.")
        appeal_id = self.fs.next_seq("loan_appeals")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        appeal = {
            "id": appeal_id,
            "loan_id": loan_id,
            "member_id": member_id,
            "appeal_comments": appeal_comments.strip(),
            "attached_document_path": attached_document_path,
            "document_name": document_name,
            "document_mime_type": document_mime_type,
            "status": "PENDING_REVIEW",
            "created_at": now_iso,
        }
        self.fs.set_doc("loan_appeals", str(appeal_id), appeal)
        return {"status": "success", "data": appeal}

    def get_loan_appeals(self, loan_id: Optional[int] = None) -> List[Dict[str, Any]]:
        if loan_id is not None:
            return self.fs.query_eq("loan_appeals", "loan_id", int(loan_id), limit=50)
        return self.fs.list_collection("loan_appeals", page_size=100)

    def get_trial_balance(self, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        entries = [
            je for je in self.fs.list_collection("journal_entries", page_size=500)
            if str(je.get("status", "")).upper() in ("POSTED", "CONFIRMED")
        ]
        coa = self.fs.list_collection("chart_of_accounts", page_size=200)
        by_acc: Dict[str, Dict[str, int]] = {}
        total_debit_kobo = 0
        total_credit_kobo = 0
        for je in entries:
            if as_of_date and str(je.get("entry_date", "")) > as_of_date:
                continue
            for line in je.get("lines") or []:
                code = str(line.get("account_code") or line.get("account_id"))
                amt = int(line.get("amount_kobo", 0))
                ltype = str(line.get("entry_type") or line.get("line_type") or "").upper()
                slot = by_acc.setdefault(code, {"debit_kobo": 0, "credit_kobo": 0})
                if ltype == "DEBIT":
                    slot["debit_kobo"] += amt
                    total_debit_kobo += amt
                else:
                    slot["credit_kobo"] += amt
                    total_credit_kobo += amt
        rows = [
            {"account_code": code, "debit": kobo_to_naira(v["debit_kobo"]), "credit": kobo_to_naira(v["credit_kobo"])}
            for code, v in sorted(by_acc.items())
        ]
        accounts = []
        grand_td_kobo = 0
        grand_tc_kobo = 0
        for c in sorted(coa, key=lambda x: str(x.get("account_code", ""))):
            code = str(c.get("account_code", ""))
            v = by_acc.get(code, {"debit_kobo": 0, "credit_kobo": 0})
            d_kobo, c_kobo = v["debit_kobo"], v["credit_kobo"]
            if d_kobo == 0 and c_kobo == 0:
                continue
            net_kobo = d_kobo - c_kobo
            td_kobo = net_kobo if net_kobo > 0 else 0
            tc_kobo = -net_kobo if net_kobo < 0 else 0
            grand_td_kobo += td_kobo
            grand_tc_kobo += tc_kobo
            accounts.append({
                "id": c.get("id"),
                "account_code": code,
                "account_name": c.get("account_name", code),
                "account_type": c.get("account_type", "ASSET"),
                "total_debit": kobo_to_naira(d_kobo),
                "total_credit": kobo_to_naira(c_kobo),
                "trial_debit": kobo_to_naira(td_kobo),
                "trial_credit": kobo_to_naira(tc_kobo),
            })
        return {
            "as_of_date": as_of_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "rows": rows,
            "accounts": accounts,
            "total_debit": kobo_to_naira(total_debit_kobo),
            "total_credit": kobo_to_naira(total_credit_kobo),
            "grand_total_debit": kobo_to_naira(grand_td_kobo),
            "grand_total_credit": kobo_to_naira(grand_tc_kobo),
            "variance": round(abs(kobo_to_naira(grand_td_kobo - grand_tc_kobo)), 2),
            "is_balanced": grand_td_kobo == grand_tc_kobo and total_debit_kobo == total_credit_kobo,
        }

    # ── Phase 3: System, Notifications, Audit, Credit Committee, Exits & Dividends ──
    def get_system_config(self) -> Dict[str, Any]:
        docs = self.fs.list_collection("system_config", page_size=100)
        return {d.get("config_key", d.get("_doc_id")): d.get("config_value") for d in docs}

    def get_system_config_full(self) -> List[Dict[str, Any]]:
        return self.fs.list_collection("system_config", page_size=100)

    def update_system_config_item(self, config_key: str = None, new_value: Any = None, updated_by_user_id: Any = None, key: str = None, value: Any = None, officer_id: Any = None, **kwargs) -> Dict[str, Any]:
        k = config_key or key
        v = new_value if new_value is not None else value
        doc = {"config_key": k, "config_value": str(v), "updated_by": updated_by_user_id or officer_id, "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
        self.fs.set_doc("system_config", k, doc)
        return doc

    DEFAULT_TOC_POINTS_CONFIG: Dict[str, Any] = {
        "enabled": True,
        "floor_at_zero": True,
        "due_day_mode": "last_day",
        "due_day": 28,
        "points": {
            "timely_savings": 10,
            "late_savings": -20,
            "on_time_loan": 15,
            "loan_arrears": -30,
            "marketplace_trade": 5,
            "verified_referral": 10,
        },
        "tiers": {
            "bronze_min": 0,
            "silver_min": 100,
            "gold_min": 250,
            "platinum_min": 500,
        },
    }

    def get_toc_points_settings(self) -> Dict[str, Any]:
        import json as _json
        base = {
            "enabled": True,
            "floor_at_zero": True,
            "due_day_mode": self.DEFAULT_TOC_POINTS_CONFIG["due_day_mode"],
            "due_day": self.DEFAULT_TOC_POINTS_CONFIG["due_day"],
            "points": dict(self.DEFAULT_TOC_POINTS_CONFIG["points"]),
            "tiers": dict(self.DEFAULT_TOC_POINTS_CONFIG["tiers"]),
        }
        try:
            doc = self.fs.get_doc("system_config", "TOC_POINTS_CONFIG")
            raw = (doc or {}).get("config_value")
            if raw:
                parsed = _json.loads(raw) if isinstance(raw, str) else dict(raw)
                if "enabled" in parsed:
                    base["enabled"] = bool(parsed["enabled"])
                if "floor_at_zero" in parsed:
                    base["floor_at_zero"] = bool(parsed["floor_at_zero"])
                if parsed.get("due_day_mode") in ("last_day", "custom_day"):
                    base["due_day_mode"] = parsed["due_day_mode"]
                if parsed.get("due_day") is not None:
                    base["due_day"] = max(1, min(31, int(parsed["due_day"])))
                if isinstance(parsed.get("points"), dict):
                    for k, v in parsed["points"].items():
                        if k in base["points"]:
                            base["points"][k] = int(v)
                if isinstance(parsed.get("tiers"), dict):
                    for k, v in parsed["tiers"].items():
                        if k in base["tiers"]:
                            base["tiers"][k] = int(v)
        except Exception:
            pass
        return base

    def update_toc_points_settings(self, cfg: Dict[str, Any], officer_id: Any = None) -> Dict[str, Any]:
        import json as _json
        merged = self.get_toc_points_settings()
        if "enabled" in cfg:
            merged["enabled"] = bool(cfg["enabled"])
        if "floor_at_zero" in cfg:
            merged["floor_at_zero"] = bool(cfg["floor_at_zero"])
        if cfg.get("due_day_mode") in ("last_day", "custom_day"):
            merged["due_day_mode"] = cfg["due_day_mode"]
        if cfg.get("due_day") is not None:
            merged["due_day"] = max(1, min(31, int(cfg["due_day"])))
        if isinstance(cfg.get("points"), dict):
            for k, v in cfg["points"].items():
                if k in merged["points"]:
                    merged["points"][k] = int(v)
        if isinstance(cfg.get("tiers"), dict):
            for k, v in cfg["tiers"].items():
                if k in merged["tiers"]:
                    merged["tiers"][k] = int(v)
        self.update_system_config_item("TOC_POINTS_CONFIG", _json.dumps(merged), updated_by_user_id=officer_id)
        return merged

    @staticmethod
    def _toc_month_cutoff_day(ym: str, cfg: Dict[str, Any]) -> int:
        import calendar
        try:
            y, m = int(ym[:4]), int(ym[5:7])
            last_dom = calendar.monthrange(y, m)[1]
        except Exception:
            last_dom = 28
        if str(cfg.get("due_day_mode") or "last_day") == "last_day":
            return last_dom
        return min(last_dom, max(1, int(cfg.get("due_day") or 28)))

    @classmethod
    def _is_payment_on_time_for_toc(cls, payment_date_str: str, cfg: Dict[str, Any]) -> bool:
        s = str(payment_date_str or "")
        ym = s[:7]
        try:
            day = int(s[8:10])
        except Exception:
            return True
        return day <= cls._toc_month_cutoff_day(ym, cfg)

    @staticmethod
    def _compute_toc_tier(points: int, tiers: Dict[str, int]) -> str:
        pts = int(points or 0)
        if pts >= int(tiers.get("platinum_min", 500)):
            return "PLATINUM"
        if pts >= int(tiers.get("gold_min", 250)):
            return "GOLD"
        if pts >= int(tiers.get("silver_min", 100)):
            return "SILVER"
        return "BRONZE"

    def record_toc_point_event(self, member_id: int, event_type: str, ref_key: str, description: str = "") -> Optional[Dict[str, Any]]:
        cfg = self.get_toc_points_settings()
        if not cfg.get("enabled", True):
            return None
        delta = int((cfg.get("points") or {}).get(event_type, 0))
        if delta == 0:
            return None
        clean_ref = str(ref_key or "").strip().replace("/", "_")
        lock_id = f"toc_evt__{int(member_id)}__{event_type}__{clean_ref}"
        if self.fs.get_doc("_unique_locks", lock_id):
            return None
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            return None
        cur_pts = int(m.get("toc_points") or 0)
        new_pts = cur_pts + delta
        if cfg.get("floor_at_zero", True):
            new_pts = max(0, new_pts)
        new_tier = self._compute_toc_tier(new_pts, cfg.get("tiers") or {})
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        eid = self.fs.next_seq("toc_point_events")
        evt_doc = {
            "id": eid,
            "member_id": int(member_id),
            "event_type": event_type,
            "ref_key": clean_ref,
            "delta": delta,
            "points_before": cur_pts,
            "points_after": new_pts,
            "tier_after": new_tier,
            "description": description,
            "created_at": now_iso,
        }
        self.fs.set_doc("_unique_locks", lock_id, {"event_id": eid, "created_at": now_iso})
        self.fs.set_doc("toc_point_events", str(eid), evt_doc)
        self.fs.set_doc("members", str(member_id), {"toc_points": new_pts, "toc_tier": new_tier, "updated_at": now_iso})
        return evt_doc

    def get_member_toc_points(self, member_id: int) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        cfg = self.get_toc_points_settings()
        pts = int(m.get("toc_points") or 0)
        tier = self._compute_toc_tier(pts, cfg.get("tiers") or {})
        events = self.fs.query_eq("toc_point_events", "member_id", int(member_id), limit=50)
        events.sort(key=lambda x: int(x.get("id") or 0), reverse=True)
        return {"member_id": int(member_id), "toc_points": pts, "toc_tier": tier, "enabled": cfg.get("enabled", True), "events": events}

    def recalculate_all_toc_points(self, officer_id: Any = None) -> Dict[str, Any]:
        """Recalculates TOC Points for every member from their registration/admission month."""
        cfg = self.get_toc_points_settings()
        pts_cfg = cfg.get("points") or {}
        floor_zero = bool(cfg.get("floor_at_zero", True))
        tiers_cfg = cfg.get("tiers") or {}
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat().replace("+00:00", "Z")
        cur_ym = now_dt.strftime("%Y-%m")

        members = self.fs.list_collection("members", page_size=500)
        txns = self.fs.list_collection("transactions", page_size=1000)
        orders = self.fs.list_collection("marketplace_orders", page_size=500)

        # Group savings credits (earliest date per member+month) and loan repayments
        sav_by_mem_ym: Dict[int, Dict[str, str]] = {}
        loan_refs_by_mem: Dict[int, set] = {}
        for t in txns:
            if str(t.get("status") or "").upper() == "REVERSED":
                continue
            if str(t.get("transaction_type") or "CREDIT").upper() != "CREDIT":
                continue
            try:
                mid = int(t.get("member_id") or 0)
            except Exception:
                continue
            if mid <= 0:
                continue
            cat = str(t.get("ledger_category") or "").upper()
            pdate = str(t.get("transaction_date") or t.get("created_at") or "")[:10]
            if cat == "SAVINGS" and len(pdate) >= 7:
                ym = pdate[:7]
                m_map = sav_by_mem_ym.setdefault(mid, {})
                if ym not in m_map or pdate < m_map[ym]:
                    m_map[ym] = pdate
            elif cat == "LOAN_REPAYMENT":
                ref = str(t.get("channel_reference") or t.get("transaction_ref") or t.get("id") or "")
                if ref:
                    loan_refs_by_mem.setdefault(mid, set()).add(ref)

        orders_by_mem: Dict[int, int] = {}
        for o in orders:
            try:
                mid = int(o.get("buyer_member_id") or 0)
            except Exception:
                continue
            if mid > 0 and str(o.get("status") or "").upper() != "CANCELLED":
                orders_by_mem[mid] = orders_by_mem.get(mid, 0) + 1

        referrals_by_sponsor: Dict[int, int] = {}
        for m in members:
            if str(m.get("status") or "").upper() == "ACTIVE":
                ref_mid = m.get("referred_by_member_id") or m.get("sponsor_member_id")
                if ref_mid:
                    try:
                        sp = int(ref_mid)
                        referrals_by_sponsor[sp] = referrals_by_sponsor.get(sp, 0) + 1
                    except Exception:
                        pass

        def _iter_months(start_ym: str, end_ym: str):
            try:
                sy, sm = int(start_ym[:4]), int(start_ym[5:7])
                ey, em = int(end_ym[:4]), int(end_ym[5:7])
            except Exception:
                return []
            res = []
            y, m_num = sy, sm
            while (y, m_num) <= (ey, em) and len(res) < 120:
                res.append(f"{y:04d}-{m_num:02d}")
                m_num += 1
                if m_num > 12:
                    m_num = 1
                    y += 1
            return res

        updated_count = 0
        for m in members:
            try:
                mid = int(m.get("id") or 0)
            except Exception:
                continue
            if mid <= 0:
                continue
            reg_raw = str(m.get("admission_date") or m.get("created_at") or cur_ym)
            reg_ym = reg_raw[:7] if len(reg_raw) >= 7 else cur_ym
            score = 0
            mem_sav = sav_by_mem_ym.get(mid, {})
            for ym in _iter_months(reg_ym, cur_ym):
                if ym in mem_sav:
                    ev = "timely_savings" if self._is_payment_on_time_for_toc(mem_sav[ym], cfg) else "late_savings"
                    score += int(pts_cfg.get(ev, 0))
                elif ym < cur_ym:
                    # Completed past month with no savings payment -> missed month
                    score += int(pts_cfg.get("late_savings", 0))
                if floor_zero:
                    score = max(0, score)

            for _ in loan_refs_by_mem.get(mid, set()):
                score += int(pts_cfg.get("on_time_loan", 0))
                if floor_zero:
                    score = max(0, score)

            for _ in range(orders_by_mem.get(mid, 0)):
                score += int(pts_cfg.get("marketplace_trade", 0))
                if floor_zero:
                    score = max(0, score)

            for _ in range(referrals_by_sponsor.get(mid, 0)):
                score += int(pts_cfg.get("verified_referral", 0))
                if floor_zero:
                    score = max(0, score)

            tier = self._compute_toc_tier(score, tiers_cfg)
            self.fs.set_doc("members", str(mid), {"toc_points": score, "toc_tier": tier, "updated_at": now_iso})
            updated_count += 1

        return {"status": "success", "recalculated_members": updated_count, "due_day_mode": cfg.get("due_day_mode")}

    def get_login_prompts_for_user(self, user_id: Any, member_code: str = "", roles: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        return []

    def record_member_last_seen(
        self,
        member_id: Any,
        channel: str = "WEB",
        ip_address: str = "",
        location: str = "",
        device: str = "",
    ) -> None:
        try:
            mid = int(member_id)
        except Exception:
            return
        if mid <= 0:
            return
        ch = "LITE" if str(channel or "").upper() in ("LITE", "APK", "MOBILE") else "WEB"
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        patch: Dict[str, Any] = {
            "last_seen_at": now_iso,
            "last_seen_channel": ch,
            "last_seen_ip": str(ip_address or "").strip() or None,
            "last_seen_location": str(location or "").strip() or None,
            "last_seen_device": str(device or "").strip()[:120] or None,
        }
        if ch == "LITE":
            patch["last_seen_lite_at"] = now_iso
        else:
            patch["last_seen_web_at"] = now_iso
        self.fs.set_doc("members", str(mid), patch)

    @staticmethod
    def _extract_dob_mm_dd(dob_raw: Any) -> Optional[Tuple[int, int]]:
        s = str(dob_raw or "").strip()
        if not s:
            return None
        s_date = s[:10].replace("/", "-")
        parts = s_date.split("-")
        try:
            if len(parts) == 3:
                if len(parts[0]) == 4:  # YYYY-MM-DD
                    return int(parts[1]), int(parts[2])
                if len(parts[2]) == 4:  # DD-MM-YYYY
                    return int(parts[1]), int(parts[0])
            if len(parts) == 2:  # MM-DD
                return int(parts[0]), int(parts[1])
        except Exception:
            return None
        return None

    def run_daily_birthday_wishes(self, target_date: Optional[Any] = None) -> Dict[str, Any]:
        """Sends personalized Happy Birthday email + Web/Lite app notification at 12:00 AM WAT."""
        import calendar as _cal
        from datetime import timedelta as _td
        wat_tz = timezone(_td(hours=1))
        now_wat = datetime.now(wat_tz)
        today_wat = target_date if target_date is not None else now_wat.date()
        yr = today_wat.year
        mo = today_wat.month
        dy = today_wat.day
        is_leap = _cal.isleap(yr)

        members = self.fs.list_collection("members", page_size=500)
        celebrants = 0
        emails_sent = 0
        notifs_sent = 0

        for m in members:
            status_u = str(m.get("status") or "").upper()
            if status_u in ("EXITED", "EXPELLED", "SUSPENDED"):
                continue
            mm_dd = self._extract_dob_mm_dd(m.get("date_of_birth"))
            if not mm_dd:
                continue
            b_mo, b_dy = mm_dd
            # Match exact MM-DD (or Feb 29 on Feb 28 in non-leap years)
            if not ((b_mo == mo and b_dy == dy) or (not is_leap and b_mo == 2 and b_dy == 29 and mo == 2 and dy == 28)):
                continue
            try:
                mid = int(m.get("id") or 0)
            except Exception:
                continue
            if mid <= 0:
                continue

            lock_id = f"birthday_wish__{mid}__{yr}"
            if self.fs.get_doc("_unique_locks", lock_id):
                continue

            first = str(m.get("first_name") or "").strip()
            last = str(m.get("last_name") or "").strip()
            member_name = (f"{first} {last}".strip() or str(m.get("full_name") or "").strip() or "Valued Member")
            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self.fs.set_doc("_unique_locks", lock_id, {"member_id": mid, "year": yr, "sent_at": now_iso})
            celebrants += 1

            short_notif = (
                f"Dear {member_name}, Today we celebrate you! 🥳 Everyone at Wealthbridge Cooperative wishes you "
                f"happiness, good health, greater achievements and abundant blessings. WEALTHBRIDGE – Grow Together, Prosper Together! 💚💙"
            )
            try:
                self.create_notification(
                    recipient_type="MEMBER",
                    title=f"🎂 Happy Birthday, {member_name}!",
                    message=short_notif,
                    category="BIRTHDAY",
                    severity="SUCCESS",
                    recipient_id=mid,
                    reference_type="BIRTHDAY",
                    reference_id=f"{yr}-{mo:02d}-{dy:02d}",
                    action_route="dashboard",
                )
                notifs_sent += 1
            except Exception:
                pass

            try:
                import push_service
                push_service.dispatch_push_notification(
                    db=self,
                    recipient_type="MEMBER",
                    title=f"🎂 Happy Birthday, {member_name}!",
                    message="Today we celebrate you! Wishing you a wonderful birthday and a prosperous new year. 💚💙",
                    recipient_id=mid,
                    category="BIRTHDAY",
                    severity="SUCCESS",
                    action_route="dashboard",
                )
            except Exception:
                pass

            email_addr = str(m.get("email") or "").strip()
            if email_addr:
                try:
                    from email_service import dispatch_birthday_email
                    if dispatch_birthday_email(email_addr, member_name):
                        emails_sent += 1
                except Exception:
                    pass

        return {"status": "success", "date_wat": f"{yr:04d}-{mo:02d}-{dy:02d}", "celebrants": celebrants, "notifications_sent": notifs_sent, "emails_sent": emails_sent}

    def log_audit_event(self, user_id: Any, actor_name: str, actor_role: str, action: str, resource_type: str, resource_id: str, details_before=None, details_after=None, **kwargs) -> None:
        aid = self.fs.next_seq("audit_logs")
        self.fs.set_doc("audit_logs", str(aid), {
            "id": aid,
            "user_id": user_id,
            "actor_name": actor_name,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "resource_id": str(resource_id),
            "details_before": details_before,
            "details_after": details_after,
            "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })

    def get_audit_logs(self, limit: int = 100, offset: int = 0, actor_id: Any = None, action: Optional[str] = None, resource_type: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        logs = self.fs.list_collection("audit_logs", page_size=max(100, limit + offset))
        if action:
            logs = [l for l in logs if l.get("action") == action]
        if resource_type:
            logs = [l for l in logs if l.get("resource_type") == resource_type]
        logs.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        return logs[offset:offset + limit]

    def create_notification(
        self,
        recipient_type: str,
        title: str,
        message: str,
        recipient_id: Any = None,
        category: str = "SYSTEM",
        severity: str = "INFO",
        target_roles: Optional[List[str]] = None,
        reference_type: Optional[str] = None,
        reference_id: Optional[str] = None,
        action_route: Optional[str] = None,
        exclude_member_id: Any = None,
    ) -> Dict[str, Any]:
        nid = self.fs.next_seq("system_notifications")
        rtype = str(recipient_type or "MEMBER").upper()
        if rtype == "MEMBER" and recipient_id is None:
            raise ValueError("recipient_id is required for MEMBER notifications.")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        doc = {
            "id": nid,
            "recipient_type": rtype,
            "recipient_id": int(recipient_id) if (rtype == "MEMBER" and str(recipient_id).isdigit()) else (str(recipient_id) if recipient_id is not None else None),
            "member_id": int(recipient_id) if (rtype == "MEMBER" and str(recipient_id).isdigit()) else None,
            "exclude_member_id": str(exclude_member_id) if exclude_member_id is not None else None,
            "target_roles": [str(r).strip().upper() for r in (target_roles or []) if str(r).strip()],
            "category": str(category or "SYSTEM").upper(),
            "title": str(title or "").strip(),
            "message": str(message or "").strip(),
            "severity": str(severity or "INFO").upper(),
            "reference_type": reference_type,
            "reference_id": str(reference_id) if reference_id is not None else None,
            "action_route": action_route,
            "is_read": False,
            "is_cleared": False,
            "read_by": [],
            "cleared_by": [],
            "created_at": now_iso,
        }
        self.fs.set_doc("system_notifications", str(nid), doc)
        return doc

    def _can_user_access_notification(
        self,
        doc: Dict[str, Any],
        user_id: Any,
        is_admin: bool = False,
        user_roles: Optional[List[str]] = None,
        is_admin_only: bool = False,
    ) -> bool:
        rtype = str(doc.get("recipient_type") or "MEMBER").upper()
        uid_str = str(user_id)
        if rtype == "MEMBER":
            if is_admin_only:
                return False
            rec_id = doc.get("recipient_id") if doc.get("recipient_id") is not None else doc.get("member_id")
            return rec_id is not None and str(rec_id) == uid_str
        if rtype == "ALL_MEMBERS":
            if is_admin_only:
                return False
            excl = doc.get("exclude_member_id")
            return excl is None or str(excl) != uid_str
        if rtype in ("EXCO", "ALL_ADMIN", "OFFICER"):
            if not is_admin:
                return False
            targets = {str(r).strip().upper() for r in (doc.get("target_roles") or []) if str(r).strip()}
            if not targets:
                return True
            roles = {str(r).strip().upper() for r in (user_roles or []) if str(r).strip()}
            return bool({"SUPER_ADMIN", "PRESIDENT"}.intersection(roles) or targets.intersection(roles))
        return False

    def _load_notification_snapshot(self) -> List[Dict[str, Any]]:
        """Returns every `system_notifications` document, backed by a shared TTL cache.

        Within NOTIF_CACHE_TTL_SECONDS the cached snapshot is served with ZERO
        Firestore reads. On expiry the refresh is incremental: only documents whose
        created_at is newer than the cached watermark are fetched via a range query
        (fs.query_gt). A full resync runs every NOTIF_FULL_RESYNC_SECONDS so
        in-place mutations (read_by / cleared_by) are not missed. If a single
        incremental fetch hits the page limit, the next refresh is forced to be a
        full resync so nothing is silently skipped.
        """
        now = time.time()
        snap = _NOTIF_SNAPSHOT
        if snap["docs"] and (now - snap["ts"]) < NOTIF_CACHE_TTL_SECONDS:
            return list(snap["docs"].values())
        with _NOTIF_SNAPSHOT_LOCK:
            now = time.time()
            if snap["docs"] and (now - snap["ts"]) < NOTIF_CACHE_TTL_SECONDS:
                return list(snap["docs"].values())
            try:
                incremental = (
                    snap["docs"]
                    and snap["watermark"]
                    and (now - snap["last_full"]) < NOTIF_FULL_RESYNC_SECONDS
                )
                if incremental:
                    fresh = self.fs.query_gt(
                        "system_notifications", "created_at", snap["watermark"], limit=200
                    )
                    merged = dict(snap["docs"])
                    for d in fresh:
                        merged[str(d.get("id"))] = d
                        ca = str(d.get("created_at") or "")
                        if ca > snap["watermark"]:
                            snap["watermark"] = ca
                    snap["docs"] = merged
                    # A full page of new docs implies more may follow; resync next time.
                    if len(fresh) >= 200:
                        snap["last_full"] = 0.0
                else:
                    docs = self.fs.list_collection("system_notifications", page_size=200)
                    snap["docs"] = {str(d.get("id")): d for d in docs}
                    snap["watermark"] = max((str(d.get("created_at") or "") for d in docs), default="")
                    snap["last_full"] = now
                snap["ts"] = now
            except Exception as e:
                logger.warning(f"[NOTIF CACHE] refresh failed; serving stale snapshot: {e}")
            return list(snap["docs"].values())

    def get_notifications(
        self,
        user_id: Any = None,
        is_admin: bool = False,
        member_id: Any = None,
        user_roles: Optional[List[str]] = None,
        is_admin_only: bool = False,
        since: Optional[str] = None,
        **kwargs,
    ) -> List[Dict[str, Any]]:
        uid = user_id if user_id is not None else member_id
        uid_str = str(uid)
        all_docs = self._load_notification_snapshot()
        visible: List[Dict[str, Any]] = []
        for d in all_docs:
            if not self._can_user_access_notification(d, uid, is_admin=is_admin, user_roles=user_roles, is_admin_only=is_admin_only):
                continue
            rtype = str(d.get("recipient_type") or "MEMBER").upper()
            if rtype == "MEMBER":
                if d.get("is_cleared"):
                    continue
                is_read = bool(d.get("is_read", False))
            else:
                cleared_by = {str(x) for x in (d.get("cleared_by") or [])}
                if uid_str in cleared_by:
                    continue
                read_by = {str(x) for x in (d.get("read_by") or [])}
                is_read = uid_str in read_by
            item = dict(d)
            item["is_read"] = is_read
            item["scope"] = "MARKETPLACE" if rtype == "ALL_MEMBERS" else ("PERSONAL" if rtype == "MEMBER" else "EXCO")
            visible.append(item)
        if since and since.strip():
            s = since.strip()
            visible = [d for d in visible if str(d.get("created_at") or "") > s]
        visible.sort(key=lambda x: (str(x.get("created_at", "")), int(x.get("id") or 0)), reverse=True)
        return visible[:60]

    def _update_notification_state(self, notification_id: int, user_id: Any, is_admin: bool = False, is_read: Optional[bool] = None, clear: Optional[bool] = None) -> bool:
        doc = self.fs.get_doc("system_notifications", str(notification_id))
        if not doc:
            return False
        uid_str = str(user_id)
        rtype = str(doc.get("recipient_type") or "MEMBER").upper()
        if rtype == "MEMBER":
            rec_id = doc.get("recipient_id") if doc.get("recipient_id") is not None else doc.get("member_id")
            if rec_id is None or str(rec_id) != uid_str:
                return False
            patch: Dict[str, Any] = {}
            if is_read is not None:
                patch["is_read"] = bool(is_read)
            if clear is not None:
                patch["is_cleared"] = bool(clear)
            self.fs.set_doc("system_notifications", str(notification_id), patch)
            return True
        if rtype == "ALL_MEMBERS" or (rtype in ("EXCO", "ALL_ADMIN", "OFFICER") and is_admin):
            patch = {}
            if is_read is not None:
                rb = {str(x) for x in (doc.get("read_by") or [])}
                if is_read:
                    rb.add(uid_str)
                else:
                    rb.discard(uid_str)
                patch["read_by"] = sorted(rb)
            if clear is not None:
                cb = {str(x) for x in (doc.get("cleared_by") or [])}
                if clear:
                    cb.add(uid_str)
                else:
                    cb.discard(uid_str)
                patch["cleared_by"] = sorted(cb)
            self.fs.set_doc("system_notifications", str(notification_id), patch)
            return True
        return False

    def mark_notification_as_read(self, notification_id: int, user_id: Any = None, member_id: Any = None, is_admin: bool = False, **kwargs) -> bool:
        uid = user_id if user_id is not None else member_id
        return self._update_notification_state(notification_id, uid, is_admin=is_admin, is_read=True)

    def mark_notification_as_unread(self, notification_id: int, user_id: Any = None, is_admin: bool = False, **kwargs) -> bool:
        return self._update_notification_state(notification_id, user_id, is_admin=is_admin, is_read=False)

    def clear_notification(self, notification_id: int, user_id: Any = None, is_admin: bool = False, **kwargs) -> bool:
        return self._update_notification_state(notification_id, user_id, is_admin=is_admin, clear=True)

    def mark_all_notifications_read(self, user_id: Any, is_admin: bool = False, user_roles: Optional[List[str]] = None, is_admin_only: bool = False) -> int:
        items = self.get_notifications(user_id=user_id, is_admin=is_admin, user_roles=user_roles, is_admin_only=is_admin_only)
        count = 0
        for it in items:
            if not it.get("is_read") and self._update_notification_state(int(it["id"]), user_id, is_admin=is_admin, is_read=True):
                count += 1
        return count

    def clear_all_notifications(self, user_id: Any, is_admin: bool = False, user_roles: Optional[List[str]] = None, is_admin_only: bool = False) -> int:
        items = self.get_notifications(user_id=user_id, is_admin=is_admin, user_roles=user_roles, is_admin_only=is_admin_only)
        count = 0
        for it in items:
            if self._update_notification_state(int(it["id"]), user_id, is_admin=is_admin, clear=True):
                count += 1
        return count

    def get_active_loan_products(self, include_inactive: bool = False, **kwargs) -> List[Dict[str, Any]]:
        if include_inactive:
            return self.fs.list_collection("loan_products", page_size=50)
        return self.fs.query_eq("loan_products", "is_active", True, limit=50)

    def get_loans_for_review(self, officer_role: Optional[str] = None, officer_id: Any = None, is_president: bool = False, status_filter: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        loans = self.fs.list_collection("loans", page_size=200)
        if status_filter:
            loans = [l for l in loans if l.get("status") == status_filter]
        else:
            loans = [
                l for l in loans
                if str(l.get("status") or "").upper() in ("PENDING", "UNDER_APPEAL")
                and str(l.get("loan_category") or "").upper() != "UTILITY_VENDING"
            ]
        try:
            mmap = {int(m["id"]): m for m in self.fs.list_collection("members", page_size=500) if m.get("id") is not None}
            for l in loans:
                m = mmap.get(int(l.get("member_id") or 0)) or {}
                l["member_toc_points"] = int(m.get("toc_points") or 0)
                l["member_toc_tier"] = str(m.get("toc_tier") or "BRONZE")
        except Exception:
            pass
        loans.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        return loans

    def review_loan_application(self, loan_id: int, officer_id: Any, officer_role: str, action: str, comments: str = "", is_president_override: bool = False, **kwargs) -> Dict[str, Any]:
        loan = self.fs.get_doc("loans", str(loan_id))
        if not loan:
            raise ValueError("Loan application not found.")
        act = (action or "").upper()
        if act not in ("APPROVE", "DECLINE"):
            raise ValueError("Action must be APPROVE or DECLINE.")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        steps = list(loan.get("approval_steps") or [])
        steps.append({"officer_id": officer_id, "officer_role": officer_role, "action": act, "comments": comments, "at": now_iso})
        if act == "DECLINE":
            loan["status"] = "DECLINED"
            loan["decline_reason"] = comments or "Declined by Credit Committee"
        else:
            progress = min(100, int(loan.get("approval_progress", 0)) + 50)
            loan["approval_progress"] = progress
            loan["status"] = "APPROVED" if progress >= 100 else "STAGE_2_EXECUTIVE_APPROVAL"
        loan["approval_steps"] = steps
        self.fs.set_doc("loans", str(loan_id), loan)
        return {"status": "success", "data": loan}

    def resolve_loan_appeal(self, appeal_id: int, officer_id: Any, officer_role: str, action: str, review_response: str) -> Dict[str, Any]:
        appeal = self.fs.get_doc("loan_appeals", str(appeal_id))
        if not appeal:
            raise ValueError("Appeal not found.")
        act = (action or "").upper()
        if act not in ("REINSTATE", "UPHOLD"):
            raise ValueError("Action must be REINSTATE or UPHOLD.")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        appeal.update({"status": act, "reviewed_by": officer_id, "officer_role": officer_role, "review_response": review_response, "reviewed_at": now_iso})
        self.fs.set_doc("loan_appeals", str(appeal_id), appeal)
        if act == "REINSTATE":
            loan = self.fs.get_doc("loans", str(appeal["loan_id"]))
            if loan:
                loan["status"] = "STAGE_1_CREDIT_VETTING"
                self.fs.set_doc("loans", str(appeal["loan_id"]), loan)
        return {"status": "success", "data": appeal}

    def submit_member_exit_request(self, member_id: int, reason: str, **kwargs) -> Dict[str, Any]:
        eid = self.fs.next_seq("member_exits")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        doc = {"id": eid, "member_id": member_id, "reason": reason, "status": "PENDING_REVIEW", "created_at": now_iso}
        self.fs.set_doc("member_exits", str(eid), doc)
        return {"status": "success", "data": doc}

    def get_pending_exits_for_review(self) -> List[Dict[str, Any]]:
        return self.fs.query_eq("member_exits", "status", "PENDING_REVIEW", limit=100)

    def get_dividend_periods(self) -> List[Dict[str, Any]]:
        return self.fs.list_collection("dividend_periods", page_size=50)

    def get_member_dividend_history(self, member_id: int) -> List[Dict[str, Any]]:
        return self.fs.query_eq("dividend_allocations", "member_id", member_id, limit=50)

    # ── Phase 4: Members, Admin RBAC, Accounting & Marketplace (?since=) ──
    def get_member_profile(self, member_id: int, viewer_roles: Optional[List[str]] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        clean = {k: v for k, v in m.items() if k != "password_hash"}
        nok = m.get("next_of_kin") or {}
        if not nok:
            noks = self.fs.query_eq("next_of_kin", "member_id", int(member_id), limit=1)
            nok = noks[0] if noks else {}
        bd = {
            "personal_info": bool(m.get("first_name") and m.get("last_name") and m.get("gender") and m.get("date_of_birth")),
            "identification": bool(m.get("identification_number") or m.get("bvn")),
            "contact_info": bool(m.get("email") and m.get("phone") and m.get("residential_address")),
            "passport_photo": bool(m.get("passport_photo")),
            "banking_details": bool(m.get("bank_name") and m.get("bank_account_number")),
            "next_of_kin": bool(nok.get("full_name") and nok.get("phone")),
        }
        pct = int(m.get("kyc_completion_percent") or round((sum(1 for v in bd.values() if v) / len(bd)) * 100))
        return {
            **clean,
            "member": clean,
            "next_of_kin": nok,
            "kyc_completion_percent": pct,
            "kyc_breakdown": bd,
            "is_contact_pending": str(m.get("contact_change_status") or "").upper() in ("PENDING", "PENDING_APPROVAL"),
        }

    def update_member_profile(self, member_id: int, data: Optional[Dict[str, Any]] = None, updates: Optional[Dict[str, Any]] = None, **kwargs) -> Dict[str, Any]:
        m = self.fs.get_doc("members", str(member_id))
        if not m:
            raise ValueError("Member not found.")
        patch_src = dict(data if data is not None else (updates or kwargs))
        if "phone_number" in patch_src and "phone" not in patch_src:
            patch_src["phone"] = patch_src.pop("phone_number")
        if "national_id_nin" in patch_src and "identification_number" not in patch_src:
            patch_src["identification_number"] = patch_src.pop("national_id_nin")
        if "sponsor_phone" in patch_src:
            raw_sp = str(patch_src.pop("sponsor_phone") or "").strip()
            existing_sp_id = m.get("referred_by_member_id") or m.get("sponsor_member_id")
            existing_sp_phone = str(m.get("sponsor_phone") or "").strip()
            if existing_sp_id:
                if raw_sp and raw_sp != existing_sp_phone:
                    raise ValueError("Sponsor has already been recorded and cannot be edited.")
            elif raw_sp:
                sp = self._find_sponsor_by_phone(raw_sp, exclude_member_id=member_id)
                if not sp:
                    raise ValueError("Sponsor phone number not found among existing members. Leave blank if you were not referred.")
                patch_src["referred_by_member_id"] = int(sp["id"])
                patch_src["sponsor_member_id"] = int(sp["id"])
                patch_src["sponsor_phone"] = raw_sp
                if str(m.get("status") or "").upper() == "ACTIVE" and hasattr(self, "record_toc_point_event"):
                    try:
                        self.record_toc_point_event(int(sp["id"]), "verified_referral", str(member_id), f"Referred member {m.get('member_code') or member_id} linked")
                    except Exception:
                        pass
        if "nominees" in patch_src and patch_src["nominees"] is not None:
            raw_noms = list(patch_src["nominees"] or [])
            cleaned_noms = []
            total_pct = 0.0
            for idx_n, nom in enumerate(raw_noms, start=1):
                if not isinstance(nom, dict):
                    raise ValueError(f"Nominee #{idx_n} must be an object.")
                nm = str(nom.get("full_name") or "").strip()
                if not nm:
                    raise ValueError(f"Nominee #{idx_n} full name is required.")
                try:
                    pct = round(float(nom.get("share_percent") or 0), 2)
                except Exception:
                    raise ValueError(f"Nominee #{idx_n} share percentage must be numeric.")
                if pct <= 0 or pct > 100:
                    raise ValueError(f"Nominee #{idx_n} share percentage must be between 1% and 100%.")
                total_pct = round(total_pct + pct, 2)
                cleaned_noms.append({
                    "full_name": nm,
                    "relationship": str(nom.get("relationship") or "").strip(),
                    "phone": str(nom.get("phone") or "").strip(),
                    "share_percent": pct,
                })
            if cleaned_noms and abs(total_pct - 100.0) > 0.01:
                raise ValueError(f"Nominee share percentages must sum to 100% (currently {total_pct}%).")
            patch_src["nominees"] = cleaned_noms

        sensitive_map = {
            "email": "pending_email",
            "phone": "pending_phone",
            "residential_address": "pending_address",
            "bank_name": "pending_bank_name",
            "bank_account_number": "pending_bank_account_number",
            "bank_account_name": "pending_bank_account_name",
        }
        sensitive_changed = False
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        for live_key, pending_key in sensitive_map.items():
            if live_key not in patch_src:
                continue
            raw_new = patch_src.pop(live_key)
            if raw_new is None:
                continue
            new_val = str(raw_new).strip()
            if live_key == "email":
                new_val = new_val.lower()
            cur_val = str(m.get(live_key) or "").strip()
            if live_key == "email":
                cur_val = cur_val.lower()
            if not new_val:
                continue
            if cur_val and new_val != cur_val:
                m[pending_key] = new_val
                sensitive_changed = True
            elif not cur_val:
                m[live_key] = new_val

        if sensitive_changed:
            m["contact_change_status"] = "PENDING_APPROVAL"
            m["contact_change_requested_at"] = now_iso
            m["contact_change_approvals"] = []

        allowed = {k: v for k, v in patch_src.items() if k not in ("id", "member_code", "password_hash", "status")}
        m.update(allowed)
        m["updated_at"] = now_iso
        self.fs.set_doc("members", str(member_id), m)
        if sensitive_changed and hasattr(self, "log_audit_event"):
            self.log_audit_event(
                user_id=member_id,
                actor_name=f"{m.get('first_name', '')} {m.get('last_name', '')}".strip(),
                actor_role="MEMBER",
                action="SENSITIVE_DATA_CHANGE_REQUESTED",
                resource_type="MEMBER",
                resource_id=str(member_id),
                details_after={k: m.get(k) for k in sensitive_map.values() if m.get(k)},
            )
        return {
            "status": "success",
            "contact_change_pending": sensitive_changed,
            "data": {k: v for k, v in m.items() if k != "password_hash"},
        }

    def list_members(self, status_filter: Optional[str] = None, search: Optional[str] = None) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("members", page_size=300)
        savs = {str(s.get("member_id", s.get("_doc_id"))): s for s in self.fs.list_collection("savings_accounts", page_size=300)}
        shrs = {str(s.get("member_id", s.get("_doc_id"))): s for s in self.fs.list_collection("share_accounts", page_size=300)}
        wlfs = {str(w.get("member_id", w.get("_doc_id"))): w for w in self.fs.list_collection("welfare_accounts", page_size=300)}
        toc_cfg = self.get_toc_points_settings()
        toc_tiers = toc_cfg.get("tiers") or {}
        if status_filter:
            rows = [r for r in rows if r.get("status") == status_filter]
        if search and search.strip():
            q = search.strip().lower()
            rows = [r for r in rows if q in str(r.get("member_code", "")).lower() or q in str(r.get("email", "")).lower() or q in str(r.get("first_name", "")).lower() or q in str(r.get("last_name", "")).lower()]
        out = []
        for r in rows:
            mid = str(r.get("id", r.get("_doc_id")))
            sv = savs.get(mid, {})
            sh = shrs.get(mid, {})
            wf = wlfs.get(mid, {})
            nok = r.get("next_of_kin") or {}
            clean = {k: v for k, v in r.items() if k != "password_hash"}
            clean["full_name"] = f"{r.get('first_name', '')} {r.get('last_name', '')}".strip()
            clean["membership_status"] = r.get("status")
            clean["has_passport_photo"] = bool(r.get("passport_photo"))
            clean["savings_balance"] = kobo_to_naira(sv.get("total_balance_kobo", 0)) if "total_balance_kobo" in sv else float(sv.get("total_balance") or 0.0)
            clean["share_units"] = int(sh.get("units_held") or 0)
            clean["share_equity_paid"] = kobo_to_naira(sh.get("paid_up_amount_kobo", 0)) if "paid_up_amount_kobo" in sh else float(sh.get("paid_up_amount") or 0.0)
            clean["benefits_qualified"] = bool(sh.get("benefits_qualified", False))
            clean["welfare_balance"] = float(wf.get("cumulative_contributions") or wf.get("total_contributed") or 0.0)
            clean["nok_name"] = nok.get("full_name")
            clean["nok_relationship"] = nok.get("relationship")
            clean["nok_phone"] = nok.get("phone")
            clean["nok_address"] = nok.get("residential_address")
            t_pts = int(r.get("toc_points") or 0)
            clean["toc_points"] = t_pts
            clean["toc_tier"] = self._compute_toc_tier(t_pts, toc_tiers)
            out.append(clean)
        out.sort(key=lambda x: int(x.get("id", 0)))
        return out

    def list_admin_users(self) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("admin_users", page_size=100)
        return [{k: v for k, v in r.items() if k != "password_hash"} for r in rows]

    def get_chart_of_accounts(self, account_type: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        rows = self.fs.list_collection("chart_of_accounts", page_size=200)
        entries = [
            je for je in self.fs.list_collection("journal_entries", page_size=500)
            if str(je.get("status", "")).upper() in ("POSTED", "CONFIRMED")
        ]
        totals: Dict[str, Dict[str, int]] = {}
        for je in entries:
            for line in je.get("lines") or []:
                code = str(line.get("account_code") or line.get("account_id"))
                amt = int(line.get("amount_kobo", 0))
                ltype = str(line.get("entry_type") or line.get("line_type") or "").upper()
                slot = totals.setdefault(code, {"debit_kobo": 0, "credit_kobo": 0})
                if ltype == "DEBIT":
                    slot["debit_kobo"] += amt
                else:
                    slot["credit_kobo"] += amt
        if account_type and str(account_type).strip():
            at = str(account_type).strip().upper()
            rows = [r for r in rows if str(r.get("account_type", "")).upper() == at]
        for r in rows:
            code = str(r.get("account_code", ""))
            slot = totals.get(code, {"debit_kobo": 0, "credit_kobo": 0})
            dk, ck = slot["debit_kobo"], slot["credit_kobo"]
            atype = str(r.get("account_type", "ASSET")).upper()
            net_kobo = (dk - ck) if atype in ("ASSET", "EXPENSE") else (ck - dk)
            r["total_debit"] = kobo_to_naira(dk)
            r["total_credit"] = kobo_to_naira(ck)
            r["net_balance"] = kobo_to_naira(net_kobo)
        rows.sort(key=lambda x: str(x.get("account_code", "")))
        return rows

    def get_journal_entries(self, status: Optional[str] = None, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("journal_entries", "status", status, limit=limit + offset) if status else self.fs.list_collection("journal_entries", page_size=limit + offset)
        admins = {str(a.get("id")): a.get("full_name") or a.get("username") for a in self.fs.list_collection("admin_users", page_size=100)}
        for r in rows:
            r.setdefault("creator_name", admins.get(str(r.get("created_by")), "System"))
            r.setdefault("approver_name", admins.get(str(r.get("approved_by")), "System") if r.get("approved_by") else None)
        rows.sort(key=lambda x: int(x.get("id", 0)), reverse=True)
        return rows[offset:offset + limit]

    def get_marketplace_catalogue(self, since: Optional[str] = None, q: Optional[str] = None) -> List[Dict[str, Any]]:
        """Supports offline-first PWA ?since= incremental delta sync."""
        prods = self.fs.query_eq("marketplace_products", "listing_status", "PUBLISHED", limit=300)
        if since and since.strip():
            prods = [p for p in prods if str(p.get("updated_at", "")) > since.strip()]
        if q and q.strip():
            ql = q.strip().lower()
            prods = [p for p in prods if ql in str(p.get("product_title", "")).lower() or ql in str(p.get("description", "")).lower()]
        return prods

    def create_marketplace_order(self, member_id: int, product_id: int, quantity: int = 1, idempotency_key: Optional[str] = None) -> Dict[str, Any]:
        if quantity <= 0:
            raise ValueError("Quantity must be positive.")
        clean_idem = str(idempotency_key).strip() if idempotency_key else None
        lock_id = f"mp_order_idem__{member_id}__{clean_idem}" if clean_idem else None
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        tx = self.fs.begin_transaction()
        try:
            if lock_id and self.fs.get_doc("_unique_locks", lock_id, transaction=tx):
                raise ValueError("Duplicate marketplace order blocked.")
            prod = self.fs.get_doc("marketplace_products", str(product_id), transaction=tx)
            if not prod or int(prod.get("stock_quantity", 0)) < quantity:
                raise ValueError("Product unavailable or insufficient stock.")
            unit_kobo = int(prod.get("price_kobo") or naira_to_kobo(prod.get("price", 0)))
            total_kobo = unit_kobo * int(quantity)
            oid = self.fs.next_seq("marketplace_orders")
            order_doc = {
                "id": oid,
                "order_reference": f"MPO-{datetime.now(timezone.utc).year}-{oid:05d}",
                "buyer_member_id": member_id,
                "product_id": product_id,
                "merchant_id": prod.get("merchant_id"),
                "quantity": int(quantity),
                "total_amount_kobo": total_kobo,
                "total_amount": kobo_to_naira(total_kobo),
                "clearing_gl_code": "1050",
                "status": "AWAITING_BUYER_CONFIRMATION",
                "created_at": now_iso,
            }
            prod["stock_quantity"] = int(prod.get("stock_quantity", 0)) - int(quantity)
            prod["updated_at"] = now_iso
            writes = [
                {"update": {"name": self.fs.doc_path("marketplace_orders", str(oid)), "fields": _encode_fields(order_doc)}},
                {"update": {"name": self.fs.doc_path("marketplace_products", str(product_id)), "fields": _encode_fields(prod)}},
            ]
            if lock_id:
                writes.append({"update": {"name": self.fs.doc_path("_unique_locks", lock_id), "fields": _encode_fields({"order_id": oid, "created_at": now_iso})}, "currentDocument": {"exists": False}})
            self.fs.commit_transaction(tx, writes)
            try:
                self.record_toc_point_event(member_id, "marketplace_trade", order_doc["order_reference"], f"CO-CARE order {order_doc['order_reference']}")
            except Exception:
                pass
            return order_doc
        except Exception:
            self.fs.rollback_transaction(tx)
            raise

    # ── Utility Bill Payments (Squad Vending + Pay-Later Loan) ───────────────

    def _ensure_utility_loan_product(self) -> Dict[str, Any]:
        """Returns the DATA_UTILITY_LOAN product, auto-seeding defaults if absent."""
        prods = self.fs.list_collection("loan_products", page_size=100)
        for p in prods:
            if str(p.get("product_code") or "").strip().upper() == "DATA_UTILITY_LOAN":
                return p
        pid = self.fs.next_seq("loan_products")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        doc = {
            "id": pid,
            "product_name": "Data & Utility Loan",
            "product_code": "DATA_UTILITY_LOAN",
            "description": "Instant pay-later credit for Airtime, Data, Electricity & Cable TV, capped at 5% of savings (max NGN 50,000), repaid next payment cycle.",
            "min_membership_months": 0,
            "max_multiplier_of_savings": 0.05,
            "max_principal_ceiling": 50000.0,
            "max_principal_ceiling_kobo": 5000000,
            "admin_cost_fee_percent": 0.0,
            "form_fee": 0.0,
            "min_tenure_months": 1,
            "max_tenure_months": 1,
            "is_active": True,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("loan_products", str(pid), doc)
        return doc

    @staticmethod
    def _utility_membership_months(member_row: Dict[str, Any]) -> int:
        raw_dt = member_row.get("admission_date") or member_row.get("created_at")
        if not raw_dt:
            return 0
        try:
            if isinstance(raw_dt, datetime):
                join_d = raw_dt.date()
            elif isinstance(raw_dt, date):
                join_d = raw_dt
            else:
                join_d = date.fromisoformat(str(raw_dt)[:10])
        except Exception:
            return 0
        today_d = date.today()
        months = (today_d.year - join_d.year) * 12 + (today_d.month - join_d.month)
        if today_d.day < join_d.day:
            months -= 1
        return max(0, months)

    def get_member_utility_eligibility(self, member_id: int) -> Dict[str, Any]:
        product = self._ensure_utility_loan_product()
        sav = self.fs.get_doc("savings_accounts", str(member_id)) or {}
        savings = (
            kobo_to_naira(sav.get("total_balance_kobo", 0))
            if "total_balance_kobo" in sav
            else float(sav.get("total_balance") or 0.0)
        )
        if not product.get("is_active", True):
            return {
                "status": "disabled", "enabled": False, "member_savings": round(savings, 2),
                "limit": 0.0, "remaining": 0.0, "outstanding_utility_debt": 0.0,
                "message": "Bill Payments is currently disabled by the cooperative.",
            }
        multiplier = float(product.get("max_multiplier_of_savings") or 0.0)
        ceiling = float(product.get("max_principal_ceiling") or 0.0)
        limit = savings * multiplier if multiplier > 0 else ceiling
        if ceiling > 0:
            limit = min(limit, ceiling)
        limit = round(max(0.0, limit), 2)

        member_row = self.fs.get_doc("members", str(member_id)) or {}
        membership_months = self._utility_membership_months(member_row)

        member_loans = self.fs.query_eq("loans", "member_id", member_id, limit=200)
        outstanding = 0.0
        for ln in member_loans:
            if str(ln.get("loan_category") or "").upper() != "UTILITY_VENDING":
                continue
            bal = (
                kobo_to_naira(ln.get("outstanding_balance_kobo", 0))
                if "outstanding_balance" not in ln and "outstanding_balance_kobo" in ln
                else float(ln.get("outstanding_balance") or 0.0)
            )
            if bal > 0:
                outstanding += bal
        outstanding = round(outstanding, 2)

        remaining = round(max(0.0, limit - outstanding), 2)
        min_mem = int(product.get("min_membership_months") or 0)
        eligible = membership_months >= min_mem
        return {
            "status": "success",
            "enabled": True,
            "member_savings": round(savings, 2),
            "limit": limit,
            "remaining": remaining,
            "outstanding_utility_debt": outstanding,
            "max_multiplier_of_savings": multiplier,
            "max_principal_ceiling": ceiling,
            "min_membership_months": min_mem,
            "membership_months": membership_months,
            "eligible": eligible,
            "product_name": product.get("product_name"),
            "message": "" if eligible else f"Bill Payments requires at least {min_mem} month(s) of membership.",
        }

    def create_active_utility_loan(self, member_id: int, amount: float, ref: str,
                                   source_vending_ref: Optional[str] = None,
                                   narration: Optional[str] = None) -> Dict[str, Any]:
        amount_dec = Decimal(str(amount))
        if amount_dec <= 0:
            raise ValueError("Utility loan amount must be greater than zero.")
        product = self._ensure_utility_loan_product()
        if source_vending_ref:
            existing = self.fs.query_eq("loans", "source_vending_ref", source_vending_ref, limit=1)
            if existing:
                return {
                    "status": "success",
                    "id": existing[0].get("id"),
                    "loan_reference": existing[0].get("loan_reference"),
                    "deduplicated": True,
                    "mutated": 0,
                }
        profit_pct = Decimal(str(product.get("admin_cost_fee_percent") or 0)) / Decimal("100")
        admin_fee = round(amount_dec * profit_pct, 2)
        total_payable = amount_dec + admin_fee
        anchor = date.today()
        m_idx = anchor.month + 1
        y_off = (m_idx - 1) // 12
        month_val = ((m_idx - 1) % 12) + 1
        year_val = anchor.year + y_off
        due_d = date(year_val, month_val, min(anchor.day, 28))

        loan_id = self.fs.next_seq("loans")
        loan_ref = f"L-WMC-{anchor.year}-{secrets.token_hex(4).upper()}"
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        purpose = narration or f"Data/Utility pay-later purchase ({ref})"
        total_kobo = naira_to_kobo(total_payable)
        principal_kobo = naira_to_kobo(amount_dec)

        loan_doc = {
            "id": loan_id,
            "loan_reference": loan_ref,
            "member_id": member_id,
            "product_id": product.get("id"),
            "product_name": product.get("product_name", "Data & Utility Loan"),
            "principal_amount": float(amount_dec),
            "principal_amount_kobo": principal_kobo,
            "admin_cost_fee": float(admin_fee),
            "total_amount_payable": float(total_payable),
            "total_amount_payable_kobo": total_kobo,
            "tenure_months": 1,
            "monthly_installment": float(total_payable),
            "total_paid": 0.0,
            "outstanding_balance": float(total_payable),
            "outstanding_balance_kobo": total_kobo,
            "status": "ACTIVE",
            "approval_level_percent": 100,
            "approval_progress": 100,
            "current_approval_stage": "AUTO",
            "purpose_narration": purpose,
            "application_date": str(anchor),
            "approval_date": str(anchor),
            "disbursement_date": str(anchor),
            "next_due_date": str(due_d),
            "maturity_date": str(due_d),
            "loan_category": "UTILITY_VENDING",
            "source_vending_ref": source_vending_ref,
            "created_at": now_iso,
        }
        self.fs.set_doc("loans", str(loan_id), loan_doc)

        rep_id = self.fs.next_seq("loan_repayments")
        rep_doc = {
            "id": rep_id,
            "loan_id": loan_id,
            "member_id": member_id,
            "installment_number": 1,
            "due_date": str(due_d),
            "amount_due": float(total_payable),
            "amount_due_kobo": total_kobo,
            "amount_paid": 0.0,
            "status": "PENDING",
            "created_at": now_iso,
        }
        self.fs.set_doc("loan_repayments", str(rep_id), rep_doc)

        tid = self.fs.next_seq("transactions")
        tref = f"TXN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{tid:05d}"
        txn_doc = {
            "id": tid,
            "transaction_ref": tref,
            "member_id": member_id,
            "transaction_type": "DEBIT",
            "ledger_category": "LOAN_DISBURSEMENT",
            "amount_kobo": principal_kobo,
            "amount": float(amount_dec),
            "payment_method": "UTILITY_VENDING",
            "bank_name": "Bill Payments",
            "channel_reference": source_vending_ref or ref,
            "narration": purpose[:255],
            "status": "VERIFIED",
            "verified_by_officer_id": None,
            "transaction_date": str(anchor),
            "created_at": now_iso,
        }
        self.fs.set_doc("transactions", str(tid), txn_doc)
        return {
            "status": "success",
            "id": loan_id,
            "loan_reference": loan_ref,
            "principal_amount": float(amount_dec),
            "total_amount_payable": float(total_payable),
            "due_date": str(due_d),
            "mutated": 1,
        }

    def create_bill_payment(self, reference: str, member_id: int, service: str,
                            provider: Optional[str] = None, customer_identifier: Optional[str] = None,
                            recipient_label: Optional[str] = None, customer_name: Optional[str] = None,
                            amount: float = 0.0, status: str = "PENDING",
                            batch_reference: Optional[str] = None, merchant_reference: Optional[str] = None,
                            validation_token: Optional[str] = None, squad_reference: Optional[str] = None,
                            meta_json: Optional[str] = None, member_code: Optional[str] = None) -> Dict[str, Any]:
        ref = str(reference or "").strip()
        if not ref:
            raise ValueError("A bill payment reference is required.")
        existing = self.fs.get_doc("bill_payments", ref)
        if existing:
            return {
                "status": "EXISTS",
                "reference": ref,
                "id": existing.get("id"),
                "payment_status": existing.get("status"),
                "mutated": 0,
            }
        bp_id = self.fs.next_seq("bill_payments")
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        doc = {
            "id": bp_id,
            "reference": ref,
            "batch_reference": batch_reference,
            "member_id": member_id,
            "member_code": member_code,
            "service": str(service).upper(),
            "provider": provider,
            "customer_identifier": customer_identifier,
            "recipient_label": recipient_label,
            "customer_name": customer_name,
            "amount": float(amount or 0.0),
            "status": str(status).upper(),
            "squad_reference": squad_reference,
            "merchant_reference": merchant_reference,
            "validation_token": validation_token,
            "meta_json": meta_json,
            "loan_id": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.set_doc("bill_payments", ref, doc)
        return {"status": "SUCCESS", "reference": ref, "id": bp_id, "mutated": 1}

    def finalize_bill_payment(self, reference: str, status: str, squad_reference: Optional[str] = None,
                              merchant_reference: Optional[str] = None, meta_json: Optional[str] = None,
                              loan_id: Optional[int] = None) -> Dict[str, Any]:
        ref = str(reference or "").strip()
        if not ref:
            raise ValueError("A bill payment reference is required.")
        doc = self.fs.get_doc("bill_payments", ref)
        if not doc:
            return {"status": "SUCCESS", "reference": ref, "mutated": 0}
        doc["status"] = str(status).upper()
        if squad_reference is not None:
            doc["squad_reference"] = squad_reference
        if merchant_reference is not None:
            doc["merchant_reference"] = merchant_reference
        if meta_json is not None:
            doc["meta_json"] = meta_json
        if loan_id is not None:
            doc["loan_id"] = loan_id
        doc["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self.fs.set_doc("bill_payments", ref, doc)
        return {"status": "SUCCESS", "reference": ref, "mutated": 1}

    def link_bill_payments_batch(self, batch_reference: str, loan_id: int, status: Optional[str] = None) -> Dict[str, Any]:
        ref = str(batch_reference or "").strip()
        if not ref:
            raise ValueError("A batch reference is required.")
        rows = self.fs.query_eq("bill_payments", "batch_reference", ref, limit=200)
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        mutated = 0
        for doc in rows:
            doc["loan_id"] = loan_id
            if status:
                doc["status"] = str(status).upper()
            doc["updated_at"] = now_iso
            self.fs.set_doc("bill_payments", str(doc.get("reference")), doc)
            mutated += 1
        return {"status": "SUCCESS", "batch_reference": ref, "mutated": mutated}

    def list_member_bill_payments(self, member_id: int, limit: int = 200) -> List[Dict[str, Any]]:
        rows = self.fs.query_eq("bill_payments", "member_id", member_id, limit=int(limit))
        rows.sort(key=lambda r: int(r.get("id") or 0), reverse=True)
        for r in rows:
            r["amount"] = float(r.get("amount") or 0.0)
        return rows[:int(limit)]

    def list_all_bill_payments(self, service: Optional[str] = None, status: Optional[str] = None,
                               member_query: Optional[str] = None, date_from: Optional[str] = None,
                               date_to: Optional[str] = None, page: int = 1, per_page: int = 50) -> Dict[str, Any]:
        rows = self.fs.list_collection("bill_payments", page_size=500)
        members = {str(m.get("id")): m for m in self.fs.list_collection("members", page_size=500)}
        loans = {str(l.get("id")): l for l in self.fs.list_collection("loans", page_size=500)}
        filtered: List[Dict[str, Any]] = []
        mq = (member_query or "").strip().lower()
        svc_f = (service or "").strip().upper()
        st_f = (status or "").strip().upper()
        for r in rows:
            if svc_f and str(r.get("service") or "").upper() != svc_f:
                continue
            if st_f and str(r.get("status") or "").upper() != st_f:
                continue
            created = str(r.get("created_at") or "")
            if date_from and created[:10] < date_from[:10]:
                continue
            if date_to and created[:10] > date_to[:10]:
                continue
            m = members.get(str(r.get("member_id")), {})
            m_name = f"{m.get('first_name', '')} {m.get('last_name', '')}".strip()
            m_code = str(r.get("member_code") or m.get("member_code") or "")
            if mq and mq not in m_name.lower() and mq not in m_code.lower():
                continue
            ln = loans.get(str(r.get("loan_id")), {})
            item = dict(r)
            item["amount"] = float(item.get("amount") or 0.0)
            item["member_name"] = m_name
            item["member_code"] = m_code
            item["loan_reference"] = ln.get("loan_reference")
            filtered.append(item)
        filtered.sort(key=lambda r: int(r.get("id") or 0), reverse=True)
        total = len(filtered)
        p = max(1, int(page))
        pp = max(1, int(per_page))
        start = (p - 1) * pp
        return {"status": "success", "total": total, "page": p, "per_page": pp, "data": filtered[start:start + pp]}

    def get_vending_summary(self, date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
        rows = self.fs.list_collection("bill_payments", page_size=500)
        by_svc: Dict[str, Dict[str, Any]] = {}
        period_count = 0
        period_total = 0.0
        for r in rows:
            if str(r.get("status") or "").upper() != "SUCCESS":
                continue
            created = str(r.get("created_at") or "")
            if date_from and created[:10] < date_from[:10]:
                continue
            if date_to and created[:10] > date_to[:10]:
                continue
            amt = float(r.get("amount") or 0.0)
            svc = str(r.get("service") or "OTHER").upper()
            period_count += 1
            period_total += amt
            slot = by_svc.setdefault(svc, {"service": svc, "cnt": 0, "total": 0.0})
            slot["cnt"] += 1
            slot["total"] = round(slot["total"] + amt, 2)

        loans = self.fs.query_eq("loans", "loan_category", "UTILITY_VENDING", limit=500)
        loan_count = 0
        exposure = 0.0
        for ln in loans:
            if str(ln.get("status") or "").upper() != "ACTIVE":
                continue
            loan_count += 1
            exposure += float(ln.get("outstanding_balance") or 0.0)

        by_service_list = sorted(by_svc.values(), key=lambda x: x["total"], reverse=True)
        return {
            "status": "success",
            "period_count": period_count,
            "period_total": round(period_total, 2),
            "by_service": by_service_list,
            "loan_count": loan_count,
            "outstanding_exposure": round(exposure, 2),
        }
