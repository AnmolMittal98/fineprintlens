"""Deterministic quote and page verification against extracted PDF text."""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from fineprintlens.models import (
    ClauseFinding,
    ExtractionResult,
    ParsedDocument,
    ScanReport,
    VerifiedFinding,
)

DEFAULT_FUZZY_THRESHOLD = 90.0
MIN_PAGE_LENGTH_RATIO = 0.7

_HYPHEN_LINEBREAK_RE = re.compile(r"([A-Za-z0-9])-\s*\r?\n\s*([A-Za-z0-9])")
_WHITESPACE_RE = re.compile(r"\s+")

_PUNCTUATION_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",  # left single curly quote
        "\u2019": "'",  # right single curly quote / apostrophe
        "\u201a": "'",  # single low-9 quote
        "\u2032": "'",  # prime
        "\u201c": '"',  # left double curly quote
        "\u201d": '"',  # right double curly quote
        "\u201e": '"',  # double low-9 quote
        "\u2033": '"',  # double prime
        "\u2010": "-",  # hyphen
        "\u2011": "-",  # non-breaking hyphen
        "\u2012": "-",  # figure dash
        "\u2013": "-",  # en dash
        "\u2014": "-",  # em dash
        "\u2212": "-",  # minus sign
        "\u00a0": " ",  # non-breaking space
        "\u00ad": "",   # soft hyphen
    }
)


def normalize_text(text: str) -> str:
    """Normalize PDF/quote text for deterministic substring and fuzzy matching.

    - Rejoins hyphenated line breaks (`word-\\nbreak` -> `wordbreak`)
    - Normalizes Unicode compatibility forms, smart quotes, and dashes
    - Collapses all whitespace runs into single spaces and case-folds
    """
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.translate(_PUNCTUATION_TRANSLATION)
    normalized = _HYPHEN_LINEBREAK_RE.sub(r"\1\2", normalized)
    normalized = _WHITESPACE_RE.sub(" ", normalized).strip()
    return normalized.casefold()


def verify_finding(
    finding: ClauseFinding,
    pages: dict[int, str],
    *,
    fuzzy_threshold: float = DEFAULT_FUZZY_THRESHOLD,
    _normalized_pages: dict[int, str] | None = None,
) -> VerifiedFinding:
    """Verify a single ClauseFinding against 1-indexed PDF page texts.

    Strategy:
      1. Exact normalized substring match on the cited page.
      2. Exact normalized substring match across all pages (corrects wrong page).
      3. Fuzzy `rapidfuzz.fuzz.partial_ratio` across all pages (>= threshold).
    """
    base_data = finding.model_dump()
    norm_quote = normalize_text(finding.exact_quote)
    if not norm_quote:
        return VerifiedFinding(
            **base_data,
            verified=False,
            verified_page=None,
            match_score=0.0,
            match_method="unverified",
        )

    norm_pages = (
        _normalized_pages
        if _normalized_pages is not None
        else {page_num: normalize_text(text) for page_num, text in pages.items()}
    )

    # 1. Exact substring match on the cited page first.
    cited_page_text = norm_pages.get(finding.page_number, "")
    if cited_page_text and norm_quote in cited_page_text:
        return VerifiedFinding(
            **base_data,
            verified=True,
            verified_page=finding.page_number,
            match_score=100.0,
            match_method="exact",
        )

    # 2. Exact substring match across all single pages.
    sorted_page_nums = sorted(norm_pages)
    for page_num in sorted_page_nums:
        if page_num == finding.page_number:
            continue
        if norm_quote in norm_pages[page_num]:
            return VerifiedFinding(
                **base_data,
                verified=True,
                verified_page=page_num,
                match_score=100.0,
                match_method="exact",
            )

    # 2b. Exact substring match across adjacent page boundaries (clauses wrapping across pages).
    boundary_window = max(len(norm_quote) * 2, 400)
    for page_num in sorted_page_nums:
        next_page = page_num + 1
        if next_page not in norm_pages:
            continue
        left = norm_pages[page_num][-boundary_window:]
        right = norm_pages[next_page][:boundary_window]
        if left and right and norm_quote in f"{left} {right}":
            return VerifiedFinding(
                **base_data,
                verified=True,
                verified_page=page_num,
                match_score=100.0,
                match_method="exact",
            )

    # 3. Fuzzy partial_ratio across all pages and adjacent page boundaries.
    best_score = 0.0
    best_page: int | None = None
    min_page_len = int(len(norm_quote) * MIN_PAGE_LENGTH_RATIO)

    for page_num in sorted_page_nums:
        page_text = norm_pages[page_num]
        if not page_text or len(page_text) < min_page_len:
            continue
        score = float(fuzz.partial_ratio(norm_quote, page_text))
        is_better = score > best_score or (
            score == best_score
            and page_num == finding.page_number
            and best_page != finding.page_number
        )
        if is_better:
            best_score = score
            best_page = page_num

    for page_num in sorted_page_nums:
        next_page = page_num + 1
        if next_page not in norm_pages:
            continue
        left = norm_pages[page_num][-boundary_window:]
        right = norm_pages[next_page][:boundary_window]
        combined = f"{left} {right}".strip()
        if len(combined) < min_page_len:
            continue
        score = float(fuzz.partial_ratio(norm_quote, combined))
        is_better = score > best_score or (
            score == best_score
            and page_num == finding.page_number
            and best_page != finding.page_number
        )
        if is_better:
            best_score = score
            best_page = page_num

    rounded_score = round(best_score, 2)
    if best_page is not None and best_score >= fuzzy_threshold:
        return VerifiedFinding(
            **base_data,
            verified=True,
            verified_page=best_page,
            match_score=rounded_score,
            match_method="fuzzy",
        )

    return VerifiedFinding(
        **base_data,
        verified=False,
        verified_page=None,
        match_score=rounded_score,
        match_method="unverified",
    )


def verify_extraction(
    extraction: ExtractionResult,
    parsed_doc: ParsedDocument,
    *,
    fuzzy_threshold: float = DEFAULT_FUZZY_THRESHOLD,
) -> ScanReport:
    """Verify all extracted findings against a ParsedDocument and build a ScanReport."""
    norm_pages = {
        page_num: normalize_text(text) for page_num, text in parsed_doc.pages.items()
    }

    verified_findings = [
        verify_finding(
            finding,
            parsed_doc.pages,
            fuzzy_threshold=fuzzy_threshold,
            _normalized_pages=norm_pages,
        )
        for finding in extraction.findings
    ]

    total_findings = len(verified_findings)
    verified_count = sum(1 for item in verified_findings if item.verified)
    grounding_score = (
        1.0 if total_findings == 0 else round(verified_count / total_findings, 4)
    )

    return ScanReport(
        filename=parsed_doc.filename,
        document_type=extraction.document_type,
        detected_region=extraction.detected_region,
        region_label=extraction.region_label,
        region_confidence=extraction.region_confidence,
        total_pages=parsed_doc.total_pages,
        verified_count=verified_count,
        total_findings=total_findings,
        grounding_score=grounding_score,
        pii_redactions=parsed_doc.pii_redactions,
        findings=verified_findings,
    )
