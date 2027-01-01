# Import duty and tax formula (Ethiopia)

This document is the reference for ClearPath's duty calculator. The **rates** come from the official
tariff (`data/reference/tariff.json`, one set of rates per 8-digit HS code). This document defines the
**bases** (what each rate is applied to) and the **order**.

Researched on 2026-12-03. Each rule shows its source and how confident we are.

## Inputs

| Symbol | Meaning |
|---|---|
| `CIF` | Customs value in birr: cost + insurance + freight, converted at the customs exchange rate of the day ([Single Window](https://esw.et/esw-trd/refdata/fxrt/fxrtList?menuId=T04010000)) |
| `d, e, v, s, w` | Duty, excise, VAT, surtax and withholding rates for the HS code, from the tariff |

## Calculation (in order)

| # | Tax | Formula | Source | Confidence |
|---|---|---|---|---|
| 1 | Customs duty | `D = CIF × d` | Customs Proclamation 859/2014; tariff rates | High |
| 2 | Excise | `E = (CIF + D) × e` | Excise Tax Proclamation 1186/2020 (base = customs value + customs duty), as summarized by [2merkato](https://www.2merkato.com/articles/tax/54-excise-tax-in-ethiopia), [JETRO](https://www.jetro.go.jp/world/africa/et/trade_03.html) and [Mehrteab Leul](https://mehrteableul.com/index.php/insights/news-and-updates/item/29-new-excise-tax-proclamation-legal-update) | High |
| 3 | Surtax | `S = (CIF + D + E) × s` | Council of Ministers Regulation 133/2007 (10% surtax). Computed **before** VAT, as on the eCMS customs receipt (see below) | Medium-high |
| 4 | Social welfare levy | `L = CIF × 3%` **only when surtax does not apply** (`s = 0`), except for diplomatic goods and Ministry of Finance exclusions | Council of Ministers Regulation 519/2022 (effective 6 Aug 2022): 3% of CIF; exempts goods already subject to surtax. [EY](https://taxnews.ey.com/news/2022-1786-ethiopia-introduces-social-welfare-levy-on-imported-goods) | Medium-high |
| 5 | VAT | `V = (CIF + D + E + S + L) × v` | VAT Proclamation 1341/2024, **Art. 27**: value of an import = customs value + duty, excise and **other fiscal charges**, excluding VAT and withholding. [Text](https://www.metaappz.com/References/ethiopian_laws/federal/pr_1341_2024/en/txt). Confirmed by a real receipt (below) | High |
| 6 | Withholding (advance income tax) | `W = CIF × w` | Income Tax Proclamation (advance tax on imports, referred to in VAT Proc. Art. 27(5)); 3% of CIF per [EY](https://taxnews.ey.com/news/2022-1786-ethiopia-introduces-social-welfare-levy-on-imported-goods), [allaboutETHIO](https://allaboutethio.com/ltax2.html) | High |

### Checked against a real eCMS customs receipt (2027-01-01)

The receipt lists the taxes in the order 01 duty, 03 excise, 05 surtax, 12 social welfare levy, 04 VAT,
15 withholding. Its totals: duty 837,739.65; excise 0; surtax 96,031.20; levy 117,753.99; VAT 853,199.95;
withholding 139,094.25.

- Withholding 139,094.25 / 3% gives CIF = 4,636,475.
- VAT 853,199.95 / 15% = 5,688,000 = CIF + duty + excise + surtax + levy (5,687,999.84; the difference is
  per-line rounding). Without the surtax and the levy the VAT would be 835,536.88, so both are in the VAT base.
- Levy 117,753.99 / 3% = 3,925,133 of CIF, less than the whole CIF: the levy is charged only on the lines
  without surtax.

This replaces the earlier rule (VAT on CIF + duty + excise; surtax on CIF + duty + excise + VAT) and the
EY note that the levy is "not a base for any other tax". The rates come from the tariff and can change;
the order and the bases stay.

**Total payable** = `D + E + S + L + V + W`

Implemented in `backend/clearpath/duty.py` with exact decimal arithmetic, tested against hand-worked
examples in `backend/tests/test_duty.py`. Freight and insurance are shared between lines in proportion
to their value, and each tax is rounded to the cent (half up) per line.

Withholding is a prepayment of income tax: it can be credited against the importer's income tax, so the
report should show it separately from the final taxes.

## Open questions (to confirm with a clearing agent or the Customs Commission)

1. **Surtax base.** The receipt totals confirm the VAT base but can't show the surtax base on its own.
   `CIF + D + E` is the only base that fits without VAT and surtax including each other. A declaration with
   per-line values would confirm it.
2. **Withholding base.** One guide (2merkato) computes withholding on a surtax-inclusive amount. Most
   sources say 3% of CIF. We use CIF.
3. **Social welfare levy scope.** Which surtax-exempt lines are also exempt from the levy (Ministry of
   Finance directive list).
4. **Scanning / service fees.** Older guides mention a 0.07% scanning fee. It is not modelled yet.
5. **Specific excise rates.** Some excise items may be charged per unit or litre rather than as a
   percentage. The tariff data gives only percentages.

The test set of real declarations (Phase 2+) will confirm or correct each rule. Every estimate shows the
step-by-step calculation so a user can check it.
