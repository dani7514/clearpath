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
MUTED = (100, 116, 139)
HEADER_FILL = (241, 245, 249)
ACCENT = (4, 120, 87)
DANGER = (185, 28, 28)

EAT = timezone(timedelta(hours=3), "EAT")  # Ethiopia: UTC+3, no daylight saving

KIND_LABEL = {"prohibited": "PROHIBITED", "permit": "Permit", "conformity": "Check", "note": "Note",
              "document": "Document"}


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
    return f"{hs_code[:4]}.{hs_code[4:6]}.{hs_code[6:]}" if hs_code and len(hs_code) == 8 else (hs_code or "-")


class Report(FPDF):
    def __init__(self, title: str):
        super().__init__(format="A4")
        self.report_title = title
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(15, 15, 15)
        self.set_title(title)
        self.set_creator("ClearPath")

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", size=7)
        self.set_text_color(*MUTED)
        self.cell(0, 5, text(f"ClearPath estimate - not an official customs assessment.   Page {self.page_no()}/{{nb}}"),
                  align="C")

    def heading(self, title: str) -> None:
        self.ln(4)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*INK)
        self.cell(0, 8, text(title), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*HEADER_FILL)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(2)

    def paragraph(self, value: str, size: float = 9, color=INK, style: str = "") -> None:
        self.set_font("Helvetica", style, size)
        self.set_text_color(*color)
        self.multi_cell(0, 4.5, text(value), align="L", new_x="LMARGIN", new_y="NEXT")

    def bullets(self, items: list[str], size: float = 9, color=INK) -> None:
        self.set_font("Helvetica", size=size)
        self.set_text_color(*color)
        for item in items:
            self.set_x(self.l_margin + 3)
            self.multi_cell(0, 4.5, text(f"- {item}"), align="L", new_x="LMARGIN", new_y="NEXT")

    def grid(self, rows: list[list[str]], widths: tuple[float, ...], align: str = "LEFT",
             right_columns: tuple[int, ...] = ()) -> None:
        self.set_font("Helvetica", size=8)
        self.set_text_color(*INK)
        headings = FontFace(emphasis="BOLD", fill_color=HEADER_FILL)
        text_align = tuple("RIGHT" if i in right_columns else "LEFT" for i in range(len(widths)))
        with self.table(col_widths=widths, headings_style=headings, line_height=4.5, text_align=text_align,
                        borders_layout="HORIZONTAL_LINES", align=align, width=self.epw) as table:
            for row in rows:
                cells = table.row()
                for value in row:
                    cells.cell(text(value))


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
    pdf = Report(f"Import estimate - {filename}")
    pdf.alias_nb_pages()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*INK)
    pdf.cell(0, 10, "Import estimate", new_x="LMARGIN", new_y="NEXT")
    pdf.paragraph(
        f"{filename}" + (f"  |  Reference {reference}" if reference else "")
        + f"  |  Generated {generated_at.astimezone(EAT):%d %b %Y %H:%M} EAT",
        size=9, color=MUTED,
    )

    if world is not None:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(*ACCENT)
        pdf.cell(0, 8, text(f"Estimated duty and VAT in {world.country_name}: {birr(world.total)} {world.currency}"),
                 new_x="LMARGIN", new_y="NEXT")
        vat_part = (f"VAT {birr(world.vat)} ({world.vat_rate:g}%)" if world.vat_rate is not None else "VAT not known")
        pdf.paragraph(f"Duty {birr(world.duty)} + {vat_part}. Customs value {birr(world.customs_value)} "
                      f"{world.currency} ({world.valuation_basis}). Excise and other taxes at import are not included.",
                      size=9, color=MUTED)
    elif destination is not None:
        pdf.ln(2)
        pdf.paragraph(f"Imported into {destination}.", size=9, color=MUTED)
    if estimate is not None:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 14)
        pdf.set_text_color(*ACCENT)
        pdf.cell(0, 8, text(f"Estimated total to pay at customs: {birr(estimate.total_payable)} ETB"),
                 new_x="LMARGIN", new_y="NEXT")
        pdf.paragraph(
            f"Taxes {birr(estimate.final_taxes)} ETB + withholding {birr(estimate.withholding)} ETB (creditable "
            f"against income tax). Customs value {birr(estimate.cif_etb)} ETB.", size=9, color=MUTED,
        )

    prohibited = [r for r in checklist.goods if r.kind == "prohibited"]
    for requirement in prohibited:
        pdf.ln(2)
        lines = ", ".join(f"#{i + 1}" for i in requirement.lines)
        pdf.paragraph(f"PROHIBITED ({lines}): {requirement.title}. {' '.join(requirement.requirements)}",
                      color=DANGER, style="B")

    # --- invoice ---------------------------------------------------------------
    pdf.heading("1. Invoice")
    seller = ", ".join(filter(None, [data.seller.name, data.seller.country])) or "-"
    buyer = ", ".join(filter(None, [data.buyer.name, data.buyer.country])) or "-"
    pdf.grid(
        [
            ["Field", "Value", "Field", "Value"],
            ["Invoice no.", data.invoice_number or "-", "Date", data.invoice_date or "-"],
            ["Seller", seller, "Buyer", buyer],
            ["Currency", data.currency or "-", "Incoterm", data.incoterm or "-"],
            ["Origin", data.country_of_origin or "-", "Invoice total", amount(data.invoice_total)],
            ["Freight", amount(data.freight_cost), "Insurance", amount(data.insurance_cost)],
        ],
        widths=(22, 68, 22, 68),
    )
    if data.warnings:
        pdf.ln(1)
        pdf.paragraph("Notes from reading the invoice:", size=8, style="B")
        pdf.bullets(data.warnings, size=8)

    # --- line items and HS codes -------------------------------------------------
    pdf.heading("2. Line items and HS codes")
    rows = [["#", "Description", "Qty", f"Value ({data.currency or ''})", "HS code", "Source"]]
    for index, item in enumerate(data.line_items):
        line = codes.get(index, LineCode(None, "not classified"))
        quantity = f"{amount(item.quantity)} {item.unit or ''}".strip() if item.quantity is not None else "-"
        rows.append([str(index + 1), item.description, quantity, amount(item.total_price), code(line.hs_code),
                     line.source])
    pdf.grid(rows, widths=(7, 75, 20, 24, 22, 32), right_columns=(3,))
    questions = [(i, q) for i, line in codes.items() for q in line.questions]
    if questions:
        pdf.ln(1)
        pdf.paragraph("Questions that could change a code:", size=8, style="B")
        pdf.bullets([f"#{i + 1}: {q}" for i, q in questions], size=8)

    # --- duties and taxes -----------------------------------------------------------
    if destination is not None:
        pdf.heading(f"3. Duty and VAT in {destination} ({world.currency if world else 'invoice currency'})")
        if world is None:
            pdf.paragraph(f"No estimate: {estimate_error or 'missing data'}.", color=DANGER)
        else:
            pdf.paragraph(
                f"Customs value ({world.valuation_basis}): {birr(world.customs_value)} {world.currency} (goods "
                f"{birr(world.goods_value)}" + ("" if world.valuation_basis == "FOB" else
                f" + freight {birr(world.freight)} + insurance {birr(world.insurance)}") + ").", size=8.5,
            )
            pdf.ln(1)
            vat_head = f"VAT {world.vat_rate:g}%" if world.vat_rate is not None else "VAT"
            rows = [["#", "HS code", "Customs value", "Duty rate", "Duty", vat_head, "Total", "Note"]]
            for line in world.lines:
                rows.append([str(line.index + 1), code(line.hs_code), birr(line.customs_value),
                             "-" if line.rate is None else f"{line.rate:g}%", birr(line.duty), birr(line.vat),
                             birr(line.total), line.note or ""])
            rows.append(["", "", birr(world.customs_value), "Total", birr(world.duty), birr(world.vat),
                         birr(world.total), ""])
            pdf.grid(rows, widths=(7, 18, 25, 16, 22, 22, 24, 46), right_columns=(2, 3, 4, 5, 6))
            pdf.paragraph(f"VAT base: {world.vat_base_rule}.", size=8, color=MUTED)
            if world.warnings:
                pdf.ln(1)
                pdf.bullets([f"Warning: {w}" for w in world.warnings], size=8, color=DANGER)
    else:
        _ethiopian_estimate(pdf, estimate, estimate_error)

    _rest(pdf, checklist, process, typed_in, estimate, world, destination)
    return bytes(pdf.output())


def _ethiopian_estimate(pdf: Report, estimate: Estimate | None, estimate_error: str | None) -> None:
    pdf.heading("3. Duties and taxes (ETB)")
    if estimate is None:
        pdf.paragraph(f"No estimate: {estimate_error or 'missing data'}.", color=DANGER)
    else:
        pdf.paragraph(
            f"Customs value: {amount(estimate.cif_foreign)} {estimate.currency} (goods {amount(estimate.goods_value)}"
            f" + freight {amount(estimate.freight)}) x {estimate.exchange_rate:.4f}"
            + (f" (rate of {estimate.rate_date})" if estimate.rate_date else "")
            + f" + insurance {birr(estimate.insurance)} ETB = {birr(estimate.cif_etb)} ETB.", size=8.5,
        )
        pdf.ln(1)
        note = estimate.valuation
        pdf.paragraph("Valuation note", size=8.5, style="B")
        pdf.grid(
            [
                ["Item", "Amount"],
                ["Invoice value", f"{birr(note.invoice_value)} {estimate.currency}"],
                ["External freight", f"{birr(note.external_freight)} {estimate.currency}"],
                ["Internal freight", f"{birr(note.internal_freight)} ETB"],
                ["Insurance", f"{birr(note.insurance)} ETB"],
                ["Other costs", f"{birr(note.other_costs)} ETB"],
                ["Customs value (CIF)", f"{birr(note.customs_value)} ETB"],
            ],
            widths=(130, 50), right_columns=(1,),
        )
        pdf.ln(1)
        total_rows = [["Tax", "Amount"]] + [[t.name, birr(t.amount)] for t in estimate.totals]
        total_rows += [["Taxes (excluding withholding)", birr(estimate.final_taxes)],
                       ["Total to pay", birr(estimate.total_payable)]]
        pdf.grid(total_rows, widths=(130, 50), right_columns=(1,))
        pdf.ln(2)
        line_rows = [["#", "HS code", "CIF", "Duty", "Excise", "VAT", "Surtax", "Levy", "WHT", "Total"]]
        for line in estimate.lines:
            by_code = {t.code: t.amount for t in line.taxes}
            line_rows.append([
                str(line.index + 1), code(line.hs_code), birr(line.cif_etb),
                *(birr(by_code.get(c, Decimal(0))) for c in
                  ("duty", "excise", "vat", "surtax", "social_welfare_levy", "withholding")),
                birr(line.total_payable),
            ])
        pdf.grid(line_rows, widths=(6, 19, 21, 19, 19, 19, 19, 17, 17, 24), right_columns=tuple(range(2, 10)))
        if estimate.warnings:
            pdf.ln(1)
            pdf.bullets([f"Warning: {w}" for w in estimate.warnings], size=8, color=DANGER)



def _rest(pdf: Report, checklist: Checklist, process: Process | None, typed_in: bool, estimate: Estimate | None,
          world: WorldEstimate | None, destination: str | None) -> None:
    # --- checklist -------------------------------------------------------------------
    pdf.heading("4. Documents and permits")

    def requirement_block(requirement: Requirement) -> None:
        numbers = ", ".join(str(i + 1) for i in requirement.lines)
        lines = f" (line{'s' if len(requirement.lines) > 1 else ''} {numbers})" if requirement.lines else ""
        confidence = "" if requirement.confidence == "high" else f" [{requirement.confidence} confidence]"
        color = DANGER if requirement.kind == "prohibited" else INK
        pdf.paragraph(f"{KIND_LABEL[requirement.kind]}: {requirement.title} - {requirement.agency}{lines}{confidence}",
                      size=9, style="B", color=color)
        pdf.bullets(requirement.requirements, size=8.5)
        for form in requirement.forms:
            required = [d.name for d in form.documents if d.required]
            optional = [d.name for d in form.documents if not d.required]
            if required or optional:
                parts = []
                if required:
                    parts.append("required: " + ", ".join(required))
                if optional:
                    parts.append("if applicable: " + ", ".join(optional))
                pdf.paragraph(f"  {form.form_name} - attach {'; '.join(parts)}", size=7.5, color=MUTED)
        pdf.ln(1.5)

    if checklist.goods:
        for requirement in checklist.goods:
            requirement_block(requirement)
    elif destination is not None:
        pass  # the permits of other countries are not known: see the general notes
    else:
        pdf.paragraph("No agency permits found for these HS codes.", size=9)
    if checklist.unclassified_lines:
        pdf.paragraph("Not checked (no HS code): lines "
                      + ", ".join(str(i + 1) for i in checklist.unclassified_lines), color=DANGER, size=8.5)
    pdf.ln(1)
    pdf.paragraph("For every import:", size=9, style="B", color=MUTED)
    pdf.ln(1)
    for requirement in checklist.general:
        requirement_block(requirement)

    # --- shipping process ------------------------------------------------------------------
    number = 5
    if process is not None:
        pdf.heading(f"{number}. Shipping process: {process.mode_label}")
        number += 1
        pdf.paragraph(f"{process.done} of {process.total} stages done.", size=8.5, color=MUTED)
        if process.tracking:
            pdf.paragraph("Tracking: " + "; ".join(
                f"{t.kind_label} {t.number}" + (f" ({t.carrier_name})" if t.carrier_name else "")
                for t in process.tracking
            ), size=8.5)
        pdf.ln(1)
        rows = [["#", "Stage", "Who", "Typical time", "Status"]]
        for position, stage in enumerate(process.stages, start=1):
            status = {"done": f"Done {stage.done_on:%d %b %Y}" if stage.done_on else "Done",
                      "current": "Next", "todo": ""}[stage.status]
            rows.append([str(position), stage.title, stage.who, stage.typical or "-", status])
        pdf.grid(rows, widths=(6, 64, 44, 42, 24))

    # --- method ------------------------------------------------------------------------
    pdf.heading(f"{number}. How this was prepared")
    notes = [
        "The goods and their HS codes were typed in by the user; no AI was used." if typed_in else
        "Line items were read from the invoice by an AI model; HS codes marked 'AI' are suggestions, codes marked "
        "'reviewed' were confirmed by the user.",
        f"Duty rates come from {world.source_title} ({world.source_url}); VAT rates from {world.vat_source_title} "
        f"({world.vat_source_url}); the amounts are computed in code."
        if world is not None else
        "HS codes are given at the 6-digit level shared by every country; national tariff digits are not checked."
        if destination is not None else
        "Rates come from the official tariff on the Ethiopian Electronic Single Window; taxes are computed in code.",
    ]
    if estimate is not None:
        notes += estimate.assumptions
    if world is not None:
        notes += world.assumptions
    pdf.bullets(notes, size=8, color=MUTED)
    pdf.ln(2)
    pdf.paragraph(checklist.disclaimer + " The HS codes must be confirmed by a licensed customs agent.",
                  size=8, color=MUTED, style="I")
