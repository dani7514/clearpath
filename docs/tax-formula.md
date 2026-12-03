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
| 3 | VAT | `V = (CIF + D + E) × v` | VAT Proclamation 1341/2024, **Art. 27**: value of an import = customs value + duty, excise and other fiscal charges, **excluding VAT and advance (withholding) tax**. [Text](https://www.metaappz.com/References/ethiopian_laws/federal/pr_1341_2024/en/txt) | High (see open question 1) |
| 4 | Surtax | `S = (CIF + D + E + V) × s` | Council of Ministers Regulation 133/2007, Art. 4 (base = CIF + duty + excise + VAT), per [2merkato](https://www.2merkato.com/articles/tax/types/457-sur-tax-on-goods-imported-to-ethiopia) | Medium-high |
| 5 | Withholding (advance income tax) | `W = CIF × w` | Income Tax Proclamation (advance tax on imports, referred to in VAT Proc. Art. 27(5)); 3% of CIF per [EY](https://taxnews.ey.com/news/2022-1786-ethiopia-introduces-social-welfare-levy-on-imported-goods), [allaboutETHIO](https://allaboutethio.com/ltax2.html), customs guide | Medium-high |
| 6 | Social welfare levy | `L = CIF × 3%` **only when surtax does not apply** (`s = 0`), except for diplomatic goods and Ministry of Finance exclusions | Council of Ministers Regulation 519/2022 (effective 6 Aug 2022): 3% of CIF; exempts goods already subject to surtax; not a base for any other tax. [EY](https://taxnews.ey.com/news/2022-1786-ethiopia-introduces-social-welfare-levy-on-imported-goods) | Medium |

**Total payable** = `D + E + V + S + W + L`

Implemented in `backend/clearpath/duty.py` with exact decimal arithmetic, tested against hand-worked
examples in `backend/tests/test_duty.py`. Freight and insurance are shared between lines in proportion
to their value, and each tax is rounded to the cent (half up) per line.

Withholding is a prepayment of income tax: it can be credited against the importer's income tax, so the
report should show it separately from the final taxes.

## Open questions (to confirm with a clearing agent or the Customs Commission)

1. **Surtax in the VAT base.** VAT Art. 27 adds "other fiscal charges" to the VAT base, but the surtax base
   already includes VAT, so the two can't both include each other. We follow established practice (VAT
   before surtax, surtax not in the VAT base) until a real declaration shows otherwise.
2. **Withholding base.** One guide (2merkato) computes withholding on a surtax-inclusive amount. Most
   sources say 3% of CIF. We use CIF.
3. **Social welfare levy scope.** Which surtax-exempt lines are also exempt from the levy (Ministry of
   Finance directive list).
4. **Scanning / service fees.** Older guides mention a 0.07% scanning fee. It is not modelled yet.
5. **Specific excise rates.** Some excise items may be charged per unit or litre rather than as a
   percentage. The tariff data gives only percentages.

The test set of real declarations (Phase 2+) will confirm or correct each rule. Every estimate shows the
step-by-step calculation so a user can check it.
