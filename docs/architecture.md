# Architecture — ESG Sustainability Intelligence Platform

## 1. High-Level System Architecture

```mermaid
flowchart TB
    UI["React + TypeScript Dashboard UI<br/>(Workflows, Docs, Questionnaires, Conflicts, Observability)"]
    API["FastAPI Backend + WebSocket Event Hub<br/>(/api/* + /ws/events)"]
    REG["Dynamic 12-Agent Registry<br/>(I/O Schemas, Bound Tools, Status, Telemetry)"]
    LG["LangGraph StateGraph Orchestrator<br/>(Checkpoint Store + Failure Recovery)"]

    UI <-->|"REST + WebSocket"| API
    API --> REG
    API --> LG

    subgraph Agents["12 Autonomous ESG Agents"]
        A1["1. Orchestrator"] --> A2["2. Planner"]
        A2 --> A3["3. Research"]
        A3 --> A4["4. Web Search"]
        A4 --> A5["5. Web Scraping"]
        A5 --> A6["6. Document Extraction"]
        A6 --> A7["7. RAG (Hybrid)"]
        A7 --> A8["8. Verification & Conflict"]
        A8 --> A9["9. Calculation"]
        A9 --> A10["10. ESG Mapping"]
        A10 --> A11["11. Compliance"]
        A11 --> A12["12. Report Generation"]
    end

    LG --> Agents

    subgraph Engines["Core Deterministic & AI Engines"]
        EXT["Universal Extractor<br/>(PyMuPDF, RapidOCR, OpenPyXL Merged/Hidden/Formulas, DOCX)"]
        WEB["Web Client<br/>(robots.txt, Rate Limit, Pagination, JSON-LD)"]
        RAG["Hybrid RAG<br/>(BM25 + TF-IDF Cosine, Primary/Secondary, Jaccard Dedup)"]
        CONF["Conflict Detector<br/>(Period, Boundary, Unit, Actual vs Estimated)"]
        CALC["Deterministic Calculator<br/>(Unit Converter + Versioned Factors v2025.1)"]
        COMP["Compliance Engine<br/>(BRSR, GRI, IFRS S1/S2, ESRS, GHG Protocol)"]
        MAP["Semantic Mapper<br/>(Column-Independent 300-1000+ Questions)"]
    end

    A4 & A5 --> WEB
    A6 --> EXT
    A7 --> RAG
    A8 --> CONF
    A9 --> CALC
    A10 --> MAP
    A11 --> COMP

    DB[("SQLite / PostgreSQL<br/>(Workflows, Checkpoints, Metrics, Answers, Conflicts, Approvals, Audit Logs)")]
    Agents --> DB
    API --> DB
```

## 2. Audit Lineage & Conflict Resolution Flow

```mermaid
flowchart LR
    Q["Questionnaire Prompt"] --> M["ESG Mapping Agent<br/>(Semantic Similarity)"]
    M --> C["Calculation Record<br/>(Formula + Emission Factor v2025.1)"]
    M --> E["Evidence Chunk<br/>(Primary vs Secondary + Dedup)"]
    E --> S["Source File / URL<br/>(Page, Cell, Hidden Sheet, OCR)"]
    M --> CF["Conflict Record<br/>(Period / Boundary / Unit / Est)"]
    CF --> H["Human Reviewer Approval<br/>(ApprovalHistory + AuditLog)"]
```

## 3. Checkpoint & Recovery Sequence

1. Each agent execution persists `Workflow.last_completed_agent` and `Workflow.checkpoint_state` in the database upon completion.
2. On failure (real exception or injected transient fault), `AgentExecution.status` is marked `FAILED`, `AgentRegistryEntry.total_failures` increments, and `Workflow.status` transitions to `FAILED` while preserving all upstream artifacts.
3. Invoking `POST /api/workflows/{id}/resume` rehydrates `ESGWorkflowState` from `checkpoint_state`, skips all previously completed agents, re-runs starting from the exact failed agent (`attempt = 2`, `retries = 1`), and completes the remaining DAG through `report_generation`.
