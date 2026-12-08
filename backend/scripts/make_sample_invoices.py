"""Generate fictional sample invoices (PDF) for trying out extraction.

All companies, numbers and people are made up, and every page is marked as a sample.
Usage (from backend/):  pip install fpdf2  &&  python scripts/make_sample_invoices.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"

SAMPLES = [
    {
        "file": "sample-invoice-electronics.pdf",
        "number": "SZT-2026-0418",
        "date": "2026-11-12",
        "seller": ("Shenzhen Example Trading Co., Ltd. (fictional)", "Shenzhen, China"),
        "buyer": ("Example Imports PLC (fictional)", "Addis Ababa, Ethiopia"),
        "terms": "FOB Shenzhen",
        "currency": "USD",
        "origin": "China",
        "items": [
            ("Smartphone 6.5in, 128GB, dual SIM, model EX-200", 50, "pcs", 92.00),
            ("Silicone protective phone case for model EX-200", 500, "pcs", 0.80),
            ("Lithium-ion power bank 10000mAh with USB-C", 100, "pcs", 6.50),
            ("Monocrystalline solar panel 400W, 1722x1134mm", 20, "pcs", 58.00),
        ],
        "freight": None,
        "total_override": None,
    },
    {
        "file": "sample-invoice-cosmetics.pdf",
        "number": "DXB-CI-7731",
        "date": "2026-10-28",
        "seller": ("Gulf Example Beauty FZE (fictional)", "Dubai, United Arab Emirates"),
        "buyer": ("Example Beauty Store (fictional)", "Addis Ababa, Ethiopia"),
        "terms": "CIF Djibouti",
        "currency": "USD",
        "origin": "France",
        "items": [
            ("Lipstick, matte finish, 3.5g, assorted shades", 600, "pcs", 2.40),
            ("Eau de parfum for women, 50ml spray bottle", 120, "pcs", 14.00),
            ("Moisturizing face cream, 50ml jar", 240, "pcs", 3.10),
        ],
        "freight": 180.00,
        "total_override": None,
    },
    {
        "file": "sample-invoice-with-errors.pdf",
        "number": "IST-0092",
        "date": "2026-11-03",
        "seller": ("Anatolia Example Textiles Ltd. (fictional)", "Istanbul, Turkey"),
        "buyer": ("Example Garments PLC (fictional)", "Hawassa, Ethiopia"),
        "terms": "EXW Istanbul",
        "currency": "EUR",
        "origin": "Turkey",
        "items": [
            ("Men's cotton T-shirts, knitted, 100% cotton, sizes S-XL", 1000, "pcs", 2.20),
            ("Women's denim jeans, woven cotton", 400, "pcs", 7.50),
            ("Used industrial sewing machine, lockstitch", 2, "units", 350.00),
        ],
        "freight": None,
        # Deliberately wrong grand total so the arithmetic check has something to catch.
        "total_override": 6100.00,
    },
]


def money(value: float) -> str:
    return f"{value:,.2f}"


def build(sample: dict) -> FPDF:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(200, 0, 0)
    pdf.cell(0, 6, "SAMPLE - FOR TESTING ONLY - FICTIONAL COMPANIES AND VALUES", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, "COMMERCIAL INVOICE", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Invoice No: {sample['number']}      Date: {sample['date']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    for label, (name, place) in (("Seller", sample["seller"]), ("Buyer", sample["buyer"])):
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(20, 6, f"{label}:")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"{name}, {place}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Terms of delivery: {sample['terms']}    Currency: {sample['currency']}    "
             f"Country of origin: {sample['origin']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    widths = (10, 98, 18, 14, 25, 25)
    headers = ("#", "Description of goods", "Qty", "Unit", "Unit price", "Amount")
    pdf.set_font("Helvetica", "B", 9)
    for width, header in zip(widths, headers):
        pdf.cell(width, 7, header, border=1, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    subtotal = 0.0
    for index, (description, qty, unit, price) in enumerate(sample["items"], start=1):
        amount = qty * price
        subtotal += amount
        row = (str(index), description, f"{qty:,}", unit, money(price), money(amount))
        for width, value, align in zip(widths, row, ("C", "L", "R", "C", "R", "R")):
            pdf.cell(width, 7, value, border=1, align=align)
        pdf.ln()

    total = subtotal + (sample["freight"] or 0)
    if sample["total_override"] is not None:
        total = sample["total_override"]
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Subtotal: {sample['currency']} {money(subtotal)}", align="R", new_x="LMARGIN", new_y="NEXT")
    if sample["freight"]:
        pdf.cell(0, 6, f"Freight and insurance: {sample['currency']} {money(sample['freight'])}", align="R",
                 new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, f"TOTAL: {sample['currency']} {money(total)}", align="R", new_x="LMARGIN", new_y="NEXT")
    return pdf


# A proforma invoice laid out like a real one from a camera maker in Hong Kong: the goods, quantities, prices and the
# seller's 10-digit Chinese HS codes are kept; the companies, model numbers, bank details and signature are made up.
PROFORMA = {
    "file": "sample-proforma-security-cameras.pdf",
    "seller": "EXAMPLE VISION TECHNOLOGY (HK) LIMITED",
    "seller_address": "Unit 1, Example Tower, 1 Example Road, Central, Hong Kong (fictional)",
    "buyer": "EXAMPLE TRADING PLC (fictional)",
    "buyer_address": "Addis Ababa, Ethiopia",
    "number": "EX-ET-20260521",
    "date": "2026/5/21",
    "items": [
        ("IPC", "EX-IPC-T1E29-A", "8525831000", 24, 19),
        ("IPC", "EX-IPC-B1E29-A", "8525831000", 60, 19),
        ("IPC", "EX-IPC-HFW1239-A", "8525831000", 60, 23),
        ("IPC", "EX-IPC-HFW1439-A", "8525831000", 140, 32),
        ("IPC", "EX-IPC-HDW1439V-A", "8525831000", 60, 32),
        ("IPC", "EX-IPC-HDBW1239-A", "8525831000", 20, 23),
        ("IPC", "EX-IPC-HDBW1439-A", "8525831000", 40, 32),
        ("WIFI CAMERA", "EX-H4I", "8525833000", 40, 14.5),
        ("NVR", "EX-NVR1104-P", "8521909090", 40, 36),
        ("NVR", "EX-NVR1108-8P", "8521909090", 20, 48),
        ("NVR", "EX-NVR2216-16P", "8521909090", 5, 106),
        ("NETWORK CABLE", "EX-PFM920-6UN", "8544491100", 20, 82),
        ("NETWORK CABLE", "EX-PFM922-6UN", "8544491100", 30, 30),
        ("SWITCH", "EX-CS4006-4ET2GT", "8517623200", 12, 14.5),
        ("SWITCH", "EX-CS4010-8ET2GT", "8517623200", 10, 21),
        ("Access Controller", "EX-ASI3204E-W", "8537101190", 24, 50.5),
        ("Access Controller", "EX-ASI3214A-W", "8537101190", 10, 116),
        ("Access Controller", "EX-ASI6214S-PW", "8537101190", 4, 160),
    ],
    "terms": [
        ("1.Terms of Trade", "FCA Any airport in China"),
        ("2.Payment Terms", "TT"),
        ("3.Port of loading", "Any airport in China"),
        ("4.Port of Destination", "Addis Ababa International Airport"),
        ("5.Time of Shipment", "When the product is ready"),
        ("6.Consignee", "EXAMPLE TRADING PLC (fictional)"),
        ("7.Shipping address", "Addis Ababa, Ethiopia"),
        ("8.Partial Shipment", "Allowed"),
        ("9.Country of Origin", "China"),
    ],
    "bank": [
        "Account Name: EXAMPLE VISION TECHNOLOGY (HK) LIMITED",
        "Account NO.: 000-000000-000 (fictional)",
        "SWIFT CODE: EXAMPLEXXX",
        "Bank Name: EXAMPLE BANK, HONG KONG BRANCH (fictional)",
    ],
}


def number(value: float) -> str:
    return f"{value:g}"


def build_proforma(sample: dict) -> FPDF:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_margins(15, 12, 15)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(200, 0, 0)
    pdf.cell(0, 5, "SAMPLE - FOR TESTING ONLY - FICTIONAL COMPANIES, MODELS AND BANK DETAILS", align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    pdf.set_font("Helvetica", "BI", 18)
    pdf.set_text_color(200, 30, 30)
    pdf.cell(0, 10, "example vision", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, sample["seller"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 5, sample["seller_address"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, "PROFORMA INVOICE", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(32, 5, "Buyer's Name:")
    pdf.cell(80, 5, sample["buyer"])
    pdf.cell(20, 5, "No.:")
    pdf.cell(0, 5, sample["number"], new_x="LMARGIN", new_y="NEXT")
    pdf.cell(32, 5, "Buyer's Address:")
    pdf.cell(80, 5, sample["buyer_address"])
    pdf.cell(20, 5, "Date:")
    pdf.cell(0, 5, sample["date"], new_x="LMARGIN", new_y="NEXT")

    widths = (10, 30, 42, 24, 18, 22, 24)
    pdf.set_font("Helvetica", "", 8)
    heads = (("Item", ""), ("Category", ""), ("Model", ""), ("HS CODE", ""), ("Quantity", "PCS"),
             ("Unit Price", "USD"), ("Amount", "USD"))
    for width, (top, _) in zip(widths, heads):
        pdf.cell(width, 4, top, border="LTR", align="C")
    pdf.ln()
    for width, (_, bottom) in zip(widths, heads):
        pdf.cell(width, 4, bottom, border="LBR", align="C")
    pdf.ln()
    total = 0.0
    for index, (category, model, hs_code, qty, price) in enumerate(sample["items"], start=1):
        amount = qty * price
        total += amount
        row = (str(index), category, model, hs_code, str(qty), number(price), number(amount))
        for width, value in zip(widths, row):
            pdf.cell(width, 4.6, value, border=1, align="C")
        pdf.ln()
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(widths[0], 4.6, "", border=1)
    pdf.cell(sum(widths[1:4]), 4.6, "TOTAL", border=1, align="C")
    pdf.cell(widths[4], 4.6, "", border=1)
    pdf.cell(widths[5], 4.6, "Amount", border=1, align="C")
    pdf.cell(widths[6], 4.6, f"{total:,.2f}", border=1, align="R")
    pdf.ln(7)

    top = pdf.get_y()
    for label, value in sample["terms"]:
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(32, 4.4, label)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 4.4, value, new_x="LMARGIN", new_y="NEXT")
    bottom = pdf.get_y()
    pdf.set_xy(125, top + 6)
    pdf.set_font("Times", "I", 10)
    pdf.set_text_color(40, 40, 160)
    pdf.cell(65, 5, "For and on behalf of", align="C", new_x="LEFT", new_y="NEXT")
    pdf.cell(65, 5, sample["seller"].title().replace("(Hk)", "(HK)"), align="C", new_x="LEFT", new_y="NEXT")
    pdf.ln(6)
    pdf.set_x(125)
    pdf.cell(65, 5, "Authorized Signature(s)", border="T", align="R")
    pdf.set_text_color(0, 0, 0)

    pdf.set_y(bottom + 3)
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(0, 5, "10. Bank account", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 8)
    for line in sample["bank"]:
        pdf.cell(0, 4.2, line, new_x="LMARGIN", new_y="NEXT")
    return pdf


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for sample in SAMPLES:
        path = OUT_DIR / sample["file"]
        build(sample).output(str(path))
        print(f"  wrote {path.relative_to(OUT_DIR.parents[1])}")
    path = OUT_DIR / PROFORMA["file"]
    build_proforma(PROFORMA).output(str(path))
    print(f"  wrote {path.relative_to(OUT_DIR.parents[1])}")


if __name__ == "__main__":
    main()
