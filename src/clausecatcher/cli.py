"""Command-line interface for ClauseCatcher."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from google.genai import errors as genai_errors

from clausecatcher.extractor import extract_clauses
from clausecatcher.models import ScanReport, VerifiedFinding
from clausecatcher.pdf_parser import PDFParserError, parse_pdf
from clausecatcher.verifier import verify_extraction


def scan_pdf(
    pdf_path: str | Path,
    *,
    model: str | None = None,
    redact_pii: bool = True,
    region_hint: str | None = None,
) -> ScanReport:
    """Run the full parse -> extract -> verify pipeline on a PDF contract."""
    parsed_doc = parse_pdf(pdf_path, redact_pii=redact_pii)
    extraction = extract_clauses(
        parsed_doc.tagged_text,
        model=model,
        region_hint=region_hint,
    )
    return verify_extraction(extraction, parsed_doc)


def _verification_badge(finding: VerifiedFinding) -> str:
    if finding.verified and finding.verified_page is not None:
        page_info = f"Page {finding.verified_page}"
        if finding.verified_page != finding.page_number:
            page_info += f" (corrected from p. {finding.page_number})"
        if finding.match_method == "exact":
            return f"[VERIFIED · exact · {page_info}]"
        return f"[VERIFIED · fuzzy {finding.match_score:.1f}% · {page_info}]"
    return f"[UNVERIFIED · score {finding.match_score:.1f}% · cited p. {finding.page_number}]"


def format_report(report: ScanReport) -> str:
    """Format a ScanReport into a readable CLI summary."""
    high_count = sum(1 for f in report.findings if f.severity == "High")
    med_count = sum(1 for f in report.findings if f.severity == "Medium")
    low_count = sum(1 for f in report.findings if f.severity == "Low")
    pii_total = sum(report.pii_redactions.values())
    pii_summary = (
        f"emails={report.pii_redactions.get('emails', 0)}, "
        f"phones={report.pii_redactions.get('phones', 0)}, "
        f"addresses={report.pii_redactions.get('addresses', 0)}, "
        f"ids={report.pii_redactions.get('ids', 0)}"
        if pii_total > 0
        else "none detected"
    )

    lines = [
        "=" * 76,
        f"FinePrintLens Scan Report: {report.filename}",
        "=" * 76,
        f"Document Type   : {report.document_type or 'Unknown'}",
        f"Region          : {report.region_label} ({report.detected_region})",
        f"Total Pages     : {report.total_pages}",
        f"Grounding Score : {report.grounding_score * 100:.1f}% "
        f"({report.verified_count}/{report.total_findings} verified)",
        f"Severity Counts : High={high_count} | Medium={med_count} | Low={low_count}",
        f"PII Redacted    : {pii_summary}",
        "-" * 76,
    ]

    if not report.findings:
        lines.append("No materially risky clauses were flagged.")
        return "\n".join(lines)

    severity_order = {"High": 0, "Medium": 1, "Low": 2}
    norm_order = {
        "Unusual Red Flag": 0,
        "Aggressive / Negotiable": 1,
        "Standard in Region": 2,
    }
    ordered_findings = sorted(
        report.findings,
        key=lambda item: (
            norm_order.get(item.regional_norm, 1),
            severity_order[item.severity],
            item.page_number,
        ),
    )

    for idx, finding in enumerate(ordered_findings, start=1):
        badge = _verification_badge(finding)
        lines.extend(
            [
                f"{idx}. [{finding.severity.upper()}] {finding.clause_title} ({finding.category})",
                f"   Status   : {badge} · {finding.regional_norm}",
            ]
        )
        if finding.everyday_summary:
            lines.append(f"   Plain    : {finding.everyday_summary}")
        if finding.regional_context:
            lines.append(f"   Local    : {finding.regional_context}")
        lines.extend(
            [
                f'   Quote    : "{finding.exact_quote}"',
                f"   Risk     : {finding.plain_english_risk}",
                f"   Pushback : {finding.suggested_pushback_point}",
            ]
        )
        if finding.suggested_redline:
            lines.append(f"   Redline  : {finding.suggested_redline}")
        lines.append("")

    lines.append(
        "Note: FinePrintLens provides plain-English contract triage, not legal advice."
    )
    return "\n".join(lines).rstrip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="clausecatcher",
        description="Scan a multi-page PDF contract for risky fine-print clauses.",
    )
    parser.add_argument("pdf_path", help="Path to the PDF contract file to scan.")
    parser.add_argument(
        "--model",
        default=None,
        help="Optional Gemini model override (defaults to GEMINI_MODEL or gemini-3.5-flash-lite).",
    )
    parser.add_argument(
        "--region",
        default=None,
        help="Optional region/state for market-norm context (e.g., 'California, USA' or 'Delhi, India').",
    )
    parser.add_argument(
        "--no-redact-pii",
        action="store_true",
        help="Disable local PII redaction before sending contract text to Gemini.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output the verified ScanReport as formatted JSON.",
    )
    args = parser.parse_args(argv)

    try:
        report = scan_pdf(
            args.pdf_path,
            model=args.model,
            redact_pii=not args.no_redact_pii,
            region_hint=args.region,
        )
    except (FileNotFoundError, PDFParserError, ValueError, genai_errors.APIError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(report.model_dump_json(indent=2))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
