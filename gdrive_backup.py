"""
WEALTHBRIDGE — Automated Google Drive Backup Service
====================================================
Backs up uploaded cooperative documents & images from `uploads/` to a
configured Google Drive folder using a Google Cloud Service Account.

Zero external dependencies beyond `cryptography` and `requests` (already in
requirements.txt). Safe no-op when GDRIVE_SERVICE_ACCOUNT_JSON or
GDRIVE_FOLDER_ID is not configured.
"""
import base64
import json
import logging
import mimetypes
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

logger = logging.getLogger("wealthbridge_gdrive")

DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
TOKEN_URI = "https://oauth2.googleapis.com/token"
DRIVE_FILES_URI = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD_URI = "https://www.googleapis.com/upload/drive/v3/files"

_token_lock = threading.Lock()
_cached_token: Optional[str] = None
_cached_token_exp: float = 0.0


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _load_service_account() -> Optional[Dict[str, Any]]:
    raw = (os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON") or "").strip()
    if not raw:
        return None
    if raw.startswith("{"):
        try:
            info = json.loads(raw)
        except Exception as e:
            logger.warning(f"[GDRIVE] Invalid GDRIVE_SERVICE_ACCOUNT_JSON: {e}")
            return None
    else:
        p = Path(raw)
        if not p.exists():
            logger.warning(f"[GDRIVE] Service account file not found: {raw}")
            return None
        try:
            info = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"[GDRIVE] Failed reading service account file: {e}")
            return None

    if not info.get("client_email") or not info.get("private_key"):
        logger.warning("[GDRIVE] Service account JSON missing client_email or private_key")
        return None
    return info


def get_folder_id() -> str:
    return (os.getenv("GDRIVE_FOLDER_ID") or "").strip()


def is_configured() -> bool:
    return bool(_load_service_account() and get_folder_id())


def _get_access_token() -> str:
    global _cached_token, _cached_token_exp
    now = time.time()
    with _token_lock:
        if _cached_token and now < (_cached_token_exp - 60):
            return _cached_token

        sa = _load_service_account()
        if not sa:
            raise RuntimeError("Google Drive service account is not configured.")

        iat = int(now)
        exp = iat + 3600
        header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode("utf-8"))
        claim = _b64url(json.dumps({
            "iss": sa["client_email"],
            "scope": DRIVE_SCOPE,
            "aud": sa.get("token_uri") or TOKEN_URI,
            "iat": iat,
            "exp": exp,
        }).encode("utf-8"))
        signing_input = f"{header}.{claim}".encode("ascii")

        private_key = serialization.load_pem_private_key(
            sa["private_key"].encode("utf-8"),
            password=None,
        )
        signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        jwt_assertion = f"{header}.{claim}.{_b64url(signature)}"

        resp = requests.post(
            sa.get("token_uri") or TOKEN_URI,
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": jwt_assertion,
            },
            timeout=15,
        )
        resp.raise_for_status()
        tok_data = resp.json()
        _cached_token = tok_data["access_token"]
        _cached_token_exp = now + int(tok_data.get("expires_in", 3600))
        return _cached_token


def _file_exists_in_folder(token: str, folder_id: str, filename: str) -> Optional[str]:
    safe_q_name = filename.replace("'", "\\'")
    q = f"name = '{safe_q_name}' and '{folder_id}' in parents and trashed = false"
    resp = requests.get(
        DRIVE_FILES_URI,
        headers={"Authorization": f"Bearer {token}"},
        params={
            "q": q,
            "fields": "files(id, name)",
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
        },
        timeout=15,
    )
    resp.raise_for_status()
    files = resp.json().get("files") or []
    return files[0]["id"] if files else None


def upload_file_to_drive(local_path: str, filename: str, mime_type: Optional[str] = None) -> Dict[str, Any]:
    """Uploads a local file to the configured Google Drive folder (idempotent by filename)."""
    folder_id = get_folder_id()
    if not is_configured():
        return {"status": "skipped", "reason": "not_configured"}

    path_obj = Path(local_path)
    if not path_obj.is_file():
        return {"status": "failed", "reason": "file_not_found"}

    token = _get_access_token()
    existing_id = _file_exists_in_folder(token, folder_id, filename)
    if existing_id:
        return {"status": "skipped", "reason": "already_exists", "file_id": existing_id}

    guessed_mime = mime_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    metadata = json.dumps({"name": filename, "parents": [folder_id]}).encode("utf-8")
    file_bytes = path_obj.read_bytes()

    boundary = f"wmc_drive_{int(time.time() * 1000)}"
    body = (
        f"--{boundary}\r\n"
        f"Content-Type: application/json; charset=UTF-8\r\n\r\n"
    ).encode("utf-8") + metadata + (
        f"\r\n--{boundary}\r\n"
        f"Content-Type: {guessed_mime}\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    resp = requests.post(
        f"{DRIVE_UPLOAD_URI}?uploadType=multipart&supportsAllDrives=true",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/related; boundary={boundary}",
        },
        data=body,
        timeout=60,
    )
    resp.raise_for_status()
    created = resp.json()
    logger.info(f"[GDRIVE] Backed up {filename} -> Drive file id={created.get('id')}")
    return {"status": "uploaded", "file_id": created.get("id"), "name": filename}


def backup_file_async(local_path: str, filename: str, mime_type: Optional[str] = None) -> None:
    """Non-blocking background backup triggered right after /api/upload saves a file."""
    if not is_configured():
        return

    def _worker():
        try:
            upload_file_to_drive(local_path, filename, mime_type)
        except Exception as exc:
            logger.warning(f"[GDRIVE] Async backup failed for {filename}: {exc}")

    t = threading.Thread(target=_worker, daemon=True, name=f"gdrive-{filename[:20]}")
    t.start()


def sync_all_uploads(uploads_dir: str) -> Dict[str, Any]:
    """Syncs all files in `uploads_dir` to the configured Google Drive folder."""
    if not is_configured():
        return {
            "configured": False,
            "total_local": 0,
            "uploaded": 0,
            "skipped": 0,
            "failed": 0,
            "detail": "Set GDRIVE_SERVICE_ACCOUNT_JSON and GDRIVE_FOLDER_ID to enable Google Drive backup.",
        }

    root = Path(uploads_dir)
    if not root.exists():
        return {"configured": True, "total_local": 0, "uploaded": 0, "skipped": 0, "failed": 0}

    files = [p for p in root.iterdir() if p.is_file()]
    uploaded = 0
    skipped = 0
    failed = 0
    errors = []

    for p in files:
        try:
            res = upload_file_to_drive(str(p), p.name)
            if res["status"] == "uploaded":
                uploaded += 1
            else:
                skipped += 1
        except Exception as exc:
            failed += 1
            errors.append(f"{p.name}: {exc}")

    return {
        "configured": True,
        "total_local": len(files),
        "uploaded": uploaded,
        "skipped": skipped,
        "failed": failed,
        "errors": errors[:10],
    }
