"""Application service: everything the web app and the demo script do goes through here."""

from __future__ import annotations

import copy
import math
import threading
import time
import uuid

from .agent import ReconciliationAgent, alias_key, now_iso
from .config import Settings
from .docintel import SimulatedDocumentIntelligence
from .embeddings import HashingEmbedder, product_search_text
from .generator import DataGenerator
from .repository import make_repository
from .search import HybridSearcher
from .text import normalize

EDITABLE_FIELDS = ("name", "description", "keywords", "aliases", "brand", "pack_label", "list_price", "status")


class ReconService:
    def __init__(self, settings: Settings | None = None, repo=None):
        self.settings = settings or Settings()
        s = self.settings
        if s.embeddings == "azure_openai":  # pragma: no cover
            from .embeddings import AzureOpenAIEmbedder

            self.embedder = AzureOpenAIEmbedder(s.azure_openai_endpoint, s.azure_openai_embedding_deployment,
                                                s.dimensions, s.azure_openai_api_key or None)
        else:
            self.embedder = HashingEmbedder(s.dimensions)
        self.repo = repo or make_repository(s, s.dimensions)
        if s.docintel_mode == "azure":  # pragma: no cover
            from .docintel import AzureDocumentIntelligence

            self.docintel = AzureDocumentIntelligence(s.docintel_endpoint)
        else:
            self.docintel = SimulatedDocumentIntelligence()
        from .llm import make_chat

        self.chat = make_chat(s)
        self.generator = DataGenerator(s.seed)
        self.searcher = HybridSearcher(self.repo, self.embedder, s)
        self.agent = ReconciliationAgent(self.repo, self.searcher, self.docintel, s, self.chat)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ setup
    def prepare_product(self, p: dict) -> dict:
        from .rerank import product_pack
        from .text import pack_token

        p["search_text"] = (normalize(product_search_text(p)) + " " + pack_token(product_pack(p))).strip()
        p["embedding"] = self.embedder.embed(product_search_text(p))
        p["embedding_model"] = self.embedder.name
        return p

    def bootstrap(self) -> None:
        if self.repo.count("products") == 0:
            self.reset_demo()

    def reset_demo(self, catalog_size: int | None = None, initial_invoices: int | None = None) -> dict:
        s = self.settings
        with self._lock:
            t0 = time.perf_counter()
            self.repo.reset()
            indexes = self.repo.ensure_indexes()
            products, suppliers, members = self.generator.build_catalog(catalog_size or s.catalog_size)
            for p in products:
                self.prepare_product(p)
            self.repo.insert_many("products", products)
            self.repo.insert_many("suppliers", suppliers)
            self.repo.insert_many("members", members)
            self.repo.insert_one("meta", {"_id": "counters", "seq": 0, "batch": 0, "reset_at": now_iso()})
            self._generate(initial_invoices if initial_invoices is not None else s.initial_invoices)
            return {"products": len(products), "suppliers": len(suppliers), "members": len(members),
                    "invoices": self.repo.count("inbox"), "indexes": indexes,
                    "seconds": round(time.perf_counter() - t0, 2)}

    def _next(self, field: str, n: int = 1) -> int:
        meta = self.repo.find_one("meta", {"_id": "counters"}) or {"seq": 0, "batch": 0}
        start = meta.get(field, 0) + 1
        self.repo.update_one("meta", {"_id": "counters"}, {"$inc": {field: n}}, upsert=True)
        return start

    def _generate(self, n: int) -> list[str]:
        if n <= 0:
            return []
        products = self.repo.find("products", projection={"embedding": 0})
        for p in products:  # the generator needs the original wording of legacy items
            p.setdefault("_i18n", {})
        suppliers = self.repo.find("suppliers")
        members = self.repo.find("members")
        prev = self.repo.find("inbox", sort=[("seq", -1)], limit=60)
        start = self._next("seq", n)
        pairs = self.generator.generate_invoices(products, suppliers, members, n, start, previous=prev)
        self.repo.insert_many("inbox", [d for d, _ in pairs])
        self.repo.insert_many("ground_truth", [t for _, t in pairs])
        return [d["_id"] for d, _ in pairs]

    def generate_invoices(self, n: int = 10) -> list[str]:
        with self._lock:
            return self._generate(n)

    def add_manual_invoice(self, supplier_id: str, member_id: str, lines: list[dict], invoice_number: str | None = None) -> str:
        sup = self.repo.find_one("suppliers", {"_id": supplier_id})
        mem = self.repo.find_one("members", {"_id": member_id})
        if not sup or not mem:
            raise ValueError("unknown supplier or member")
        seq = self._next("seq")
        clean = []
        for i, l in enumerate([l for l in lines if (l.get("description") or "").strip()], start=1):
            q = float(l.get("quantity") or 1)
            up = round(float(l.get("unit_price") or 0), 2)
            clean.append({"line_no": i, "product_code": (l.get("product_code") or None), "description": l["description"].strip(),
                          "quantity": q, "uom": "CS", "unit_price": up, "amount": round(q * up, 2)})
        if not clean:
            raise ValueError("at least one line with a description is required")
        sub = round(sum(l["amount"] for l in clean), 2)
        today = now_iso()[:10]
        printed = {"vendor_name": sup["name"], "vendor_id": sup["_id"], "vendor_address": "Manual entry",
                   "invoice_number": invoice_number or f"{sup['code']}-MAN-{seq:05d}", "invoice_date": today,
                   "due_date": today, "po_number": f"PO-MAN-{seq:05d}", "customer_name": mem["name"],
                   "customer_id": mem["_id"], "ship_to": mem["city"], "currency": "USD", "lines": clean,
                   "subtotal": sub, "tax": 0.0, "total": sub}
        doc = {"_id": f"DOC-{seq:06d}", "seq": seq, "file_name": f"{printed['invoice_number']}.pdf",
               "content_type": "application/pdf", "scanned": False, "channel": "manual entry (demo)",
               "received_at": now_iso(), "status": "pending", "printed": printed, "manual": True}
        self.repo.insert_one("inbox", doc)
        return doc["_id"]

    # ------------------------------------------------------------------ integration
    def integrate_doc(self, doc_id: str) -> dict:
        doc = self.repo.find_one("inbox", {"_id": doc_id})
        if not doc or doc["status"] != "pending":
            raise ValueError(f"{doc_id} is not pending")
        invoice, run = self.agent.run(doc)
        self.repo.replace_one("invoices", {"_id": invoice["_id"]}, invoice, upsert=True)
        self.repo.replace_one("agent_runs", {"_id": run["_id"]}, run, upsert=True)
        self.repo.update_one("inbox", {"_id": doc_id}, {"$set": {"status": "integrated", "invoice_id": invoice["_id"],
                                                               "integrated_at": invoice["integrated_at"]}})
        return invoice

    def integrate_next(self, batch_size: int | None = None) -> dict | None:
        size = batch_size or self.settings.batch_size
        with self._lock:
            pending = self.repo.find("inbox", {"status": "pending"}, sort=[("seq", 1)], limit=size)
            if not pending:
                return None
            t0 = time.perf_counter()
            bno = self._next("batch")
            invoices = [self.integrate_doc(d["_id"]) for d in pending]
            batch = {"_id": f"B-{bno:04d}", "number": bno, "created_at": now_iso(),
                     "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                     "invoice_ids": [i["_id"] for i in invoices],
                     "summary": _batch_summary(invoices)}
            self.repo.insert_one("batches", batch)
            for inv in invoices:
                self.repo.update_one("invoices", {"_id": inv["_id"]}, {"$set": {"batch_id": batch["_id"]}})
            return batch

    # ------------------------------------------------------------------ reads
    def inbox(self, status: str = "pending", limit: int = 200) -> list[dict]:
        return self.repo.find("inbox", {"status": status}, sort=[("seq", 1)], limit=limit)

    def invoices(self, status: str | None = None, limit: int = 500) -> list[dict]:
        flt = {"status": status} if status else None
        return self.repo.find("invoices", flt, sort=[("integrated_at", -1), ("_id", -1)], limit=limit)

    def invoice(self, invoice_id: str) -> dict | None:
        return self.repo.find_one("invoices", {"_id": invoice_id})

    def agent_run(self, run_id: str) -> dict | None:
        return self.repo.find_one("agent_runs", {"_id": run_id})

    def extraction(self, doc_id: str) -> dict | None:
        return self.repo.find_one("extractions", {"_id": doc_id})

    def inbox_doc(self, doc_id: str) -> dict | None:
        return self.repo.find_one("inbox", {"_id": doc_id})

    def truth(self, doc_id: str) -> dict | None:
        return self.repo.find_one("ground_truth", {"_id": doc_id})

    def batches(self, limit: int = 50) -> list[dict]:
        return self.repo.find("batches", sort=[("number", -1)], limit=limit)

    def batch(self, batch_id: str) -> dict | None:
        return self.repo.find_one("batches", {"_id": batch_id})

    def suppliers(self) -> list[dict]:
        return self.repo.find("suppliers", sort=[("name", 1)])

    def members(self) -> list[dict]:
        return self.repo.find("members", sort=[("name", 1)])

    def review_queue(self) -> list[dict]:
        out = []
        for inv in self.repo.find("invoices", {"status": "needs_review"}, sort=[("integrated_at", 1)]):
            for l in inv["lines"]:
                if l["review"]["status"] == "pending":
                    out.append({"invoice": inv, "line": l})
        return out

    # ------------------------------------------------------------------ review
    def review_line(self, invoice_id: str, line_no: int, action: str, product_id: str | None = None,
                    user: str = "ap.reviewer@entegra.demo", learn: bool = True,
                    new_product: dict | None = None) -> dict:
        with self._lock:
            inv = self.invoice(invoice_id)
            if not inv:
                raise ValueError("invoice not found")
            line = next(l for l in inv["lines"] if l["line_no"] == line_no)
            before = copy.deepcopy(line["match"])
            if action == "create_product":
                if line["review"]["status"] not in ("pending", "not_in_catalogue"):
                    raise ValueError("only unresolved or not-in-catalogue lines can register a product")
                fields = new_product or {}
                name = (fields.get("name") or "").strip()
                category = (fields.get("category") or "").strip()
                if not name or not category:
                    raise ValueError("product name and category are required")
                try:
                    price = float(fields.get("list_price", ""))
                except (TypeError, ValueError):
                    raise ValueError("list price must be a finite, non-negative number") from None
                if not math.isfinite(price) or price < 0:
                    raise ValueError("list price must be a finite, non-negative number")
                from .text import parse_pack

                pack_label = (fields.get("pack_label") or "").strip()
                pack = parse_pack(normalize(pack_label))
                product_id = f"ENT-{uuid.uuid4().hex[:12].upper()}"
                description = (fields.get("description") or "").strip() or name
                p = {
                    "_id": product_id, "item_number": product_id, "name": name,
                    "description": description, "brand": (fields.get("brand") or "").strip(),
                    "category": category, "pack_label": pack.label() if pack else pack_label,
                    "pack": pack.as_dict() if pack else {}, "uom": line.get("uom") or "CS",
                    "gtin": "", "list_price": round(price, 2), "currency": inv.get("currency") or "USD",
                    "keywords": [], "aliases": [], "supplier_items": [], "status": "active",
                    "description_quality": "good", "version": 1, "updated_at": now_iso(), "updated_by": user,
                    "source_invoice_id": invoice_id, "source_line_no": line_no,
                    "_i18n": {"abbr": name, "fr": name, "es": name},
                }
                self.prepare_product(p)
                self.repo.insert_one("products", p)
            if action == "confirm":
                product_id = line["match"]["product_id"] or (line["match"]["candidates"][0]["product_id"]
                                                              if line["match"]["candidates"] else None)
                if not product_id:
                    raise ValueError("nothing to confirm")
            if action in ("confirm", "choose", "create_product"):
                p = self.repo.find_one("products", {"_id": product_id})
                if not p:
                    raise ValueError("unknown product")
                line["match"].update({"status": "matched", "product_id": p["_id"], "product_name": p["name"],
                                      "brand": p["brand"], "pack_label": p["pack_label"]})
                line["review"] = {"status": "confirmed" if action == "confirm" else "corrected", "by": user, "at": now_iso(),
                                  "product_id": p["_id"]}
                from .checks import check_line
                from .rerank import LineContext

                ctx = LineContext.build(line.get("description") or "", inv["supplier_id"], line.get("product_code"),
                                        line.get("unit_price"), line.get("quantity"))
                line["checks"] = check_line(ctx, line, p, self.settings, line.get("confidence"))
                if learn and inv["supplier_id"]:
                    key = alias_key(inv["supplier_id"], normalize(line.get("description") or ""))
                    existing = self.repo.find_one("supplier_aliases", {"_id": key})
                    self.repo.replace_one("supplier_aliases", {"_id": key}, {
                        "_id": key, "key": key, "supplier_id": inv["supplier_id"], "wording": line.get("description"),
                        "product_id": p["_id"], "count": (existing or {}).get("count", 0) + 1, "by": user,
                        "updated_at": now_iso()}, upsert=True)
            elif action == "no_match":
                line["match"].update({"status": "no_match", "product_id": None, "product_name": None})
                line["review"] = {"status": "not_in_catalogue", "by": user, "at": now_iso()}
                line["checks"] = [c for c in line.get("checks", []) if c["code"] in ("AMOUNT_MISMATCH", "LOW_EXTRACTION_CONFIDENCE")]
            elif action == "reopen":
                line["review"] = {"status": "pending"}
            else:
                raise ValueError(f"unknown action {action}")
            self.agent.refresh_status(inv)
            inv["summary"] = self.agent.summarize(inv)
            self.repo.replace_one("invoices", {"_id": inv["_id"]}, inv)
            self.repo.insert_one("review_decisions", {
                "_id": f"RD-{uuid.uuid4().hex[:10]}", "invoice_id": invoice_id, "line_no": line_no, "action": action,
                "product_id": product_id, "by": user, "at": now_iso(), "before": before.get("product_id"),
                "before_confidence": before.get("confidence"),
                "learned_alias": learn and bool(inv["supplier_id"]) and action in ("confirm", "choose", "create_product")})
            return inv

    # ------------------------------------------------------------------ catalogue
    def products(self, q: str = "", category: str = "", quality: str = "", supplier: str = "", page: int = 1,
                 per_page: int = 50) -> tuple[list[dict], int]:
        flt: dict = {}
        if category:
            flt["category"] = category
        if quality:
            flt["description_quality"] = quality
        if supplier:
            flt["supplier_items.supplier_id"] = supplier
        if q:
            flt["$or"] = [{"name": {"$regex": q}}, {"brand": {"$regex": q}}, {"_id": {"$regex": q}},
                          {"description": {"$regex": q}}, {"gtin": {"$regex": q}}]
        total = self.repo.count("products", flt)
        rows = self.repo.find("products", flt, sort=[("_id", 1)], skip=(page - 1) * per_page, limit=per_page,
                              projection={"embedding": 0})
        return rows, total

    def product(self, pid: str) -> dict | None:
        return self.repo.find_one("products", {"_id": pid})

    def categories(self) -> list[str]:
        return sorted({p["category"] for p in self.repo.find("products", projection={"embedding": 0})})

    def product_history(self, pid: str) -> list[dict]:
        return self.repo.find("product_history", {"product_id": pid}, sort=[("at", -1)])

    def product_usage(self, pid: str) -> list[dict]:
        out = []
        for inv in self.repo.find("invoices", {"lines.match.product_id": pid}, sort=[("integrated_at", -1)], limit=30):
            for l in inv["lines"]:
                if l["match"].get("product_id") == pid:
                    out.append({"invoice_id": inv["_id"], "supplier": inv["supplier_name"], "line_no": l["line_no"],
                                "description": l["description"], "status": l["match"]["status"],
                                "confidence": l["match"].get("confidence"), "review": l["review"]["status"]})
        return out

    def update_product(self, pid: str, changes: dict, user: str = "catalog.manager@entegra.demo") -> dict:
        with self._lock:
            p = self.product(pid)
            if not p:
                raise ValueError("product not found")
            before = {k: copy.deepcopy(p.get(k)) for k in EDITABLE_FIELDS}
            for k, v in changes.items():
                if k not in EDITABLE_FIELDS:
                    continue
                if k in ("keywords", "aliases") and isinstance(v, str):
                    v = [x.strip() for x in v.replace("\n", ",").split(",") if x.strip()]
                if k == "list_price":
                    v = round(float(v), 2)
                p[k] = v
            changed = {k: {"before": before[k], "after": p.get(k)} for k in EDITABLE_FIELDS if before[k] != p.get(k)}
            if not changed:
                return {"product": p, "changed": {}}
            if p.get("description_quality") == "poor" and "description" in changed and len(p.get("description", "")) > 40:
                p["description_quality"] = "good"
            p["version"] = p.get("version", 1) + 1
            p["updated_at"] = now_iso()
            p["updated_by"] = user
            t0 = time.perf_counter()
            self.prepare_product(p)  # re-embed + refresh search_text: both indexes pick it up on write
            self.repo.replace_one("products", {"_id": pid}, p)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            self.repo.insert_one("product_history", {"_id": f"PH-{uuid.uuid4().hex[:10]}", "product_id": pid,
                                                     "version": p["version"], "at": p["updated_at"], "by": user,
                                                     "changes": changed, "reindex_ms": ms})
            return {"product": p, "changed": changed, "reindex_ms": ms}

    def suggest_enrichment(self, pid: str) -> dict | None:
        """Proposed name/description for a poor catalogue record (supplier spec sheet in the demo)."""
        p = self.product(pid)
        if not p:
            return None
        if p.get("suggested_description"):
            return {"name": p.get("suggested_name", p["name"]), "description": p["suggested_description"],
                    "source": "supplier specification sheet (demo data)"}
        usage = [u["description"] for u in self.product_usage(pid) if u["review"] in ("confirmed", "corrected")]
        if usage:
            return {"name": p["name"], "description": p["description"] + " Also invoiced as: " + "; ".join(sorted(set(usage))[:5]),
                    "source": "confirmed invoice wordings"}
        return None

    def open_lines_impacted(self, pid: str, limit: int = 50) -> list[dict]:
        """Open review / no-match lines where this product now ranks first after a catalogue change."""
        out = []
        for item in self.review_queue():
            inv, l = item["invoice"], item["line"]
            res = self.searcher.search(l.get("description") or "", top=5)
            if any(r["_id"] == pid for r in res["fused"][:3]):
                out.append({"invoice_id": inv["_id"], "line_no": l["line_no"], "description": l["description"],
                            "status": l["match"]["status"]})
            if len(out) >= limit:
                break
        return out

    def rerun_open_lines(self, only_product: str | None = None) -> dict:
        """Ask the agent to re-match every open line (for example after a catalogue fix)."""
        from .agent import Trace
        from .checks import check_line
        from .rerank import LineContext

        changed, total = 0, 0
        with self._lock:
            for inv in self.repo.find("invoices", {"status": "needs_review"}):
                touched = False
                for l in inv["lines"]:
                    if l["review"]["status"] != "pending":
                        continue
                    total += 1
                    tr = Trace()
                    new = self.agent.match_line(l, inv["supplier_id"], tr)
                    if new["status"] != l["match"]["status"] or new["product_id"] != l["match"]["product_id"]:
                        changed += 1
                    l["match"] = new
                    p = self.repo.find_one("products", {"_id": new["product_id"]}) if new["product_id"] else None
                    ctx = LineContext.build(l.get("description") or "", inv["supplier_id"], l.get("product_code"),
                                            l.get("unit_price"), l.get("quantity"))
                    l["checks"] = check_line(ctx, l, p, self.settings, l.get("confidence"))
                    l["review"] = {"status": "pending" if new["status"] in ("review", "no_match") else "not_required",
                                   "rerun_at": now_iso()}
                    touched = True
                if touched:
                    self.agent.refresh_status(inv)
                    inv["summary"] = self.agent.summarize(inv)
                    self.repo.replace_one("invoices", {"_id": inv["_id"]}, inv)
        return {"lines_rechecked": total, "lines_changed": changed}

    # ------------------------------------------------------------------ search playground
    def playground(self, query: str, supplier_id: str | None = None, top: int = 10, raw_mode: bool = False) -> dict:
        from .rerank import BusinessReranker, LineContext

        ex = self.searcher.explain(query, top=max(top, self.settings.rerank_depth), raw_mode=raw_mode)
        ids = list({*(pid for pid, _ in ex["fulltext"]), *(pid for pid, _ in ex["vector_hits"]), *(r["_id"] for r in ex["fused"])})
        prods = {p["_id"]: p for p in self.repo.find("products", {"_id": {"$in": ids}})}
        ctx = LineContext.build(query, supplier_id)
        ranked = BusinessReranker(self.settings).rerank(ctx, [(prods[r["_id"]], r) for r in ex["fused"] if r["_id"] in prods],
                                                        ex["vector"])
        ex["reranked"] = ranked[:top]
        ex["fulltext"] = ex["fulltext"][:top]
        ex["vector_hits"] = ex["vector_hits"][:top]
        ex["fused"] = ex["fused"][:top]
        ex["products"] = {k: {kk: v.get(kk) for kk in ("name", "brand", "pack_label", "category", "description_quality")}
                          for k, v in prods.items()}
        ex["context"] = {"normalized": ctx.normalized, "pack": ctx.pack.label() if ctx.pack else None, "brands": ctx.brands,
                         "gtin": ctx.gtin, "supplier_sku": ctx.supplier_sku}
        ex.pop("vector", None)
        return ex

    # ------------------------------------------------------------------ KPIs
    def kpis(self) -> dict:
        invs = self.repo.find("invoices")
        lines = [l for i in invs if i["status"] != "duplicate" for l in i["lines"]]
        n = len(lines) or 1
        by = {k: sum(l["match"]["status"] == k for l in lines) for k in ("matched", "review", "no_match")}
        auto = sum(1 for l in lines if l["match"]["status"] == "matched" and l["review"]["status"] == "not_required")
        exc_codes: dict[str, int] = {}
        for i in invs:
            for c in [c for l in i["lines"] for c in l.get("checks", [])] + i.get("checks", []):
                exc_codes[c["code"]] = exc_codes.get(c["code"], 0) + 1
        status: dict[str, int] = {}
        for i in invs:
            status[i["status"]] = status.get(i["status"], 0) + 1
        acc = self.accuracy(invs)
        return {
            "invoices": len(invs), "pending": self.repo.count("inbox", {"status": "pending"}),
            "lines": len(lines), "auto": auto, "auto_rate": round(auto / n * 100, 1),
            "matched": by["matched"], "review": by["review"], "no_match": by["no_match"],
            "touchless": sum(1 for i in invs if i.get("touchless")), "status": status,
            "value": round(sum((i.get("total") or 0) for i in invs if i["status"] != "duplicate"), 2),
            "overcharge": round(sum(i.get("overcharge", 0) for i in invs), 2),
            "duplicates": status.get("duplicate", 0),
            "duplicate_value": round(sum((i.get("total") or 0) for i in invs if i["status"] == "duplicate"), 2),
            "exceptions": exc_codes, "accuracy": acc, "batches": self.repo.count("batches"),
            "aliases": self.repo.count("supplier_aliases"), "products": self.repo.count("products"),
            "poor_products": self.repo.count("products", {"description_quality": "poor"}),
        }

    def accuracy(self, invs: list[dict] | None = None) -> dict:
        """Score the agent against the synthetic answer key (demo only)."""
        invs = invs if invs is not None else self.repo.find("invoices")
        tot = correct = auto = auto_wrong = top1 = top1_n = 0
        for inv in invs:
            if inv["status"] == "duplicate":
                continue
            gt = self.truth(inv["doc_id"])
            if not gt or not gt.get("lines"):
                continue
            exp = {t["line_no"]: t["expected_product_id"] for t in gt["lines"]}
            for l in inv["lines"]:
                if l["line_no"] not in exp:
                    continue
                e = exp[l["line_no"]]
                m = l["match"]
                agent_pid = m.get("product_id") if m["status"] in ("matched", "review") else None
                if l["review"]["status"] in ("confirmed", "corrected", "not_in_catalogue"):
                    continue  # humans already decided
                tot += 1
                ok = (agent_pid == e)
                correct += ok
                if e is not None and m.get("candidates"):
                    top1_n += 1
                    top1 += m["candidates"][0]["product_id"] == e
                if m["status"] == "matched":
                    auto += 1
                    auto_wrong += (agent_pid != e)
        return {"lines": tot, "correct": correct, "accuracy": round(correct / tot * 100, 1) if tot else None,
                "auto": auto, "auto_wrong": auto_wrong,
                "auto_precision": round((auto - auto_wrong) / auto * 100, 1) if auto else None,
                "top1_recall": round(top1 / top1_n * 100, 1) if top1_n else None}


def _batch_summary(invoices: list[dict]) -> dict:
    lines = [l for i in invoices if i["status"] != "duplicate" for l in i["lines"]]
    return {"invoices": len(invoices), "lines": len(lines),
            "matched": sum(l["match"]["status"] == "matched" for l in lines),
            "review": sum(l["match"]["status"] == "review" for l in lines),
            "no_match": sum(l["match"]["status"] == "no_match" for l in lines),
            "touchless": sum(1 for i in invoices if i.get("touchless")),
            "duplicates": sum(1 for i in invoices if i["status"] == "duplicate"),
            "overcharge": round(sum(i.get("overcharge", 0) for i in invoices), 2),
            "status": {s: sum(1 for i in invoices if i["status"] == s) for s in ("reconciled", "exceptions", "needs_review", "duplicate")}}
