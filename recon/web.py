"""Flask web app: dashboard, batches of 5, invoice detail, review, catalogue editing, search playground."""

from __future__ import annotations

import json
import os

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

from .config import Settings
from .repository.base import COLLECTIONS
from .repository.documentdb import search_index_spec, vector_index_spec
from .service import ReconService

STATUS_LABEL = {"matched": "Matched", "review": "To review", "no_match": "No match", "skipped": "Skipped",
                "reconciled": "Reconciled", "exceptions": "Exceptions", "needs_review": "Needs review",
                "duplicate": "Duplicate", "pending": "Pending", "integrated": "Integrated"}

EXAMPLES = ["EVOO casa verdeli 6x1l", "Lait demi-ecreme UHT Northfield 6x1L", "Chkn brst bnls sknls frz 2x2.5kg",
            "Guantes de nitrilo sin polvo L 10x100ct", "napkins greenleaf 2000ct", "Brewcraft Arabica Cofee Beans 6x1kg",
            "Truffle infused oil 250ml"]


def create_app(service: ReconService | None = None) -> Flask:
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = Flask(__name__, template_folder=os.path.join(base, "templates"), static_folder=os.path.join(base, "static"))
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "demo-only-change-me")
    svc = service or ReconService(Settings())
    svc.bootstrap()
    app.config["SERVICE"] = svc

    @app.template_filter("money")
    def money(v):
        return "-" if v is None else f"${v:,.2f}"

    @app.template_filter("pct")
    def pct(v):
        return "-" if v is None else f"{v:.0f}%"

    @app.template_filter("conf")
    def conf(v):
        return "-" if v is None else f"{v:.2f}"

    @app.template_filter("label")
    def label(v):
        return STATUS_LABEL.get(v, (v or "").replace("_", " "))

    @app.template_filter("tojson_pretty")
    def tojson_pretty(v):
        return json.dumps(v, indent=2, ensure_ascii=False, default=str)

    @app.context_processor
    def inject():
        return {"nav_pending": svc.repo.count("inbox", {"status": "pending"}),
                "nav_review": sum(i.get("counts", {}).get("open", 0) for i in svc.repo.find("invoices", {"status": "needs_review"})),
                "backend": svc.repo.describe(), "settings": svc.settings, "embedder": svc.embedder.name,
                "docintel": svc.docintel.name, "llm": bool(svc.chat)}

    # ------------------------------------------------------------------ dashboard & actions
    @app.get("/")
    def dashboard():
        return render_template("dashboard.html", k=svc.kpis(), batches=svc.batches(6),
                               pending=svc.inbox("pending", 8))

    @app.post("/integrate")
    def integrate():
        size = int(request.form.get("size") or svc.settings.batch_size)
        batch = svc.integrate_next(size)
        if not batch:
            flash("The inbox is empty: generate new invoices first.", "warn")
            return redirect(url_for("dashboard"))
        return redirect(url_for("batch_detail", batch_id=batch["_id"]))

    @app.post("/generate")
    def generate():
        n = max(1, min(100, int(request.form.get("n") or 10)))
        ids = svc.generate_invoices(n)
        flash(f"{len(ids)} new supplier invoices received in the inbox ({ids[0]} to {ids[-1]}).", "ok")
        return redirect(request.form.get("next") or url_for("inbox"))

    @app.post("/reset")
    def reset():
        r = svc.reset_demo()
        flash(f"Demo reset: {r['products']} products, {r['invoices']} invoices waiting in the inbox ({r['seconds']} s).", "ok")
        return redirect(url_for("dashboard"))

    @app.post("/rerun")
    def rerun():
        r = svc.rerun_open_lines()
        flash(f"Agent re-checked {r['lines_rechecked']} open lines: {r['lines_changed']} changed.", "ok")
        return redirect(request.form.get("next") or url_for("review"))

    # ------------------------------------------------------------------ inbox & manual invoice
    @app.get("/inbox")
    def inbox():
        return render_template("inbox.html", docs=svc.inbox("pending", 500),
                               done=svc.repo.find("inbox", {"status": "integrated"}, sort=[("seq", -1)], limit=20))

    @app.get("/inbox/<doc_id>")
    def inbox_doc(doc_id):
        doc = svc.inbox_doc(doc_id) or abort(404)
        return render_template("document.html", doc=doc, extraction=svc.extraction(doc_id))

    @app.route("/invoices/new", methods=["GET", "POST"])
    def new_invoice():
        if request.method == "POST":
            lines = []
            for i in range(1, 9):
                d = request.form.get(f"desc{i}", "").strip()
                if d:
                    lines.append({"description": d, "quantity": request.form.get(f"qty{i}") or 1,
                                  "unit_price": request.form.get(f"price{i}") or 0,
                                  "product_code": request.form.get(f"code{i}", "").strip() or None})
            try:
                doc_id = svc.add_manual_invoice(request.form["supplier_id"], request.form["member_id"], lines,
                                                request.form.get("invoice_number") or None)
            except ValueError as exc:
                flash(str(exc), "warn")
                return redirect(url_for("new_invoice"))
            if request.form.get("now"):
                inv = svc.integrate_doc(doc_id)
                return redirect(url_for("invoice_detail", invoice_id=inv["_id"]))
            flash(f"{doc_id} added to the inbox.", "ok")
            return redirect(url_for("inbox"))
        return render_template("new_invoice.html", suppliers=svc.suppliers(), members=svc.members())

    # ------------------------------------------------------------------ batches & invoices
    @app.get("/batches")
    def batches():
        return render_template("batches.html", batches=svc.batches(200))

    @app.get("/batches/<batch_id>")
    def batch_detail(batch_id):
        b = svc.batch(batch_id) or abort(404)
        invs = [svc.invoice(i) for i in b["invoice_ids"]]
        return render_template("batch.html", b=b, invoices=invs)

    @app.get("/invoices")
    def invoices():
        status = request.args.get("status") or None
        return render_template("invoices.html", invoices=svc.invoices(status), status=status)

    @app.get("/invoices/<invoice_id>")
    def invoice_detail(invoice_id):
        inv = svc.invoice(invoice_id) or abort(404)
        doc = svc.inbox_doc(inv["doc_id"])
        truth = svc.truth(inv["doc_id"]) if request.args.get("truth") else None
        expected = {t["line_no"]: t for t in (truth or {}).get("lines", [])}
        return render_template("invoice.html", inv=inv, doc=doc, run=svc.agent_run(inv.get("agent_run_id", "")),
                               extraction=svc.extraction(inv["doc_id"]), expected=expected, show_truth=bool(truth),
                               open_line=request.args.get("line", type=int))

    @app.post("/invoices/<invoice_id>/lines/<int:line_no>")
    def review_line(invoice_id, line_no):
        action = request.form.get("action", "")
        try:
            svc.review_line(invoice_id, line_no, action, request.form.get("product_id") or None,
                            learn=bool(request.form.get("learn", "1")))
            flash(f"Line {line_no}: {action.replace('_', ' ')} saved" +
                  (" and the wording was learned for this supplier." if action in ("confirm", "choose") else "."), "ok")
        except (ValueError, StopIteration) as exc:
            flash(f"Could not save: {exc}", "warn")
        nxt = request.form.get("next")
        return redirect(nxt or url_for("invoice_detail", invoice_id=invoice_id, line=line_no))

    @app.get("/review")
    def review():
        return render_template("review.html", items=svc.review_queue())

    # ------------------------------------------------------------------ catalogue
    @app.route("/invoices/<invoice_id>/lines/<int:line_no>/product/new", methods=["GET", "POST"])
    def register_product(invoice_id, line_no):
        inv = svc.invoice(invoice_id) or abort(404)
        line = next((l for l in inv["lines"] if l["line_no"] == line_no), None)
        if line is None:
            abort(404)
        values = {
            "name": line.get("description") or "", "description": line.get("description") or "",
            "brand": "", "category": "", "pack_label": line["match"].get("pack_detected") or "",
            "list_price": line.get("unit_price") if line.get("unit_price") is not None else "",
        }
        if request.method == "POST":
            values = {k: request.form.get(k, "") for k in values}
            try:
                svc.review_line(invoice_id, line_no, "create_product", new_product=values)
            except ValueError as exc:
                flash(f"Could not register product: {exc}", "warn")
                return render_template("new_product.html", inv=inv, l=line, values=values,
                                       categories=svc.categories()), 400
            flash(f"Line {line_no}: new product registered and matched; supplier wording learned. "
                  "No supplier contract was created.", "ok")
            return redirect(url_for("invoice_detail", invoice_id=invoice_id, line=line_no))
        return render_template("new_product.html", inv=inv, l=line, values=values, categories=svc.categories())

    @app.get("/catalog")
    def catalog():
        page = max(1, request.args.get("page", 1, type=int))
        q = request.args.get("q", "")
        cat = request.args.get("category", "")
        quality = request.args.get("quality", "")
        sup = request.args.get("supplier", "")
        rows, total = svc.products(q, cat, quality, sup, page)
        return render_template("catalog.html", rows=rows, total=total, page=page, pages=max(1, (total + 49) // 50),
                               q=q, category=cat, quality=quality, supplier=sup, categories=svc.categories(),
                               suppliers=svc.suppliers(), poor=svc.repo.count("products", {"description_quality": "poor"}))

    @app.route("/catalog/<pid>", methods=["GET", "POST"])
    def product(pid):
        if request.method == "POST":
            changes = {k: request.form.get(k) for k in ("name", "description", "keywords", "aliases", "list_price")
                       if request.form.get(k) is not None}
            try:
                r = svc.update_product(pid, changes)
            except ValueError as exc:
                flash(str(exc), "warn")
                return redirect(url_for("product", pid=pid))
            if not r["changed"]:
                flash("No change.", "warn")
                return redirect(url_for("product", pid=pid))
            msg = (f"Saved version {r['product']['version']}: {', '.join(r['changed'])} changed. Search text and "
                   f"embedding refreshed in {r['reindex_ms']} ms; DocumentDB indexes pick up the write automatically.")
            if request.form.get("rerun"):
                rr = svc.rerun_open_lines()
                msg += f" Agent re-checked {rr['lines_rechecked']} open lines: {rr['lines_changed']} changed."
            flash(msg, "ok")
            return redirect(url_for("product", pid=pid))
        p = svc.product(pid) or abort(404)
        impact = svc.open_lines_impacted(pid) if request.args.get("impact") else None
        sups = {s["_id"]: s for s in svc.suppliers()}
        return render_template("product.html", p=p, history=svc.product_history(pid), usage=svc.product_usage(pid),
                               suggestion=svc.suggest_enrichment(pid), impact=impact, sups=sups)

    # ------------------------------------------------------------------ search playground
    @app.get("/search")
    def search():
        q = request.args.get("q", "").strip()
        sup = request.args.get("supplier", "")
        raw = bool(request.args.get("raw"))
        res = svc.playground(q, sup or None, raw_mode=raw) if q else None
        return render_template("search.html", q=q, supplier=sup, res=res, raw=raw, suppliers=svc.suppliers(), examples=EXAMPLES)

    @app.get("/architecture")
    def architecture():
        counts = {c: svc.repo.count(c) for c in COLLECTIONS}
        return render_template("architecture.html", collections=COLLECTIONS, counts=counts,
                               vidx=vector_index_spec(svc.settings.vector_index_kind, svc.settings.dimensions),
                               sidx=search_index_spec())

    # ------------------------------------------------------------------ JSON API
    @app.get("/api/kpis")
    def api_kpis():
        return jsonify(svc.kpis())

    @app.post("/api/integrate-next")
    def api_integrate():
        b = svc.integrate_next(int(request.args.get("size", svc.settings.batch_size)))
        return jsonify(b or {"message": "inbox empty"})

    @app.get("/api/invoices/<invoice_id>")
    def api_invoice(invoice_id):
        return jsonify(svc.invoice(invoice_id) or {})

    @app.get("/api/search")
    def api_search():
        return jsonify(svc.playground(request.args.get("q", ""), request.args.get("supplier") or None))

    @app.get("/healthz")
    def healthz():
        return {"status": "ok", "backend": svc.repo.backend}

    return app
