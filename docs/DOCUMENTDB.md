# Azure DocumentDB: indexes and queries used

Sources: Microsoft Learn, "Hybrid search – combining BM25 and vector retrieval" and
"Hybrid search in Azure DocumentDB"; Azure DocumentDB blog on full-text search (preview).
Validate on your cluster: full-text search is **preview** and must be enabled per cluster.

## Indexes (`recon/repository/documentdb.py`)

Vector index on `products.embedding`:

```js
db.runCommand({ createIndexes: "products", indexes: [{
  key: { embedding: "cosmosSearch" }, name: "products_embedding_vec",
  cosmosSearchOptions: { kind: "vector-diskann", similarity: "COS", dimensions: 1536, maxDegree: 32, lBuild: 50 } }] })
```

BM25 search index on `products.search_text` (FTS_MODE=search):

```js
db.runCommand({ createSearchIndexes: "products", indexes: [{ name: "products_fts",
  definition: { mappings: { dynamic: false, fields: { search_text: { type: "string" }, name: { type: "string" }, brand: { type: "string" } } } } }] })
```

Fallback (FTS_MODE=text, also DocumentDB Local): `db.products.createIndex({ search_text: "text" })`.

Plus B-tree indexes: `gtin`, `supplier_items.supplier_sku`, `category`, `inbox(status, seq)`,
`invoices(supplier_id, invoice_number)`, `invoices.status`, `supplier_aliases(supplier_id, key)`.

## Queries

BM25 with typo tolerance:

```js
[{ $search: { index: "products_fts", text: { query: "<normalised line>", path: "search_text", fuzzy: { maxEdits: 1 } } } },
 { $limit: 40 }, { $project: { _id: 1, raw: { $meta: "searchScore" } } }]
```

Vector:

```js
[{ $search: { cosmosSearch: { path: "embedding", vector: [...], k: 40 } } },
 { $project: { _id: 1, raw: { $meta: "searchScore" } } }]
```

Hybrid in one round trip (HYBRID_FUSION=server): vector query, keyword query inlined with `$unionWith`,
each ranked list turned into `w / (k + rank)`, then `$group` sums per product (Reciprocal Rank Fusion, k = 60).
The exact pipeline is shown live in the **Hybrid search** page. HYBRID_FUSION=client runs the two queries and
fuses in Python (same formula); the app falls back to it automatically if the server-side pipeline is refused.

## Why `search_text`

The app stores a normalised copy of the product text (`search_text`, English, abbreviations expanded, plus a
pack token such as `pk6x1000ml`). Invoice lines are normalised the same way before querying, so BM25 compares
like with like, and the pack token lets BM25 prefer the right case size.

## Sizing notes

500 products × 1,536 floats ≈ 3 MB of vectors: tiny. Production catalogues of 50k–500k items are still
comfortable for DiskANN. Invoices embed their lines (≤ 50 lines) in one document; agent traces are separate
to keep invoice documents small.
