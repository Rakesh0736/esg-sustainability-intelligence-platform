import asyncio
import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.agents.graph import ESGMultiAgentRunner
from app.agents.registry import AGENT_ORDER, sync_agent_registry
from app.config import DATA_DIR, UPLOAD_DIR, get_settings
from app.db.models import (
    AgentExecution,
    AgentRegistryEntry,
    ApprovalHistory,
    AuditLog,
    CalculationRecord,
    ComplianceFinding,
    ConflictRecord,
    Document,
    DocumentChunk,
    ExtractedMetric,
    QuestionItem,
    Questionnaire,
    QuestionnaireAnswer,
    UserAccount,
    WebSource,
    Workflow,
)
from app.db.session import get_db, session_scope
from app.schemas.contracts import (
    AdminRoleUpdateRequest,
    AnswerApprovalRequest,
    ConflictResolveRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    WorkflowCreateRequest,
)
from app.services.auth import (
    VALID_ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    seed_default_users,
    serialize_user,
    verify_password,
)
from app.services.calculator import DeterministicCalculator
from app.services.compliance_engine import ComplianceEngine
from app.services.extraction import UniversalDocumentExtractor
from app.services.questionnaire_mapper import parse_questionnaire_file


router = APIRouter(prefix="/api")


class LiveEventHub:
    """Thread-safe WebSocket pub/sub hub for real-time workflow observability."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[tuple] = []  # (loop, asyncio.Queue, workflow_id_filter)

    def subscribe(self, loop: asyncio.AbstractEventLoop, workflow_id: Optional[str] = None) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        with self._lock:
            self._subscribers.append((loop, q, workflow_id))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers = [item for item in self._subscribers if item[1] is not q]

    def publish(self, event_type: str, data: Dict[str, Any]) -> None:
        payload = {"event": event_type, "timestamp": datetime.now(timezone.utc).isoformat(), "data": data}
        wf_id = data.get("workflow_id")
        with self._lock:
            subs = list(self._subscribers)
        for loop, q, filter_wf in subs:
            if filter_wf and wf_id and filter_wf != wf_id:
                continue
            try:
                loop.call_soon_threadsafe(q.put_nowait, payload)
            except Exception:
                pass


EVENT_HUB = LiveEventHub()


def _execute_workflow_thread(workflow_id: str, initial_state: Dict[str, Any]) -> None:
    runner = ESGMultiAgentRunner(on_event=EVENT_HUB.publish)
    try:
        runner.run_workflow(initial_state)  # type: ignore[arg-type]
    except Exception:
        # Errors are already persisted inside ESGMultiAgentRunner._run_agent_wrapper
        pass


@router.get("/health")
def healthcheck(db: Session = Depends(get_db)):
    agent_count = db.query(AgentRegistryEntry).count()
    settings = get_settings()
    return {
        "status": "ok",
        "agents_registered": agent_count,
        "emission_factor_version": settings.emission_factor_version,
        "llm_provider": settings.llm_provider,
    }


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    seed_default_users(db)
    email = payload.email.strip().lower()
    user = db.query(UserAccount).filter(UserAccount.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")
    user.last_login_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            agent_name="auth",
            event_type="USER_LOGIN",
            entity_type="user",
            entity_id=user.id,
            message=f"User {user.email} signed in with role '{user.role}'",
            payload={"role": user.role},
        )
    )
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": serialize_user(user)}


@router.post("/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    seed_default_users(db)
    email = payload.email.strip().lower()
    if db.query(UserAccount).filter(UserAccount.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")
    user = UserAccount(
        email=email,
        full_name=payload.full_name.strip(),
        role="analyst",
        job_title=payload.job_title.strip(),
        department=payload.department.strip(),
        organization=payload.organization.strip(),
        password_hash=hash_password(payload.password),
        theme_preference="light",
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": serialize_user(user)}


@router.get("/auth/me")
def get_me(current_user: UserAccount = Depends(get_current_user)):
    return serialize_user(current_user)


@router.patch("/auth/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.get(UserAccount, current_user.id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.full_name is not None and payload.full_name.strip():
        user.full_name = payload.full_name.strip()
    if payload.job_title is not None:
        user.job_title = payload.job_title.strip()
    if payload.department is not None:
        user.department = payload.department.strip()
    if payload.organization is not None:
        user.organization = payload.organization.strip()
    if payload.theme_preference in ("light", "dark"):
        user.theme_preference = payload.theme_preference
    if payload.new_password:
        if len(payload.new_password) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters")
        user.password_hash = hash_password(payload.new_password)
    db.commit()
    db.refresh(user)
    return serialize_user(user)


@router.get("/auth/users")
def list_users(
    current_user: UserAccount = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.query(UserAccount).order_by(UserAccount.created_at.asc()).all()
    return [serialize_user(u) for u in users]


@router.patch("/auth/users/{user_id}/role")
def update_user_role(
    user_id: str,
    payload: AdminRoleUpdateRequest,
    current_user: UserAccount = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of {sorted(VALID_ROLES)}")
    target = db.get(UserAccount, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active
    db.add(
        AuditLog(
            agent_name="auth",
            event_type="ROLE_UPDATED",
            entity_type="user",
            entity_id=target.id,
            message=f"Admin {current_user.email} updated {target.email} role to '{target.role}'",
            payload={"role": target.role, "is_active": target.is_active},
        )
    )
    db.commit()
    db.refresh(target)
    return serialize_user(target)


@router.get("/agents")
def list_agents(db: Session = Depends(get_db)):
    sync_agent_registry(db)
    rows = db.query(AgentRegistryEntry).order_by(AgentRegistryEntry.stage_order.asc()).all()
    return [
        {
            "name": r.name,
            "display_name": r.display_name,
            "stage_order": r.stage_order,
            "description": r.description,
            "input_schema": r.input_schema,
            "output_schema": r.output_schema,
            "tools": r.tools,
            "status": r.status,
            "total_runs": r.total_runs,
            "total_failures": r.total_failures,
            "avg_latency_ms": r.avg_latency_ms,
            "last_error": r.last_error,
        }
        for r in rows
    ]


@router.get("/emission-factors")
def list_emission_factors():
    calc = DeterministicCalculator()
    return {"version": calc.registry_version, "factors": calc.list_factors()}


@router.get("/frameworks")
def list_frameworks():
    eng = ComplianceEngine()
    return eng.list_frameworks()


def _extract_document_into_db(doc: Document, db: Session) -> Dict[str, Any]:
    fpath = Path(doc.file_path)
    if not fpath.exists():
        raise HTTPException(status_code=404, detail=f"Document file not found: {fpath.name}")
    extractor = UniversalDocumentExtractor()
    res = extractor.extract_file(
        fpath,
        company=doc.company,
        period=doc.period,
        facility=doc.facility,
        source_tier=doc.source_tier,
    )
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
    db.query(ExtractedMetric).filter(ExtractedMetric.document_id == doc.id, ExtractedMetric.workflow_id.is_(None)).delete()

    for ch in res["chunks"]:
        db.add(
            DocumentChunk(
                document_id=doc.id,
                source_label=ch["source_label"],
                source_tier=ch["source_tier"],
                company=ch["company"],
                period=ch["period"],
                facility=ch["facility"],
                page_or_cell_ref=ch["page_or_cell_ref"],
                text=ch["text"],
                content_hash=ch["content_hash"],
            )
        )
    for m in res["metrics"]:
        db.add(
            ExtractedMetric(
                document_id=doc.id,
                workflow_id=None,
                metric_key=m["metric_key"],
                metric_label=m["metric_label"],
                category=m["category"],
                value=m["value"],
                value_text=m["value_text"],
                unit=m["unit"],
                normalized_value=m["normalized_value"],
                normalized_unit=m["normalized_unit"],
                year=m["year"],
                facility=m["facility"],
                company=m["company"],
                boundary=m["boundary"],
                is_estimated=m["is_estimated"],
                is_hidden_sheet=m["is_hidden_sheet"],
                formula_text=m["formula_text"],
                page_or_cell_ref=m["page_or_cell_ref"],
                raw_snippet=m["raw_snippet"],
                extraction_method=m["extraction_method"],
                confidence=m["confidence"],
                source_tier=m["source_tier"],
            )
        )
    doc.extraction_status = "EXTRACTED"
    doc.metadata_json = res["stats"]
    db.commit()
    db.refresh(doc)
    return {
        "metrics_count": len(res["metrics"]),
        "chunks_count": len(res["chunks"]),
        "stats": res["stats"],
    }


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    company: str = Form("Meridian GreenTech Ltd."),
    period: str = Form("2025"),
    facility: str = Form("Corporate Consolidated"),
    source_tier: str = Form("primary"),
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    c_hash = hashlib.sha256(content).hexdigest()
    safe_name = Path(file.filename or "uploaded_doc").name
    dest = UPLOAD_DIR / f"{c_hash[:10]}_{safe_name}"
    dest.write_bytes(content)

    existing = db.query(Document).filter(Document.content_hash == c_hash, Document.filename == safe_name).first()
    if existing:
        doc = existing
        doc.file_path = str(dest)
        doc.company = company
        doc.period = period
        doc.facility = facility
    else:
        doc = Document(
            filename=safe_name,
            file_type=Path(safe_name).suffix.lower().lstrip(".") or "txt",
            file_path=str(dest),
            file_size_bytes=len(content),
            content_hash=c_hash,
            company=company,
            period=period,
            facility=facility,
            source_tier=source_tier,
            extraction_status="UPLOADED",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

    ext_summary = _extract_document_into_db(doc, db)
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "file_size_bytes": doc.file_size_bytes,
        "company": doc.company,
        "period": doc.period,
        "facility": doc.facility,
        "source_tier": doc.source_tier,
        "extraction_status": doc.extraction_status,
        "metrics_count": ext_summary["metrics_count"],
        "chunks_count": ext_summary["chunks_count"],
        "created_at": doc.created_at,
    }


@router.post("/documents/{document_id}/extract")
def extract_single_document(
    document_id: str,
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    summary = _extract_document_into_db(doc, db)
    return {"id": doc.id, "extraction_status": doc.extraction_status, **summary}


@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    out = []
    for d in docs:
        m_count = db.query(ExtractedMetric).filter(ExtractedMetric.document_id == d.id).count()
        c_count = db.query(DocumentChunk).filter(DocumentChunk.document_id == d.id).count()
        out.append(
            {
                "id": d.id,
                "filename": d.filename,
                "file_type": d.file_type,
                "file_size_bytes": d.file_size_bytes,
                "company": d.company,
                "period": d.period,
                "facility": d.facility,
                "source_tier": d.source_tier,
                "extraction_status": d.extraction_status,
                "metrics_count": m_count,
                "chunks_count": c_count,
                "metadata": d.metadata_json,
                "created_at": d.created_at,
            }
        )
    return out


@router.get("/documents/{document_id}/metrics")
def get_document_metrics(document_id: str, db: Session = Depends(get_db)):
    rows = db.query(ExtractedMetric).filter(ExtractedMetric.document_id == document_id).all()
    return [
        {
            "id": r.id,
            "metric_key": r.metric_key,
            "metric_label": r.metric_label,
            "category": r.category,
            "value": r.value,
            "value_text": r.value_text,
            "unit": r.unit,
            "normalized_value": r.normalized_value,
            "normalized_unit": r.normalized_unit,
            "year": r.year,
            "facility": r.facility,
            "boundary": r.boundary,
            "is_estimated": r.is_estimated,
            "is_hidden_sheet": r.is_hidden_sheet,
            "formula_text": r.formula_text,
            "page_or_cell_ref": r.page_or_cell_ref,
            "extraction_method": r.extraction_method,
            "confidence": r.confidence,
            "raw_snippet": r.raw_snippet,
        }
        for r in rows
    ]


@router.post("/questionnaires/upload")
async def upload_questionnaire(
    file: UploadFile = File(...),
    name: str = Form("ESG Assessment Questionnaire"),
    framework: str = Form("MULTI"),
    company: str = Form("Meridian GreenTech Ltd."),
    period: str = Form("2025"),
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    safe_name = Path(file.filename or "questionnaire.csv").name
    dest = UPLOAD_DIR / f"q_{hashlib.sha256(content).hexdigest()[:10]}_{safe_name}"
    dest.write_bytes(content)

    try:
        questions, col_mapping = parse_questionnaire_file(dest)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    qnr = Questionnaire(
        name=name or safe_name,
        framework=framework,
        company=company,
        period=period,
        total_questions=len(questions),
        column_mapping=col_mapping,
    )
    db.add(qnr)
    db.flush()

    for q in questions:
        db.add(
            QuestionItem(
                questionnaire_id=qnr.id,
                row_index=q["row_index"],
                external_code=q["external_code"],
                question_text=q["question_text"],
                category=q["category"],
                framework_ref=q["framework_ref"],
                expected_unit=q["expected_unit"],
            )
        )
    db.commit()
    db.refresh(qnr)
    return {
        "id": qnr.id,
        "name": qnr.name,
        "framework": qnr.framework,
        "company": qnr.company,
        "period": qnr.period,
        "total_questions": qnr.total_questions,
        "column_mapping": qnr.column_mapping,
        "created_at": qnr.created_at,
    }


@router.get("/questionnaires")
def list_questionnaires(db: Session = Depends(get_db)):
    rows = db.query(Questionnaire).order_by(Questionnaire.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "framework": r.framework,
            "company": r.company,
            "period": r.period,
            "total_questions": r.total_questions,
            "column_mapping": r.column_mapping,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/workflows")
def create_and_run_workflow(
    payload: WorkflowCreateRequest,
    run_sync: bool = Query(False),
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    sync_agent_registry(db)
    wf = Workflow(
        title=payload.title,
        objective=payload.objective,
        company=payload.company,
        period=payload.period,
        frameworks=payload.frameworks,
        applicability_profile=payload.applicability_profile,
        inject_failure_agent=payload.inject_failure_agent,
        status="PENDING",
        checkpoint_state={
            "questionnaire_id": payload.questionnaire_id,
            "document_ids": payload.document_ids,
            "web_urls": payload.web_urls,
            "web_queries": payload.web_queries,
        },
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)

    initial_state = {
        "workflow_id": wf.id,
        "objective": wf.objective,
        "company": wf.company,
        "period": wf.period,
        "frameworks": wf.frameworks,
        "questionnaire_id": payload.questionnaire_id,
        "document_ids": payload.document_ids,
        "web_urls": payload.web_urls,
        "web_queries": payload.web_queries,
        "applicability_profile": wf.applicability_profile,
        "completed_agents": [],
    }

    if run_sync:
        _execute_workflow_thread(wf.id, initial_state)
        db.expire_all()
        wf = db.get(Workflow, wf.id)
    else:
        t = threading.Thread(target=_execute_workflow_thread, args=(wf.id, initial_state), daemon=True)
        t.start()

    return {"id": wf.id, "status": wf.status, "title": wf.title}


@router.post("/workflows/{workflow_id}/resume")
def resume_workflow(
    workflow_id: str,
    run_sync: bool = Query(False),
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    wf = db.get(Workflow, workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if wf.status not in ("FAILED", "PAUSED"):
        raise HTTPException(status_code=400, detail=f"Workflow status is {wf.status}; only FAILED/PAUSED workflows can resume")

    ckpt = dict(wf.checkpoint_state or {})
    completed = list(ckpt.get("completed_agents", []))
    resume_target = wf.current_agent or (
        AGENT_ORDER[len(completed)] if len(completed) < len(AGENT_ORDER) else AGENT_ORDER[-1]
    )

    # Clear failure injection flag so recovery proceeds cleanly
    wf.inject_failure_agent = None
    wf.status = "RUNNING"
    wf.error_message = None
    db.add(
        AuditLog(
            workflow_id=wf.id,
            agent_name="orchestrator",
            event_type="WORKFLOW_RESUMED",
            entity_type="workflow",
            entity_id=wf.id,
            message=f"Resuming workflow from failed agent '{resume_target}' (skipping {len(completed)} checkpointed agents)",
            payload={"completed_agents": completed, "resume_target": resume_target},
        )
    )
    db.commit()

    # Rehydrate DB metrics/chunks if already extracted so resume works cleanly even mid-graph
    resume_state: Dict[str, Any] = {
        "workflow_id": wf.id,
        "objective": wf.objective,
        "company": wf.company,
        "period": wf.period,
        "frameworks": wf.frameworks,
        "questionnaire_id": ckpt.get("questionnaire_id"),
        "document_ids": ckpt.get("document_ids", []),
        "web_urls": ckpt.get("web_urls", []),
        "web_queries": ckpt.get("web_queries", []),
        "applicability_profile": wf.applicability_profile,
        "completed_agents": completed,
        "resume_from_agent": resume_target,
        "plan": ckpt.get("plan", {}),
        "research_summary": ckpt.get("research_summary", {}),
        "discovered_urls": ckpt.get("discovered_urls", []),
        "scraped_sources_count": ckpt.get("scraped_sources_count", 0),
        "rag_stats": ckpt.get("rag_stats", {}),
        "consolidated_metrics": ckpt.get("consolidated_metrics", {}),
        "calculations_by_key": ckpt.get("calculations_by_key", {}),
        "mapping_stats": ckpt.get("mapping_stats", {}),
    }

    # Load chunks from DB if RAG already completed
    if "rag" in completed:
        chunks = db.query(DocumentChunk).all()
        resume_state["rag_chunks"] = [
            {
                "id": c.id,
                "document_id": c.document_id,
                "web_source_id": c.web_source_id,
                "source_label": c.source_label,
                "source_tier": c.source_tier,
                "company": c.company,
                "period": c.period,
                "facility": c.facility,
                "page_or_cell_ref": c.page_or_cell_ref,
                "text": c.text,
                "content_hash": c.content_hash,
                "is_duplicate": c.is_duplicate,
                "duplicate_of_id": c.duplicate_of_id,
            }
            for c in chunks
        ]

    if run_sync:
        _execute_workflow_thread(wf.id, resume_state)
        db.expire_all()
        wf = db.get(Workflow, wf.id)
    else:
        t = threading.Thread(target=_execute_workflow_thread, args=(wf.id, resume_state), daemon=True)
        t.start()

    return {"id": wf.id, "status": wf.status, "resume_from_agent": resume_target}


@router.get("/workflows")
def list_workflows(db: Session = Depends(get_db)):
    rows = db.query(Workflow).order_by(Workflow.created_at.desc()).all()
    return [
        {
            "id": w.id,
            "title": w.title,
            "company": w.company,
            "period": w.period,
            "frameworks": w.frameworks,
            "status": w.status,
            "current_agent": w.current_agent,
            "last_completed_agent": w.last_completed_agent,
            "error_message": w.error_message,
            "total_tokens": w.total_tokens,
            "total_cost_usd": w.total_cost_usd,
            "total_latency_ms": w.total_latency_ms,
            "created_at": w.created_at,
            "completed_at": w.completed_at,
        }
        for w in rows
    ]


@router.get("/workflows/{workflow_id}")
def get_workflow_detail(workflow_id: str, db: Session = Depends(get_db)):
    w = db.get(Workflow, workflow_id)
    if not w:
        raise HTTPException(status_code=404, detail="Workflow not found")

    executions = (
        db.query(AgentExecution)
        .filter(AgentExecution.workflow_id == workflow_id)
        .order_by(AgentExecution.started_at.asc())
        .all()
    )
    calculations = db.query(CalculationRecord).filter(CalculationRecord.workflow_id == workflow_id).all()
    findings = db.query(ComplianceFinding).filter(ComplianceFinding.workflow_id == workflow_id).all()
    conflicts = db.query(ConflictRecord).filter(ConflictRecord.workflow_id == workflow_id).all()
    web_sources = db.query(WebSource).filter(WebSource.workflow_id == workflow_id).all()
    approvals = (
        db.query(ApprovalHistory)
        .filter(ApprovalHistory.workflow_id == workflow_id)
        .order_by(ApprovalHistory.created_at.desc())
        .all()
    )
    audit_logs = (
        db.query(AuditLog)
        .filter(AuditLog.workflow_id == workflow_id)
        .order_by(AuditLog.created_at.desc())
        .limit(120)
        .all()
    )

    return {
        "workflow": {
            "id": w.id,
            "title": w.title,
            "objective": w.objective,
            "company": w.company,
            "period": w.period,
            "frameworks": w.frameworks,
            "applicability_profile": w.applicability_profile,
            "status": w.status,
            "current_agent": w.current_agent,
            "last_completed_agent": w.last_completed_agent,
            "checkpoint_state": w.checkpoint_state,
            "error_message": w.error_message,
            "total_tokens": w.total_tokens,
            "total_cost_usd": w.total_cost_usd,
            "total_latency_ms": w.total_latency_ms,
            "report_markdown": w.report_markdown,
            "report_json": w.report_json,
            "created_at": w.created_at,
            "completed_at": w.completed_at,
        },
        "executions": [
            {
                "id": e.id,
                "agent_name": e.agent_name,
                "attempt": e.attempt,
                "status": e.status,
                "mode": e.mode,
                "output_summary": e.output_summary,
                "tool_calls": e.tool_calls,
                "logs": e.logs,
                "tokens_in": e.tokens_in,
                "tokens_out": e.tokens_out,
                "cost_usd": e.cost_usd,
                "latency_ms": e.latency_ms,
                "retries": e.retries,
                "error_message": e.error_message,
                "started_at": e.started_at,
                "finished_at": e.finished_at,
            }
            for e in executions
        ],
        "calculations": [
            {
                "id": c.id,
                "metric_key": c.metric_key,
                "scope": c.scope,
                "formula": c.formula,
                "inputs": c.inputs_json,
                "emission_factor_id": c.emission_factor_id,
                "emission_factor_version": c.emission_factor_version,
                "emission_factor_source": c.emission_factor_source,
                "result_value": c.result_value,
                "result_unit": c.result_unit,
                "calculation_steps": c.calculation_steps,
            }
            for c in calculations
        ],
        "compliance_findings": [
            {
                "id": f.id,
                "framework": f.framework,
                "requirement_code": f.requirement_code,
                "title": f.title,
                "pillar": f.pillar,
                "applicable": f.applicable,
                "material": f.material,
                "status": f.status,
                "finding_detail": f.finding_detail,
                "missing_metrics": f.missing_metrics,
                "evidence_refs": f.evidence_refs,
            }
            for f in findings
        ],
        "conflicts": [
            {
                "id": c.id,
                "metric_key": c.metric_key,
                "conflict_type": c.conflict_type,
                "severity": c.severity,
                "description": c.description,
                "candidates": c.candidates,
                "status": c.status,
                "resolved_value": c.resolved_value,
                "resolved_unit": c.resolved_unit,
                "resolution_notes": c.resolution_notes,
                "resolved_by": c.resolved_by,
                "resolved_at": c.resolved_at,
            }
            for c in conflicts
        ],
        "web_sources": [
            {
                "id": ws.id,
                "url": ws.url,
                "title": ws.title,
                "robots_allowed": ws.robots_allowed,
                "http_status": ws.http_status,
                "source_tier": ws.source_tier,
                "published_date": ws.published_date,
                "retrieved_at": ws.retrieved_at,
            }
            for ws in web_sources
        ],
        "approvals": [
            {
                "id": a.id,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "action": a.action,
                "actor": a.actor,
                "previous_value": a.previous_value,
                "new_value": a.new_value,
                "rationale": a.rationale,
                "created_at": a.created_at,
            }
            for a in approvals
        ],
        "audit_logs": [
            {
                "id": a.id,
                "agent_name": a.agent_name,
                "event_type": a.event_type,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "message": a.message,
                "payload": a.payload,
                "created_at": a.created_at,
            }
            for a in audit_logs
        ],
    }


@router.get("/workflows/{workflow_id}/answers")
def get_workflow_answers(
    workflow_id: str,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = (
        db.query(QuestionnaireAnswer, QuestionItem)
        .join(QuestionItem, QuestionnaireAnswer.question_id == QuestionItem.id)
        .filter(QuestionnaireAnswer.workflow_id == workflow_id)
    )
    if status:
        q = q.filter(QuestionnaireAnswer.status == status)
    if search:
        like = f"%{search}%"
        q = q.filter(QuestionItem.question_text.ilike(like) | QuestionnaireAnswer.mapped_metric_key.ilike(like))

    total = q.count()
    rows = q.order_by(QuestionItem.row_index.asc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "items": [
            {
                "id": ans.id,
                "question_id": q_item.id,
                "row_index": q_item.row_index,
                "external_code": q_item.external_code,
                "question_text": q_item.question_text,
                "category": q_item.category,
                "framework_ref": q_item.framework_ref,
                "mapped_metric_key": ans.mapped_metric_key,
                "answer_value": ans.answer_value,
                "unit": ans.unit,
                "confidence": ans.confidence,
                "status": ans.status,
                "compliance_status": ans.compliance_status,
                "evidence_refs": ans.evidence_refs,
                "calculation_id": ans.calculation_id,
                "conflict_id": ans.conflict_id,
                "agent_task_id": ans.agent_task_id,
                "rationale": ans.rationale,
            }
            for ans, q_item in rows
        ],
    }


@router.get("/answers/{answer_id}/lineage")
def get_answer_lineage(answer_id: str, db: Session = Depends(get_db)):
    ans = db.get(QuestionnaireAnswer, answer_id)
    if not ans:
        raise HTTPException(status_code=404, detail="Answer not found")
    q_item = db.get(QuestionItem, ans.question_id)
    agent_exec = db.get(AgentExecution, ans.agent_task_id) if ans.agent_task_id else None
    calc = db.get(CalculationRecord, ans.calculation_id) if ans.calculation_id else None
    conflict = db.get(ConflictRecord, ans.conflict_id) if ans.conflict_id else None
    approvals = (
        db.query(ApprovalHistory)
        .filter(ApprovalHistory.entity_id.in_([x for x in [ans.id, ans.conflict_id] if x]))
        .order_by(ApprovalHistory.created_at.desc())
        .all()
    )
    extracted_sources = []
    if ans.mapped_metric_key:
        rows = (
            db.query(ExtractedMetric, Document)
            .join(Document, ExtractedMetric.document_id == Document.id)
            .filter(
                ExtractedMetric.workflow_id == ans.workflow_id,
                ExtractedMetric.metric_key == ans.mapped_metric_key,
            )
            .all()
        )
        for em, doc in rows:
            extracted_sources.append(
                {
                    "document": doc.filename,
                    "page_or_cell_ref": em.page_or_cell_ref,
                    "raw_value": em.value,
                    "raw_unit": em.unit,
                    "normalized_value": em.normalized_value,
                    "normalized_unit": em.normalized_unit,
                    "extraction_method": em.extraction_method,
                    "is_hidden_sheet": em.is_hidden_sheet,
                    "formula_text": em.formula_text,
                    "raw_snippet": em.raw_snippet,
                    "confidence": em.confidence,
                }
            )

    return {
        "question": {
            "code": q_item.external_code if q_item else "",
            "text": q_item.question_text if q_item else "",
            "framework_ref": q_item.framework_ref if q_item else "",
        },
        "answer": {
            "id": ans.id,
            "value": ans.answer_value,
            "unit": ans.unit,
            "status": ans.status,
            "compliance_status": ans.compliance_status,
            "confidence": ans.confidence,
            "rationale": ans.rationale,
            "evidence_refs": ans.evidence_refs,
        },
        "agent_task": {
            "id": agent_exec.id,
            "agent_name": agent_exec.agent_name,
            "attempt": agent_exec.attempt,
            "latency_ms": agent_exec.latency_ms,
            "started_at": agent_exec.started_at,
        }
        if agent_exec
        else None,
        "extracted_sources": extracted_sources,
        "calculation": {
            "id": calc.id,
            "formula": calc.formula,
            "emission_factor_id": calc.emission_factor_id,
            "emission_factor_source": calc.emission_factor_source,
            "steps": calc.calculation_steps,
        }
        if calc
        else None,
        "conflict": {
            "id": conflict.id,
            "type": conflict.conflict_type,
            "status": conflict.status,
            "description": conflict.description,
            "resolved_value": conflict.resolved_value,
            "resolved_by": conflict.resolved_by,
        }
        if conflict
        else None,
        "approval_history": [
            {
                "action": a.action,
                "actor": a.actor,
                "previous_value": a.previous_value,
                "new_value": a.new_value,
                "rationale": a.rationale,
                "created_at": a.created_at,
            }
            for a in approvals
        ],
    }


@router.post("/conflicts/{conflict_id}/resolve")
def resolve_conflict(
    conflict_id: str,
    payload: ConflictResolveRequest,
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead")),
    db: Session = Depends(get_db),
):
    c = db.get(ConflictRecord, conflict_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conflict not found")

    actor_name = current_user.full_name if current_user else payload.actor
    prev = f"{c.status} ({c.resolved_value or 'unresolved'})"
    c.status = payload.action
    c.resolved_value = payload.resolved_value
    c.resolved_unit = payload.resolved_unit
    c.resolution_notes = payload.resolution_notes
    c.resolved_by = actor_name
    c.resolved_at = datetime.now(timezone.utc)

    # Propagate resolved value to linked questionnaire answers
    linked_answers = db.query(QuestionnaireAnswer).filter(QuestionnaireAnswer.conflict_id == conflict_id).all()
    for ans in linked_answers:
        ans.answer_value = payload.resolved_value
        if payload.resolved_unit:
            ans.unit = payload.resolved_unit
        ans.status = "APPROVED" if payload.action == "RESOLVED" else "CONFLICT_ESCALATED"
        ans.compliance_status = "COMPLIANT" if payload.action == "RESOLVED" else "CONFLICT_ESCALATED"
        ans.rationale = f"Resolved by {actor_name}: {payload.resolution_notes}"

    db.add(
        ApprovalHistory(
            workflow_id=c.workflow_id,
            entity_type="conflict",
            entity_id=c.id,
            action=payload.action,
            actor=actor_name,
            previous_value=prev,
            new_value=f"{payload.resolved_value} {payload.resolved_unit}".strip(),
            rationale=payload.resolution_notes,
        )
    )
    db.add(
        AuditLog(
            workflow_id=c.workflow_id,
            agent_name="verification",
            event_type="CONFLICT_RESOLVED",
            entity_type="conflict",
            entity_id=c.id,
            message=f"Conflict on '{c.metric_key}' {payload.action} by {actor_name} -> {payload.resolved_value} {payload.resolved_unit}",
            payload={"notes": payload.resolution_notes, "actor_role": current_user.role if current_user else "system"},
        )
    )
    db.commit()
    return {"id": c.id, "status": c.status, "resolved_value": c.resolved_value, "updated_answers": len(linked_answers)}


@router.post("/answers/{answer_id}/approve")
def approve_answer(
    answer_id: str,
    payload: AnswerApprovalRequest,
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead")),
    db: Session = Depends(get_db),
):
    ans = db.get(QuestionnaireAnswer, answer_id)
    if not ans:
        raise HTTPException(status_code=404, detail="Answer not found")
    actor_name = current_user.full_name if current_user else payload.actor
    prev = ans.answer_value
    if payload.override_value is not None:
        ans.answer_value = payload.override_value
    ans.status = "APPROVED" if payload.action == "APPROVED" else "MISSING_DISCLOSURE"
    db.add(
        ApprovalHistory(
            workflow_id=ans.workflow_id,
            entity_type="answer",
            entity_id=ans.id,
            action=payload.action,
            actor=actor_name,
            previous_value=prev,
            new_value=ans.answer_value,
            rationale=payload.rationale,
        )
    )
    db.add(
        AuditLog(
            workflow_id=ans.workflow_id,
            agent_name="esg_mapping",
            event_type="ANSWER_APPROVED",
            entity_type="answer",
            entity_id=ans.id,
            message=f"Answer {ans.id} {payload.action} by {actor_name}",
            payload={"rationale": payload.rationale, "actor_role": current_user.role if current_user else "system"},
        )
    )
    db.commit()
    return {"id": ans.id, "status": ans.status, "answer_value": ans.answer_value}


@router.get("/benchmarks/latest")
def get_latest_benchmark():
    bench_file = DATA_DIR / "ground_truth" / "latest_benchmark_results.json"
    if not bench_file.exists():
        return {"available": False, "message": "Run scripts/run_benchmark.py to generate accuracy scores"}
    return json.loads(bench_file.read_text(encoding="utf-8"))


@router.post("/demo/load-sample-dataset")
def load_sample_dataset(
    current_user: UserAccount = Depends(require_roles("admin", "esg_lead", "analyst")),
    db: Session = Depends(get_db),
):
    """Loads the multi-format sample ESG documents and questionnaires into the DB if not already loaded."""
    sample_dir = DATA_DIR / "sample_esg_docs"
    if not sample_dir.exists():
        raise HTTPException(status_code=404, detail="Sample dataset directory not found. Run scripts/generate_sample_dataset.py")

    doc_specs = [
        ("meridian_sustainability_report_fy2025.pdf", "pdf", "Corporate Consolidated", "primary"),
        ("utility_diesel_invoice_scan.pdf", "pdf", "Pune Plant", "primary"),
        ("energy_emissions_fy2025.xlsx", "xlsx", "Corporate Consolidated", "primary"),
        ("hr_safety_governance_policy.docx", "docx", "Corporate Consolidated", "primary"),
    ]
    loaded_docs = []
    for fname, ftype, fac, tier in doc_specs:
        fpath = sample_dir / fname
        if not fpath.exists():
            continue
        content = fpath.read_bytes()
        chash = hashlib.sha256(content).hexdigest()
        existing = db.query(Document).filter(Document.content_hash == chash, Document.filename == fname).first()
        if existing:
            if db.query(ExtractedMetric).filter(ExtractedMetric.document_id == existing.id).count() == 0:
                _extract_document_into_db(existing, db)
            loaded_docs.append(existing.id)
            continue
        doc = Document(
            filename=fname,
            file_type=ftype,
            file_path=str(fpath),
            file_size_bytes=len(content),
            content_hash=chash,
            company="Meridian GreenTech Ltd.",
            period="2025",
            facility=fac,
            source_tier=tier,
            extraction_status="UPLOADED",
        )
        db.add(doc)
        db.flush()
        _extract_document_into_db(doc, db)
        loaded_docs.append(doc.id)

    loaded_qnrs = []
    for qname, title in [
        ("esg_questionnaire_50q.csv", "BRSR / GRI / IFRS S2 Core Questionnaire (50Q)"),
        ("esg_questionnaire_350q.xlsx", "Enterprise Multi-Framework Stress Questionnaire (350Q)"),
    ]:
        qpath = sample_dir / qname
        if not qpath.exists():
            continue
        existing_q = db.query(Questionnaire).filter(Questionnaire.name == title).first()
        if existing_q:
            loaded_qnrs.append({"id": existing_q.id, "name": existing_q.name, "total_questions": existing_q.total_questions})
            continue
        questions, col_mapping = parse_questionnaire_file(qpath)
        qnr = Questionnaire(
            name=title,
            framework="MULTI",
            company="Meridian GreenTech Ltd.",
            period="2025",
            total_questions=len(questions),
            column_mapping=col_mapping,
        )
        db.add(qnr)
        db.flush()
        for q in questions:
            db.add(
                QuestionItem(
                    questionnaire_id=qnr.id,
                    row_index=q["row_index"],
                    external_code=q["external_code"],
                    question_text=q["question_text"],
                    category=q["category"],
                    framework_ref=q["framework_ref"],
                    expected_unit=q["expected_unit"],
                )
            )
        loaded_qnrs.append({"id": qnr.id, "name": qnr.name, "total_questions": qnr.total_questions})

    db.commit()
    return {"document_ids": loaded_docs, "questionnaires": loaded_qnrs}

