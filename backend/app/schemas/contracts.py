from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class WorkflowCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    objective: str = Field(..., min_length=5)
    company: str = "Meridian GreenTech Ltd."
    period: str = "2025"
    frameworks: List[str] = Field(default_factory=lambda: ["BRSR", "GRI", "IFRS_S1_S2", "GHG_PROTOCOL"])
    questionnaire_id: Optional[str] = None
    document_ids: List[str] = Field(default_factory=list)
    web_urls: List[str] = Field(default_factory=list)
    web_queries: List[str] = Field(default_factory=list)
    applicability_profile: Dict[str, Any] = Field(
        default_factory=lambda: {
            "employees": 1450,
            "listed_or_large": True,
            "eu_nexus_or_global_scope": True,
            "material_topics": ["energy", "water", "emissions", "waste", "safety", "diversity", "governance", "supply_chain", "climate"],
            "region": "IN",
        }
    )
    inject_failure_agent: Optional[str] = None


class ConflictResolveRequest(BaseModel):
    resolved_value: str = Field(..., min_length=1)
    resolved_unit: str = ""
    resolution_notes: str = Field(..., min_length=3)
    actor: str = "Sustainability Lead"
    action: str = "RESOLVED"  # RESOLVED | ESCALATED


class AnswerApprovalRequest(BaseModel):
    action: str = "APPROVED"  # APPROVED | REJECTED
    override_value: Optional[str] = None
    rationale: str = Field(..., min_length=3)
    actor: str = "ESG Assurance Reviewer"


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=4)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=6)
    job_title: str = "ESG Data Analyst"
    department: str = "Sustainability"
    organization: str = "Meridian GreenTech Ltd."


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    organization: Optional[str] = None
    theme_preference: Optional[str] = None  # light | dark
    new_password: Optional[str] = None


class AdminRoleUpdateRequest(BaseModel):
    role: str  # admin | esg_lead | analyst | auditor
    is_active: Optional[bool] = None


class AgentStepInput(BaseModel):
    workflow_id: str
    objective: str
    company: str
    period: str
    frameworks: List[str]


class OrchestratorOutput(BaseModel):
    workflow_id: str
    status: str
    agents_executed: List[str]
    total_tokens: int
    total_cost_usd: float


class PlannerOutput(BaseModel):
    plan_steps: List[Dict[str, Any]]
    target_frameworks: List[str]
    required_metrics: List[str]
    research_queries: List[str]


class ResearchOutput(BaseModel):
    internal_doc_count: int
    external_queries: List[str]
    external_urls: List[str]
    evidence_gaps: List[str]


class WebSearchOutput(BaseModel):
    queries_executed: List[str]
    discovered_urls: List[Dict[str, Any]]


class WebScrapingOutput(BaseModel):
    scraped_count: int
    blocked_by_robots: int
    chunks_created: int


class DocumentExtractionOutput(BaseModel):
    documents_processed: int
    metrics_extracted: int
    chunks_indexed: int
    ocr_pages_processed: int
    hidden_sheets_inspected: int


class ESGMappingOutput(BaseModel):
    questionnaire_id: Optional[str]
    questions_mapped: int
    avg_confidence: float


class RAGOutput(BaseModel):
    queries_run: int
    primary_hits: int
    secondary_hits: int
    duplicates_suppressed: int


class CalculationOutput(BaseModel):
    calculations_performed: int
    scope_1_tco2e: float
    scope_2_location_tco2e: float
    scope_2_market_tco2e: float
    scope_3_tco2e: float
    intensity_kpis: Dict[str, float]


class ComplianceOutput(BaseModel):
    findings_total: int
    compliant: int
    missing_disclosure: int
    non_compliance_finding: int
    not_applicable: int


class VerificationOutput(BaseModel):
    conflicts_detected: int
    verified_answers: int
    escalated_answers: int


class ReportGenerationOutput(BaseModel):
    report_title: str
    markdown_length: int
    citations_count: int
    audit_lineage_complete: bool
