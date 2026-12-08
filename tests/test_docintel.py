from recon.docintel import SimulatedDocumentIntelligence, map_invoice


def test_simulated_result_has_prebuilt_invoice_shape(svc):
    doc = svc.inbox()[0]
    res = SimulatedDocumentIntelligence().analyze(doc)
    ar = res["analyzeResult"]
    assert ar["modelId"] == "prebuilt-invoice"
    fields = ar["documents"][0]["fields"]
    for f in ("VendorName", "InvoiceId", "InvoiceDate", "InvoiceTotal", "Items"):
        assert f in fields
    inv = map_invoice(res)
    assert inv["invoice_number"] == doc["printed"]["invoice_number"]
    assert len(inv["lines"]) == len(doc["printed"]["lines"])
    assert all(0 < l["confidence"]["description"] <= 1 for l in inv["lines"])
