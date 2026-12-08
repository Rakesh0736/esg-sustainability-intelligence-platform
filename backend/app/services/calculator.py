import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "emission_factors_v2025.1.json"

UNIT_ALIASES = {
    "kwh": "kWh",
    "kw-h": "kWh",
    "mwh": "MWh",
    "mw-h": "MWh",
    "gwh": "GWh",
    "gj": "GJ",
    "mmbtu": "MMBtu",
    "l": "liters",
    "liter": "liters",
    "liters": "liters",
    "litre": "liters",
    "litres": "liters",
    "kl": "kL",
    "m3": "m3",
    "cbm": "m3",
    "cubic meter": "m3",
    "cubic meters": "m3",
    "gal": "gallons",
    "gallon": "gallons",
    "gallons": "gallons",
    "kg": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "t": "tonnes",
    "tonne": "tonnes",
    "tonnes": "tonnes",
    "mt": "tonnes",
    "metric ton": "tonnes",
    "metric tons": "tonnes",
    "tco2e": "tCO2e",
    "tco2": "tCO2e",
    "mtco2e": "tCO2e",
    "kgco2e": "kgCO2e",
    "pkm": "passenger-km",
    "passenger-km": "passenger-km",
    "passenger km": "passenger-km",
    "km": "km",
    "tkm": "tonne-km",
    "tonne-km": "tonne-km",
    "usd": "USD",
    "$": "USD",
    "inr": "INR",
    "inr cr": "INR_Cr",
    "crore": "INR_Cr",
    "million usd": "MUSD",
    "musd": "MUSD",
    "%": "%",
    "pct": "%",
    "percent": "%",
    "fte": "employees",
    "employees": "employees",
    "hours": "hours",
    "hrs": "hours",
    "count": "count",
    "ratio": "ratio",
}

# Multiplicative factor to convert from key -> target_unit
CONVERSION_TABLE: Dict[Tuple[str, str], float] = {
    ("kWh", "MWh"): 0.001,
    ("MWh", "kWh"): 1000.0,
    ("GWh", "MWh"): 1000.0,
    ("MWh", "GWh"): 0.001,
    ("GWh", "kWh"): 1_000_000.0,
    ("GJ", "MWh"): 0.2777777778,
    ("MWh", "GJ"): 3.6,
    ("MMBtu", "MWh"): 0.29307107,
    ("kL", "liters"): 1000.0,
    ("liters", "kL"): 0.001,
    ("kL", "m3"): 1.0,
    ("m3", "kL"): 1.0,
    ("m3", "liters"): 1000.0,
    ("liters", "m3"): 0.001,
    ("gallons", "liters"): 3.785411784,
    ("liters", "gallons"): 0.2641720524,
    ("kg", "tonnes"): 0.001,
    ("tonnes", "kg"): 1000.0,
    ("kgCO2e", "tCO2e"): 0.001,
    ("tCO2e", "kgCO2e"): 1000.0,
    ("INR_Cr", "USD"): 119047.619,  # 1 INR Cr = 10,000,000 INR (~84 INR/USD)
    ("MUSD", "USD"): 1_000_000.0,
    ("USD", "MUSD"): 1e-6,
}


def canonical_unit(unit: str) -> str:
    if not unit:
        return ""
    cleaned = unit.strip()
    return UNIT_ALIASES.get(cleaned.lower(), cleaned)


def convert_unit(value: float, from_unit: str, to_unit: str) -> Tuple[float, str, str]:
    src = canonical_unit(from_unit)
    dst = canonical_unit(to_unit)
    if not src or not dst or src == dst:
        return float(value), dst or src, f"identity ({value} {src})"
    factor = CONVERSION_TABLE.get((src, dst))
    if factor is None:
        raise ValueError(f"Unsupported deterministic unit conversion: {src} -> {dst}")
    converted = float(value) * factor
    return converted, dst, f"{value} {src} * {factor} = {converted:.6f} {dst}"


class DeterministicCalculator:
    """Strict deterministic calculation guardrail for Scope 1, 2 (location & market), 3, and intensity KPIs."""

    def __init__(self) -> None:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            payload = json.load(f)
        self.registry_version: str = payload["registry_version"]
        self.factors: Dict[str, Dict[str, Any]] = payload["factors"]

    def list_factors(self) -> List[Dict[str, Any]]:
        return list(self.factors.values())

    def get_factor(self, factor_id: str) -> Dict[str, Any]:
        if factor_id not in self.factors:
            raise KeyError(f"Emission factor {factor_id} not found in registry v{self.registry_version}")
        return self.factors[factor_id]

    def calculate_activity(
        self,
        metric_key: str,
        activity_value: float,
        activity_unit: str,
        factor_id: str,
        source_refs: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        factor = self.get_factor(factor_id)
        converted_val, norm_unit, conv_note = convert_unit(activity_value, activity_unit, factor["input_unit"])
        result_val = round(converted_val * float(factor["value"]), 4)
        steps = [
            f"Input activity: {activity_value} {activity_unit}",
            f"Unit conversion: {conv_note}",
            f"Apply factor {factor['factor_id']} (v{factor['version']}): {converted_val:.4f} {norm_unit} * {factor['value']} {factor['output_unit']}/{factor['input_unit']} = {result_val:.4f} {factor['output_unit']}",
        ]
        return {
            "metric_key": metric_key,
            "scope": factor["scope"],
            "formula": f"({metric_key}_normalized) * {factor['factor_id']} ({factor['value']})",
            "inputs": [
                {
                    "value": activity_value,
                    "unit": activity_unit,
                    "normalized_value": round(converted_val, 6),
                    "normalized_unit": norm_unit,
                    "sources": source_refs or [],
                }
            ],
            "emission_factor_id": factor["factor_id"],
            "emission_factor_version": factor["version"],
            "emission_factor_source": factor["source"],
            "result_value": result_val,
            "result_unit": factor["output_unit"],
            "calculation_steps": steps,
        }

    def compute_portfolio(self, metrics: Dict[str, Dict[str, Any]], region: str = "IN") -> List[Dict[str, Any]]:
        """
        Deterministically computes Scope 1, Scope 2 (Location & Market), Scope 3, and Intensity KPIs
        from normalized extracted metrics. Never invents data; only computes where inputs exist.
        """
        results: List[Dict[str, Any]] = []

        # --- Scope 1 Components ---
        scope1_total = 0.0
        scope1_parts: List[Dict[str, Any]] = []
        s1_specs = [
            ("diesel_liters", "liters", "EF_S1_DIESEL_LITER"),
            ("natural_gas_m3", "m3", "EF_S1_NATURAL_GAS_M3"),
            ("petrol_liters", "liters", "EF_S1_PETROL_LITER"),
            ("lpg_kg", "kg", "EF_S1_LPG_KG"),
            ("coal_tonnes", "tonnes", "EF_S1_COAL_TONNE"),
            ("refrigerant_r410a_kg", "kg", "EF_S1_REFRIGERANT_R410A_KG"),
            ("refrigerant_r134a_kg", "kg", "EF_S1_REFRIGERANT_R134A_KG"),
        ]
        for key, expected_u, fid in s1_specs:
            item = metrics.get(key)
            if item and item.get("value") is not None:
                calc = self.calculate_activity(
                    metric_key=f"calc_{key}_tco2e",
                    activity_value=float(item["value"]),
                    activity_unit=item.get("unit") or expected_u,
                    factor_id=fid,
                    source_refs=item.get("sources", []),
                )
                results.append(calc)
                scope1_total += calc["result_value"]
                scope1_parts.append({"metric": key, "tco2e": calc["result_value"], "factor_id": fid})

        if scope1_parts:
            results.append(
                {
                    "metric_key": "scope_1_tco2e",
                    "scope": "Scope 1",
                    "formula": "SUM(Stationary + Mobile + Fugitive Scope 1 sources)",
                    "inputs": scope1_parts,
                    "emission_factor_id": "MULTI_S1_DEFRA_IPCC",
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": "UK DESNZ/DEFRA 2024 & IPCC AR5/AR6",
                    "result_value": round(scope1_total, 4),
                    "result_unit": "tCO2e",
                    "calculation_steps": [
                        f"Sum of {len(scope1_parts)} Scope 1 components: "
                        + " + ".join(f"{p['metric']}({p['tco2e']})" for p in scope1_parts)
                        + f" = {round(scope1_total, 4)} tCO2e"
                    ],
                }
            )

        # --- Scope 2 Location-Based & Market-Based ---
        grid_factor_map = {
            "IN": "EF_S2_GRID_INDIA_MWH",
            "US": "EF_S2_GRID_US_MWH",
            "EU": "EF_S2_GRID_EU_MWH",
        }
        grid_fid = grid_factor_map.get(region.upper(), "EF_S2_GRID_GLOBAL_MWH")
        elec_item = metrics.get("electricity_purchased_mwh")
        ren_item = metrics.get("renewable_electricity_mwh")

        s2_loc_val = 0.0
        s2_mkt_val = 0.0
        if elec_item and elec_item.get("value") is not None:
            total_elec_mwh, _, conv_elec = convert_unit(
                float(elec_item["value"]), elec_item.get("unit") or "MWh", "MWh"
            )
            loc_calc = self.calculate_activity(
                metric_key="scope_2_location_tco2e",
                activity_value=total_elec_mwh,
                activity_unit="MWh",
                factor_id=grid_fid,
                source_refs=elec_item.get("sources", []),
            )
            results.append(loc_calc)
            s2_loc_val = loc_calc["result_value"]

            # Market-based: subtract verified contractual renewable MWh (PPA / I-REC) at 0 tCO2e/MWh, apply residual mix to uncovered MWh
            ren_mwh = 0.0
            if ren_item and ren_item.get("value") is not None:
                ren_mwh, _, _ = convert_unit(float(ren_item["value"]), ren_item.get("unit") or "MWh", "MWh")
            uncovered_mwh = max(0.0, total_elec_mwh - ren_mwh)
            res_fid = "EF_S2_RESIDUAL_MIX_IN_MWH" if region.upper() == "IN" else grid_fid
            res_factor = self.get_factor(res_fid)
            mkt_tco2e = round(uncovered_mwh * float(res_factor["value"]), 4)
            s2_mkt_val = mkt_tco2e
            results.append(
                {
                    "metric_key": "scope_2_market_tco2e",
                    "scope": "Scope 2 (Market-Based)",
                    "formula": "(total_electricity_MWh - contractual_renewable_MWh) * residual_mix_EF + contractual_renewable_MWh * 0",
                    "inputs": [
                        {"total_electricity_MWh": round(total_elec_mwh, 4), "conversion": conv_elec},
                        {"contractual_renewable_MWh": round(ren_mwh, 4), "factor": "EF_S2_RENEWABLE_PPA_MWH (0.0)"},
                        {"uncovered_MWh": round(uncovered_mwh, 4), "residual_factor": res_factor["value"]},
                    ],
                    "emission_factor_id": res_fid,
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": f"{res_factor['source']} + GHG Protocol Scope 2 Guidance",
                    "result_value": mkt_tco2e,
                    "result_unit": "tCO2e",
                    "calculation_steps": [
                        f"Total electricity: {total_elec_mwh:.4f} MWh",
                        f"Contractual renewable electricity (PPA/I-REC): {ren_mwh:.4f} MWh @ 0.0 tCO2e/MWh",
                        f"Uncovered grid electricity: {uncovered_mwh:.4f} MWh * {res_factor['value']} = {mkt_tco2e:.4f} tCO2e",
                    ],
                }
            )

        # --- Scope 3 Categories ---
        scope3_total = 0.0
        scope3_parts: List[Dict[str, Any]] = []
        s3_specs = [
            ("business_travel_pkm", "passenger-km", "EF_S3_BUSINESS_TRAVEL_AIR_PKM"),
            ("employee_commuting_km", "km", "EF_S3_COMMUTING_CAR_KM"),
            ("waste_landfill_tonnes", "tonnes", "EF_S3_WASTE_LANDFILL_TONNE"),
            ("waste_recycled_tonnes", "tonnes", "EF_S3_WASTE_RECYCLED_TONNE"),
            ("purchased_goods_usd", "USD", "EF_S3_PURCHASED_GOODS_USD"),
            ("freight_road_tkm", "tonne-km", "EF_S3_FREIGHT_ROAD_TKM"),
        ]
        for key, expected_u, fid in s3_specs:
            item = metrics.get(key)
            if item and item.get("value") is not None:
                calc = self.calculate_activity(
                    metric_key=f"calc_{key}_tco2e",
                    activity_value=float(item["value"]),
                    activity_unit=item.get("unit") or expected_u,
                    factor_id=fid,
                    source_refs=item.get("sources", []),
                )
                results.append(calc)
                scope3_total += calc["result_value"]
                scope3_parts.append({"metric": key, "tco2e": calc["result_value"], "factor_id": fid})

        if scope3_parts:
            results.append(
                {
                    "metric_key": "scope_3_tco2e",
                    "scope": "Scope 3",
                    "formula": "SUM(Scope 3 Category emissions)",
                    "inputs": scope3_parts,
                    "emission_factor_id": "MULTI_S3_DEFRA_EPA",
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": "UK DESNZ/DEFRA 2024 & US EPA USEEIO v2.0",
                    "result_value": round(scope3_total, 4),
                    "result_unit": "tCO2e",
                    "calculation_steps": [
                        "Sum of Scope 3 categories: "
                        + " + ".join(f"{p['metric']}({p['tco2e']})" for p in scope3_parts)
                        + f" = {round(scope3_total, 4)} tCO2e"
                    ],
                }
            )

        # --- Intensity & Operational KPIs ---
        total_s1_s2_loc = round(scope1_total + s2_loc_val, 4)
        if scope1_parts or s2_loc_val > 0:
            results.append(
                {
                    "metric_key": "scope_1_2_location_total_tco2e",
                    "scope": "Combined Scope 1+2",
                    "formula": "scope_1_tco2e + scope_2_location_tco2e",
                    "inputs": [{"scope_1": round(scope1_total, 4)}, {"scope_2_location": round(s2_loc_val, 4)}],
                    "emission_factor_id": "COMPOSITE",
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": "GHG Protocol Corporate Standard",
                    "result_value": total_s1_s2_loc,
                    "result_unit": "tCO2e",
                    "calculation_steps": [f"{scope1_total:.4f} + {s2_loc_val:.4f} = {total_s1_s2_loc:.4f} tCO2e"],
                }
            )

        emp_item = metrics.get("total_employees")
        if emp_item and emp_item.get("value") and float(emp_item["value"]) > 0 and total_s1_s2_loc > 0:
            emps = float(emp_item["value"])
            per_fte = round(total_s1_s2_loc / emps, 4)
            results.append(
                {
                    "metric_key": "ghg_intensity_per_employee",
                    "scope": "Intensity KPI",
                    "formula": "(scope_1_tco2e + scope_2_location_tco2e) / total_employees",
                    "inputs": [{"s1_s2_tco2e": total_s1_s2_loc}, {"total_employees": emps}],
                    "emission_factor_id": "KPI_INTENSITY_FTE",
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": "GRI 305-4 / BRSR Principle 6",
                    "result_value": per_fte,
                    "result_unit": "tCO2e/employee",
                    "calculation_steps": [f"{total_s1_s2_loc:.4f} tCO2e / {emps:.0f} FTE = {per_fte:.4f} tCO2e/employee"],
                }
            )

        rev_item = metrics.get("revenue_musd")
        if rev_item and rev_item.get("value") and float(rev_item["value"]) > 0 and total_s1_s2_loc > 0:
            rev = float(rev_item["value"])
            per_musd = round(total_s1_s2_loc / rev, 4)
            results.append(
                {
                    "metric_key": "ghg_intensity_revenue",
                    "scope": "Intensity KPI",
                    "formula": "(scope_1_tco2e + scope_2_location_tco2e) / revenue_musd",
                    "inputs": [{"s1_s2_tco2e": total_s1_s2_loc}, {"revenue_musd": rev}],
                    "emission_factor_id": "KPI_INTENSITY_REV",
                    "emission_factor_version": self.registry_version,
                    "emission_factor_source": "BRSR Core / IFRS S2",
                    "result_value": per_musd,
                    "result_unit": "tCO2e/MUSD",
                    "calculation_steps": [f"{total_s1_s2_loc:.4f} tCO2e / {rev:.2f} MUSD = {per_musd:.4f} tCO2e/MUSD"],
                }
            )

        if elec_item and elec_item.get("value") and ren_item and ren_item.get("value") is not None:
            tot_mwh, _, _ = convert_unit(float(elec_item["value"]), elec_item.get("unit") or "MWh", "MWh")
            ren_mwh, _, _ = convert_unit(float(ren_item["value"]), ren_item.get("unit") or "MWh", "MWh")
            if tot_mwh > 0:
                ren_pct = round((ren_mwh / tot_mwh) * 100.0, 2)
                results.append(
                    {
                        "metric_key": "renewable_energy_pct",
                        "scope": "Energy KPI",
                        "formula": "(renewable_electricity_mwh / electricity_purchased_mwh) * 100",
                        "inputs": [{"renewable_mwh": ren_mwh}, {"total_mwh": tot_mwh}],
                        "emission_factor_id": "KPI_RENEWABLE_SHARE",
                        "emission_factor_version": self.registry_version,
                        "emission_factor_source": "BRSR P6-E1 / RE100",
                        "result_value": ren_pct,
                        "result_unit": "%",
                        "calculation_steps": [f"({ren_mwh:.2f} / {tot_mwh:.2f}) * 100 = {ren_pct:.2f}%"],
                    }
                )

        water_w = metrics.get("water_withdrawal_m3")
        water_r = metrics.get("water_recycled_m3")
        if water_w and water_w.get("value") and water_r and water_r.get("value") is not None:
            ww = float(water_w["value"])
            wr = float(water_r["value"])
            if ww > 0:
                w_pct = round((wr / ww) * 100.0, 2)
                results.append(
                    {
                        "metric_key": "water_recycling_pct",
                        "scope": "Water KPI",
                        "formula": "(water_recycled_m3 / water_withdrawal_m3) * 100",
                        "inputs": [{"water_recycled_m3": wr}, {"water_withdrawal_m3": ww}],
                        "emission_factor_id": "KPI_WATER_RECYCLE",
                        "emission_factor_version": self.registry_version,
                        "emission_factor_source": "GRI 303 / BRSR P6-E2",
                        "result_value": w_pct,
                        "result_unit": "%",
                        "calculation_steps": [f"({wr:.2f} / {ww:.2f}) * 100 = {w_pct:.2f}%"],
                    }
                )

        waste_tot = metrics.get("waste_total_tonnes")
        waste_rec = metrics.get("waste_recycled_tonnes")
        if waste_tot and waste_tot.get("value") and waste_rec and waste_rec.get("value") is not None:
            wt = float(waste_tot["value"])
            wr = float(waste_rec["value"])
            if wt > 0:
                div_pct = round((wr / wt) * 100.0, 2)
                results.append(
                    {
                        "metric_key": "waste_diversion_pct",
                        "scope": "Waste KPI",
                        "formula": "(waste_recycled_tonnes / waste_total_tonnes) * 100",
                        "inputs": [{"waste_recycled_tonnes": wr}, {"waste_total_tonnes": wt}],
                        "emission_factor_id": "KPI_WASTE_DIVERSION",
                        "emission_factor_version": self.registry_version,
                        "emission_factor_source": "GRI 306-4 / BRSR P6-E9",
                        "result_value": div_pct,
                        "result_unit": "%",
                        "calculation_steps": [f"({wr:.2f} / {wt:.2f}) * 100 = {div_pct:.2f}%"],
                    }
                )

        return results
