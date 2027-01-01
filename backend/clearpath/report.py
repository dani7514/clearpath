"""PDF report of one invoice: line items, HS codes, duty and tax estimate, documents and permits."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fpdf import FPDF
from fpdf.fonts import FontFace

from clearpath.checklist import Checklist, Requirement
from clearpath.duty import Estimate
from clearpath.extraction import InvoiceExtraction
from clearpath.process import Process
from clearpath.world import WorldEstimate

INK = (15, 23, 42)
BODY = (51, 65, 85)
MUTED = (100, 116, 139)
LINE = (226, 232, 240)
HEADER_FILL = (241, 245, 249)
ZEBRA = (248, 250, 252)
ACCENT = (4, 120, 87)
ACCENT_DARK = (6, 78, 59)
ACCENT_LIGHT = (236, 253, 245)
DANGER = (185, 28, 28)
DANGER_LIGHT = (254, 242, 242)
WARN = (180, 83, 9)
WARN_LIGHT = (255, 251, 235)
SITE = "clearpath-et-web.onrender.com"

EAT = timezone(timedelta(hours=3), "EAT")  # Ethiopia: UTC+3, no daylight saving

KIND_LABEL = {"prohibited": "PROHIBITED", "permit": "PERMIT", "conformity": "CHECK", "note": "NOTE",
              "document": "DOCUMENT"}
KIND_COLORS = {"prohibited": (DANGER, DANGER_LIGHT), "permit": (WARN, WARN_LIGHT),
               "conformity": ((3, 105, 161), (240, 249, 255)), "note": (MUTED, HEADER_FILL),
               "document": (BODY, HEADER_FILL)}


@dataclass
class LineCode:
    """The HS code used for a line and where it came from."""

    hs_code: str | None
    source: str  # e.g. "AI, high confidence", "reviewed", "not classified"
    tariff_description: str | None = None
    questions: tuple[str, ...] = ()


def text(value: object) -> str:
    """Core PDF fonts only cover Latin-1: replace typographic characters, drop the rest."""
    replacements = {"–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"',
                    "→": "->", "…": "...", "×": "x", "≥": ">=", "≤": "<="}
    result = "".join(replacements.get(ch, ch) for ch in str(value if value is not None else "-"))
    result = unicodedata.normalize("NFKC", result)
    return result.encode("latin-1", "replace").decode("latin-1")


def birr(value: Decimal) -> str:
    return f"{value:,.2f}"


def amount(value: float | Decimal | None) -> str:
    """1234.5 -> "1,234.50"; whole numbers without decimals: 1500 -> "1,500"."""
    if value is None:
        return "-"
    formatted = f"{Decimal(str(value)):,.2f}"
    return formatted[:-3] if formatted.endswith(".00") else formatted


def code(hs_code: str | None) -> str:
    if hs_code and len(hs_code) == 8:
        return f"{hs_code[:4]}.{hs_code[4:6]}.{hs_code[6:]}"
    if hs_code and len(hs_code) == 6:
        return f"{hs_code[:4]}.{hs_code[4:]}"
    return hs_code or "-"


class Report(FPDF):
    def __init__(self, title: str, subtitle: str):
        super().__init__(format="A4")
        self.report_title = title
        self.subtitle = subtitle
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(15, 15, 15)
        self.set_title(title)
        self.set_author("ClearPath")
        self.set_creator("ClearPath")

    # --- page furniture -------------------------------------------------------------
    def header(self) -> None:
        if self.page_no() == 1:
            return  # the first page has the full banner
        self.set_y(8)
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(*ACCENT)
        self.cell(22, 5, "ClearPath")
        self.set_font("Helvetica", size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, text(self.subtitle), align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(self.l_margin, 14, self.w - self.r_margin, 14)
        self.set_y(18)

    def footer(self) -> None:
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.line(self.l_margin, self.h - 15, self.w - self.r_margin, self.h - 15)
        self.set_xy(self.l_margin, self.h - 13.5)
        self.set_font("Helvetica", size=7)
        self.set_text_color(*MUTED)
        self.cell(0, 4, text(f"ClearPath  |  {SITE}  |  Estimate only, not an official customs assessment"))
        self.set_x(self.l_margin)
        self.cell(0, 4, f"Page {self.page_no()} of {{nb}}", align="R")

    def banner(self, generated: str, reference: str | None) -> None:
        self.set_fill_color(*ACCENT)
        self.rect(0, 0, self.w, 30, style="F")
        self.set_fill_color(*ACCENT_DARK)
        self.rect(0, 30, self.w, 1.2, style="F")
        self.set_xy(self.l_margin, 8)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 20)
        self.cell(60, 9, "ClearPath")
        self.set_font("Helvetica", size=8.5)
        self.set_xy(self.l_margin, 17.5)
        self.cell(90, 5, "Customs and import assistant")
        right = self.w - self.r_margin - 80
        self.set_xy(right, 8.5)
        self.set_font("Helvetica", "B", 12)
        self.cell(80, 7, text(self.report_title), align="R")
        self.set_font("Helvetica", size=8)
        self.set_xy(right, 16)
        self.cell(80, 4.5, text(f"Generated {generated}"), align="R")
        if reference:
            self.set_xy(right, 20.5)
            self.cell(80, 4.5, text(f"Reference {reference}"), align="R")
        self.set_text_color(*INK)
        self.set_y(38)

    # --- building blocks --------------------------------------------------------------
    def heading(self, number: int, title: str) -> None:
        if self.get_y() > self.h - 62:
            self.add_page()  # never leave a heading alone at the foot of a page
        self.ln(5)
        y = self.get_y()
        self.set_fill_color(*ACCENT)
        self.rect(self.l_margin, y + 0.8, 6.5, 6.5, style="F", round_corners=True, corner_radius=1.2)
        self.set_xy(self.l_margin, y + 0.8)
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(255, 255, 255)
        self.cell(6.5, 6.5, str(number), align="C")
        self.set_xy(self.l_margin + 9, y)
        self.set_font("Helvetica", "B", 12.5)
        self.set_text_color(*INK)
        self.cell(0, 8, text(title), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*LINE)
        self.set_line_width(0.3)
        self.line(self.l_margin, self.get_y() + 0.5, self.w - self.r_margin, self.get_y() + 0.5)
        self.ln(3.5)

    def subheading(self, title: str) -> None:
        self.ln(1)
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, text(title.upper()), new_x="LMARGIN", new_y="NEXT")
        self.ln(0.5)

    def paragraph(self, value: str, size: float = 9, color=BODY, style: str = "") -> None:
        self.set_font("Helvetica", style, size)
        self.set_text_color(*color)
        self.multi_cell(0, size * 0.5, text(value), align="L", new_x="LMARGIN", new_y="NEXT")

    def bullets(self, items: list[str], size: float = 9, color=BODY) -> None:
        self.set_font("Helvetica", size=size)
        self.set_text_color(*color)
        for item in items:
            self.set_x(self.l_margin + 2)
            self.cell(4, size * 0.5, chr(183))
            self.multi_cell(0, size * 0.5, text(item), align="L", new_x="LMARGIN", new_y="NEXT")

    def callout(self, lines: list[str], color=WARN, fill=WARN_LIGHT, title: str | None = None) -> None:
        """A tinted box with a coloured edge, for warnings and notes."""
        self.set_font("Helvetica", size=8.5)
        width = self.epw - 7
        height = 4 + (5 if title else 0) + sum(
            len(self.multi_cell(width, 4.3, text(f"{line}"), dry_run=True, output="LINES")) * 4.3 for line in lines)
        if self.get_y() + height > self.h - 22:
            self.add_page()
        x, y = self.l_margin, self.get_y()
        self.set_fill_color(*fill)
        self.rect(x, y, self.epw, height, style="F")
        self.set_fill_color(*color)
        self.rect(x, y, 1.2, height, style="F")
        self.set_xy(x + 4.5, y + 2)
        if title:
            self.set_font("Helvetica", "B", 8.5)
            self.set_text_color(*color)
            self.cell(width, 5, text(title), new_x="LEFT", new_y="NEXT")
        self.set_font("Helvetica", size=8.5)
        self.set_text_color(*INK)
        for line in lines:
            self.set_x(x + 4.5)
            self.multi_cell(width, 4.3, text(line), align="L", new_x="LEFT", new_y="NEXT")
        self.set_y(y + height + 2)

    def figures(self, boxes: list[tuple[str, str, str, bool]]) -> None:
        """Key figure boxes in a row: (label, value, detail, highlighted)."""
        gap, height = 4, 24
        width = (self.epw - gap * (len(boxes) - 1)) / len(boxes)
        y = self.get_y()
        for i, (label, value, detail, strong) in enumerate(boxes):
            x = self.l_margin + i * (width + gap)
            self.set_fill_color(*(ACCENT_LIGHT if strong else ZEBRA))
            self.set_draw_color(*((167, 243, 208) if strong else LINE))
            self.set_line_width(0.3)
            self.rect(x, y, width, height, style="DF", round_corners=True, corner_radius=2)
            self.set_xy(x + 4, y + 3)
            self.set_font("Helvetica", "B", 7)
            self.set_text_color(*(ACCENT if strong else MUTED))
            self.cell(width - 8, 4, text(label.upper()))
            self.set_xy(x + 4, y + 8.5)
            self.set_font("Helvetica", "B", 13 if strong else 12)
            self.set_text_color(*(ACCENT_DARK if strong else INK))
            self.cell(width - 8, 7, text(value))
            self.set_xy(x + 4, y + 16.5)
            self.set_font("Helvetica", size=7)
            self.set_text_color(*MUTED)
            self.multi_cell(width - 8, 3.3, text(detail), align="L")
        self.set_y(y + height + 3)

    def details(self, pairs: list[tuple[str, str]], columns: int = 3) -> None:
        """Label above value, in columns: for the invoice details."""
        width = self.epw / columns
        for start in range(0, len(pairs), columns):
            y = self.get_y()
            bottom = y
            for i, (label, value) in enumerate(pairs[start:start + columns]):
                self.set_xy(self.l_margin + i * width, y)
                self.set_font("Helvetica", "B", 6.8)
                self.set_text_color(*MUTED)
                self.cell(width - 4, 4, text(label.upper()), new_x="LEFT", new_y="NEXT")
                self.set_font("Helvetica", size=9)
                self.set_text_color(*INK)
                self.multi_cell(width - 4, 4.5, text(value), align="L", new_x="LEFT", new_y="NEXT")
                bottom = max(bottom, self.get_y())
            self.set_y(bottom + 2.5)

    def grid(self, rows: list[list[str]], widths: tuple[float, ...], align: str = "LEFT",
             right_columns: tuple[int, ...] = (), total_rows: int = 0, width: float | None = None,
             size: float = 8, center_columns: tuple[int, ...] = ()) -> None:
        """A table: the first row is the heading; the last `total_rows` rows are totals."""
        self.set_font("Helvetica", size=size)
        self.set_text_color(*BODY)
        self.set_draw_color(*LINE)
        self.set_line_width(0.2)
        self.set_fill_color(*ZEBRA)
        headings = FontFace(emphasis="BOLD", color=INK, fill_color=HEADER_FILL, size_pt=size - 0.5)
        total = FontFace(emphasis="BOLD", color=ACCENT_DARK, fill_color=ACCENT_LIGHT)
        text_align = tuple("RIGHT" if i in right_columns else "CENTER" if i in center_columns else "LEFT"
                           for i in range(len(widths)))
        with self.table(col_widths=widths, headings_style=headings, line_height=size * 0.55, text_align=text_align,
                        borders_layout="HORIZONTAL_LINES", align=align, width=width or self.epw,
                        padding=(1.3, 1.8)) as table:
            for position, row in enumerate(rows):
                is_total = total_rows and position >= len(rows) - total_rows
                cells = table.row()
                plain = FontFace(fill_color=ZEBRA if position % 2 == 0 else (255, 255, 255))
                for value in row:
                    cells.cell(text(value), style=total if is_total else plain)


def build_report(
    *,
    filename: str,
    reference: str | None,
    data: InvoiceExtraction,
    codes: dict[int, LineCode],
    estimate: Estimate | None,
    estimate_error: str | None,
    checklist: Checklist,
    generated_at: datetime,
    process: Process | None = None,
    typed_in: bool = False,
    world: WorldEstimate | None = None,
    destination: str | None = None,
) -> bytes:
    """destination None: an import into Ethiopia (estimate); otherwise the country's name (world estimate)."""
    country = destination or "Ethiopia"
    title = "Import duty and tax estimate"
    pdf = Report(title, f"{title}  |  {filename}")
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.banner(f"{generated_at.astimezone(EAT):%d %b %Y, %H:%M} EAT", reference)

    # --- title and key figures ------------------------------------------------------------
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_text_color(*INK)
    pdf.cell(0, 8, text(f"Import into {country}"), new_x="LMARGIN", new_y="NEXT")
    parties = " to ".join(filter(None, [data.seller.name, data.buyer.name]))
    pdf.paragraph("  |  ".join(filter(None, [
        f"Invoice {data.invoice_number}" if data.invoice_number else None, parties or None, filename,
    ])), size=8.5, color=MUTED)
    pdf.ln(4)

    if world is not None:
        vat = f"VAT {birr(world.vat)} ({world.vat_rate:g}%)" if world.vat_rate is not None else "VAT rate not known"
        local = (f"About {birr(world.local_total)} {world.local_currency} at the market rate"
                 if world.local_total is not None else "Excise and other import taxes not included")
        pdf.figures([
            (f"Customs value ({world.valuation_basis})", f"{birr(world.customs_value)} {world.currency}",
             f"Goods {amount(world.goods_value)} + freight and insurance", False),
            ("Duty and VAT", f"{birr(world.duty)} + {birr(world.vat)}", f"Duty + {vat}", False),
            ("Estimated total at customs", f"{birr(world.total)} {world.currency}", local, True),
        ])
    elif estimate is not None:
        pdf.figures([
            ("Customs value (CIF)", f"{birr(estimate.cif_etb)} ETB",
             f"{amount(estimate.cif_foreign)} {estimate.currency} at {estimate.exchange_rate:.4f}", False),
            ("Duties and taxes", f"{birr(estimate.final_taxes)} ETB",
             f"+ {birr(estimate.withholding)} ETB withholding, creditable against income tax", False),
            ("Total to pay at customs", f"{birr(estimate.total_payable)} ETB",
             f"{estimate.total_payable / estimate.cif_etb * 100:.0f}% of the customs value" if estimate.cif_etb
             else "", True),
        ])
        facts = [f"Exchange rate 1 {estimate.currency} = {estimate.exchange_rate:.4f} ETB"
                 + (f" (customs rate of {_day(estimate.rate_date)})" if estimate.rate_date else "")]
        facts += [f"Incoterm {data.incoterm}" if data.incoterm else None,
                  f"Origin {data.country_of_origin}" if data.country_of_origin else None]
        pdf.paragraph("  |  ".join(f for f in facts if f), size=8, color=MUTED)
    elif estimate_error:
        pdf.callout([f"No estimate yet: {estimate_error.rstrip('.')}."], color=DANGER, fill=DANGER_LIGHT)

    prohibited = [r for r in checklist.goods if r.kind == "prohibited"]
    for requirement in prohibited:
        lines = ", ".join(str(i + 1) for i in requirement.lines)
        pdf.ln(2)
        pdf.callout([f"{requirement.title} (line {lines}). {' '.join(requirement.requirements)}"],
                    color=DANGER, fill=DANGER_LIGHT, title="Prohibited goods")

    # --- invoice ---------------------------------------------------------------
    pdf.heading(1, "Invoice")
    seller = ", ".join(filter(None, [data.seller.name, data.seller.country])) or "-"
    buyer = ", ".join(filter(None, [data.buyer.name, data.buyer.country])) or "-"
    money_in = f" {data.currency}" if data.currency else ""
    pdf.details([
        ("Seller", seller), ("Buyer", buyer), ("Invoice no. and date",
                                               " / ".join(filter(None, [data.invoice_number, data.invoice_date])) or "-"),
        ("Currency", data.currency or "-"), ("Incoterm", data.incoterm or "-"),
        ("Country of origin", data.country_of_origin or "-"),
        ("Invoice total", f"{amount(data.invoice_total)}{money_in}" if data.invoice_total is not None else "-"),
        ("Freight", f"{amount(data.freight_cost)}{money_in}" if data.freight_cost is not None else "Not stated"),
        ("Insurance", f"{amount(data.insurance_cost)}{money_in}" if data.insurance_cost is not None else "Not stated"),
    ])
    if data.warnings:
        pdf.callout(data.warnings, title="Notes from reading the invoice")

    # --- line items and HS codes -------------------------------------------------
    pdf.heading(2, "Goods and HS codes")
    rows = [["#", "Description", "Quantity", f"Value ({data.currency or ''})", "HS code", "Code from"]]
    for index, item in enumerate(data.line_items):
        line = codes.get(index, LineCode(None, "not classified"))
        quantity = f"{amount(item.quantity)} {item.unit or ''}".strip() if item.quantity is not None else "-"
        rows.append([str(index + 1), item.description, quantity, amount(item.total_price), code(line.hs_code),
                     line.source[:1].upper() + line.source[1:]])
    total_value = sum((item.total_price or 0) for item in data.line_items)
    rows.append(["", f"{len(data.line_items)} line{'s' if len(data.line_items) != 1 else ''}", "",
                 amount(total_value), "", ""])
    pdf.grid(rows, widths=(7, 71, 20, 24, 22, 36), right_columns=(3,), total_rows=1)
    questions = [(i, q) for i, line in codes.items() for q in line.questions]
    if questions:
        pdf.ln(1)
        pdf.callout([f"Line {i + 1}: {q}" for i, q in questions], title="Questions that could change a code",
                    color=(3, 105, 161), fill=(240, 249, 255))

    # --- duties and taxes -----------------------------------------------------------
    if destination is not None:
        pdf.heading(3, f"Duty and VAT in {destination}")
        if world is None:
            pdf.callout([f"No estimate: {(estimate_error or 'missing data').rstrip('.')}."], color=DANGER, fill=DANGER_LIGHT)
        else:
            pdf.paragraph(
                f"Customs value ({world.valuation_basis}): {birr(world.customs_value)} {world.currency} (goods "
                f"{birr(world.goods_value)}" + ("" if world.valuation_basis == "FOB" else
                f" + freight {birr(world.freight)} + insurance {birr(world.insurance)}") + f"). VAT base: "
                f"{world.vat_base_rule}.", size=8.5,
            )
            pdf.ln(2)
            vat_head = f"VAT {world.vat_rate:g}%" if world.vat_rate is not None else "VAT"
            rows = [["#", "HS code", "Customs value", "Duty rate", "Duty", vat_head, "Total", "Note"]]
            for line in world.lines:
                rows.append([str(line.index + 1), code(line.hs_code), birr(line.customs_value),
                             "-" if line.rate is None else f"{line.rate:g}%", birr(line.duty), birr(line.vat),
                             birr(line.total), line.note or ""])
            rows.append(["", "Total", birr(world.customs_value), "", birr(world.duty), birr(world.vat),
                         birr(world.total), world.currency])
            pdf.grid(rows, widths=(7, 18, 25, 16, 22, 22, 24, 46), right_columns=(2, 3, 4, 5, 6), total_rows=1)
            if world.local_total is not None:
                pdf.ln(1)
                pdf.paragraph(
                    f"In {world.local_currency}: duty {birr(world.local_duty)} + VAT {birr(world.local_vat)} = "
                    f"{birr(world.local_total)}, at 1 {world.currency} = {world.local_rate:,.4f} "
                    f"{world.local_currency} (market rate of {_day(world.local_rate_date)}). Customs converts at its "
                    "own official rate.", size=8, color=MUTED)
            if world.warnings:
                pdf.ln(1)
                pdf.callout(world.warnings, title="Check before you rely on this estimate")
    else:
        _ethiopian_estimate(pdf, estimate, estimate_error)

    _rest(pdf, checklist, process, typed_in, estimate, world, destination)
    return bytes(pdf.output())


def _day(value: str | None) -> str:
    """2026-12-22 -> 22 Dec 2026."""
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").strftime("%d %b %Y")
    except ValueError:
        return value or "-"


def _ethiopian_estimate(pdf: Report, estimate: Estimate | None, estimate_error: str | None) -> None:
    if estimate is not None and pdf.get_y() + 7 * (len(estimate.totals) + 4) + 45 > pdf.h - 22:
        pdf.add_page()  # the section opens with two tables side by side: keep it together
    pdf.heading(3, "Duties and taxes")
    if estimate is None:
        pdf.callout([f"No estimate: {(estimate_error or 'missing data').rstrip('.')}."], color=DANGER, fill=DANGER_LIGHT)
        return
    note = estimate.valuation
    pdf.paragraph(
        f"Customs value = ({amount(estimate.goods_value)} goods + {amount(estimate.freight)} external freight"
        + (f" + {amount(estimate.internal_freight)} internal freight" if estimate.internal_freight else "")
        + (f" + {amount(estimate.other_costs)} other costs" if estimate.other_costs else "")
        + (f" - {amount(estimate.deductions)} deductions" if estimate.deductions else "") + ") "
        f"{estimate.currency} x {estimate.exchange_rate:.4f}"
        + (f" (customs rate of {_day(estimate.rate_date)})" if estimate.rate_date else "")
        + f" + {birr(estimate.insurance)} ETB insurance = {birr(estimate.cif_etb)} ETB.", size=8.5,
    )
    pdf.ln(2)

    # Valuation note and tax summary side by side, kept on one page.
    half = (pdf.epw - 6) / 2
    if pdf.get_y() + 7.5 * (len(estimate.totals) + 4) + 10 > pdf.h - 22:
        pdf.add_page()
    top = pdf.get_y()
    pdf.subheading("Valuation note")
    pdf.grid(
        [
            ["Item", "Amount"],
            ["Invoice value", f"{birr(note.invoice_value)} {estimate.currency}"],
            ["External freight", f"{birr(note.external_freight)} {estimate.currency}"],
            ["Internal freight", f"{birr(note.internal_freight)} {estimate.currency}"],
            ["Insurance", f"{birr(note.insurance)} ETB"],
            ["Other costs", f"{birr(note.other_costs)} {estimate.currency}"],
            ["Deductions", f"{birr(note.deductions)} {estimate.currency}"],
            ["Total costs", f"{birr(note.total_costs)} ETB"],
            ["Customs value (CIF)", f"{birr(note.customs_value)} ETB"],
        ],
        widths=(50, 37), right_columns=(1,), total_rows=1, width=half, align="LEFT",
    )
    left_bottom = pdf.get_y()
    pdf.set_y(top)
    pdf.set_x(pdf.l_margin + half + 6)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(*MUTED)
    pdf.ln(1)
    pdf.set_x(pdf.l_margin + half + 6)
    pdf.cell(half, 5, "TAXES (ETB)", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(0.5)
    total_rows = [["Tax", "Amount"]] + [[t.name, birr(t.amount)] for t in estimate.totals]
    total_rows += [["Taxes (excluding withholding)", birr(estimate.final_taxes)],
                   ["Total to pay", birr(estimate.total_payable)]]
    pdf.grid(total_rows, widths=(55, 32), right_columns=(1,), total_rows=1, width=half, align="RIGHT")
    pdf.set_y(max(left_bottom, pdf.get_y()))

    pdf.ln(2)
    pdf.subheading("By line (ETB)")
    line_rows = [["#", "HS code", "CIF", "Duty", "Excise", "Surtax", "Levy", "VAT", "WHT", "Total"]]
    for line in estimate.lines:
        by_code = {t.code: t.amount for t in line.taxes}
        line_rows.append([
            str(line.index + 1), code(line.hs_code), birr(line.cif_etb),
            *(birr(by_code.get(c, Decimal(0))) for c in
              ("duty", "excise", "surtax", "social_welfare_levy", "vat", "withholding")),
            birr(line.total_payable),
        ])
    sums = {t.code: t.amount for t in estimate.totals}
    line_rows.append(["", "Total", birr(estimate.cif_etb), *(birr(sums.get(c, Decimal(0))) for c in
                     ("duty", "excise", "surtax", "social_welfare_levy", "vat", "withholding")),
                      birr(estimate.total_payable)])
    pdf.grid(line_rows, widths=(7, 18, 21, 19, 19, 19, 19, 17, 17, 24), right_columns=tuple(range(2, 10)),
             total_rows=1, size=7.5)
    if estimate.warnings:
        pdf.ln(1)
        pdf.callout(estimate.warnings, title="Check before you rely on this estimate")


def _rest(pdf: Report, checklist: Checklist, process: Process | None, typed_in: bool, estimate: Estimate | None,
          world: WorldEstimate | None, destination: str | None) -> None:
    # --- checklist -------------------------------------------------------------------
    pdf.heading(4, "Documents and permits")

    def requirement_block(requirement: Requirement) -> None:
        if pdf.get_y() > pdf.h - 45:
            pdf.add_page()
        numbers = ", ".join(str(i + 1) for i in requirement.lines)
        lines = f"Line{'s' if len(requirement.lines) > 1 else ''} {numbers}" if requirement.lines else ""
        confidence = "" if requirement.confidence == "high" else f"{requirement.confidence} confidence"
        color, fill = KIND_COLORS.get(requirement.kind, (BODY, HEADER_FILL))
        label = KIND_LABEL[requirement.kind]
        y = pdf.get_y()
        pdf.set_font("Helvetica", "B", 6.5)
        badge = pdf.get_string_width(label) + 4
        pdf.set_fill_color(*fill)
        pdf.rect(pdf.l_margin, y + 0.6, badge, 4.2, style="F", round_corners=True, corner_radius=1)
        pdf.set_text_color(*color)
        pdf.set_xy(pdf.l_margin, y + 0.6)
        pdf.cell(badge, 4.2, label, align="C")
        pdf.set_xy(pdf.l_margin + badge + 2.5, y)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(*(DANGER if requirement.kind == "prohibited" else INK))
        pdf.multi_cell(0, 5.4, text(requirement.title), new_x="LMARGIN", new_y="NEXT")
        pdf.paragraph("  |  ".join(filter(None, [requirement.agency, lines, confidence])), size=7.8, color=MUTED)
        pdf.ln(0.8)
        pdf.bullets(requirement.requirements, size=8.5)
        for form in requirement.forms:
            required = [d.name for d in form.documents if d.required]
            optional = [d.name for d in form.documents if not d.required]
            if required or optional:
                parts = []
                if required:
                    parts.append("Attach: " + ", ".join(required))
                if optional:
                    parts.append("If applicable: " + ", ".join(optional))
                pdf.set_x(pdf.l_margin + 6)
                pdf.set_font("Helvetica", "B", 7.5)
                pdf.set_text_color(*BODY)
                pdf.multi_cell(0, 3.8, text(f"Single Window form: {form.form_name}"), align="L", new_x="LMARGIN",
                               new_y="NEXT")
                pdf.set_x(pdf.l_margin + 6)
                pdf.set_font("Helvetica", size=7.5)
                pdf.set_text_color(*MUTED)
                pdf.multi_cell(0, 3.8, text(". ".join(parts) + "."), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        pdf.set_draw_color(*LINE)
        pdf.set_line_width(0.2)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2.5)

    if checklist.goods:
        pdf.subheading("For these goods")
        for requirement in checklist.goods:
            requirement_block(requirement)
    elif destination is None:
        pdf.paragraph("No agency permits found for these HS codes.", size=9)
        pdf.ln(2)
    if checklist.unclassified_lines:
        pdf.callout(["Not checked, no HS code yet: line "
                     + ", ".join(str(i + 1) for i in checklist.unclassified_lines)], color=DANGER, fill=DANGER_LIGHT)
    if pdf.get_y() > pdf.h - 60:
        pdf.add_page()
    pdf.subheading("For every import")
    for requirement in checklist.general:
        requirement_block(requirement)

    # --- shipping process ------------------------------------------------------------------
    number = 5
    if process is not None:
        pdf.heading(number, f"Shipping process: {process.mode_label}")
        number += 1
        summary = f"{process.done} of {process.total} stages done."
        if process.tracking:
            summary += " Tracking: " + "; ".join(
                f"{t.kind_label} {t.number}" + (f" ({t.carrier_name})" if t.carrier_name else "")
                for t in process.tracking) + "."
        pdf.paragraph(summary, size=8.5, color=MUTED)
        pdf.ln(2)
        rows = [["#", "Stage", "Who", "Typical time", "Status"]]
        for position, stage in enumerate(process.stages, start=1):
            status = {"done": f"Done {stage.done_on:%d %b %Y}" if stage.done_on else "Done",
                      "current": "Next", "todo": "To do"}[stage.status]
            rows.append([str(position), stage.title, stage.who, stage.typical or "-", status])
        pdf.grid(rows, widths=(7, 54, 38, 57, 24), size=7.6)

    # --- method ------------------------------------------------------------------------
    notes = [
        "The goods and their HS codes were typed in by the user; no AI was used." if typed_in else
        "Line items were read from the invoice by an AI model; HS codes marked 'AI' are suggestions, codes marked "
        "'reviewed' were confirmed by the user.",
        f"Duty rates come from {world.source_title} ({world.source_url}); VAT rates from {world.vat_source_title} "
        f"({world.vat_source_url}); the amounts are computed in code."
        if world is not None else
        "HS codes are given at the 6-digit level shared by every country; national tariff digits are not checked."
        if destination is not None else
        "Tariff rates and the customs exchange rate come from the Ethiopian Electronic Single Window; every tax is "
        "computed in code, not by the AI.",
    ]
    if estimate is not None:
        notes += estimate.assumptions
    if world is not None:
        notes += world.assumptions
    closing = [checklist.disclaimer, "The HS codes must be confirmed by a licensed customs agent. Customs makes "
               "the final assessment and may revalue the goods."]
    pdf.set_font("Helvetica", size=7.8)
    height = 20 + 32 + sum(len(pdf.multi_cell(pdf.epw - 6, 3.9, text(n), dry_run=True, output="LINES")) * 3.9
                           for n in notes)
    if pdf.get_y() + height > pdf.h - 22:
        pdf.add_page()  # the method and the closing note stay together
    pdf.heading(number, "How this estimate was prepared")
    pdf.bullets(notes, size=7.8, color=BODY)
    pdf.ln(2)
    pdf.callout(closing, color=MUTED, fill=HEADER_FILL, title="Important")
