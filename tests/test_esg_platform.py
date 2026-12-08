import sys
from pathlib import Path
import pytest

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR / "backend"))

from fastapi import HTTPException
from app.api.routes import (
    create_and_run_workflow,
    get_answer_lineage,
    get_workflow_answers,
    get_workflow_detail,
    list_agents,
    load_sample_dataset,
    login,
    resolve_conflict,
    resume_workflow,
    update_profile,
)
from app.db.models import UserAccount
from app.db.session import SessionLocal, init_db
from app.schemas.contracts import ConflictResolveRequest, LoginRequest, ProfileUpdateRequest, WorkflowCreateRequest
from app.services.auth import get_current_user, require_roles, seed_default_users
from app.services.calculator import DeterministicCalculator, convert_unit
from app.services.compliance_engine import ComplianceEngine
from app.services.extraction import UniversalDocumentExtractor
from app.services.hybrid_rag import HybridRAGEngine
from app.services.questionnaire_mapper import parse_questionnaire_file


SAMPLE_DIR = BASE_DIR / "data" / "sample_esg_docs"


def test_deterministic_unit_conversions_and_ghg_calcs():
    val_mwh, u, _ = convert_unit(2500, "kWh", "MWh")
    assert val_mwh == pytest.approx(2.5)
    assert u == "MWh"

    calc = DeterministicCalculator()
    res = calc.compute_portfolio(
        {
            "diesel_liters": {"value": 10000, "unit": "liters", "sources": ["invoice.pdf"]},
            "electricity_purchased_mwh": {"value": 1000, "unit": "MWh", "sources": ["bill.pdf"]},
            "renewable_electricity_mwh": {"value": 400, "unit": "MWh", "sources": ["ppa.pdf"]},
            "total_employees": {"value": 100, "unit": "employees", "sources": ["hr.docx"]},
        },
        region="IN",
    )
    by_key = {r["metric_key"]: r for r in res}
    assert by_key["scope_1_tco2e"]["result_value"] == pytest.approx(26.844, rel=1e-3)
    assert by_key["scope_2_location_tco2e"]["result_value"] == pytest.approx(727.0, rel=1e-3)
    # Market-based: (1000 - 400) * 0.785 = 471.0 tCO2e
    assert by_key["scope_2_market_tco2e"]["result_value"] == pytest.approx(471.0, rel=1e-3)
    assert by_key["renewable_energy_pct"]["result_value"] == pytest.approx(40.0)


def test_universal_extractor_pdf_ocr_excel_hidden_docx():
    ext = UniversalDocumentExtractor()

    # 1. Digital PDF
    pdf_res = ext.extract_file(SAMPLE_DIR / "meridian_sustainability_report_fy2025.pdf")
    pdf_keys = {m["metric_key"]: m["normalized_value"] for m in pdf_res["metrics"]}
    assert pdf_keys["electricity_purchased_mwh"] == 18450.0
    assert pdf_keys["renewable_electricity_mwh"] == 6240.0
    assert pdf_keys["total_employees"] == 1450.0

    # 2. Scanned image-only PDF via RapidOCR
    ocr_res = ext.extract_file(SAMPLE_DIR / "utility_diesel_invoice_scan.pdf")
    assert ocr_res["stats"]["ocr_pages_processed"] >= 1
    ocr_keys = {m["metric_key"]: m["normalized_value"] for m in ocr_res["metrics"]}
    assert ocr_keys["diesel_liters"] == 82500.0
    assert ocr_keys["refrigerant_r410a_kg"] == 45.0

    # 3. Multi-sheet Excel with merged cells, formulas, and hidden sheet
    xlsx_res = ext.extract_file(SAMPLE_DIR / "energy_emissions_fy2025.xlsx")
    assert xlsx_res["stats"]["hidden_sheets_inspected"] == 1
    assert xlsx_res["stats"]["merged_ranges_resolved"] >= 1
    assert xlsx_res["stats"]["formulas_detected"] >= 1
    hidden_metrics = [m for m in xlsx_res["metrics"] if m["is_hidden_sheet"]]
    assert any(m["metric_key"] == "water_withdrawal_m3" and m["normalized_value"] == 112000.0 for m in hidden_metrics)

    # 4. Word DOCX
    docx_res = ext.extract_file(SAMPLE_DIR / "hr_safety_governance_policy.docx")
    docx_keys = {m["metric_key"]: m["normalized_value"] for m in docx_res["metrics"]}
    assert docx_keys["ltifr"] == pytest.approx(0.42)
    assert docx_keys["anti_corruption_training_pct"] == pytest.approx(96.5)


def test_hybrid_rag_dedup_and_tier_separation():
    rag = HybridRAGEngine()
    chunks = [
        {
            "id": "c1",
            "source_label": "Primary Report",
            "source_tier": "primary",
            "company": "Meridian GreenTech Ltd.",
            "period": "2025",
            "facility": "Pune Plant",
            "page_or_cell_ref": "p.2",
            "text": "Total purchased grid electricity consumption in FY2025 was 18,450 MWh across plants.",
            "content_hash": "hash1",
        },
        {
            "id": "c2",
            "source_label": "Mirror Copy",
            "source_tier": "secondary",
            "company": "Meridian GreenTech Ltd.",
            "period": "2025",
            "facility": "Pune Plant",
            "page_or_cell_ref": "web",
            "text": "Total purchased grid electricity consumption in FY2025 was 18,450 MWh across plants.",
            "content_hash": "hash1",
        },
        {
            "id": "c3",
            "source_label": "News Article",
            "source_tier": "secondary",
            "company": "Meridian GreenTech Ltd.",
            "period": "2025",
            "facility": "Corporate",
            "page_or_cell_ref": "https://example.com",
            "text": "Meridian signed a solar PPA delivering 6,240 MWh renewable electricity in 2025.",
            "content_hash": "hash3",
        },
    ]
    deduped = rag.deduplicate_chunks(chunks)
    assert deduped[1]["is_duplicate"] is True
    res = rag.search("purchased electricity 18450 MWh solar PPA", deduped, period="2025", company="Meridian")
    assert res["duplicates_suppressed"] == 1
    assert len(res["primary_results"]) == 1
    assert len(res["secondary_results"]) == 1


def test_compliance_separates_missing_disclosure_from_non_compliance():
    eng = ComplianceEngine()
    findings = eng.evaluate(
        frameworks=["BRSR", "ESRS"],
        available_metrics={
            "fatalities_count": {"value": 1, "sources": ["safety.docx"]},  # Non-compliance (> 0)
            "board_independence_pct": {"value": 25.0, "sources": ["gov.pdf"]},  # Non-compliance (< 33.3%)
            "whistleblower_policy": {"value_text": "Active", "sources": ["gov.pdf"]},
            "ltifr": {"value": 0.42, "sources": ["safety.docx"]},
            # water_withdrawal_m3 intentionally omitted -> MISSING_DISCLOSURE
        },
        profile={
            "employees": 1450,
            "listed_or_large": True,
            "eu_nexus_or_global_scope": False,  # ESRS becomes NOT_APPLICABLE
            "material_topics": ["water", "safety", "governance"],
        },
    )
    by_code = {f["requirement_code"]: f for f in findings}
    assert by_code["BRSR-P3-S1"]["status"] == "NON_COMPLIANCE_FINDING"
    assert by_code["BRSR-P1-G1"]["status"] == "NON_COMPLIANCE_FINDING"
    assert by_code["BRSR-P6-E2"]["status"] == "MISSING_DISCLOSURE"
    assert by_code["ESRS-E1-6"]["status"] == "NOT_APPLICABLE"


def test_column_independent_questionnaire_parsing():
    qs, col_map = parse_questionnaire_file(SAMPLE_DIR / "esg_questionnaire_50q.csv")
    assert len(qs) == 50
    assert col_map["question"] == "Prompt_Text"
    assert col_map["code"] == "Inquiry_Code"

    qs350, col_map350 = parse_questionnaire_file(SAMPLE_DIR / "esg_questionnaire_350q.xlsx")
    assert len(qs350) == 350
    assert col_map350["question"] == "Assurance_Inquiry"


def test_role_based_auth_profile_and_theme():
    init_db()
    with SessionLocal() as db:
        seed_default_users(db)

        # 1. Login with seeded roles
        lead_res = login(LoginRequest(email="lead@esg.local", password="Lead@123"), db=db)
        assert lead_res["user"]["role"] == "esg_lead"
        lead_token = lead_res["access_token"]

        auditor_res = login(LoginRequest(email="auditor@esg.local", password="Auditor@123"), db=db)
        assert auditor_res["user"]["role"] == "auditor"
        auditor_token = auditor_res["access_token"]

        # 2. Verify token decoding & RBAC enforcement
        lead_user = get_current_user(authorization=f"Bearer {lead_token}", db=db)
        auditor_user = get_current_user(authorization=f"Bearer {auditor_token}", db=db)

        with pytest.raises(HTTPException) as exc_unauth:
            get_current_user(authorization=None, db=db)
        assert exc_unauth.value.status_code == 401

        checker = require_roles("admin", "esg_lead")
        assert checker(lead_user).role == "esg_lead"
        with pytest.raises(HTTPException) as exc_forbid:
            checker(auditor_user)
        assert exc_forbid.value.status_code == 403

        # 3. Profile & Light/Dark theme persistence
        updated = update_profile(
            ProfileUpdateRequest(theme_preference="dark", job_title="Principal ESG Lead"),
            current_user=lead_user,
            db=db,
        )
        assert updated["theme_preference"] == "dark"
        assert updated["job_title"] == "Principal ESG Lead"
        # Reset back to light
        update_profile(ProfileUpdateRequest(theme_preference="light"), current_user=lead_user, db=db)


def test_full_api_workflow_failure_recovery_and_conflict_resolution():
    init_db()
    with SessionLocal() as db:
        seed_default_users(db)
        lead_user = db.query(UserAccount).filter(UserAccount.email == "lead@esg.local").first()
        assert lead_user is not None

        # 1. Registry check (12 agents)
        agents = list_agents(db=db)
        assert len(agents) == 12

        # 2. Load sample dataset
        sample = load_sample_dataset(current_user=lead_user, db=db)
        doc_ids = sample["document_ids"]
        qnr_50 = [q for q in sample["questionnaires"] if q["total_questions"] == 50][0]

        # 3. Launch workflow WITH injected failure at 'calculation' to test checkpoint recovery
        create_res = create_and_run_workflow(
            payload=WorkflowCreateRequest(
                title="Pytest Failure Recovery Run",
                objective="Verify 12-agent execution, failure checkpoint, resume, and conflict resolution",
                company="Meridian GreenTech Ltd.",
                period="2025",
                frameworks=["BRSR", "GRI", "IFRS_S1_S2"],
                questionnaire_id=qnr_50["id"],
                document_ids=doc_ids,
                inject_failure_agent="calculation",
            ),
            run_sync=True,
            current_user=lead_user,
            db=db,
        )
        wf_id = create_res["id"]
        assert create_res["status"] == "FAILED"

        detail_failed = get_workflow_detail(wf_id, db=db)
        assert detail_failed["workflow"]["current_agent"] == "calculation"
        assert detail_failed["workflow"]["last_completed_agent"] == "verification"

        # 4. Resume workflow from checkpoint
        resume_res = resume_workflow(wf_id, run_sync=True, current_user=lead_user, db=db)
        assert resume_res["status"] == "COMPLETED"

        detail_ok = get_workflow_detail(wf_id, db=db)
        assert detail_ok["workflow"]["status"] == "COMPLETED"
        assert detail_ok["workflow"]["report_markdown"] is not None
        assert len(detail_ok["conflicts"]) >= 2

        # Check calculation agent recorded attempt 2 (retry)
        calc_execs = [e for e in detail_ok["executions"] if e["agent_name"] == "calculation"]
        assert len(calc_execs) == 2
        assert calc_execs[0]["status"] == "FAILED"
        assert calc_execs[1]["status"] == "COMPLETED"
        assert calc_execs[1]["attempt"] == 2

        # 5. Resolve a conflict and verify approval & lineage
        open_conflict = detail_ok["conflicts"][0]
        res_conf = resolve_conflict(
            open_conflict["id"],
            payload=ConflictResolveRequest(
                resolved_value="94500",
                resolved_unit="m3",
                resolution_notes="Audited PDF figure verified against municipal meter log",
                actor="Chief Sustainability Officer",
                action="RESOLVED",
            ),
            current_user=lead_user,
            db=db,
        )
        assert res_conf["status"] == "RESOLVED"

        answers = get_workflow_answers(wf_id, limit=50, offset=0, db=db)
        assert answers["total"] == 50
        first_ans = answers["items"][0]
        lineage = get_answer_lineage(first_ans["id"], db=db)
        assert lineage["question"]["text"]
        assert lineage["answer"]["evidence_refs"]
