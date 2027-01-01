"""Deterministic import duty and tax calculator for Ethiopia.

The rules, their order and their sources are in docs/tax-formula.md. No AI is involved here: the
rates come from the official tariff and every amount is computed with exact decimal arithmetic,
rounded to the cent (half up) per tax and per line.

Order for each line (CIF = customs value in birr):
    duty        D = CIF × d
    excise      E = (CIF + D) × e
    VAT         V = (CIF + D + E) × v
    surtax      S = (CIF + D + E + V) × s
    withholding W = CIF × w                (advance income tax, creditable)
    levy        L = CIF × 3%  only if s = 0 (social welfare levy)
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field

CENT = Decimal("0.01")
SOCIAL_WELFARE_LEVY_RATE = Decimal("3")

TaxCode = Literal["duty", "excise", "vat", "surtax", "withholding", "social_welfare_levy"]

TAX_NAMES: dict[TaxCode, str] = {
    "duty": "Customs duty",
    "excise": "Excise tax",
    "surtax": "Surtax",
    "social_welfare_levy": "Social welfare levy",
    "vat": "VAT",
    "withholding": "Withholding tax (advance income tax)",
}

# What the invoice price already includes, by Incoterm 2020.
INCLUDES_FREIGHT_AND_INSURANCE = {"CIF", "CIP", "DAP", "DPU", "DDP"}
INCLUDES_FREIGHT_ONLY = {"CFR", "CPT"}
INCLUDES_NEITHER = {"EXW", "FCA", "FAS", "FOB"}


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def pct(rate: float | Decimal) -> Decimal:
    return Decimal(str(rate))


class Rates(BaseModel):
    duty: float
    excise: float
    vat: float
    surtax: float
    withholding: float


class EstimateItem(BaseModel):
    description: str
    hs_code: str
    value: Decimal = Field(description="Line value in the invoice currency, as invoiced")


class Tax(BaseModel):
    code: TaxCode
    name: str
    rate: Decimal = Field(description="Percent")
    base: Decimal = Field(description="Birr")
    amount: Decimal = Field(description="Birr")
    formula: str


class LineEstimate(BaseModel):
    index: int
    description: str
    hs_code: str
    value: Decimal
    freight_share: Decimal
    internal_freight_share: Decimal = Decimal(0)
    other_costs_share: Decimal = Decimal(0)
    deductions_share: Decimal = Decimal(0)
    insurance_share: Decimal = Field(description="Birr")
    cif_foreign: Decimal = Field(description="Value + external and internal freight + other costs, in the invoice "
                                 "currency (insurance is in birr)")
    cif_etb: Decimal = Field(description="cif_foreign converted to birr, plus the insurance share")
    taxes: list[Tax]
    final_taxes: Decimal = Field(description="All taxes except withholding")
    withholding: Decimal
    total_payable: Decimal


class TaxTotal(BaseModel):
    code: TaxCode
    name: str
    amount: Decimal


class ValuationNote(BaseModel):
    """The costs that make up the customs value, as on the eCMS valuation note. Insurance is bought from an
    insurer in Ethiopia, so it is shown in Birr; freight and other costs are in the invoice currency."""

    invoice_value: Decimal = Field(description="In the invoice currency")
    external_freight: Decimal = Field(description="In the invoice currency")
    internal_freight: Decimal = Field(description="In the invoice currency")
    insurance: Decimal = Field(description="Birr")
    other_costs: Decimal = Field(description="In the invoice currency")
    deductions: Decimal = Field(default=Decimal(0), description="In the invoice currency, taken off the value")
    total_costs: Decimal = Field(default=Decimal(0), description="Birr: freight, insurance and other costs "
                                 "less deductions, as the eCMS 'Total Costs'")
    customs_value: Decimal = Field(description="Birr")


class Estimate(BaseModel):
    currency: str
    exchange_rate: Decimal = Field(description="Birr per 1 unit of the currency")
    rate_date: str | None
    incoterm: str | None
    goods_value: Decimal
    freight: Decimal = Field(description="External freight, in the invoice currency")
    internal_freight: Decimal = Decimal(0)
    other_costs: Decimal = Decimal(0)
    deductions: Decimal = Decimal(0)
    insurance: Decimal
    cif_foreign: Decimal
    cif_etb: Decimal
    valuation: ValuationNote
    lines: list[LineEstimate]
    totals: list[TaxTotal]
    final_taxes: Decimal
    withholding: Decimal
    total_payable: Decimal
    warnings: list[str]
    assumptions: list[str]


class EstimateError(ValueError):
    """The estimate cannot be computed from the given inputs."""


ASSUMPTIONS = [
    "Customs value (CIF) = (invoice value + external freight + internal freight + other costs) converted at the "
    "customs exchange rate, plus insurance in birr.",
    "Freight, other costs and insurance are shared between lines in proportion to their value.",
    "Excise base = CIF + duty; surtax base = CIF + duty + excise; VAT base = CIF + duty + excise + surtax + social "
    "welfare levy, in the order of the customs receipt.",
    "Withholding tax is 3% of CIF and can be credited against the importer's income tax.",
    "The 3% social welfare levy applies only to lines without surtax; its exemption lists are not modelled.",
    "Each tax is rounded to the cent. Scanning or service fees and specific (per-unit) excise are not included.",
    "Customs may revalue the goods; this is an estimate, not an assessment.",
]


def freight_insurance_warnings(incoterm: str | None, freight: Decimal, insurance: Decimal) -> list[str]:
    term = (incoterm or "").upper().strip()
    warnings = []
    if not term:
        warnings.append("No Incoterm: check that freight and insurance to Ethiopia are included in the value.")
    elif term in INCLUDES_NEITHER:
        if freight == 0:
            warnings.append(f"{term} price excludes freight, but no freight cost was given: the estimate is too low.")
        if insurance == 0:
            warnings.append(f"{term} price excludes insurance, but no insurance cost was given: the estimate is too low.")
        if term == "EXW":
            warnings.append("EXW: costs to bring the goods to the port of export are also part of the customs value.")
    elif term in INCLUDES_FREIGHT_ONLY:
        if insurance == 0:
            warnings.append(f"{term} price excludes insurance, but no insurance cost was given: the estimate is too low.")
    elif term in {"DAP", "DPU", "DDP"}:
        warnings.append(
            f"{term} price may include delivery costs inside Ethiopia (and, for DDP, the taxes themselves); "
            "customs value may be lower than this estimate assumes."
        )
    elif term not in INCLUDES_FREIGHT_AND_INSURANCE:
        warnings.append(f"Unknown Incoterm {term!r}: check what the value includes.")
    return warnings


def allocate(total: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    """Split `total` over lines in proportion to `weights`; shares add up exactly to `total`."""
    weight_sum = sum(weights, Decimal(0))
    if total == 0 or weight_sum == 0:
        return [Decimal(0)] * len(weights)
    shares = [money(total * weight / weight_sum) for weight in weights]
    shares[-1] += total - sum(shares, Decimal(0))
    return shares


def line_taxes(cif: Decimal, rates: Rates) -> list[Tax]:
    def tax(code: TaxCode, rate: Decimal, base: Decimal, formula: str) -> Tax:
        return Tax(code=code, name=TAX_NAMES[code], rate=rate, base=money(base),
                   amount=money(base * rate / 100), formula=formula)

    # The order of the customs receipt: duty, excise, surtax, social welfare levy, then VAT on all of them.
    duty = tax("duty", pct(rates.duty), cif, "CIF")
    excise = tax("excise", pct(rates.excise), cif + duty.amount, "CIF + duty")
    surtax = tax("surtax", pct(rates.surtax), cif + duty.amount + excise.amount, "CIF + duty + excise")
    levy = None
    if pct(rates.surtax) == 0:
        levy = tax("social_welfare_levy", SOCIAL_WELFARE_LEVY_RATE, cif, "CIF (no surtax on this line)")
    vat_base = cif + duty.amount + excise.amount + surtax.amount + (levy.amount if levy else 0)
    vat = tax("vat", pct(rates.vat), vat_base,
              "CIF + duty + excise + " + ("social welfare levy" if levy else "surtax"))
    withholding = tax("withholding", pct(rates.withholding), cif, "CIF")
    taxes = [duty, excise, surtax] + ([levy] if levy else []) + [vat, withholding]
    return taxes


def estimate(
    items: Sequence[EstimateItem],
    rates_for: Callable[[str], Rates | None],
    currency: str,
    exchange_rate: Decimal,
    *,
    freight: Decimal = Decimal(0),
    insurance: Decimal = Decimal(0),
    insurance_foreign: Decimal = Decimal(0),
    internal_freight: Decimal = Decimal(0),
    other_costs: Decimal = Decimal(0),
    deductions: Decimal = Decimal(0),
    incoterm: str | None = None,
    rate_date: str | None = None,
) -> Estimate:
    """Estimate duties and taxes. `rates_for(hs_code)` returns the tariff rates, or None if unknown.

    Freight (external and internal) and other costs are in the invoice currency. Insurance is in birr, as Ethiopian insurers charge it;
    `insurance_foreign` (an amount printed on the invoice, in its currency) is converted and added to it."""
    if not items:
        raise EstimateError("There are no line items to estimate.")
    if exchange_rate <= 0:
        raise EstimateError("The exchange rate must be positive.")
    if min(freight, insurance, insurance_foreign, internal_freight, other_costs, deductions) < 0:
        raise EstimateError("Freight, insurance, other costs and deductions cannot be negative.")
    insurance = money(insurance + insurance_foreign * exchange_rate)

    resolved: list[tuple[EstimateItem, Rates]] = []
    problems = []
    for index, item in enumerate(items, start=1):
        code = "".join(ch for ch in item.hs_code if ch.isdigit())
        rates = rates_for(code)
        if rates is None:
            problems.append(f"line {index}: {item.hs_code or 'no HS code'} is not a current tariff code")
        elif item.value < 0:
            problems.append(f"line {index}: negative value")
        else:
            resolved.append((item.model_copy(update={"hs_code": code}), rates))
    if problems:
        raise EstimateError("Cannot estimate: " + "; ".join(problems) + ".")

    values = [item.value for item, _ in resolved]
    freight_shares = allocate(freight, values)
    insurance_shares = allocate(insurance, values)
    internal_shares = allocate(internal_freight, values)
    other_shares = allocate(other_costs, values)
    deduction_shares = allocate(deductions, values)
    if deductions > sum(values, Decimal(0)) + freight + internal_freight + other_costs:
        raise EstimateError("Deductions cannot be more than the invoice value and costs.")

    lines: list[LineEstimate] = []
    for index, ((item, rates), freight_share, insurance_share, internal_share, other_share, deduction_share) in \
            enumerate(zip(resolved, freight_shares, insurance_shares, internal_shares, other_shares, deduction_shares)):
        cif_foreign = item.value + freight_share + internal_share + other_share - deduction_share
        cif_etb = money(cif_foreign * exchange_rate) + insurance_share
        taxes = line_taxes(cif_etb, rates)
        withholding = sum((t.amount for t in taxes if t.code == "withholding"), Decimal(0))
        final = sum((t.amount for t in taxes if t.code != "withholding"), Decimal(0))
        lines.append(
            LineEstimate(
                index=index, description=item.description, hs_code=item.hs_code, value=item.value,
                freight_share=freight_share, internal_freight_share=internal_share, other_costs_share=other_share,
                deductions_share=deduction_share,
                insurance_share=insurance_share, cif_foreign=cif_foreign,
                cif_etb=cif_etb, taxes=taxes, final_taxes=final, withholding=withholding,
                total_payable=final + withholding,
            )
        )

    totals = []
    for code, name in TAX_NAMES.items():
        amounts = [t.amount for line in lines for t in line.taxes if t.code == code]
        if amounts:
            totals.append(TaxTotal(code=code, name=name, amount=sum(amounts, Decimal(0))))

    goods_value = sum(values, Decimal(0))
    final_taxes = sum((line.final_taxes for line in lines), Decimal(0))
    withholding = sum((line.withholding for line in lines), Decimal(0))
    cif_etb = sum((line.cif_etb for line in lines), Decimal(0))
    return Estimate(
        currency=currency.upper(),
        exchange_rate=exchange_rate,
        rate_date=rate_date,
        incoterm=incoterm.upper() if incoterm else None,
        goods_value=goods_value,
        freight=freight,
        internal_freight=internal_freight,
        other_costs=other_costs,
        deductions=deductions,
        insurance=insurance,
        cif_foreign=goods_value + freight + internal_freight + other_costs - deductions,
        cif_etb=cif_etb,
        valuation=ValuationNote(
            invoice_value=money(goods_value), external_freight=money(freight), internal_freight=money(internal_freight),
            insurance=insurance, other_costs=money(other_costs), deductions=money(deductions),
            total_costs=money((freight + internal_freight + other_costs - deductions) * exchange_rate) + insurance,
            customs_value=cif_etb,
        ),
        lines=lines,
        totals=totals,
        final_taxes=final_taxes,
        withholding=withholding,
        total_payable=final_taxes + withholding,
        warnings=freight_insurance_warnings(incoterm, freight, insurance),
        assumptions=ASSUMPTIONS,
    )
