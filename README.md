# ESG Sustainability Intelligence Platform

Autonomous **12-Agent AI System** for Enterprise ESG Sustainability Reporting & Intelligence across **BRSR, GRI, IFRS S1/S2, ESRS, and GHG Protocol**.

Built from scratch with **Python 3.13, FastAPI, LangGraph, SQLAlchemy, RapidOCR, PyMuPDF, OpenPyXL, Scikit-Learn/BM25, and React + TypeScript + Tailwind CSS** — with zero hardcoded answers, deterministic GHG calculation guardrails, primary/secondary evidence lineage, conflict escalation, and checkpoint-based failure recovery.

---

## 1. Architecture & 12-Agent Pipeline

See [docs/architecture.md](docs/architecture.md) for Mermaid architecture and lineage diagrams, and [docs/schema.sql](docs/schema.sql) for the full relational database schema.

### The 12 Autonomous Agents
1. **Orchestrator (`orchestrator`)** — Coordinates the LangGraph DAG, persists state checkpoints after each agent, handles retries/resume after failure, and records audit logs.
2. **Planner (`planner`)** — Decomposes the ESG objective into target frameworks, required metrics, and web discovery queries.
3. **Research (`research`)** — Audits uploaded corporate documents against required disclosures and identifies evidence gaps.
4. **Web Search (`web_search`)** — Queries public sustainability disclosures and regulatory registries under domain rate limits.
5. **Web Scraping (`web_scraping`)** — Scrapes sustainability pages (HTML, pagination, JSON-LD / `__NEXT_DATA__`) while enforcing `robots.txt` via `urllib.robotparser` and logging retrieval timestamps.
6. **Document Extraction (`document_extraction`)** — Universal extractor supporting:
   - Digital PDFs (`PyMuPDF`)
   - Scanned/image-only PDFs & images (`RapidOCR` + ONNX Runtime)
   - Multi-sheet Excel workbooks (`OpenPyXL` with merged cell propagation, **hidden sheet inspection**, and formula lineage)
   - Word `.docx` paragraphs & tables (`python-docx`), CSV, and JSON
7. **RAG (`rag`)** — Hybrid retrieval combining **BM25** lexical scoring + **TF-IDF** semantic cosine similarity, metadata filtering (`period`, `company`, `facility`), primary vs secondary tier separation, and content-hash + Jaccard duplicate evidence suppression.
8. **Verification & Conflict (`verification`)** — Detects `period_mismatch`, `boundary_mismatch`, `unit_mismatch`, `actual_vs_estimated`, and `value_discrepancy` (>2%); escalates conflicts without silently picking one value.
9. **Calculation (`calculation`)** — Deterministic Scope 1, Scope 2 (Location-Based & Market-Based), Scope 3, and intensity KPI calculator using unit conversions and versioned emission factors (`v2025.1`, DEFRA 2024, EPA Hub 2024, CEA India Grid v20.0, IPCC AR5/AR6). **Zero LLM math.**
10. **ESG Mapping (`esg_mapping`)** — Column-independent semantic mapper that auto-fills 300–1,000+ question surveys without fixed column names or exact wording, linking primary/secondary evidence and calculation IDs.
11. **Compliance (`compliance`)** — Configurable framework engine (`BRSR`, `GRI`, `IFRS_S1_S2`, `ESRS`, `GHG_PROTOCOL`) with applicability & materiality checks that explicitly separates `MISSING_DISCLOSURE` from `NON_COMPLIANCE_FINDING` and `CONFLICT_ESCALATED`.
12. **Report Generation (`report_generation`)** — Compiles an audit-ready ESG disclosure report (Markdown + JSON) with complete citation and approval lineage.

---

## 2. Tech Stack

- **Backend & Multi-Agent Orchestration**: Python 3.13, FastAPI, LangGraph, Pydantic v2, SQLAlchemy (SQLite / PostgreSQL)
- **Document & OCR Engines**: PyMuPDF (`pymupdf`), `pdfplumber`, `rapidocr` + `onnxruntime`, `openpyxl`, `python-docx`, `Pillow`
- **Hybrid RAG & Semantic Mapping**: `rank-bm25`, `scikit-learn` (TF-IDF word + char n-gram cosine similarity), `numpy`
- **Web Discovery**: `httpx`, `beautifulsoup4`, `lxml`, `urllib.robotparser`
- **LLM Gateway (Optional)**: OpenAI, Google Gemini, Anthropic Claude, Ollama, with deterministic `local-hybrid-nlp` fallback when no external API key is configured
- **Frontend Dashboard**: React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, WebSocket live updates
- **Deployment**: Multi-stage `Dockerfile`, `docker-compose.yml`, `render.yaml`

---

## 3. Step-by-Step Local Setup

### Prerequisites
- Python 3.11+ (tested on Python 3.13.1)
- Node.js 18+ and npm (tested on Node 24.12.0)

### 1) Clone & Configure Environment
```bash
git clone <your-public-repo-url>
cd project_intern
cp .env.example .env
```

### 2) Backend Setup
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r backend/requirements.txt
```

### 3) Generate Multi-Format Sample ESG Dataset
```bash
python scripts/generate_sample_dataset.py
```
This creates realistic primary disclosures and questionnaires in `data/sample_esg_docs/`:
- `meridian_sustainability_report_fy2025.pdf` (Digital multi-page sustainability PDF)
- `utility_diesel_invoice_scan.pdf` (Image-only scanned PDF requiring RapidOCR)
- `energy_emissions_fy2025.xlsx` (Multi-sheet workbook with merged cells, `=SUM(...)` formulas, and a **hidden sheet** `Hidden_Audit_Adjustments` containing deliberate period/boundary/estimated conflicts)
- `hr_safety_governance_policy.docx` (Word policy & KPI table)
- `esg_questionnaire_50q.csv` & `esg_questionnaire_350q.xlsx` (Non-standard column headers for column-independent semantic mapping & stress testing)

### 4) Build Frontend & Start the Platform
```bash
cd frontend
npm install
npm run build
cd ..

# Start FastAPI (serves API at /api/* and built UI at /)
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```
For frontend hot-reload during development, run `npm run dev` inside `frontend/` (proxies `/api` and `/ws` to `127.0.0.1:8000`).

### 5) Run with Docker
```bash
docker compose up --build
```
The full platform (API + UI) will be live at `http://localhost:8000`.

---

## 4. Environment Variables

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | Runtime environment (`development` / `production`) |
| `APP_HOST` | `0.0.0.0` | FastAPI bind host |
| `APP_PORT` | `8000` | FastAPI bind port |
| `DATABASE_URL` | `sqlite:///./data/esg_platform.db` | SQLAlchemy DB URL (SQLite or PostgreSQL) |
| `LLM_PROVIDER` | `auto` | `auto`, `openai`, `gemini`, `anthropic`, `ollama`, or `local` |
| `OPENAI_API_KEY` | _(empty)_ | Optional OpenAI API key |
| `GEMINI_API_KEY` | _(empty)_ | Optional Google Gemini API key |
| `ANTHROPIC_API_KEY` | _(empty)_ | Optional Anthropic Claude API key |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Optional local Ollama endpoint |
| `WEB_RATE_LIMIT_RPS` | `1.0` | Max requests/sec per domain for web scraping |
| `EMISSION_FACTOR_VERSION` | `2025.1` | Versioned GHG emission factor registry |

---

## 5. Tests, Ground-Truth Benchmark & Stress-Test Results

### Run Automated Test Suite
```bash
pytest -v tests/test_esg_platform.py
```
Covers deterministic unit conversions & Scope 1/2/3 math, PDF/OCR/Excel(hidden+formula)/DOCX extraction, Hybrid RAG deduplication, compliance differentiation (`MISSING_DISCLOSURE` vs `NON_COMPLIANCE_FINDING`), column-independent questionnaire parsing, conflict resolution, answer lineage, and **checkpoint recovery after agent failure**.

### Run Ground-Truth Benchmark & 350-Question Stress Test
```bash
python scripts/run_benchmark.py
```

#### Measured Benchmark Scores (`data/ground_truth/latest_benchmark_results.json`)
| Metric | Score | Details |
|---|---:|---|
| **Extraction Accuracy** | **100.0%** | `16/16` ground-truth metrics extracted & normalized accurately across PDF, OCR PDF, Excel & DOCX |
| **Auto-Fill Accuracy (50Q)** | **86.0%** | `43/50` questions accurately answered/escalated/flagged across non-standard columns |
| **Evidence Coverage** | **100.0%** | Every answered and escalated item linked to traceable primary/secondary/calculated citations |
| **Validation Pass Rate** | **100.0%** | `7/7` validation checks passed (exact conflict detection on `diesel_liters` & `water_withdrawal_m3`, Scope 1/2-loc/2-mkt/3 calculations, compliance status separation) |
| **350-Question Stress Test** | **4,079 ms** | `350` questions processed end-to-end (`270` answered, `18` conflict-escalated, `62` missing-disclosure) |

---

## 6. Cloud Deployment (Docker / Render / Railway / Cloud Run)

This repository includes a multi-stage `Dockerfile` and `render.yaml`:
1. Push this repository to a public GitHub repo.
2. On **Render**, choose **New Web Service -> Connect GitHub Repo** (auto-detects `render.yaml` & `Dockerfile`), or deploy the `Dockerfile` directly to **Google Cloud Run / Railway / Azure Container Apps / AWS App Runner** exposing port `8000`.
3. Healthcheck endpoint: `GET /api/health`.
