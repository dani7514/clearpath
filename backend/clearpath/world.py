"""Imports into countries other than Ethiopia: the country list and a duty and VAT estimate.

Ethiopia has the full treatment (its own tariff, every tax, permits and the clearance process). For any other
destination ClearPath estimates the customs duty, from the World Bank's WITS tariff database (UNCTAD TRAINS):
the MFN applied rate each country reported for every 6-digit HS subheading, and the VAT or GST at the country's
standard rate (data/reference/vat_rates.json). Deterministic, no AI.

Limits, shown to the user with the estimate:
  * duty and VAT only: excise and other taxes at import are not included, nor reduced VAT rates;
  * the general (MFN) rate: preferential rates under trade agreements are not applied;
  * a subheading can hold several national lines with different rates: the simple average is used,
    and the range is shown;
  * specific duties (per kg, per litre, per unit) are not in the averages;
  * the data is a few years old (each country's latest year in WITS).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from clearpath.duty import INCLUDES_FREIGHT_AND_INSURANCE, INCLUDES_FREIGHT_ONLY, INCLUDES_NEITHER, allocate, money, pct

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"

ETHIOPIA = "ET"
WITS_URL = "https://wits.worldbank.org/API/V1/SDMX/V21/datasource/TRN"
WITS_SOURCE_URL = "https://wits.worldbank.org/tariff/trains/en/country/all/partner/wld/product/all"
WITS_YEARS_BACK = 8

# Countries whose customs value is the price at export (FOB): freight and insurance to the border are not dutiable.
FOB_VALUATION = {"US", "CA", "AU", "NZ", "ZA", "BW", "LS", "NA", "SZ"}


@dataclass(frozen=True)
class Country:
    code: str  # ISO 3166 alpha-2
    alpha3: str
    name: str
    wits: str | None  # WITS tariff reporter (918 for the EU members)
    eu: bool = False
    currency: str | None = None  # ISO 4217


class CountryOut(BaseModel):
    code: str
    name: str
    full: bool = Field(description="Full treatment (all taxes, permits, process); otherwise duty only")
    duty_data: bool = Field(description="A WITS tariff exists for the country")


@lru_cache
def countries(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Country]:
    data = json.loads((data_dir / "countries.json").read_text(encoding="utf-8"))
    return {c["code"]: Country(c["code"], c["alpha3"], c["name"], c.get("wits"), c.get("eu", False),
                              c.get("currency"))
            for c in data["countries"]}


def get_country(code: str | None) -> Country | None:
    return countries().get((code or "").strip().upper())


def country_out(country: Country) -> CountryOut:
    return CountryOut(code=country.code, name=country.name, full=country.code == ETHIOPIA,
                      duty_data=country.wits is not None)


# --- WITS tariff --------------------------------------------------------------


@dataclass(frozen=True)
class WitsRate:
    average: float  # percent, simple average of the ad valorem national lines
    minimum: float
    maximum: float
    lines: int  # national tariff lines under the subheading
    non_ad_valorem: int  # lines with a specific duty, not in the average


class WitsError(RuntimeError):
    """WITS could not be reached or returned something unexpected."""


def parse_wits(payload: dict) -> dict[str, WitsRate]:
    """6-digit HS code -> rate, from a WITS SDMX JSON answer for one reporter and year."""
    structure = payload["structure"]
    dimensions = structure["dimensions"]["series"]
    products = next(d for d in dimensions if d["id"] == "PRODUCTCODE")["values"]
    attributes = {a["id"]: (i, a["values"]) for i, a in enumerate(structure["attributes"]["observation"])}
    series = payload["dataSets"][0]["series"]
    # The key positions in the answer do not always follow keyPosition: the product is the varying part.
    positions = [key.split(":") for key in series]
    varying = [i for i in range(len(positions[0])) if len({p[i] for p in positions}) > 1] if positions else []
    product_at = varying[0] if varying else next(i for i, d in enumerate(dimensions) if d["id"] == "PRODUCTCODE")

    def attribute(observation: list, name: str) -> float:
        index, values = attributes[name]
        position = observation[index + 1]
        if position is None:
            return 0.0
        try:
            return float(values[position]["id"])
        except ValueError:  # empty in some answers
            return 0.0

    rates = {}
    for key, value in series.items():
        observation = value["observations"]["0"]
        code = products[int(key.split(":")[product_at])]["id"]
        if observation[0] is None or len(code) != 6:
            continue
        rates[code] = WitsRate(
            average=float(observation[0]), minimum=attribute(observation, "MIN_RATE"),
            maximum=attribute(observation, "MAX_RATE"), lines=int(attribute(observation, "TOTALNOOFLINES")),
            non_ad_valorem=int(attribute(observation, "NBR_NA_LINES")),
        )
    return rates


class WitsClient:
    def __init__(self, base_url: str = WITS_URL, timeout: float = 120):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def fetch(self, reporter: str, years: Sequence[int] | None = None) -> tuple[int, dict[str, WitsRate]]:
        """The reporter's latest tariff: (year, rates). Tries the most recent years first."""
        this_year = date.today().year
        for year in years or range(this_year, this_year - WITS_YEARS_BACK, -1):
            url = f"{self.base_url}/reporter/{reporter}/partner/000/product/all/year/{year}/datatype/reported"
            try:
                response = httpx.get(url, params={"format": "JSON"}, timeout=self.timeout,
                                     headers={"User-Agent": "ClearPath"})
            except httpx.HTTPError as error:
                raise WitsError(f"WITS could not be reached ({error.__class__.__name__})") from error
            if response.status_code == 404:
                continue  # no tariff reported for that year
            if response.status_code != 200:
                raise WitsError(f"WITS answered {response.status_code}")
            try:
                rates = parse_wits(response.json())
            except (ValueError, KeyError, IndexError, StopIteration) as error:
                raise WitsError("WITS returned an unexpected answer") from error
            if rates:
                return year, rates
        raise WitsError(f"WITS has no tariff for this country in the last {WITS_YEARS_BACK} years")


_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def reporter_lock(reporter: str) -> threading.Lock:
    """One download per country at a time."""
    with _locks_guard:
        return _locks.setdefault(reporter, threading.Lock())


# --- VAT or GST at import -----------------------------------------------------------

VAT_SOURCE_FILE = "vat_rates.json"
# What the VAT is charged on, besides the customs value and the duty.
VAT_ADDS_FREIGHT = {"AU", "NZ"}  # GST on the value of the taxable importation: FOB + transport + insurance + duty
VAT_UPLIFT = {"ZA": Decimal("10")}  # South Africa: VAT on the customs value plus 10%, plus duty


@dataclass(frozen=True)
class VatRate:
    rate: Decimal | None  # percent; None when there is no single rate at import
    note: str | None = None


@lru_cache
def vat_table(data_dir: Path = DEFAULT_DATA_DIR) -> tuple[dict[str, VatRate], str, str]:
    """country code -> standard rate, with the source title and URL."""
    path = data_dir / VAT_SOURCE_FILE
    if not path.exists():
        return {}, "", ""
    data = json.loads(path.read_text(encoding="utf-8"))
    rates = {code: VatRate(None if r["rate"] is None else pct(r["rate"]), r.get("note"))
             for code, r in data["rates"].items()}
    return rates, data["source"], data["source_url"]


def vat_for(code: str) -> VatRate | None:
    return vat_table()[0].get(code)


# --- Duty and VAT estimate ----------------------------------------------------------


class WorldLine(BaseModel):
    index: int
    description: str
    hs_code: str = Field(description="6-digit subheading")
    value: Decimal
    freight_share: Decimal
    insurance_share: Decimal
    customs_value: Decimal
    rate: Decimal | None = Field(description="Percent; None when the tariff has no rate for the subheading")
    rate_min: Decimal | None = None
    rate_max: Decimal | None = None
    duty: Decimal
    vat_base: Decimal
    vat: Decimal
    total: Decimal = Field(description="Duty + VAT")
    note: str | None = None


class WorldEstimate(BaseModel):
    country: str
    country_name: str
    currency: str
    incoterm: str | None
    valuation_basis: str  # CIF or FOB
    tariff_year: int | None
    goods_value: Decimal
    freight: Decimal
    insurance: Decimal
    customs_value: Decimal
    lines: list[WorldLine]
    duty: Decimal
    vat_rate: Decimal | None = Field(description="Standard VAT or GST rate, percent; None when unknown")
    vat_base_rule: str
    vat: Decimal
    total: Decimal = Field(description="Duty + VAT")
    warnings: list[str]
    assumptions: list[str]
    source_title: str = "World Bank WITS (UNCTAD TRAINS): MFN applied tariff"
    source_url: str = WITS_SOURCE_URL
    vat_source_title: str = ""
    vat_source_url: str = ""
    # The amounts in the country's own currency, at the day's market rate (None when not available).
    local_currency: str | None = None
    local_rate: Decimal | None = Field(None, description="Local currency units for one invoice currency unit")
    local_rate_date: str | None = None
    local_rate_source: str | None = None
    local_customs_value: Decimal | None = None
    local_duty: Decimal | None = None
    local_vat: Decimal | None = None
    local_total: Decimal | None = None


def world_warnings(country: Country, incoterm: str | None, freight: Decimal, insurance: Decimal) -> list[str]:
    term = (incoterm or "").upper().strip()
    if country.code in FOB_VALUATION and country.code not in VAT_ADDS_FREIGHT:
        return []
    if not term:
        return [f"No Incoterm: check that freight and insurance to {country.name} are included in the value."]
    warnings = []
    if term in INCLUDES_NEITHER and freight == 0:
        warnings.append(f"{term} price excludes freight, but no freight cost was given: the estimate is too low.")
    if term in INCLUDES_NEITHER | INCLUDES_FREIGHT_ONLY and insurance == 0:
        warnings.append(f"{term} price excludes insurance, but no insurance cost was given: the estimate is too low.")
    if term in {"DAP", "DPU", "DDP"}:
        warnings.append(f"{term} price may include delivery costs inside {country.name}; the customs value may be "
                        "lower than this estimate assumes.")
    elif term and term not in INCLUDES_FREIGHT_AND_INSURANCE | INCLUDES_NEITHER | INCLUDES_FREIGHT_ONLY:
        warnings.append(f"Unknown Incoterm {term!r}: check what the value includes.")
    return warnings


def vat_base_rule(code: str) -> str:
    if code in VAT_ADDS_FREIGHT:
        return "export value + freight + insurance + duty"
    if code in VAT_UPLIFT:
        return f"customs value + {VAT_UPLIFT[code]:g}% + duty"
    return "customs value + duty"


def world_estimate(
    country: Country,
    items: Sequence[tuple[str, str, Decimal]],
    rate_for: Callable[[str], WitsRate | None],
    currency: str,
    *,
    tariff_year: int | None,
    freight: Decimal = Decimal(0),
    insurance: Decimal = Decimal(0),
    incoterm: str | None = None,
    vat: VatRate | None = None,
    vat_source: tuple[str, str] = ("", ""),
) -> WorldEstimate:
    """Customs duty and VAT for (description, HS code, value) lines, in the invoice currency.

    vat is the country's standard VAT or GST rate (None: not known, so not included)."""
    fob = country.code in FOB_VALUATION
    vat_rate = vat.rate if vat else None
    uplift = VAT_UPLIFT.get(country.code, Decimal(0))
    values = [value for _, _, value in items]
    freight_shares = allocate(freight, values)
    insurance_shares = allocate(insurance, values)
    lines, missing, specific = [], [], []
    for index, ((description, hs_code, value), freight_share, insurance_share) in enumerate(
        zip(items, freight_shares, insurance_shares)
    ):
        code = "".join(ch for ch in hs_code if ch.isdigit())[:6]
        customs_value = value if fob else value + freight_share + insurance_share
        rate = rate_for(code)
        notes = []
        if rate is None:
            missing.append(str(index + 1))
            notes.append(f"No duty rate for {code} in {country.name}'s tariff")
            average = None
            duty = money(Decimal(0))
        else:
            if rate.minimum != rate.maximum:
                notes.append(f"The rate depends on the national tariff line: {rate.minimum:g}% to {rate.maximum:g}%")
            if rate.non_ad_valorem:
                specific.append(str(index + 1))
                notes.append("some lines have a duty per quantity, not included")
            average = pct(rate.average)
            duty = money(customs_value * average / 100)
        base = customs_value + duty
        if country.code in VAT_ADDS_FREIGHT:
            base += freight_share + insurance_share
        if uplift:
            base += money(customs_value * uplift / 100)
        line_vat = money(base * vat_rate / 100) if vat_rate is not None else money(Decimal(0))
        lines.append(WorldLine(
            index=index, description=description, hs_code=code, value=value, freight_share=freight_share,
            insurance_share=insurance_share, customs_value=customs_value, rate=average,
            rate_min=pct(rate.minimum) if rate else None, rate_max=pct(rate.maximum) if rate else None,
            duty=duty, vat_base=money(base), vat=line_vat, total=duty + line_vat,
            note="; ".join(notes) or None,
        ))

    warnings = world_warnings(country, incoterm, freight, insurance)
    if missing:
        warnings.append(f"No duty rate found for line {', '.join(missing)}: their duty is counted as zero.")
    if specific:
        warnings.append(f"Line {', '.join(specific)} can have a duty per quantity (kg, litre, unit), "
                        "which is not included.")
    if vat_rate is None:
        warnings.append((vat.note if vat and vat.note else f"The VAT rate for {country.name} is not known")
                        + ": VAT is not included in this estimate.")
    basis = "FOB" if fob else "CIF"
    goods = sum(values, Decimal(0))
    duty_total = sum((line.duty for line in lines), Decimal(0))
    vat_total = sum((line.vat for line in lines), Decimal(0))
    rule = vat_base_rule(country.code)
    vat_lines = []
    if vat_rate is not None:
        vat_lines.append(
            f"VAT or GST at the standard rate of {vat_rate:g}% on {rule}. Goods with a reduced or zero rate "
            "(often food, medicines, books) pay less; excise and other taxes at import are not included."
            if vat_rate > 0 else (vat.note or f"No VAT at import in {country.name}.") if vat else ""
        )
        if vat and vat.note and vat_rate > 0:
            vat_lines.append(vat.note)
    return WorldEstimate(
        country=country.code, country_name=country.name, currency=currency.upper(),
        incoterm=incoterm.upper() if incoterm else None, valuation_basis=basis, tariff_year=tariff_year,
        goods_value=goods, freight=freight, insurance=insurance,
        customs_value=sum((line.customs_value for line in lines), Decimal(0)), lines=lines,
        duty=duty_total, vat_rate=vat_rate, vat_base_rule=rule, vat=vat_total, total=duty_total + vat_total,
        warnings=warnings,
        assumptions=[
            *vat_lines,
            (f"Customs value = the invoice value ({basis}): {country.name} does not add freight and insurance."
             if fob else "Customs value (CIF) = invoice value + freight + insurance, shared between lines by value."),
            "The general (MFN) duty rate: a lower rate under a trade agreement needs a certificate of origin and is "
            "not applied.",
            "Where a 6-digit subheading has several national lines, the simple average of their duty rates is used.",
            f"Duty rates from {country.name}'s tariff as reported to WITS for {tariff_year}; check the current "
            "tariff with its customs or a licensed customs broker." if tariff_year else
            "Duty rates as reported to WITS; check the current tariff with customs or a licensed customs broker.",
        ],
        vat_source_title=vat_source[0], vat_source_url=vat_source[1],
    )
