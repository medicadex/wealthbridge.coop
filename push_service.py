"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
FIREBASE CLOUD MESSAGING (FCM) PUSH DISPATCHER (push_service.py)
-----------------------------------------------------------------------------
Server-side companion to email_service.py: mirrors its recipient-resolution
rules but delivers to registered mobile devices instead of inboxes.

Design notes
------------
* Fully optional / fail-safe: if firebase-admin is not installed or no service
  account is configured, every public function degrades to a no-op so the API
  keeps serving. Push is a best-effort side channel, never a hard dependency.
* Registration tokens are stored keyed by their SHA-256 digest (the raw token is
  retained inside the record because it is required to address the device);
  Firestore is used transparently when the active connector exposes an ``fs``
  handle, otherwise an on-disk JSON registry persists across restarts.
"""

import os
import json
import time
import hashlib
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("wealthbridge_push")

_TOKENS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wbmf_push_tokens.json")
_lock = threading.Lock()
_app = None
_app_attempted = False

_MULTICAST_LIMIT = 500


# -----------------------------------------------------------------------------
# REGISTRATION TOKEN REGISTRY
# -----------------------------------------------------------------------------
def _key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _load_tokens() -> Dict[str, Dict[str, Any]]:
    if os.path.exists(_TOKENS_FILE):
        try:
            with open(_TOKENS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)}
        except Exception:
            return {}
    return {}


_push_tokens: Dict[str, Dict[str, Any]] = _load_tokens()


def _save_tokens() -> None:
    try:
        with open(_TOKENS_FILE, "w", encoding="utf-8") as f:
            json.dump(_push_tokens, f)
    except Exception:
        pass


def register_token(member_id: Any, token: str, platform: str = "android", db: Any = None) -> bool:
    """Stores (or refreshes) a device registration token against a member."""
    token = (token or "").strip()
    if not token or member_id is None:
        return False
    key = _key(token)
    now = time.time()
    with _lock:
        existing = _push_tokens.get(key) or {}
        record = {
            "member_id": member_id,
            "token": token,
            "platform": (platform or "android")[:20],
            "created_at": existing.get("created_at", now),
            "updated_at": now,
        }
        _push_tokens[key] = record
        _save_tokens()
    if db is not None and hasattr(db, "fs"):
        try:
            db.fs.set_doc("push_tokens", key, record)
        except Exception:
            pass
    return True


def unregister_token(token: str, db: Any = None) -> bool:
    """Removes a device token (logout, FCM 'unregistered' response, etc.)."""
    token = (token or "").strip()
    if not token:
        return False
    key = _key(token)
    with _lock:
        existed = _push_tokens.pop(key, None) is not None
        if existed:
            _save_tokens()
    if db is not None and hasattr(db, "fs"):
        try:
            db.fs.delete_doc("push_tokens", key)
        except Exception:
            pass
    return existed


def tokens_for_member(member_id: Any, db: Any = None) -> List[str]:
    """Returns every live registration token addressing a member's devices."""
    out: List[str] = []
    with _lock:
        for rec in _push_tokens.values():
            if str(rec.get("member_id")) == str(member_id) and rec.get("token"):
                out.append(str(rec["token"]))
    if db is not None and hasattr(db, "fs"):
        try:
            for doc in db.fs.query_eq("push_tokens", "member_id", member_id):
                tok = doc.get("token")
                if tok and tok not in out:
                    out.append(str(tok))
        except Exception:
            pass
    return out


# -----------------------------------------------------------------------------
# FIREBASE ADMIN INITIALISATION (lazy, best-effort)
# -----------------------------------------------------------------------------
_CREDENTIAL_ENV_VARS = (
    # Already present in most deployments for the Firestore database — the same
    # service-account key authorises FCM, so we check these first.
    "FIRESTORE_CREDENTIALS_JSON",
    "FIRESTORE_CREDENTIALS_PATH",
    "FIREBASE_SERVICE_ACCOUNT_JSON",
    "GOOGLE_APPLICATION_CREDENTIALS",
)


def _credentials_info() -> Optional[Dict[str, Any]]:
    """Resolves the Firebase service account from the environment (each variable
    may hold either the raw JSON or a path to the file), falling back to a locally
    present (gitignored) *-firebase-adminsdk-*.json for development."""
    for var in _CREDENTIAL_ENV_VARS:
        raw = (os.getenv(var) or "").strip()
        if not raw:
            continue
        if raw.startswith("{"):
            try:
                return json.loads(raw)
            except Exception as e:
                logger.warning(f"[PUSH] Invalid JSON in {var}: {e}")
                continue
        p = Path(raw)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning(f"[PUSH] Failed reading credentials from {var}: {e}")
                continue
    try:
        for p in Path(os.path.dirname(os.path.abspath(__file__))).glob("*-firebase-adminsdk-*.json"):
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return None


def _get_app():
    """Initialises (once) and returns the firebase-admin app, or None if push
    is not configured / firebase-admin is unavailable."""
    global _app, _app_attempted
    if _app is not None:
        return _app
    with _lock:
        if _app is not None or _app_attempted:
            return _app
        _app_attempted = True
        info = _credentials_info()
        if not info:
            logger.info("[PUSH] Firebase credentials not configured; push notifications disabled.")
            return None
        try:
            import firebase_admin
            from firebase_admin import credentials
            if firebase_admin._apps:
                _app = firebase_admin.get_app()
            else:
                _app = firebase_admin.initialize_app(credentials.Certificate(info))
            logger.info("[PUSH] Firebase Admin initialised for project %s", info.get("project_id"))
        except Exception as e:
            logger.warning(f"[PUSH] Firebase Admin init failed: {e}")
            return None
        return _app


def is_configured() -> bool:
    return _get_app() is not None


# -----------------------------------------------------------------------------
# EMAIL VERIFICATION (server-owned, via Firebase Admin)
# -----------------------------------------------------------------------------
# Verification is an ONBOARDING step, never a login gate. The server creates the
# Firebase Auth user (if absent) and mints the verification link itself so the
# link can be embedded in the single welcome email — no browser dependency.
def ensure_user_and_generate_verification_link(
    email: str,
    password: Optional[str] = None,
    continue_url: Optional[str] = None,
) -> Optional[str]:
    """Ensures a Firebase Auth user exists for `email` and returns a fresh
    email-verification link, or None when Firebase Admin is unavailable/fails."""
    app = _get_app()
    addr = str(email or "").strip().lower()
    if app is None or not addr:
        return None
    try:
        from firebase_admin import auth as fb_auth
        try:
            fb_auth.get_user_by_email(addr)
        except fb_auth.UserNotFoundError:
            create_kwargs: Dict[str, Any] = {"email": addr, "email_verified": False}
            if password:
                create_kwargs["password"] = str(password)
            fb_auth.create_user(**create_kwargs)
        settings = None
        if continue_url:
            settings = fb_auth.ActionCodeSettings(url=str(continue_url), handle_code_in_app=True)
        try:
            return fb_auth.generate_email_verification_link(addr, action_code_settings=settings)
        except Exception as inner:
            # The continue URL's domain must be allowlisted in Firebase Auth
            # (Authentication > Settings > Authorized domains). Only that specific
            # rejection warrants a retry — transient errors (e.g. rate limits) must
            # NOT trigger a second call, which would only worsen the throttle.
            if settings is None or "UNAUTHORIZED_DOMAIN" not in str(inner):
                raise
            logger.warning(
                f"[FIREBASE] Continue URL {continue_url} not allowlisted ({inner}); "
                f"falling back to the project's default verification link for {addr}."
            )
            return fb_auth.generate_email_verification_link(addr)
    except Exception as e:
        logger.warning(f"[FIREBASE] Could not generate verification link for {addr}: {e}")
        return None


def is_email_verified(email: str) -> Optional[bool]:
    """Returns the Firebase verification state for `email` (False if no such
    user), or None when Firebase Admin is unavailable/fails."""
    app = _get_app()
    addr = str(email or "").strip().lower()
    if app is None or not addr:
        return None
    try:
        from firebase_admin import auth as fb_auth
        try:
            return bool(fb_auth.get_user_by_email(addr).email_verified)
        except fb_auth.UserNotFoundError:
            return False
    except Exception as e:
        logger.warning(f"[FIREBASE] Could not read verification state for {addr}: {e}")
        return None


# -----------------------------------------------------------------------------
# RECIPIENT RESOLUTION (member IDs, mirroring email_service rules)
# -----------------------------------------------------------------------------
def _resolve_recipient_member_ids(
    db: Any,
    recipient_type: str,
    recipient_id: Any = None,
    target_roles: Optional[List[str]] = None,
    exclude_member_id: Any = None,
) -> List[int]:
    """Resolves the members who should receive a push, scoped by recipient_type."""
    rtype = str(recipient_type or "MEMBER").upper()
    roles_filter = {str(r).strip().upper() for r in (target_roles or []) if str(r).strip()}
    ids: List[int] = []

    if rtype == "MEMBER":
        try:
            return [int(recipient_id)] if recipient_id is not None else []
        except (TypeError, ValueError):
            return []

    is_fs = hasattr(db, "fs")
    if rtype in ("EXCO", "OFFICER", "ALL_ADMIN"):
        # Officers who are also cooperators receive push on their member accounts.
        if is_fs:
            for m in db.fs.list_collection("members", page_size=300):
                if str(m.get("status") or "").upper() != "ACTIVE":
                    continue
                mroles = {str(r).upper() for r in (m.get("roles") or []) if str(r).upper() != "MEMBER"}
                if mroles and (not roles_filter or roles_filter.intersection(mroles)):
                    try:
                        ids.append(int(m.get("id", m.get("_doc_id"))))
                    except (TypeError, ValueError):
                        continue
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("""
                    SELECT DISTINCT m.id, r.role_name
                    FROM member_roles mr
                    JOIN members m ON m.id = mr.member_id
                    JOIN roles r ON r.id = mr.role_id
                    WHERE m.status = 'ACTIVE';
                """)
                for row in cur.fetchall():
                    rname = str(row.get("role_name") or "").strip().upper().replace(" ", "_")
                    if not roles_filter or rname in roles_filter:
                        ids.append(int(row["id"]))
            finally:
                cur.close()
                conn.close()
        return ids

    if rtype == "ALL_MEMBERS":
        ex_id = str(exclude_member_id) if exclude_member_id is not None else None
        if is_fs:
            for m in db.fs.list_collection("members", page_size=500):
                if str(m.get("status") or "").upper() != "ACTIVE":
                    continue
                mid = m.get("id", m.get("_doc_id"))
                if ex_id and str(mid) == ex_id:
                    continue
                try:
                    ids.append(int(mid))
                except (TypeError, ValueError):
                    continue
        elif hasattr(db, "get_connection"):
            conn = db.get_connection()
            cur = conn.cursor(dictionary=True)
            try:
                cur.execute("SELECT id FROM members WHERE status = 'ACTIVE';")
                for row in cur.fetchall():
                    if ex_id and str(row["id"]) == ex_id:
                        continue
                    ids.append(int(row["id"]))
            finally:
                cur.close()
                conn.close()
        return ids

    return ids


# -----------------------------------------------------------------------------
# FCM DELIVERY
# -----------------------------------------------------------------------------
def _send_to_tokens(tokens: List[str], title: str, message: str, data: Optional[Dict[str, Any]] = None) -> None:
    app = _get_app()
    if not app or not tokens:
        return
    try:
        from firebase_admin import messaging
    except Exception:
        return

    payload = {k: str(v) for k, v in (data or {}).items() if v is not None}
    invalid: List[str] = []

    unique = list(dict.fromkeys(t for t in tokens if t))
    for i in range(0, len(unique), _MULTICAST_LIMIT):
        batch = unique[i:i + _MULTICAST_LIMIT]
        try:
            multicast = messaging.MulticastMessage(
                tokens=batch,
                notification=messaging.Notification(title=title, body=(message or "")[:180]),
                data=payload,
                android=messaging.AndroidConfig(priority="high"),
            )
            resp = messaging.send_each_for_multicast(multicast, app=app)
            for idx, r in enumerate(resp.responses):
                if r.success:
                    continue
                err = r.exception
                code = str(getattr(err, "code", "") or type(err).__name__)
                # Prune tokens the device/FCM has permanently rejected.
                if "Unregistered" in code or "InvalidArgument" in code or "SenderIdMismatch" in code:
                    invalid.append(batch[idx])
                else:
                    logger.warning(f"[PUSH] delivery failed ({code}): {err}")
        except Exception as e:
            logger.warning(f"[PUSH] multicast send error: {e}")

    for tok in invalid:
        unregister_token(tok)


def dispatch_push_notification(
    db: Any,
    recipient_type: str,
    title: str,
    message: str,
    recipient_id: Any = None,
    category: str = "SYSTEM",
    severity: str = "INFO",
    target_roles: Optional[List[str]] = None,
    action_route: Optional[str] = None,
    exclude_member_id: Any = None,
) -> None:
    """Resolves recipients and pushes an FCM notification in a background thread."""
    if _get_app() is None:
        return

    def _worker() -> None:
        try:
            member_ids = _resolve_recipient_member_ids(
                db=db,
                recipient_type=recipient_type,
                recipient_id=recipient_id,
                target_roles=target_roles,
                exclude_member_id=exclude_member_id,
            )
            if not member_ids:
                return
            tokens: List[str] = []
            for mid in member_ids:
                tokens.extend(tokens_for_member(mid, db=db))
            if not tokens:
                return
            _send_to_tokens(
                tokens,
                title=title,
                message=message,
                data={"route": action_route or "", "category": category, "severity": severity},
            )
        except Exception as exc:
            logger.warning(f"[PUSH DISPATCH ERROR] {exc}")

    threading.Thread(target=_worker, daemon=True).start()
