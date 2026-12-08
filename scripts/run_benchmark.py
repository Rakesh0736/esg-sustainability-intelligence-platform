"""
Runs the full 12-agent ESG platform end-to-end against the ground-truth benchmark set
and a 350-question enterprise stress test, reporting real measured accuracy scores:
- Extraction Accuracy
- Auto-Fill Accuracy
- Evidence Coverage
- Validation Pass Rate
- Stress-Test Latency & Throughput
"""

import json
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.agents.graph import ESGMultiAgentRunner
from app.agents.registry import sync_agent_registry
from app.db.models import (
    CalculationRecord,
    ComplianceFinding,
    ConflictRecord,
    Document,
    ExtractedMetric,
    QuestionItem,
    Questionnaire,
    QuestionnaireAnswer,
    Workflow,
)
from app.db.session import init_db, session_scope
from app.services.questionnaire_mapper import parse_questionnaire_file


SAMPLE_DIR = BASE_DIR / "data" / "sample_esg_docs"
GT_PATH = BASE_DIR / "data" / "ground_truth" / "benchmark_set.json"
OUT_PATH = BASE_DIR / "data" / "ground_truth" / "latest_benchmark_results.json"


def register_docs_and_qnrs():
    import hashlib

    doc_specs = [
        ("meridian_sustainability_report_fy2025.pdf", "pdf", "Corporate Consolidated", "primary"),
        ("utility_diesel_invoice_scan.pdf", "pdf", "Pune Plant", "primary"),
        ("energy_emissions_fy2025.xlsx", "xlsx", "Corporate Consolidated", "primary"),
        ("hr_safety_governance_policy.docx", "docx", "Corporate Consolidated", "primary"),
    ]
    doc_ids = []
    with session_scope() as db:
        sync_agent_registry(db)
        for fname, ftype, fac, tier in doc_specs:
            fpath = SAMPLE_DIR / fname
            content = fpath.read_bytes()
            chash = hashlib.sha256(content).hexdigest()
            existing = db.query(Document).filter(Document.content_hash == chash, Document.filename == fname).first()
            if existing:
                doc_ids.append(existing.id)
                continue
            d = Document(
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
            db.add(d)
            db.flush()
            doc_ids.append(d.id)

        q_ids = {}
        for fname, title in [
            ("esg_questionnaire_50q.csv", "Benchmark 50Q"),
            ("esg_questionnaire_350q.xlsx", "Stress Test 350Q"),
        ]:
            qpath = SAMPLE_DIR / fname
            existing_q = db.query(Questionnaire).filter(Questionnaire.name == title).first()
            if existing_q:
                q_ids[fname] = existing_q.id
                continue
            questions, col_map = parse_questionnaire_file(qpath)
            qnr = Questionnaire(
                name=title,
                framework="MULTI",
                company="Meridian GreenTech Ltd.",
                period="2025",
                total_questions=len(questions),
                column_mapping=col_map,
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
            q_ids[fname] = qnr.id
    return doc_ids, q_ids


def run_single_workflow(title: str, doc_ids, qnr_id: str, inject_fail: str | None = None):
    with session_scope() as db:
        wf = Workflow(
            title=title,
            objective="Extract all ESG metrics, calculate Scope 1/2/3 GHG emissions, detect conflicts, and auto-fill questionnaire.",
            company="Meridian GreenTech Ltd.",
            period="2025",
            frameworks=["BRSR", "GRI", "IFRS_S1_S2", "ESRS", "GHG_PROTOCOL"],
            applicability_profile={
                "employees": 1450,
                "listed_or_large": True,
                "eu_nexus_or_global_scope": True,
                "material_topics": ["energy", "water", "emissions", "waste", "safety", "diversity", "governance", "supply_chain", "climate"],
                "region": "IN",
            },
            inject_failure_agent=inject_fail,
            status="PENDING",
            checkpoint_state={"questionnaire_id": qnr_id, "document_ids": doc_ids},
        )
        db.add(wf)
        db.flush()
        wf_id = wf.id

    runner = ESGMultiAgentRunner()
    state = {
        "workflow_id": wf_id,
        "objective": "Full ESG benchmark & compliance assessment",
        "company": "Meridian GreenTech Ltd.",
        "period": "2025",
        "frameworks": ["BRSR", "GRI", "IFRS_S1_S2", "ESRS", "GHG_PROTOCOL"],
        "questionnaire_id": qnr_id,
        "document_ids": doc_ids,
        "web_urls": [],
        "web_queries": [],
        "applicability_profile": {
            "employees": 1450,
            "listed_or_large": True,
            "eu_nexus_or_global_scope": True,
            "material_topics": ["energy", "water", "emissions", "waste", "safety", "diversity", "governance", "supply_chain", "climate"],
            "region": "IN",
        },
        "completed_agents": [],
    }
    t0 = time.perf_counter()
    runner.run_workflow(state)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return wf_id, elapsed_ms


def evaluate_results(wf_50_id: str, elapsed_50_ms: float, wf_350_id: str, elapsed_350_ms: float):
    gt = json.loads(GT_PATH.read_text(encoding="utf-8"))

    with session_scope() as db:
        # 1. Extraction Accuracy
        ext_rows = db.query(ExtractedMetric).filter(ExtractedMetric.workflow_id == wf_50_id).all()
        ext_by_key = {}
        for r in ext_rows:
            if not r.is_hidden_sheet:
                ext_by_key.setdefault(r.metric_key, []).append(r)

        expected_ext = gt["expected_extractions"]
        ext_correct = 0
        for mk, exp in expected_ext.items():
            candidates = ext_by_key.get(mk, [])
            matched = any(
                c.normalized_value is not None and abs(float(c.normalized_value) - float(exp["value"])) <= max(0.05, 0.01 * float(exp["value"]))
                for c in candidates
            )
            if matched:
                ext_correct += 1
        extraction_accuracy = round((ext_correct / len(expected_ext)) * 100.0, 2)

        # 2. Auto-Fill Accuracy (50Q) & Evidence Coverage
        ans_50 = (
            db.query(QuestionnaireAnswer, QuestionItem)
            .join(QuestionItem, QuestionnaireAnswer.question_id == QuestionItem.id)
            .filter(QuestionnaireAnswer.workflow_id == wf_50_id)
            .all()
        )
        ans_by_code = {q.external_code: a for a, q in ans_50}
        gt_q50 = gt["expected_questionnaire_50q"]

        autofill_correct = 0
        evidence_covered = 0
        for item in gt_q50:
            a = ans_by_code.get(item["external_code"])
            if not a:
                continue
            if a.evidence_refs:
                evidence_covered += 1

            exp_out = item["expected_outcome"]
            if exp_out == "MISSING_DISCLOSURE":
                if a.status == "MISSING_DISCLOSURE":
                    autofill_correct += 1
            elif exp_out == "CONFLICT_ESCALATED":
                if a.status == "CONFLICT_ESCALATED":
                    autofill_correct += 1
            elif exp_out == "MISSING_OR_CONFLICT":
                if a.status in ("MISSING_DISCLOSURE", "CONFLICT_ESCALATED"):
                    autofill_correct += 1
            elif exp_out == "TEXT":
                if a.status == "ANSWERED" and len(a.answer_value) > 5:
                    autofill_correct += 1
            else:
                try:
                    if abs(float(a.answer_value) - float(exp_out)) <= max(0.05, 0.02 * float(exp_out)):
                        autofill_correct += 1
                except Exception:
                    pass

        autofill_accuracy = round((autofill_correct / len(gt_q50)) * 100.0, 2)
        # Evidence coverage among answered/escalated items
        non_missing = [a for a, _ in ans_50 if a.status in ("ANSWERED", "CONFLICT_ESCALATED", "APPROVED")]
        ev_pct = round((sum(1 for a in non_missing if len(a.evidence_refs) > 0) / max(1, len(non_missing))) * 100.0, 2)

        # 3. Validation Pass Rate (conflicts detected, deterministic calcs present, compliance separation)
        conflicts = db.query(ConflictRecord).filter(ConflictRecord.workflow_id == wf_50_id).all()
        detected_conflict_keys = {c.metric_key for c in conflicts}
        calcs = db.query(CalculationRecord).filter(CalculationRecord.workflow_id == wf_50_id).all()
        findings = db.query(ComplianceFinding).filter(ComplianceFinding.workflow_id == wf_50_id).all()

        checks = [
            all(k in detected_conflict_keys for k in gt["expected_conflicts"]),
            any(c.metric_key == "scope_1_tco2e" for c in calcs),
            any(c.metric_key == "scope_2_location_tco2e" for c in calcs),
            any(c.metric_key == "scope_2_market_tco2e" for c in calcs),
            any(c.metric_key == "scope_3_tco2e" for c in calcs),
            any(f.status == "COMPLIANT" for f in findings),
            any(f.status == "CONFLICT_ESCALATED" for f in findings),
        ]
        validation_pass_rate = round((sum(1 for x in checks if x) / len(checks)) * 100.0, 2)

        # 4. 350-Question Stress Test stats
        ans_350 = db.query(QuestionnaireAnswer).filter(QuestionnaireAnswer.workflow_id == wf_350_id).all()
        answered_350 = sum(1 for a in ans_350 if a.status == "ANSWERED")
        escalated_350 = sum(1 for a in ans_350 if a.status == "CONFLICT_ESCALATED")
        missing_350 = sum(1 for a in ans_350 if a.status == "MISSING_DISCLOSURE")

    summary = {
        "available": True,
        "dataset": "Meridian GreenTech Ltd. FY2025 (Digital PDF + Scanned OCR PDF + Multi-Sheet Excel w/ Hidden Sheet & Formulas + DOCX)",
        "extraction_accuracy_pct": extraction_accuracy,
        "extraction_matched": f"{ext_correct}/{len(expected_ext)}",
        "autofill_accuracy_pct": autofill_accuracy,
        "autofill_matched": f"{autofill_correct}/{len(gt_q50)}",
        "evidence_coverage_pct": ev_pct,
        "validation_pass_rate_pct": validation_pass_rate,
        "validation_checks_passed": f"{sum(1 for x in checks if x)}/{len(checks)}",
        "conflicts_detected": sorted(detected_conflict_keys),
        "benchmark_50q_latency_ms": elapsed_50_ms,
        "stress_test_350q": {
            "total_questions": len(ans_350),
            "answered": answered_350,
            "conflict_escalated": escalated_350,
            "missing_disclosure": missing_350,
            "total_pipeline_latency_ms": elapsed_350_ms,
        },
    }
    OUT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main():
    init_db()
    doc_ids, q_ids = register_docs_and_qnrs()
    wf_50_id, t50 = run_single_workflow("Benchmark Evaluation (50Q)", doc_ids, q_ids["esg_questionnaire_50q.csv"])
    wf_350_id, t350 = run_single_workflow("Enterprise Stress Test (350Q)", doc_ids, q_ids["esg_questionnaire_350q.xlsx"])
    evaluate_results(wf_50_id, t50, wf_350_id, t350)


if __name__ == "__main__":
    main()
