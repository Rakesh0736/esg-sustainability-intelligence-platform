import json
from pathlib import Path
from typing import Any, Dict, List


FRAMEWORKS_PATH = Path(__file__).resolve().parents[1] / "data" / "frameworks.json"


class ComplianceEngine:
    """
    Configurable ESG compliance engine that performs applicability and materiality checks
    and distinguishes a MISSING_DISCLOSURE from a NON_COMPLIANCE_FINDING or CONFLICT_ESCALATED.
    """

    def __init__(self) -> None:
        with open(FRAMEWORKS_PATH, "r", encoding="utf-8") as f:
            self.config = json.load(f)

    def list_frameworks(self) -> Dict[str, Any]:
        return self.config["frameworks"]

    def _is_applicable(self, req: Dict[str, Any], profile: Dict[str, Any]) -> bool:
        app = req.get("applicability", {})
        if not app:
            return True
        if "min_employees" in app and int(profile.get("employees", 0)) < int(app["min_employees"]):
            return False
        if app.get("listed_or_large") and not profile.get("listed_or_large", True):
            return False
        if app.get("eu_nexus_or_global_scope") and not profile.get("eu_nexus_or_global_scope", True):
            return False
        return True

    def _is_material(self, req: Dict[str, Any], profile: Dict[str, Any]) -> bool:
        mat_topics = {t.lower() for t in profile.get("material_topics", [])}
        if not mat_topics:
            return True
        req_topics = {t.lower() for t in req.get("material_topics", [])}
        return bool(req_topics & mat_topics) or req.get("mandatory", False)

    def evaluate(
        self,
        frameworks: List[str],
        available_metrics: Dict[str, Dict[str, Any]],
        profile: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []
        all_fw = self.config["frameworks"]

        for fw_key in frameworks:
            fw = all_fw.get(fw_key)
            if not fw:
                continue
            for req in fw["requirements"]:
                applicable = self._is_applicable(req, profile)
                material = self._is_material(req, profile)

                if not applicable or not material:
                    reason = "Not applicable under company profile" if not applicable else "Assessed non-material topic"
                    findings.append(
                        {
                            "framework": fw_key,
                            "requirement_code": req["code"],
                            "title": req["title"],
                            "pillar": req["pillar"],
                            "applicable": applicable,
                            "material": material,
                            "status": "NOT_APPLICABLE",
                            "finding_detail": reason,
                            "missing_metrics": [],
                            "evidence_refs": [],
                        }
                    )
                    continue

                required_keys = req.get("required_metrics", [])
                present = []
                missing = []
                conflicted = []
                evidence_refs: List[str] = []

                for mk in required_keys:
                    m = available_metrics.get(mk)
                    if m is None:
                        missing.append(mk)
                    elif m.get("has_conflict"):
                        conflicted.append(mk)
                        evidence_refs.extend(m.get("sources", []))
                    elif m.get("value") is not None or m.get("value_text"):
                        present.append(mk)
                        evidence_refs.extend(m.get("sources", []))
                    else:
                        missing.append(mk)

                # Validation threshold checks -> triggers NON_COMPLIANCE_FINDING when violated
                validation = req.get("validation", {})
                violations: List[str] = []
                if "max_fatalities" in validation and "fatalities_count" in available_metrics:
                    fat = available_metrics["fatalities_count"].get("value")
                    if fat is not None and float(fat) > float(validation["max_fatalities"]):
                        violations.append(
                            f"Recorded {fat} workplace fatalities (threshold <= {validation['max_fatalities']})"
                        )
                if "min_board_independence_pct" in validation and "board_independence_pct" in available_metrics:
                    bi = available_metrics["board_independence_pct"].get("value")
                    if bi is not None and float(bi) < float(validation["min_board_independence_pct"]):
                        violations.append(
                            f"Board independence {bi}% is below regulatory minimum {validation['min_board_independence_pct']}%"
                        )
                if "min_anti_corruption_training_pct" in validation and "anti_corruption_training_pct" in available_metrics:
                    ac = available_metrics["anti_corruption_training_pct"].get("value")
                    if ac is not None and float(ac) < float(validation["min_anti_corruption_training_pct"]):
                        violations.append(
                            f"Anti-corruption training coverage {ac}% is below {validation['min_anti_corruption_training_pct']}%"
                        )

                if violations:
                    status = "NON_COMPLIANCE_FINDING"
                    detail = "Non-compliance detected: " + "; ".join(violations)
                elif conflicted:
                    status = "CONFLICT_ESCALATED"
                    detail = f"Conflicting evidence requires human resolution for: {', '.join(conflicted)}"
                elif missing and not present:
                    # Applicable & material, but data is absent -> MISSING_DISCLOSURE (or NON_COMPLIANCE if mandatory & explicitly absent)
                    status = "MISSING_DISCLOSURE"
                    detail = (
                        f"Missing disclosure: required metrics absent ({', '.join(missing)}). "
                        f"Distinct from non-compliance until verified absent from operations."
                    )
                elif missing and present:
                    status = "PARTIAL"
                    detail = f"Partially disclosed ({len(present)}/{len(required_keys)} metrics). Missing: {', '.join(missing)}"
                else:
                    status = "COMPLIANT"
                    detail = f"All {len(required_keys)} required disclosures verified with primary/calculated evidence."

                findings.append(
                    {
                        "framework": fw_key,
                        "requirement_code": req["code"],
                        "title": req["title"],
                        "pillar": req["pillar"],
                        "applicable": True,
                        "material": True,
                        "status": status,
                        "finding_detail": detail,
                        "missing_metrics": missing,
                        "evidence_refs": sorted(set(evidence_refs))[:10],
                    }
                )

        return findings
