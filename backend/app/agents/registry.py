from typing import Any, Dict, List
from sqlalchemy.orm import Session
from app.db.models import AgentRegistryEntry
from app.schemas.contracts import (
    AgentStepInput,
    CalculationOutput,
    ComplianceOutput,
    DocumentExtractionOutput,
    ESGMappingOutput,
    OrchestratorOutput,
    PlannerOutput,
    RAGOutput,
    ReportGenerationOutput,
    ResearchOutput,
    VerificationOutput,
    WebScrapingOutput,
    WebSearchOutput,
)


AGENT_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "orchestrator",
        "display_name": "Orchestrator Agent",
        "stage_order": 1,
        "description": "Coordinates the 12-agent ESG DAG, manages state checkpoints, failure recovery, and audit lineage.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": OrchestratorOutput.model_json_schema(),
        "tools": ["workflow_state_manager", "checkpoint_store", "audit_logger", "event_broadcaster"],
    },
    {
        "name": "planner",
        "display_name": "Planner Agent",
        "stage_order": 2,
        "description": "Decomposes ESG objectives into target frameworks, required metrics, and execution sub-tasks.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": PlannerOutput.model_json_schema(),
        "tools": ["llm_gateway", "framework_registry_lookup"],
    },
    {
        "name": "research",
        "display_name": "Research Agent",
        "stage_order": 3,
        "description": "Audits uploaded corporate files against required disclosures, identifies gaps, and plans web discovery.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": ResearchOutput.model_json_schema(),
        "tools": ["document_inventory_scan", "gap_analyzer", "query_formulator"],
    },
    {
        "name": "web_search",
        "display_name": "Web Search Agent",
        "stage_order": 4,
        "description": "Searches public sustainability disclosures and regulatory registries while enforcing rate limits.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": WebSearchOutput.model_json_schema(),
        "tools": ["duckduckgo_search", "domain_rate_limiter"],
    },
    {
        "name": "web_scraping",
        "display_name": "Web Scraping Agent",
        "stage_order": 5,
        "description": "Scrapes sustainability pages (HTML, pagination, JSON-LD) respecting robots.txt and retrieval timestamps.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": WebScrapingOutput.model_json_schema(),
        "tools": ["robots_txt_checker", "httpx_scraper", "jsonld_parser", "pagination_crawler"],
    },
    {
        "name": "document_extraction",
        "display_name": "Document Extraction Agent",
        "stage_order": 6,
        "description": "Universal extractor for digital/scanned PDFs (OCR), multi-sheet Excel (merged/hidden/formulas), DOCX, CSV, images.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": DocumentExtractionOutput.model_json_schema(),
        "tools": ["pymupdf_reader", "rapidocr_engine", "openpyxl_hidden_formula_reader", "python_docx_reader"],
    },
    {
        "name": "rag",
        "display_name": "RAG Agent",
        "stage_order": 7,
        "description": "Hybrid BM25 + semantic TF-IDF retrieval with period/company/facility filters, primary/secondary split, and dedup.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": RAGOutput.model_json_schema(),
        "tools": ["bm25_retriever", "tfidf_semantic_index", "jaccard_deduplicator"],
    },
    {
        "name": "verification",
        "display_name": "Verification & Conflict Agent",
        "stage_order": 8,
        "description": "Detects period, boundary, unit, actual-vs-estimated, and value discrepancies; escalates conflicts without guessing.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": VerificationOutput.model_json_schema(),
        "tools": ["conflict_detector", "unit_normalizer", "provenance_verifier"],
    },
    {
        "name": "calculation",
        "display_name": "Calculation Agent",
        "stage_order": 9,
        "description": "Deterministic Scope 1, Scope 2 (location & market), Scope 3, and intensity KPI engine using versioned emission factors.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": CalculationOutput.model_json_schema(),
        "tools": ["unit_converter", "emission_factor_registry_v2025_1", "deterministic_ghg_calculator"],
    },
    {
        "name": "esg_mapping",
        "display_name": "ESG Mapping Agent",
        "stage_order": 10,
        "description": "Semantically auto-fills 300-1,000+ item questionnaires without fixed columns, linking evidence and calculations.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": ESGMappingOutput.model_json_schema(),
        "tools": ["column_inferencer", "semantic_question_mapper", "citation_linker"],
    },
    {
        "name": "compliance",
        "display_name": "Compliance Agent",
        "stage_order": 11,
        "description": "Evaluates BRSR, GRI, IFRS S1/S2, ESRS, and GHG Protocol; separates missing disclosures from non-compliance findings.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": ComplianceOutput.model_json_schema(),
        "tools": ["applicability_checker", "materiality_evaluator", "framework_rule_engine"],
    },
    {
        "name": "report_generation",
        "display_name": "Report Generation Agent",
        "stage_order": 12,
        "description": "Compiles audit-ready ESG disclosure report with Scope 1/2/3 tables, conflicts, compliance posture, and full lineage.",
        "input_schema": AgentStepInput.model_json_schema(),
        "output_schema": ReportGenerationOutput.model_json_schema(),
        "tools": ["llm_gateway", "markdown_report_compiler", "lineage_packager"],
    },
]

AGENT_ORDER: List[str] = [a["name"] for a in AGENT_DEFINITIONS]


def sync_agent_registry(db: Session) -> None:
    for spec in AGENT_DEFINITIONS:
        existing = db.get(AgentRegistryEntry, spec["name"])
        if existing is None:
            db.add(
                AgentRegistryEntry(
                    name=spec["name"],
                    display_name=spec["display_name"],
                    stage_order=spec["stage_order"],
                    description=spec["description"],
                    input_schema=spec["input_schema"],
                    output_schema=spec["output_schema"],
                    tools=spec["tools"],
                    status="IDLE",
                )
            )
        else:
            existing.display_name = spec["display_name"]
            existing.stage_order = spec["stage_order"]
            existing.description = spec["description"]
            existing.input_schema = spec["input_schema"]
            existing.output_schema = spec["output_schema"]
            existing.tools = spec["tools"]
            if existing.status == "RUNNING":
                existing.status = "IDLE"
    db.commit()
