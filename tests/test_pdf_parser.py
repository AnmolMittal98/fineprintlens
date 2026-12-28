"""Offline unit tests for clausecatcher.pdf_parser."""

from pathlib import Path
from types import SimpleNamespace

import pymupdf as fitz
import pytest

from clausecatcher.pdf_parser import (
    MAX_FILE_SIZE_BYTES,
    MAX_PAGES,
    FileSizeLimitError,
    PDFParserError,
    PageLimitError,
    ScannedPDFError,
    parse_pdf,
    parse_pdf_bytes,
    redact_pii_text,
)


def _create_pdf(path: Path, page_texts: list[str]) -> Path:
    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page(width=612, height=792)
        if text:
            page.insert_textbox(fitz.Rect(50, 50, 560, 740), text, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def test_parse_pdf_page_indexing_and_tagged_text(tmp_path: Path) -> None:
    pdf_path = _create_pdf(
        tmp_path / "contract.pdf",
        [
            "Page one contains standard definitions and party information for this contract.",
            "Page two covers payment schedule, invoicing terms, and late payment policies.",
            "Page three includes an automatic renewal notice clause requiring sixty days notice.",
        ],
    )

    parsed = parse_pdf(pdf_path)

    assert parsed.filename == "contract.pdf"
    assert parsed.total_pages == 3
    assert list(parsed.pages.keys()) == [1, 2, 3]
    assert "standard definitions" in parsed.pages[1]
    assert "payment schedule" in parsed.pages[2]
    assert "automatic renewal notice" in parsed.pages[3]

    assert "[PAGE 1]" in parsed.tagged_text
    assert "[PAGE 2]" in parsed.tagged_text
    assert "[PAGE 3]" in parsed.tagged_text
    assert parsed.tagged_text.index("[PAGE 1]") < parsed.tagged_text.index("[PAGE 2]")
    assert parsed.tagged_text.index("[PAGE 2]") < parsed.tagged_text.index("[PAGE 3]")


def test_parse_pdf_raises_scanned_pdf_error_when_text_sparse(tmp_path: Path) -> None:
    pdf_path = _create_pdf(
        tmp_path / "scanned.pdf",
        ["", "   ", "Page 3"],  # average well under 40 chars per page
    )

    with pytest.raises(ScannedPDFError, match="minimum required: 40"):
        parse_pdf(pdf_path)


def test_parse_pdf_raises_page_limit_error_over_100_pages(tmp_path: Path) -> None:
    filler = "This page contains more than forty characters of valid legal contract text."
    pdf_path = _create_pdf(tmp_path / "too_long.pdf", [filler] * (MAX_PAGES + 1))

    with pytest.raises(PageLimitError, match="exceeding the 100-page MVP limit"):
        parse_pdf(pdf_path)


def test_parse_pdf_raises_file_size_limit_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_path = _create_pdf(
        tmp_path / "oversized.pdf",
        ["This page has plenty of text so only the file size check should trigger."],
    )

    original_stat = Path.stat

    def fake_stat(self: Path, *args, **kwargs):
        real_stat = original_stat(self, *args, **kwargs)
        if self == pdf_path:
            return SimpleNamespace(
                st_size=MAX_FILE_SIZE_BYTES + 1,
                st_mode=real_stat.st_mode,
            )
        return real_stat

    monkeypatch.setattr(Path, "stat", fake_stat)

    with pytest.raises(FileSizeLimitError, match="exceeding the 10 MB MVP limit"):
        parse_pdf(pdf_path)


def test_parse_pdf_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        parse_pdf(tmp_path / "does_not_exist.pdf")


def test_redact_pii_text_scrubs_email_phone_and_address_without_false_positives() -> None:
    sample = (
        "Contact tenant at alex.rivera@example.com or (312) 555-0199 regarding "
        "840 Cedar Grove Avenue, Chicago, Illinois 60614. SSN 123-45-6789 and "
        "PAN ABCDE1234F. Monthly rent is $2,400.00 effective 2026-09-01 with "
        "60 days notice in any way required."
    )
    redacted, counts = redact_pii_text(sample)

    assert "alex.rivera@example.com" not in redacted
    assert "(312) 555-0199" not in redacted
    assert "840 Cedar Grove Avenue" not in redacted
    assert "123-45-6789" not in redacted
    assert "ABCDE1234F" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_ADDRESS]" in redacted
    assert "[REDACTED_ID]" in redacted
    # Ensure non-PII contract details remain intact
    assert "$2,400.00" in redacted
    assert "2026-09-01" in redacted
    assert "60 days notice in any way required." in redacted
    assert counts == {"emails": 1, "phones": 1, "addresses": 1, "ids": 2}


def test_parse_pdf_redacts_pii_by_default_and_can_be_disabled(tmp_path: Path) -> None:
    pdf_path = _create_pdf(
        tmp_path / "personal.pdf",
        [
            "Tenant Alex Rivera resides at 742 Evergreen Terrace, Apt 4B. "
            "Notices may be sent to alex@example.org or 555-867-5309."
        ],
    )

    redacted_doc = parse_pdf(pdf_path)
    assert "alex@example.org" not in redacted_doc.tagged_text
    assert "555-867-5309" not in redacted_doc.tagged_text
    assert "742 Evergreen Terrace" not in redacted_doc.tagged_text
    assert redacted_doc.pii_redactions == {"emails": 1, "phones": 1, "addresses": 1, "ids": 0}

    raw_doc = parse_pdf(pdf_path, redact_pii=False)
    assert "alex@example.org" in raw_doc.tagged_text
    assert "555-867-5309" in raw_doc.tagged_text
    assert "742 Evergreen Terrace" in raw_doc.tagged_text
    assert raw_doc.pii_redactions == {"emails": 0, "phones": 0, "addresses": 0, "ids": 0}


def test_parse_pdf_bytes_valid_redacted_and_guardrails(tmp_path: Path) -> None:
    pdf_path = _create_pdf(
        tmp_path / "memory.pdf",
        [
            "In-memory upload test for user@example.com covering standard lease terms and "
            "early termination fees across multiple sentences."
        ],
    )
    raw_bytes = pdf_path.read_bytes()

    parsed = parse_pdf_bytes(raw_bytes, filename="memory.pdf")
    assert parsed.filename == "memory.pdf"
    assert parsed.total_pages == 1
    assert "user@example.com" not in parsed.tagged_text
    assert parsed.pii_redactions["emails"] == 1

    with pytest.raises(PDFParserError, match="empty"):
        parse_pdf_bytes(b"", filename="empty.pdf")

    with pytest.raises(FileSizeLimitError, match="exceeding the 10 MB MVP limit"):
        parse_pdf_bytes(b"0" * (MAX_FILE_SIZE_BYTES + 1), filename="huge.pdf")

    with pytest.raises(PDFParserError, match="valid PDF"):
        parse_pdf_bytes(b"<html>not a real pdf</html>", filename="spoofed.pdf")
