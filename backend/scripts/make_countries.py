"""Build data/reference/countries.json: every country, with its WITS tariff reporter code.

The ISO codes and names come from pycountry; the WITS reporter codes from the WITS data availability list
(https://wits.worldbank.org/API/V1/wits/datasource/trn/dataavailability/country/all/year/all), saved as a file.
EU member states report one common tariff, as the European Union (WITS code 918).

Usage (from backend/):  pip install pycountry  &&  python -m scripts.make_countries <availability.xml>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pycountry

OUT = Path(__file__).resolve().parents[2] / "data" / "reference" / "countries.json"

EU_REPORTER = "918"
EU_MEMBERS = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT",
    "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}
# WITS still lists some countries under older alpha-3 codes.
WITS_ALIASES = {"COD": "ZAR", "SRB": "SER", "MNE": "MNT", "TLS": "TMP", "SDN": "SUD"}
# Territories that apply another country's or the EU's tariff.
SAME_TARIFF = {
    "MC": EU_REPORTER, "SM": EU_REPORTER, "RE": EU_REPORTER, "GP": EU_REPORTER, "MQ": EU_REPORTER,
    "GF": EU_REPORTER, "YT": EU_REPORTER, "MF": EU_REPORTER, "AX": EU_REPORTER,
    "PR": "840", "VI": "840",
}
# Shorter everyday names than the ISO ones.
NAMES = {
    "BO": "Bolivia", "CD": "DR Congo", "FM": "Micronesia", "IR": "Iran", "KP": "North Korea",
    "KR": "South Korea", "LA": "Laos", "MD": "Moldova", "PS": "Palestine", "RU": "Russia", "SY": "Syria",
    "TW": "Taiwan", "TZ": "Tanzania", "VE": "Venezuela", "VN": "Vietnam", "BN": "Brunei", "CV": "Cabo Verde",
    "VA": "Vatican City", "GB": "United Kingdom", "US": "United States",
}


def wits_reporters(xml: str) -> dict[str, str]:
    """ISO alpha-3 -> WITS reporter code, for single countries (not groups)."""
    found = {}
    for match in re.finditer(r'<wits:reporter countrycode="(\w+)" iso3Code="(\w*)" isgroup="(\w+)"', xml):
        code, iso3, group = match.groups()
        if group == "No" and iso3:
            found[iso3] = code
    return found


def main(availability: Path) -> None:
    reporters = wits_reporters(availability.read_text(encoding="utf-8-sig"))
    countries = []
    for country in pycountry.countries:
        alpha2 = country.alpha_2
        name = NAMES.get(alpha2) or getattr(country, "common_name", None) or country.name
        wits = (EU_REPORTER if alpha2 in EU_MEMBERS else SAME_TARIFF.get(alpha2)
                or reporters.get(WITS_ALIASES.get(country.alpha_3, country.alpha_3)))
        countries.append({"code": alpha2, "alpha3": country.alpha_3, "name": name, "wits": wits,
                          "eu": alpha2 in EU_MEMBERS})
    countries.sort(key=lambda c: c["name"])
    OUT.write_text(json.dumps({
        "source": "ISO 3166 (pycountry); WITS tariff reporters from the WITS data availability list",
        "countries": countries,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(countries)} countries, {sum(1 for c in countries if c['wits'])} with a WITS tariff -> {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
