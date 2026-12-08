# Invoice reconciliation sample on Azure DocumentDB

A working sample that reconciles supplier invoices against a 500-product catalogue, line by line,
with **hybrid search (BM25 full text + vector) and reranking, all inside Azure DocumentDB**,
and a **reconciliation agent** that decides, checks contract prices and explains itself.

> All data is **synthetic and fictitious**: manufacturers, distributors, member sites, products,
> prices and identifiers are generated. No customer data is used.

## What the demo shows

| Step | What happens | Where |
|---|---|---|
| Catalogue | 500 products from 35 fictitious manufacturers (10 categories), each sold by 1–2 of 8 distributors under a contract price, with GTIN and supplier SKUs. 20 records are "legacy" (opaque name, no description) | `Catalogue` |
| Invoices | Supplier invoices for 10 fictitious member sites: clean lines, supplier SKUs, GTINs, abbreviations (`CHKN BRST BNLS`), typos, French and Spanish, scans with OCR errors, price above contract, amount errors, off-catalogue items, freight charges, duplicates | `Inbox`, **Generate** button |
| Extraction | Simulated Azure AI Document Intelligence `prebuilt-invoice` result (same JSON shape, field confidences, OCR noise on scans) | invoice page › raw JSON |
| Integration 5 by 5 | **Integrate the next 5 invoices**: the agent processes them and writes everything to DocumentDB | `Dashboard`, `Batches` |
| Matching | exact GTIN / SKU / learned wording → else hybrid search (BM25 + vector, RRF) → business rerank (brand, pack, contract, price, word coverage) → decide (auto / review / no match) | invoice page › each line |
| Checks | price vs contract (overcharge in $), qty × price = amount, pack, off-contract item, read confidence, totals, missing PO, duplicate invoice | invoice page |
| Review & learning | confirm, pick another candidate, mark "not in catalogue" or register a new product; confirmation and registration teach the supplier's wording (next time: automatic) | `Review` |
| Catalogue editing | edit name / description / keywords / aliases; the app re-embeds and refreshes `search_text`, DocumentDB indexes follow the write; history kept; re-run the agent on open lines | `Catalogue` › product |
| Hybrid search playground | BM25 list, vector list, RRF fusion and reranked list side by side, plus the exact DocumentDB pipelines; "raw text" switch | `Hybrid search` |

Typical result on the synthetic data (40 invoices, ~250 lines): ~88 % of lines matched automatically,
100 % precision on automatic matches, every off-catalogue item left unmatched, overcharges and duplicates caught.
On 200 invoices (1,190 lines): 86 % automatic, 1 wrong automatic match (99.9 % precision).
These numbers come from synthetic data and an offline embedding stand-in: use them to explain the
approach, not as a benchmark. Recalibrate thresholds on real, labelled invoices.

## Run it (offline, 2 minutes)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                                          # http://127.0.0.1:5000
```

Or the command-line walkthrough (no browser): `python demo_script.py`.

The default back end (`DATA_BACKEND=memory`) emulates the DocumentDB features in-process
(BM25 with fuzzy matching, cosine kNN, RRF), so the demo runs anywhere.

For an item missing from the catalogue, choose **Register as new product** in the review
queue or invoice line details (also available after **Not in catalogue**). Check the
prefilled name, description, pack and list price, and enter a category and optional brand.
Saving creates a searchable product, matches the line and learns the supplier wording.
It does not create an approved supplier contract; off-contract checks remain visible.

## Run it on Azure DocumentDB

1. Create an Azure DocumentDB cluster. For BM25: **Settings › Features › Full-text search › Enable** (preview), wait ~10 minutes.
2. `cp .env.example .env` and set:
   ```
   DATA_BACKEND=documentdb
   DOCUMENTDB_URI=mongodb+srv://<user>:<password>@<cluster>.mongocluster.cosmos.azure.com/?tls=true&authMechanism=SCRAM-SHA-256&retrywrites=false&maxIdleTimeMS=120000
   FTS_MODE=search            # or text for a classic $text index
   HYBRID_FUSION=server       # RRF in one aggregation with $unionWith
   VECTOR_INDEX_KIND=vector-diskann
   ```
3. `python scripts/setup_documentdb.py` (indexes + data), then `python app.py`.

Optional real AI services:

* `EMBEDDINGS=azure_openai`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small` (1,536 dims). Microsoft Entra ID is used when no key is set.
* `AZURE_OPENAI_CHAT_DEPLOYMENT` (for example a GPT-4.1-mini deployment): second opinion on ambiguous lines and plain-language summaries. The LLM only suggests; it never auto-approves.
* `DOCINTEL_MODE=azure` + `DOCINTEL_ENDPOINT`: real Document Intelligence for real files (generated demo invoices stay simulated, they have no file).

Local container stack: `docker compose up` starts the app with **DocumentDB Local**
(`FTS_MODE=text`, client-side fusion).

## Project layout

```
app.py                     Flask entry point
demo_script.py             CLI walkthrough of the full story
recon/
  catalog_data.py          fictitious reference data (items, manufacturers, distributors, members)
  generator.py             500-product catalogue + invoice generator with scenarios and answer key
  text.py                  normalisation: abbreviations, FR/ES, OCR digits, packs, identifiers
  embeddings.py            offline hashing embedder | Azure OpenAI embeddings
  repository/
    memory.py              in-process DocumentDB emulation (BM25 + fuzzy, cosine kNN, RRF)
    documentdb.py          Azure DocumentDB: index specs, $search pipelines, $unionWith RRF
  search.py                hybrid retrieval (one call) + explain mode for the playground
  rerank.py                business reranker (+ optional LLM second opinion)
  checks.py                line and invoice checks
  docintel.py              simulated prebuilt-invoice + mapping (+ real client)
  agent.py                 the reconciliation agent (tools, decision policy, trace)
  service.py               application service used by the web app and the CLI
  web.py                   routes
templates/, static/        UI (no external assets, works offline)
scripts/setup_documentdb.py
tests/                     unit and end-to-end tests
docs/                      ARCHITECTURE.md, DOCUMENTDB.md, DEMO_GUIDE.md
```

## Tests

```bash
pip install pytest && pytest -q
```

## Status and limits

* Verified offline: the full flow (seed, generate, integrate 5 by 5, review, learning, catalogue edit, re-run),
  all pages, and 20 tests, using the in-memory back end.
* **Not yet run against a live Azure DocumentDB cluster**, Azure OpenAI or Document Intelligence. The
  DocumentDB pipelines follow the Microsoft Learn documentation (see docs/DOCUMENTDB.md); validate them on
  your cluster with `scripts/setup_documentdb.py --check`. Full-text search on Azure DocumentDB is in preview.
* The offline embedder is a spelling-based stand-in, not a semantic model.
* Demo security: no authentication on the web app. In Azure, put it behind Microsoft Entra ID
  (App Service / Container Apps built-in authentication) and keep the connection string in Key Vault.
