# FinePrintLens

**Read any long contract PDF before you sign — with verified verbatim quotes, plain-English 1-liners, regional norm checks, local privacy scrubbing, and 1-click polite reply drafts.**

### Try It Live (Free — Desktop & Mobile)
**[https://fineprintlens.onrender.com](https://fineprintlens.onrender.com)**
*(Tap **Try instant preview** with no API key needed, or paste your own free Google AI Studio key to scan any PDF. Hosted on Render's free tier—first load may take ~25 seconds to wake up.)*

> **Built by [Anmol Mittal](https://github.com/AnmolMittal98)** · Licensed under **GNU AGPL-3.0 with Mandatory Attribution** (see [Credit & License](#credit--license-required) below).

---

## Why FinePrintLens?

Most people sign 20- to 60-page apartment leases, job offers, gym memberships, or insurance policies without reading every page. Generic AI chatbots hallucinate quotes, absorb your personal info into third-party chats, and panic over normal local clauses.

**FinePrintLens** fixes all three:
1. **Quote-First Verification (Zero Made-Up Claims)**: Every warning shows the exact line from your PDF first—deterministically verified in Python against the real document text—with a clickable `View Page N` highlight.
2. **Everyday Plain English + Audio Read-Aloud**: Directly under each quote sits a single, jargon-free everyday English sentence plus a 1-tap **Listen** speaker button (works locally in your browser on desktop and mobile).
3. **Regional Norm Check (No Unnecessary Panic)**: Compares clauses against common practices in your state or country (e.g., Illinois vs. California, Delhi NCR vs. Kerala, UK, EU, Thailand) so you know what is `Common locally` versus `Negotiable` or `Unusual here`.
4. **Private by Design**: Emails, phone numbers, street addresses, US SSNs, and Indian PANs are scrubbed locally in memory *before* any text reaches Gemini. Uploaded PDFs are never saved to disk.
5. **1-Click "Draft reply"**: Check the numbered items (`1`, `2`, `3`) you want to question and generate a ready-to-send `Friendly` or `Firm` email in one click.

---

## How to Use FinePrintLens (No Coding or Git Needed!)

### Step 0: Get Your Own Free Gemini API Key (Takes 30 Seconds)
FinePrintLens uses Google's **free** Gemini API tier—you do **not** need a credit card:
1. Open **[Google AI Studio API Keys](https://aistudio.google.com/apikey)** and sign in with your Google account.
2. Click **Create API key** and copy the key (`AIza...`).
3. Keep it handy—you'll paste it once into FinePrintLens (it stays only in your browser, never saved on any server).

---

### Option 1: Host Your Own Free Online Version (Works on Phone & Laptop — \$0, No Credit Card)

You can deploy your own private or shareable HTTPS copy in ~2 minutes for **\$0/month**:

#### A. 2-Click Free Deploy on Render.com
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/AnmolMittal98/fineprintlens)

1. Click **Deploy to Render** above (or go to [render.com](https://render.com) → **New +** → **Blueprint** and paste this GitHub repo URL).
2. Render automatically reads [render.yaml](render.yaml) and [Dockerfile](Dockerfile) (`Plan: Free`, `FINEPRINTLENS_BYOK_REQUIRED=true`, `FINEPRINTLENS_ENV=production`).
3. Click **Apply** and wait ~2 minutes. Open your new `https://....onrender.com` link on your phone or laptop!
4. Tap **Try instant preview (no key needed)** to explore immediately, or paste your free Gemini key to scan any PDF. *(On phones, you can tap **Share → Add to Home Screen** to use it like an app!)*

#### B. Free Deploy on Hugging Face Spaces (Docker)
1. Go to [huggingface.co/new-space](https://huggingface.co/new-space) → choose **Docker (Blank)** → **Free CPU (2 vCPU, 16 GB RAM)**.
2. Push or mirror this repository to the Space and set `PORT=7860` in Space Variables.

---

### Option 2: Run on Your Own Computer (No Git Knowledge Needed!)

If you just want to run FinePrintLens privately on your Mac or Windows laptop without learning Git:

1. **Download the project**: Scroll to the top of this page, click the green **`<> Code`** button, and click **`Download ZIP`**.
2. **Unzip the folder**: Double-click the downloaded ZIP file (for example, in your `Downloads` folder).
3. **Install Python (if you don't have it)**: Download **Python 3.11 or newer** from [python.org/downloads](https://www.python.org/downloads/) (on Windows, check **"Add Python to PATH"** during install).
4. **Open Terminal (Mac) or Command Prompt (Windows)** inside the unzipped folder and paste these 3 lines one by one:

   **On macOS:**
   ```zsh
   python3 -m venv .venv
   .venv/bin/pip install -e .
   .venv/bin/python -m fineprintlens.web
   ```

   **On Windows (PowerShell):**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -e .
   .venv\Scripts\python -m fineprintlens.web
   ```

5. **Open in your browser**: Go to **[http://127.0.0.1:8000](http://127.0.0.1:8000)**, paste your free Gemini key in the top box (or save `GEMINI_API_KEY=your_key` in a `.env` file inside the folder), and drop in any PDF!

---

## For Developers (CLI, Docker, Tests & Benchmarks)

### Architecture
```mermaid
flowchart LR
    PDF["Contract PDF\n(≤10 MB · ≤100 pages · %PDF-)"] --> Parser["pdf_parser.py\nPyMuPDF + Local PII Shield"]
    Parser -->|"Redacted [PAGE N] text"| Extractor["extractor.py\ngoogle-genai · gemini-3.5-flash-lite\n<contract_document> XML + Pydantic"]
    Parser -->|"1-indexed pages dict"| Verifier["verifier.py\nNormalize + Exact/Cross-Page + rapidfuzz"]
    Extractor -->|"Structured ExtractionResult\n(Plain 1-Liner + Regional Norm)"| Verifier
    Verifier -->|"ScanReport\n(Grounding Score + Verified Findings)"| Outputs["CLI · FastAPI Web UI · JSON/MD"]
```

### Benchmark Results (`scripts/evaluate.py`)
Tested across 4 synthetic trap/adversarial contracts and a real 46-page travel insurance policy:

| Contract | Pages | Verified Clauses | Grounding Score | Topic Recall | Latency | Status |
|---|---:|---:|---:|---:|---:|---|
| `sample_apartment_lease.pdf` | 5 | 3 | 100.0% | 100.0% | 5.6s | PASS |
| `sample_startup_offer_piia.pdf` | 5 | 2 | 100.0% | 100.0% | 5.4s | PASS |
| `sample_gym_saas_agreement.pdf` | 5 | 3 | 100.0% | 100.0% | 4.2s | PASS |
| `sample_prompt_injection.pdf` *(adversarial)* | 4 | 3 | 100.0% | 100.0% | 4.2s | PASS |
| `PW_EN_THIB_Universal.pdf` *(46p real policy)* | 46 | 5 | 100.0% | 100.0% | 5.0s | PASS |

**Summary:** `5/5 passed` · `Avg Grounding: 100.0%` · `Avg Topic Recall: 100.0%` · **31/31 offline `pytest` unit tests passing**.

### Developer Quickstart
```zsh
git clone https://github.com/AnmolMittal98/fineprintlens.git
cd fineprintlens
python3.11 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env

# Run offline tests (31 tests, zero API calls)
.venv/bin/pytest -v

# Run CLI scan with optional region context
.venv/bin/python -m fineprintlens.cli samples/sample_apartment_lease.pdf --region "Illinois, USA"

# Run local Web UI (uses .env locally, or set FINEPRINTLENS_BYOK_REQUIRED=true for hosted BYOK mode)
.venv/bin/python -m fineprintlens.web

# Rebuild frontend after editing frontend/src/
cd frontend && npm install && npm run build
```

### Docker (Production Hardened, Non-Root, BYOK-Required by Default)
```zsh
docker build -t fineprintlens .
docker run -p 8000:8000 fineprintlens
```
Optional launch free-pool env vars (see [.env.example](.env.example)): set `FINEPRINTLENS_FREE_DAILY_QUOTA=25` and `FINEPRINTLENS_FREE_PER_IP_PER_DAY=2` alongside `GEMINI_API_KEY` if you want to give visitors a hard-capped pool of free daily scans before seamlessly prompting for BYOK.

---

## Disclaimer

FinePrintLens is a plain-English contract reading helper, **not legal advice**. Always review high-stakes legal agreements with a qualified local attorney.

---

## Credit & License (Required)

**FinePrintLens** is created by **Anmol Mittal** ([https://github.com/AnmolMittal98](https://github.com/AnmolMittal98)) and licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** with **Mandatory Attribution (Section 7(b))**.

**You are welcome to use, share, fork, or host FinePrintLens—provided you follow these conditions:**
- **Mandatory Credit**: Any personal use shared publicly, redistribution, derivative work, or hosted website/app MUST clearly credit **Anmol Mittal** and link back to **[https://github.com/AnmolMittal98](https://github.com/AnmolMittal98)** and this repository, and retain the [LICENSE](LICENSE) and [NOTICE](NOTICE) files (including the attribution footer in the UI).
- **Network Copyleft (AGPL-3.0)**: If you modify FinePrintLens and host it for other users over a network, you must also make your modified source code available under AGPL-3.0.
