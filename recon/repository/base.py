"""Shared repository contract and helpers."""

from __future__ import annotations

import copy
from typing import Any, Iterable, Protocol

# Collections used by the solution (one DocumentDB database).
COLLECTIONS = {
    "products": "Catalogue: one document per product, with search_text + embedding (BM25 and vector indexes).",
    "product_history": "Every catalogue edit (who, when, before/after) - audit trail.",
    "suppliers": "Distributors and their invoice style.",
    "members": "Entegra member sites (ship-to / bill-to).",
    "inbox": "Incoming invoice files waiting to be integrated (simulated upload).",
    "extractions": "Raw Document Intelligence analyzeResult per file.",
    "invoices": "Canonical invoices with lines, match results and checks embedded.",
    "agent_runs": "Step-by-step trace of the reconciliation agent per invoice.",
    "batches": "Integration batches (5 invoices at a time).",
    "supplier_aliases": "Learned 'supplier wording -> product' mappings from reviewer decisions.",
    "review_decisions": "Reviewer decisions (audit).",
    "ground_truth": "Synthetic answer key used ONLY to score accuracy in the demo.",
    "meta": "Counters and demo settings.",
}


class Repository(Protocol):
    backend: str

    def reset(self) -> None: ...
    def ensure_indexes(self) -> list[str]: ...
    def insert_one(self, coll: str, doc: dict) -> None: ...
    def insert_many(self, coll: str, docs: list[dict]) -> None: ...
    def find_one(self, coll: str, flt: dict) -> dict | None: ...
    def find(self, coll: str, flt: dict | None = None, sort: list[tuple[str, int]] | None = None,
             limit: int = 0, skip: int = 0, projection: dict | None = None) -> list[dict]: ...
    def count(self, coll: str, flt: dict | None = None) -> int: ...
    def update_one(self, coll: str, flt: dict, update: dict, upsert: bool = False) -> int: ...
    def replace_one(self, coll: str, flt: dict, doc: dict, upsert: bool = False) -> None: ...
    def delete_many(self, coll: str, flt: dict) -> int: ...
    def text_search(self, query: str, k: int) -> list[tuple[str, float]]: ...
    def vector_search(self, vector: list[float], k: int) -> list[tuple[str, float]]: ...
    def hybrid_search(self, query: str, vector: list[float], k: int, top: int, rrf_k: int,
                      weights: tuple[float, float]) -> list[dict]: ...
    def describe(self) -> dict: ...


# ----------------------------------------------------------------------------------
# Tiny MongoDB filter / update interpreter (enough for this app), used by the memory
# back end and by tests.
# ----------------------------------------------------------------------------------
_MISSING = object()


def get_path(doc: Any, path: str) -> Any:
    """Resolve a dotted path; arrays fan out like MongoDB ("lines.match.product_id")."""
    parts = path.split(".")
    cur = doc
    for i, part in enumerate(parts):
        if isinstance(cur, list):
            if part.isdigit():
                idx = int(part)
                if idx >= len(cur):
                    return _MISSING
                cur = cur[idx]
                continue
            rest = ".".join(parts[i:])
            vals = [get_path(x, rest) for x in cur if isinstance(x, dict)]
            vals = [v for v in vals if v is not _MISSING]
            flat = []
            for v in vals:
                flat.extend(v if isinstance(v, list) else [v])
            return flat if flat else _MISSING
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def _values(v: Any) -> list:
    if v is _MISSING:
        return []
    if isinstance(v, list):
        out = []
        for x in v:
            out.extend(x if isinstance(x, list) else [x])
        return out + [v]
    return [v]


def _cmp(vals: list, op: str, arg: Any) -> bool:
    for v in vals:
        try:
            if op == "$gt" and v > arg or op == "$gte" and v >= arg or op == "$lt" and v < arg or op == "$lte" and v <= arg:
                return True
        except TypeError:
            continue
    return False


def matches(doc: dict, flt: dict | None) -> bool:
    if not flt:
        return True
    for key, cond in flt.items():
        if key == "$or":
            if not any(matches(doc, c) for c in cond):
                return False
            continue
        if key == "$and":
            if not all(matches(doc, c) for c in cond):
                return False
            continue
        raw = get_path(doc, key)
        vals = _values(raw)
        if isinstance(cond, dict) and any(k.startswith("$") for k in cond):
            for op, arg in cond.items():
                if op == "$in" and not any(v in arg for v in vals if not isinstance(v, list)) and not (raw is _MISSING and None in arg):
                    return False
                if op == "$nin" and any(v in arg for v in vals if not isinstance(v, list)):
                    return False
                if op == "$ne" and (arg in vals or (arg is None and raw is _MISSING)):
                    return False
                if op == "$exists" and (raw is not _MISSING) != bool(arg):
                    return False
                if op in ("$gt", "$gte", "$lt", "$lte") and not _cmp(vals, op, arg):
                    return False
                if op == "$regex":
                    import re
                    if not any(isinstance(v, str) and re.search(arg, v, re.I) for v in vals):
                        return False
        else:
            if cond is None:
                if raw is not _MISSING and raw is not None:
                    return False
            elif cond not in vals:
                return False
    return True


def set_path(doc: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if isinstance(cur, list):
            cur = cur[int(p)]
            continue
        cur = cur.setdefault(p, {})
    if isinstance(cur, list):
        cur[int(parts[-1])] = value
    else:
        cur[parts[-1]] = value


def apply_update(doc: dict, update: dict) -> None:
    for op, fields in update.items():
        for path, val in fields.items():
            if op == "$set":
                set_path(doc, path, copy.deepcopy(val))
            elif op == "$inc":
                cur = get_path(doc, path)
                set_path(doc, path, (0 if cur is _MISSING else cur) + val)
            elif op == "$push":
                cur = get_path(doc, path)
                lst = [] if cur is _MISSING else cur
                if isinstance(val, dict) and "$each" in val:
                    lst.extend(copy.deepcopy(val["$each"]))
                else:
                    lst.append(copy.deepcopy(val))
                set_path(doc, path, lst)
            elif op == "$unset":
                parts = path.split(".")
                tgt = get_path(doc, ".".join(parts[:-1])) if len(parts) > 1 else doc
                if isinstance(tgt, dict):
                    tgt.pop(parts[-1], None)
            else:
                raise ValueError(f"unsupported update operator {op}")


def sort_docs(docs: Iterable[dict], sort: list[tuple[str, int]] | None) -> list[dict]:
    out = list(docs)
    for field, direction in reversed(sort or []):
        out.sort(key=lambda d: (get_path(d, field) is _MISSING, _sortable(get_path(d, field))), reverse=direction < 0)
    return out


def _sortable(v: Any) -> Any:
    if v is _MISSING or v is None:
        return ""
    return v


def rrf_fuse(lists: dict[str, list[tuple[str, float]]], rrf_k: int, weights: dict[str, float], top: int) -> list[dict]:
    """Reciprocal Rank Fusion: score = sum(w / (k + rank)). Ranks start at 1."""
    fused: dict[str, dict] = {}
    for src, hits in lists.items():
        w = weights.get(src, 1.0)
        for rank, (pid, raw) in enumerate(hits, start=1):
            e = fused.setdefault(pid, {"_id": pid, "rrf": 0.0, "ranks": {}, "scores": {}})
            e["rrf"] += w / (rrf_k + rank)
            e["ranks"][src] = rank
            e["scores"][src] = raw
    out = sorted(fused.values(), key=lambda e: (-e["rrf"], e["_id"]))
    for i, e in enumerate(out, start=1):
        e["fused_rank"] = i
    return out[:top]
