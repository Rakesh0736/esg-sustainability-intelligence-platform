from typing import Any, Dict, List
from app.services.calculator import canonical_unit, convert_unit


class ConflictDetector:
    """
    Detects mismatched ESG values across:
    - period_mismatch (e.g., 2024 vs 2025)
    - boundary_mismatch (e.g., India Operations vs Global Consolidated)
    - unit_mismatch (incompatible or unaligned units / scale errors like kWh vs MWh)
    - actual_vs_estimated (metered invoice vs extrapolated estimate)
    - value_discrepancy (>2% variance across sources for the same metric, period, boundary)
    Never silently picks a winning value; escalates with full candidate provenance.
    """

    def detect_conflicts(
        self,
        extracted_rows: List[Dict[str, Any]],
        target_period: str = "2025",
    ) -> Dict[str, Any]:
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for row in extracted_rows:
            key = row.get("metric_key")
            if not key or row.get("value") is None:
                continue
            grouped.setdefault(key, []).append(row)

        conflicts: List[Dict[str, Any]] = []
        consolidated_metrics: Dict[str, Dict[str, Any]] = {}

        for metric_key, rows in grouped.items():
            # Normalize values to common unit where possible for fair comparison
            target_unit = canonical_unit(rows[0].get("normalized_unit") or rows[0].get("unit") or "")
            normalized_rows: List[Dict[str, Any]] = []
            unit_mismatch_found = False

            for r in rows:
                val = r.get("normalized_value") if r.get("normalized_value") is not None else r.get("value")
                u = canonical_unit(r.get("normalized_unit") or r.get("unit") or "")
                try:
                    conv_val, conv_u, _ = convert_unit(float(val), u, target_unit)
                except Exception:
                    conv_val = float(val)
                    conv_u = u
                    if target_unit and u and target_unit != u:
                        unit_mismatch_found = True

                normalized_rows.append(
                    {
                        "metric_id": r.get("id"),
                        "document_id": r.get("document_id"),
                        "source_label": r.get("source_label") or r.get("filename") or r.get("document_id"),
                        "page_or_cell_ref": r.get("page_or_cell_ref"),
                        "raw_value": r.get("value"),
                        "raw_unit": r.get("unit"),
                        "comparable_value": round(conv_val, 4),
                        "comparable_unit": conv_u,
                        "year": str(r.get("year") or ""),
                        "facility": r.get("facility") or "Corporate Consolidated",
                        "boundary": r.get("boundary") or "Operational Control",
                        "is_estimated": bool(r.get("is_estimated", False)),
                        "is_hidden_sheet": bool(r.get("is_hidden_sheet", False)),
                        "source_tier": r.get("source_tier", "primary"),
                        "confidence": r.get("confidence", 0.9),
                    }
                )

            # Deduplicate identical source+reference+value candidates (e.g. re-uploaded identical files)
            seen_cand = set()
            deduped_rows: List[Dict[str, Any]] = []
            for nr in normalized_rows:
                sig = (str(nr["source_label"]), str(nr["page_or_cell_ref"]), nr["comparable_value"], nr["year"])
                if sig not in seen_cand:
                    seen_cand.add(sig)
                    deduped_rows.append(nr)
            normalized_rows = deduped_rows

            if len(normalized_rows) == 1:
                r0 = normalized_rows[0]
                consolidated_metrics[metric_key] = {
                    "value": r0["comparable_value"],
                    "unit": r0["comparable_unit"],
                    "sources": [f"{r0['source_label']} ({r0['page_or_cell_ref']})"],
                    "has_conflict": False,
                }
                continue

            # Check distinct attributes across multiple rows
            years = {r["year"] for r in normalized_rows if r["year"]}
            boundaries = {
                r["boundary"].lower()
                for r in normalized_rows
                if r["boundary"] and r["boundary"].lower() != "unspecified"
            }
            facilities = {r["facility"].lower() for r in normalized_rows if r["facility"]}
            est_flags = {r["is_estimated"] for r in normalized_rows}
            raw_units = {canonical_unit(r["raw_unit"]) for r in normalized_rows if r["raw_unit"]}
            vals = [r["comparable_value"] for r in normalized_rows]
            max_v, min_v = max(vals), min(vals)
            rel_diff = ((max_v - min_v) / max_v) if max_v > 0 else 0.0

            conflict_reasons: List[str] = []
            conflict_type = None

            # Note: different facilities for the same metric might be additive rather than conflicting,
            # unless both report "Corporate Consolidated" or same facility with different values!
            same_scope_rows = [
                r for r in normalized_rows
                if r["facility"].lower() in ("corporate consolidated", "all facilities", "consolidated")
            ]
            # Or check if multiple rows target the same facility
            by_fac: Dict[str, List[Dict[str, Any]]] = {}
            for r in normalized_rows:
                by_fac.setdefault(r["facility"].lower(), []).append(r)

            duplicate_scope_conflict = any(len(f_rows) > 1 for f_rows in by_fac.values())

            if len(years) > 1 and target_period in years:
                conflict_type = "period_mismatch"
                conflict_reasons.append(f"Multiple reporting periods found: {sorted(years)} (target {target_period})")

            if len(boundaries) > 1:
                conflict_type = conflict_type or "boundary_mismatch"
                conflict_reasons.append(f"Mismatched organizational boundaries: {sorted(boundaries)}")

            if unit_mismatch_found:
                conflict_type = conflict_type or "unit_mismatch"
                conflict_reasons.append(f"Incompatible units detected across sources: {sorted(raw_units)}")

            if len(est_flags) > 1 and (duplicate_scope_conflict or rel_diff > 0.01):
                conflict_type = conflict_type or "actual_vs_estimated"
                conflict_reasons.append("Actual metered data conflicts with estimated/extrapolated figures")

            if duplicate_scope_conflict:
                # Check variance within each facility/consolidated scope
                max_fac_diff = 0.0
                for f_rows in by_fac.values():
                    if len(f_rows) > 1:
                        f_vals = [x["comparable_value"] for x in f_rows]
                        f_max, f_min = max(f_vals), min(f_vals)
                        if f_max > 0:
                            max_fac_diff = max(max_fac_diff, (f_max - f_min) / f_max)
                if max_fac_diff > 0.02:
                    conflict_type = conflict_type or "value_discrepancy"
                    conflict_reasons.append(
                        f"Values diverge by {max_fac_diff * 100:.1f}% across sources ({min_v} vs {max_v} {target_unit})"
                    )

            if conflict_type:
                conflicts.append(
                    {
                        "metric_key": metric_key,
                        "conflict_type": conflict_type,
                        "severity": "CRITICAL" if rel_diff > 0.15 or unit_mismatch_found else "HIGH",
                        "description": "; ".join(conflict_reasons),
                        "candidates": normalized_rows,
                        "status": "OPEN",
                    }
                )
                # Do NOT silently pick one value for conflicted metrics! Mark as escalated.
                consolidated_metrics[metric_key] = {
                    "value": None,
                    "unit": target_unit,
                    "sources": [f"{r['source_label']} ({r['page_or_cell_ref']})" for r in normalized_rows],
                    "has_conflict": True,
                    "conflict_type": conflict_type,
                    "candidate_summary": f"ESCALATED: {len(normalized_rows)} conflicting values ({min_v}..{max_v} {target_unit})",
                }
            else:
                # Compatible rows (e.g. facility breakdown summing or identical primary sources)
                if len(by_fac) > 1 and not same_scope_rows:
                    # Sum distinct facility values for the target period
                    period_rows = [r for r in normalized_rows if not r["year"] or r["year"] == target_period] or normalized_rows
                    total_val = round(sum(r["comparable_value"] for r in period_rows), 4)
                    consolidated_metrics[metric_key] = {
                        "value": total_val,
                        "unit": target_unit,
                        "sources": [f"{r['source_label']} ({r['page_or_cell_ref']})" for r in period_rows],
                        "has_conflict": False,
                    }
                else:
                    # Identical or within 2% tolerance: prefer target_period primary actual
                    preferred = sorted(
                        normalized_rows,
                        key=lambda x: (
                            x["year"] == target_period,
                            x["source_tier"] == "primary",
                            not x["is_estimated"],
                            x["confidence"],
                        ),
                        reverse=True,
                    )[0]
                    consolidated_metrics[metric_key] = {
                        "value": preferred["comparable_value"],
                        "unit": preferred["comparable_unit"],
                        "sources": [f"{r['source_label']} ({r['page_or_cell_ref']})" for r in normalized_rows],
                        "has_conflict": False,
                    }

        return {
            "conflicts": conflicts,
            "consolidated_metrics": consolidated_metrics,
        }
