"""Offline unit tests for the FinePrintLens FastAPI web backend."""

from pathlib import Path

import pymupdf as fitz
from fastapi.testclient import TestClient

from fineprintlens.models import ClauseFinding, ExtractionResult
from fineprintlens.web import create_app


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=612, height=792)
        if text:
            page.insert_textbox(fitz.Rect(50, 50, 560, 740), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _build_test_client(samples_dir: Path, expected_quote: str) -> TestClient:
    def fake_extractor(_tagged_text: str, _model: str | None) -> ExtractionResult:
        return ExtractionResult(
            document_type="Residential Lease",
            findings=[
                ClauseFinding(
                    clause_title="60-Day Auto-Renewal Trap",
                    severity="High",
                    category="Auto-Renewal",
                    exact_quote=expected_quote,
                    page_number=1,
                    plain_english_risk="Auto-renews for 12 months if you miss notice.",
                    suggested_pushback_point="Ask for month-to-month conversion.",
                )
            ],
        )

    app = create_app(samples_dir=samples_dir, extractor_fn=fake_extractor)
    return TestClient(app)


def test_web_index_health_and_samples(tmp_path: Path) -> None:
    sample_pdf = tmp_path / "demo.pdf"
    sample_pdf.write_bytes(
        _make_pdf_bytes(["Standard contract terms with sufficient text length for parsing."])
    )
    client = _build_test_client(tmp_path, "Standard contract terms")

    res_home = client.get("/")
    assert res_home.status_code == 200
    assert "FinePrintLens" in res_home.text

    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json()["status"] == "ok"
    assert res_health.json()["default_model"] == "gemini-3.5-flash-lite"

    res_samples = client.get("/api/samples")
    assert res_samples.status_code == 200
    assert res_samples.json()["samples"][0]["filename"] == "demo.pdf"


def test_web_scan_upload_verifies_and_redacts_pii(tmp_path: Path) -> None:
    quote = "This lease automatically renews for twelve months unless notice is given 60 days prior."
    pdf_bytes = _make_pdf_bytes(
        [f"Tenant email alex@example.com. {quote}"]
    )
    client = _build_test_client(tmp_path, quote)

    res = client.post(
        "/api/scan",
        files={"file": ("lease.pdf", pdf_bytes, "application/pdf")},
        data={"redact_pii": "true", "model": "gemini-3.5-flash-lite"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["filename"] == "lease.pdf"
    assert body["grounding_score"] == 1.0
    assert body["verified_count"] == 1
    assert body["pii_redactions"]["emails"] == 1
    assert "alex@example.com" not in body["pages"]["1"]
    assert "[REDACTED_EMAIL]" in body["pages"]["1"]


def test_web_scan_rejects_non_pdf_and_scanned_pdf(tmp_path: Path) -> None:
    client = _build_test_client(tmp_path, "anything")

    bad_ext = client.post(
        "/api/scan",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    blank_pdf = _make_pdf_bytes([""])
    scanned_res = client.post(
        "/api/scan",
        files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
    )
    assert scanned_res.status_code == 422
    assert "Scanned or image-only PDFs" in scanned_res.json()["detail"]


def test_web_scan_sample_and_path_traversal_protection(tmp_path: Path) -> None:
    quote = "This lease automatically renews for twelve months unless notice is given 60 days prior."
    (tmp_path / "lease.pdf").write_bytes(_make_pdf_bytes([quote]))
    client = _build_test_client(tmp_path, quote)

    ok_res = client.post("/api/scan-sample/lease.pdf")
    assert ok_res.status_code == 200
    assert ok_res.json()["grounding_score"] == 1.0

    traversal = client.post("/api/scan-sample/..%2F.env")
    assert traversal.status_code in (400, 404)


def test_web_security_headers_model_allowlist_region_byok_and_rate_limit(
    tmp_path: Path,
) -> None:
    quote = "This lease automatically renews for twelve months unless notice is given 60 days prior."
    (tmp_path / "lease.pdf").write_bytes(_make_pdf_bytes([quote]))
    captured: list[dict] = []

    def spy_extractor(
        _tagged_text: str,
        model: str | None,
        *,
        region_hint: str | None = None,
        api_key: str | None = None,
    ) -> ExtractionResult:
        captured.append({"model": model, "region_hint": region_hint, "api_key": api_key})
        return ExtractionResult(
            document_type="Residential Lease",
            detected_region="IN-DL",
            region_label="Delhi NCR, India",
            region_confidence="explicit",
            findings=[
                ClauseFinding(
                    clause_title="60-Day Auto-Renewal",
                    everyday_summary="You get locked in for another year unless you cancel 60 days early.",
                    severity="High",
                    category="Auto-Renewal",
                    regional_norm="Aggressive / Negotiable",
                    regional_context="Delhi leases usually default to 11 months with 30 days notice.",
                    exact_quote=quote,
                    page_number=1,
                    plain_english_risk="Auto-renews for 12 months if you miss notice.",
                    suggested_pushback_point="Ask for 30 days notice.",
                    suggested_redline="Either party may terminate with 30 days written notice.",
                )
            ],
        )

    app = create_app(
        samples_dir=tmp_path,
        extractor_fn=spy_extractor,
        rate_limit_per_min=2,
    )
    client = TestClient(app)

    # 1. Valid request forwards region + BYOK key and attaches security headers
    ok = client.post(
        "/api/scan-sample/lease.pdf?region=Delhi+NCR,+India",
        headers={"X-Gemini-Api-Key": "AIzaSyTestByokKey1234567890"},
    )
    assert ok.status_code == 200
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert ok.headers["x-frame-options"] == "DENY"
    assert ok.headers["referrer-policy"] == "no-referrer"
    assert "script-src 'self'" in ok.headers["content-security-policy"]
    assert "no-store" in ok.headers["cache-control"]
    assert ok.headers["cross-origin-opener-policy"] == "same-origin"
    body = ok.json()
    assert body["region_label"] == "Delhi NCR, India"
    assert body["findings"][0]["everyday_summary"].startswith("You get locked in")
    assert body["findings"][0]["regional_norm"] == "Aggressive / Negotiable"
    assert captured[0]["region_hint"] == "Delhi NCR, India"
    assert captured[0]["api_key"] == "AIzaSyTestByokKey1234567890"

    # 2. Disallowed model is rejected cleanly with 400
    bad_model = client.post("/api/scan-sample/lease.pdf?model=gemini-ultra-expensive")
    assert bad_model.status_code == 400
    assert "Unsupported model" in bad_model.json()["detail"]

    # 3. Third scan within the same minute triggers per-IP rate limit (429)
    limited = client.post("/api/scan-sample/lease.pdf")
    assert limited.status_code == 429


def test_web_byok_required_and_production_mode_hardening(tmp_path: Path) -> None:
    quote = "This lease automatically renews for twelve months unless notice is given 60 days prior."
    (tmp_path / "lease.pdf").write_bytes(_make_pdf_bytes([quote]))

    def fake_extractor(_tagged_text: str, _model: str | None) -> ExtractionResult:
        return ExtractionResult(document_type="Lease", findings=[])

    app = create_app(
        samples_dir=tmp_path,
        extractor_fn=fake_extractor,
        byok_required=True,
        production_mode=True,
        rate_limit_per_min=0,
    )
    client = TestClient(app)

    # Production mode disables Swagger / OpenAPI docs
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    # Health advertises byok_required without leaking keys
    health = client.get("/api/health").json()
    assert health["byok_required"] is True
    assert health["server_key_configured"] is False

    # Missing BYOK key returns 401
    missing = client.post("/api/scan-sample/lease.pdf")
    assert missing.status_code == 401

    # Malformed BYOK key returns 400
    malformed = client.post(
        "/api/scan-sample/lease.pdf",
        headers={"X-Gemini-Api-Key": "short bad key\n"},
    )
    assert malformed.status_code == 400

    # Valid BYOK key succeeds (including copied from .env with GEMINI_API_KEY= prefix or quotes)
    valid = client.post(
        "/api/scan-sample/lease.pdf",
        headers={"X-Gemini-Api-Key": 'GEMINI_API_KEY="AIzaSyValidUserKey1234567890"'},
    )
    assert valid.status_code == 200

    # PWA manifest endpoint works cleanly
    manifest_res = client.get("/manifest.webmanifest")
    assert manifest_res.status_code == 200
    assert manifest_res.json()["name"] == "FinePrintLens"


def test_web_optional_free_daily_pool_caps_usage_then_requires_byok(
    tmp_path: Path, monkeypatch
) -> None:
    quote = "This lease automatically renews for twelve months unless notice is given 60 days prior."
    (tmp_path / "lease.pdf").write_bytes(_make_pdf_bytes([quote]))
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyServerFreePoolKey12345")

    def fake_extractor(_tagged_text: str, _model: str | None) -> ExtractionResult:
        return ExtractionResult(document_type="Lease", findings=[])

    app = create_app(
        samples_dir=tmp_path,
        extractor_fn=fake_extractor,
        byok_required=True,
        free_daily_quota=2,
        free_per_ip_per_day=1,
        rate_limit_per_min=0,
    )
    client = TestClient(app)

    # First scan succeeds using the bounded free pool (no user key needed)
    first = client.post("/api/scan-sample/lease.pdf")
    assert first.status_code == 200

    # Second scan from same IP hits per-IP free cap -> requires user's own BYOK key (401)
    second = client.post("/api/scan-sample/lease.pdf")
    assert second.status_code == 401

    # Supplying user's own BYOK key bypasses the free pool limit cleanly
    with_key = client.post(
        "/api/scan-sample/lease.pdf",
        headers={"X-Gemini-Api-Key": "AIzaSyUserOwnKey123456789012"},
    )
    assert with_key.status_code == 200
