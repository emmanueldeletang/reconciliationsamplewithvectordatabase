"""The reconciliation agent.

For each incoming invoice the agent plans and calls tools, and records every step:

  extract_document      Document Intelligence (simulated) -> canonical invoice
  resolve_parties       supplier and Entegra member from the extracted names
  check_duplicate       same supplier + invoice number already integrated?
  per line:
    normalize_line      abbreviations, languages, pack size, identifiers
    lookup_identifier   exact GTIN / supplier SKU (indexed lookup, no search needed)
    lookup_alias        wording already confirmed by a reviewer for this supplier
    hybrid_search       DocumentDB BM25 + vector, fused with RRF
    rerank              business reranker (brand, pack, contract, price, coverage)
    retry_search        second query with the core words when the first is weak
    ask_llm             optional Azure OpenAI second opinion on ambiguous lines
    decide              auto-match / review / no match, with reasons
    check_line          contract price, amount, pack, contract coverage, OCR confidence
  check_invoice         totals, PO, mandatory fields
  summarize             plain-language summary for the AP team

The decision policy is deterministic and explainable; the LLM can only suggest.
"""

from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone

from .checks import SEVERITY_ORDER, check_invoice, check_line
from .docintel import map_invoice
from .rerank import BusinessReranker, LineContext, LLMReranker
from .text import normalize, tokens

CHARGE_WORDS = {"surcharge", "deposit", "fee", "freight", "delivery", "shipping", "handling"}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def alias_key(supplier_id: str | None, normalized: str) -> str:
    return f"{supplier_id or '-'}|{' '.join(sorted(set(tokens(normalized, already_normalized=True))))}"


class Trace:
    def __init__(self):
        self.steps: list[dict] = []

    def add(self, tool: str, summary: str, line_no: int | None = None, detail: dict | None = None, t0: float | None = None):
        self.steps.append({"n": len(self.steps) + 1, "tool": tool, "line_no": line_no, "summary": summary,
                           "detail": detail or {}, "ms": round((time.perf_counter() - t0) * 1000, 2) if t0 else None})


class ReconciliationAgent:
    def __init__(self, repo, searcher, docintel, settings, chat=None):
        self.repo = repo
        self.searcher = searcher
        self.docintel = docintel
        self.settings = settings
        self.reranker = BusinessReranker(settings)
        self.chat = chat
        self.llm = LLMReranker(chat) if chat else None

    # ------------------------------------------------------------------ helpers
    def _products(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        return {p["_id"]: p for p in self.repo.find("products", {"_id": {"$in": ids}})}

    def _resolve_supplier(self, vendor_name: str | None) -> dict | None:
        if not vendor_name:
            return None
        vt = set(tokens(vendor_name))
        best, best_s = None, 0.0
        for s in self.repo.find("suppliers"):
            st = set(tokens(s["name"]))
            sc = len(vt & st) / max(1, len(st))
            if sc > best_s:
                best, best_s = s, sc
        return best if best_s >= 0.5 else None

    def _resolve_member(self, customer_id: str | None, customer_name: str | None) -> dict | None:
        if customer_id:
            m = self.repo.find_one("members", {"_id": customer_id})
            if m:
                return m
        if customer_name:
            return self.repo.find_one("members", {"name": customer_name})
        return None

    # ------------------------------------------------------------------ line matching
    def match_line(self, ln: dict, supplier_id: str | None, trace: Trace) -> dict:
        s = self.settings
        n = ln["line_no"]
        t0 = time.perf_counter()
        ctx = LineContext.build(ln.get("description") or "", supplier_id, ln.get("product_code"),
                                ln.get("unit_price"), ln.get("quantity"))
        trace.add("normalize_line", f"'{ctx.raw}' -> '{ctx.normalized}'" + (f" | pack {ctx.pack.label()}" if ctx.pack else "")
                  + (f" | brand {', '.join(ctx.brands)}" if ctx.brands else ""), n,
                  {"tokens": ctx.toks, "gtin": ctx.gtin, "supplier_sku": ctx.supplier_sku}, t0)

        if set(ctx.toks) & CHARGE_WORDS and len(ctx.toks) <= 3:
            trace.add("decide", "Service charge, not a catalogue product -> no match (informational)", n)
            return self._result(ctx, "no_match", None, [], 0.0, "rule", ["service or freight charge, not a catalogue item"], [])

        method = "hybrid"
        candidates: list[tuple[dict, dict]] = []
        # 1. exact identifiers
        t0 = time.perf_counter()
        hit = None
        if ctx.gtin:
            hit = self.repo.find_one("products", {"gtin": ctx.gtin})
        if not hit and ctx.supplier_sku:
            hit = self.repo.find_one("products", {"supplier_items.supplier_sku": ctx.supplier_sku})
        if ctx.gtin or ctx.supplier_sku:
            trace.add("lookup_identifier", (f"{'GTIN ' + ctx.gtin if ctx.gtin else 'SKU ' + ctx.supplier_sku} -> "
                                            + (hit["_id"] if hit else "not found")), n, {}, t0)
        if hit:
            method = "identifier"
            candidates = [(hit, {"fused_rank": 1, "rrf": 0.0, "ranks": {}, "scores": {}})]
        # 2. learned alias
        if not hit:
            t0 = time.perf_counter()
            al = self.repo.find_one("supplier_aliases", {"_id": alias_key(supplier_id, ctx.normalized)})
            if al:
                p = self.repo.find_one("products", {"_id": al["product_id"]})
                if p:
                    method = "alias"
                    candidates = [(p, {"fused_rank": 1, "rrf": 0.0, "ranks": {}, "scores": {}, "alias": True})]
                    trace.add("lookup_alias", f"Reviewer-confirmed wording for this supplier -> {p['_id']} "
                              f"(confirmed {al.get('count', 1)}x)", n, {}, t0)
        # 3. hybrid search
        qvec = None
        if not candidates:
            t0 = time.perf_counter()
            res = self.searcher.search(ctx.raw)
            qvec = res["vector"]
            prods = self._products([r["_id"] for r in res["fused"]])
            candidates = [(prods[r["_id"]], r) for r in res["fused"] if r["_id"] in prods]
            top3 = ", ".join(f"{r['_id']}(ft#{r['ranks'].get('fulltext', '-')}/vec#{r['ranks'].get('vector', '-')})"
                             for r in res["fused"][:3])
            trace.add("hybrid_search", f"BM25 + vector on '{res['normalized']}' -> {len(candidates)} candidates; top: {top3}",
                      n, {"timings_ms": res["timings_ms"]}, t0)
        if qvec is None:
            qvec = self.searcher.embedder.embed(ctx.raw)
        # 4. rerank
        t0 = time.perf_counter()
        ranked = self.reranker.rerank(ctx, candidates, qvec)
        if ranked:
            trace.add("rerank", f"Business reranker -> {ranked[0]['product_id']} {ranked[0]['score']:.2f}"
                      + (f", runner-up {ranked[1]['product_id']} {ranked[1]['score']:.2f}" if len(ranked) > 1 else ""), n,
                      {"features": ranked[0]["features"]}, t0)
        # 5. retry with core words when weak
        if method == "hybrid" and (not ranked or ranked[0]["score"] < s.auto_threshold):
            core = [t for t in ctx.toks if t not in set(tokens(" ".join(ctx.brands)))]
            if core and " ".join(core) != ctx.normalized:
                t0 = time.perf_counter()
                res2 = self.searcher.search(" ".join(core))
                seen = {p["_id"] for p, _ in candidates}
                new_ids = [r["_id"] for r in res2["fused"] if r["_id"] not in seen]
                prods = self._products(new_ids)
                extra = [(prods[r["_id"]], r) for r in res2["fused"] if r["_id"] in prods]
                if extra:
                    candidates += extra
                    before = ranked[0]["product_id"] if ranked else None
                    ranked = self.reranker.rerank(ctx, candidates, qvec)
                    method = "hybrid+retry"
                    trace.add("retry_search", f"Weak first result: searched core words '{' '.join(core)}' -> +{len(extra)} "
                              f"candidates; best now {ranked[0]['product_id']} {ranked[0]['score']:.2f}"
                              + (" (changed)" if before != ranked[0]["product_id"] else " (unchanged)"), n, {}, t0)
        # 6. decide
        return self._decide(ctx, ln, ranked, {p["_id"]: p for p, _ in candidates}, method, trace)

    def _decide(self, ctx: LineContext, ln: dict, ranked: list[dict], prods: dict, method: str, trace: Trace) -> dict:
        s = self.settings
        n = ln["line_no"]
        if not ranked:
            trace.add("decide", "No candidate -> no match", n)
            return self._result(ctx, "no_match", None, [], 0.0, method, ["no candidate returned"], [])
        top = ranked[0]
        conf = top["score"]
        reasons = list(top["reasons"])
        blocking: list[str] = []
        margin = round(conf - ranked[1]["score"], 4) if len(ranked) > 1 else 1.0
        if not top["identifier"] and len(ranked) > 1 and margin < s.ambiguity_margin and ranked[1]["score"] >= s.review_threshold:
            p1, p2 = prods[top["product_id"]], prods[ranked[1]["product_id"]]
            diff = [x for x, a, b in [("brand", p1.get("brand"), p2.get("brand")),
                                     ("pack", p1.get("pack_label"), p2.get("pack_label")),
                                     ("product", p1.get("name"), p2.get("name"))] if a != b]
            blocking.append(f"ambiguous: {top['product_id']} vs {ranked[1]['product_id']} (differ by {', '.join(diff) or 'details'})")
            conf = round(conf - (s.ambiguity_margin - margin), 4)
        if not top["identifier"]:
            if top["features"].get("brand") == 0.0:
                blocking.append("brand conflict")
            if top["features"].get("pack") == 0.0:
                blocking.append("pack size conflict")
        dconf = (ln.get("confidence") or {}).get("description")
        if dconf is not None and dconf < s.ocr_min_confidence and not top["identifier"] and conf < 0.9:
            blocking.append(f"description read with low confidence ({dconf:.2f})")
        hints = []
        if ctx.brands and top["features"].get("brand") == 0.0:
            t0 = time.perf_counter()
            from .rerank import product_pack
            from .text import packs_equivalent

            legacy = [p for p in self.repo.find("products", {"brand": {"$in": ctx.brands}, "description_quality": "poor"},
                                                projection={"embedding": 0})
                      if packs_equivalent(ctx.pack, product_pack(p)) is not False]
            if legacy:
                hints = [{"product_id": p["_id"], "name": p["name"], "brand": p["brand"], "pack_label": p["pack_label"]}
                         for p in legacy[:3]]
                trace.add("inspect_catalogue", f"Brand {', '.join(ctx.brands)} on the invoice but no well-described match: "
                          f"{', '.join(h['product_id'] for h in hints)} have legacy descriptions - possible catalogue gap", n, {}, t0)
                reasons.append(f"possible catalogue gap: {', '.join(h['product_id'] for h in hints)} ({ctx.brands[0]}) "
                               "has a poor description - improve it and re-run")
        llm_note = None
        if self.llm and (blocking or s.review_threshold <= conf < s.auto_threshold):  # pragma: no cover - LLM optional
            t0 = time.perf_counter()
            try:
                top5 = [(prods[c["product_id"]], c) for c in ranked[:5]]
                llm_note = self.llm.adjudicate(ctx, top5)
                trace.add("ask_llm", f"LLM second opinion: {llm_note.get('product_id')} ({llm_note.get('confidence')}) - "
                          f"{llm_note.get('rationale')}", n, {}, t0)
            except Exception as exc:
                trace.add("ask_llm", f"LLM unavailable: {exc}", n, {}, t0)
        if conf >= s.auto_threshold and not blocking:
            status = "matched"
        elif conf >= s.review_threshold:
            status = "review"
        else:
            status = "no_match"
        if status == "review":
            reasons += blocking or [f"confidence {conf:.2f} below auto threshold {s.auto_threshold:.2f}"]
        elif status == "no_match":
            reasons = [r for r in reasons if r.startswith("possible catalogue gap")] + [f"best candidate {top['product_id']} only {conf:.2f} (< {s.review_threshold:.2f}): likely not in catalogue"]
        trace.add("decide", f"{status.upper()} {top['product_id'] if status != 'no_match' else ''} confidence {conf:.2f}"
                  + (f" - {'; '.join(reasons[:2])}" if reasons else ""), n)
        res = self._result(ctx, status, prods[top["product_id"]] if status != "no_match" else None, ranked[:5], conf,
                           method, reasons, blocking, margin, prods)
        res["catalogue_hints"] = hints
        if llm_note:
            res["llm"] = llm_note
        return res

    def _result(self, ctx, status, product, ranked, conf, method, reasons, blocking, margin=None, prods=None) -> dict:
        prods = prods or {}
        cands = []
        for c in ranked:
            p = prods.get(c["product_id"], {})
            cands.append({**c, "name": p.get("name"), "brand": p.get("brand"), "pack_label": p.get("pack_label"),
                          "category": p.get("category")})
        return {"status": status, "product_id": product["_id"] if product else None,
                "product_name": product.get("name") if product else None,
                "brand": product.get("brand") if product else None,
                "pack_label": product.get("pack_label") if product else None,
                "confidence": round(conf, 4), "method": method, "margin": margin, "reasons": reasons,
                "blocking": blocking, "candidates": cands, "normalized": ctx.normalized,
                "pack_detected": ctx.pack.label() if ctx.pack else None, "brands_detected": ctx.brands}

    # ------------------------------------------------------------------ invoice run
    def run(self, inbox_doc: dict) -> tuple[dict, dict]:
        started = time.perf_counter()
        trace = Trace()
        t0 = time.perf_counter()
        result = self.docintel.analyze(inbox_doc)
        self.repo.replace_one("extractions", {"_id": inbox_doc["_id"]},
                              {"_id": inbox_doc["_id"], "created_at": now_iso(), **result}, upsert=True)
        inv = map_invoice(result)
        low = sum(1 for l in inv["lines"] if (l["confidence"].get("description") or 1) < self.settings.ocr_min_confidence)
        trace.add("extract_document", f"{inv['model']}: {len(inv['lines'])} lines, document confidence "
                  f"{inv['document_confidence']:.2f}" + (f", {low} line(s) read with low confidence" if low else ""), None,
                  {"scanned": inbox_doc.get("scanned")}, t0)
        t0 = time.perf_counter()
        supplier = self._resolve_supplier(inv.get("vendor_name"))
        member = self._resolve_member(inv.get("customer_id"), inv.get("customer_name"))
        trace.add("resolve_parties", f"supplier {supplier['_id'] if supplier else 'UNKNOWN'} / member "
                  f"{member['_id'] if member else 'UNKNOWN'}", None, {}, t0)
        sid = supplier["_id"] if supplier else None
        t0 = time.perf_counter()
        dup = None
        if sid and inv.get("invoice_number"):
            prev = self.repo.find_one("invoices", {"supplier_id": sid, "invoice_number": inv["invoice_number"],
                                                   "status": {"$ne": "duplicate"}})
            dup = prev["_id"] if prev else None
        trace.add("check_duplicate", f"duplicate of {dup}" if dup else "no previous invoice with this number", None, {}, t0)

        lines = []
        for ln in inv["lines"]:
            line = dict(ln)
            if dup:
                line["match"] = {"status": "skipped", "reasons": ["duplicate invoice"], "candidates": []}
                line["checks"] = []
            else:
                line["match"] = self.match_line(ln, sid, trace)
                product = self.repo.find_one("products", {"_id": line["match"]["product_id"]}) if line["match"]["product_id"] else None
                ctx = LineContext.build(ln.get("description") or "", sid, ln.get("product_code"), ln.get("unit_price"), ln.get("quantity"))
                t0 = time.perf_counter()
                line["checks"] = check_line(ctx, ln, product, self.settings, ln.get("confidence"))
                if line["checks"]:
                    trace.add("check_line", "; ".join(c["code"] for c in line["checks"]), ln["line_no"], {}, t0)
            line["review"] = {"status": "pending" if line["match"]["status"] in ("review", "no_match") else "not_required"}
            lines.append(line)
        invoice = {
            "_id": f"INV-{inbox_doc['_id'][4:]}",
            "doc_id": inbox_doc["_id"], "file_name": inbox_doc.get("file_name"), "scanned": inbox_doc.get("scanned"),
            "channel": inbox_doc.get("channel"), "received_at": inbox_doc.get("received_at"), "integrated_at": now_iso(),
            "supplier_id": sid, "supplier_name": supplier["name"] if supplier else inv.get("vendor_name"),
            "member_id": member["_id"] if member else None, "member_name": member["name"] if member else inv.get("customer_name"),
            **{k: inv.get(k) for k in ("invoice_number", "invoice_date", "due_date", "po_number", "subtotal", "tax", "total",
                                       "vendor_name", "vendor_address", "customer_name", "customer_id")},
            "currency": "USD", "header_confidence": inv["header_confidence"], "document_confidence": inv["document_confidence"],
            "extraction_model": inv["model"], "lines": lines, "duplicate_of": dup,
        }
        t0 = time.perf_counter()
        invoice["checks"] = check_invoice(invoice, dup)
        trace.add("check_invoice", "; ".join(c["code"] for c in invoice["checks"]) or "totals consistent, PO present", None, {}, t0)
        self.refresh_status(invoice)
        invoice["summary"] = self.summarize(invoice)
        trace.add("summarize", invoice["summary"])
        run = {"_id": f"RUN-{uuid.uuid4().hex[:10]}", "invoice_id": invoice["_id"], "doc_id": inbox_doc["_id"],
               "started_at": invoice["integrated_at"], "duration_ms": round((time.perf_counter() - started) * 1000, 1),
               "steps": trace.steps, "llm_used": bool(self.llm),
               "tool_counts": _count([st["tool"] for st in trace.steps])}
        invoice["agent_run_id"] = run["_id"]
        invoice["agent_ms"] = run["duration_ms"]
        return invoice, run

    @staticmethod
    def refresh_status(invoice: dict) -> None:
        lines = invoice["lines"]
        open_lines = [l for l in lines if l["review"]["status"] == "pending"]
        exc = [c for l in lines for c in l.get("checks", []) if SEVERITY_ORDER[c["severity"]] >= 2]
        exc += [c for c in invoice.get("checks", []) if SEVERITY_ORDER[c["severity"]] >= 2]
        if invoice.get("duplicate_of"):
            invoice["status"] = "duplicate"
            open_lines, exc = [], []
        elif open_lines:
            invoice["status"] = "needs_review"
        elif exc:
            invoice["status"] = "exceptions"
        else:
            invoice["status"] = "reconciled"
        invoice["counts"] = {
            "lines": len(lines),
            "matched": sum(l["match"]["status"] == "matched" for l in lines),
            "review": sum(l["match"]["status"] == "review" for l in lines),
            "no_match": sum(l["match"]["status"] == "no_match" for l in lines),
            "open": len(open_lines),
            "exceptions": len(exc),
        }
        invoice["overcharge"] = round(sum(c["impact"] for l in lines for c in l.get("checks", [])
                                          if c["code"].startswith("PRICE_ABOVE") and c["impact"] > 0), 2)
        invoice["touchless"] = invoice["status"] == "reconciled" and all(
            l["review"]["status"] == "not_required" for l in lines)

    def summarize(self, inv: dict) -> str:
        c = inv["counts"]
        if inv["status"] == "duplicate":
            return f"Duplicate of {inv['duplicate_of']} (same supplier and invoice number). Not processed again; hold payment."
        parts = [f"{c['lines']} lines: {c['matched']} matched automatically"]
        if c["review"]:
            parts.append(f"{c['review']} to confirm")
        if c["no_match"]:
            parts.append(f"{c['no_match']} not in the catalogue")
        txt = ", ".join(parts) + "."
        codes = [ch["code"] for l in inv["lines"] for ch in l.get("checks", [])] + [ch["code"] for ch in inv.get("checks", [])]
        if inv.get("overcharge"):
            txt += f" Price above contract on {codes.count('PRICE_ABOVE_CONTRACT')} line(s), overcharge ${inv['overcharge']:,.2f}."
        for code, label in [("AMOUNT_MISMATCH", "amount error"), ("NOT_ON_CONTRACT", "off-contract item"),
                            ("PACK_MISMATCH", "pack mismatch"), ("LOW_EXTRACTION_CONFIDENCE", "low-confidence read")]:
            if code in codes:
                txt += f" {codes.count(code)} {label}{'s' if codes.count(code) > 1 else ''}."
        if inv["status"] == "reconciled":
            txt += " Touchless: ready to post."
        if self.chat:  # pragma: no cover - optional LLM rewrite
            try:
                txt = self.chat("Rewrite for an accounts-payable clerk in 2 short sentences, keep every number: " + txt) or txt
            except Exception:
                pass
        return txt


def _count(items: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return out
