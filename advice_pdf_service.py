"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
OFFICIAL PAYMENT ADVICE PDF GENERATOR (advice_pdf_service.py)
-----------------------------------------------------------------------------
Generates an official, publication-grade Monthly Payment Advice & Remittance
Slip PDF conforming to Lagos State Cooperative Societies Law (Cap C15).

Official Secretariat Invariant Email: wealthbridge.coopsociety@gmail.com
Document Reference: WMC-ADV-PDF-V2
=============================================================================
"""

import io
import os
from datetime import datetime
from typing import Dict, Any, Optional
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping


# ── Font Registry for Unicode Naira (₦) Support ─────────────────────────────
_FONTS_INITIALIZED = False
_PDF_FONT_REGULAR = "Helvetica"
_PDF_FONT_BOLD = "Helvetica-Bold"
_HAS_UNICODE_NAIRA = False


def _ensure_advice_fonts():
    """
    Registers true Unicode fonts (Arial / DejaVu / Liberation) that natively support
    the Nigerian Naira currency glyph (₦ - U+20A6) and bullet points.
    Falls back gracefully to Helvetica if no TTF files are accessible.
    """
    global _FONTS_INITIALIZED, _PDF_FONT_REGULAR, _PDF_FONT_BOLD, _HAS_UNICODE_NAIRA
    if _FONTS_INITIALIZED:
        return _PDF_FONT_REGULAR, _PDF_FONT_BOLD

    curr_dir = os.path.dirname(os.path.abspath(__file__))
    fonts_dir = os.path.join(curr_dir, "fonts")
    parent_fonts_dir = os.path.join(curr_dir, "..", "fonts")

    reg_candidates = [
        os.path.join(fonts_dir, "arial.ttf"),
        os.path.join(parent_fonts_dir, "arial.ttf"),
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
    ]
    bold_candidates = [
        os.path.join(fonts_dir, "arialbd.ttf"),
        os.path.join(parent_fonts_dir, "arialbd.ttf"),
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
    ]

    reg_path = next((p for p in reg_candidates if os.path.exists(p)), None)
    bold_path = next((p for p in bold_candidates if os.path.exists(p)), None)

    if reg_path:
        try:
            reg_name = "WB-Arial"
            bold_name = "WB-Arial-Bold" if bold_path else reg_name
            if reg_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(reg_name, reg_path))
            if bold_path and bold_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(bold_name, bold_path))

            addMapping(reg_name, 0, 0, reg_name)
            addMapping(reg_name, 1, 0, bold_name)

            _PDF_FONT_REGULAR = reg_name
            _PDF_FONT_BOLD = bold_name
            _HAS_UNICODE_NAIRA = True
        except Exception:
            _PDF_FONT_REGULAR = "Helvetica"
            _PDF_FONT_BOLD = "Helvetica-Bold"
            _HAS_UNICODE_NAIRA = False
    else:
        _PDF_FONT_REGULAR = "Helvetica"
        _PDF_FONT_BOLD = "Helvetica-Bold"
        _HAS_UNICODE_NAIRA = False

    _FONTS_INITIALIZED = True
    return _PDF_FONT_REGULAR, _PDF_FONT_BOLD


class AdvicePdfService:
    @classmethod
    def format_currency(cls, val: float) -> str:
        _ensure_advice_fonts()
        symbol = "₦" if _HAS_UNICODE_NAIRA else "NGN "
        try:
            num = float(val or 0.0)
            return f"{symbol}{num:,.2f}"
        except Exception:
            return f"{symbol}0.00"

    @classmethod
    def generate_pdf(
        cls,
        advice: Dict[str, Any],
        member: Dict[str, Any],
        dva_account: Optional[Dict[str, Any]] = None,
        primary_bank: Optional[Dict[str, Any]] = None
    ) -> bytes:
        """
        Builds a comprehensive, single-page official remittance PDF slip.
        """
        fn, bn = _ensure_advice_fonts()

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            leftMargin=36,
            rightMargin=36,
            topMargin=32,
            bottomMargin=32
        )

        styles = getSampleStyleSheet()

        # Custom Typography Styles
        c_navy = colors.HexColor("#0A192F")
        c_gold = colors.HexColor("#B45309")
        c_emerald = colors.HexColor("#047857")
        c_slate = colors.HexColor("#475569")
        c_border = colors.HexColor("#CBD5E1")
        c_bg_light = colors.HexColor("#F8FAFC")

        style_title = ParagraphStyle(
            "OrgTitle",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=13,
            leading=16,
            textColor=c_navy,
            alignment=1
        )
        style_sub = ParagraphStyle(
            "OrgSub",
            parent=styles["Normal"],
            fontName=fn,
            fontSize=8,
            leading=11,
            textColor=c_slate,
            alignment=1
        )
        style_email = ParagraphStyle(
            "OrgEmail",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=11,
            textColor=c_gold,
            alignment=1
        )
        style_banner = ParagraphStyle(
            "DocBanner",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=10,
            leading=13,
            textColor=colors.white,
            alignment=1
        )
        style_cell_label = ParagraphStyle(
            "CellLabel",
            parent=styles["Normal"],
            fontName=fn,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#64748B")
        )
        style_cell_value = ParagraphStyle(
            "CellValue",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8.5,
            leading=11,
            textColor=c_navy
        )
        style_tbl_hdr = ParagraphStyle(
            "TableHdr",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=10,
            textColor=colors.white
        )
        style_tbl_hdr_right = ParagraphStyle(
            "TableHdrRight",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=10,
            textColor=colors.white,
            alignment=2
        )
        style_tbl_cell = ParagraphStyle(
            "TableCell",
            parent=styles["Normal"],
            fontName=fn,
            fontSize=8,
            leading=10,
            textColor=c_navy
        )
        style_tbl_cell_bold = ParagraphStyle(
            "TableCellBold",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=10,
            textColor=c_navy
        )
        style_tbl_cell_right = ParagraphStyle(
            "TableCellRight",
            parent=styles["Normal"],
            fontName=fn,
            fontSize=8,
            leading=10,
            textColor=c_navy,
            alignment=2
        )
        style_tbl_cell_green = ParagraphStyle(
            "TableCellGreen",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=10,
            textColor=c_emerald,
            alignment=2
        )
        style_tbl_cell_due = ParagraphStyle(
            "TableCellDue",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#B91C1C"),
            alignment=2
        )
        style_tbl_foot = ParagraphStyle(
            "TableFoot",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8.5,
            leading=11,
            textColor=colors.white
        )
        style_tbl_foot_right = ParagraphStyle(
            "TableFootRight",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=8.5,
            leading=11,
            textColor=colors.HexColor("#FEF08A"),
            alignment=2
        )
        style_note_bold = ParagraphStyle(
            "NoteBold",
            parent=styles["Normal"],
            fontName=bn,
            fontSize=7.5,
            leading=9.5,
            textColor=c_navy
        )
        style_note_text = ParagraphStyle(
            "NoteText",
            parent=styles["Normal"],
            fontName=fn,
            fontSize=7,
            leading=9,
            textColor=c_slate
        )

        story = []

        # 1. Organization Header & Letterhead
        story.append(Paragraph("WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED", style_title))
        story.append(Spacer(1, 2))
        story.append(Paragraph("Operating under Lagos State Cooperative Societies Law (Cap C15) &bull; Registered Secretariat: Odogunyan, Ikorodu, Lagos State", style_sub))
        story.append(Spacer(1, 1))
        story.append(Paragraph("Official Secretariat Contact: wealthbridge.coopsociety@gmail.com &bull; Custody Banker: Polaris Bank Limited", style_email))
        story.append(Spacer(1, 4))

        # Banner Box
        banner_table = Table(
            [[Paragraph("OFFICIAL MONTHLY PAYMENT ADVICE & REMITTANCE VOUCHER", style_banner)]],
            colWidths=[540],
            rowHeights=[20]
        )
        banner_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_navy),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(banner_table)
        story.append(Spacer(1, 8))

        # 2. Cooperator & Advice Profile Meta Grid
        # Normalize member profile dictionary (robust against get_member_profile wrappers or raw rows)
        if isinstance(member, dict) and "member" in member and isinstance(member["member"], dict):
            m_data = member["member"]
        elif isinstance(member, dict):
            m_data = member
        else:
            m_data = {}

        # Extract name: full_name or first_name + last_name
        member_name = m_data.get("full_name") or f"{m_data.get('first_name', '')} {m_data.get('last_name', '')}".strip()
        if not member_name:
            member_name = "Valued Cooperator"

        # Member code and ID
        m_id = m_data.get("id") or advice.get("member_id") or 1
        member_code = m_data.get("member_code") or f"WMC-2026-{int(m_id):03d}"

        tier = (advice.get("tier") or m_data.get("contribution_tier") or "STANDARD").upper()
        adv_ref = advice.get("advice_reference") or f"WMC-ADV-{advice.get('billing_period', '2026-11')}-{int(m_id):04d}"
        billing_period = advice.get("billing_period") or datetime.now().strftime("%Y-%m")
        issue_date = str(advice.get("issue_date") or f"{billing_period}-01")
        due_date = str(advice.get("due_date") or f"{billing_period}-28")
        status_label = (advice.get("status") or "DUE").replace("_", " ").upper()

        meta_data = [
            [
                Paragraph("<b>COOPERATOR NAME:</b>", style_cell_label),
                Paragraph(member_name, style_cell_value),
                Paragraph("<b>ADVICE REFERENCE:</b>", style_cell_label),
                Paragraph(adv_ref, style_cell_value),
            ],
            [
                Paragraph("<b>MEMBER CODE:</b>", style_cell_label),
                Paragraph(f"<font color='#B45309'><b>{member_code}</b></font>", style_cell_value),
                Paragraph("<b>CONTRIBUTION TIER:</b>", style_cell_label),
                Paragraph(f"{tier} TIER", style_cell_value),
            ],
            [
                Paragraph("<b>BILLING PERIOD:</b>", style_cell_label),
                Paragraph(billing_period, style_cell_value),
                Paragraph("<b>DATE OF ISSUANCE:</b>", style_cell_label),
                Paragraph(issue_date, style_cell_value),
            ],
            [
                Paragraph("<b>FULFILLMENT STATUS:</b>", style_cell_label),
                Paragraph(f"<b>{status_label}</b>", style_cell_value),
                Paragraph("<b>STATUTORY DUE DATE:</b>", style_cell_label),
                Paragraph(f"<font color='#B91C1C'><b>{due_date} (Strictly due by 28th)</b></font>", style_cell_value),
            ],
        ]

        meta_table = Table(meta_data, colWidths=[110, 160, 120, 150])
        meta_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_bg_light),
            ("BOX", (0, 0), (-1, -1), 0.75, c_border),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 8))

        # 3. Itemized Financial Assessment Table (Strict Priority Waterfall)
        breakdown = advice.get("breakdown") or {}
        fines = breakdown.get("fines", {})
        reg_fee = breakdown.get("registration_fee", {})
        loan = breakdown.get("loan_repayment", {})
        welfare = breakdown.get("welfare", {})
        admin_levies = breakdown.get("admin_levies", {})
        shares = breakdown.get("share_capital", {})
        savings = breakdown.get("regular_savings", {})
        targets = breakdown.get("target_savings", {})
        arrears = breakdown.get("arrears", {})
        totals = advice.get("totals", {})

        tbl_data = [
            [
                Paragraph("Priority / Line Item", style_tbl_hdr),
                Paragraph("Statutory / Policy Category", style_tbl_hdr),
                Paragraph("Advised (Expected)", style_tbl_hdr_right),
                Paragraph("Amount Paid", style_tbl_hdr_right),
                Paragraph("Remaining Due", style_tbl_hdr_right),
            ],
            [
                Paragraph("<b>P1. Disciplinary Fines</b>", style_tbl_cell_bold),
                Paragraph("Statutory Compliance & Sanctions", style_tbl_cell),
                Paragraph(cls.format_currency(fines.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(fines.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(fines.get("remaining", 0)), style_tbl_cell_due if fines.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
        ]

        p_idx = 2
        # Priority 2: Mandatory Entrance / Registration Fee (Article 7)
        if reg_fee.get("expected", 0) > 0 or reg_fee.get("paid", 0) > 0:
            tbl_data.append([
                Paragraph(f"<b>P{p_idx}. Entrance / Registration Fee</b>", style_tbl_cell_bold),
                Paragraph("Statutory Onboarding (Article 7)", style_tbl_cell),
                Paragraph(cls.format_currency(reg_fee.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(reg_fee.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(reg_fee.get("remaining", 0)), style_tbl_cell_due if reg_fee.get("remaining", 0) > 0 else style_tbl_cell_right),
            ])
            p_idx += 1

        tbl_data.extend([
            [
                Paragraph(f"<b>P{p_idx}. Active Loan Repayment</b>", style_tbl_cell_bold),
                Paragraph("Credit Facility Amortization", style_tbl_cell),
                Paragraph(cls.format_currency(loan.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(loan.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(loan.get("remaining", 0)), style_tbl_cell_due if loan.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
            [
                Paragraph(f"<b>P{p_idx+1}. Welfare Solidarity Pool</b>", style_tbl_cell_bold),
                Paragraph("Mandatory Welfare (Article 13)", style_tbl_cell),
                Paragraph(cls.format_currency(welfare.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(welfare.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(welfare.get("remaining", 0)), style_tbl_cell_due if welfare.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
            [
                Paragraph(f"<b>P{p_idx+2}. Share Capital Equity</b>", style_tbl_cell_bold),
                Paragraph("Cooperative Equity (Article 12)", style_tbl_cell),
                Paragraph(cls.format_currency(shares.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(shares.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(shares.get("remaining", 0)), style_tbl_cell_due if shares.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
            [
                Paragraph(f"<b>P{p_idx+3}. Regular Co-op Savings</b>", style_tbl_cell_bold),
                Paragraph("Liquid Collateral (2x Borrowing)", style_tbl_cell),
                Paragraph(cls.format_currency(savings.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(savings.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(savings.get("remaining", 0)), style_tbl_cell_due if savings.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
            [
                Paragraph(f"<b>P{p_idx+4}. Target Savings Commitments</b>", style_tbl_cell_bold),
                Paragraph("Voluntary Project Ledgers", style_tbl_cell),
                Paragraph(cls.format_currency(targets.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(targets.get("paid", 0)), style_tbl_cell_green),
                Paragraph(cls.format_currency(targets.get("remaining", 0)), style_tbl_cell_due if targets.get("remaining", 0) > 0 else style_tbl_cell_right),
            ],
        ])

        if arrears.get("expected", 0) > 0:
            tbl_data.append([
                Paragraph("<b>Rollover Prior Arrears</b>", style_tbl_cell_bold),
                Paragraph("Prior Month Outstanding Balance", style_tbl_cell),
                Paragraph(cls.format_currency(arrears.get("expected", 0)), style_tbl_cell_right),
                Paragraph(cls.format_currency(0), style_tbl_cell_right),
                Paragraph(cls.format_currency(arrears.get("expected", 0)), style_tbl_cell_due),
            ])

        # Totals Row
        tot_exp = totals.get("total_expected", 0)
        tot_paid = totals.get("total_paid", 0)
        tot_bal = totals.get("outstanding_balance", 0)

        tbl_data.append([
            Paragraph("TOTAL MONTHLY OBLIGATIONS", style_tbl_foot),
            Paragraph("CONSOLIDATED ASSESSMENT", style_tbl_foot),
            Paragraph(cls.format_currency(tot_exp), style_tbl_foot_right),
            Paragraph(cls.format_currency(tot_paid), style_tbl_foot_right),
            Paragraph(cls.format_currency(tot_bal), style_tbl_foot_right),
        ])

        col_w = [145, 135, 85, 85, 90]
        item_table = Table(tbl_data, colWidths=col_w)
        item_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), c_navy),
            ("ALIGN", (0, 0), (-1, 0), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -2), 0.5, c_border),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, c_bg_light]),
            ("BACKGROUND", (0, -1), (-1, -1), c_navy),
            ("LINEABOVE", (0, -1), (-1, -1), 1.5, c_gold),
        ]))
        story.append(item_table)
        story.append(Spacer(1, 8))

        # 4. Bank Transfer Settlement Channels Box
        # GTSquad Dedicated Virtual Account is currently in Sandbox Test Mode:
        # Visually hash and badge the account so cooperators do not remit funds to dummy accounts.
        dva_num_masked = "•••• •••• ••"
        dva_bank = "Guaranty Trust Bank (Squad DVA - Test)"
        coop_bank_acc = (primary_bank and primary_bank.get("account_number")) or "1140591312"
        coop_bank_name = (primary_bank and primary_bank.get("bank_name")) or "Polaris Bank Limited"
        coop_bank_beneficiary = (primary_bank and primary_bank.get("account_name")) or "Wealthbridge Multipurpose Cooperative Society Limited"

        bank_box_data = [
            [
                Paragraph("<b>DEDICATED ACCOUNT (SQUAD DVA - SANDBOX TEST)</b>", style_note_bold),
                Paragraph("<b>SOCIETY CUSTODY TREASURY (POLARIS BANK)</b>", style_note_bold),
            ],
            [
                Paragraph(
                    f"Account Number: <b><font size='9' color='#B45309'>{dva_num_masked} (Sandbox Test Mode)</font></b><br/>"
                    f"Assigned Bank: <b>{dva_bank}</b><br/>"
                    f"Beneficiary: <b>Wealthbridge / {member_name} (Sandbox)</b><br/>"
                    f"<font color='#B91C1C'><b>⚠️ Test Mode: Direct virtual transfers disabled.</b></font>",
                    style_note_text
                ),
                Paragraph(
                    f"Account Number: <b><font size='10' color='#0A192F'>{coop_bank_acc}</font></b><br/>"
                    f"Custody Bank: <b>{coop_bank_name}</b><br/>"
                    f"Beneficiary: <b>{coop_bank_beneficiary}</b><br/>"
                    f"<font color='#047857'><b>✅ Primary Official Settlement Account</b></font>",
                    style_note_text
                ),
            ],
            [
                Paragraph(
                    "<b>Automated Waterfall Distribution Protocol:</b> Dedicated virtual accounts are currently running in <b>GTSquad Sandbox Simulation Mode</b>. Real transfers to dummy DVAs will bounce. <b>Please remit all verified cooperative payments directly to the official Society Custody Treasury (Polaris Bank: 1140591312) on the right.</b>",
                    style_note_text
                ),
                Paragraph(
                    "<b>Remittance Deadline:</b> Monthly payments are due strictly on or before the <b>28th day of each calendar month</b>. Unpaid obligations roll over into the subsequent monthly advice as arrears.",
                    style_note_text
                )
            ]
        ]
        bank_table = Table(bank_box_data, colWidths=[270, 270])
        bank_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EFF6FF")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#93C5FD")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BFDBFE")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(bank_table)
        story.append(Spacer(1, 10))

        # 5. Signatures & Official Audit Certification
        sig_data = [
            [
                Paragraph("___________________________________<br/><b>Financial Secretary</b><br/>Wealthbridge Multipurpose Secretariat", style_note_text),
                Paragraph("___________________________________<br/><b>General Secretary / President</b><br/>Executive Committee Endorsement", style_note_text),
                Paragraph(f"<b>AUDIT CERTIFIED DOCUMENT</b><br/>Platform Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}<br/>Official Invariant: <b>wealthbridge.coopsociety@gmail.com</b>", style_note_text),
            ]
        ]
        sig_table = Table(sig_data, colWidths=[180, 180, 180])
        sig_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(sig_table)

        doc.build(story)
        return buffer.getvalue()

    @classmethod
    def generate_loan_offer_schedule_pdf(cls, loan_data: Dict[str, Any]) -> bytes:
        """
        Generates an official Loan Offer & Repayment Schedule PDF after loan approval,
        itemizing Loan Form Fee, Principal, Profit/Interest, Bank Charges, Total Payable,
        Tenure, 1st Installment, Subsequent Installments, and monthly amortization schedule.
        """
        fn, bn = _ensure_advice_fonts()
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            leftMargin=36,
            rightMargin=36,
            topMargin=32,
            bottomMargin=32
        )
        styles = getSampleStyleSheet()
        c_navy = colors.HexColor("#0A192F")
        c_gold = colors.HexColor("#B45309")
        c_slate = colors.HexColor("#475569")
        c_border = colors.HexColor("#CBD5E1")
        c_bg_light = colors.HexColor("#F8FAFC")

        s_title = ParagraphStyle("LoTitle", parent=styles["Normal"], fontName=bn, fontSize=13, leading=16, textColor=c_navy, alignment=1)
        s_sub = ParagraphStyle("LoSub", parent=styles["Normal"], fontName=fn, fontSize=8.5, leading=11, textColor=c_slate, alignment=1)
        s_banner = ParagraphStyle("LoBan", parent=styles["Normal"], fontName=bn, fontSize=10, leading=13, textColor=colors.white, alignment=1)
        s_lbl = ParagraphStyle("LoLbl", parent=styles["Normal"], fontName=bn, fontSize=8, leading=10, textColor=c_slate)
        s_val = ParagraphStyle("LoVal", parent=styles["Normal"], fontName=bn, fontSize=9, leading=11, textColor=c_navy)
        s_th = ParagraphStyle("LoTh", parent=styles["Normal"], fontName=bn, fontSize=8.5, leading=10, textColor=colors.white)
        s_td = ParagraphStyle("LoTd", parent=styles["Normal"], fontName=fn, fontSize=8.5, leading=10.5, textColor=c_navy)
        s_td_r = ParagraphStyle("LoTdR", parent=styles["Normal"], fontName=fn, fontSize=8.5, leading=10.5, textColor=c_navy, alignment=2)
        s_td_rb = ParagraphStyle("LoTdRB", parent=styles["Normal"], fontName=bn, fontSize=9, leading=11, textColor=c_navy, alignment=2)
        s_note = ParagraphStyle("LoNote", parent=styles["Normal"], fontName=fn, fontSize=7.5, leading=10, textColor=c_slate)

        story = [
            Paragraph("WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED", s_title),
            Paragraph("Operating under Lagos State Cooperative Societies Law (Cap C15) &bull; Registered Secretariat: Odogunyan, Ikorodu, Lagos State", s_sub),
            Paragraph("Official Secretariat Contact: <b>wealthbridge.coopsociety@gmail.com</b> &bull; Custody Banker: Polaris Bank Limited", s_sub),
            Spacer(1, 8),
        ]

        ban_tbl = Table([[Paragraph("OFFICIAL LOAN OFFER &amp; REPAYMENT SCHEDULE", s_banner)]], colWidths=[540])
        ban_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_navy),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([ban_tbl, Spacer(1, 8)])

        meta_rows = [
            [Paragraph("BORROWER NAME:", s_lbl), Paragraph(str(loan_data.get("member_name") or "Cooperator"), s_val),
             Paragraph("LOAN REFERENCE:", s_lbl), Paragraph(str(loan_data.get("loan_reference") or ""), s_val)],
            [Paragraph("MEMBER CODE:", s_lbl), Paragraph(str(loan_data.get("member_code") or ""), s_val),
             Paragraph("FACILITY PRODUCT:", s_lbl), Paragraph(str(loan_data.get("product_name") or "Cooperative Loan"), s_val)],
            [Paragraph("APPROVAL DATE:", s_lbl), Paragraph(str(loan_data.get("approval_date") or loan_data.get("application_date") or ""), s_val),
             Paragraph("FACILITY STATUS:", s_lbl), Paragraph(str(loan_data.get("status") or "APPROVED"), s_val)],
        ]
        meta_tbl = Table(meta_rows, colWidths=[110, 160, 110, 160])
        meta_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, c_border),
            ("BACKGROUND", (0, 0), (-1, -1), c_bg_light),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([meta_tbl, Spacer(1, 10)])

        # 8-Point Statutory Receivables Summary
        summary_rows = [
            [Paragraph("Statutory Loan &amp; Receivable Component", s_th), Paragraph("Amount / Terms", s_th)],
            [Paragraph("a. Loan Form / Linked Admin Fee", s_td), Paragraph(cls.format_currency(loan_data.get("loan_form_fee", 0)), s_td_r)],
            [Paragraph("b. Approved Principal Amount", s_td), Paragraph(cls.format_currency(loan_data.get("principal_amount", 0)), s_td_r)],
            [Paragraph("c. Profit / Interest Applied", s_td), Paragraph(cls.format_currency(loan_data.get("admin_cost_fee", 0)), s_td_r)],
            [Paragraph(f"d. Bank Transfer Charges ({loan_data.get('bank_charges_note', 'CAMF, Stamp Duty, VAT, NIP')})", s_td), Paragraph(cls.format_currency(loan_data.get("bank_charges_total", 0)), s_td_r)],
            [Paragraph("<b>e. TOTAL AMOUNT PAYABLE</b>", s_val), Paragraph(cls.format_currency(loan_data.get("total_payable", 0)), s_td_rb)],
            [Paragraph("f. Number of Payback Months", s_td), Paragraph(f"{int(loan_data.get('tenure_months', 1))} Months", s_td_r)],
            [Paragraph("g. 1st Monthly Installment", s_td), Paragraph(cls.format_currency(loan_data.get("first_installment", 0)), s_td_r)],
            [Paragraph("h. Subsequent Monthly Installments", s_td), Paragraph(cls.format_currency(loan_data.get("subsequent_installment", 0)), s_td_r)],
        ]
        sum_tbl = Table(summary_rows, colWidths=[370, 170])
        sum_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), c_navy),
            ("BACKGROUND", (0, 5), (-1, 5), colors.HexColor("#FEF3C7")),
            ("GRID", (0, 0), (-1, -1), 0.5, c_border),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([sum_tbl, Spacer(1, 10)])

        # Month-by-Month Schedule Table
        sched_rows = [[
            Paragraph("Month", s_th),
            Paragraph("Installment Due", s_th),
            Paragraph("Cumulative Paid", s_th),
            Paragraph("Remaining Balance", s_th),
        ]]
        for row in loan_data.get("schedule", []):
            sched_rows.append([
                Paragraph(f"Month {row['month']}", s_td),
                Paragraph(cls.format_currency(row["installment"]), s_td_r),
                Paragraph(cls.format_currency(row["cumulative"]), s_td_r),
                Paragraph(cls.format_currency(row["remaining"]), s_td_r),
            ])
        sched_tbl = Table(sched_rows, colWidths=[110, 140, 145, 145])
        sched_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), c_navy),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c_bg_light]),
            ("GRID", (0, 0), (-1, -1), 0.4, c_border),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([sched_tbl, Spacer(1, 12)])

        sig_data = [[
            Paragraph("___________________________________<br/><b>Borrower Acceptance &amp; Signature</b><br/>Date: ______________________", s_note),
            Paragraph("___________________________________<br/><b>Credit / Financial Secretary</b><br/>Wealthbridge Secretariat", s_note),
            Paragraph(f"<b>OFFICIAL LOAN OFFER</b><br/>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}<br/><b>wealthbridge.coopsociety@gmail.com</b>", s_note),
        ]]
        sig_tbl = Table(sig_data, colWidths=[180, 180, 180])
        sig_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(sig_tbl)

        doc.build(story)
        return buffer.getvalue()
