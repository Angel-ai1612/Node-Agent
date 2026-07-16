"""
PDF parser.

Strategy:
1. Try pdfplumber for text-based PDFs (fast, accurate, handles tables well).
2. If a page yields no text (scanned/image-only), fall back to pytesseract OCR.

Returns structured output with per-page text and metadata.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass

import pdfplumber
import pytesseract
from PIL import Image

logger = logging.getLogger("pdf_parser")

# Minimum characters per page to consider text extraction successful
_MIN_TEXT_THRESHOLD = 20


@dataclass
class ParsedPage:
    page_number: int      # 1-indexed
    text: str
    used_ocr: bool
    table_count: int = 0


@dataclass
class ParsedPDF:
    pages: list[ParsedPage]
    full_text: str
    page_count: int
    used_ocr: bool           # True if any page needed OCR
    metadata: dict


def parse_pdf(file_bytes: bytes) -> ParsedPDF:
    """
    Parse a PDF from raw bytes.

    Returns ParsedPDF with per-page text and a combined full_text string.
    """
    pages: list[ParsedPage] = []
    any_ocr = False

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        metadata = pdf.metadata or {}
        total_pages = len(pdf.pages)

        for page in pdf.pages:
            page_num = page.page_number  # 1-indexed in pdfplumber

            # Extract tables first — convert to readable text
            tables = page.extract_tables()
            table_text = _tables_to_text(tables)
            table_count = len(tables)

            # Extract raw text
            raw_text = page.extract_text() or ""
            combined = (raw_text + "\n" + table_text).strip()

            if len(combined) >= _MIN_TEXT_THRESHOLD:
                pages.append(ParsedPage(
                    page_number=page_num,
                    text=combined,
                    used_ocr=False,
                    table_count=table_count,
                ))
            else:
                # Fallback: render page as image → OCR
                logger.info(f"Page {page_num}: insufficient text ({len(combined)} chars), running OCR")
                ocr_text = _ocr_page(page)
                any_ocr = True
                pages.append(ParsedPage(
                    page_number=page_num,
                    text=ocr_text or combined,
                    used_ocr=True,
                    table_count=table_count,
                ))

    full_text = "\n\n".join(
        f"--- Page {p.page_number} ---\n{p.text}"
        for p in pages
        if p.text.strip()
    )

    return ParsedPDF(
        pages=pages,
        full_text=full_text,
        page_count=total_pages,
        used_ocr=any_ocr,
        metadata=metadata,
    )


def _tables_to_text(tables: list[list[list[str | None]]]) -> str:
    """Convert pdfplumber table data to readable text rows."""
    if not tables:
        return ""
    lines = []
    for table in tables:
        for row in table:
            clean = [cell or "" for cell in row]
            lines.append(" | ".join(clean))
        lines.append("")  # blank line between tables
    return "\n".join(lines)


def _ocr_page(page) -> str:
    """Render a pdfplumber page to image and run Tesseract OCR."""
    try:
        # pdfplumber exposes the underlying pymupdf page for rasterisation
        pil_image = page.to_image(resolution=200).original
        # Tesseract: English + Hindi (common in Indian business docs)
        text = pytesseract.image_to_string(pil_image, lang="eng+hin")
        return text.strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "PDF parsing failed: OCR dependency missing. Install Tesseract OCR and add it to PATH, then retry the scanned PDF."
        ) from exc
    except Exception as e:
        logger.warning(f"OCR failed on page {page.page_number}: {e}")
        return ""
