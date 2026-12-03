# ClearPath

AI customs and import assistant for Ethiopia. Upload a commercial invoice and get:

1. Extracted line items
2. Suggested HS codes, with reasoning and confidence
3. An estimate of duty and taxes (customs duty, excise, VAT, surtax, withholding), with every step shown
4. A checklist of required documents and permits

> Status: **Phase 0 done: reference data and tax formula.** See [docs/tax-formula.md](docs/tax-formula.md). Next: Phase 1 skeleton.

## Reference data

All reference data comes from the public pages of the
[Ethiopian Electronic Single Window](https://esw.et/esw-trd/):

| File | Contents |
|---|---|
| `data/reference/tariff.json` | 7,667 national tariff lines (8-digit, HS 2022-based), each with duty, excise, VAT, surtax and withholding rates |
| `data/reference/hs_tree.json` | 98 HS chapters and 1,253 headings with titles |
| `data/reference/exchange_rates/<date>.json` | Customs exchange rates in birr for that day |

To refresh it:

```bash
cd backend
python scripts/fetch_reference_data.py
```

The script waits between requests to keep load on the government server low.

Known quirk in the source data: one code is 7 digits (`7139090`, probably `07139090`). It is kept as published.

## Development

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; use .venv/bin/activate on macOS/Linux
pip install -e ".[dev]"
pytest
```

## Roadmap

| Phase | Scope |
|---|---|
| 0 ✅ | Reference data: tariff, HS tree, exchange rates, official tax formula |
| 1 | Skeleton: FastAPI, Next.js, PostgreSQL + pgvector, file upload |
| 2 | Invoice extraction |
| 3 | HS classification agent |
| 4 | Duty and tax calculator (deterministic, fully tested) |
| 5 | Document and permit checklist |
| 6 | Review UI and PDF report |
| 7 | Deploy and demo |

## Disclaimer

ClearPath produces estimates only. Final classification and duties are decided by the Ethiopian Customs Commission.
