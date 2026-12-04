"""Load data/reference/*.json into the database (safe to re-run: rows are replaced).

Usage (from the backend/ folder):
    python scripts/load_reference_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from clearpath.db import get_engine, init_db  # noqa: E402
from clearpath.reference import DATA_DIR, load  # noqa: E402,F401  (load is re-exported for tests)


def main() -> None:
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        counts = load(session)
    for name, count in counts.items():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    main()
