# ClearPath

**Live demo: https://clearpath-et-web.onrender.com**: try a fictional sample invoice, or type in your own goods (no AI, free). The free server may take a minute to wake up.

AI customs and import assistant for Ethiopia. Upload a commercial invoice and get:

1. Extracted line items
2. Suggested HS codes, with reasoning and confidence
3. An estimate of duty and taxes (customs duty, excise, VAT, surtax, withholding), with every step shown
4. A checklist of required documents and permits
5. The shipping and clearance process, stage by stage, for sea (through Djibouti), air (to Bole) or road, which you tick off as the shipment moves

No invoice file? Type in the goods instead and pick each HS code by searching the tariff by product name. No AI is involved, so this mode is free and works on the public demo with your own goods.

> Status: **All phases done; the demo is live.** Upload an invoice, extract its line items, get suggested HS codes and confirm or correct them, then get the duty and tax estimate, the documents and permits checklist, the shipping process to track, and a PDF report of it all. Deploy: [docs/deploy.md](docs/deploy.md) (Render Blueprint in [render.yaml](render.yaml)). Demo script: [docs/demo.md](docs/demo.md). Tax rules: [docs/tax-formula.md](docs/tax-formula.md).

![ClearPath with the fictional electronics sample: HS codes, the estimated total at customs and progress](docs/screenshot.png)

## How classification works

The classification agent (`backend/clearpath/classification.py`) works like a customs officer:

1. It searches the tariff with formal tariff wording (`search_tariff`).
2. It reads the section and chapter legal notes (`get_chapter`).
3. It opens candidate headings (`get_heading`). Each one shows the Tariff Book's subheading text together with the current official 8-digit lines and their rates.
4. It submits a code, a confidence level, its reasoning with the rules (GRI) it applied, alternatives it rejected, and questions whose answers could change the code.

Code, not the model, checks that the submitted code exists in the current tariff and attaches the official rates. An invalid code goes back to the agent to fix. On the three sample invoices, all 10 items got the expected code. The results are suggestions: a licensed customs agent must confirm them.

## Reference data

All reference data comes from the public pages of the
[Ethiopian Electronic Single Window](https://esw.et/esw-trd/):

| File | Contents |
|---|---|
| `data/reference/tariff.json` | 7,667 national tariff lines (8-digit, HS 2022-based), each with duty, excise, VAT, surtax and withholding rates |
| `data/reference/hs_tree.json` | 98 HS chapters and 1,253 headings with titles |
| `data/reference/exchange_rates/<date>.json` | Customs exchange rates in birr for that day |
| `data/reference/esw_forms.json` | The Single Window's 67 application forms (permits, certificates, the goods declaration) and the documents each one needs, marked required or optional |
| `data/reference/permit_rules.json` | Hand-curated rules for which goods need which agency permit (EFDA, Agricultural Authority, Communications Authority, INSA, Transport, conformity assessment), plus the ban on fuel-powered cars. Each rule has its sources and a confidence level; tests check that every HS prefix and form exists |
| `data/reference/tariff_book.json` | Section and chapter legal notes and the full text of 1,222 headings, parsed from the Customs Commission's Tariff Book (English, July 2021, HS 2017-based). Used for notes and descriptions only; codes and rates come from `tariff.json` |

To refresh it:

```bash
cd backend
python scripts/fetch_reference_data.py
```

The script waits between requests to keep load on the government server low.

Known quirk in the source data: one code is 7 digits (`7139090`, probably `07139090`). It is kept as published.

## Running it

Requires Docker. For extraction and classification, copy `backend/.env.example` to `backend/.env` and set `ANTHROPIC_API_KEY`.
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
| `POST /shipments/{id}/manual-invoice` | Goods typed in by the user (currency, Incoterm, items with values and optional HS codes): no file, no AI |
| `POST /shipments/{id}/documents/{doc}/extract` | Read the document with the AI model and store its line items |
| `GET /shipments/{id}/documents/{doc}/extraction` | The stored extraction |
| `POST /shipments/{id}/documents/{doc}/classify` | Suggest an HS code for every extracted line item |
| `GET /shipments/{id}/documents/{doc}/classifications` | The stored classifications |
| `POST /classify` | Suggest an HS code for one product description |
| `POST /shipments/{id}/documents/{doc}/estimate` | Duties and taxes from the extracted values and HS codes (freight, insurance, Incoterm and codes can be overridden) |
| `POST /estimate` | Duties and taxes for items with known HS codes and values |
| `POST /shipments/{id}/documents/{doc}/checklist` | Documents and permits the shipment needs, by line |
| `POST /checklist` | Documents and permits for goods given by HS code and description |
| `PUT /shipments/{id}/documents/{doc}/lines/{n}/hs-code` | Confirm or correct a line's HS code (must exist in the tariff); `DELETE` goes back to the AI suggestion |
| `GET /shipments/{id}/documents/{doc}/process` | Shipping process stages with progress (optional `freight`, `insurance`, `incoterm` as for the estimate) |
| `PUT /shipments/{id}/documents/{doc}/process` | Set the transport mode: `sea`, `air` or `road` |
| `PUT`, `DELETE /shipments/{id}/documents/{doc}/process/stages/{stage}` | Mark a stage done (with date and note) or not done |
| `POST /shipments/{id}/documents/{doc}/report` | PDF report: invoice, HS codes and their source, taxes per line, documents and permits |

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
| 3 ✅ | HS classification agent |
| 4 ✅ | Duty and tax calculator (deterministic, fully tested) |
| 5 ✅ | Document and permit checklist |
| 6 ✅ | Review UI and PDF report |
| 6b ✅ | Shipping process tracker |
| 7 ✅ | Deploy and demo: production images, public demo mode, Render Blueprint, demo script |

## Disclaimer

ClearPath produces estimates only. Final classification and duties are decided by the Ethiopian Customs Commission.

## License

[MIT](LICENSE) © 2026 Daniel Misganaw. The reference data in `data/reference/` comes from the Ethiopian Electronic Single Window and the Ethiopian Customs Tariff Book; the sample invoices are fictional.
