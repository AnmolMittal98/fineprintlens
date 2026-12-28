"""Pydantic data models for ClauseCatcher extraction and verification."""

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["High", "Medium", "Low"]
ClauseCategory = Literal[
    "Auto-Renewal",
    "Financial/Fees",
    "Termination",
    "IP/Non-Compete",
    "Liability",
    "Privacy/Data",
    "Other",
]
RegionalNorm = Literal[
    "Standard in Region",
    "Aggressive / Negotiable",
    "Unusual Red Flag",
]
RegionConfidence = Literal["explicit", "inferred", "unknown"]
MatchMethod = Literal["exact", "fuzzy", "unverified"]


class ParsedDocument(BaseModel):
    """Page-indexed text extracted from a PDF document."""

    filename: str
    total_pages: int = Field(ge=1)
    pages: dict[int, str]
    tagged_text: str
    pii_redactions: dict[str, int] = Field(default_factory=dict)


class ClauseFinding(BaseModel):
    """A single risky or unusual clause extracted from a contract."""

    clause_title: str = Field(
        description="Short descriptive title of the risky clause."
    )
    everyday_summary: str = Field(
        default="",
        description=(
            "One short sentence (under 18 words) in pure everyday spoken English "
            "explaining why this was flagged, with ZERO legal jargon."
        ),
    )
    severity: Severity = Field(
        description="Risk severity level: High, Medium, or Low."
    )
    category: ClauseCategory = Field(
        description="Clause risk category."
    )
    regional_norm: RegionalNorm = Field(
        default="Aggressive / Negotiable",
        description=(
            "How common this clause is in the detected region: "
            "'Standard in Region', 'Aggressive / Negotiable', or 'Unusual Red Flag'."
        ),
    )
    regional_context: str = Field(
        default="",
        description=(
            "One concise sentence comparing this clause to normal local practices "
            "in the detected region/state so the signer knows if they are being "
            "uniquely targeted or seeing routine local boilerplate."
        ),
    )
    exact_quote: str = Field(
        description=(
            "Verbatim 1-3 contiguous sentences copied directly from the contract "
            "text without paraphrasing or ellipses."
        )
    )
    page_number: int = Field(
        ge=1,
        description="1-indexed page number from the [PAGE N] marker where the quote appears.",
    )
    plain_english_risk: str = Field(
        description="Clear, jargon-free explanation of why this clause is risky."
    )
    suggested_pushback_point: str = Field(
        description="Practical negotiation or clarification point the signer can raise."
    )
    suggested_redline: str = Field(
        default="",
        description=(
            "Optional concrete 1-sentence replacement wording the signer can "
            "propose in an email or redline."
        ),
    )


class ExtractionResult(BaseModel):
    """Structured extraction output returned by Gemini."""

    document_type: str = Field(
        description="Detected contract type (e.g., Residential Lease, Employment Offer & PIIA)."
    )
    detected_region: str = Field(
        default="Unknown",
        description=(
            "Detected governing region/jurisdiction code (e.g., 'US-IL', 'US-CA', "
            "'IN-DL', 'IN-KL', 'UK', 'EU', 'TH', or 'Unknown')."
        ),
    )
    region_label: str = Field(
        default="General / Unspecified",
        description="Human-readable region label (e.g., 'Illinois, USA', 'Delhi, India', 'Thailand').",
    )
    region_confidence: RegionConfidence = Field(
        default="unknown",
        description="Whether the region was explicitly stated, inferred, or unknown.",
    )
    findings: list[ClauseFinding] = Field(default_factory=list)


class VerifiedFinding(ClauseFinding):
    """A ClauseFinding enriched with deterministic quote and page verification."""

    verified: bool
    verified_page: int | None = None
    match_score: float = Field(ge=0.0, le=100.0)
    match_method: MatchMethod


class ScanReport(BaseModel):
    """Complete verified scan report for a PDF contract."""

    filename: str
    document_type: str = ""
    detected_region: str = "Unknown"
    region_label: str = "General / Unspecified"
    region_confidence: RegionConfidence = "unknown"
    total_pages: int = Field(ge=0)
    verified_count: int = Field(ge=0)
    total_findings: int = Field(ge=0)
    grounding_score: float = Field(ge=0.0, le=1.0)
    pii_redactions: dict[str, int] = Field(default_factory=dict)
    findings: list[VerifiedFinding] = Field(default_factory=list)
