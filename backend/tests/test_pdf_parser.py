from io import BytesIO

import pytest
import pytesseract
from reportlab.pdfgen import canvas

from app.ingestion.pdf_parser import _ocr_page, parse_pdf


def test_parse_digital_pdf_extracts_text():
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, "Invoice for website project: INR 15000")
    pdf.save()

    parsed = parse_pdf(buffer.getvalue())

    assert parsed.page_count == 1
    assert not parsed.used_ocr
    assert "Invoice for website project" in parsed.full_text


def test_ocr_failure_returns_empty_string():
    class FakePage:
        page_number = 1

        def to_image(self, resolution):
            raise RuntimeError("tesseract missing")

    assert _ocr_page(FakePage()) == ""


def test_missing_tesseract_reports_a_clear_pdf_error(monkeypatch):
    class FakePage:
        page_number = 1

        def to_image(self, resolution):
            return type("RenderedPage", (), {"original": object()})()

    def raise_tesseract_missing(*_args, **_kwargs):
        raise pytesseract.TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "image_to_string", raise_tesseract_missing)

    with pytest.raises(RuntimeError, match="PDF parsing failed: OCR dependency missing"):
        _ocr_page(FakePage())
