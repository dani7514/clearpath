"""Imports into countries other than Ethiopia: the country list and a duty-only estimate.

Ethiopia has the full treatment (its own tariff, every tax, permits and the clearance process). For any other
destination ClearPath estimates the customs duty only, from the World Bank's WITS tariff database (UNCTAD TRAINS):
the MFN applied rate each country reported for every 6-digit HS subheading. Deterministic, no AI.

Limits, shown to the user with the estimate:
  * duty only: VAT, excise and other taxes at import are not included;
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


class CountryOut(BaseModel):
    code: str
    name: str
    full: bool = Field(description="Full treatment (all taxes, permits, process); otherwise duty only")
    duty_data: bool = Field(description="A WITS tariff exists for the country")


@lru_cache
def countries(data_dir: Path = DEFAULT_DATA_DIR) -> dict[str, Country]:
    data = json.loads((data_dir / "countries.json").read_text(encoding="utf-8"))
    return {c["code"]: Country(c["code"], c["alpha3"], c["name"], c.get("wits"), c.get("eu", False))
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


# --- Duty-only estimate ----------------------------------------------------------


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
    warnings: list[str]
    assumptions: list[str]
    source_title: str = "World Bank WITS (UNCTAD TRAINS): MFN applied tariff"
    source_url: str = WITS_SOURCE_URL


def world_warnings(country: Country, incoterm: str | None, freight: Decimal, insurance: Decimal) -> list[str]:
    if country.code in FOB_VALUATION:
        return []
    term = (incoterm or "").upper().strip()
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
) -> WorldEstimate:
    """Customs duty for (description, HS code, value) lines, in the invoice currency."""
    fob = country.code in FOB_VALUATION
    values = [value for _, _, value in items]
    freight_shares = allocate(Decimal(0) if fob else freight, values)
    insurance_shares = allocate(Decimal(0) if fob else insurance, values)
    lines, missing, specific = [], [], []
    for index, ((description, hs_code, value), freight_share, insurance_share) in enumerate(
        zip(items, freight_shares, insurance_shares)
    ):
        code = "".join(ch for ch in hs_code if ch.isdigit())[:6]
        customs_value = value + freight_share + insurance_share
        rate = rate_for(code)
        note = None
        if rate is None:
            missing.append(str(index + 1))
            note = f"No rate for {code} in {country.name}'s tariff"
            lines.append(WorldLine(index=index, description=description, hs_code=code, value=value,
                                   freight_share=freight_share, insurance_share=insurance_share,
                                   customs_value=customs_value, rate=None, duty=money(Decimal(0)), note=note))
            continue
        if rate.minimum != rate.maximum:
            note = f"The rate depends on the national tariff line: {rate.minimum:g}% to {rate.maximum:g}%"
        if rate.non_ad_valorem:
            specific.append(str(index + 1))
            note = (note + "; " if note else "") + "some lines have a duty per quantity, not included"
        average = pct(rate.average)
        lines.append(WorldLine(
            index=index, description=description, hs_code=code, value=value, freight_share=freight_share,
            insurance_share=insurance_share, customs_value=customs_value, rate=average,
            rate_min=pct(rate.minimum), rate_max=pct(rate.maximum),
            duty=money(customs_value * average / 100), note=note,
        ))

    warnings = world_warnings(country, incoterm, freight, insurance)
    if missing:
        warnings.append(f"No duty rate found for line {', '.join(missing)}: their duty is counted as zero.")
    if specific:
        warnings.append(f"Line {', '.join(specific)} can have a duty per quantity (kg, litre, unit), "
                        "which is not included.")
    basis = "FOB" if fob else "CIF"
    goods = sum(values, Decimal(0))
    return WorldEstimate(
        country=country.code, country_name=country.name, currency=currency.upper(),
        incoterm=incoterm.upper() if incoterm else None, valuation_basis=basis, tariff_year=tariff_year,
        goods_value=goods, freight=freight, insurance=insurance,
        customs_value=sum((line.customs_value for line in lines), Decimal(0)), lines=lines,
        duty=sum((line.duty for line in lines), Decimal(0)), warnings=warnings,
        assumptions=[
            f"Customs duty only: VAT, excise and other taxes at import in {country.name} are not included.",
            (f"Customs value = the invoice value ({basis}): {country.name} does not add freight and insurance."
             if fob else "Customs value (CIF) = invoice value + freight + insurance, shared between lines by value."),
            "The general (MFN) rate: a lower rate under a trade agreement needs a certificate of origin and is "
            "not applied.",
            "Where a 6-digit subheading has several national lines, the simple average of their rates is used.",
            f"Rates from {country.name}'s tariff as reported to WITS for {tariff_year}; check the current tariff "
            "with its customs or a licensed customs broker." if tariff_year else
            "Rates as reported to WITS; check the current tariff with customs or a licensed customs broker.",
        ],
    )
