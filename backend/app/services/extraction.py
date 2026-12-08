import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz  # pymupdf
import numpy as np
import openpyxl
from docx import Document as DocxDocument
from PIL import Image

from app.services.calculator import canonical_unit, convert_unit


# Lazy-loaded RapidOCR engine to avoid cold-start penalty when not needed
_OCR_ENGINE = None


def get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr import RapidOCR
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def run_ocr_on_image_bytes(image_bytes: bytes) -> str:
    engine = get_ocr_engine()
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    arr = np.array(img)
    result = engine(arr)
    # RapidOCR v3 returns RapidOCROutput with .txts or tuple/list
    if hasattr(result, "txts") and result.txts:
        return "\n".join(str(t) for t in result.txts)
    if isinstance(result, (list, tuple)) and len(result) > 0 and result[0]:
        lines = []
        for item in result[0]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                lines.append(str(item[1]))
        return "\n".join(lines)
    return ""


# Canonical ESG metric catalog with keyword patterns for universal extraction & semantic mapping
METRIC_CATALOG: List[Dict[str, Any]] = [
    {
        "metric_key": "electricity_purchased_mwh",
        "label": "Total Purchased Electricity Consumption",
        "category": "Environmental",
        "default_unit": "MWh",
        "patterns": [r"purchased\s+electricity", r"grid\s+electricity", r"total\s+electricity\s+consum", r"electricity\s+consumption"],
    },
    {
        "metric_key": "renewable_electricity_mwh",
        "label": "Renewable / Solar / Wind Electricity (PPA/I-REC)",
        "category": "Environmental",
        "default_unit": "MWh",
        "patterns": [r"renewable\s+electricity", r"solar\s+electricity", r"wind\s+electricity", r"green\s+power", r"ppa\s+electricity", r"renewable\s+energy\s+consum"],
    },
    {
        "metric_key": "diesel_liters",
        "label": "Diesel Fuel Consumption (DG Sets & Fleet)",
        "category": "Environmental",
        "default_unit": "liters",
        "patterns": [r"diesel\s+consum", r"diesel\s+fuel", r"hsd\s+diesel", r"diesel\s+used", r"fleet\s+diesel"],
    },
    {
        "metric_key": "natural_gas_m3",
        "label": "Natural Gas Consumption",
        "category": "Environmental",
        "default_unit": "m3",
        "patterns": [r"natural\s+gas", r"png\s+consumption", r"cng\s+consumption"],
    },
    {
        "metric_key": "petrol_liters",
        "label": "Petrol / Gasoline Consumption",
        "category": "Environmental",
        "default_unit": "liters",
        "patterns": [r"petrol\s+consum", r"gasoline\s+consum"],
    },
    {
        "metric_key": "lpg_kg",
        "label": "LPG Consumption",
        "category": "Environmental",
        "default_unit": "kg",
        "patterns": [r"lpg\s+consum", r"liquefied\s+petroleum\s+gas"],
    },
    {
        "metric_key": "refrigerant_r410a_kg",
        "label": "Refrigerant R-410A Leakage/Top-up",
        "category": "Environmental",
        "default_unit": "kg",
        "patterns": [r"r-?410a", r"refrigerant\s+r410a"],
    },
    {
        "metric_key": "refrigerant_r134a_kg",
        "label": "Refrigerant R-134a Leakage/Top-up",
        "category": "Environmental",
        "default_unit": "kg",
        "patterns": [r"r-?134a", r"refrigerant\s+r134a"],
    },
    {
        "metric_key": "scope_1_tco2e",
        "label": "Direct Scope 1 GHG Emissions",
        "category": "Environmental",
        "default_unit": "tCO2e",
        "patterns": [r"scope\s*1\s*(?:ghg|co2e?|emissions)?", r"direct\s+(?:ghg\s+)?emissions"],
    },
    {
        "metric_key": "scope_2_location_tco2e",
        "label": "Scope 2 GHG Emissions (Location-Based)",
        "category": "Environmental",
        "default_unit": "tCO2e",
        "patterns": [r"scope\s*2\s*(?:location|loc)", r"location[- ]based\s+scope\s*2"],
    },
    {
        "metric_key": "scope_2_market_tco2e",
        "label": "Scope 2 GHG Emissions (Market-Based)",
        "category": "Environmental",
        "default_unit": "tCO2e",
        "patterns": [r"scope\s*2\s*(?:market|mkt)", r"market[- ]based\s+scope\s*2"],
    },
    {
        "metric_key": "scope_3_tco2e",
        "label": "Scope 3 Value Chain GHG Emissions",
        "category": "Environmental",
        "default_unit": "tCO2e",
        "patterns": [r"scope\s*3\s*(?:ghg|emissions|total)?", r"value\s+chain\s+emissions"],
    },
    {
        "metric_key": "business_travel_pkm",
        "label": "Business Air Travel",
        "category": "Environmental",
        "default_unit": "passenger-km",
        "patterns": [r"business\s+(?:air\s+)?travel", r"air\s+travel\s+distance"],
    },
    {
        "metric_key": "employee_commuting_km",
        "label": "Employee Commuting Distance",
        "category": "Environmental",
        "default_unit": "km",
        "patterns": [r"employee\s+commut", r"staff\s+commuting"],
    },
    {
        "metric_key": "purchased_goods_usd",
        "label": "Purchased Goods & Services Spend",
        "category": "Environmental",
        "default_unit": "USD",
        "patterns": [r"purchased\s+goods", r"procurement\s+spend"],
    },
    {
        "metric_key": "freight_road_tkm",
        "label": "Upstream/Downstream Road Freight",
        "category": "Environmental",
        "default_unit": "tonne-km",
        "patterns": [r"road\s+freight", r"freight\s+transport", r"logistics\s+tkm"],
    },
    {
        "metric_key": "water_withdrawal_m3",
        "label": "Total Water Withdrawal",
        "category": "Environmental",
        "default_unit": "m3",
        "patterns": [r"water\s+withdrawal", r"total\s+water\s+consum", r"freshwater\s+intake"],
    },
    {
        "metric_key": "water_recycled_m3",
        "label": "Water Recycled & Reused",
        "category": "Environmental",
        "default_unit": "m3",
        "patterns": [r"water\s+recycl", r"reused\s+water", r"etp\s+recycled\s+water"],
    },
    {
        "metric_key": "waste_total_tonnes",
        "label": "Total Operational Waste Generated",
        "category": "Environmental",
        "default_unit": "tonnes",
        "patterns": [r"total\s+waste\s+generat", r"operational\s+waste"],
    },
    {
        "metric_key": "waste_recycled_tonnes",
        "label": "Waste Diverted / Recycled",
        "category": "Environmental",
        "default_unit": "tonnes",
        "patterns": [r"waste\s+recycl", r"waste\s+diverted"],
    },
    {
        "metric_key": "waste_landfill_tonnes",
        "label": "Waste Sent to Landfill",
        "category": "Environmental",
        "default_unit": "tonnes",
        "patterns": [r"waste\s+(?:sent\s+to\s+|to\s+)?landfill", r"landfilled\s+waste"],
    },
    {
        "metric_key": "total_employees",
        "label": "Total Permanent Employees (FTE)",
        "category": "Social",
        "default_unit": "employees",
        "patterns": [r"total\s+(?:permanent\s+)?employees", r"total\s+workforce", r"headcount", r"full[- ]time\s+employees"],
    },
    {
        "metric_key": "female_employees_pct",
        "label": "Female Employees Percentage",
        "category": "Social",
        "default_unit": "%",
        "patterns": [r"female\s+employees", r"women\s+in\s+workforce", r"gender\s+diversity\s*\(?%\)?", r"women\s+representation"],
    },
    {
        "metric_key": "board_female_pct",
        "label": "Women on Board of Directors (%)",
        "category": "Governance",
        "default_unit": "%",
        "patterns": [r"female\s+(?:board|directors)", r"women\s+on\s+board"],
    },
    {
        "metric_key": "ltifr",
        "label": "Lost Time Injury Frequency Rate (LTIFR)",
        "category": "Social",
        "default_unit": "ratio",
        "patterns": [r"ltifr", r"lost\s+time\s+injury\s+frequency"],
    },
    {
        "metric_key": "fatalities_count",
        "label": "Work-Related Fatalities",
        "category": "Social",
        "default_unit": "count",
        "patterns": [r"fatalit(?:y|ies)", r"workplace\s+deaths"],
    },
    {
        "metric_key": "board_independence_pct",
        "label": "Independent Directors on Board (%)",
        "category": "Governance",
        "default_unit": "%",
        "patterns": [r"board\s+independence", r"independent\s+directors"],
    },
    {
        "metric_key": "anti_corruption_training_pct",
        "label": "Anti-Corruption & Ethics Training Coverage (%)",
        "category": "Governance",
        "default_unit": "%",
        "patterns": [r"anti[- ]?corruption\s+training", r"ethics\s+training\s+coverage"],
    },
    {
        "metric_key": "revenue_musd",
        "label": "Annual Revenue (MUSD)",
        "category": "Governance",
        "default_unit": "MUSD",
        "patterns": [r"annual\s+revenue", r"total\s+revenue", r"turnover"],
    },
    {
        "metric_key": "whistleblower_policy",
        "label": "Whistleblower & Vigil Mechanism Policy",
        "category": "Governance",
        "default_unit": "text",
        "patterns": [r"whistleblower", r"vigil\s+mechanism"],
    },
    {
        "metric_key": "organizational_boundary",
        "label": "GHG Organizational & Consolidation Boundary",
        "category": "Governance",
        "default_unit": "text",
        "patterns": [r"organizational\s+boundary", r"operational\s+control", r"consolidation\s+approach"],
    },
    {
        "metric_key": "net_zero_target_year",
        "label": "Net-Zero / Decarbonization Target Year",
        "category": "Governance",
        "default_unit": "year",
        "patterns": [r"net[- ]?zero\s+target", r"carbon\s+neutral\s+by"],
    },
]


UNIT_REGEX = r"(passenger-km|tonne-km|kgCO2e|MTCO2e|tCO2e|tCO2|MWh|kWh|GWh|MMBtu|GJ|liters|litres|gallons|tonnes|tonne|MUSD|INR\s*Cr|USD|employees|hours|ratio|count|pkm|tkm|km|kL|m3|cbm|kg|MT|FTE|%|L)"
NUMBER_UNIT_RE = re.compile(rf"(?<![A-Za-z0-9_])([-+]?\d[\d,]*(?:\.\d+)?)(?:\s*\|\s*|\s*){UNIT_REGEX}?\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(202[0-6])\b")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()[:32]


def _detect_year(text: str, fallback: str) -> str:
    m = re.search(r"(?:FY|CY)?\s*(202[0-6])", text, re.IGNORECASE)
    return m.group(1) if m else fallback


def _detect_facility(text: str, fallback: str) -> str:
    low = text.lower()
    for pat in [
        r"(pune\s+plant(?:\s*-\s*\d+)?)",
        r"(chennai\s+(?:facility|plant))",
        r"(bengaluru\s+(?:campus|hq|r&d))",
        r"(hyderabad\s+unit)",
        r"(corporate\s+consolidated)",
    ]:
        m = re.search(pat, low)
        if m:
            return m.group(1).title()
    return fallback


def _detect_boundary(text: str) -> str:
    low = text.lower()
    if "india standalone" in low or "india operations" in low or "standalone" in low:
        return "India Standalone"
    if "equity share" in low:
        return "Equity Share"
    if "global consolidated" in low or "global operations" in low or "operational control" in low:
        return "Global Consolidated"
    return "Unspecified"


def _detect_estimated(text: str) -> bool:
    low = text.lower()
    return any(tok in low for tok in ["estimated", "extrapolated", "provisional", "approx", "budgeted"])


def _normalize_metric_value(val: Optional[float], unit: str, default_unit: str) -> Tuple[Optional[float], str]:
    if val is None:
        return None, default_unit
    cu = canonical_unit(unit) or default_unit
    du = canonical_unit(default_unit) or cu
    try:
        nv, nu, _ = convert_unit(val, cu, du)
        return round(nv, 4), nu
    except Exception:
        return round(val, 4), cu


def parse_metrics_from_line(
    line: str,
    page_or_cell_ref: str,
    default_company: str,
    default_period: str,
    default_facility: str,
    extraction_method: str,
    source_tier: str = "primary",
    is_hidden_sheet: bool = False,
    formula_text: Optional[str] = None,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    if not line or len(line.strip()) < 4:
        return results
    stripped = line.strip()
    # Skip section headings and table header rows so numbers like "SECTION 2:" or "Scope 3 / Waste Category" aren't misread as values
    if re.match(r"^(?:section\s+\d+|scope\s*3\s*/|adjustment\s+metric|metric\s+description|disclosure\s+indicator)", stripped, re.IGNORECASE):
        return results
    low = stripped.lower()

    for spec in METRIC_CATALOG:
        matched = any(re.search(pat, low) for pat in spec["patterns"])
        if not matched:
            continue

        year = _detect_year(line, default_period)
        facility = _detect_facility(line, default_facility)
        boundary = _detect_boundary(line)
        is_estimated = _detect_estimated(line)

        if spec["default_unit"] == "text":
            val_text = line.strip()[:220]
            results.append(
                {
                    "metric_key": spec["metric_key"],
                    "metric_label": spec["label"],
                    "category": spec["category"],
                    "value": None,
                    "value_text": val_text,
                    "unit": "text",
                    "normalized_value": None,
                    "normalized_unit": "text",
                    "year": year,
                    "facility": facility,
                    "company": default_company,
                    "boundary": boundary,
                    "is_estimated": is_estimated,
                    "is_hidden_sheet": is_hidden_sheet,
                    "formula_text": formula_text,
                    "page_or_cell_ref": page_or_cell_ref,
                    "raw_snippet": line.strip()[:400],
                    "extraction_method": extraction_method,
                    "confidence": 0.88 if not is_hidden_sheet else 0.92,
                    "source_tier": source_tier,
                }
            )
            continue

        # Look for number + optional unit AFTER the matched keyword or in the line
        # Strip year numbers (2020-2026) when searching for metric values unless unit == "year"
        candidate_matches = []
        for m in NUMBER_UNIT_RE.finditer(line):
            raw_num = m.group(1).replace(",", "")
            try:
                num_val = float(raw_num)
            except ValueError:
                continue
            unit_str = m.group(2) or ""
            if spec["default_unit"] != "year" and 2020 <= num_val <= 2026 and not unit_str:
                continue
            candidate_matches.append((num_val, unit_str, m.start()))

        if not candidate_matches:
            continue

        # Prefer match that has an explicit unit, else take the last/rightmost number in tabular/key-value lines
        with_unit = [c for c in candidate_matches if c[1]]
        chosen_val, chosen_unit, _ = with_unit[0] if with_unit else candidate_matches[-1]
        if not chosen_unit:
            chosen_unit = spec["default_unit"]

        norm_val, norm_unit = _normalize_metric_value(chosen_val, chosen_unit, spec["default_unit"])
        conf = 0.94 if with_unit else 0.84
        if extraction_method == "rapidocr":
            conf = round(conf - 0.05, 2)

        results.append(
            {
                "metric_key": spec["metric_key"],
                "metric_label": spec["label"],
                "category": spec["category"],
                "value": chosen_val,
                "value_text": f"{chosen_val} {chosen_unit}".strip(),
                "unit": canonical_unit(chosen_unit),
                "normalized_value": norm_val,
                "normalized_unit": norm_unit,
                "year": year,
                "facility": facility,
                "company": default_company,
                "boundary": boundary,
                "is_estimated": is_estimated,
                "is_hidden_sheet": is_hidden_sheet,
                "formula_text": formula_text,
                "page_or_cell_ref": page_or_cell_ref,
                "raw_snippet": line.strip()[:400],
                "extraction_method": extraction_method,
                "confidence": conf,
                "source_tier": source_tier,
            }
        )
    return results


class UniversalDocumentExtractor:
    """
    Extracts structured metrics and RAG chunks from:
    - Digital & scanned PDFs (PyMuPDF + RapidOCR fallback for image/scanned pages)
    - Multi-sheet Excel workbooks (merged cells, hidden sheets, formulas + evaluated values)
    - Word documents (.docx paragraphs & tables)
    - Images (.png/.jpg via RapidOCR)
    - CSV / JSON
    """

    def extract_file(
        self,
        file_path: Path,
        company: str = "Meridian GreenTech Ltd.",
        period: str = "2025",
        facility: str = "Corporate Consolidated",
        source_tier: str = "primary",
    ) -> Dict[str, Any]:
        suffix = file_path.suffix.lower()
        chunks: List[Dict[str, Any]] = []
        metrics: List[Dict[str, Any]] = []
        stats = {
            "ocr_pages_processed": 0,
            "hidden_sheets_inspected": 0,
            "merged_ranges_resolved": 0,
            "formulas_detected": 0,
        }

        if suffix == ".pdf":
            chunks, metrics, stats = self._extract_pdf(file_path, company, period, facility, source_tier, stats)
        elif suffix in (".xlsx", ".xlsm"):
            chunks, metrics, stats = self._extract_excel(file_path, company, period, facility, source_tier, stats)
        elif suffix == ".docx":
            chunks, metrics, stats = self._extract_docx(file_path, company, period, facility, source_tier, stats)
        elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff"):
            chunks, metrics, stats = self._extract_image(file_path, company, period, facility, source_tier, stats)
        elif suffix == ".csv":
            chunks, metrics, stats = self._extract_csv(file_path, company, period, facility, source_tier, stats)
        elif suffix == ".json":
            chunks, metrics, stats = self._extract_json(file_path, company, period, facility, source_tier, stats)
        else:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            chunks, metrics = self._process_text_lines(
                text.splitlines(), file_path.name, "txt:1", company, period, facility, "text_parser", source_tier
            )

        return {
            "chunks": chunks,
            "metrics": metrics,
            "stats": stats,
        }

    def _process_text_lines(
        self,
        lines: List[str],
        source_label: str,
        ref_prefix: str,
        company: str,
        period: str,
        facility: str,
        method: str,
        source_tier: str,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        chunks: List[Dict[str, Any]] = []
        metrics: List[Dict[str, Any]] = []
        clean_lines = [ln.strip() for ln in lines if ln.strip()]
        if clean_lines:
            joined = "\n".join(clean_lines)
            chunks.append(
                {
                    "source_label": source_label,
                    "source_tier": source_tier,
                    "company": company,
                    "period": _detect_year(joined, period),
                    "facility": _detect_facility(joined, facility),
                    "page_or_cell_ref": ref_prefix,
                    "text": joined,
                    "content_hash": _sha256_text(joined),
                }
            )
        for idx, line in enumerate(clean_lines, start=1):
            ref = f"{ref_prefix}:L{idx}"
            metrics.extend(
                parse_metrics_from_line(
                    line,
                    page_or_cell_ref=ref,
                    default_company=company,
                    default_period=period,
                    default_facility=facility,
                    extraction_method=method,
                    source_tier=source_tier,
                )
            )
        return chunks, metrics

    def _extract_pdf(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        chunks: List[Dict[str, Any]] = []
        metrics: List[Dict[str, Any]] = []
        doc = fitz.open(str(file_path))
        try:
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                page_ref = f"p.{page_idx + 1}"
                text = (page.get_text("text") or "").strip()
                method = "pymupdf_text"
                if len(text) < 25:
                    # Scanned page -> render high-DPI pixmap and run RapidOCR
                    pix = page.get_pixmap(dpi=200)
                    text = run_ocr_on_image_bytes(pix.tobytes("png"))
                    method = "rapidocr"
                    stats["ocr_pages_processed"] += 1

                p_chunks, p_metrics = self._process_text_lines(
                    text.splitlines(),
                    file_path.name,
                    page_ref,
                    company,
                    period,
                    facility,
                    method,
                    source_tier,
                )
                chunks.extend(p_chunks)
                metrics.extend(p_metrics)
        finally:
            doc.close()
        return chunks, metrics, stats

    def _extract_excel(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        chunks: List[Dict[str, Any]] = []
        metrics: List[Dict[str, Any]] = []
        wb_val = openpyxl.load_workbook(str(file_path), data_only=True)
        wb_frm = openpyxl.load_workbook(str(file_path), data_only=False)

        for sheet_name in wb_val.sheetnames:
            ws_val = wb_val[sheet_name]
            ws_frm = wb_frm[sheet_name]
            is_hidden = ws_val.sheet_state != "visible"
            if is_hidden:
                stats["hidden_sheets_inspected"] += 1

            # Build merged-cell value map from top-left cell
            merged_map: Dict[Tuple[int, int], Any] = {}
            for m_range in ws_val.merged_cells.ranges:
                stats["merged_ranges_resolved"] += 1
                top_val = ws_val.cell(m_range.min_row, m_range.min_col).value
                for r in range(m_range.min_row, m_range.max_row + 1):
                    for c in range(m_range.min_col, m_range.max_col + 1):
                        merged_map[(r, c)] = top_val

            headers: List[str] = []
            sheet_lines: List[str] = []
            for r_idx in range(1, ws_val.max_row + 1):
                row_vals = []
                row_formulas = []
                for c_idx in range(1, ws_val.max_column + 1):
                    val = ws_val.cell(r_idx, c_idx).value
                    if val is None and (r_idx, c_idx) in merged_map:
                        val = merged_map[(r_idx, c_idx)]
                    frm = ws_frm.cell(r_idx, c_idx).value
                    if isinstance(frm, str) and frm.startswith("="):
                        stats["formulas_detected"] += 1
                        row_formulas.append((c_idx, frm))
                    row_vals.append("" if val is None else str(val).strip())

                if not any(row_vals):
                    continue

                if r_idx == 1 or (not headers and sum(1 for v in row_vals if v) >= 2):
                    headers = row_vals

                # Construct readable line combining row text for metric parsing
                non_empty = [v for v in row_vals if v]
                line = " | ".join(non_empty)
                if is_hidden:
                    line = f"[HIDDEN SHEET: {sheet_name}] {line}"
                sheet_lines.append(line)

                # Determine exact cell reference of the numeric value cell if present
                cell_ref = f"{sheet_name}!A{r_idx}"
                for c_idx, raw_v in enumerate(row_vals, start=1):
                    if re.match(r"^-?\d[\d,]*(?:\.\d+)?$", raw_v):
                        col_letter = openpyxl.utils.get_column_letter(c_idx)
                        cell_ref = f"{sheet_name}!{col_letter}{r_idx}"
                        break

                formula_str = "; ".join(f"{openpyxl.utils.get_column_letter(c)}{r_idx}:{f}" for c, f in row_formulas) or None
                parsed = parse_metrics_from_line(
                    line,
                    page_or_cell_ref=cell_ref,
                    default_company=company,
                    default_period=period,
                    default_facility=facility,
                    extraction_method="openpyxl_hidden_aware" if is_hidden else "openpyxl",
                    source_tier=source_tier,
                    is_hidden_sheet=is_hidden,
                    formula_text=formula_str,
                )
                metrics.extend(parsed)

            if sheet_lines:
                joined = "\n".join(sheet_lines)
                chunks.append(
                    {
                        "source_label": f"{file_path.name}#{sheet_name}",
                        "source_tier": source_tier,
                        "company": company,
                        "period": _detect_year(joined, period),
                        "facility": _detect_facility(joined, facility),
                        "page_or_cell_ref": f"{sheet_name}!A1:{openpyxl.utils.get_column_letter(max(1, ws_val.max_column))}{ws_val.max_row}",
                        "text": joined,
                        "content_hash": _sha256_text(joined),
                    }
                )
        return chunks, metrics, stats

    def _extract_docx(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        doc = DocxDocument(str(file_path))
        chunks: List[Dict[str, Any]] = []
        metrics: List[Dict[str, Any]] = []

        para_lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        p_chunks, p_metrics = self._process_text_lines(
            para_lines, file_path.name, "docx:paragraphs", company, period, facility, "python_docx", source_tier
        )
        chunks.extend(p_chunks)
        metrics.extend(p_metrics)

        for t_idx, table in enumerate(doc.tables, start=1):
            table_lines = []
            for r_idx, row in enumerate(table.rows, start=1):
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                line = " | ".join(c for c in cells if c)
                if line:
                    table_lines.append(line)
                    metrics.extend(
                        parse_metrics_from_line(
                            line,
                            page_or_cell_ref=f"Table{t_idx}!R{r_idx}",
                            default_company=company,
                            default_period=period,
                            default_facility=facility,
                            extraction_method="python_docx_table",
                            source_tier=source_tier,
                        )
                    )
            if table_lines:
                joined = "\n".join(table_lines)
                chunks.append(
                    {
                        "source_label": f"{file_path.name}#Table{t_idx}",
                        "source_tier": source_tier,
                        "company": company,
                        "period": _detect_year(joined, period),
                        "facility": _detect_facility(joined, facility),
                        "page_or_cell_ref": f"Table{t_idx}",
                        "text": joined,
                        "content_hash": _sha256_text(joined),
                    }
                )
        return chunks, metrics, stats

    def _extract_image(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        img_bytes = file_path.read_bytes()
        text = run_ocr_on_image_bytes(img_bytes)
        stats["ocr_pages_processed"] += 1
        chunks, metrics = self._process_text_lines(
            text.splitlines(), file_path.name, "ocr:img1", company, period, facility, "rapidocr", source_tier
        )
        return chunks, metrics, stats

    def _extract_csv(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        lines: List[str] = []
        with open(file_path, "r", encoding="utf-8-sig", errors="ignore") as f:
            reader = csv.reader(f)
            for row in reader:
                joined = " | ".join(c.strip() for c in row if c.strip())
                if joined:
                    lines.append(joined)
        chunks, metrics = self._process_text_lines(
            lines, file_path.name, "csv", company, period, facility, "csv_parser", source_tier
        )
        return chunks, metrics, stats

    def _extract_json(self, file_path: Path, company: str, period: str, facility: str, source_tier: str, stats: Dict[str, int]):
        data = json.loads(file_path.read_text(encoding="utf-8"))
        lines = [f"{k}: {v}" for k, v in (data.items() if isinstance(data, dict) else enumerate(data))]
        chunks, metrics = self._process_text_lines(
            lines, file_path.name, "json", company, period, facility, "json_parser", source_tier
        )
        return chunks, metrics, stats
