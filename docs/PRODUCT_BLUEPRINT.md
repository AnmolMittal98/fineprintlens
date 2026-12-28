# FinePrintLens — Product, Monetization & Launch Blueprint

## 1. Defensibility vs. Generic ChatGPT PDF Uploads
1. **Deterministic Proof (`verifier.py`)**: Exact + cross-page + `rapidfuzz >= 90%` verification with automatic page self-correction and a visible `grounding_score`.
2. **Privacy-First Local Scrubbing (`pdf_parser.py`)**: Emails, phones, street addresses, SSNs, and Indian PANs are redacted locally in memory before hitting Gemini; uploaded PDFs are never written to disk.
3. **Regional Norm Calibration**: Distinguishing routine local boilerplate (`Common locally`) from genuinely predatory terms (`Unusual here`) by state/country turns summaries into actionable leverage.

## 2. Open-Core Monetization Path
- **Free & Open Source (GitHub, MIT)**: Full CLI + local Web UI, BYOK (`GEMINI_API_KEY`), local PII shield, regional norms, Draft Reply builder, `scripts/evaluate.py`.
- **Hosted Signing Pack (\$9 one-time for 5 scans)**: Zero setup for renters and job-seekers signing 1–3 contracts a year (no subscription friction), plus shareable read-only links and DOCX redlines.
- **Pro (\$19–\$29/mo)**: Freelancers & SMB founders — unlimited hosted scans, V1 vs. V2 contract diff, saved personal fallback clauses, multi-language spoken summaries.
- **Team / Legal-Ops (\$99–\$299/mo)**: Custom risk playbooks, SSO, Slack/Drive intake, formal zero-retention DPA.

## 3. Low-Cost Hosting (Ready via `Dockerfile`)
- Single multi-stage container (`node:22-slim` Vite build → `python:3.12-slim` FastAPI/Uvicorn on `$PORT`).
- Deploy to **Google Cloud Run** or **Fly.io** (scale-to-zero, 512 MB RAM, ~\$0–\$5/mo idle).
- Built-in **BYOK `X-Gemini-Api-Key`** header + per-IP rate limiting keeps public demo costs bounded during viral Substack/LinkedIn spikes.
