# 🌱 ESG Sustainability Intelligence Platform

An AI-powered ESG (Environmental, Social, and Governance) Sustainability Intelligence Platform that automates ESG document analysis, data extraction, questionnaire mapping, evidence verification, emissions calculations, compliance assessment, and report generation.

Built using a **12-agent LangGraph architecture**, the platform combines multiple LLM providers, Retrieval-Augmented Generation (RAG), intelligent document processing, and automated validation to support reliable, evidence-based ESG reporting.

---

## 🚀 Project Overview

Organizations handle large volumes of ESG reports, sustainability documents, spreadsheets, invoices, and compliance questionnaires. Manually extracting, validating, and mapping this information is time-consuming and prone to inconsistencies.

This platform addresses these challenges through an intelligent multi-agent workflow that processes ESG documents and generates structured, traceable insights.

### Key Objectives

- Automate ESG data extraction from multiple document formats.
- Automatically map extracted information to ESG questionnaires.
- Retrieve supporting evidence for ESG claims.
- Calculate sustainability and emission metrics.
- Detect conflicting or inconsistent information.
- Map ESG data to relevant compliance frameworks.
- Generate structured ESG reports with supporting evidence.

---

## ✨ Key Features

### 1. Multi-Agent AI Architecture
- 12 specialized AI agents working through a LangGraph workflow.
- Dynamic agent registry and task orchestration.
- Structured communication using Pydantic schemas.
- Agent execution monitoring and workflow tracking.
- Checkpoint-based recovery and workflow resumption.

### 2. Intelligent Document Extraction
- PDF text and document processing using PyMuPDF.
- OCR-based extraction using RapidOCR and ONNX Runtime.
- Excel processing using OpenPyXL.
- Support for CSV, PDF, DOCX, XLSX, and scanned documents.
- Handling of merged cells and hidden spreadsheet sheets.

### 3. ESG Questionnaire Automation
- Extract ESG information from uploaded documents.
- Map extracted data to questionnaire fields.
- Generate structured responses.
- Link answers to supporting evidence.

### 4. Evidence-Based RAG
- Retrieval-Augmented Generation for document-based responses.
- Context-aware evidence retrieval.
- Source-supported ESG answers.
- Verification of extracted information.

### 5. Emissions Calculation Engine
- Automated sustainability metric calculations.
- Emission factor-based calculations.
- Support for structured environmental data.
- Calculation and validation workflows.

### 6. Conflict Detection and Validation
- Identify conflicting values across documents.
- Compare evidence from multiple sources.
- Validate extracted ESG information.
- Support evidence-based conflict resolution.

### 7. Compliance Mapping
- Map ESG information to relevant sustainability frameworks.
- Identify missing or incomplete information.
- Support compliance assessment and reporting.

### 8. Automated Report Generation
- Generate structured ESG reports.
- Present extracted data, calculations, and evidence.
- Track agent execution and processing status.

---

## 🧠 12-Agent Architecture

The platform uses a specialized multi-agent workflow:

| Agent | Responsibility |
|---|---|
| Orchestrator Agent | Coordinates the complete workflow |
| Planner Agent | Breaks down tasks and creates execution plans |
| Research Agent | Performs ESG-related research |
| Web Search Agent | Retrieves relevant online information |
| Web Scraping Agent | Collects information from web sources |
| Document Extraction Agent | Extracts information from uploaded files |
| RAG Agent | Retrieves relevant document evidence |
| Verification Agent | Verifies extracted information |
| Calculation Agent | Performs ESG and emissions calculations |
| ESG Mapping Agent | Maps data to ESG categories and frameworks |
| Compliance Agent | Performs compliance-related assessment |
| Report Generation Agent | Produces structured ESG reports |

---

## 🛠️ Technology Stack

### Backend
- Python
- FastAPI
- LangGraph
- LangChain
- Pydantic

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS

### LLM Integration
- OpenAI
- Google Gemini
- Anthropic Claude
- Ollama
- Local hybrid NLP fallback

### Document Processing
- PyMuPDF
- RapidOCR
- ONNX Runtime
- OpenPyXL

### Other Tools
- Retrieval-Augmented Generation (RAG)
- SQL
- Docker
- Git and GitHub

---

## 🏗️ Project Structure

```text
esg-sustainability-intelligence-platform/
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── graph.py
│   │   │   ├── registry.py
│   │   │   └── state.py
│   │   │
│   │   ├── api/
│   │   │   └── routes.py
│   │   │
│   │   ├── data/
│   │   ├── db/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── config.py
│   │   └── main.py
│   │
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── App.tsx
│   │   ├── api.ts
│   │   ├── index.css
│   │   └── main.tsx
│   │
│   ├── package.json
│   └── vite.config.ts
│
├── data/
│   ├── ground_truth/
│   ├── sample_esg_docs/
│   └── upload_ready_samples/
│
├── docs/
│   ├── architecture.md
│   └── schema.sql
│
├── scripts/
├── tests/
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── README.md
└── render.yaml
```

---

## ⚙️ Installation and Setup

### Prerequisites

Make sure the following are installed:

- Python 3.11 or compatible version required by the project dependencies.
- Node.js and npm.
- Git.
- A supported LLM provider or local Ollama setup, depending on your configuration.

### 1. Clone the Repository

```bash
git clone https://github.com/Rakesh0736/esg-sustainability-intelligence-platform.git

cd esg-sustainability-intelligence-platform
```

### 2. Backend Setup

Create and activate a virtual environment:

**Windows PowerShell:**

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r backend/requirements.txt
```

Configure environment variables using the provided example file:

```powershell
Copy-Item .env.example .env
```

Add the required provider credentials and application configuration to `.env`. Never commit this file to GitHub.

Start the backend:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Backend API documentation:

http://localhost:8000/docs

### 3. Frontend Setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Open the local URL displayed by Vite in your browser.

---

## 📊 Evaluation and Performance

The platform includes benchmark data and evaluation-related scripts under the `data/ground_truth/` and `scripts/` directories.

Key evaluation metrics include:

| Metric | Description |
|---|---|
| Extraction Accuracy | Correctness of extracted ESG information |
| Questionnaire Auto-fill Accuracy | Accuracy of automatically populated questionnaire responses |
| Evidence Coverage | Percentage of responses supported by evidence |
| Validation Pass Rate | Percentage of records passing validation checks |

Actual performance should be reported using benchmark results from the evaluation dataset.

---

## 🔄 Workflow

1. Upload ESG documents and questionnaires.
2. The Planner Agent identifies the processing requirements.
3. The Document Extraction Agent extracts text and structured data.
4. The RAG Agent retrieves relevant evidence.
5. The Verification Agent checks extracted information.
6. The Calculation Agent processes environmental metrics.
7. The ESG Mapping Agent maps information to relevant categories and frameworks.
8. The Compliance Agent evaluates the available information.
9. The Conflict Detection workflow identifies inconsistent values.
10. The Report Generation Agent produces the final structured output.

The Orchestrator Agent coordinates the workflow and manages agent execution.

---

## 🔐 Security and Configuration

- Store API keys and credentials in environment variables.
- Do not upload `.env` files or confidential ESG documents to public repositories.
- Use `.env.example` for configuration templates.
- Review uploaded documents before sharing benchmark or sample datasets publicly.

---

## 🔮 Future Enhancements

- Advanced ESG framework integration.
- Improved extraction and questionnaire mapping accuracy.
- More comprehensive evidence traceability.
- Enhanced ESG benchmarking and analytics dashboards.
- Advanced compliance gap analysis.
- Scalable deployment and multi-user support.

---

## 👨‍💻 Author

**Rakesh A.**

B.Tech – Artificial Intelligence and Data Science  
St. Joseph's College of Engineering, Chennai

**GitHub:** https://github.com/Rakesh0736

---

## ⭐ Acknowledgement

This project demonstrates the application of multi-agent AI systems, LLM integration, document intelligence, and evidence-based automation to improve ESG sustainability reporting and analysis.