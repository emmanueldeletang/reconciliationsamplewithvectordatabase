"""Document Intelligence: simulated prebuilt-invoice results + mapping to a canonical invoice.

The simulator returns the same JSON shape as Azure AI Document Intelligence v4.0
(`prebuilt-invoice`, api-version 2024-11-30): `analyzeResult.documents[0].fields` with
VendorName, InvoiceId, InvoiceDate, PurchaseOrder, SubTotal, TotalTax, InvoiceTotal and
an `Items` array (Description, ProductCode, Quantity, Unit, UnitPrice, Amount), each with
a confidence. Scanned documents get lower confidences and realistic OCR noise, so the
agent has to cope with imperfect extraction exactly as in production.

Set DOCINTEL_MODE=azure to call the real service on real files (AzureDocumentIntelligence).
"""

from __future__ import annotations

import hashlib
import random

API_VERSION = "2024-11-30"
MODEL_ID = "prebuilt-invoice"


def _rng(doc_id: str) -> random.Random:
    return random.Random(int(hashlib.blake2b(doc_id.encode(), digest_size=8).hexdigest(), 16))


def _ocr_noise(text: str, rng: random.Random) -> str:
    words = text.split()
    if len(words) < 2:
        return text
    i = rng.randrange(len(words))
    w = words[i]
    ops = []
    if "o" in w.lower():
        ops.append(lambda s: s.replace("o", "0", 1).replace("O", "0", 1))
    if "l" in w:
        ops.append(lambda s: s.replace("l", "1", 1))
    if "m" in w:
        ops.append(lambda s: s.replace("m", "rn", 1))
    if len(w) > 5:
        ops.append(lambda s: s[:2] + s[3:])
    if ops:
        words[i] = rng.choice(ops)(w)
    return " ".join(words)


def _s(value, conf, content=None):
    return {"type": "string", "valueString": value, "content": content if content is not None else value,
            "confidence": round(conf, 3)}


def _cur(amount, conf, code="USD"):
    return {"type": "currency", "valueCurrency": {"amount": amount, "currencyCode": code, "currencySymbol": "$"},
            "content": f"${amount:,.2f}", "confidence": round(conf, 3)}


def _num(v, conf):
    return {"type": "number", "valueNumber": v, "content": f"{v:g}", "confidence": round(conf, 3)}


def _date(v, conf):
    return {"type": "date", "valueDate": v, "content": v, "confidence": round(conf, 3)}


class SimulatedDocumentIntelligence:
    name = "Simulated Document Intelligence (prebuilt-invoice v4.0 shape)"

    def analyze(self, inbox_doc: dict) -> dict:
        p = inbox_doc["printed"]
        rng = _rng(inbox_doc["_id"])
        scanned = inbox_doc.get("scanned", False)
        lo, hi = (0.62, 0.95) if scanned else (0.90, 0.995)

        def c():
            return rng.uniform(lo, hi)

        items = []
        content_lines = [p["vendor_name"], p["vendor_address"], f"INVOICE {p['invoice_number']}",
                         f"Date {p['invoice_date']}", f"Bill to {p['customer_name']}"]
        for ln in p["lines"]:
            desc = ln["description"]
            dconf = c()
            if scanned and rng.random() < 0.35:
                desc = _ocr_noise(desc, rng)
                dconf = min(dconf, rng.uniform(0.55, 0.8))
            price = ln["unit_price"]
            pconf = c()
            if scanned and rng.random() < 0.03:
                price = round(price + rng.choice([0.3, -0.3, 1.0, -1.0, 9.0]), 2)  # misread digit
                pconf = rng.uniform(0.45, 0.7)
            fields = {"Description": _s(desc, dconf), "Quantity": _num(ln["quantity"], c()),
                      "Unit": _s(ln["uom"], c()), "UnitPrice": _cur(price, pconf), "Amount": _cur(ln["amount"], c())}
            if ln.get("product_code"):
                fields["ProductCode"] = _s(ln["product_code"], c())
            items.append({"type": "object", "valueObject": fields,
                          "content": f"{ln.get('product_code') or ''} {desc} {ln['quantity']} {ln['uom']} {price} {ln['amount']}".strip(),
                          "confidence": round(min(f["confidence"] for f in fields.values()), 3)})
            content_lines.append(items[-1]["content"])
        content_lines += [f"Subtotal {p['subtotal']}", f"Tax {p['tax']}", f"Total {p['total']}"]
        fields = {
            "VendorName": _s(p["vendor_name"], c()),
            "VendorAddress": {"type": "address", "content": p["vendor_address"], "confidence": round(c(), 3)},
            "CustomerName": _s(p["customer_name"], c()),
            "CustomerId": _s(p["customer_id"], c()),
            "InvoiceId": _s(p["invoice_number"], c()),
            "InvoiceDate": _date(p["invoice_date"], c()),
            "DueDate": _date(p["due_date"], c()),
            "SubTotal": _cur(p["subtotal"], c()),
            "TotalTax": _cur(p["tax"], c()),
            "InvoiceTotal": _cur(p["total"], c()),
            "Items": {"type": "array", "valueArray": items},
        }
        if p.get("po_number"):
            fields["PurchaseOrder"] = _s(p["po_number"], c())
        return {
            "status": "succeeded",
            "analyzeResult": {
                "apiVersion": API_VERSION, "modelId": MODEL_ID, "stringIndexType": "textElements",
                "content": "\n".join(content_lines),
                "pages": [{"pageNumber": 1, "width": 8.5, "height": 11, "unit": "inch"}],
                "documents": [{"docType": "invoice", "confidence": round(c(), 3), "fields": fields}],
            },
        }


class AzureDocumentIntelligence:  # pragma: no cover - needs a Document Intelligence resource
    name = "Azure AI Document Intelligence (prebuilt-invoice)"

    def __init__(self, endpoint: str):
        from azure.ai.documentintelligence import DocumentIntelligenceClient
        from azure.identity import DefaultAzureCredential

        self.client = DocumentIntelligenceClient(endpoint, DefaultAzureCredential())

    def analyze_bytes(self, data: bytes) -> dict:
        from azure.ai.documentintelligence.models import AnalyzeDocumentRequest

        poller = self.client.begin_analyze_document(MODEL_ID, AnalyzeDocumentRequest(bytes_source=data))
        return {"status": "succeeded", "analyzeResult": poller.result().as_dict()}

    def analyze(self, inbox_doc: dict) -> dict:
        if not inbox_doc.get("file_bytes"):
            # generated demo invoices have no real file: fall back to the simulator
            return SimulatedDocumentIntelligence().analyze(inbox_doc)
        return self.analyze_bytes(inbox_doc["file_bytes"])


# ----------------------------------------------------------------------------------
def _val(field: dict | None):
    if not field:
        return None, None
    t = field.get("type")
    conf = field.get("confidence")
    if t == "currency":
        return (field.get("valueCurrency") or {}).get("amount"), conf
    if t == "number":
        return field.get("valueNumber"), conf
    if t == "date":
        return field.get("valueDate"), conf
    if t == "address":
        return field.get("content"), conf
    return field.get("valueString", field.get("content")), conf


def map_invoice(result: dict) -> dict:
    """analyzeResult -> canonical invoice (values + per-field confidence)."""
    ar = result["analyzeResult"]
    doc = (ar.get("documents") or [{}])[0]
    f = doc.get("fields", {})
    header, conf = {}, {}
    for key, name in [("vendor_name", "VendorName"), ("vendor_address", "VendorAddress"), ("customer_name", "CustomerName"),
                      ("customer_id", "CustomerId"), ("invoice_number", "InvoiceId"), ("invoice_date", "InvoiceDate"),
                      ("due_date", "DueDate"), ("po_number", "PurchaseOrder"), ("subtotal", "SubTotal"),
                      ("tax", "TotalTax"), ("total", "InvoiceTotal")]:
            header[key], conf[key] = _val(f.get(name))
    lines = []
    for i, item in enumerate((f.get("Items") or {}).get("valueArray", []), start=1):
        o = item.get("valueObject", {})
        d, dc = _val(o.get("Description"))
        code, cc = _val(o.get("ProductCode"))
        q, qc = _val(o.get("Quantity"))
        u, uc = _val(o.get("Unit"))
        up, upc = _val(o.get("UnitPrice"))
        a, ac = _val(o.get("Amount"))
        lines.append({"line_no": i, "description": d, "product_code": code, "quantity": q, "uom": u,
                      "unit_price": up, "amount": a,
                      "confidence": {"description": dc, "product_code": cc, "quantity": qc, "unit_price": upc, "amount": ac}})
    return {**header, "header_confidence": conf, "document_confidence": doc.get("confidence"), "lines": lines,
            "model": f"{ar.get('modelId')}@{ar.get('apiVersion')}"}
