"""
Generates fresh ready-to-upload ESG documents in data/upload_ready_samples/
for manual testing and demo video recording in the Document Hub.
"""

import csv
from pathlib import Path

import openpyxl
from docx import Document as DocxDocument
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


BASE_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = BASE_DIR / "data" / "upload_ready_samples"


def create_bengaluru_campus_pdf(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    _, h = A4
    lines = [
        "MERIDIAN GREENTECH LTD. - BENGALURU R&D CAMPUS ESG ADDENDUM (FY2025)",
        "Facility: Bengaluru Campus | Reporting Year: 2025 | Boundary: Global Consolidated",
        "Total Purchased Electricity Consumption: 3,420 MWh",
        "Renewable Electricity (Rooftop Solar): 1,280 MWh",
        "Water Withdrawal (Municipal Supply): 12,400 m3",
        "Water Recycled (STP Reuse): 7,850 m3",
        "Work-Related Fatalities: 0 count",
        "Lost Time Injury Frequency Rate (LTIFR): 0.28 ratio",
    ]
    y = h - 70
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, y, lines[0])
    y -= 32
    c.setFont("Helvetica", 11)
    for ln in lines[1:]:
        c.drawString(50, y, ln)
        y -= 24
    c.showPage()
    c.save()


def create_refrigerant_invoice_png(path: Path) -> None:
    img = Image.new("RGB", (1300, 700), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font_lg = ImageFont.truetype("arial.ttf", 32)
        font_md = ImageFont.truetype("arial.ttf", 24)
    except Exception:
        font_lg = ImageFont.load_default()
        font_md = ImageFont.load_default()

    items = [
        ("HVAC COOLING & REFRIGERANT LOG - FY2025", font_lg, 50),
        ("Company: Meridian GreenTech Ltd. | Facility: Chennai Facility | Year: 2025", font_md, 120),
        ("Refrigerant R-134a Top-up (Chiller #2): 18 kg", font_md, 200),
        ("Refrigerant R-410A Top-up: 12 kg", font_md, 260),
        ("Diesel Fuel Consumption (Backup Gen): 9,500 liters", font_md, 320),
        ("Authorized Vendor Sign-off: CoolTech Industrial Services", font_md, 410),
    ]
    for txt, fnt, y in items:
        draw.text((55, y), txt, fill=(20, 40, 30), font=fnt)
    img.save(str(path), format="PNG")


def create_supplier_audit_xlsx(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Facility_Waste_Water"
    ws.merge_cells("A1:E1")
    ws["A1"] = "FY2025 Facility Waste & Water Audit Ledger - Meridian GreenTech Ltd."
    ws.append(["Indicator", "Facility", "Value", "Unit", "Year"])
    ws.append(["Waste Diverted / Recycled", "Bengaluru Campus", 145, "tonnes", "2025"])
    ws.append(["Waste Sent to Landfill", "Bengaluru Campus", 22, "tonnes", "2025"])
    ws.append(["Total Waste Generated", "Bengaluru Campus", "=SUM(C3:C4)", "tonnes", "2025"])
    ws.append(["Business Air Travel", "Corporate Consolidated", 185000, "passenger-km", "2025"])

    ws_hidden = wb.create_sheet("Hidden_Provisional_Est")
    ws_hidden.sheet_state = "hidden"
    ws_hidden.append(["Indicator", "Facility", "Value", "Unit", "Year", "Boundary"])
    ws_hidden.append(["Total Water Withdrawal", "Bengaluru Campus", 15900, "m3", "2025", "India Standalone"])
    wb.save(str(path))


def create_board_governance_docx(path: Path) -> None:
    doc = DocxDocument()
    doc.add_heading("Board ESG Oversight & Diversity Certification (FY2025)", level=1)
    doc.add_paragraph(
        "Whistleblower Policy: Confidential 24x7 ethics hotline operated by Independent Audit Committee."
    )
    tbl = doc.add_table(rows=5, cols=4)
    rows = [
        ("Governance Metric", "Value", "Unit", "Year"),
        ("Independent Directors on Board", "54.5", "%", "2025"),
        ("Women on Board of Directors", "30.0", "%", "2025"),
        ("Anti-Corruption Training Coverage", "98.2", "%", "2025"),
        ("Net-Zero Target Year", "2040", "year", "2025"),
    ]
    for ri, rv in enumerate(rows):
        for ci, val in enumerate(rv):
            tbl.cell(ri, ci).text = val
    doc.save(str(path))


def create_custom_questionnaire_csv(path: Path) -> None:
    rows = [
        ["Ref_ID", "Sustainability_Prompt", "Pillar", "Standard", "Unit"],
        ["SUP-01", "Disclose total purchased grid electricity consumed in FY2025.", "E", "BRSR-P6-E1", "MWh"],
        ["SUP-02", "How much renewable solar/wind electricity was consumed?", "E", "GRI-302-1", "MWh"],
        ["SUP-03", "State total Scope 1 direct GHG emissions.", "E", "GRI-305-1", "tCO2e"],
        ["SUP-04", "Report Scope 2 location-based GHG emissions.", "E", "GRI-305-2", "tCO2e"],
        ["SUP-05", "Report Scope 2 market-based GHG emissions.", "E", "GHGP-S2", "tCO2e"],
        ["SUP-06", "What are total Scope 3 value chain emissions?", "E", "IFRS-S2", "tCO2e"],
        ["SUP-07", "Report total R-134a refrigerant leakage/top-up.", "E", "GRI-305-1", "kg"],
        ["SUP-08", "What is the operational waste diversion rate (%)?", "E", "BRSR-P6-E9", "%"],
        ["SUP-09", "Report total permanent employees (FTE).", "S", "BRSR-P3-S2", "employees"],
        ["SUP-10", "State Lost Time Injury Frequency Rate (LTIFR).", "S", "GRI-403-9", "ratio"],
        ["SUP-11", "How many workplace fatalities occurred?", "S", "GRI-403-9", "count"],
        ["SUP-12", "State board independence percentage.", "G", "BRSR-P1-G1", "%"],
        ["SUP-13", "State anti-corruption training completion coverage (%).", "G", "ESRS-G1-1", "%"],
        ["SUP-14", "Does the company maintain a whistleblower mechanism?", "G", "BRSR-P1-G1", "text"],
        ["SUP-15", "What is the company net-zero target year?", "G", "IFRS-S2-33", "year"],
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    create_bengaluru_campus_pdf(OUT_DIR / "bengaluru_campus_esg_addendum_fy2025.pdf")
    create_refrigerant_invoice_png(OUT_DIR / "chennai_refrigerant_invoice_ocr.png")
    create_supplier_audit_xlsx(OUT_DIR / "facility_waste_water_audit_fy2025.xlsx")
    create_board_governance_docx(OUT_DIR / "board_governance_certification_fy2025.docx")
    create_custom_questionnaire_csv(OUT_DIR / "supplier_esg_questionnaire_15q.csv")
    print(f"Created 5 upload-ready sample files in {OUT_DIR}")


if __name__ == "__main__":
    main()
