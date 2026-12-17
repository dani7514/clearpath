"""Build data/reference/vat_rates.json: each country's standard VAT or GST rate, charged on imports.

Source: the "VAT or GST or Sales" column of Wikipedia's "List of countries by tax rates", saved from
https://en.wikipedia.org/w/api.php?action=parse&page=List_of_countries_by_tax_rates&prop=text|revid&format=json&formatversion=2
The standard rate is the one marked "(standard)", or the only rate given. Cells with a range (sales taxes that differ
by state, or several federal and state taxes) are set by hand in OVERRIDES, or left out.

Usage (from backend/):  python -m scripts.make_vat_rates <saved answer.json>
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "reference"
PAGE_URL = "https://en.wikipedia.org/wiki/List_of_countries_by_tax_rates"

# code -> (rate or None, note). None: no single rate at import, so the estimate leaves VAT out and says why.
OVERRIDES: dict[str, tuple[float | None, str | None]] = {
    "US": (0.0, "The United States has no VAT; state and local sales or use taxes may apply after import."),
    "CA": (5.0, "Federal GST of 5%; in provinces with HST, the provincial part is also charged at import."),
    "BR": (None, "Brazil charges several federal and state taxes at import (IPI, PIS/COFINS, ICMS): not estimated."),
    # The table gives 14%; the standard rate on the mainland is 18%.
    "TZ": (18.0, "Mainland Tanzania; Zanzibar charges 15%."),
}
# Names in the Wikipedia table that differ from ours.
ALIASES = {
    "Bahamas": "BS", "Gambia": "GM", "The Gambia": "GM", "Congo, Republic of the": "CG", "Republic of the Congo": "CG",
    "Democratic Republic of the Congo": "CD", "Congo, Democratic Republic of the": "CD", "Ivory Coast": "CI",
    "Côte d'Ivoire": "CI", "Czech Republic": "CZ", "Czechia": "CZ", "Hong Kong": "HK", "Macau": "MO", "Macao": "MO",
    "Russia": "RU", "South Korea": "KR", "Korea, South": "KR", "North Korea": "KP", "Taiwan": "TW", "Turkey": "TR",
    "Türkiye": "TR", "Vietnam": "VN", "Laos": "LA", "Syria": "SY", "Iran": "IR", "Moldova": "MD", "Bolivia": "BO",
    "Venezuela": "VE", "Tanzania": "TZ", "Micronesia": "FM", "Federated States of Micronesia": "FM",
    "East Timor": "TL", "Timor-Leste": "TL", "Eswatini": "SZ", "Swaziland": "SZ", "Cape Verde": "CV",
    "Brunei": "BN", "Palestine": "PS", "State of Palestine": "PS", "Kosovo": "XK", "North Macedonia": "MK",
    "Macedonia": "MK", "Saint Kitts and Nevis": "KN", "Saint Lucia": "LC", "Saint Vincent and the Grenadines": "VC",
    "São Tomé and Príncipe": "ST", "Sao Tome and Principe": "ST", "Vatican City": "VA", "Curaçao": "CW",
    "British Virgin Islands": "VG", "United States Virgin Islands": "VI", "Falkland Islands": "FK",
    "Sint Maarten": "SX", "Netherlands": "NL", "Kingdom of the Netherlands": "NL", "Republic of Ireland": "IE",
}
PERCENT = r"(\d+(?:\.\d+)?)\s*%"


def cell_text(cell: str) -> str:
    text = html.unescape(re.sub(r"<br\s*/?>", "\n", cell))
    text = re.sub(r"<sup.*?</sup>", "", text, flags=re.S)
    return re.sub(r"<.*?>", "", text).strip()


def standard_rate(text: str) -> float | None:
    """The standard rate in a cell, or None when it cannot be told apart."""
    marked = re.search(PERCENT + r"\s*\(standard", text, re.I)
    if marked:
        return float(marked.group(1))
    first = re.split(r"\n|\(", text.strip(), maxsplit=1)[0]
    if re.search(r"\d\s*%?\s*[–-]\s*\d", first):  # a range
        return None
    rates = {float(r) for r in re.findall(PERCENT, text)}
    if len(rates) == 1:
        return rates.pop()
    # Several rates: the standard one comes first, alone on its line ("21%\n7% (essential goods)").
    first_rates = re.findall(PERCENT, first)
    return float(first_rates[0]) if len(first_rates) == 1 else None


def main(answer: Path) -> None:
    parsed = json.loads(answer.read_text(encoding="utf-8"))["parse"]
    table = re.search(r'<table class="wikitable.*?</table>', parsed["text"], re.S).group(0)
    countries = json.loads((DATA / "countries.json").read_text(encoding="utf-8"))["countries"]
    by_name = {c["name"]: c["code"] for c in countries}
    rates, unmatched, unclear = {}, [], []
    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        cells = [cell_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) < 9:
            continue
        name = re.sub(r"\s*\(.*?\)$", "", cells[0]).strip()
        code = ALIASES.get(name) or by_name.get(name)
        if code is None:
            unmatched.append(name)
            continue
        text = cells[-2]
        rate = standard_rate(text)
        if rate is None and code not in OVERRIDES:
            unclear.append(f"{code} {name}: {text[:80]!r}")
            continue
        rates[code] = {"rate": rate, "text": re.sub(r"\s+", " ", text)[:200]}
    for code, (rate, note) in OVERRIDES.items():
        rates[code] = {"rate": rate, "note": note}
    (DATA / "vat_rates.json").write_text(json.dumps({
        "source": f"Wikipedia, List of countries by tax rates, revision {parsed['revid']}",
        "source_url": f"{PAGE_URL}?oldid={parsed['revid']}",
        "rates": dict(sorted(rates.items())),
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rates)} rates; unmatched: {unmatched}")
    print("unclear (left out):", *unclear, sep="\n  ")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
