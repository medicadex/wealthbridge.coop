"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
ONE-OFF BACKFILL: HISTORICAL PAYMENT CHANNEL CORRECTION
-----------------------------------------------------------------------------
Before per-channel tagging was introduced, `process_simplified_remittance`
hardcoded `payment_method = "POLARIS_BANK_TRANSFER"` on every ledger line, so
Squad checkout / DVA inflows were stored with the wrong (Polaris) channel.

This script rewrites the stored `payment_method` on those historical
`transactions` rows to the correct channel:

    Squad online checkout  -> SQUAD_ONLINE
    Squad DVA inflow       -> SQUAD_DVA

Detection mirrors the read-time recovery in `get_member_unified_ledger`
(narration contains "squad", or the channel_reference starts with WMC-SQD/SQD).

Only rows whose current payment_method is blank or POLARIS_BANK_TRANSFER are
touched; anything already tagged is left untouched. Idempotent and safe to
re-run.

USAGE
    # preview only (no writes) — recommended first
    set DB_ENGINE=firestore && python migrations\backfill_payment_channel.py

    # apply the changes
    set DB_ENGINE=firestore && python migrations\backfill_payment_channel.py --apply

Credentials are read from FIRESTORE_CREDENTIALS_JSON / FIRESTORE_CREDENTIALS_PATH
/ GOOGLE_APPLICATION_CREDENTIALS (same as the running service).
=============================================================================
"""

import os
import sys
import argparse

from dotenv import load_dotenv

load_dotenv("WEALTHBRIDGE_WEB_APP/.env", override=False)
load_dotenv(".env", override=False)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402


def _resolve_channel(narration, channel_reference):
    """Return the corrected channel, or None when the row is not a Squad credit."""
    n = str(narration or "").lower()
    c = str(channel_reference or "").strip().upper()
    if ("squad" in n) or c.startswith("WMC-SQD") or c.startswith("SQD"):
        if ("dva" in n) or ("inward" in n) or ("inflow" in n):
            return "SQUAD_DVA"
        return "SQUAD_ONLINE"
    return None


def _iter_all_docs(fs, collection, page_size=300):
    """Yield every document in a collection (no 500-row cap)."""
    from wbmf_firestore import _decode_doc

    page_token = None
    while True:
        params = {"pageSize": page_size}
        if page_token:
            params["pageToken"] = page_token
        r = requests.get(
            f"{fs.docs_url}/{collection}",
            headers=fs._headers(),
            params=params,
            timeout=30,
        )
        if r.status_code == 404:
            return
        r.raise_for_status()
        payload = r.json()
        for doc in payload.get("documents", []):
            yield _decode_doc(doc)
        page_token = payload.get("nextPageToken")
        if not page_token:
            break


def main():
    ap = argparse.ArgumentParser(description="Backfill historical payment channels in Firestore.")
    ap.add_argument("--apply", action="store_true", help="Write changes (default is a dry run).")
    args = ap.parse_args()

    if os.getenv("DB_ENGINE", "").strip().lower() != "firestore":
        print("This backfill targets Firestore only. Set DB_ENGINE=firestore and retry.")
        sys.exit(2)

    from wbmf_firestore import WealthbridgeFirestoreDB

    db = WealthbridgeFirestoreDB()
    fs = db.fs

    scanned = 0
    candidates = 0
    updated = 0

    print("Scanning 'transactions' for historical mislabeled channels "
          f"({'APPLY' if args.apply else 'DRY-RUN'})...\n")

    for doc in _iter_all_docs(fs, "transactions"):
        scanned += 1
        current = str(doc.get("payment_method") or "").strip().upper()
        if current not in ("", "POLARIS_BANK_TRANSFER"):
            continue
        new_channel = _resolve_channel(doc.get("narration"), doc.get("channel_reference"))
        if not new_channel:
            continue

        candidates += 1
        doc_id = str(doc.get("_doc_id") or doc.get("id"))
        print(f"  txn {doc_id:<8} ref={str(doc.get('channel_reference') or '-'):<28} "
              f"{current or '(blank)':<22} -> {new_channel}")

        if args.apply:
            fs.set_doc("transactions", doc_id, {"payment_method": new_channel})
            updated += 1

    print(f"\nScanned {scanned} transactions | {candidates} matched | {updated} updated "
          f"[{'APPLIED' if args.apply else 'DRY-RUN — re-run with --apply to write'}]")


if __name__ == "__main__":
    main()
