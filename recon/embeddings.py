"""Embedding providers.

* HashingEmbedder: offline, deterministic stand-in used by the demo. It hashes the
  normalised words, word pairs and character trigrams into a fixed-size vector, so
  spelling variants and abbreviations land close together. It is NOT a semantic model.
* AzureOpenAIEmbedder: the production path (for example text-embedding-3-small,
  1,536 dimensions), authenticated with Microsoft Entra ID by default.
"""

from __future__ import annotations

import hashlib
import math
from functools import lru_cache

import numpy as np

from .text import normalize, tokens  # noqa: F401


class HashingEmbedder:
    name = "hashing-ngram-v1 (offline stand-in)"

    def __init__(self, dimensions: int = 384):
        self.dimensions = dimensions

    def _bucket(self, feature: str) -> tuple[int, float]:
        h = hashlib.blake2b(feature.encode(), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % self.dimensions
        sign = 1.0 if h[4] & 1 else -1.0
        return idx, sign

    @lru_cache(maxsize=20000)
    def _embed_cached(self, text: str) -> tuple[float, ...]:
        vec = np.zeros(self.dimensions, dtype=np.float32)
        toks = tokens(text, already_normalized=True)
        for t in toks:
            i, s = self._bucket("w:" + t)
            vec[i] += s * 1.0
            padded = f"#{t}#"
            grams = [padded[j:j + 3] for j in range(len(padded) - 2)]
            w = 0.6 / math.sqrt(max(1, len(grams)))
            for g in grams:
                i, s = self._bucket("c:" + g)
                vec[i] += s * w
        for a, b in zip(toks, toks[1:]):
            i, s = self._bucket(f"b:{a}_{b}")
            vec[i] += s * 0.4
        n = float(np.linalg.norm(vec))
        if n > 0:
            vec /= n
        return tuple(float(x) for x in vec)

    def embed(self, text: str) -> list[float]:
        return list(self._embed_cached(normalize(text)))

    def embed_raw(self, text: str) -> list[float]:
        """Embedding of the text as printed (no abbreviation / translation expansion)."""
        from .text import basic_clean

        return list(self._embed_cached(basic_clean(text)))

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


class AzureOpenAIEmbedder:  # pragma: no cover - needs an Azure OpenAI deployment
    def __init__(self, endpoint: str, deployment: str, dimensions: int = 1536, api_key: str | None = None,
                 api_version: str = "2024-10-21"):
        from openai import AzureOpenAI

        if api_key:
            self._client = AzureOpenAI(azure_endpoint=endpoint, api_key=api_key, api_version=api_version)
        else:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider

            provider = get_bearer_token_provider(DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
            self._client = AzureOpenAI(azure_endpoint=endpoint, azure_ad_token_provider=provider, api_version=api_version)
        self.deployment = deployment
        self.dimensions = dimensions
        self.name = f"azure-openai:{deployment}"

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            resp = self._client.embeddings.create(model=self.deployment, input=texts[i:i + 64], dimensions=self.dimensions)
            out.extend(d.embedding for d in resp.data)
        return out


def product_search_text(p: dict) -> str:
    """The text that is indexed (BM25) and embedded (vector) for a product."""
    parts = [p.get("name", ""), p.get("brand", ""), p.get("category", ""), p.get("pack_label", ""),
             p.get("description", ""), " ".join(p.get("keywords") or []), " ".join(p.get("aliases") or [])]
    return " ".join(x for x in parts if x)
