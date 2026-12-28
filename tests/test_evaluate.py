"""Offline unit tests for scripts/evaluate.py."""

from pathlib import Path
import sys

import pymupdf as fitz

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import evaluate  # noqa: E402
from fineprintlens.models import ClauseFinding, ExtractionResult  # noqa: E402


def _write_sample_pdf(path: Path, text: str) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_textbox(fitz.Rect(50, 50, 560, 740), text, fontsize=11)
    doc.save(path)
    doc.close()


def test_run_evaluation_and_format_summary_offline(tmp_path: Path) -> None:
    quote = (
        "This Agreement shall automatically renew for 24 months unless written notice "
        "is delivered at least 90 days prior."
    )
    _write_sample_pdf(tmp_path / "mini.pdf", f"Section 5. {quote}")

    expectations = (
        evaluate.EvalExpectation(
            filename="mini.pdf",
            expected_topics={"90-day auto-renewal": ("automatically renew", "90 days")},
            min_findings=1,
            min_grounding_score=1.0,
        ),
    )

    def fake_extractor(_tagged_text: str) -> ExtractionResult:
        return ExtractionResult(
            document_type="SaaS Agreement",
            findings=[
                ClauseFinding(
                    clause_title="90-Day Auto-Renewal",
                    severity="High",
                    category="Auto-Renewal",
                    exact_quote=quote,
                    page_number=1,
                    plain_english_risk="Locks customer into 24-month renewal.",
                    suggested_pushback_point="Shorten notice window to 30 days.",
                )
            ],
        )

    results = evaluate.run_evaluation(
        tmp_path,
        expectations=expectations,
        extractor_fn=fake_extractor,
    )

    assert len(results) == 1
    assert results[0].passed is True
    assert results[0].grounding_score == 1.0
    assert results[0].topic_recall == 1.0

    summary = evaluate.format_summary(results)
    assert "mini.pdf" in summary
    assert "PASS" in summary
    assert "100.0%" in summary
