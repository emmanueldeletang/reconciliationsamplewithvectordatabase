# Architecture

## Target on Azure

```
Supplier files ──► Blob Storage (invoices-incoming) ──► Event Grid ──► Reconciliation agent worker
                                                                   (Container Apps or Functions)
                                                                      │        │
                                             Document Intelligence ◄──┘        └──► Azure OpenAI
                                             (prebuilt-invoice)                    (embeddings, optional chat)
                                                                      │
                                                                      ▼
                                                          Azure DocumentDB cluster
                       products (search_text + embedding, BM25 search index + DiskANN vector index)
                       inbox · extractions · invoices (lines embedded) · agent_runs · batches
                       supplier_aliases · review_decisions · product_history · suppliers · members
                                                                      │
                                    Review web app (Entra ID) ◄───────┘──► ERP / AP posting (export)
```

One database does both jobs: operational store **and** search engine. A product is written once;
its BM25 and vector indexes are updated by that write. Nothing to synchronise.

## The agent

The agent is a tool-using loop with a deterministic, explainable policy (see `recon/agent.py`):

| Tool | Purpose |
|---|---|
| `extract_document` | Document Intelligence `prebuilt-invoice` → canonical invoice with per-field confidence |
| `resolve_parties` | supplier and member from extracted names / ids |
| `check_duplicate` | same supplier + invoice number already integrated → stop, hold payment |
| `normalize_line` | abbreviations, French/Spanish, OCR digits, pack size, brand, GTIN, supplier SKU |
| `lookup_identifier` | exact GTIN / supplier SKU (indexed find, no search) |
| `lookup_alias` | wording already confirmed by a reviewer for this supplier |
| `hybrid_search` | BM25 + vector in DocumentDB, fused with RRF |
| `rerank` | business reranker: word coverage, vector, BM25, brand, pack, contract, price |
| `retry_search` | second query with the core words when the first result is weak |
| `inspect_catalogue` | brand on the invoice but only legacy records for it → flags a catalogue gap |
| `ask_llm` | optional Azure OpenAI second opinion on ambiguous lines (suggestion only) |
| `decide` | auto-match / review / no match, with reasons |
| `check_line` / `check_invoice` | contract price, amounts, pack, off-contract, read confidence, totals, PO |
| `summarize` | short summary for accounts payable |

Every step is stored in `agent_runs` and shown on the invoice page.

## Decision policy

* **Auto-match**: score ≥ `AUTO_THRESHOLD` (0.80) and no blocking reason: brand conflict, pack conflict,
  ambiguity (top two closer than `AMBIGUITY_MARGIN`), or description read with low confidence (< 0.75) when the score is < 0.90.
* **Review**: score ≥ `REVIEW_THRESHOLD` (0.52).
* **No match**: below; freight / deposit / surcharge lines are recognised as charges.
* Exact GTIN, supplier SKU or reviewer-confirmed wording: score floor 0.97.
* A matched product is not an approval to pay: price and amount checks still apply.

## Reranker weights

| Signal | Weight |
|---|---|
| name coverage (product's core words present on the line) | 0.20 |
| line coverage (line words explained by the product) | 0.14 |
| vector similarity | 0.14 |
| pack size agreement | 0.14 |
| brand agreement | 0.12 |
| price vs contract / list | 0.10 |
| BM25 relative score | 0.08 |
| supplier holds a contract for it | 0.08 |
