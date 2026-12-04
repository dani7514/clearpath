# ClearPath demo (about 5 minutes)

Use the **Electronics** sample: it shows every feature (several HS codes, an agency permit, a conformity check,
an FOB price with missing freight). All companies and values in the samples are fictional.

## 1. The problem (20 seconds)

An Ethiopian importer gets a commercial invoice from a supplier. Before paying, they need to know the HS code of
each item, what they will pay at customs in birr, which permits and documents are needed, and what happens
between paying the supplier and collecting the goods. Today that takes a customs agent, the 7,667-line tariff and
several agency websites.

## 2. Read the invoice (30 seconds)

- Open the app and click the **Electronics** sample.
- ClearPath reads the seller, invoice number, origin, Incoterm (FOB) and the four line items.
- Point out the note it found while reading: the sample says it is fictional. Real invoices with errors get
  flagged the same way (the Clothing & machinery sample has a totals mismatch).

## 3. Suggest HS codes (60 seconds)

- Click **Suggest HS codes**. An AI agent searches the official tariff and its legal notes for each line, about
  15 to 60 seconds in total when run live (the hosted demo replays a saved run).
- Click a code to open the reasoning: the tariff text, the rates, the alternatives it rejected and the steps it
  took (search, open heading, check chapter, submit).
- Every code is validated against the tariff in code, so the agent cannot invent one.
- Confirm one code with ✓, and change another with the pencil to show the human stays in charge.

## 4. Duties and taxes (45 seconds)

- The estimate appears by itself once every line has a code: customs value, taxes and the total to pay, about
  440,000 ETB for this invoice.
- Open a line to show the calculation: duty, excise, VAT, surtax, social welfare levy and withholding, each from
  the official rates and the day's exchange rate.
- Show the warning: FOB excludes freight and insurance, so the estimate is too low. Type freight 250 and insurance
  30 and click **Recalculate**.

## 5. Documents and permits (30 seconds)

- The phones need ECA type approval and permits; the power bank and solar panel may fall under compulsory
  Ethiopian standards.
- Every import needs the bank permit, cargo insurance and goods declaration; goods from China also need a CIQ
  certificate. Each item links to its Single Window form and source.

## 6. Shipping process (30 seconds)

- Eleven stages from the deal to collecting the goods, tailored to the shipment: the agency permit stage names
  ECA, the freight stage says the importer books it on FOB, and the payment stage quotes the estimate.
- Switch **Sea → Air**: the arrival stage becomes the Bole cargo terminal and the documents an air waybill.
- Mark the first stage done with a note.

## 7. Type in your own goods (30 seconds)

- Click **New shipment**, then **Type in goods**. Add "Lipstick", value 200, and search the HS code by typing
  "lipstick": pick 3304.10.00 from the list.
- Add a second item without a code and pick it on the next page with the pencil.
- This mode uses no AI, so it works for anyone with their own goods, even on the free public demo.

## 8. The report (15 seconds)

- Click **Download PDF report**: invoice, codes and their source, taxes per line, documents, permits and the
  shipping process, to hand to a customs agent or a bank.

## Close

Estimates, not official assessments: the agent's codes are suggestions a licensed customs agent confirms, and the
Ethiopian Customs Commission makes the final assessment. Rates and forms come from the Ethiopian Electronic Single
Window.

## If something goes wrong

- **The hosted demo answers instantly** because the samples' AI results were computed once and are replayed
  (data/demo/results.json); say so if asked. To show the agent working live, run ClearPath locally with
  `DEMO_MODE=false`: the free Gemini tier can take a minute or hit its daily limit, so try it beforehand.
- **The first page load is slow:** free hosting plans put the app to sleep when idle. Open it a minute before.
