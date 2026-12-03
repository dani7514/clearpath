# ClearPath

AI customs and import assistant for Ethiopia. Upload a commercial invoice and get:

1. Extracted line items
2. Suggested HS codes, with reasoning and confidence
3. An estimate of duty and taxes (customs duty, excise, VAT, surtax, withholding), with every step shown
4. A checklist of required documents and permits

> Status: **Phase 2: invoice extraction is built.** Upload an invoice and Claude reads its line items; totals are checked in code. Next: Phase 3, the HS classification agent. Tax rules: [docs/tax-formula.md](docs/tax-formula.md).

## Reference data

All reference data comes from the public pages of the
[Ethiopian Electronic Single Window](https://esw.et/esw-trd/):

| File | Contents |
|---|---|
| `data/reference/tariff.json` | 7,667 national tariff lines (8-digit, HS 2022-based), each with duty, excise, VAT, surtax and withholding rates |
| `data/reference/hs_tree.json` | 98 HS chapters and 1,253 headings with titles |
| `data/reference/exchange_rates/<date>.json` | Customs exchange rates in birr for that day |
| `data/reference/tariff_book.json` | Section and chapter legal notes and the full text of 1,222 headings, parsed from the Customs Commission's Tariff Book (English, July 2021, HS 2017-based). Used for notes and descriptions only; codes and rates come from `tariff.json` |

To refresh it:

```bash
cd backend
python scripts/fetch_reference_data.py
```

The script waits between requests to keep load on the government server low.

Known quirk in the source data: one code is 7 digits (`7139090`, probably `07139090`). It is kept as published.

## Running it

Requires Docker. For extraction, copy `backend/.env.example` to `backend/.env` and set `ANTHROPIC_API_KEY`.
For free testing, set `EXTRACTION_PROVIDER=gemini` and `GEMINI_API_KEY` instead (Google's free tier, so use it only with the fictional samples).

```bash
docker compose up -d --build                                    # PostgreSQL (pgvector) + API
docker compose exec api python scripts/load_reference_data.py   # load tariff, HS tree, exchange rates
```

The API runs at http://localhost:8000. Interactive docs are at http://localhost:8000/docs.

Frontend (Node.js 20+):

```bash
cd frontend
npm install
npm run dev                                                     # http://localhost:3000
```

| Endpoint | Purpose |
|---|---|
| `GET /tariff/{hs_code}` | Rates for one tariff line |
| `GET /tariff/search?q=` | Search by code prefix or description words |
| `GET /hs/{root\|chapter}/children` | Browse chapters and headings |
| `GET /exchange-rates/latest` | Latest customs exchange rates |
| `POST /shipments` | Start a shipment |
| `POST /shipments/{id}/documents` | Upload an invoice or other document (PDF, JPEG, PNG, WebP; max 15 MB) |
| `GET /shipments/{id}` | Shipment with its documents |
| `POST /shipments/{id}/documents/{doc}/extract` | Read the document with Claude and store its line items |
| `GET /shipments/{id}/documents/{doc}/extraction` | The stored extraction |

Fictional sample invoices for trying it out are in `data/samples/` (regenerate with `python scripts/make_sample_invoices.py`).

## Development

Tests use an in-memory SQLite database, so they don't need Docker.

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
| 1 ✅ | Skeleton: FastAPI, Next.js, PostgreSQL + pgvector, file upload |
| 2 ✅ | Invoice extraction |
| 3 | HS classification agent |
| 4 | Duty and tax calculator (deterministic, fully tested) |
| 5 | Document and permit checklist |
| 6 | Review UI and PDF report |
| 7 | Deploy and demo |

## Disclaimer

ClearPath produces estimates only. Final classification and duties are decided by the Ethiopian Customs Commission.
