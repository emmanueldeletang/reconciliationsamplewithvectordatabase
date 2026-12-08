"""Second-stage reranking.

Hybrid search gives a shortlist ranked by text and meaning. The reranker re-scores that
shortlist with business evidence that a search engine cannot see: pack size, brand,
supplier contract, price and identifiers. Optionally an LLM (Azure OpenAI) gives a second
opinion on the hard cases; it can only suggest, never auto-approve.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import numpy as np

from .catalog_data import MANUFACTURERS
from .text import Pack, edit_distance_le, normalize, packs_equivalent, parse_pack, tokens

WEIGHTS = {
    "name_coverage": 0.20,   # share of the product's core words present on the invoice line
    "line_coverage": 0.14,   # share of the line's words explained by the product
    "vector": 0.14,          # cosine similarity (semantic proximity)
    "fulltext": 0.08,        # BM25, relative to the best hit
    "brand": 0.12,
    "pack": 0.14,
    "supplier": 0.08,        # the supplier sells this product under an Entegra contract
    "price": 0.10,           # invoiced price close to contract / list price
}

KNOWN_BRANDS = sorted({m for lst in MANUFACTURERS.values() for m, _ in lst}, key=len, reverse=True)


@dataclass
class LineContext:
    raw: str
    supplier_id: str | None = None
    product_code: str | None = None
    unit_price: float | None = None
    quantity: float | None = None
    normalized: str = ""
    toks: list[str] = field(default_factory=list)
    pack: Pack | None = None
    gtin: str | None = None
    supplier_sku: str | None = None
    brands: list[str] = field(default_factory=list)

    @classmethod
    def build(cls, raw: str, supplier_id: str | None = None, product_code: str | None = None,
              unit_price: float | None = None, quantity: float | None = None) -> "LineContext":
        from .text import find_gtin, find_supplier_sku

        n = normalize(raw)
        ctx = cls(raw=raw, supplier_id=supplier_id, product_code=product_code, unit_price=unit_price,
                  quantity=quantity, normalized=n, toks=tokens(n, already_normalized=True), pack=parse_pack(n),
                  gtin=find_gtin(raw), supplier_sku=find_supplier_sku(product_code or "") or find_supplier_sku(raw))
        ctx.brands = detect_brands(n)
        return ctx


def detect_brands(normalized: str) -> list[str]:
    found = []
    words = normalized.split()
    for b in KNOWN_BRANDS:
        bt = normalize(b).split()
        for i in range(len(words) - len(bt) + 1):
            if all(edit_distance_le(words[i + j], bt[j], 1 if len(bt[j]) >= 5 else 0) for j in range(len(bt))):
                found.append(b)
                break
        if not found or found[-1] != b:
            first = bt[0]
            if len(first) >= 4 and first in words:
                found.append(b)
            elif len(first) >= 6 and any(edit_distance_le(w, first, 1) for w in words):
                found.append(b)
    return found


def _fuzzy_in(tok: str, pool: set[str]) -> bool:
    if tok in pool:
        return True
    if len(tok) >= 4:
        return any(abs(len(p) - len(tok)) <= 1 and edit_distance_le(tok, p, 1) for p in pool)
    return False


def core_tokens(product: dict) -> list[str]:
    brand_toks = set(tokens(product.get("brand", "")))
    return [t for t in tokens(product.get("name", "")) if t not in brand_toks]


def product_pack(product: dict) -> Pack | None:
    pk = product.get("pack") or {}
    if pk.get("unit"):
        return Pack(int(pk.get("count", 1)), float(pk["size"]), pk["unit"])
    return parse_pack(normalize(product.get("pack_label", "")))


def reference_price(product: dict, supplier_id: str | None) -> tuple[float | None, str]:
    for si in product.get("supplier_items", []):
        if si["supplier_id"] == supplier_id:
            return si["contract_price"], "contract"
    return product.get("list_price"), "list"


class BusinessReranker:
    def __init__(self, settings):
        self.settings = settings

    def score(self, line: LineContext, product: dict, retrieval: dict, best_ft: float, qvec) -> dict:
        f: dict[str, float] = {}
        reasons: list[str] = []
        ptoks = set(tokens(product.get("search_text", ""), already_normalized=True))
        core = core_tokens(product)
        ltoks = [t for t in line.toks if t not in set(tokens(" ".join(line.brands)))]
        lset = set(line.toks)
        f["name_coverage"] = (sum(_fuzzy_in(t, lset) for t in core) / len(core)) if core else 0.0
        f["line_coverage"] = (sum(_fuzzy_in(t, ptoks) for t in ltoks) / len(ltoks)) if ltoks else 0.5
        emb = product.get("embedding")
        f["vector"] = max(0.0, float(np.dot(np.asarray(emb, dtype=np.float32), qvec))) if emb is not None else 0.0
        ft = (retrieval.get("scores") or {}).get("fulltext")
        f["fulltext"] = min(1.0, ft / best_ft) if (ft and best_ft) else 0.0
        if line.brands:
            f["brand"] = 1.0 if product.get("brand") in line.brands else 0.0
            if f["brand"] == 0.0:
                reasons.append(f"brand on invoice ({', '.join(line.brands)}) differs from {product.get('brand')}")
        else:
            f["brand"] = 0.5
        pp = product_pack(product)
        eq = packs_equivalent(line.pack, pp)
        f["pack"] = 0.5 if eq is None else (1.0 if eq else 0.0)
        if eq is False:
            reasons.append(f"pack {line.pack.label()} on invoice vs {pp.label() if pp else '?'} in catalogue")
        carried = any(si["supplier_id"] == line.supplier_id for si in product.get("supplier_items", []))
        f["supplier"] = 1.0 if carried else 0.4
        ref, _src = reference_price(product, line.supplier_id)
        if line.unit_price and ref:
            dev = abs(line.unit_price - ref) / ref
            f["price"] = 1.0 if dev <= 0.03 else 0.85 if dev <= 0.12 else 0.5 if dev <= 0.30 else 0.15
        else:
            f["price"] = 0.5
        score = sum(WEIGHTS[k] * v for k, v in f.items())
        ident = None
        if line.gtin and line.gtin == product.get("gtin"):
            ident = "GTIN"
        elif line.supplier_sku and any(si["supplier_sku"] == line.supplier_sku for si in product.get("supplier_items", [])):
            ident = "supplier SKU"
        if not ident and retrieval.get("alias"):
            ident = "reviewer-confirmed wording"
        if ident:
            score = max(score, 0.97)
            reasons.insert(0, f"exact {ident} match")
        return {"product_id": product["_id"], "score": round(score, 4), "features": {k: round(v, 3) for k, v in f.items()},
                "identifier": ident, "reasons": reasons,
                "retrieval": {"fused_rank": retrieval.get("fused_rank"), "rrf": round(retrieval.get("rrf", 0.0), 5),
                              "ranks": retrieval.get("ranks", {}), "scores": retrieval.get("scores", {})}}

    def rerank(self, line: LineContext, candidates: list[tuple[dict, dict]], qvec) -> list[dict]:
        q = np.asarray(qvec, dtype=np.float32)
        best_ft = max(((r.get("scores") or {}).get("fulltext") or 0.0 for _, r in candidates), default=0.0)
        scored = [self.score(line, p, r, best_ft, q) for p, r in candidates]
        scored.sort(key=lambda c: (-c["score"], c["retrieval"].get("fused_rank") or 999))
        for i, c in enumerate(scored, start=1):
            c["rerank_rank"] = i
        return scored


class LLMReranker:  # pragma: no cover - needs Azure OpenAI
    """Optional second opinion from a chat model on ambiguous lines (JSON output)."""

    def __init__(self, chat):
        self.chat = chat

    def adjudicate(self, line: LineContext, top: list[tuple[dict, dict]]) -> dict | None:
        options = [{"product_id": p["_id"], "name": p.get("name"), "brand": p.get("brand"), "pack": p.get("pack_label"),
                    "score": c["score"]} for p, c in top]
        prompt = (
            "You reconcile supplier invoice lines to a product catalogue. Pick the product that the invoice line "
            "describes, or null if none fits. Consider product type, brand, pack size and language variants. "
            "Answer JSON {\"product_id\": str|null, \"confidence\": 0-1, \"rationale\": str (max 30 words)}.\n"
            f"Invoice line: {line.raw!r} (unit price {line.unit_price})\nCandidates: {json.dumps(options)}"
        )
        txt = self.chat(prompt)
        m = re.search(r"\{.*\}", txt or "", re.S)
        return json.loads(m.group(0)) if m else None
