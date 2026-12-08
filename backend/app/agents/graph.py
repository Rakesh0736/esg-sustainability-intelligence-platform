import json
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from langgraph.graph import END, START, StateGraph

from app.agents.registry import AGENT_ORDER
from app.agents.state import ESGWorkflowState
from app.db.models import (
    AgentExecution,
    AgentRegistryEntry,
    AuditLog,
    CalculationRecord,
    ComplianceFinding,
    ConflictRecord,
    Document,
    DocumentChunk,
    ExtractedMetric,
    QuestionItem,
    QuestionnaireAnswer,
    WebSource,
    Workflow,
)
from app.db.session import session_scope
from app.services.calculator import DeterministicCalculator
from app.services.compliance_engine import ComplianceEngine
from app.services.conflict_detector import ConflictDetector
from app.services.extraction import METRIC_CATALOG, UniversalDocumentExtractor
from app.services.hybrid_rag import HybridRAGEngine
from app.services.llm_gateway import LLMGateway
from app.services.questionnaire_mapper import SemanticQuestionnaireMapper
from app.services.web_research import WebResearchClient


EventCallback = Optional[Callable[[str, Dict[str, Any]], None]]


def _utcnow():
    return datetime.now(timezone.utc)


def _log_audit(
    db,
    workflow_id: str,
    agent_name: str,
    event_type: str,
    message: str,
    entity_type: str = "workflow",
    entity_id: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
):
    db.add(
        AuditLog(
            workflow_id=workflow_id,
            agent_name=agent_name,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id or workflow_id,
            message=message,
            payload=payload or {},
        )
    )


class ESGMultiAgentRunner:
    """
    Real 12-agent LangGraph orchestrator with:
    - Per-agent execution telemetry (tokens, cost, latency, retries, errors, tool calls, logs)
    - Stateful checkpointing after every agent
    - Failure injection / exception capture + clean resume from exact failed agent
    - Live event broadcasting for WebSocket/SSE UI observability
    """

    def __init__(self, on_event: EventCallback = None) -> None:
        self.on_event = on_event
        self.llm = LLMGateway()
        self.extractor = UniversalDocumentExtractor()
        self.web_client = WebResearchClient()
        self.rag_engine = HybridRAGEngine()
        self.conflict_detector = ConflictDetector()
        self.calculator = DeterministicCalculator()
        self.mapper = SemanticQuestionnaireMapper()
        self.compliance_engine = ComplianceEngine()
        self.graph = self._build_graph()

    def _emit(self, event_type: str, data: Dict[str, Any]) -> None:
        if self.on_event:
            try:
                self.on_event(event_type, data)
            except Exception:
                pass

    def _run_agent_wrapper(
        self,
        agent_name: str,
        state: ESGWorkflowState,
        fn: Callable[[ESGWorkflowState, List[str], List[Dict[str, Any]]], Dict[str, Any]],
    ) -> ESGWorkflowState:
        wf_id = state["workflow_id"]
        completed = list(state.get("completed_agents", []))
        resume_from = state.get("resume_from_agent")

        # If resuming, skip agents already completed BEFORE the failed/resume target
        if resume_from and agent_name in completed and agent_name != resume_from:
            self._emit("agent_skipped", {"workflow_id": wf_id, "agent_name": agent_name, "reason": "checkpoint_resume"})
            return state

        t0 = time.perf_counter()
        logs: List[str] = []
        tool_calls: List[Dict[str, Any]] = []

        with session_scope() as db:
            wf = db.get(Workflow, wf_id)
            if not wf:
                raise ValueError(f"Workflow {wf_id} not found")
            prev_attempts = (
                db.query(AgentExecution)
                .filter(AgentExecution.workflow_id == wf_id, AgentExecution.agent_name == agent_name)
                .count()
            )
            attempt_no = prev_attempts + 1
            exec_row = AgentExecution(
                workflow_id=wf_id,
                agent_name=agent_name,
                attempt=attempt_no,
                status="RUNNING",
                mode="deterministic",
                input_summary={
                    "company": state.get("company"),
                    "period": state.get("period"),
                    "frameworks": state.get("frameworks"),
                },
                retries=max(0, attempt_no - 1),
            )
            db.add(exec_row)
            wf.current_agent = agent_name
            wf.status = "RUNNING"
            reg = db.get(AgentRegistryEntry, agent_name)
            if reg:
                reg.status = "RUNNING"
            db.flush()
            exec_id = exec_row.id

        self._emit(
            "agent_started",
            {"workflow_id": wf_id, "agent_name": agent_name, "execution_id": exec_id, "attempt": attempt_no},
        )

        try:
            # Check failure injection hook (only fires once until cleared on resume)
            with session_scope() as db:
                wf = db.get(Workflow, wf_id)
                if wf and wf.inject_failure_agent == agent_name and not wf.failure_injected_once:
                    wf.failure_injected_once = True
                    raise RuntimeError(
                        f"Simulated transient failure in '{agent_name}' agent (network/worker timeout). "
                        f"Checkpoint preserved at '{wf.last_completed_agent or 'start'}' — ready for Resume."
                    )

            result_meta = fn(state, logs, tool_calls)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            tokens_in = int(result_meta.get("tokens_in", 0))
            tokens_out = int(result_meta.get("tokens_out", 0))
            cost_usd = float(result_meta.get("cost_usd", 0.0))
            mode = result_meta.get("mode", "deterministic")
            output_summary = result_meta.get("output_summary", {})
            state_updates = result_meta.get("state_updates", {})

            for k, v in state_updates.items():
                state[k] = v  # type: ignore[literal-required]

            if agent_name not in completed:
                completed.append(agent_name)
            state["completed_agents"] = completed
            if state.get("resume_from_agent") == agent_name:
                state["resume_from_agent"] = None

            # Persist checkpoint state (strip huge raw chunk bodies from checkpoint_state JSON if needed, keep essential refs)
            checkpoint_snapshot = {
                "completed_agents": completed,
                "questionnaire_id": state.get("questionnaire_id"),
                "document_ids": state.get("document_ids", []),
                "web_urls": state.get("web_urls", []),
                "web_queries": state.get("web_queries", []),
                "plan": state.get("plan", {}),
                "research_summary": state.get("research_summary", {}),
                "discovered_urls": state.get("discovered_urls", []),
                "scraped_sources_count": state.get("scraped_sources_count", 0),
                "rag_stats": state.get("rag_stats", {}),
                "consolidated_metrics": state.get("consolidated_metrics", {}),
                "calculations_by_key": state.get("calculations_by_key", {}),
                "mapping_stats": state.get("mapping_stats", {}),
            }

            with session_scope() as db:
                exec_row = db.get(AgentExecution, exec_id)
                if exec_row:
                    exec_row.status = "COMPLETED"
                    exec_row.mode = mode
                    exec_row.output_summary = output_summary
                    exec_row.tool_calls = tool_calls
                    exec_row.logs = logs
                    exec_row.tokens_in = tokens_in
                    exec_row.tokens_out = tokens_out
                    exec_row.cost_usd = cost_usd
                    exec_row.latency_ms = latency_ms
                    exec_row.finished_at = _utcnow()

                wf = db.get(Workflow, wf_id)
                if wf:
                    wf.last_completed_agent = agent_name
                    wf.checkpoint_state = checkpoint_snapshot
                    wf.total_tokens += tokens_in + tokens_out
                    wf.total_cost_usd = round(wf.total_cost_usd + cost_usd, 6)
                    wf.total_latency_ms = round(wf.total_latency_ms + latency_ms, 2)

                reg = db.get(AgentRegistryEntry, agent_name)
                if reg:
                    reg.status = "IDLE"
                    prev_runs = reg.total_runs
                    reg.total_runs = prev_runs + 1
                    reg.avg_latency_ms = round(((reg.avg_latency_ms * prev_runs) + latency_ms) / (prev_runs + 1), 2)

                _log_audit(
                    db,
                    wf_id,
                    agent_name,
                    "AGENT_COMPLETED",
                    f"{agent_name} completed in {latency_ms}ms (attempt {attempt_no})",
                    entity_type="agent_execution",
                    entity_id=exec_id,
                    payload=output_summary,
                )

            self._emit(
                "agent_completed",
                {
                    "workflow_id": wf_id,
                    "agent_name": agent_name,
                    "execution_id": exec_id,
                    "latency_ms": latency_ms,
                    "tokens": tokens_in + tokens_out,
                    "cost_usd": cost_usd,
                    "output_summary": output_summary,
                },
            )
            return state

        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            err_msg = str(exc)
            logs.append(f"ERROR: {err_msg}")
            logs.append(traceback.format_exc(limit=4))

            with session_scope() as db:
                exec_row = db.get(AgentExecution, exec_id)
                if exec_row:
                    exec_row.status = "FAILED"
                    exec_row.logs = logs
                    exec_row.tool_calls = tool_calls
                    exec_row.latency_ms = latency_ms
                    exec_row.error_message = err_msg
                    exec_row.finished_at = _utcnow()

                wf = db.get(Workflow, wf_id)
                if wf:
                    wf.status = "FAILED"
                    wf.current_agent = agent_name
                    wf.error_message = err_msg

                reg = db.get(AgentRegistryEntry, agent_name)
                if reg:
                    reg.status = "ERROR"
                    reg.total_runs += 1
                    reg.total_failures += 1
                    reg.last_error = err_msg

                _log_audit(
                    db,
                    wf_id,
                    agent_name,
                    "AGENT_FAILED",
                    f"{agent_name} failed: {err_msg}",
                    entity_type="agent_execution",
                    entity_id=exec_id,
                    payload={"error": err_msg},
                )

            self._emit(
                "agent_failed",
                {
                    "workflow_id": wf_id,
                    "agent_name": agent_name,
                    "execution_id": exec_id,
                    "error": err_msg,
                },
            )
            raise

    # ---------------- 12 REAL AGENT IMPLEMENTATIONS ----------------

    def _node_orchestrator(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            logs.append(f"Initialized ESG Multi-Agent DAG for {st['company']} (period {st['period']})")
            tools.append({"tool": "workflow_state_manager", "status": "ok", "stage_count": 12})
            tools.append({"tool": "checkpoint_store", "status": "ok", "resume_from": st.get("resume_from_agent")})
            return {
                "mode": "deterministic",
                "output_summary": {"initialized": True, "stage_count": 12, "frameworks": st["frameworks"]},
                "state_updates": {},
            }

        return self._run_agent_wrapper("orchestrator", state, run)

    def _node_planner(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            frameworks = st.get("frameworks") or ["BRSR", "GRI", "IFRS_S1_S2", "GHG_PROTOCOL"]
            required_metrics = [m["metric_key"] for m in METRIC_CATALOG]
            default_queries = st.get("web_queries") or [
                f"{st['company']} sustainability report {st['period']} GHG Scope 1 2 3",
                f"CEA India grid emission factor {st['period']} DEFRA",
            ]

            def fallback_plan():
                return json.dumps(
                    {
                        "target_frameworks": frameworks,
                        "required_metrics_count": len(required_metrics),
                        "research_queries": default_queries,
                        "plan_steps": [
                            {"step": i + 1, "agent": name, "goal": f"Execute {name} stage"}
                            for i, name in enumerate(AGENT_ORDER)
                        ],
                    }
                )

            llm_res = self.llm.complete(
                system_prompt="You are an ESG Sustainability Planner. Output concise JSON plan.",
                user_prompt=f"Objective: {st['objective']}\nCompany: {st['company']}\nPeriod: {st['period']}\nFrameworks: {frameworks}",
                fallback_fn=fallback_plan,
            )
            tools.append({"tool": "llm_gateway", "provider": llm_res.provider, "model": llm_res.model})
            tools.append({"tool": "framework_registry_lookup", "frameworks": frameworks})
            logs.append(f"Planned {len(AGENT_ORDER)} stages across frameworks={frameworks} using {llm_res.model}")

            plan_obj = {
                "target_frameworks": frameworks,
                "required_metrics": required_metrics,
                "research_queries": default_queries,
                "planner_notes": llm_res.text[:1000],
            }
            return {
                "mode": llm_res.mode,
                "tokens_in": llm_res.tokens_in,
                "tokens_out": llm_res.tokens_out,
                "cost_usd": llm_res.cost_usd,
                "output_summary": {
                    "target_frameworks": frameworks,
                    "required_metrics": len(required_metrics),
                    "queries": len(default_queries),
                },
                "state_updates": {"plan": plan_obj},
            }

        return self._run_agent_wrapper("planner", state, run)

    def _node_research(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            with session_scope() as db:
                doc_ids = st.get("document_ids") or []
                q = db.query(Document)
                if doc_ids:
                    q = q.filter(Document.id.in_(doc_ids))
                else:
                    q = q.filter(Document.company == st["company"])
                docs = q.all()
                internal_docs = [{"id": d.id, "filename": d.filename, "file_type": d.file_type} for d in docs]
                if not doc_ids:
                    doc_ids = [d["id"] for d in internal_docs]

            plan = st.get("plan", {})
            ext_queries = plan.get("research_queries", [])
            ext_urls = st.get("web_urls", [])
            gaps = []
            if not internal_docs:
                gaps.append("No internal documents uploaded; relying on external web discovery")
            tools.append({"tool": "document_inventory_scan", "found_documents": len(internal_docs)})
            tools.append({"tool": "gap_analyzer", "gaps_detected": len(gaps)})
            logs.append(f"Audited {len(internal_docs)} corporate documents; prepared {len(ext_queries)} queries and {len(ext_urls)} target URLs")

            return {
                "mode": "deterministic",
                "output_summary": {
                    "internal_doc_count": len(internal_docs),
                    "external_queries": ext_queries,
                    "external_urls": ext_urls,
                    "evidence_gaps": gaps,
                },
                "state_updates": {
                    "document_ids": doc_ids,
                    "research_summary": {
                        "internal_docs": internal_docs,
                        "external_queries": ext_queries,
                        "external_urls": ext_urls,
                        "evidence_gaps": gaps,
                    },
                },
            }

        return self._run_agent_wrapper("research", state, run)

    def _node_web_search(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            queries = st.get("research_summary", {}).get("external_queries", [])[:2]
            discovered: List[Dict[str, Any]] = []
            for q in queries:
                hits = self.web_client.search_web(q, max_results=3)
                discovered.extend(hits)
                tools.append({"tool": "duckduckgo_search", "query": q, "hits": len(hits)})
            logs.append(f"Executed {len(queries)} web search queries; discovered {len(discovered)} entries")
            return {
                "mode": "deterministic",
                "output_summary": {"queries_executed": len(queries), "discovered_count": len(discovered)},
                "state_updates": {"discovered_urls": discovered},
            }

        return self._run_agent_wrapper("web_search", state, run)

    def _node_web_scraping(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            explicit_urls = st.get("web_urls") or []
            discovered = [d["url"] for d in st.get("discovered_urls", []) if d.get("url")]
            target_urls = list(dict.fromkeys(explicit_urls + discovered[:2]))

            scraped_count = 0
            blocked_count = 0
            chunks_created = 0

            with session_scope() as db:
                for u in target_urls:
                    res = self.web_client.scrape_url(u, max_pages=2)
                    if res["blocked_by_robots"]:
                        blocked_count += 1
                    for pg in res["pages"]:
                        ws = WebSource(
                            workflow_id=st["workflow_id"],
                            query=st["objective"][:200],
                            url=pg["url"],
                            title=pg["title"][:500],
                            robots_allowed=pg["robots_allowed"],
                            http_status=pg["http_status"],
                            source_tier="secondary",
                            content_snippet=pg["text"][:1200],
                            published_date=pg.get("published_date"),
                        )
                        db.add(ws)
                        db.flush()
                        if pg["robots_allowed"] and pg["text"].strip():
                            scraped_count += 1
                            import hashlib

                            ch = DocumentChunk(
                                web_source_id=ws.id,
                                source_label=f"Web: {pg['title'][:80]} ({pg['url'][:60]})",
                                source_tier="secondary",
                                company=st["company"],
                                period=st["period"],
                                facility="External Web",
                                page_or_cell_ref=pg["url"][:120],
                                text=pg["text"][:6000],
                                content_hash=hashlib.sha256(pg["text"].strip().lower().encode("utf-8")).hexdigest()[:32],
                            )
                            db.add(ch)
                            chunks_created += 1
                    tools.append({"tool": "httpx_scraper", "url": u, "robots_blocked": res["blocked_by_robots"]})

            logs.append(f"Scraped {scraped_count} pages ({blocked_count} blocked by robots.txt), created {chunks_created} secondary chunks")
            return {
                "mode": "deterministic",
                "output_summary": {
                    "scraped_count": scraped_count,
                    "blocked_by_robots": blocked_count,
                    "chunks_created": chunks_created,
                },
                "state_updates": {"scraped_sources_count": scraped_count},
            }

        return self._run_agent_wrapper("web_scraping", state, run)

    def _node_document_extraction(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            doc_ids = st.get("document_ids") or []
            extracted_raw: List[Dict[str, Any]] = []
            ocr_pages = 0
            hidden_sheets = 0
            chunks_added = 0

            with session_scope() as db:
                if doc_ids:
                    docs = db.query(Document).filter(Document.id.in_(doc_ids)).all()
                else:
                    docs = db.query(Document).all()

                for doc in docs:
                    fpath = Path(doc.file_path)
                    if not fpath.exists():
                        logs.append(f"WARNING: File missing on disk: {fpath}")
                        continue

                    # Clear prior chunks for doc and prior metrics for THIS workflow
                    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
                    db.query(ExtractedMetric).filter(
                        ExtractedMetric.document_id == doc.id,
                        ExtractedMetric.workflow_id == st["workflow_id"],
                    ).delete()

                    res = self.extractor.extract_file(
                        fpath,
                        company=doc.company,
                        period=doc.period,
                        facility=doc.facility,
                        source_tier=doc.source_tier,
                    )
                    ocr_pages += res["stats"].get("ocr_pages_processed", 0)
                    hidden_sheets += res["stats"].get("hidden_sheets_inspected", 0)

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
                        chunks_added += 1

                    for m in res["metrics"]:
                        em = ExtractedMetric(
                            document_id=doc.id,
                            workflow_id=st["workflow_id"],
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
                        db.add(em)
                        db.flush()
                        m_copy = dict(m)
                        m_copy["id"] = em.id
                        m_copy["document_id"] = doc.id
                        m_copy["source_label"] = doc.filename
                        extracted_raw.append(m_copy)

                    doc.extraction_status = "EXTRACTED"
                    doc.metadata_json = res["stats"]
                    tools.append(
                        {
                            "tool": f"extractor:{doc.file_type}",
                            "filename": doc.filename,
                            "metrics": len(res["metrics"]),
                            "stats": res["stats"],
                        }
                    )

            logs.append(
                f"Extracted {len(extracted_raw)} normalized ESG metrics across {len(doc_ids)} documents "
                f"(OCR pages={ocr_pages}, hidden sheets={hidden_sheets})"
            )
            return {
                "mode": "deterministic",
                "output_summary": {
                    "documents_processed": len(doc_ids),
                    "metrics_extracted": len(extracted_raw),
                    "chunks_indexed": chunks_added,
                    "ocr_pages_processed": ocr_pages,
                    "hidden_sheets_inspected": hidden_sheets,
                },
                "state_updates": {"extracted_metrics_raw": extracted_raw},
            }

        return self._run_agent_wrapper("document_extraction", state, run)

    def _node_rag(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            with session_scope() as db:
                doc_ids = st.get("document_ids") or []
                all_chunks = (
                    db.query(DocumentChunk)
                    .filter(
                        (DocumentChunk.document_id.in_(doc_ids) if doc_ids else True)
                        | (DocumentChunk.web_source_id.isnot(None))
                    )
                    .all()
                )
                chunk_dicts = [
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
                    }
                    for c in all_chunks
                ]

                deduped = self.rag_engine.deduplicate_chunks(chunk_dicts)
                dup_count = 0
                for d in deduped:
                    if d["is_duplicate"]:
                        dup_count += 1
                        row = db.get(DocumentChunk, d["id"])
                        if row:
                            row.is_duplicate = True
                            row.duplicate_of_id = d["duplicate_of_id"]

            probe_queries = [
                "Scope 1 Scope 2 electricity diesel natural gas emissions",
                "Water withdrawal recycling waste diverted landfill",
                "LTIFR fatalities gender diversity board independence whistleblower",
            ]
            primary_hits = 0
            secondary_hits = 0
            for pq in probe_queries:
                res = self.rag_engine.search(pq, deduped, period=st["period"], company=st["company"], top_k=4)
                primary_hits += len(res["primary_results"])
                secondary_hits += len(res["secondary_results"])

            tools.append({"tool": "bm25_retriever", "corpus_size": len(deduped)})
            tools.append({"tool": "jaccard_deduplicator", "duplicates_suppressed": dup_count})
            logs.append(
                f"Indexed {len(deduped)} chunks; suppressed {dup_count} duplicate chunks; "
                f"probe hits: primary={primary_hits}, secondary={secondary_hits}"
            )
            rag_stats = {
                "queries_run": len(probe_queries),
                "primary_hits": primary_hits,
                "secondary_hits": secondary_hits,
                "duplicates_suppressed": dup_count,
            }
            return {
                "mode": "deterministic",
                "output_summary": rag_stats,
                "state_updates": {"rag_chunks": deduped, "rag_stats": rag_stats},
            }

        return self._run_agent_wrapper("rag", state, run)

    def _node_verification(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            raw_metrics = st.get("extracted_metrics_raw") or []
            if not raw_metrics:
                with session_scope() as db:
                    rows = db.query(ExtractedMetric).filter(ExtractedMetric.workflow_id == st["workflow_id"]).all()
                    for r in rows:
                        doc = db.get(Document, r.document_id)
                        raw_metrics.append(
                            {
                                "id": r.id,
                                "document_id": r.document_id,
                                "source_label": doc.filename if doc else r.document_id,
                                "metric_key": r.metric_key,
                                "value": r.value,
                                "unit": r.unit,
                                "normalized_value": r.normalized_value,
                                "normalized_unit": r.normalized_unit,
                                "year": r.year,
                                "facility": r.facility,
                                "boundary": r.boundary,
                                "is_estimated": r.is_estimated,
                                "is_hidden_sheet": r.is_hidden_sheet,
                                "page_or_cell_ref": r.page_or_cell_ref,
                                "source_tier": r.source_tier,
                                "confidence": r.confidence,
                            }
                        )

            res = self.conflict_detector.detect_conflicts(raw_metrics, target_period=st["period"])
            conflicts = res["conflicts"]
            consolidated = res["consolidated_metrics"]

            with session_scope() as db:
                db.query(ConflictRecord).filter(ConflictRecord.workflow_id == st["workflow_id"]).delete()
                for c in conflicts:
                    cr = ConflictRecord(
                        workflow_id=st["workflow_id"],
                        metric_key=c["metric_key"],
                        conflict_type=c["conflict_type"],
                        severity=c["severity"],
                        description=c["description"],
                        candidates=c["candidates"],
                        status="OPEN",
                    )
                    db.add(cr)
                    db.flush()
                    c["id"] = cr.id
                    if c["metric_key"] in consolidated:
                        consolidated[c["metric_key"]]["conflict_id"] = cr.id

            tools.append({"tool": "conflict_detector", "conflicts_found": len(conflicts)})
            logs.append(f"Verified {len(consolidated)} metric keys; escalated {len(conflicts)} conflicts")
            return {
                "mode": "deterministic",
                "output_summary": {
                    "conflicts_detected": len(conflicts),
                    "verified_metrics": sum(1 for v in consolidated.values() if not v.get("has_conflict")),
                    "escalated_metrics": len(conflicts),
                },
                "state_updates": {"conflicts": conflicts, "consolidated_metrics": consolidated},
            }

        return self._run_agent_wrapper("verification", state, run)

    def _node_calculation(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            consolidated = st.get("consolidated_metrics") or {}
            region = (st.get("applicability_profile") or {}).get("region", "IN")
            calcs = self.calculator.compute_portfolio(consolidated, region=region)
            calcs_by_key: Dict[str, Dict[str, Any]] = {}

            with session_scope() as db:
                db.query(CalculationRecord).filter(CalculationRecord.workflow_id == st["workflow_id"]).delete()
                for c in calcs:
                    rec = CalculationRecord(
                        workflow_id=st["workflow_id"],
                        metric_key=c["metric_key"],
                        scope=c["scope"],
                        formula=c["formula"],
                        inputs_json=c["inputs"],
                        emission_factor_id=c["emission_factor_id"],
                        emission_factor_version=c["emission_factor_version"],
                        emission_factor_source=c["emission_factor_source"],
                        result_value=c["result_value"],
                        result_unit=c["result_unit"],
                        calculation_steps=c["calculation_steps"],
                    )
                    db.add(rec)
                    db.flush()
                    c_copy = dict(c)
                    c_copy["id"] = rec.id
                    calcs_by_key[c["metric_key"]] = c_copy
                    # Feed calculated outputs back into consolidated pool for compliance & mapping
                    consolidated[c["metric_key"]] = {
                        "value": c["result_value"],
                        "unit": c["result_unit"],
                        "sources": [f"Deterministic Calc ({c['emission_factor_id']} v{c['emission_factor_version']})"],
                        "has_conflict": False,
                    }

            tools.append({"tool": "deterministic_ghg_calculator", "calculations": len(calcs), "factor_version": self.calculator.registry_version})
            s1 = calcs_by_key.get("scope_1_tco2e", {}).get("result_value", 0.0)
            s2_loc = calcs_by_key.get("scope_2_location_tco2e", {}).get("result_value", 0.0)
            s2_mkt = calcs_by_key.get("scope_2_market_tco2e", {}).get("result_value", 0.0)
            s3 = calcs_by_key.get("scope_3_tco2e", {}).get("result_value", 0.0)
            logs.append(f"Computed {len(calcs)} deterministic metrics: S1={s1}, S2(loc)={s2_loc}, S2(mkt)={s2_mkt}, S3={s3} tCO2e")

            return {
                "mode": "deterministic",
                "output_summary": {
                    "calculations_performed": len(calcs),
                    "scope_1_tco2e": s1,
                    "scope_2_location_tco2e": s2_loc,
                    "scope_2_market_tco2e": s2_mkt,
                    "scope_3_tco2e": s3,
                },
                "state_updates": {
                    "calculations": calcs,
                    "calculations_by_key": calcs_by_key,
                    "consolidated_metrics": consolidated,
                },
            }

        return self._run_agent_wrapper("calculation", state, run)

    def _node_esg_mapping(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            qid = st.get("questionnaire_id")
            if not qid:
                logs.append("No questionnaire attached to workflow; skipping batch auto-fill")
                return {
                    "mode": "deterministic",
                    "output_summary": {"questionnaire_id": None, "questions_mapped": 0, "avg_confidence": 0.0},
                    "state_updates": {"mapping_stats": {"questions_mapped": 0}},
                }

            with session_scope() as db:
                q_rows = (
                    db.query(QuestionItem)
                    .filter(QuestionItem.questionnaire_id == qid)
                    .order_by(QuestionItem.row_index.asc())
                    .all()
                )
                questions = [
                    {
                        "id": q.id,
                        "row_index": q.row_index,
                        "external_code": q.external_code,
                        "question_text": q.question_text,
                        "category": q.category,
                        "framework_ref": q.framework_ref,
                        "expected_unit": q.expected_unit,
                    }
                    for q in q_rows
                ]

                exec_row = (
                    db.query(AgentExecution)
                    .filter(AgentExecution.workflow_id == st["workflow_id"], AgentExecution.agent_name == "esg_mapping")
                    .order_by(AgentExecution.started_at.desc())
                    .first()
                )
                agent_task_id = exec_row.id if exec_row else "esg_mapping"

                answers = self.mapper.map_questions_batch(
                    questions=questions,
                    metrics_pool=st.get("consolidated_metrics") or {},
                    calculations_by_key=st.get("calculations_by_key") or {},
                    rag_engine=self.rag_engine,
                    chunks=st.get("rag_chunks") or [],
                    period=st["period"],
                    company=st["company"],
                    agent_task_id=agent_task_id,
                )

                db.query(QuestionnaireAnswer).filter(
                    QuestionnaireAnswer.workflow_id == st["workflow_id"],
                    QuestionnaireAnswer.questionnaire_id == qid,
                ).delete()
                for a in answers:
                    db.add(
                        QuestionnaireAnswer(
                            workflow_id=st["workflow_id"],
                            questionnaire_id=qid,
                            question_id=a["question_id"],
                            mapped_metric_key=a["mapped_metric_key"],
                            answer_value=a["answer_value"],
                            unit=a["unit"],
                            confidence=a["confidence"],
                            status=a["status"],
                            evidence_refs=a["evidence_refs"],
                            calculation_id=a["calculation_id"],
                            conflict_id=a["conflict_id"],
                            compliance_status=a["compliance_status"],
                            agent_task_id=a["agent_task_id"],
                            rationale=a["rationale"],
                        )
                    )

            avg_conf = round(sum(a["confidence"] for a in answers) / max(1, len(answers)), 3)
            answered_cnt = sum(1 for a in answers if a["status"] == "ANSWERED")
            tools.append({"tool": "semantic_question_mapper", "questions": len(questions), "answered": answered_cnt})
            logs.append(f"Auto-filled {len(answers)} questions ({answered_cnt} answered, avg confidence={avg_conf})")
            stats = {"questionnaire_id": qid, "questions_mapped": len(answers), "answered": answered_cnt, "avg_confidence": avg_conf}
            return {
                "mode": "local_nlp",
                "output_summary": stats,
                "state_updates": {"mapping_stats": stats},
            }

        return self._run_agent_wrapper("esg_mapping", state, run)

    def _node_compliance(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            findings = self.compliance_engine.evaluate(
                frameworks=st.get("frameworks") or ["BRSR", "GRI"],
                available_metrics=st.get("consolidated_metrics") or {},
                profile=st.get("applicability_profile") or {},
            )
            with session_scope() as db:
                db.query(ComplianceFinding).filter(ComplianceFinding.workflow_id == st["workflow_id"]).delete()
                for f in findings:
                    db.add(
                        ComplianceFinding(
                            workflow_id=st["workflow_id"],
                            framework=f["framework"],
                            requirement_code=f["requirement_code"],
                            title=f["title"],
                            pillar=f["pillar"],
                            applicable=f["applicable"],
                            material=f["material"],
                            status=f["status"],
                            finding_detail=f["finding_detail"],
                            missing_metrics=f["missing_metrics"],
                            evidence_refs=f["evidence_refs"],
                        )
                    )

            counts = {
                "findings_total": len(findings),
                "compliant": sum(1 for f in findings if f["status"] == "COMPLIANT"),
                "partial": sum(1 for f in findings if f["status"] == "PARTIAL"),
                "missing_disclosure": sum(1 for f in findings if f["status"] == "MISSING_DISCLOSURE"),
                "non_compliance_finding": sum(1 for f in findings if f["status"] == "NON_COMPLIANCE_FINDING"),
                "conflict_escalated": sum(1 for f in findings if f["status"] == "CONFLICT_ESCALATED"),
                "not_applicable": sum(1 for f in findings if f["status"] == "NOT_APPLICABLE"),
            }
            tools.append({"tool": "framework_rule_engine", "counts": counts})
            logs.append(f"Compliance evaluation: {counts}")
            return {
                "mode": "deterministic",
                "output_summary": counts,
                "state_updates": {"compliance_findings": findings},
            }

        return self._run_agent_wrapper("compliance", state, run)

    def _node_report_generation(self, state: ESGWorkflowState) -> ESGWorkflowState:
        def run(st, logs, tools):
            calcs = st.get("calculations_by_key") or {}
            conflicts = st.get("conflicts") or []
            findings = st.get("compliance_findings") or []
            consolidated = st.get("consolidated_metrics") or {}
            mapping_stats = st.get("mapping_stats") or {}

            s1 = calcs.get("scope_1_tco2e", {}).get("result_value", "N/A")
            s2_loc = calcs.get("scope_2_location_tco2e", {}).get("result_value", "N/A")
            s2_mkt = calcs.get("scope_2_market_tco2e", {}).get("result_value", "N/A")
            s3 = calcs.get("scope_3_tco2e", {}).get("result_value", "N/A")

            def fallback_exec_summary():
                return (
                    f"Autonomous ESG Intelligence assessment for {st['company']} (FY{st['period']}) "
                    f"evaluated {', '.join(st['frameworks'])}. Deterministic GHG totals: "
                    f"Scope 1 = {s1} tCO2e, Scope 2 (Location) = {s2_loc} tCO2e, "
                    f"Scope 2 (Market) = {s2_mkt} tCO2e, Scope 3 = {s3} tCO2e. "
                    f"Detected {len(conflicts)} data conflicts requiring human verification and evaluated "
                    f"{len(findings)} compliance requirements."
                )

            llm_res = self.llm.complete(
                system_prompt="Write a concise 3-sentence executive ESG assurance summary using only the provided verified figures.",
                user_prompt=fallback_exec_summary(),
                fallback_fn=fallback_exec_summary,
            )

            lines = [
                f"# ESG Sustainability Intelligence Report — {st['company']} (FY{st['period']})",
                "",
                "## Executive Summary",
                llm_res.text,
                "",
                "## Deterministic GHG Inventory (tCO2e)",
                "| Scope / KPI | Value | Unit | Emission Factor / Method |",
                "|---|---:|---|---|",
            ]
            for k, c in calcs.items():
                lines.append(
                    f"| {k} | {c['result_value']} | {c['result_unit']} | {c['emission_factor_id']} (v{c['emission_factor_version']}) |"
                )

            lines.extend(["", "## Escalated Conflicts (Human Review Required)"])
            if not conflicts:
                lines.append("- No unresolved data conflicts detected.")
            else:
                for c in conflicts:
                    lines.append(f"- **{c['metric_key']}** (`{c['conflict_type']}` / {c['severity']}): {c['description']}")

            lines.extend(["", "## Compliance Matrix (Missing Disclosure vs Non-Compliance)"])
            lines.append("| Framework | Code | Pillar | Status | Detail |")
            lines.append("|---|---|---|---|---|")
            for f in findings:
                lines.append(f"| {f['framework']} | {f['requirement_code']} | {f['pillar']} | **{f['status']}** | {f['finding_detail']} |")

            lines.extend(["", "## Verified Metric Provenance"])
            for mk, mv in consolidated.items():
                if not mv.get("has_conflict"):
                    srcs = "; ".join(mv.get("sources", [])[:3])
                    lines.append(f"- `{mk}` = **{mv.get('value')} {mv.get('unit', '')}** — Sources: {srcs}")

            md = "\n".join(lines)
            report_json = {
                "company": st["company"],
                "period": st["period"],
                "frameworks": st["frameworks"],
                "executive_summary": llm_res.text,
                "ghg_inventory": {k: {"value": v["result_value"], "unit": v["result_unit"]} for k, v in calcs.items()},
                "conflicts_count": len(conflicts),
                "compliance_summary": {
                    "total": len(findings),
                    "compliant": sum(1 for f in findings if f["status"] == "COMPLIANT"),
                    "missing_disclosure": sum(1 for f in findings if f["status"] == "MISSING_DISCLOSURE"),
                    "non_compliance": sum(1 for f in findings if f["status"] == "NON_COMPLIANCE_FINDING"),
                },
                "questionnaire_mapping": mapping_stats,
            }

            with session_scope() as db:
                wf = db.get(Workflow, st["workflow_id"])
                if wf:
                    wf.report_markdown = md
                    wf.report_json = report_json
                    wf.status = "COMPLETED"
                    wf.current_agent = None
                    wf.error_message = None
                    wf.completed_at = _utcnow()

            tools.append({"tool": "markdown_report_compiler", "length": len(md)})
            logs.append(f"Generated final ESG audit report ({len(md)} chars)")
            return {
                "mode": llm_res.mode,
                "tokens_in": llm_res.tokens_in,
                "tokens_out": llm_res.tokens_out,
                "cost_usd": llm_res.cost_usd,
                "output_summary": {
                    "report_title": f"ESG Report {st['company']} FY{st['period']}",
                    "markdown_length": len(md),
                    "citations_count": sum(len(v.get("sources", [])) for v in consolidated.values()),
                    "audit_lineage_complete": True,
                },
                "state_updates": {"report_markdown": md, "report_json": report_json},
            }

        return self._run_agent_wrapper("report_generation", state, run)

    def _build_graph(self):
        builder = StateGraph(ESGWorkflowState)
        node_map = {
            "orchestrator": self._node_orchestrator,
            "planner": self._node_planner,
            "research": self._node_research,
            "web_search": self._node_web_search,
            "web_scraping": self._node_web_scraping,
            "document_extraction": self._node_document_extraction,
            "rag": self._node_rag,
            "verification": self._node_verification,
            "calculation": self._node_calculation,
            "esg_mapping": self._node_esg_mapping,
            "compliance": self._node_compliance,
            "report_generation": self._node_report_generation,
        }
        for name, fn in node_map.items():
            builder.add_node(name, fn)

        builder.add_edge(START, "orchestrator")
        for i in range(len(AGENT_ORDER) - 1):
            builder.add_edge(AGENT_ORDER[i], AGENT_ORDER[i + 1])
        builder.add_edge(AGENT_ORDER[-1], END)
        return builder.compile()

    def run_workflow(self, initial_state: ESGWorkflowState) -> ESGWorkflowState:
        wf_id = initial_state["workflow_id"]
        self._emit("workflow_started", {"workflow_id": wf_id})
        try:
            final_state = self.graph.invoke(initial_state)
            self._emit("workflow_completed", {"workflow_id": wf_id})
            return final_state
        except Exception as exc:
            self._emit("workflow_failed", {"workflow_id": wf_id, "error": str(exc)})
            raise
