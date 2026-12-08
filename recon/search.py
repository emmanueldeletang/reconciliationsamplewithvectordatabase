"""Hybrid retrieval: BM25 full text + vector similarity, fused with RRF."""

from __future__ import annotations

import time

from .repository.base import rrf_fuse
from .repository.documentdb import fulltext_stages, hybrid_pipeline, shorten_vectors, vector_stages
from .text import basic_clean, normalize, pack_token, parse_pack


class HybridSearcher:
    def __init__(self, repo, embedder, settings):
        self.repo = repo
        self.embedder = embedder
        self.settings = settings

    def query_text(self, raw: str) -> str:
        n = normalize(raw)
        tok = pack_token(parse_pack(n))
        return f"{n} {tok}".strip()

    def search(self, raw: str, top: int | None = None) -> dict:
        """Production path: one hybrid call (server-side RRF on DocumentDB)."""
        s = self.settings
        q = self.query_text(raw)
        t0 = time.perf_counter()
        vec = self.embedder.embed(raw)
        t1 = time.perf_counter()
        fused = self.repo.hybrid_search(q, vec, s.retrieval_depth, top or s.rerank_depth, s.rrf_k,
                                        (s.weight_fulltext, s.weight_vector))
        t2 = time.perf_counter()
        return {"query": raw, "normalized": q, "vector": vec, "fused": fused,
                "timings_ms": {"embed": round((t1 - t0) * 1000, 2), "hybrid": round((t2 - t1) * 1000, 2)}}

    def explain(self, raw: str, top: int = 10, raw_mode: bool = False) -> dict:
        """Playground path: run both legs separately so each ranking can be displayed.

        raw_mode skips the agent's normalisation (abbreviations, translations, pack token) to show
        how each engine behaves on the text exactly as printed."""
        s = self.settings
        if raw_mode:
            q = basic_clean(raw)
            vec = self.embedder.embed_raw(raw) if hasattr(self.embedder, "embed_raw") else self.embedder.embed(raw)
        else:
            q = self.query_text(raw)
            vec = self.embedder.embed(raw)
        t0 = time.perf_counter()
        ft = self.repo.text_search(q, s.retrieval_depth)
        t1 = time.perf_counter()
        vs = self.repo.vector_search(vec, s.retrieval_depth)
        t2 = time.perf_counter()
        fused = rrf_fuse({"fulltext": ft, "vector": vs}, s.rrf_k,
                         {"fulltext": s.weight_fulltext, "vector": s.weight_vector}, top)
        fts_mode = s.fts_mode if s.data_backend == "documentdb" else "search"
        return {
            "query": raw, "normalized": q, "vector": vec,
            "fulltext": ft[:top], "vector_hits": vs[:top], "fused": fused,
            "timings_ms": {"fulltext": round((t1 - t0) * 1000, 2), "vector": round((t2 - t1) * 1000, 2)},
            "pipelines": {
                "fulltext": fulltext_stages(q, s.retrieval_depth, fts_mode),
                "vector": shorten_vectors(vector_stages(vec, s.retrieval_depth)),
                "hybrid": shorten_vectors(hybrid_pipeline(q, vec, s.retrieval_depth, top, s.rrf_k,
                                                          (s.weight_fulltext, s.weight_vector), fts_mode)),
            },
        }
