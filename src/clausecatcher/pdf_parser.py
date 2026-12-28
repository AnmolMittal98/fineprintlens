"""Page-indexed PDF extraction with hard MVP guardrails and local PII redaction."""

import re
from pathlib import Path

import pymupdf as fitz

from clausecatcher.models import ParsedDocument

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PAGES = 100
MIN_AVG_CHARS_PER_PAGE = 40
MAX_TOTAL_EXTRACTED_CHARS = 500_000  # ~125k tokens; prevents PDF decompression bombs

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}"
    r"|\+\d{1,3}[\s.-](?:\(?\d{2,4}\)?[\s.-]){2,3}\d{3,4}"
    r")\b"
)
_ADDRESS_RE = re.compile(
    r"\b\d{1,6}\s+"
    r"(?:[NSEW]\.?\s+)?"
    r"(?:[A-Z][A-Za-z0-9'.-]*\s+){1,4}"
    r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|"
    r"Way|Place|Pl|Circle|Cir|Parkway|Pkwy|Terrace|Ter|Trail|Trl|Highway|Hwy)\b\.?"
    r"(?:,?\s*(?:Apt|Apartment|Unit|Suite|Ste|#)\s*[A-Za-z0-9-]+)?"
    r"(?:,\s*[A-Z][A-Za-z.\s]+,\s*(?:[A-Z]{2}|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+\d{5}(?:-\d{4})?)?"
)
_ID_NUMBER_RE = re.compile(
    r"(?:"
    r"\b\d{3}-\d{2}-\d{4}\b"  # US SSN
    r"|\b[A-Z]{5}\d{4}[A-Z]\b"  # India PAN
    r")"
)


def redact_pii_text(text: str) -> tuple[str, dict[str, int]]:
    """Locally scrub emails, phone numbers, street addresses, and national IDs from text.

    Returns the redacted text and a per-category redaction count dict.
    """
    redacted, email_count = _EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    redacted, phone_count = _PHONE_RE.subn("[REDACTED_PHONE]", redacted)
    redacted, address_count = _ADDRESS_RE.subn("[REDACTED_ADDRESS]", redacted)
    redacted, id_count = _ID_NUMBER_RE.subn("[REDACTED_ID]", redacted)
    return redacted, {
        "emails": email_count,
        "phones": phone_count,
        "addresses": address_count,
        "ids": id_count,
    }


class PDFParserError(Exception):
    """Base exception for PDF parsing and validation failures."""


class FileSizeLimitError(PDFParserError):
    """Raised when a PDF exceeds the maximum allowed file size."""


class PageLimitError(PDFParserError):
    """Raised when a PDF has zero pages or exceeds the maximum page count."""


class ScannedPDFError(PDFParserError):
    """Raised when extracted text averages too few characters per page (likely scanned)."""


def _extract_from_doc(
    doc: fitz.Document,
    filename: str,
    *,
    redact_pii: bool,
) -> ParsedDocument:
    """Shared guardrail enforcement, text extraction, and optional PII redaction."""
    with doc:
        total_pages = doc.page_count
        if total_pages == 0:
            raise PageLimitError(f"PDF '{filename}' contains 0 pages.")
        if total_pages > MAX_PAGES:
            raise PageLimitError(
                f"PDF '{filename}' has {total_pages} pages, exceeding the {MAX_PAGES}-page MVP limit."
            )

        raw_pages: dict[int, str] = {}
        for page_num, page in enumerate(doc, start=1):
            raw_pages[page_num] = page.get_text("text")

    total_chars = sum(len(text.strip()) for text in raw_pages.values())
    if total_chars > MAX_TOTAL_EXTRACTED_CHARS:
        raise PDFParserError(
            f"PDF '{filename}' contains {total_chars:,} extracted characters, "
            f"exceeding the {MAX_TOTAL_EXTRACTED_CHARS:,}-character safety limit."
        )
    avg_chars = total_chars / total_pages
    if avg_chars < MIN_AVG_CHARS_PER_PAGE:
        raise ScannedPDFError(
            f"PDF '{filename}' averages only {avg_chars:.1f} characters per page "
            f"(minimum required: {MIN_AVG_CHARS_PER_PAGE}). Scanned or image-only PDFs "
            "are not supported in this MVP."
        )

    redaction_totals = {"emails": 0, "phones": 0, "addresses": 0, "ids": 0}
    pages: dict[int, str] = {}
    for page_num, text in raw_pages.items():
        if redact_pii:
            cleaned, counts = redact_pii_text(text)
            pages[page_num] = cleaned
            for key, count in counts.items():
                redaction_totals[key] += count
        else:
            pages[page_num] = text

    tagged_sections = [
        f"[PAGE {page_num}]\n{text.strip()}" for page_num, text in pages.items()
    ]
    tagged_text = "\n\n".join(tagged_sections)

    return ParsedDocument(
        filename=filename,
        total_pages=total_pages,
        pages=pages,
        tagged_text=tagged_text,
        pii_redactions=redaction_totals,
    )


def parse_pdf_bytes(
    data: bytes,
    filename: str = "uploaded.pdf",
    *,
    redact_pii: bool = True,
) -> ParsedDocument:
    """Parse an in-memory PDF byte buffer with the same hard MVP guardrails."""
    file_size = len(data)
    if file_size == 0:
        raise PDFParserError(f"PDF '{filename}' is empty (0 bytes).")
    if file_size > MAX_FILE_SIZE_BYTES:
        size_mb = file_size / (1024 * 1024)
        raise FileSizeLimitError(
            f"PDF '{filename}' is {size_mb:.2f} MB, exceeding the 10 MB MVP limit."
        )
    if b"%PDF-" not in data[:1024]:
        raise PDFParserError(
            f"File '{filename}' does not appear to be a valid PDF document."
        )

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFParserError(f"Failed to open PDF '{filename}': {exc}") from exc

    return _extract_from_doc(doc, filename=filename, redact_pii=redact_pii)


def parse_pdf(pdf_path: str | Path, *, redact_pii: bool = True) -> ParsedDocument:
    """Parse a PDF page-by-page into a 1-indexed map and [PAGE N]-tagged text.

    Enforces hard MVP limits:
      - Max file size: 10 MB
      - Max pages: 100
      - Minimum average extracted text: 40 characters per page

    When `redact_pii=True` (default), emails, phone numbers, and street addresses
    are scrubbed locally before returning `pages` and `tagged_text`, keeping
    quote verification consistent with the redacted text sent to Gemini.
    """
    path = Path(pdf_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"PDF file not found: {path}")

    file_size = path.stat().st_size
    if file_size > MAX_FILE_SIZE_BYTES:
        size_mb = file_size / (1024 * 1024)
        raise FileSizeLimitError(
            f"PDF '{path.name}' is {size_mb:.2f} MB, exceeding the 10 MB MVP limit."
        )

    try:
        doc = fitz.open(path)
    except Exception as exc:
        raise PDFParserError(f"Failed to open PDF '{path.name}': {exc}") from exc

    return _extract_from_doc(doc, filename=path.name, redact_pii=redact_pii)
