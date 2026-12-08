"""In-process back end that emulates the DocumentDB features the demo uses.

* collections of documents with MongoDB-style filters and updates;
* BM25 full-text search with fuzzy matching (maxEdits 1), like the DocumentDB
  search index with `fuzzy: {maxEdits: 1}`;
* exact k-nearest-neighbour cosine search, like a cosmosSearch vector index;
* hybrid search with Reciprocal Rank Fusion (same formula as the $unionWith pipeline).

It lets the whole demo run on a laptop with no cloud resources.
"""

from __future__ import annotations

import copy
import math
import threading
from collections import Counter, defaultdict

import numpy as np

from ..text import edit_distance_le, tokens
from .base import COLLECTIONS, apply_update, matches, rrf_fuse, sort_docs


class _BM25:
    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs: dict[str, Counter] = {}
        self.lengths: dict[str, int] = {}
        self.df: Counter = Counter()
        self.postings: dict[str, set[str]] = defaultdict(set)
        self.by_len: dict[int, set[str]] = defaultdict(set)

    def upsert(self, pid: str, text: str) -> None:
        self.remove(pid)
        tf = Counter(tokens(text, already_normalized=True))
        self.docs[pid] = tf
        self.lengths[pid] = sum(tf.values())
        for t in tf:
            if not self.postings[t]:
                self.by_len[len(t)].add(t)
            self.df[t] += 1
            self.postings[t].add(pid)

    def remove(self, pid: str) -> None:
        tf = self.docs.pop(pid, None)
        if not tf:
            return
        self.lengths.pop(pid, None)
        for t in tf:
            self.df[t] -= 1
            self.postings[t].discard(pid)
            if not self.postings[t]:
                self.by_len[len(t)].discard(t)

    def _expand(self, term: str, max_edits: int) -> list[tuple[str, float]]:
        out = [(term, 1.0)] if self.postings.get(term) else []
        if max_edits and len(term) >= 4:
            for ln in range(len(term) - max_edits, len(term) + max_edits + 1):
                for cand in self.by_len.get(ln, ()):  # vocabulary terms of similar length
                    if cand != term and edit_distance_le(term, cand, max_edits):
                        out.append((cand, 0.7))
        return out

    def search(self, query: str, k: int, max_edits: int = 1) -> list[tuple[str, float]]:
        n = len(self.docs)
        if not n:
            return []
        avg = sum(self.lengths.values()) / n
        scores: dict[str, float] = defaultdict(float)
        for qt in dict.fromkeys(tokens(query, already_normalized=True)):
            for term, boost in self._expand(qt, max_edits):
                df = self.df[term]
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                for pid in self.postings[term]:
                    tf = self.docs[pid][term]
                    denom = tf + self.k1 * (1 - self.b + self.b * self.lengths[pid] / avg)
                    scores[pid] += boost * idf * tf * (self.k1 + 1) / denom
        return sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:k]


class MemoryRepository:
    backend = "memory"

    def __init__(self, dimensions: int):
        self.dimensions = dimensions
        self._lock = threading.RLock()
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self) -> None:
        with getattr(self, "_lock", threading.RLock()):
            self._data: dict[str, dict[str, dict]] = {c: {} for c in COLLECTIONS}
            self._bm25 = _BM25()
            self._ids: list[str] = []
            self._matrix = np.zeros((0, self.dimensions), dtype=np.float32)
            self._row: dict[str, int] = {}

    def ensure_indexes(self) -> list[str]:
        return ["memory: BM25 (fuzzy maxEdits 1) on products.search_text",
                f"memory: exact cosine kNN on products.embedding ({self.dimensions} dims)"]

    def describe(self) -> dict:
        return {"backend": "In-memory DocumentDB emulation", "fts": "BM25 + fuzzy (emulated)",
                "vector": f"exact cosine kNN, {self.dimensions} dims", "fusion": "RRF (app side, same formula)"}

    # ------------------------------------------------------------------ indexing hooks
    def _index_product(self, doc: dict) -> None:
        pid = doc["_id"]
        self._bm25.upsert(pid, doc.get("search_text", ""))
        emb = doc.get("embedding")
        if emb is None:
            return
        vec = np.asarray(emb, dtype=np.float32)
        if pid in self._row:
            self._matrix[self._row[pid]] = vec
        else:
            self._row[pid] = len(self._ids)
            self._ids.append(pid)
            self._matrix = np.vstack([self._matrix, vec[None, :]]) if len(self._ids) > 1 else vec[None, :].copy()

    def _rebuild_vectors(self) -> None:
        prods = self._data["products"]
        self._ids = list(prods)
        self._row = {pid: i for i, pid in enumerate(self._ids)}
        if self._ids:
            self._matrix = np.asarray([prods[p]["embedding"] for p in self._ids], dtype=np.float32)
        else:
            self._matrix = np.zeros((0, self.dimensions), dtype=np.float32)

    # ------------------------------------------------------------------ CRUD
    def insert_one(self, coll: str, doc: dict) -> None:
        with self._lock:
            if doc["_id"] in self._data[coll]:
                raise KeyError(f"duplicate key {coll}/{doc['_id']}")
            self._data[coll][doc["_id"]] = copy.deepcopy(doc)
            if coll == "products":
                self._index_product(doc)

    def insert_many(self, coll: str, docs: list[dict]) -> None:
        with self._lock:
            for d in docs:
                if d["_id"] in self._data[coll]:
                    raise KeyError(f"duplicate key {coll}/{d['_id']}")
                self._data[coll][d["_id"]] = copy.deepcopy(d)
            if coll == "products":
                for d in docs:
                    self._bm25.upsert(d["_id"], d.get("search_text", ""))
                self._rebuild_vectors()

    def find_one(self, coll: str, flt: dict) -> dict | None:
        with self._lock:
            if set(flt) == {"_id"} and not isinstance(flt["_id"], dict):
                d = self._data[coll].get(flt["_id"])
                return copy.deepcopy(d) if d else None
            for d in self._data[coll].values():
                if matches(d, flt):
                    return copy.deepcopy(d)
            return None

    def find(self, coll, flt=None, sort=None, limit=0, skip=0, projection=None):
        with self._lock:
            docs = [d for d in self._data[coll].values() if matches(d, flt)]
            docs = sort_docs(docs, sort)
            if skip:
                docs = docs[skip:]
            if limit:
                docs = docs[:limit]
            out = []
            for d in docs:
                if projection:
                    excl = {k for k, v in projection.items() if not v}
                    d = {k: v for k, v in d.items() if k not in excl}
                out.append(copy.deepcopy(d))
            return out

    def count(self, coll, flt=None) -> int:
        with self._lock:
            if not flt:
                return len(self._data[coll])
            return sum(1 for d in self._data[coll].values() if matches(d, flt))

    def update_one(self, coll, flt, update, upsert=False) -> int:
        with self._lock:
            target = None
            if set(flt) == {"_id"}:
                target = self._data[coll].get(flt["_id"])
            else:
                target = next((d for d in self._data[coll].values() if matches(d, flt)), None)
            if target is None:
                if not upsert:
                    return 0
                target = {k: v for k, v in flt.items() if not k.startswith("$")}
                self._data[coll][target["_id"]] = target
            apply_update(target, update)
            if coll == "products":
                self._index_product(target)
            return 1

    def replace_one(self, coll, flt, doc, upsert=False) -> None:
        with self._lock:
            existing = self.find_one(coll, flt)
            if existing is None and not upsert:
                return
            self._data[coll][doc["_id"]] = copy.deepcopy(doc)
            if coll == "products":
                self._index_product(doc)

    def delete_many(self, coll, flt) -> int:
        with self._lock:
            ids = [i for i, d in self._data[coll].items() if matches(d, flt)]
            for i in ids:
                del self._data[coll][i]
                if coll == "products":
                    self._bm25.remove(i)
            if coll == "products" and ids:
                self._rebuild_vectors()
            return len(ids)

    # ------------------------------------------------------------------ search
    def text_search(self, query: str, k: int) -> list[tuple[str, float]]:
        with self._lock:
            return [(pid, round(s, 4)) for pid, s in self._bm25.search(query, k)]

    def vector_search(self, vector: list[float], k: int) -> list[tuple[str, float]]:
        with self._lock:
            if not self._ids:
                return []
            q = np.asarray(vector, dtype=np.float32)
            sims = self._matrix @ q
            idx = np.argsort(-sims)[:k]
            return [(self._ids[i], round(float(sims[i]), 4)) for i in idx]

    def hybrid_search(self, query, vector, k, top, rrf_k, weights):
        lists = {"fulltext": self.text_search(query, k), "vector": self.vector_search(vector, k)}
        return rrf_fuse(lists, rrf_k, {"fulltext": weights[0], "vector": weights[1]}, top)
