"""
Invoice PDF generator.

Produces a GST-compliant invoice PDF using ReportLab.
Matches the format expected by Indian tax authorities:
  - Supplier GSTIN + address
  - HSN/SAC codes on line items
  - CGST + SGST split (or IGST for inter-state)
  - Invoice number in sequential format (INV-2024-001)

Returns raw PDF bytes — caller uploads to Supabase Storage.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph,
    Spacer, HRFlowable,
)
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class InvoiceLineItem:
    description: str
    hsn_sac: str = "998314"      # Default: IT services SAC code
    quantity: float = 1.0
    unit_price: float = 0.0

    @property
    def amount(self) -> float:
        return round(self.quantity * self.unit_price, 2)


@dataclass
class BusinessProfile:
    name: str
    address: str
    city: str
    state: str
    pincode: str
    gstin: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


@dataclass
class ClientProfile:
    name: str
    company: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    state: Optional[str] = None


@dataclass
class InvoiceData:
    invoice_number: str
    invoice_date: date
    due_date: Optional[date]
    business: BusinessProfile
    client: ClientProfile
    line_items: list[InvoiceLineItem]
    gst_rate: float = 18.0          # percentage
    is_interstate: bool = False      # True → IGST; False → CGST+SGST
    notes: Optional[str] = None


# ── Generator ─────────────────────────────────────────────────────────────────

# Brand colors
_DARK   = colors.HexColor("#1a1a1a")
_ACCENT = colors.HexColor("#c4a97d")
_LIGHT  = colors.HexColor("#f5f2ee")
_BORDER = colors.HexColor("#e0d8cc")
_MUTED  = colors.HexColor("#6b6659")
_WHITE  = colors.white


def generate_invoice_pdf(data: InvoiceData) -> bytes:
    """
    Generate a GST-compliant invoice PDF.
    Returns raw bytes suitable for upload or streaming.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15*mm,
        rightMargin=15*mm,
        topMargin=15*mm,
        bottomMargin=15*mm,
    )

    styles = _build_styles()
    story = []

    # ── Header ────────────────────────────────────────────────────────────────
    story.extend(_build_header(data, styles))
    story.append(Spacer(1, 6*mm))

    # ── Bill to / Invoice details ──────────────────────────────────────────────
    story.extend(_build_parties(data, styles))
    story.append(Spacer(1, 6*mm))

    # ── Line items table ───────────────────────────────────────────────────────
    story.extend(_build_line_items(data, styles))
    story.append(Spacer(1, 6*mm))

    # ── Totals ─────────────────────────────────────────────────────────────────
    story.extend(_build_totals(data, styles))
    story.append(Spacer(1, 8*mm))

    # ── Footer ─────────────────────────────────────────────────────────────────
    story.extend(_build_footer(data, styles))

    doc.build(story)
    return buf.getvalue()


# ── Section builders ──────────────────────────────────────────────────────────

def _build_header(data: InvoiceData, styles) -> list:
    biz = data.business

    header_data = [[
        Paragraph(escape(biz.name), styles["biz_name"]),
        Paragraph("TAX INVOICE" if data.gst_rate > 0 else "INVOICE", styles["invoice_label"]),
    ]]
    header_table = Table(header_data, colWidths=[100*mm, 75*mm])
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
    ]))

    biz_lines = [
        biz.address,
        f"{biz.city}, {biz.state} – {biz.pincode}",
    ]
    if biz.gstin:
        biz_lines.append(f"GSTIN: {biz.gstin}")
    if biz.email:
        biz_lines.append(biz.email)
    if biz.phone:
        biz_lines.append(biz.phone)

    biz_lines = [line for line in biz_lines if line and line.strip(" ,-â€“")]
    biz_detail = Paragraph("<br/>".join(escape(line) for line in biz_lines), styles["small_muted"])

    inv_lines = [
        f"<b>Invoice No:</b> {data.invoice_number}",
        f"<b>Date:</b> {data.invoice_date.strftime('%d %b %Y')}",
    ]
    if data.due_date:
        inv_lines.append(f"<b>Due Date:</b> {data.due_date.strftime('%d %b %Y')}")

    inv_detail = Paragraph("<br/>".join(inv_lines), styles["small_right"])

    detail_data = [[biz_detail, inv_detail]]
    detail_table = Table(detail_data, colWidths=[100*mm, 75*mm])
    detail_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
    ]))

    return [
        header_table,
        Spacer(1, 2*mm),
        detail_table,
        HRFlowable(width="100%", thickness=1, color=_ACCENT, spaceAfter=0),
    ]


def _build_parties(data: InvoiceData, styles) -> list:
    client = data.client

    bill_to_lines = ["<b>Bill To</b>"]
    bill_to_lines.append(escape(client.name))
    if client.company:
        bill_to_lines.append(escape(client.company))
    if client.address:
        bill_to_lines.append(escape(client.address))
    if client.state:
        bill_to_lines.append(f"State: {escape(client.state)}")
    if client.gstin:
        bill_to_lines.append(f"GSTIN: {client.gstin}")

    bill_para = Paragraph("<br/>".join(bill_to_lines), styles["normal"])

    box_data = [[bill_para]]
    box = Table(box_data, colWidths=[175*mm])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), _LIGHT),
        ("BOX", (0, 0), (-1, -1), 0.5, _BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return [box]


def _build_line_items(data: InvoiceData, styles) -> list:
    header_row = ["#", "Description", "HSN/SAC", "Qty", "Rate (₹)", "Amount (₹)"]
    rows = [header_row]

    for i, item in enumerate(data.line_items, 1):
        rows.append([
            str(i),
            item.description,
            item.hsn_sac,
            f"{item.quantity:.0f}" if item.quantity == int(item.quantity) else f"{item.quantity:.2f}",
            f"{item.unit_price:,.2f}",
            f"{item.amount:,.2f}",
        ])

    col_widths = [10*mm, 80*mm, 22*mm, 15*mm, 24*mm, 24*mm]
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        # Header
        ("BACKGROUND", (0, 0), (-1, 0), _DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), _WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        # Body rows
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TOPPADDING", (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
        ("ALIGN", (0, 1), (0, -1), "CENTER"),   # #
        ("ALIGN", (3, 1), (5, -1), "RIGHT"),     # Qty, Rate, Amount
        ("ALIGN", (2, 1), (2, -1), "CENTER"),    # HSN
        # Alternating rows
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_WHITE, _LIGHT]),
        # Grid
        ("GRID", (0, 0), (-1, -1), 0.4, _BORDER),
        ("LINEBELOW", (0, 0), (-1, 0), 1, _DARK),
    ]))
    return [table]


def _build_totals(data: InvoiceData, styles) -> list:
    subtotal = sum(item.amount for item in data.line_items)
    gst_amount = round(subtotal * data.gst_rate / 100, 2)
    total = round(subtotal + gst_amount, 2)

    rows = [
        ["Subtotal", f"₹{subtotal:,.2f}"],
    ]

    if data.gst_rate <= 0:
        pass
    elif data.is_interstate:
        rows.append([f"IGST @ {data.gst_rate}%", f"₹{gst_amount:,.2f}"])
    else:
        half = round(gst_amount / 2, 2)
        rows.append([f"CGST @ {data.gst_rate/2:.1f}%", f"₹{half:,.2f}"])
        rows.append([f"SGST @ {data.gst_rate/2:.1f}%", f"₹{half:,.2f}"])

    rows.append(["TOTAL DUE", f"₹{total:,.2f}"])

    table = Table(rows, colWidths=[145*mm, 30*mm])
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -2), 9),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 11),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEABOVE", (0, -1), (-1, -1), 1, _DARK),
        ("BACKGROUND", (0, -1), (-1, -1), _LIGHT),
        ("TEXTCOLOR", (0, -1), (-1, -1), _DARK),
    ]))
    return [table]


def _build_footer(data: InvoiceData, styles) -> list:
    elements = [
        HRFlowable(width="100%", thickness=0.5, color=_BORDER, spaceBefore=0),
        Spacer(1, 4*mm),
    ]

    if data.notes:
        safe_notes = escape(data.notes).replace("\n", "<br/>")
        elements.append(Paragraph(f"<b>Notes:</b> {safe_notes}", styles["small_muted"]))
        elements.append(Spacer(1, 3*mm))

    elements.append(Paragraph(
        "This is a computer-generated invoice and does not require a physical signature.",
        styles["tiny_muted"],
    ))
    return elements


# ── Styles ─────────────────────────────────────────────────────────────────────

def _build_styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "biz_name": ParagraphStyle(
            "biz_name", fontSize=16, fontName="Helvetica-Bold",
            textColor=_DARK, spaceAfter=2,
        ),
        "invoice_label": ParagraphStyle(
            "invoice_label", fontSize=13, fontName="Helvetica-Bold",
            textColor=_ACCENT, alignment=TA_RIGHT, spaceAfter=2,
        ),
        "normal": ParagraphStyle(
            "normal", fontSize=9, fontName="Helvetica",
            textColor=_DARK, leading=14,
        ),
        "small_muted": ParagraphStyle(
            "small_muted", fontSize=8, fontName="Helvetica",
            textColor=_MUTED, leading=13,
        ),
        "small_right": ParagraphStyle(
            "small_right", fontSize=8, fontName="Helvetica",
            textColor=_DARK, leading=14, alignment=TA_RIGHT,
        ),
        "tiny_muted": ParagraphStyle(
            "tiny_muted", fontSize=7, fontName="Helvetica",
            textColor=_MUTED, alignment=TA_CENTER,
        ),
    }
