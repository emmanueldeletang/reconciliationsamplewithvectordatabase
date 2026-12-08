"""Business checks on an invoice line once a product is proposed, and on the invoice."""

from __future__ import annotations

from .rerank import LineContext, product_pack, reference_price
from .text import packs_equivalent

SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1, "info": 0}


def check_line(line: LineContext, line_data: dict, product: dict | None, settings, conf: dict) -> list[dict]:
    out: list[dict] = []
    qty = line_data.get("quantity")
    price = line_data.get("unit_price")
    amount = line_data.get("amount")
    if qty is not None and price is not None and amount is not None:
        expected = round(qty * price, 2)
        if abs(expected - amount) > 0.02:
            out.append({"code": "AMOUNT_MISMATCH", "severity": "high",
                        "message": f"{qty:g} x {price:,.2f} = {expected:,.2f} but the line amount is {amount:,.2f}",
                        "impact": round(amount - expected, 2)})
    low = [k for k, v in (conf or {}).items() if v is not None and v < settings.ocr_min_confidence]
    if low:
        money = any(k in ("unit_price", "amount", "quantity") for k in low)
        out.append({"code": "LOW_EXTRACTION_CONFIDENCE", "severity": "medium" if money else "low",
                    "message": "Document Intelligence confidence below "
                               f"{settings.ocr_min_confidence:.2f} on: {', '.join(sorted(low))}", "impact": 0.0})
    if product is None:
        return out
    ref, src = reference_price(product, line.supplier_id)
    if src == "list":
        out.append({"code": "NOT_ON_CONTRACT", "severity": "medium",
                    "message": f"{line.supplier_id} has no Entegra contract price for {product['_id']}; "
                               f"compared with list price {ref:,.2f}", "impact": 0.0})
    if price and ref:
        var = (price - ref) / ref * 100
        if var > settings.price_tolerance_pct:
            impact = round((price - ref) * (qty or 1), 2)
            out.append({"code": "PRICE_ABOVE_CONTRACT" if src == "contract" else "PRICE_ABOVE_LIST",
                        "severity": "high" if var > 10 else "medium",
                        "message": f"Invoiced {price:,.2f} vs {src} {ref:,.2f} (+{var:.1f} %), overcharge {impact:,.2f}",
                        "impact": impact})
        elif var < -25:
            out.append({"code": "PRICE_FAR_BELOW", "severity": "low",
                        "message": f"Invoiced {price:,.2f} vs {src} {ref:,.2f} ({var:.1f} %) - check unit of measure",
                        "impact": 0.0})
    eq = packs_equivalent(line.pack, product_pack(product))
    if eq is False:
        out.append({"code": "PACK_MISMATCH", "severity": "high",
                    "message": f"Invoice pack {line.pack.label()} differs from catalogue {product.get('pack_label')}",
                    "impact": 0.0})
    return out


def check_invoice(inv: dict, duplicate_of: str | None) -> list[dict]:
    out = []
    if duplicate_of:
        out.append({"code": "DUPLICATE_INVOICE", "severity": "high",
                    "message": f"Same supplier and invoice number already integrated ({duplicate_of})", "impact": inv.get("total") or 0})
    lines_total = round(sum((l.get("amount") or 0) for l in inv["lines"]), 2)
    if inv.get("subtotal") is not None and abs(lines_total - inv["subtotal"]) > 0.05:
        out.append({"code": "SUBTOTAL_MISMATCH", "severity": "medium",
                    "message": f"Sum of lines {lines_total:,.2f} vs subtotal {inv['subtotal']:,.2f}",
                    "impact": round(inv["subtotal"] - lines_total, 2)})
    if inv.get("subtotal") is not None and inv.get("total") is not None:
        if abs((inv["subtotal"] + (inv.get("tax") or 0)) - inv["total"]) > 0.05:
            out.append({"code": "TOTAL_MISMATCH", "severity": "medium",
                        "message": "Subtotal + tax does not equal the invoice total", "impact": 0.0})
    if not inv.get("po_number"):
        out.append({"code": "MISSING_PO", "severity": "low", "message": "No purchase order number on the invoice", "impact": 0.0})
    for f in ("invoice_number", "invoice_date", "vendor_name"):
        if not inv.get(f):
            out.append({"code": "MISSING_FIELD", "severity": "medium", "message": f"{f} not found on the document", "impact": 0.0})
    return out
