"""Settings from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _f(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass
class Settings:
    data_backend: str = field(default_factory=lambda: _env("DATA_BACKEND", "memory"))  # memory | documentdb
    documentdb_uri: str = field(default_factory=lambda: _env("DOCUMENTDB_URI", ""))
    documentdb_database: str = field(default_factory=lambda: _env("DOCUMENTDB_DATABASE", "entegra_recon"))
    documentdb_allow_invalid_cert: bool = field(default_factory=lambda: _env("DOCUMENTDB_ALLOW_INVALID_CERT", "false").lower() == "true")
    fts_mode: str = field(default_factory=lambda: _env("FTS_MODE", "search"))  # search (BM25 index) | text ($text)
    hybrid_fusion: str = field(default_factory=lambda: _env("HYBRID_FUSION", "server"))  # server | client
    vector_index_kind: str = field(default_factory=lambda: _env("VECTOR_INDEX_KIND", "vector-diskann"))

    embeddings: str = field(default_factory=lambda: _env("EMBEDDINGS", "hashing"))  # hashing | azure_openai
    embedding_dimensions: int = field(default_factory=lambda: int(_env("EMBEDDING_DIMENSIONS", "0")))
    azure_openai_endpoint: str = field(default_factory=lambda: _env("AZURE_OPENAI_ENDPOINT", ""))
    azure_openai_api_key: str = field(default_factory=lambda: _env("AZURE_OPENAI_API_KEY", ""))
    azure_openai_embedding_deployment: str = field(default_factory=lambda: _env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"))
    azure_openai_chat_deployment: str = field(default_factory=lambda: _env("AZURE_OPENAI_CHAT_DEPLOYMENT", ""))

    docintel_mode: str = field(default_factory=lambda: _env("DOCINTEL_MODE", "simulated"))  # simulated | azure
    docintel_endpoint: str = field(default_factory=lambda: _env("DOCINTEL_ENDPOINT", ""))

    seed: int = field(default_factory=lambda: int(_env("SEED", "2026")))
    catalog_size: int = field(default_factory=lambda: int(_env("CATALOG_SIZE", "500")))
    initial_invoices: int = field(default_factory=lambda: int(_env("INITIAL_INVOICES", "40")))
    batch_size: int = field(default_factory=lambda: int(_env("BATCH_SIZE", "5")))

    # retrieval and decision
    retrieval_depth: int = field(default_factory=lambda: int(_env("RETRIEVAL_DEPTH", "40")))
    rerank_depth: int = field(default_factory=lambda: int(_env("RERANK_DEPTH", "15")))
    rrf_k: int = field(default_factory=lambda: int(_env("RRF_K", "60")))
    weight_fulltext: float = field(default_factory=lambda: _f("WEIGHT_FULLTEXT", 1.0))
    weight_vector: float = field(default_factory=lambda: _f("WEIGHT_VECTOR", 1.0))
    auto_threshold: float = field(default_factory=lambda: _f("AUTO_THRESHOLD", 0.80))
    review_threshold: float = field(default_factory=lambda: _f("REVIEW_THRESHOLD", 0.52))
    ambiguity_margin: float = field(default_factory=lambda: _f("AMBIGUITY_MARGIN", 0.04))
    price_tolerance_pct: float = field(default_factory=lambda: _f("PRICE_TOLERANCE_PCT", 3.0))
    ocr_min_confidence: float = field(default_factory=lambda: _f("OCR_MIN_CONFIDENCE", 0.75))

    @property
    def dimensions(self) -> int:
        if self.embedding_dimensions:
            return self.embedding_dimensions
        return 1536 if self.embeddings == "azure_openai" else 384

    @property
    def llm_enabled(self) -> bool:
        return bool(self.azure_openai_endpoint and self.azure_openai_chat_deployment)
