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


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for sample in SAMPLES:
        path = OUT_DIR / sample["file"]
        build(sample).output(str(path))
        print(f"  wrote {path.relative_to(OUT_DIR.parents[1])}")


if __name__ == "__main__":
    main()
