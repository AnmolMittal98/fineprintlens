"""Offline unit tests for clausecatcher.verifier."""

from clausecatcher.models import ClauseFinding, ExtractionResult, ParsedDocument
from clausecatcher.verifier import normalize_text, verify_extraction, verify_finding


def _make_finding(
    *,
    exact_quote: str,
    page_number: int = 1,
    title: str = "Sample Clause",
) -> ClauseFinding:
    return ClauseFinding(
        clause_title=title,
        severity="High",
        category="Auto-Renewal",
        exact_quote=exact_quote,
        page_number=page_number,
        plain_english_risk="Risk explanation.",
        suggested_pushback_point="Pushback point.",
    )


def test_normalize_text_hyphen_linebreak_smart_quotes_and_whitespace() -> None:
    raw = "Tenant\u2019s \u201cauto-\nrenewal\u201d   and   termina-\r\ntion\u00a0penalty."
    assert normalize_text(raw) == "tenant's \"autorenewal\" and termination penalty."


def test_verify_finding_exact_match_on_cited_page() -> None:
    pages = {
        1: "Standard residential lease terms and monthly payment schedule.",
        2: "This Agreement shall automatically renew for an additional 12-month term unless cancelled 60 days prior.",
    }
    finding = _make_finding(
        exact_quote="This Agreement shall automatically renew for an additional 12-month term unless cancelled 60 days prior.",
        page_number=2,
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is True
    assert verified.verified_page == 2
    assert verified.match_score == 100.0
    assert verified.match_method == "exact"


def test_verify_finding_hyphenated_linebreak_and_smart_quotes_exact_match() -> None:
    pages = {
        4: (
            "Section 12. Tenant agrees to pay an uncon-\n"
            "ditional early termina-\n"
            "tion penalty equal to \u201cthree full months\u201d of Landlord\u2019s base rent."
        )
    }
    finding = _make_finding(
        exact_quote='Tenant agrees to pay an unconditional early termination penalty equal to "three full months" of Landlord\'s base rent.',
        page_number=4,
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is True
    assert verified.verified_page == 4
    assert verified.match_score == 100.0
    assert verified.match_method == "exact"


def test_verify_finding_wrong_page_correction_exact() -> None:
    pages = {
        1: "General introduction, premises description, and lease commencement date.",
        5: "Failure to deliver written notice at least sixty (60) days before lease end binds Tenant to a new twelve-month term.",
    }
    finding = _make_finding(
        exact_quote="Failure to deliver written notice at least sixty (60) days before lease end binds Tenant to a new twelve-month term.",
        page_number=1,  # wrong page cited by LLM
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is True
    assert verified.page_number == 1
    assert verified.verified_page == 5
    assert verified.match_method == "exact"
    assert verified.match_score == 100.0


def test_verify_finding_fuzzy_match_and_wrong_page_correction() -> None:
    pages = {
        2: "Standard office rules and quiet hours from 10 PM to 7 AM daily.",
        4: "Employee shall not directly or indirectly solicit, recruit, or hire any employee or contractor of the Company for twenty-four (24) months.",
    }
    # Slight punctuation/minor wording drift -> fuzzy >= 90.0
    finding = _make_finding(
        exact_quote="Employee shall not directly or indirectly solicit, recruit or hire any employee or contractor of the Company for twenty-four months.",
        page_number=2,
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is True
    assert verified.verified_page == 4
    assert verified.match_method == "fuzzy"
    assert verified.match_score >= 90.0


def test_verify_finding_rejects_hallucinated_quote() -> None:
    pages = {
        1: "Standard residential lease covering monthly rent, utilities, and quiet enjoyment of the premises.",
        2: "Security deposit shall be returned within thirty days after move-out with an itemized statement.",
    }
    finding = _make_finding(
        exact_quote="Landlord may confiscate all personal furniture and charge a $50,000 liquidated penalty for late rent.",
        page_number=1,
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is False
    assert verified.verified_page is None
    assert verified.match_method == "unverified"
    assert verified.match_score < 90.0


def test_verify_finding_short_page_cannot_falsely_verify_long_quote() -> None:
    pages = {
        1: "Agreement",  # tiny page that appears inside the long hallucinated quote
        2: "Completely unrelated boilerplate about utilities, trash pickup, and snow removal.",
    }
    finding = _make_finding(
        exact_quote="This Agreement imposes a $99,000 lifetime non-compete across every industry on Earth.",
        page_number=1,
    )

    verified = verify_finding(finding, pages)

    assert verified.verified is False
    assert verified.verified_page is None
    assert verified.match_method == "unverified"


def test_verify_extraction_grounding_score_and_empty_findings() -> None:
    parsed_doc = ParsedDocument(
        filename="lease.pdf",
        total_pages=2,
        pages={
            1: "Tenant must pay a non-refundable $450 administrative move-out fee upon vacating.",
            2: "Governing law is the State of Illinois.",
        },
        tagged_text="[PAGE 1]\n...\n\n[PAGE 2]\n...",
    )

    # Mixed verified + unverified -> 0.5
    extraction = ExtractionResult(
        document_type="Residential Lease",
        findings=[
            _make_finding(
                exact_quote="Tenant must pay a non-refundable $450 administrative move-out fee upon vacating.",
                page_number=1,
                title="Move-Out Fee",
            ),
            _make_finding(
                exact_quote="Tenant waives all constitutional rights forever in perpetuity.",
                page_number=2,
                title="Hallucinated Clause",
            ),
        ],
    )
    report = verify_extraction(extraction, parsed_doc)
    assert report.filename == "lease.pdf"
    assert report.total_pages == 2
    assert report.total_findings == 2
    assert report.verified_count == 1
    assert report.grounding_score == 0.5

    # Zero findings -> grounding_score == 1.0
    empty_report = verify_extraction(
        ExtractionResult(document_type="Clean Contract", findings=[]),
        parsed_doc,
    )
    assert empty_report.total_findings == 0
    assert empty_report.verified_count == 0
    assert empty_report.grounding_score == 1.0


def test_verify_finding_cross_page_exact_and_fuzzy_match() -> None:
    pages = {
        1: "General definitions and preamble for this master subscription agreement.",
        2: "Standard uptime SLA applies. This Agreement shall automatically renew for successive twenty-four (24) month",
        3: "subscription periods unless Customer delivers written notice of non-renewal at least ninety (90) days prior.",
    }
    exact_cross_page = _make_finding(
        exact_quote=(
            "This Agreement shall automatically renew for successive twenty-four (24) month "
            "subscription periods unless Customer delivers written notice of non-renewal at least ninety (90) days prior."
        ),
        page_number=2,
    )
    verified_exact = verify_finding(exact_cross_page, pages)
    assert verified_exact.verified is True
    assert verified_exact.verified_page == 2
    assert verified_exact.match_method == "exact"
    assert verified_exact.match_score == 100.0

    fuzzy_cross_page = _make_finding(
        exact_quote=(
            "This Agreement shall automatically renew for successive twenty-four month "
            "subscription periods unless Customer delivers written notice of non-renewal at least ninety days prior."
        ),
        page_number=1,
    )
    verified_fuzzy = verify_finding(fuzzy_cross_page, pages)
    assert verified_fuzzy.verified is True
    assert verified_fuzzy.verified_page == 2
    assert verified_fuzzy.match_method == "fuzzy"
    assert verified_fuzzy.match_score >= 90.0
