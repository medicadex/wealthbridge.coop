# statement_parser.py
"""
Universal Bank Statement Parser
Supports Nigerian Commercial Banks (Polaris, Zenith, GTBank, Access, UBA, etc.)
Formats supported: CSV, Excel (.xlsx, .xls), and PDF statements.
Auto-detects headers or applies user-confirmed column mapping.
"""

import io
import re
import csv
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

DATE_PATTERNS = [
    r"^\d{4}-\d{2}-\d{2}$",                       # 2026-10-31
    r"^\d{2}/\d{2}/\d{4}$",                       # 31/10/2026
    r"^\d{2}-\d{2}-\d{4}$",                       # 31-10-2026
    r"^\d{2}/\d{2}/\d{2}$",                       # 31/10/26
    r"^\d{2}-[A-Za-z]{3}-\d{4}$",                 # 31-Oct-2026
    r"^\d{2}-[A-Za-z]{3}-\d{2}$",                 # 31-Oct-26
    r"^\d{2}\s+[A-Za-z]{3}\s+\d{4}$",             # 31 Oct 2026
]

def parse_date_string(val: Any) -> Optional[str]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    if not s:
        return None

    # Handle ISO datetime with T or spaces
    if "T" in s:
        s = s.split("T")[0]
    elif " " in s and len(s) > 10 and not any(m in s for m in ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]):
        s = s.split(" ")[0]

    for fmt in ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%m/%d/%Y"]:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None

def parse_money_amount(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").replace("₦", "").replace("NGN", "").replace("$", "").replace(" ", "")
    # Check for negative format e.g. (100.00) or -100.00
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0

def detect_column_headers(headers: List[str]) -> Dict[str, str]:
    """Auto-detects roles of columns from bank header labels."""
    mapping = {
        "date": None,
        "reference": None,
        "narration": None,
        "credit": None,
        "debit": None,
        "balance": None
    }
    
    for i, raw_h in enumerate(headers):
        h = str(raw_h).strip().lower().replace("_", " ").replace(".", "")
        if not h:
            continue

        if not mapping["date"] and any(k in h for k in ["txn date", "trans date", "transaction date", "value date", "posting date", "date"]):
            mapping["date"] = raw_h
        elif not mapping["reference"] and any(k in h for k in ["reference", "ref no", "chq no", "cheque", "doc ref", "trans id", "ft ref", "ref"]):
            mapping["reference"] = raw_h
        elif not mapping["narration"] and any(k in h for k in ["narration", "description", "particulars", "remarks", "details", "memo"]):
            mapping["narration"] = raw_h
        elif not mapping["credit"] and any(k in h for k in ["credit", "deposit", "paid in", "cr amount", "cr", "inflow"]):
            mapping["credit"] = raw_h
        elif not mapping["debit"] and any(k in h for k in ["debit", "withdrawal", "paid out", "dr amount", "dr", "outflow"]):
            mapping["debit"] = raw_h
        elif not mapping["balance"] and any(k in h for k in ["balance", "ledger balance", "closing balance", "bal"]):
            mapping["balance"] = raw_h

    # Fallback: if only 'Amount' column exists with Type (CR/DR)
    if not mapping["credit"]:
        for raw_h in headers:
            h = str(raw_h).strip().lower()
            if h in ["amount", "txn amount", "trans amount"]:
                mapping["credit"] = raw_h
                break

    return mapping

class UniversalStatementParser:
    @staticmethod
    def parse_csv(content_bytes: bytes, mapping: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, str], List[str]]:
        text = content_bytes.decode("utf-8", errors="replace")
        # Detect delimiter (comma or semicolon or tab)
        first_lines = text[:2048]
        delimiter = ","
        if ";" in first_lines and first_lines.count(";") > first_lines.count(","):
            delimiter = ";"
        elif "\t" in first_lines and first_lines.count("\t") > first_lines.count(","):
            delimiter = "\t"

        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        raw_rows = [row for row in reader if any(cell.strip() for cell in row)]
        if not raw_rows:
            return [], {}, []

        # Find header row (row containing date/description/amount keywords)
        header_idx = 0
        for i, row in enumerate(raw_rows[:15]):
            row_str = " ".join(str(c).lower() for c in row)
            if any(k in row_str for k in ["date", "description", "narration", "particulars", "credit", "amount"]):
                header_idx = i
                break

        headers = [str(c).strip() for c in raw_rows[header_idx]]
        detected_mapping = detect_column_headers(headers)
        active_mapping = mapping if mapping else detected_mapping

        data_rows = raw_rows[header_idx + 1:]
        parsed_records = []

        date_col = active_mapping.get("date")
        ref_col = active_mapping.get("reference")
        narr_col = active_mapping.get("narration")
        cr_col = active_mapping.get("credit")
        dr_col = active_mapping.get("debit")
        bal_col = active_mapping.get("balance")

        col_indices = {h: idx for idx, h in enumerate(headers)}

        for r in data_rows:
            if not r or len(r) == 0:
                continue

            def get_val(col_name):
                if col_name and col_name in col_indices and col_indices[col_name] < len(r):
                    return r[col_indices[col_name]]
                return None

            t_date = parse_date_string(get_val(date_col))
            if not t_date:
                continue  # Skip header repetitions or non-transaction summary lines

            ref = str(get_val(ref_col) or "").strip()
            narration = str(get_val(narr_col) or "").strip()
            credit = parse_money_amount(get_val(cr_col))
            debit = parse_money_amount(get_val(dr_col))
            balance = parse_money_amount(get_val(bal_col)) if bal_col else None

            # Ignore rows where both credit and debit are zero
            if credit == 0 and debit == 0:
                continue

            parsed_records.append({
                "transaction_date": t_date,
                "value_date": t_date,
                "reference": ref,
                "narration": narration or "Direct bank transfer",
                "deposit_amount": credit,
                "withdrawal_amount": debit,
                "balance": balance
            })

        return parsed_records, active_mapping, headers

    @staticmethod
    def parse_excel(content_bytes: bytes, mapping: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, str], List[str]]:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content_bytes), data_only=True)
        sheet = wb.active
        raw_rows = []
        for row in sheet.iter_rows(values_only=True):
            if any(cell is not None and str(cell).strip() != "" for cell in row):
                raw_rows.append([str(c) if c is not None else "" for c in row])

        if not raw_rows:
            return [], {}, []

        # Find header row
        header_idx = 0
        for i, row in enumerate(raw_rows[:15]):
            row_str = " ".join(str(c).lower() for c in row)
            if any(k in row_str for k in ["date", "description", "narration", "particulars", "credit", "amount"]):
                header_idx = i
                break

        headers = [str(c).strip() for c in raw_rows[header_idx]]
        detected_mapping = detect_column_headers(headers)
        active_mapping = mapping if mapping else detected_mapping

        data_rows = raw_rows[header_idx + 1:]
        parsed_records = []
        col_indices = {h: idx for idx, h in enumerate(headers)}

        for r in data_rows:
            def get_val(col_name):
                if col_name and col_name in col_indices and col_indices[col_name] < len(r):
                    return r[col_indices[col_name]]
                return None

            t_date = parse_date_string(get_val(active_mapping.get("date")))
            if not t_date:
                continue

            ref = str(get_val(active_mapping.get("reference")) or "").strip()
            narration = str(get_val(active_mapping.get("narration")) or "").strip()
            credit = parse_money_amount(get_val(active_mapping.get("credit")))
            debit = parse_money_amount(get_val(active_mapping.get("debit")))
            balance = parse_money_amount(get_val(active_mapping.get("balance"))) if active_mapping.get("balance") else None

            if credit == 0 and debit == 0:
                continue

            parsed_records.append({
                "transaction_date": t_date,
                "value_date": t_date,
                "reference": ref,
                "narration": narration or "Direct bank transfer",
                "deposit_amount": credit,
                "withdrawal_amount": debit,
                "balance": balance
            })

        return parsed_records, active_mapping, headers

    @staticmethod
    def parse_pdf(content_bytes: bytes, mapping: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, str], List[str]]:
        import pdfplumber
        raw_rows = []
        with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if any(cell is not None and str(cell).strip() != "" for cell in row):
                            raw_rows.append([str(c or "").strip() for c in row])

        if not raw_rows:
            return [], {}, []

        header_idx = 0
        for i, row in enumerate(raw_rows[:15]):
            row_str = " ".join(str(c).lower() for c in row)
            if any(k in row_str for k in ["date", "description", "narration", "credit", "amount"]):
                header_idx = i
                break

        headers = [str(c).strip() for c in raw_rows[header_idx]]
        detected_mapping = detect_column_headers(headers)
        active_mapping = mapping if mapping else detected_mapping

        data_rows = raw_rows[header_idx + 1:]
        parsed_records = []
        col_indices = {h: idx for idx, h in enumerate(headers)}

        for r in data_rows:
            def get_val(col_name):
                if col_name and col_name in col_indices and col_indices[col_name] < len(r):
                    return r[col_indices[col_name]]
                return None

            t_date = parse_date_string(get_val(active_mapping.get("date")))
            if not t_date:
                continue

            ref = str(get_val(active_mapping.get("reference")) or "").strip()
            narration = str(get_val(active_mapping.get("narration")) or "").strip()
            credit = parse_money_amount(get_val(active_mapping.get("credit")))
            debit = parse_money_amount(get_val(active_mapping.get("debit")))
            balance = parse_money_amount(get_val(active_mapping.get("balance"))) if active_mapping.get("balance") else None

            if credit == 0 and debit == 0:
                continue

            parsed_records.append({
                "transaction_date": t_date,
                "value_date": t_date,
                "reference": ref,
                "narration": narration or "Bank credit remittance",
                "deposit_amount": credit,
                "withdrawal_amount": debit,
                "balance": balance
            })

        return parsed_records, active_mapping, headers

    @classmethod
    def parse(cls, filename: str, content_bytes: bytes, mapping: Optional[Dict[str, str]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, str], List[str]]:
        fn = filename.lower()
        if fn.endswith(".xlsx") or fn.endswith(".xls"):
            return cls.parse_excel(content_bytes, mapping)
        elif fn.endswith(".pdf"):
            return cls.parse_pdf(content_bytes, mapping)
        else:
            return cls.parse_csv(content_bytes, mapping)
