-- ESG Sustainability Intelligence Platform - Relational Database Schema
-- Compatible with PostgreSQL 15+ and SQLite 3.40+

CREATE TABLE workflows (
    id VARCHAR(64) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    objective TEXT NOT NULL,
    company VARCHAR(255) NOT NULL DEFAULT 'Meridian GreenTech Ltd.',
    period VARCHAR(32) NOT NULL DEFAULT '2025',
    frameworks JSON NOT NULL,
    applicability_profile JSON NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    current_agent VARCHAR(64),
    last_completed_agent VARCHAR(64),
    checkpoint_state JSON NOT NULL,
    inject_failure_agent VARCHAR(64),
    failure_injected_once BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    total_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    total_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    report_markdown TEXT,
    report_json JSON,
    accuracy_summary JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE agent_registry (
    name VARCHAR(64) PRIMARY KEY,
    display_name VARCHAR(128) NOT NULL,
    stage_order INTEGER NOT NULL,
    description TEXT NOT NULL,
    input_schema JSON NOT NULL,
    output_schema JSON NOT NULL,
    tools JSON NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'IDLE',
    total_runs INTEGER NOT NULL DEFAULT 0,
    total_failures INTEGER NOT NULL DEFAULT 0,
    avg_latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    last_error TEXT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE agent_executions (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    agent_name VARCHAR(64) NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(32) NOT NULL DEFAULT 'RUNNING',
    mode VARCHAR(32) NOT NULL DEFAULT 'deterministic',
    input_summary JSON NOT NULL,
    output_summary JSON NOT NULL,
    tool_calls JSON NOT NULL,
    logs JSON NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    retries INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE documents (
    id VARCHAR(64) PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    file_type VARCHAR(32) NOT NULL,
    file_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    content_hash VARCHAR(128) NOT NULL,
    company VARCHAR(255) NOT NULL,
    period VARCHAR(32) NOT NULL,
    facility VARCHAR(255) NOT NULL,
    source_tier VARCHAR(32) NOT NULL DEFAULT 'primary',
    extraction_status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    metadata_json JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE web_sources (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64),
    query VARCHAR(512) NOT NULL,
    url VARCHAR(1024) NOT NULL,
    title VARCHAR(512) NOT NULL,
    robots_allowed BOOLEAN NOT NULL DEFAULT TRUE,
    http_status INTEGER,
    source_tier VARCHAR(32) NOT NULL DEFAULT 'secondary',
    content_snippet TEXT NOT NULL,
    published_date VARCHAR(64),
    retrieved_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE document_chunks (
    id VARCHAR(64) PRIMARY KEY,
    document_id VARCHAR(64) REFERENCES documents(id) ON DELETE CASCADE,
    web_source_id VARCHAR(64) REFERENCES web_sources(id) ON DELETE CASCADE,
    source_label VARCHAR(255) NOT NULL,
    source_tier VARCHAR(32) NOT NULL DEFAULT 'primary',
    company VARCHAR(255) NOT NULL,
    period VARCHAR(32) NOT NULL,
    facility VARCHAR(255) NOT NULL,
    page_or_cell_ref VARCHAR(128) NOT NULL,
    text TEXT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_of_id VARCHAR(64),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE extracted_metrics (
    id VARCHAR(64) PRIMARY KEY,
    document_id VARCHAR(64) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    workflow_id VARCHAR(64),
    metric_key VARCHAR(128) NOT NULL,
    metric_label VARCHAR(255) NOT NULL,
    category VARCHAR(64) NOT NULL,
    value DOUBLE PRECISION,
    value_text VARCHAR(255),
    unit VARCHAR(64) NOT NULL,
    normalized_value DOUBLE PRECISION,
    normalized_unit VARCHAR(64) NOT NULL,
    year VARCHAR(32) NOT NULL,
    facility VARCHAR(255) NOT NULL,
    company VARCHAR(255) NOT NULL,
    boundary VARCHAR(128) NOT NULL,
    is_estimated BOOLEAN NOT NULL DEFAULT FALSE,
    is_hidden_sheet BOOLEAN NOT NULL DEFAULT FALSE,
    formula_text VARCHAR(255),
    page_or_cell_ref VARCHAR(128) NOT NULL,
    raw_snippet TEXT NOT NULL,
    extraction_method VARCHAR(64) NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    source_tier VARCHAR(32) NOT NULL DEFAULT 'primary',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE questionnaires (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    framework VARCHAR(64) NOT NULL,
    company VARCHAR(255) NOT NULL,
    period VARCHAR(32) NOT NULL,
    total_questions INTEGER NOT NULL DEFAULT 0,
    column_mapping JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE questions (
    id VARCHAR(64) PRIMARY KEY,
    questionnaire_id VARCHAR(64) NOT NULL REFERENCES questionnaires(id) ON DELETE CASCADE,
    row_index INTEGER NOT NULL,
    external_code VARCHAR(128) NOT NULL,
    question_text TEXT NOT NULL,
    category VARCHAR(64) NOT NULL,
    framework_ref VARCHAR(64) NOT NULL,
    expected_unit VARCHAR(64) NOT NULL
);

CREATE TABLE questionnaire_answers (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    questionnaire_id VARCHAR(64) NOT NULL REFERENCES questionnaires(id) ON DELETE CASCADE,
    question_id VARCHAR(64) NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    mapped_metric_key VARCHAR(128),
    answer_value TEXT NOT NULL,
    unit VARCHAR(64) NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    status VARCHAR(32) NOT NULL,
    evidence_refs JSON NOT NULL,
    calculation_id VARCHAR(64),
    conflict_id VARCHAR(64),
    compliance_status VARCHAR(64) NOT NULL,
    agent_task_id VARCHAR(64),
    rationale TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE calculations (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    metric_key VARCHAR(128) NOT NULL,
    scope VARCHAR(64) NOT NULL,
    formula TEXT NOT NULL,
    inputs_json JSON NOT NULL,
    emission_factor_id VARCHAR(128) NOT NULL,
    emission_factor_version VARCHAR(32) NOT NULL,
    emission_factor_source VARCHAR(255) NOT NULL,
    result_value DOUBLE PRECISION NOT NULL,
    result_unit VARCHAR(64) NOT NULL,
    calculation_steps JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE compliance_findings (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    framework VARCHAR(64) NOT NULL,
    requirement_code VARCHAR(64) NOT NULL,
    title VARCHAR(255) NOT NULL,
    pillar VARCHAR(64) NOT NULL,
    applicable BOOLEAN NOT NULL,
    material BOOLEAN NOT NULL,
    status VARCHAR(64) NOT NULL,
    finding_detail TEXT NOT NULL,
    missing_metrics JSON NOT NULL,
    evidence_refs JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE conflicts (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    metric_key VARCHAR(128) NOT NULL,
    conflict_type VARCHAR(64) NOT NULL,
    severity VARCHAR(32) NOT NULL,
    description TEXT NOT NULL,
    candidates JSON NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
    resolved_value VARCHAR(255),
    resolved_unit VARCHAR(64),
    resolution_notes TEXT,
    resolved_by VARCHAR(128),
    resolved_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE approval_history (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    entity_type VARCHAR(64) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    action VARCHAR(64) NOT NULL,
    actor VARCHAR(128) NOT NULL,
    previous_value TEXT,
    new_value TEXT,
    rationale TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE audit_logs (
    id VARCHAR(64) PRIMARY KEY,
    workflow_id VARCHAR(64),
    agent_name VARCHAR(64) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    entity_type VARCHAR(64) NOT NULL,
    entity_id VARCHAR(64),
    message TEXT NOT NULL,
    payload JSON NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE users (
    id VARCHAR(64) PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'analyst',
    job_title VARCHAR(128) NOT NULL,
    department VARCHAR(128) NOT NULL,
    organization VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    theme_preference VARCHAR(16) NOT NULL DEFAULT 'light',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);
