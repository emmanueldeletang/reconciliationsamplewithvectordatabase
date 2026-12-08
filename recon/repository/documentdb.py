"""Azure DocumentDB back end (also works with DocumentDB Local for CRUD + vector).

Search features used (see docs/DOCUMENTDB.md):
* Vector search  : `createIndexes` with a `cosmosSearch` index (vector-hnsw, vector-diskann
                   or vector-ivf, cosine) and the `$search: {cosmosSearch: ...}` stage.
* Full-text BM25 : `createSearchIndexes` + `$search: {index, text: {query, path, fuzzy}}`
                   (preview: enable "Full-text search" under Settings > Features first),
                   or the classic `$text` index when FTS_MODE=text.
* Hybrid search  : Reciprocal Rank Fusion computed server side in ONE aggregation with
                   `$unionWith` (HYBRID_FUSION=server) or in the app (HYBRID_FUSION=client).

The pipeline builders are pure functions so they can be unit tested and shown in the UI.
"""

from __future__ import annotations

import logging

from .base import COLLECTIONS, rrf_fuse

log = logging.getLogger(__name__)

FTS_INDEX = "products_fts"
VECTOR_INDEX = "products_embedding_vec"
TEXT_INDEX = "products_text"


# ----------------------------------------------------------------------------------
# Pipeline builders
# ----------------------------------------------------------------------------------
def vector_index_spec(kind: str, dimensions: int) -> dict:
    opts: dict = {"kind": kind, "similarity": "COS", "dimensions": dimensions}
    if kind == "vector-hnsw":
        opts.update({"m": 16, "efConstruction": 64})
    elif kind == "vector-diskann":
        opts.update({"maxDegree": 32, "lBuild": 50})
    elif kind == "vector-ivf":
        opts.update({"numLists": 1})
    return {"createIndexes": "products",
            "indexes": [{"key": {"embedding": "cosmosSearch"}, "name": VECTOR_INDEX, "cosmosSearchOptions": opts}]}


def search_index_spec() -> dict:
    return {"createSearchIndexes": "products",
            "indexes": [{"name": FTS_INDEX, "definition": {"mappings": {"dynamic": False, "fields": {
                "search_text": {"type": "string"}, "name": {"type": "string"}, "brand": {"type": "string"}}}}}]}


def fulltext_stages(query: str, k: int, fts_mode: str, fuzzy_edits: int = 1) -> list[dict]:
    if fts_mode == "text":
        return [{"$match": {"$text": {"$search": query}}},
                {"$project": {"_id": 1, "raw": {"$meta": "textScore"}}},
                {"$sort": {"raw": -1}}, {"$limit": k}]
    text: dict = {"query": query, "path": "search_text"}
    if fuzzy_edits:
        text["fuzzy"] = {"maxEdits": fuzzy_edits}
    return [{"$search": {"index": FTS_INDEX, "text": text}}, {"$limit": k},
            {"$project": {"_id": 1, "raw": {"$meta": "searchScore"}}}]


def vector_stages(vector: list[float], k: int) -> list[dict]:
    return [{"$search": {"cosmosSearch": {"path": "embedding", "vector": vector, "k": k}}},
            {"$project": {"_id": 1, "raw": {"$meta": "searchScore"}}}]


def _rank_stages(src: str, weight: float, rrf_k: int) -> list[dict]:
    return [
        {"$group": {"_id": None, "hits": {"$push": "$$ROOT"}}},
        {"$unwind": {"path": "$hits", "includeArrayIndex": "rank"}},
        {"$project": {"_id": "$hits._id", "src": {"$literal": src}, "raw": "$hits.raw",
                      "rank": {"$add": ["$rank", 1]},
                      "rrf": {"$divide": [weight, {"$add": ["$rank", rrf_k, 1]}]}}},
    ]


def hybrid_pipeline(query: str, vector: list[float], k: int, top: int, rrf_k: int,
                    weights: tuple[float, float], fts_mode: str) -> list[dict]:
    """One round trip: vector query, keyword query inlined with $unionWith, RRF in $group."""
    return [
        *vector_stages(vector, k),
        *_rank_stages("vector", weights[1], rrf_k),
        {"$unionWith": {"coll": "products", "pipeline": [
            *fulltext_stages(query, k, fts_mode),
            *_rank_stages("fulltext", weights[0], rrf_k),
        ]}},
        {"$group": {"_id": "$_id", "rrf": {"$sum": "$rrf"},
                    "hits": {"$push": {"src": "$src", "rank": "$rank", "raw": "$raw"}}}},
        {"$sort": {"rrf": -1, "_id": 1}},
        {"$limit": top},
    ]


def shorten_vectors(pipeline):
    """Copy of a pipeline with long vectors abbreviated, for display."""
    if isinstance(pipeline, dict):
        return {k: (f"[{len(v)} floats]" if k == "vector" and isinstance(v, list) else shorten_vectors(v))
                for k, v in pipeline.items()}
    if isinstance(pipeline, list):
        return [shorten_vectors(x) for x in pipeline]
    return pipeline


# ----------------------------------------------------------------------------------
# Repository
# ----------------------------------------------------------------------------------
class DocumentDBRepository:  # pragma: no cover - needs a DocumentDB endpoint
    backend = "documentdb"

    def __init__(self, settings, dimensions: int):
        from pymongo import MongoClient

        if not settings.documentdb_uri:
            raise RuntimeError("DATA_BACKEND=documentdb needs DOCUMENTDB_URI")
        self.settings = settings
        self.dimensions = dimensions
        self.client = MongoClient(settings.documentdb_uri, retryWrites=False, appname="entegra-recon-demo",
                                  tlsAllowInvalidCertificates=settings.documentdb_allow_invalid_cert)
        self.db = self.client[settings.documentdb_database]
        self._server_fusion_ok = settings.hybrid_fusion == "server"

    def reset(self) -> None:
        for c in COLLECTIONS:
            self.db[c].delete_many({})

    def ensure_indexes(self) -> list[str]:
        done = []
        s = self.settings
        try:
            self.db.command(vector_index_spec(s.vector_index_kind, self.dimensions))
            done.append(f"vector index {VECTOR_INDEX} ({s.vector_index_kind}, COS, {self.dimensions} dims)")
        except Exception as exc:  # already exists or not supported
            done.append(f"vector index: {exc}")
        if s.fts_mode == "search":
            try:
                self.db.command(search_index_spec())
                done.append(f"BM25 search index {FTS_INDEX} on search_text")
            except Exception as exc:
                done.append(f"search index: {exc}")
        else:
            self.db.products.create_index([("search_text", "text")], name=TEXT_INDEX, default_language="english")
            done.append(f"$text index {TEXT_INDEX}")
        self.db.products.create_index("gtin", name="ix_gtin")
        self.db.products.create_index("supplier_items.supplier_sku", name="ix_supplier_sku")
        self.db.products.create_index("category", name="ix_category")
        self.db.inbox.create_index([("status", 1), ("seq", 1)], name="ix_status_seq")
        self.db.invoices.create_index([("supplier_id", 1), ("invoice_number", 1)], name="ix_supplier_invoice")
        self.db.invoices.create_index("status", name="ix_status")
        self.db.supplier_aliases.create_index([("supplier_id", 1), ("key", 1)], name="ix_alias")
        done.append("B-tree indexes: gtin, supplier_sku, category, inbox status, invoice keys, aliases")
        return done

    def describe(self) -> dict:
        s = self.settings
        return {"backend": f"Azure DocumentDB ({s.documentdb_database})",
                "fts": "BM25 search index + fuzzy" if s.fts_mode == "search" else "$text index",
                "vector": f"{s.vector_index_kind}, cosine, {self.dimensions} dims",
                "fusion": "RRF server side ($unionWith)" if self._server_fusion_ok else "RRF client side"}

    def insert_one(self, coll, doc):
        self.db[coll].insert_one(doc)

    def insert_many(self, coll, docs):
        if docs:
            self.db[coll].insert_many(docs, ordered=False)

    def find_one(self, coll, flt):
        return self.db[coll].find_one(flt)

    def find(self, coll, flt=None, sort=None, limit=0, skip=0, projection=None):
        cur = self.db[coll].find(flt or {}, projection)
        if sort:
            cur = cur.sort(sort)
        if skip:
            cur = cur.skip(skip)
        if limit:
            cur = cur.limit(limit)
        return list(cur)

    def count(self, coll, flt=None):
        return self.db[coll].count_documents(flt or {})

    def update_one(self, coll, flt, update, upsert=False):
        return self.db[coll].update_one(flt, update, upsert=upsert).matched_count

    def replace_one(self, coll, flt, doc, upsert=False):
        self.db[coll].replace_one(flt, doc, upsert=upsert)

    def delete_many(self, coll, flt):
        return self.db[coll].delete_many(flt).deleted_count

    def text_search(self, query, k):
        rows = self.db.products.aggregate(fulltext_stages(query, k, self.settings.fts_mode))
        return [(r["_id"], float(r.get("raw") or 0)) for r in rows]

    def vector_search(self, vector, k):
        rows = self.db.products.aggregate(vector_stages(vector, k))
        return [(r["_id"], float(r.get("raw") or 0)) for r in rows]

    def hybrid_search(self, query, vector, k, top, rrf_k, weights):
        if self._server_fusion_ok:
            try:
                rows = list(self.db.products.aggregate(
                    hybrid_pipeline(query, vector, k, top, rrf_k, weights, self.settings.fts_mode)))
                out = []
                for i, r in enumerate(rows, start=1):
                    ranks = {h["src"]: h["rank"] for h in r["hits"]}
                    scores = {h["src"]: h["raw"] for h in r["hits"]}
                    out.append({"_id": r["_id"], "rrf": r["rrf"], "ranks": ranks, "scores": scores, "fused_rank": i})
                return out
            except Exception as exc:
                log.warning("server-side fusion failed (%s); switching to client-side RRF", exc)
                self._server_fusion_ok = False
        lists = {"fulltext": self.text_search(query, k), "vector": self.vector_search(vector, k)}
        return rrf_fuse(lists, rrf_k, {"fulltext": weights[0], "vector": weights[1]}, top)
