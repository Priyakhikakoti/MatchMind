"""Tests for PDF resume upload, validation, and extraction."""

import io

from pypdf import PdfWriter


def _build_minimal_pdf_with_text(text: str) -> bytes:
    """Create a minimal valid single-page PDF containing selectable text."""
    # Construct a simple valid PDF stream with Helvetica text
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content_stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(content_stream)} >> stream\n".encode("latin-1")
        + content_stream
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)


def test_resume_pdf_upload_and_fallback_extraction(client):
    resume_text = "Rohan Mehta rohan@example.com Python FastAPI React SQL Remote 2 years experience"
    pdf_bytes = _build_minimal_pdf_with_text(resume_text)
    files = {"file": ("rohan_resume.pdf", io.BytesIO(pdf_bytes), "application/pdf")}

    resp = client.post("/api/candidates/upload-resume", files=files)
    assert resp.status_code == 200
    body = resp.json()
    assert body["page_count"] == 1
    assert body["extraction_method"] == "deterministic_fallback"
    assert "Python" in body["extracted_profile"]["programming_languages"]
    assert "FastAPI" in body["extracted_profile"]["skills"]
    assert body["extracted_profile"]["email"] == "rohan@example.com"


def test_reject_empty_pdf_pages(client):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    files = {"file": ("blank.pdf", io.BytesIO(buf.getvalue()), "application/pdf")}

    resp = client.post("/api/candidates/upload-resume", files=files)
    assert resp.status_code == 400
    assert "No selectable text" in resp.json()["detail"]
