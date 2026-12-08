from typing import Any, Dict, List, Optional, TypedDict


class ESGWorkflowState(TypedDict, total=False):
    workflow_id: str
    objective: str
    company: str
    period: str
    frameworks: List[str]
    questionnaire_id: Optional[str]
    document_ids: List[str]
    web_urls: List[str]
    web_queries: List[str]
    applicability_profile: Dict[str, Any]
    resume_from_agent: Optional[str]
    completed_agents: List[str]

    # Intermediate artifacts passed cleanly across LangGraph nodes
    plan: Dict[str, Any]
    research_summary: Dict[str, Any]
    discovered_urls: List[Dict[str, Any]]
    scraped_sources_count: int
    extracted_metrics_raw: List[Dict[str, Any]]
    rag_chunks: List[Dict[str, Any]]
    rag_stats: Dict[str, Any]
    consolidated_metrics: Dict[str, Dict[str, Any]]
    conflicts: List[Dict[str, Any]]
    calculations: List[Dict[str, Any]]
    calculations_by_key: Dict[str, Dict[str, Any]]
    mapping_stats: Dict[str, Any]
    compliance_findings: List[Dict[str, Any]]
    report_markdown: str
    report_json: Dict[str, Any]
