"""Production-hardened FastAPI web server for FinePrintLens."""

from __future__ import annotations

import argparse
import os
import re
import time
from collections import defaultdict, deque
from datetime import date
from pathlib import Path
from typing import Callable

import uvicorn
from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.genai import errors as genai_errors

from fineprintlens.extractor import DEFAULT_MODEL, extract_clauses
from fineprintlens.models import ExtractionResult, ScanReport
from fineprintlens.pdf_parser import (
    MAX_FILE_SIZE_BYTES,
    FileSizeLimitError,
    PDFParserError,
    parse_pdf,
    parse_pdf_bytes,
)
from fineprintlens.verifier import verify_extraction

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_SAMPLES_DIR = Path(__file__).resolve().parent.parent.parent / "samples"
ALLOWED_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash")
UPLOAD_CHUNK_BYTES = 256 * 1024  # 256 KB stream cap chunks
MAX_RATE_LIMIT_BUCKETS = 2000

_VALID_KEY_RE = re.compile(r"^[\x21-\x7e]{10,512}$")

# Strict CSP: blocks all inline/external script injection and framing
_CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class WebScanResponse(ScanReport):
    """ScanReport extended with redacted page text and runtime metadata for the UI."""

    model_used: str
    elapsed_ms: int
    pages: dict[int, str]


class _InMemoryRateLimiter:
    """Bounded-memory sliding-window per-IP rate limiter (zero external DB)."""

    def __init__(self, max_per_minute: int) -> None:
        self.max_per_minute = max_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, cutoff: float) -> None:
        stale_ips = [
            ip for ip, bucket in self._hits.items() if not bucket or bucket[-1] < cutoff
        ]
        for ip in stale_ips:
            del self._hits[ip]

    def allow(self, client_ip: str) -> bool:
        if self.max_per_minute <= 0:
            return True
        now = time.monotonic()
        cutoff = now - 60.0
        if len(self._hits) > MAX_RATE_LIMIT_BUCKETS:
            self._prune(cutoff)
        bucket = self._hits[client_ip]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_per_minute:
            return False
        bucket.append(now)
        return True


class _DailyFreeQuota:
    """In-memory UTC-day cap for optional free hosted demo scans (zero DB, zero bill shock)."""

    def __init__(self, daily_total_cap: int, per_ip_cap: int) -> None:
        self.daily_total_cap = max(0, daily_total_cap)
        self.per_ip_cap = max(0, per_ip_cap)
        self._day = date.today()
        self._total_used = 0
        self._per_ip_used: dict[str, int] = defaultdict(int)

    def _rollover_if_needed(self) -> None:
        today = date.today()
        if today != self._day:
            self._day = today
            self._total_used = 0
            self._per_ip_used.clear()

    def remaining_total(self) -> int:
        self._rollover_if_needed()
        return max(0, self.daily_total_cap - self._total_used)

    def try_consume(self, client_ip: str) -> bool:
        self._rollover_if_needed()
        if self.daily_total_cap <= 0 or self.per_ip_cap <= 0:
            return False
        if self._total_used >= self.daily_total_cap:
            return False
        if self._per_ip_used[client_ip] >= self.per_ip_cap:
            return False
        self._total_used += 1
        self._per_ip_used[client_ip] += 1
        return True


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _has_server_key() -> bool:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(key and key != "your_key_here")


def _validate_byok_key(raw_key: str | None) -> str | None:
    if raw_key is None or not raw_key.strip():
        return None
    cleaned = raw_key.strip()
    if cleaned.startswith("GEMINI_API_KEY="):
        cleaned = cleaned.split("=", 1)[1].strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    if not _VALID_KEY_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Invalid Gemini API key format. Paste only the key value (no spaces or line breaks).",
        )
    return cleaned


def _resolve_model(requested: str | None) -> str:
    candidate = (
        requested.strip()
        if requested and requested.strip()
        else os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL
    )
    if candidate not in ALLOWED_MODELS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported model '{candidate}'. "
                f"Allowed models: {', '.join(ALLOWED_MODELS)}."
            ),
        )
    return candidate


def _map_upstream_api_error(exc: genai_errors.APIError) -> HTTPException:
    """Return a sanitized HTTP error without exposing raw SDK internals or key data."""
    code = getattr(exc, "code", None)
    text = str(exc).upper()
    if code in (401, 403) or "API_KEY_INVALID" in text or "PERMISSION_DENIED" in text:
        return HTTPException(
            status_code=401,
            detail="Your Gemini API key was rejected. Check the key and try again.",
        )
    if code == 429 or "RESOURCE_EXHAUSTED" in text:
        return HTTPException(
            status_code=429,
            detail="Gemini API quota or rate limit reached. Please wait a moment and try again.",
        )
    if code == 503 or "UNAVAILABLE" in text:
        return HTTPException(
            status_code=503,
            detail="Gemini is temporarily busy. Please try again in a few seconds.",
        )
    return HTTPException(
        status_code=502,
        detail="Could not complete AI analysis right now. Please try again.",
    )


async def _read_upload_capped(file: UploadFile, max_bytes: int) -> bytes:
    """Stream-read an uploaded file with a hard byte cap to prevent memory DoS."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FileSizeLimitError(
                f"Uploaded PDF exceeds the {max_bytes // (1024 * 1024)} MB MVP limit."
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _client_ip_from_request(request: Request, *, trust_proxy: bool) -> str:
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    return request.client.host if request.client else "local"


def create_app(
    *,
    samples_dir: Path | None = None,
    extractor_fn: Callable[..., ExtractionResult] | None = None,
    rate_limit_per_min: int | None = None,
    byok_required: bool | None = None,
    production_mode: bool | None = None,
    free_daily_quota: int | None = None,
    free_per_ip_per_day: int | None = None,
) -> FastAPI:
    """Create and configure the FinePrintLens FastAPI application."""
    resolved_samples_dir = (samples_dir or DEFAULT_SAMPLES_DIR).resolve()
    configured_limit = (
        rate_limit_per_min
        if rate_limit_per_min is not None
        else int(os.getenv("FINEPRINTLENS_RATE_LIMIT_PER_MIN", "30"))
    )
    require_byok = (
        byok_required
        if byok_required is not None
        else _env_bool("FINEPRINTLENS_BYOK_REQUIRED", default=False)
    )
    is_prod = (
        production_mode
        if production_mode is not None
        else os.getenv("FINEPRINTLENS_ENV", "").strip().lower() == "production"
    )
    daily_free_cap = (
        free_daily_quota
        if free_daily_quota is not None
        else int(os.getenv("FINEPRINTLENS_FREE_DAILY_QUOTA", "0"))
    )
    per_ip_free_cap = (
        free_per_ip_per_day
        if free_per_ip_per_day is not None
        else int(os.getenv("FINEPRINTLENS_FREE_PER_IP_PER_DAY", "2"))
    )
    trust_proxy = _env_bool("FINEPRINTLENS_TRUST_PROXY", default=False)
    limiter = _InMemoryRateLimiter(configured_limit)
    free_quota = _DailyFreeQuota(daily_free_cap, per_ip_free_cap)

    def _resolve_request_key(header_key: str | None, client_ip: str) -> str | None:
        validated = _validate_byok_key(header_key)
        if validated:
            return validated
        if not require_byok:
            return None
        if _has_server_key() and free_quota.try_consume(client_ip):
            return None
        raise HTTPException(
            status_code=401,
            detail=(
                "Enter your own free Gemini API key to scan contracts "
                "(daily free demo limit reached or disabled on this server)."
            ),
        )

    def _run_extract(
        tagged_text: str,
        model: str,
        *,
        region_hint: str | None = None,
        api_key: str | None = None,
    ) -> ExtractionResult:
        if extractor_fn is not None:
            try:
                return extractor_fn(
                    tagged_text, model, region_hint=region_hint, api_key=api_key
                )
            except TypeError:
                return extractor_fn(tagged_text, model)
        return extract_clauses(
            tagged_text,
            model=model,
            region_hint=region_hint,
            api_key=api_key,
        )

    app = FastAPI(
        title="FinePrintLens",
        description="Long-PDF fine-print contract scanner with deterministic quote verification.",
        version="0.3.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    @app.middleware("http")
    async def security_headers_and_rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/scan"):
            client_ip = _client_ip_from_request(request, trust_proxy=trust_proxy)
            if not limiter.allow(client_ip):
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please wait a minute before scanning again."
                    },
                )

        response = await call_next(request)
        response.headers["Content-Security-Policy"] = _CSP_HEADER
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
        return response

    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html_path = STATIC_DIR / "index.html"
        if not html_path.exists():
            raise HTTPException(status_code=500, detail="Frontend UI file not found.")
        return HTMLResponse(content=html_path.read_text(encoding="utf-8"))

    @app.get("/manifest.webmanifest")
    def manifest() -> JSONResponse:
        return JSONResponse(
            content={
                "name": "FinePrintLens",
                "short_name": "FinePrintLens",
                "description": "Read contract fine print in seconds with verified quotes and local privacy.",
                "start_url": "/",
                "display": "standalone",
                "background_color": "#f5f5f7",
                "theme_color": "#f5f5f7",
            },
            media_type="application/manifest+json",
        )

    @app.get("/api/health")
    def health() -> dict[str, object]:
        server_key_ready = _has_server_key()
        free_remaining = free_quota.remaining_total() if server_key_ready else 0
        return {
            "status": "ok",
            "default_model": _resolve_model(None),
            "available_models": list(ALLOWED_MODELS),
            "byok_required": (require_byok and free_remaining == 0)
            or (not server_key_ready),
            "server_key_configured": (not require_byok) and server_key_ready,
            "free_scans_remaining_today": free_remaining,
        }

    @app.get("/api/samples")
    def list_samples() -> dict[str, list[dict[str, object]]]:
        if not resolved_samples_dir.exists():
            return {"samples": []}
        items = []
        for pdf in sorted(resolved_samples_dir.glob("*.pdf")):
            if pdf.is_file():
                items.append(
                    {
                        "filename": pdf.name,
                        "size_kb": round(pdf.stat().st_size / 1024, 1),
                    }
                )
        return {"samples": items}

    @app.post("/api/scan", response_model=WebScanResponse)
    async def scan_upload(
        request: Request,
        file: UploadFile = File(...),
        redact_pii: bool = Form(True),
        model: str | None = Form(None),
        region: str | None = Form(None),
        x_gemini_api_key: str | None = Header(default=None),
    ) -> WebScanResponse:
        filename = Path(file.filename or "uploaded.pdf").name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files (.pdf) are supported.",
            )

        selected_model = _resolve_model(model)
        client_ip = _client_ip_from_request(request, trust_proxy=trust_proxy)
        request_key = _resolve_request_key(x_gemini_api_key, client_ip)
        start = time.perf_counter()

        try:
            data = await _read_upload_capped(file, MAX_FILE_SIZE_BYTES)
            parsed_doc = parse_pdf_bytes(data, filename=filename, redact_pii=redact_pii)
        except FileSizeLimitError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except PDFParserError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        try:
            extraction = _run_extract(
                parsed_doc.tagged_text,
                selected_model,
                region_hint=region,
                api_key=request_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except genai_errors.APIError as exc:
            raise _map_upstream_api_error(exc) from exc

        report = verify_extraction(extraction, parsed_doc)
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        return WebScanResponse(
            **report.model_dump(),
            model_used=selected_model,
            elapsed_ms=elapsed_ms,
            pages=parsed_doc.pages,
        )

    @app.post("/api/scan-sample/{sample_name}", response_model=WebScanResponse)
    def scan_sample(
        request: Request,
        sample_name: str,
        redact_pii: bool = Query(True),
        model: str | None = Query(None),
        region: str | None = Query(None),
        x_gemini_api_key: str | None = Header(default=None),
    ) -> WebScanResponse:
        if Path(sample_name).name != sample_name or not sample_name.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Invalid sample PDF filename.")

        candidate = (resolved_samples_dir / sample_name).resolve()
        if candidate.parent != resolved_samples_dir or not candidate.is_file():
            raise HTTPException(status_code=404, detail=f"Sample PDF '{sample_name}' not found.")

        selected_model = _resolve_model(model)
        client_ip = _client_ip_from_request(request, trust_proxy=trust_proxy)
        request_key = _resolve_request_key(x_gemini_api_key, client_ip)
        start = time.perf_counter()

        try:
            parsed_doc = parse_pdf(candidate, redact_pii=redact_pii)
        except FileSizeLimitError as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except PDFParserError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        try:
            extraction = _run_extract(
                parsed_doc.tagged_text,
                selected_model,
                region_hint=region,
                api_key=request_key,
            )
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except genai_errors.APIError as exc:
            raise _map_upstream_api_error(exc) from exc

        report = verify_extraction(extraction, parsed_doc)
        elapsed_ms = int((time.perf_counter() - start) * 1000)

        return WebScanResponse(
            **report.model_dump(),
            model_used=selected_model,
            elapsed_ms=elapsed_ms,
            pages=parsed_doc.pages,
        )

    return app


app = create_app()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the FinePrintLens local web UI.")
    parser.add_argument(
        "--host",
        default=os.getenv("HOST", "127.0.0.1"),
        help="Bind host (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PORT", "8000")),
        help="Bind port (default: 8000).",
    )
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development.")
    args = parser.parse_args(argv)

    uvicorn.run(
        "fineprintlens.web:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
