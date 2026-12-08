from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class Workflow(Base):
    __tablename__ = "workflows"

    id = Column(String(64), primary_key=True, default=new_uuid)
    title = Column(String(255), nullable=False)
    objective = Column(Text, nullable=False)
    company = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    period = Column(String(32), nullable=False, default="2025")
    frameworks = Column(JSON, nullable=False, default=list)
    applicability_profile = Column(JSON, nullable=False, default=dict)
    status = Column(String(32), nullable=False, default="PENDING")  # PENDING, RUNNING, FAILED, PAUSED, COMPLETED
    current_agent = Column(String(64), nullable=True)
    last_completed_agent = Column(String(64), nullable=True)
    checkpoint_state = Column(JSON, nullable=False, default=dict)
    inject_failure_agent = Column(String(64), nullable=True)
    failure_injected_once = Column(Boolean, nullable=False, default=False)
    error_message = Column(Text, nullable=True)
    total_tokens = Column(Integer, nullable=False, default=0)
    total_cost_usd = Column(Float, nullable=False, default=0.0)
    total_latency_ms = Column(Float, nullable=False, default=0.0)
    report_markdown = Column(Text, nullable=True)
    report_json = Column(JSON, nullable=True)
    accuracy_summary = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    executions = relationship("AgentExecution", back_populates="workflow", cascade="all, delete-orphan")


class AgentRegistryEntry(Base):
    __tablename__ = "agent_registry"

    name = Column(String(64), primary_key=True)
    display_name = Column(String(128), nullable=False)
    stage_order = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    input_schema = Column(JSON, nullable=False, default=dict)
    output_schema = Column(JSON, nullable=False, default=dict)
    tools = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="IDLE")  # IDLE, RUNNING, ERROR, DISABLED
    total_runs = Column(Integer, nullable=False, default=0)
    total_failures = Column(Integer, nullable=False, default=0)
    avg_latency_ms = Column(Float, nullable=False, default=0.0)
    last_error = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False, index=True)
    attempt = Column(Integer, nullable=False, default=1)
    status = Column(String(32), nullable=False, default="RUNNING")  # RUNNING, COMPLETED, FAILED, RETRIED
    mode = Column(String(32), nullable=False, default="deterministic")  # llm, local_nlp, deterministic
    input_summary = Column(JSON, nullable=False, default=dict)
    output_summary = Column(JSON, nullable=False, default=dict)
    tool_calls = Column(JSON, nullable=False, default=list)
    logs = Column(JSON, nullable=False, default=list)
    tokens_in = Column(Integer, nullable=False, default=0)
    tokens_out = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Float, nullable=False, default=0.0)
    latency_ms = Column(Float, nullable=False, default=0.0)
    retries = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    workflow = relationship("Workflow", back_populates="executions")


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(64), primary_key=True, default=new_uuid)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(32), nullable=False)
    file_path = Column(Text, nullable=False)
    file_size_bytes = Column(Integer, nullable=False, default=0)
    content_hash = Column(String(128), nullable=False, index=True)
    company = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    period = Column(String(32), nullable=False, default="2025")
    facility = Column(String(255), nullable=False, default="Corporate Consolidated")
    source_tier = Column(String(32), nullable=False, default="primary")  # primary | secondary
    extraction_status = Column(String(32), nullable=False, default="PENDING")
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(64), primary_key=True, default=new_uuid)
    document_id = Column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True)
    web_source_id = Column(String(64), ForeignKey("web_sources.id", ondelete="CASCADE"), nullable=True, index=True)
    source_label = Column(String(255), nullable=False)
    source_tier = Column(String(32), nullable=False, default="primary")
    company = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    period = Column(String(32), nullable=False, default="2025")
    facility = Column(String(255), nullable=False, default="Corporate Consolidated")
    page_or_cell_ref = Column(String(128), nullable=False, default="p.1")
    text = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)
    is_duplicate = Column(Boolean, nullable=False, default=False)
    duplicate_of_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExtractedMetric(Base):
    __tablename__ = "extracted_metrics"

    id = Column(String(64), primary_key=True, default=new_uuid)
    document_id = Column(String(64), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_id = Column(String(64), nullable=True, index=True)
    metric_key = Column(String(128), nullable=False, index=True)
    metric_label = Column(String(255), nullable=False)
    category = Column(String(64), nullable=False, default="Environmental")
    value = Column(Float, nullable=True)
    value_text = Column(String(255), nullable=True)
    unit = Column(String(64), nullable=False, default="")
    normalized_value = Column(Float, nullable=True)
    normalized_unit = Column(String(64), nullable=False, default="")
    year = Column(String(32), nullable=False, default="2025")
    facility = Column(String(255), nullable=False, default="Corporate Consolidated")
    company = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    boundary = Column(String(128), nullable=False, default="Operational Control")
    is_estimated = Column(Boolean, nullable=False, default=False)
    is_hidden_sheet = Column(Boolean, nullable=False, default=False)
    formula_text = Column(String(255), nullable=True)
    page_or_cell_ref = Column(String(128), nullable=False)
    raw_snippet = Column(Text, nullable=False)
    extraction_method = Column(String(64), nullable=False)
    confidence = Column(Float, nullable=False, default=0.9)
    source_tier = Column(String(32), nullable=False, default="primary")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class WebSource(Base):
    __tablename__ = "web_sources"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), nullable=True, index=True)
    query = Column(String(512), nullable=False)
    url = Column(String(1024), nullable=False)
    title = Column(String(512), nullable=False, default="")
    robots_allowed = Column(Boolean, nullable=False, default=True)
    http_status = Column(Integer, nullable=True)
    source_tier = Column(String(32), nullable=False, default="secondary")
    content_snippet = Column(Text, nullable=False, default="")
    published_date = Column(String(64), nullable=True)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Questionnaire(Base):
    __tablename__ = "questionnaires"

    id = Column(String(64), primary_key=True, default=new_uuid)
    name = Column(String(255), nullable=False)
    framework = Column(String(64), nullable=False, default="MULTI")
    company = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    period = Column(String(32), nullable=False, default="2025")
    total_questions = Column(Integer, nullable=False, default=0)
    column_mapping = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class QuestionItem(Base):
    __tablename__ = "questions"

    id = Column(String(64), primary_key=True, default=new_uuid)
    questionnaire_id = Column(String(64), ForeignKey("questionnaires.id", ondelete="CASCADE"), nullable=False, index=True)
    row_index = Column(Integer, nullable=False)
    external_code = Column(String(128), nullable=False, default="")
    question_text = Column(Text, nullable=False)
    category = Column(String(64), nullable=False, default="General")
    framework_ref = Column(String(64), nullable=False, default="")
    expected_unit = Column(String(64), nullable=False, default="")


class QuestionnaireAnswer(Base):
    __tablename__ = "questionnaire_answers"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    questionnaire_id = Column(String(64), ForeignKey("questionnaires.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = Column(String(64), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, index=True)
    mapped_metric_key = Column(String(128), nullable=True)
    answer_value = Column(Text, nullable=False)
    unit = Column(String(64), nullable=False, default="")
    confidence = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="ANSWERED")  # ANSWERED, MISSING_DISCLOSURE, NON_COMPLIANCE_FINDING, CONFLICT_ESCALATED, APPROVED, NOT_APPLICABLE
    evidence_refs = Column(JSON, nullable=False, default=list)
    calculation_id = Column(String(64), nullable=True)
    conflict_id = Column(String(64), nullable=True)
    compliance_status = Column(String(64), nullable=False, default="COMPLIANT")
    agent_task_id = Column(String(64), nullable=True)
    rationale = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CalculationRecord(Base):
    __tablename__ = "calculations"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_key = Column(String(128), nullable=False)
    scope = Column(String(64), nullable=False)
    formula = Column(Text, nullable=False)
    inputs_json = Column(JSON, nullable=False, default=list)
    emission_factor_id = Column(String(128), nullable=False, default="")
    emission_factor_version = Column(String(32), nullable=False, default="2025.1")
    emission_factor_source = Column(String(255), nullable=False, default="")
    result_value = Column(Float, nullable=False)
    result_unit = Column(String(64), nullable=False)
    calculation_steps = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ComplianceFinding(Base):
    __tablename__ = "compliance_findings"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    framework = Column(String(64), nullable=False)
    requirement_code = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    pillar = Column(String(64), nullable=False)
    applicable = Column(Boolean, nullable=False, default=True)
    material = Column(Boolean, nullable=False, default=True)
    status = Column(String(64), nullable=False)  # COMPLIANT, PARTIAL, MISSING_DISCLOSURE, NON_COMPLIANCE_FINDING, NOT_APPLICABLE, CONFLICT_ESCALATED
    finding_detail = Column(Text, nullable=False)
    missing_metrics = Column(JSON, nullable=False, default=list)
    evidence_refs = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ConflictRecord(Base):
    __tablename__ = "conflicts"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_key = Column(String(128), nullable=False)
    conflict_type = Column(String(64), nullable=False)  # period_mismatch, boundary_mismatch, unit_mismatch, actual_vs_estimated, value_discrepancy
    severity = Column(String(32), nullable=False, default="HIGH")
    description = Column(Text, nullable=False)
    candidates = Column(JSON, nullable=False, default=list)
    status = Column(String(32), nullable=False, default="OPEN")  # OPEN, RESOLVED, ESCALATED
    resolved_value = Column(String(255), nullable=True)
    resolved_unit = Column(String(64), nullable=True)
    resolution_notes = Column(Text, nullable=True)
    resolved_by = Column(String(128), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApprovalHistory(Base):
    __tablename__ = "approval_history"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String(64), nullable=False)  # conflict | answer | report
    entity_id = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)  # APPROVED | REJECTED | RESOLVED | ESCALATED
    actor = Column(String(128), nullable=False, default="Sustainability Lead")
    previous_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    rationale = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(64), primary_key=True, default=new_uuid)
    workflow_id = Column(String(64), nullable=True, index=True)
    agent_name = Column(String(64), nullable=False, default="system")
    event_type = Column(String(64), nullable=False)
    entity_type = Column(String(64), nullable=False, default="workflow")
    entity_id = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class UserAccount(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, default=new_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="analyst")  # admin | esg_lead | analyst | auditor
    job_title = Column(String(128), nullable=False, default="ESG Analyst")
    department = Column(String(128), nullable=False, default="Sustainability")
    organization = Column(String(255), nullable=False, default="Meridian GreenTech Ltd.")
    password_hash = Column(String(255), nullable=False)
    theme_preference = Column(String(16), nullable=False, default="light")  # light | dark
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
