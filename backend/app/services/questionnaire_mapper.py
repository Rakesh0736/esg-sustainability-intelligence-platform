import csv
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import openpyxl
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.extraction import METRIC_CATALOG


# Semantic descriptions for each canonical ESG metric to enable column-independent & wording-independent mapping
METRIC_DESCRIPTIONS: Dict[str, str] = {
    "electricity_purchased_mwh": "total purchased grid electricity power consumption MWh kWh energy usage",
    "renewable_electricity_mwh": "renewable solar wind green power electricity PPA I-REC MWh consumed",
    "diesel_liters": "diesel fuel HSD stationary generator fleet consumption liters",
    "natural_gas_m3": "natural gas PNG CNG combustion fuel m3 cubic meters",
    "petrol_liters": "petrol gasoline motor fuel fleet consumption liters",
    "lpg_kg": "LPG liquefied petroleum gas consumption kg",
    "refrigerant_r410a_kg": "refrigerant R410A HFC leakage recharge fugitive cooling kg",
    "refrigerant_r134a_kg": "refrigerant R134a HFC leakage fugitive cooling kg",
    "scope_1_tco2e": "direct Scope 1 GHG greenhouse gas emissions tCO2e fuel combustion",
    "scope_2_location_tco2e": "Scope 2 location based indirect electricity GHG emissions tCO2e grid average",
    "scope_2_market_tco2e": "Scope 2 market based contractual PPA REC indirect electricity GHG emissions tCO2e",
    "scope_3_tco2e": "Scope 3 indirect value chain supply chain upstream downstream GHG emissions tCO2e",
    "scope_1_2_location_total_tco2e": "combined total Scope 1 and Scope 2 location based GHG emissions tCO2e",
    "ghg_intensity_per_employee": "GHG emissions carbon intensity per employee FTE tCO2e per person",
    "ghg_intensity_revenue": "GHG emissions intensity per million revenue turnover tCO2e MUSD",
    "renewable_energy_pct": "percentage share of renewable electricity clean energy ratio %",
    "business_travel_pkm": "Scope 3 category 6 business air travel passenger kilometers pkm",
    "employee_commuting_km": "Scope 3 category 7 employee staff commuting distance km",
    "purchased_goods_usd": "Scope 3 category 1 purchased goods services procurement spend USD",
    "freight_road_tkm": "Scope 3 category 4 9 road freight logistics transport tonne-km",
    "water_withdrawal_m3": "total freshwater water withdrawal intake consumption cubic meters m3 kL",
    "water_recycled_m3": "water recycled reused treated ETP zero liquid discharge m3 kL",
    "water_recycling_pct": "percentage of water recycled reused ratio %",
    "waste_total_tonnes": "total operational hazardous non-hazardous waste generated tonnes MT",
    "waste_recycled_tonnes": "waste recycled diverted from disposal reused tonnes MT",
    "waste_landfill_tonnes": "waste disposed sent to landfill tonnes MT",
    "waste_diversion_pct": "waste diversion recycling rate percentage %",
    "total_employees": "total permanent full time employees headcount workforce FTE",
    "female_employees_pct": "gender diversity women female employees percentage workforce %",
    "board_female_pct": "women female representation on board of directors %",
    "ltifr": "lost time injury frequency rate LTIFR occupational health safety",
    "fatalities_count": "workplace work related fatalities deaths count",
    "board_independence_pct": "independent directors board governance independence percentage %",
    "anti_corruption_training_pct": "anti corruption anti bribery ethics training completion coverage %",
    "revenue_musd": "annual revenue turnover sales million USD",
    "whistleblower_policy": "whistleblower vigil mechanism grievance ethics policy",
    "organizational_boundary": "GHG organizational consolidation boundary operational control equity share",
    "net_zero_target_year": "net zero carbon neutrality target year climate commitment",
}


def detect_questionnaire_columns(headers: List[str], sample_rows: List[List[str]]) -> Dict[str, int]:
    """
    Infers question text, code, category, framework, and unit columns WITHOUT relying on fixed column names.
    """
    col_count = len(headers)
    scores = {
        "question": [0.0] * col_count,
        "code": [0.0] * col_count,
        "category": [0.0] * col_count,
        "framework": [0.0] * col_count,
        "unit": [0.0] * col_count,
    }

    for idx, h in enumerate(headers):
        hl = (h or "").strip().lower()
        if any(k in hl for k in ["question", "prompt", "inquiry", "disclosure", "indicator", "item", "metric", "ask"]):
            scores["question"][idx] += 4.0
        if any(k in hl for k in ["code", "id", "ref", "no", "number", "seq"]):
            scores["code"][idx] += 3.5
        if any(k in hl for k in ["category", "pillar", "domain", "topic", "theme"]):
            scores["category"][idx] += 4.0
        if any(k in hl for k in ["framework", "standard", "brsr", "gri", "esrs", "ifrs"]):
            scores["framework"][idx] += 4.0
        if any(k in hl for k in ["unit", "uom", "measure"]):
            scores["unit"][idx] += 4.5

        col_vals = [str(r[idx]).strip() for r in sample_rows[:15] if idx < len(r) and str(r[idx]).strip()]
        if col_vals:
            avg_len = sum(len(v) for v in col_vals) / len(col_vals)
            has_qmark = sum(1 for v in col_vals if "?" in v or len(v.split()) >= 5) / len(col_vals)
            scores["question"][idx] += min(5.0, avg_len / 12.0) + has_qmark * 3.0
            if avg_len <= 14 and all(len(v.split()) <= 2 for v in col_vals):
                scores["code"][idx] += 1.5
            if any(v.upper() in ("E", "S", "G", "ENVIRONMENTAL", "SOCIAL", "GOVERNANCE") for v in col_vals):
                scores["category"][idx] += 3.0
            if any(v.upper() in ("BRSR", "GRI", "ESRS", "IFRS", "IFRS S2", "GHG PROTOCOL") for v in col_vals):
                scores["framework"][idx] += 3.0
            if any(v.lower() in ("mwh", "tco2e", "m3", "tonnes", "%", "liters", "usd", "count") for v in col_vals):
                scores["unit"][idx] += 3.0

    q_idx = int(np.argmax(scores["question"]))
    mapping: Dict[str, int] = {"question": q_idx}
    for role in ["code", "category", "framework", "unit"]:
        best_i = int(np.argmax(scores[role]))
        if best_i != q_idx and scores[role][best_i] >= 2.0:
            mapping[role] = best_i
    return mapping


def parse_questionnaire_file(file_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    suffix = file_path.suffix.lower()
    rows: List[List[str]] = []
    if suffix in (".xlsx", ".xlsm"):
        wb = openpyxl.load_workbook(str(file_path), data_only=True)
        ws = wb.active
        for r in ws.iter_rows(values_only=True):
            vals = ["" if c is None else str(c).strip() for c in r]
            if any(vals):
                rows.append(vals)
    elif suffix == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", errors="ignore") as f:
            for r in csv.reader(f):
                vals = [c.strip() for c in r]
                if any(vals):
                    rows.append(vals)
    else:
        raise ValueError(f"Unsupported questionnaire format: {suffix}")

    if len(rows) < 2:
        raise ValueError("Questionnaire must contain a header row and at least one question row")

    headers = rows[0]
    data_rows = rows[1:]
    col_map = detect_questionnaire_columns(headers, data_rows)

    questions: List[Dict[str, Any]] = []
    q_col = col_map["question"]
    for idx, r in enumerate(data_rows, start=1):
        q_text = r[q_col] if q_col < len(r) else ""
        if not q_text:
            continue
        questions.append(
            {
                "row_index": idx,
                "external_code": r[col_map["code"]] if "code" in col_map and col_map["code"] < len(r) else f"Q-{idx:04d}",
                "question_text": q_text,
                "category": r[col_map["category"]] if "category" in col_map and col_map["category"] < len(r) else "General",
                "framework_ref": r[col_map["framework"]] if "framework" in col_map and col_map["framework"] < len(r) else "",
                "expected_unit": r[col_map["unit"]] if "unit" in col_map and col_map["unit"] < len(r) else "",
            }
        )
    named_mapping = {k: headers[v] for k, v in col_map.items() if v < len(headers)}
    return questions, named_mapping


class SemanticQuestionnaireMapper:
    """
    Maps arbitrary-wording ESG questionnaires (300-1,000+ questions) to extracted/calculated metrics
    and hybrid RAG evidence chunks using TF-IDF char+word semantic similarity + domain keyword signals.
    """

    def __init__(self) -> None:
        self.metric_keys = list(METRIC_DESCRIPTIONS.keys())
        self.metric_docs = [METRIC_DESCRIPTIONS[k] for k in self.metric_keys]
        self.word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.word_mat = self.word_vec.fit_transform(self.metric_docs)
        self.char_mat = self.char_vec.fit_transform(self.metric_docs)
        self._pattern_map = {spec["metric_key"]: spec["patterns"] for spec in METRIC_CATALOG}

    def map_questions_batch(
        self,
        questions: List[Dict[str, Any]],
        metrics_pool: Dict[str, Dict[str, Any]],
        calculations_by_key: Dict[str, Dict[str, Any]],
        rag_engine: Any,
        chunks: List[Dict[str, Any]],
        period: str,
        company: str,
        agent_task_id: str,
    ) -> List[Dict[str, Any]]:
        if not questions:
            return []

        q_texts = [q["question_text"] for q in questions]
        qw = self.word_vec.transform(q_texts)
        qc = self.char_vec.transform(q_texts)
        sim_w = cosine_similarity(qw, self.word_mat)
        sim_c = cosine_similarity(qc, self.char_mat)
        combined = 0.65 * sim_w + 0.35 * sim_c

        answers: List[Dict[str, Any]] = []
        # Cache RAG lookups per mapped metric key so 1,000 questions map in <1.5 seconds!
        rag_cache: Dict[str, Dict[str, Any]] = {}

        for i, q in enumerate(questions):
            scores = combined[i].copy()
            q_low = q["question_text"].lower()

            # Boost scores if explicit regex pattern matches
            for m_idx, mk in enumerate(self.metric_keys):
                pats = self._pattern_map.get(mk, [])
                if any(re.search(p, q_low) for p in pats):
                    scores[m_idx] += 0.35

            best_idx = int(np.argmax(scores))
            best_score = float(scores[best_idx])
            candidate_key = self.metric_keys[best_idx]
            # Do not conflate specific uncovered categories (e.g. Cat 15 Financed Investments, Biodiversity) with aggregate totals
            if candidate_key == "scope_3_tco2e" and ("category 15" in q_low or "financed investment" in q_low):
                mapped_key = None
            elif "biodiversity" in q_low or "protected area" in q_low:
                mapped_key = None
            else:
                mapped_key = candidate_key if best_score >= 0.22 else None

            # Retrieve evidence from cache or RAG
            evidence_refs: List[str] = []
            rag_key = mapped_key or q_low[:60]
            if rag_key not in rag_cache:
                rag_cache[rag_key] = rag_engine.search(
                    query=q["question_text"] if not mapped_key else f"{q['question_text']} {METRIC_DESCRIPTIONS[mapped_key]}",
                    chunks=chunks,
                    period=period,
                    company=company,
                    top_k=3,
                )
            rag_res = rag_cache[rag_key]
            for hit in rag_res["primary_results"][:2]:
                evidence_refs.append(f"[PRIMARY] {hit['source_label']} ({hit['page_or_cell_ref']})")
            for hit in rag_res["secondary_results"][:1]:
                evidence_refs.append(f"[SECONDARY] {hit['source_label']} ({hit['page_or_cell_ref']})")

            calc_id = None
            conflict_id = None
            unit = q.get("expected_unit") or ""
            status = "MISSING_DISCLOSURE"
            compliance_status = "MISSING_DISCLOSURE"
            answer_val = "NOT DISCLOSED — Missing primary/calculated evidence"
            rationale = f"Semantic match score={best_score:.2f}"

            if mapped_key and mapped_key in calculations_by_key:
                calc = calculations_by_key[mapped_key]
                calc_id = calc.get("id")
                answer_val = f"{calc['result_value']}"
                unit = calc["result_unit"]
                status = "ANSWERED"
                compliance_status = "COMPLIANT"
                calc_srcs = [f"[CALC:{calc['emission_factor_id']} v{calc['emission_factor_version']}]"]
                evidence_refs = list(dict.fromkeys(calc_srcs + evidence_refs))
                rationale = f"Deterministic calculation ({calc['formula']}); semantic confidence={min(0.99, best_score):.2f}"
            elif mapped_key and mapped_key in metrics_pool:
                m = metrics_pool[mapped_key]
                if m.get("has_conflict"):
                    conflict_id = m.get("conflict_id")
                    answer_val = m.get("candidate_summary") or "CONFLICT_ESCALATED"
                    unit = m.get("unit") or unit
                    status = "CONFLICT_ESCALATED"
                    compliance_status = "CONFLICT_ESCALATED"
                    evidence_refs = list(dict.fromkeys([f"[PRIMARY] {s}" for s in m.get("sources", [])] + evidence_refs))
                    rationale = f"Escalated due to {m.get('conflict_type')}; awaiting reviewer resolution"
                elif m.get("value") is not None or m.get("value_text"):
                    answer_val = str(m["value"] if m.get("value") is not None else m["value_text"])
                    unit = m.get("unit") or unit
                    status = "ANSWERED"
                    compliance_status = "COMPLIANT"
                    evidence_refs = list(dict.fromkeys([f"[PRIMARY] {s}" for s in m.get("sources", [])] + evidence_refs))
                    rationale = f"Extracted & normalized to {mapped_key}; semantic score={min(0.99, best_score):.2f}"
            elif not mapped_key and rag_res["primary_results"] and q.get("expected_unit", "") in ("", "text"):
                top_hit = rag_res["primary_results"][0]
                if top_hit["hybrid_score"] >= 0.55:
                    snippet = top_hit["text"].splitlines()[0][:220]
                    answer_val = snippet
                    status = "ANSWERED"
                    compliance_status = "PARTIAL"
                    rationale = f"Qualitative/evidence match from Hybrid RAG (score={top_hit['hybrid_score']:.2f})"

            # Check non-compliance thresholds on answered safety/governance items
            if mapped_key == "fatalities_count" and status == "ANSWERED":
                try:
                    if float(answer_val) > 0:
                        compliance_status = "NON_COMPLIANCE_FINDING"
                except ValueError:
                    pass
            elif mapped_key == "board_independence_pct" and status == "ANSWERED":
                try:
                    if float(answer_val) < 33.3:
                        compliance_status = "NON_COMPLIANCE_FINDING"
                except ValueError:
                    pass

            answers.append(
                {
                    "question_id": q["id"],
                    "mapped_metric_key": mapped_key,
                    "answer_value": answer_val,
                    "unit": unit,
                    "confidence": round(min(0.99, max(0.15, best_score)), 2),
                    "status": status,
                    "evidence_refs": evidence_refs[:5],
                    "calculation_id": calc_id,
                    "conflict_id": conflict_id,
                    "compliance_status": compliance_status,
                    "agent_task_id": agent_task_id,
                    "rationale": rationale,
                }
            )
        return answers
