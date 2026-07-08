from io import BytesIO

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
