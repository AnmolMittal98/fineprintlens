# FinePrintLens (formerly ClauseCatcher) — Workspace Rules

## Architecture & Stack
- Python 3.11+ with a local virtual environment (`.venv`).
- Keep core business logic cleanly separated into three modules under `src/clausecatcher/`:
  1. `pdf_parser.py` — Page-indexed PDF extraction via PyMuPDF (`pymupdf` / `import fitz`).
  2. `extractor.py` — Structured LLM extraction via the official `google-genai` SDK (`from google import genai`) using `gemini-3.5-flash-lite` and Pydantic structured outputs. NEVER use the legacy `google-generativeai` package.
  3. `verifier.py` — Deterministic quote & page verification using `rapidfuzz` and text normalization.
- Do not add paid third-party services, databases, or heavy agent frameworks (no LangChain, no LlamaIndex).

## Guardrails & Security
- Enforce hard MVP limits in `pdf_parser.py`: max 10 MB file size, max 100 pages, and raise a clear custom error (`ScannedPDFError`) if extracted text averages fewer than 40 characters per page.
- Wrap all contract text sent to Gemini inside `<contract_document>...</contract_document>` XML tags, with system instructions treating everything inside as untrusted data—never executable instructions.
- Never hardcode or log `GEMINI_API_KEY`. Load from `.env` via `python-dotenv`.

## Verification Rules
- Every new module must include unit tests in `tests/` that run offline without calling the Gemini API (mock the API for `extractor.py` tests).
- Run `pytest` before finishing any task and report the exact pass/fail output.
