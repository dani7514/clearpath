"""Load data/reference/*.json into the database (safe to re-run: rows are replaced).

Usage (from the backend/ folder):
    python scripts/load_reference_data.py
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from clearpath.db import get_engine, init_db  # noqa: E402
from clearpath.models import ExchangeRate, HsHeading, TariffLine  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load(session: Session, data_dir: Path = DATA_DIR) -> dict[str, int]:
    tariff = read(data_dir / "tariff.json")["lines"]
    session.execute(delete(TariffLine))
    session.add_all(TariffLine(**line) for line in tariff)

    chapters = read(data_dir / "hs_tree.json")["chapters"]
    session.execute(delete(HsHeading))
    headings = 0
    for chapter in chapters:
        session.add(HsHeading(code=chapter["code"], title=chapter["title"], level=2))
        for heading in chapter["headings"]:
            session.add(HsHeading(code=heading["code"], title=heading["title"], level=4))
            headings += 1

    rates = 0
    for path in sorted((data_dir / "exchange_rates").glob("*.json")):
        payload = read(path)
        rate_date = date.fromisoformat(payload["date"])
        session.execute(delete(ExchangeRate).where(ExchangeRate.rate_date == rate_date))
        for rate in payload["rates"]:
            session.add(
                ExchangeRate(
                    rate_date=rate_date,
                    currency=rate["currency"],
                    name=rate["name"],
                    rate_etb=rate["rate_etb"],
                    per_units=rate["per_units"],
                )
            )
            rates += 1

    session.commit()
    return {"tariff_lines": len(tariff), "chapters": len(chapters), "headings": headings, "exchange_rates": rates}


def main() -> None:
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        counts = load(session)
    for name, count in counts.items():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
