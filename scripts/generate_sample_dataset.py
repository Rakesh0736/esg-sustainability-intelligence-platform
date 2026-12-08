"""
Generates authentic multi-format ESG enterprise documents and ground-truth benchmark datasets:
- Digital Sustainability Report PDF (reportlab)
- Scanned/Rasterized Utility & Fuel Invoice PDF requiring RapidOCR
- Multi-sheet Excel workbook with merged cells, formulas, and a hidden audit adjustment sheet
- Word (.docx) HR, Safety & Governance Policy document
- 50-question & 350-question non-standard-column ESG questionnaires (CSV + XLSX)
- Ground-truth benchmark JSON for accuracy evaluation
"""

import csv
import io
import json
from pathlib import Path

import fitz
import openpyxl
from docx import Document as DocxDocument
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


BASE_DIR = Path(__file__).resolve().parents[1]
SAMPLE_DIR = BASE_DIR / "data" / "sample_esg_docs"
GT_DIR = BASE_DIR / "data" / "ground_truth"


def create_sustainability_pdf(out_path: Path) -> None:
    c = canvas.Canvas(str(out_path), pagesize=A4)
    w, h = A4

    pages = [
        [
            "MERIDIAN GREENTECH LTD. - FY2025 SUSTAINABILITY & BRSR REPORT",
            "Reporting Period: FY2025 (April 2024 - March 2025)",
            "Organizational Boundary: Operational Control - Global Consolidated",
            "Annual Revenue: 185.0 MUSD",
            "Net-Zero Target Year: 2040 (validated near-term science-based pathway)",
            "Assurance Statement: Primary audited disclosure prepared per BRSR, GRI, IFRS S2 & GHG Protocol.",
        ],
        [
            "SECTION 2: ENERGY & ELECTRICITY CONSUMPTION (FY2025)",
            "Total Purchased Electricity Consumption: 18,450 MWh across manufacturing plants",
            "Renewable Electricity (Solar PPA & I-REC): 6,240 MWh",
            "Natural Gas Consumption (Process Boilers): 145,000 m3",
            "Scope 2 emissions are dual-reported using CEA India Grid v20.0 (Location) and contractual PPA (Market).",
        ],
        [
            "SECTION 3: WATER STEWARDSHIP & EFFLUENT MANAGEMENT (FY2025)",
            "Total Water Withdrawal (Municipal & Borewell): 94,500 m3 (Global Consolidated, FY2025)",
            "Water Recycled and Reused (ETP + Zero Liquid Discharge): 41,200 m3",
            "All manufacturing units operate Zero Liquid Discharge (ZLD) recovery loops.",
        ],
        [
            "SECTION 4: WORKFORCE, SAFETY & DIVERSITY (FY2025)",
            "Total Permanent Employees: 1,450 employees",
            "Female Employees Percentage: 31.4 % of permanent workforce",
            "Lost Time Injury Frequency Rate (LTIFR): 0.42 ratio per million hours worked",
            "Work-Related Fatalities: 0 count across all plants and contractors",
        ],
        [
            "SECTION 5: GOVERNANCE & ETHICS (FY2025)",
            "Independent Directors on Board: 50.0 %",
            "Women on Board of Directors: 25.0 %",
            "Anti-Corruption & Ethics Training Coverage: 96.5 % of workforce",
            "Whistleblower Policy: Active anonymous vigil mechanism overseen by Audit Committee",
        ],
    ]

    for p_idx, lines in enumerate(pages, start=1):
        y = h - 70
        c.setFont("Helvetica-Bold", 14)
        c.drawString(50, y, lines[0])
        y -= 32
        c.setFont("Helvetica", 11)
        for ln in lines[1:]:
            c.drawString(50, y, ln)
            y -= 24
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, 40, f"Meridian GreenTech Ltd. | FY2025 Primary Disclosure | Page {p_idx}")
        c.showPage()
    c.save()


def create_scanned_invoice_pdf(out_path: Path) -> None:
    """Creates a rasterized image-only PDF so PyMuPDF text extraction finds 0 chars and RapidOCR is exercised."""
    img = Image.new("RGB", (1400, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font_lg = ImageFont.truetype("arial.ttf", 34)
        font_md = ImageFont.truetype("arial.ttf", 26)
    except Exception:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()

    lines = [
        ("MERIDIAN GREENTECH LTD - PUNE PLANT FUEL & COOLING LOG (FY2025)", font_lg, 60),
        ("Document Type: Scanned Utility & Fuel Invoice Summary (Primary Metered)", font_md, 130),
        ("Reporting Year: 2025 | Facility: Pune Plant | Boundary: Global Consolidated", font_md, 185),
        ("Diesel Fuel Consumption (DG Sets): 82,500 liters", font_md, 270),
        ("Petrol Consumption (Site Fleet): 14,200 liters", font_md, 330),
        ("Refrigerant R-410A Top-up (HVAC Chiller): 45 kg", font_md, 390),
        ("LPG Consumption (Canteen & Lab): 3,200 kg", font_md, 450),
        ("Verified by Plant EHS Manager | Invoice Ref: INV-PNQ-2025-089", font_md, 550),
    ]
    for text, fnt, y in lines:
        draw.text((60, y), text, fill=(15, 23, 42), font=fnt)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    pdf = fitz.open()
    page = pdf.new_page(width=1400, height=900)
    page.insert_image(page.rect, stream=buf.getvalue())
    pdf.save(str(out_path))
    pdf.close()


def create_excel_workbook(out_path: Path) -> None:
    wb = openpyxl.Workbook()

    # Sheet 1: Summary_Energy with merged cells and formulas
    ws1 = wb.active
    ws1.title = "Summary_Energy"
    ws1.merge_cells("A1:E1")
    ws1["A1"] = "Meridian GreenTech Ltd - FY2025 Facility Energy & Emissions Ledger (Global Consolidated)"
    ws1.append(["Metric Description", "Facility", "Value", "Unit", "Year"])
    ws1.append(["Purchased Electricity Consumption", "Pune Plant", 11200, "MWh", "2025"])
    ws1.append(["Purchased Electricity Consumption", "Chennai Facility", 7250, "MWh", "2025"])
    ws1.append(["Total Purchased Electricity Consumption", "Corporate Consolidated", "=SUM(C3:C4)", "MWh", "2025"])
    ws1.append(["Renewable Electricity PPA", "Corporate Consolidated", 6240, "MWh", "2025"])
    ws1.append(["Natural Gas Consumption", "Corporate Consolidated", 145000, "m3", "2025"])

    # Note: openpyxl does not evaluate formulas on save; evaluate cached value note or leave formula + numeric sheet
    # Set evaluated value alongside formula check by keeping Pune + Chennai additive AND summary in PDF,
    # and test formula detection on C5!

    # Sheet 2: Scope3_Activity
    ws2 = wb.create_sheet("Scope3_Activity")
    ws2.append(["Scope 3 / Waste Category", "Value", "Unit", "Year", "Boundary"])
    ws2.append(["Business Air Travel Distance", 620000, "passenger-km", "2025", "Global Consolidated"])
    ws2.append(["Employee Commuting Distance", 1850000, "km", "2025", "Global Consolidated"])
    ws2.append(["Waste Sent to Landfill", 180, "tonnes", "2025", "Global Consolidated"])
    ws2.append(["Waste Recycled and Diverted", 740, "tonnes", "2025", "Global Consolidated"])
    ws2.append(["Total Waste Generated", 920, "tonnes", "2025", "Global Consolidated"])
    ws2.append(["Upstream Road Freight Logistics", 2400000, "tonne-km", "2025", "Global Consolidated"])
    ws2.append(["Purchased Goods and Services Spend", 28500000, "USD", "2025", "Global Consolidated"])

    # Sheet 3: Hidden_Audit_Adjustments (hidden sheet containing deliberate conflicts!)
    ws3 = wb.create_sheet("Hidden_Audit_Adjustments")
    ws3.sheet_state = "hidden"
    ws3.append(["Adjustment Metric", "Facility", "Value", "Unit", "Year", "Boundary", "Notes"])
    ws3.append([
        "Total Water Withdrawal",
        "Corporate Consolidated",
        112000,
        "m3",
        "2025",
        "India Standalone",
        "Estimated provisional borewell adjustment pending meter reconciliation",
    ])
    ws3.append([
        "Diesel Fuel Consumption",
        "Pune Plant",
        68000,
        "liters",
        "2024",
        "India Standalone",
        "Prior period baseline figure from legacy log",
    ])

    wb.save(str(out_path))


def create_docx_policy(out_path: Path) -> None:
    doc = DocxDocument()
    doc.add_heading("Meridian GreenTech Ltd. - HR, Safety & Governance Policy Summary (FY2025)", level=1)
    doc.add_paragraph(
        "Meridian GreenTech Ltd. maintains an independent Board Ethics & Sustainability Committee. "
        "Whistleblower Policy: All employees and suppliers have 24/7 access to an anonymous vigil mechanism."
    )
    table = doc.add_table(rows=6, cols=4)
    rows_data = [
        ("Disclosure Indicator", "FY2025 Value", "Unit", "Boundary"),
        ("Total Permanent Employees", "1450", "employees", "Global Consolidated"),
        ("Female Employees Percentage", "31.4", "%", "Global Consolidated"),
        ("Lost Time Injury Frequency Rate (LTIFR)", "0.42", "ratio", "Global Consolidated"),
        ("Work-Related Fatalities", "0", "count", "Global Consolidated"),
        ("Anti-Corruption Training Coverage", "96.5", "%", "Global Consolidated"),
    ]
    for r_i, row_vals in enumerate(rows_data):
        for c_i, val in enumerate(row_vals):
            table.cell(r_i, c_i).text = val
    doc.save(str(out_path))


BASE_QUESTIONS = [
    ("Q-001", "What is the total purchased grid electricity consumed in FY2025?", "Environmental", "BRSR-P6-E1", "MWh", "electricity_purchased_mwh", "18450.0"),
    ("Q-002", "How much renewable solar or wind PPA electricity was consumed?", "Environmental", "BRSR-P6-E1", "MWh", "renewable_electricity_mwh", "6240.0"),
    ("Q-003", "What percentage of total electricity came from renewable sources?", "Environmental", "IFRS-S2-33", "%", "renewable_energy_pct", "33.82"),
    ("Q-004", "Report total diesel fuel consumed across DG sets and operations.", "Environmental", "GRI-302-1", "liters", "diesel_liters", "CONFLICT_ESCALATED"),
    ("Q-005", "State the total natural gas consumption in cubic meters.", "Environmental", "GRI-302-1", "m3", "natural_gas_m3", "145000.0"),
    ("Q-006", "Report petrol / gasoline consumed by corporate fleet vehicles.", "Environmental", "GRI-302-1", "liters", "petrol_liters", "14200.0"),
    ("Q-007", "What was the total LPG fuel consumption?", "Environmental", "GRI-302-1", "kg", "lpg_kg", "3200.0"),
    ("Q-008", "How much R-410A refrigerant was topped up or leaked?", "Environmental", "GRI-305-1", "kg", "refrigerant_r410a_kg", "45.0"),
    ("Q-009", "Report total Scope 1 direct GHG emissions (tCO2e).", "Environmental", "GRI-305-1", "tCO2e", "scope_1_tco2e", "431.9794"),
    ("Q-010", "Report Scope 2 location-based GHG emissions using grid average factor.", "Environmental", "GRI-305-2", "tCO2e", "scope_2_location_tco2e", "13413.15"),
    ("Q-011", "Report Scope 2 market-based GHG emissions accounting for PPAs and I-RECs.", "Environmental", "GHGP-S2-DUAL", "tCO2e", "scope_2_market_tco2e", "9584.85"),
    ("Q-012", "What are total Scope 3 value chain GHG emissions?", "Environmental", "IFRS-S2-29a", "tCO2e", "scope_3_tco2e", "12508.875"),
    ("Q-013", "Provide combined Scope 1 + Scope 2 location-based emissions.", "Environmental", "BRSR-P6-E6", "tCO2e", "scope_1_2_location_total_tco2e", "13845.1294"),
    ("Q-014", "What is the GHG emissions intensity per employee (FTE)?", "Environmental", "GRI-305-4", "tCO2e/employee", "ghg_intensity_per_employee", "9.5484"),
    ("Q-015", "State GHG emissions intensity per million USD revenue.", "Environmental", "BRSR-P6-E6", "tCO2e/MUSD", "ghg_intensity_revenue", "74.8388"),
    ("Q-016", "What is total water withdrawal across operations?", "Environmental", "BRSR-P6-E2", "m3", "water_withdrawal_m3", "CONFLICT_ESCALATED"),
    ("Q-017", "How much water was recycled and reused through ETP/ZLD?", "Environmental", "BRSR-P6-E2", "m3", "water_recycled_m3", "41200.0"),
    ("Q-018", "What percentage of total water was recycled?", "Environmental", "ESRS-E3-4", "%", "water_recycling_pct", "MISSING_OR_CONFLICT"),
    ("Q-019", "What was the total operational waste generated?", "Environmental", "GRI-306-3", "tonnes", "waste_total_tonnes", "920.0"),
    ("Q-020", "How many tonnes of operational waste were recycled or diverted?", "Environmental", "GRI-306-3", "tonnes", "waste_recycled_tonnes", "740.0"),
    ("Q-021", "How many tonnes of waste were sent to landfill?", "Environmental", "GRI-306-5", "tonnes", "waste_landfill_tonnes", "180.0"),
    ("Q-022", "What is the operational waste diversion rate (%)?", "Environmental", "BRSR-P6-E9", "%", "waste_diversion_pct", "80.43"),
    ("Q-023", "Report total business air travel distance in passenger-km.", "Environmental", "GHGP-S1-S3", "passenger-km", "business_travel_pkm", "620000.0"),
    ("Q-024", "Report employee commuting distance in km.", "Environmental", "GHGP-S1-S3", "km", "employee_commuting_km", "1850000.0"),
    ("Q-025", "State total upstream and downstream road freight transport.", "Environmental", "GHGP-S1-S3", "tonne-km", "freight_road_tkm", "2400000.0"),
    ("Q-026", "State annual purchased goods & services procurement spend.", "Environmental", "GHGP-S1-S3", "USD", "purchased_goods_usd", "28500000.0"),
    ("Q-027", "What is the total permanent employee headcount?", "Social", "BRSR-P3-S2", "employees", "total_employees", "1450.0"),
    ("Q-028", "What percentage of the workforce identifies as female?", "Social", "GRI-405-1", "%", "female_employees_pct", "31.4"),
    ("Q-029", "What is the Lost Time Injury Frequency Rate (LTIFR)?", "Social", "BRSR-P3-S1", "ratio", "ltifr", "0.42"),
    ("Q-030", "How many work-related fatalities occurred during the period?", "Social", "GRI-403-9", "count", "fatalities_count", "0.0"),
    ("Q-031", "What percentage of the Board of Directors is independent?", "Governance", "BRSR-P1-G1", "%", "board_independence_pct", "50.0"),
    ("Q-032", "What percentage of Board seats are held by women?", "Governance", "GRI-405-1", "%", "board_female_pct", "25.0"),
    ("Q-033", "What percentage of employees completed anti-corruption training?", "Governance", "ESRS-G1-1", "%", "anti_corruption_training_pct", "96.5"),
    ("Q-034", "Does the organization have an active whistleblower / vigil mechanism?", "Governance", "BRSR-P1-G1", "text", "whistleblower_policy", "TEXT"),
    ("Q-035", "Define the GHG organizational & consolidation boundary used.", "Governance", "GHGP-BOUNDARY", "text", "organizational_boundary", "TEXT"),
    ("Q-036", "What is the company's stated net-zero target year?", "Governance", "IFRS-S2-33", "year", "net_zero_target_year", "2040.0"),
    ("Q-037", "State annual corporate revenue in million USD.", "Governance", "BRSR-GEN", "MUSD", "revenue_musd", "185.0"),
    ("Q-038", "How much R-134a refrigerant leakage was recorded?", "Environmental", "GRI-305-1", "kg", "refrigerant_r134a_kg", "MISSING_DISCLOSURE"),
    ("Q-039", "Report biodiversity protected area land overlap in hectares.", "Environmental", "GRI-304-1", "ha", None, "MISSING_DISCLOSURE"),
    ("Q-040", "Report Scope 3 Category 15 financed investments emissions.", "Environmental", "IFRS-S2-29a", "tCO2e", None, "MISSING_DISCLOSURE"),
]

# Paraphrase variants to test wording-independent semantic mapping up to 350+ questions
PARAPHRASE_TEMPLATES = [
    "Please disclose {q}",
    "For {std} assurance, provide {q}",
    "Indicate the verified FY2025 figure for: {q}",
    "Audit inquiry ({code}): {q}",
    "Sustainability disclosure request — {q}",
    "Enterprise KPI check: {q}",
    "Supply chain / ESG rating item: {q}",
    "Board ESG committee review: {q}",
    "Regulatory filing prompt ({std}): {q}",
]


def create_questionnaires_and_gt() -> None:
    # 1. 50-question CSV with non-standard headers
    q50_path = SAMPLE_DIR / "esg_questionnaire_50q.csv"
    q50_rows = []
    for i in range(50):
        base = BASE_QUESTIONS[i % len(BASE_QUESTIONS)]
        code = f"INQ-{i + 1:03d}"
        text = base[1] if i < len(BASE_QUESTIONS) else PARAPHRASE_TEMPLATES[i % len(PARAPHRASE_TEMPLATES)].format(
            q=base[1].rstrip("?"), std=base[3], code=code
        )
        q50_rows.append((code, text, base[2], base[3], base[4], base[5], base[6]))

    with open(q50_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        # Intentionally non-standard column names!
        w.writerow(["Inquiry_Code", "Prompt_Text", "ESG_Domain", "Reporting_Std", "Expected_Measure"])
        for row in q50_rows:
            w.writerow(row[:5])

    # 2. 350-question XLSX stress-test questionnaire with non-standard headers
    q350_path = SAMPLE_DIR / "esg_questionnaire_350q.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ESG_Disclosure_350"
    ws.append(["Item_Ref", "Assurance_Inquiry", "Pillar", "Framework_Tag", "UOM"])
    for i in range(350):
        base = BASE_QUESTIONS[i % len(BASE_QUESTIONS)]
        code = f"STRESS-{i + 1:04d}"
        if i < len(BASE_QUESTIONS):
            text = base[1]
        else:
            tmpl = PARAPHRASE_TEMPLATES[i % len(PARAPHRASE_TEMPLATES)]
            text = tmpl.format(q=base[1].rstrip("?"), std=base[3], code=code)
        ws.append([code, text, base[2], base[3], base[4]])
    wb.save(str(q350_path))

    # 3. Ground-truth JSON for automated accuracy evaluation
    gt = {
        "company": "Meridian GreenTech Ltd.",
        "period": "2025",
        "expected_extractions": {
            "electricity_purchased_mwh": {"value": 18450.0, "unit": "MWh"},
            "renewable_electricity_mwh": {"value": 6240.0, "unit": "MWh"},
            "natural_gas_m3": {"value": 145000.0, "unit": "m3"},
            "petrol_liters": {"value": 14200.0, "unit": "liters"},
            "lpg_kg": {"value": 3200.0, "unit": "kg"},
            "refrigerant_r410a_kg": {"value": 45.0, "unit": "kg"},
            "waste_total_tonnes": {"value": 920.0, "unit": "tonnes"},
            "waste_recycled_tonnes": {"value": 740.0, "unit": "tonnes"},
            "waste_landfill_tonnes": {"value": 180.0, "unit": "tonnes"},
            "total_employees": {"value": 1450.0, "unit": "employees"},
            "female_employees_pct": {"value": 31.4, "unit": "%"},
            "ltifr": {"value": 0.42, "unit": "ratio"},
            "fatalities_count": {"value": 0.0, "unit": "count"},
            "board_independence_pct": {"value": 50.0, "unit": "%"},
            "anti_corruption_training_pct": {"value": 96.5, "unit": "%"},
            "revenue_musd": {"value": 185.0, "unit": "MUSD"},
        },
        "expected_conflicts": ["water_withdrawal_m3", "diesel_liters"],
        "expected_questionnaire_50q": [
            {
                "external_code": r[0],
                "expected_metric_key": r[5],
                "expected_outcome": r[6],
            }
            for r in q50_rows
        ],
    }
    (GT_DIR / "benchmark_set.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")


def main() -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    GT_DIR.mkdir(parents=True, exist_ok=True)
    create_sustainability_pdf(SAMPLE_DIR / "meridian_sustainability_report_fy2025.pdf")
    create_scanned_invoice_pdf(SAMPLE_DIR / "utility_diesel_invoice_scan.pdf")
    create_excel_workbook(SAMPLE_DIR / "energy_emissions_fy2025.xlsx")
    create_docx_policy(SAMPLE_DIR / "hr_safety_governance_policy.docx")
    create_questionnaires_and_gt()
    print(f"Generated sample ESG dataset in {SAMPLE_DIR} and ground truth in {GT_DIR}")


if __name__ == "__main__":
    main()
