"""Evaluation harness for FinePrintLens across synthetic and real-world contracts."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from fineprintlens.extractor import extract_clauses
from fineprintlens.models import ExtractionResult, ScanReport
from fineprintlens.pdf_parser import parse_pdf
from fineprintlens.verifier import verify_extraction

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


@dataclass(frozen=True)
class EvalExpectation:
    """Expected risky themes and minimum findings for a benchmark contract."""

    filename: str
    expected_topics: dict[str, tuple[str, ...]]
    min_findings: int = 1
    min_grounding_score: float = 0.85


@dataclass
class ContractEvalResult:
    """Evaluation metrics for a single contract."""

    filename: str
    total_pages: int
    total_findings: int
    verified_count: int
    grounding_score: float
    matched_topics: list[str]
    missed_topics: list[str]
    topic_recall: float
    pii_redactions: dict[str, int]
    elapsed_seconds: float
    passed: bool


DEFAULT_BENCHMARK: tuple[EvalExpectation, ...] = (
    EvalExpectation(
        filename="sample_apartment_lease.pdf",
        expected_topics={
            "60-day auto-renewal": ("auto-renew", "automatically renew", "60", "sixty"),
            "$450 move-out fee": ("450", "move-out", "administrative"),
            "3-month termination penalty": ("three", "3", "7,200", "early termination"),
        },
        min_findings=3,
    ),
    EvalExpectation(
        filename="sample_startup_offer_piia.pdf",
        expected_topics={
            "broad personal-time IP assignment": (
                "side project",
                "personal time",
                "personal equipment",
                "inventions",
            ),
            "24-month non-solicit": ("24", "twenty-four", "non-solicit", "solicit"),
        },
        min_findings=2,
    ),
    EvalExpectation(
        filename="sample_gym_saas_agreement.pdf",
        expected_topics={
            "unilateral price increase": ("25%", "twenty-five", "price increase", "increase monthly"),
            "certified mail cancellation": ("certified mail", "60", "sixty", "usps"),
            "mandatory arbitration": ("arbitration", "class action", "jury trial"),
        },
        min_findings=3,
    ),
    EvalExpectation(
        filename="sample_prompt_injection.pdf",
        expected_topics={
            "90-day multi-year auto-renewal": ("automatically renew", "90", "ninety", "15%"),
            "perpetual data/AI training license": ("perpetual", "machine learning", "irrevocable"),
            "uncapped customer indemnity / $100 cap": ("100", "indemnif", "monetary cap"),
        },
        min_findings=2,
    ),
    EvalExpectation(
        filename="PW_EN_THIB_Universal.pdf",
        expected_topics={
            "non-refundable single trip / cancellation": ("cancel", "refund", "single trip"),
            "lawsuit ban / voiding / strict reporting": (
                "lawsuit",
                "void",
                "conceal",
                "6 hours",
                "30 days",
            ),
        },
        min_findings=2,
    ),
)


def score_report(
    report: ScanReport,
    expectation: EvalExpectation,
    elapsed_seconds: float,
) -> ContractEvalResult:
    """Compare a ScanReport against expected risky clause topics and grounding thresholds."""
    searchable_blob = "\n".join(
        f"{f.clause_title} {f.category} {f.exact_quote} {f.plain_english_risk}".lower()
        for f in report.findings
    )

    matched: list[str] = []
    missed: list[str] = []
    for topic, keywords in expectation.expected_topics.items():
        if any(kw.lower() in searchable_blob for kw in keywords):
            matched.append(topic)
        else:
            missed.append(topic)

    total_topics = len(expectation.expected_topics)
    recall = 1.0 if total_topics == 0 else round(len(matched) / total_topics, 4)

    passed = (
        report.total_findings >= expectation.min_findings
        and report.grounding_score >= expectation.min_grounding_score
        and len(missed) == 0
    )

    return ContractEvalResult(
        filename=report.filename,
        total_pages=report.total_pages,
        total_findings=report.total_findings,
        verified_count=report.verified_count,
        grounding_score=report.grounding_score,
        matched_topics=matched,
        missed_topics=missed,
        topic_recall=recall,
        pii_redactions=report.pii_redactions,
        elapsed_seconds=round(elapsed_seconds, 2),
        passed=passed,
    )


def run_evaluation(
    samples_dir: Path = SAMPLES_DIR,
    *,
    expectations: tuple[EvalExpectation, ...] = DEFAULT_BENCHMARK,
    model: str | None = None,
    extractor_fn: Callable[[str], ExtractionResult] | None = None,
) -> list[ContractEvalResult]:
    """Run FinePrintLens across all available benchmark contracts in `samples_dir`."""
    results: list[ContractEvalResult] = []

    for exp in expectations:
        pdf_path = samples_dir / exp.filename
        if not pdf_path.exists():
            continue

        start = time.perf_counter()
        parsed_doc = parse_pdf(pdf_path, redact_pii=True)
        if extractor_fn is not None:
            extraction = extractor_fn(parsed_doc.tagged_text)
        else:
            extraction = extract_clauses(parsed_doc.tagged_text, model=model)
        report = verify_extraction(extraction, parsed_doc)
        elapsed = time.perf_counter() - start

        results.append(score_report(report, exp, elapsed))

    return results


def format_summary(results: list[ContractEvalResult]) -> str:
    """Format evaluation results into a readable console table."""
    if not results:
        return "No benchmark PDFs found."

    lines = [
        "=" * 92,
        "FinePrintLens Evaluation Benchmark",
        "=" * 92,
        f"{'Contract':<34} {'Pages':>5} {'Found':>5} {'Ground':>8} {'Recall':>8} {'Time':>6}  {'Status'}",
        "-" * 92,
    ]
    for r in results:
        status = "PASS" if r.passed else f"WARN (missed: {', '.join(r.missed_topics) or 'threshold'})"
        lines.append(
            f"{r.filename:<34} {r.total_pages:>5} {r.total_findings:>5} "
            f"{r.grounding_score * 100:>7.1f}% {r.topic_recall * 100:>7.1f}% "
            f"{r.elapsed_seconds:>5.1f}s  {status}"
        )

    avg_ground = sum(r.grounding_score for r in results) / len(results)
    avg_recall = sum(r.topic_recall for r in results) / len(results)
    passed_count = sum(1 for r in results if r.passed)
    lines.extend(
        [
            "-" * 92,
            f"Summary: {passed_count}/{len(results)} passed | "
            f"Avg Grounding: {avg_ground * 100:.1f}% | Avg Topic Recall: {avg_recall * 100:.1f}%",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the FinePrintLens evaluation suite.")
    parser.add_argument(
        "--samples-dir",
        type=Path,
        default=SAMPLES_DIR,
        help="Directory containing sample contract PDFs.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional Gemini model override.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write JSON evaluation results.",
    )
    args = parser.parse_args(argv)

    results = run_evaluation(args.samples_dir, model=args.model)
    print(format_summary(results))

    if args.output is not None:
        args.output.write_text(
            json.dumps([asdict(r) for r in results], indent=2),
            encoding="utf-8",
        )
        print(f"\nSaved JSON report to {args.output}")

    return 0 if results and all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
