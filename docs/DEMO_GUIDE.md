# Demo guide (15–20 minutes)

1. **Dashboard** (1 min): 500-product catalogue, 40 supplier invoices waiting, the 5-step flow.
2. **Integrate the next 5 invoices** (3 min): the overlay lists what the agent does; the batch page shows
   5 invoices, every line, the proposed product, confidence and checks. Point at a French line
   (`Saumon fume tranche…`), an abbreviated one (`UNSLTD BTR ALPINE 4X2.5KG`), an off-catalogue item left unmatched.
3. **Open an invoice** (4 min): the document on the left, Document Intelligence confidences, then open a line
   to review: normalised text, candidates with BM25 rank, vector rank, RRF and rerank evidence. Scroll to the
   agent trace. Optional: "Show answer key".
4. **Hybrid search** (3 min): `EVOO casa verdeli 6x1l`, then the same with **Raw text** ticked: BM25 finds nothing,
   which shows why the agent normalises first. Show the DocumentDB pipelines.
5. **Catalogue fix** (3 min): Catalogue › filter *Poor (legacy)* or follow a "possible catalogue gap" link from a
   review line, **Use this suggestion**, save with "re-check open lines". The line becomes matched.
6. **Review and learning** (2 min): confirm an ambiguous line (e.g. `Ground Black Pepper`). Enter an invoice by hand
   with the same wording for the same supplier: it is now matched automatically via the learned wording.
7. **Integrate 5 more / Generate 10 new invoices** to show the flow is repeatable; finish on the dashboard KPIs:
   automatic rate, precision, overcharge found, duplicates stopped.

Reset at any time with **Reset demo** (same seed = same story).
