"""Download the official tariff, HS chapters/headings, today's exchange rates and the permit forms
(with their required documents) from esw.et.

Usage (from the backend/ folder):
    python scripts/fetch_reference_data.py
    python scripts/fetch_reference_data.py --skip-headings
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from clearpath.sources.esw import EswClient, to_dict  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  wrote {path.relative_to(DATA_DIR.parents[1])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-headings", action="store_true", help="skip the ~100 heading requests")
    args = parser.parse_args()

    client = EswClient()
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    source = {"source": "Ethiopian Electronic Single Window (https://esw.et/esw-trd/)", "fetched_at": fetched_at}

    print("Fetching tariff...")
    tariff = client.fetch_tariff()
    print(f"  {len(tariff)} tariff lines")
    write_json(DATA_DIR / "tariff.json", {**source, "count": len(tariff), "lines": [to_dict(t) for t in tariff]})

    print("Fetching HS chapters...")
    chapters = client.fetch_chapters()
    tree = []
    for chapter in chapters:
        entry = {**to_dict(chapter), "headings": []}
        if not args.skip_headings:
            entry["headings"] = [to_dict(h) for h in client.fetch_headings(chapter.code)]
        tree.append(entry)
    headings = sum(len(c["headings"]) for c in tree)
    print(f"  {len(tree)} chapters, {headings} headings")
    write_json(DATA_DIR / "hs_tree.json", {**source, "chapters": tree})

    today = date.today()
    print(f"Fetching exchange rates for {today.isoformat()}...")
    rates = client.fetch_exchange_rates(today)
    print(f"  {len(rates)} currencies")
    write_json(
        DATA_DIR / "exchange_rates" / f"{today.isoformat()}.json",
        {**source, "date": today.isoformat(), "rates": [to_dict(r) for r in rates]},
    )

    print("Fetching permit forms...")
    forms = client.fetch_permit_forms()
    print(f"  {len(forms)} forms from {len({f.agency_code for f in forms})} agencies")
    write_json(DATA_DIR / "esw_forms.json", {**source, "forms": [to_dict(f) for f in forms]})


if __name__ == "__main__":
    main()
