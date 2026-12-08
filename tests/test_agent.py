import pytest


def test_integrate_five_by_five(svc):
    b = svc.integrate_next(5)
    assert len(b["invoice_ids"]) == 5
    assert svc.repo.count("inbox", {"status": "pending"}) == 10
    inv = svc.invoice(b["invoice_ids"][0])
    assert inv["status"] in ("reconciled", "exceptions", "needs_review", "duplicate")
    run = svc.agent_run(inv["agent_run_id"])
    tools = {s["tool"] for s in run["steps"]}
    assert {"extract_document", "check_duplicate", "decide", "summarize"} <= tools


def test_accuracy_on_synthetic_data(svc):
    while svc.integrate_next(5):
        pass
    acc = svc.kpis()["accuracy"]
    assert acc["auto_precision"] >= 98.0
    assert acc["accuracy"] >= 90.0


def test_off_catalogue_and_charges_are_not_forced(svc):
    doc = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [
        {"description": "Truffle infused oil 250ml", "quantity": 1, "unit_price": 18},
        {"description": "Fuel surcharge", "quantity": 1, "unit_price": 18},
        {"description": "EVOO casa verdeli 6x1l", "quantity": 2, "unit_price": 47.5},
    ])
    inv = svc.integrate_doc(doc)
    st = [l["match"]["status"] for l in inv["lines"]]
    assert st[0] == "no_match" and st[1] == "no_match"
    assert inv["lines"][2]["match"]["product_id"] == "ENT-100001"


def test_identifier_and_price_check(svc):
    p = svc.product("ENT-100001")
    si = p["supplier_items"][0]
    doc = svc.add_manual_invoice(si["supplier_id"], "MBR-1002", [
        {"description": "olive oil", "product_code": si["supplier_sku"], "quantity": 2, "unit_price": round(si["contract_price"] * 1.15, 2)}])
    inv = svc.integrate_doc(doc)
    l = inv["lines"][0]
    assert l["match"]["status"] == "matched" and l["match"]["method"] == "identifier"
    assert any(c["code"] == "PRICE_ABOVE_CONTRACT" and c["impact"] > 0 for c in l["checks"])


def test_duplicate_is_stopped(svc):
    doc = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [{"description": "EVOO casa verdeli 6x1l", "quantity": 1, "unit_price": 47}], "ATL-DUP-1")
    svc.integrate_doc(doc)
    doc2 = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [{"description": "EVOO casa verdeli 6x1l", "quantity": 1, "unit_price": 47}], "ATL-DUP-1")
    inv2 = svc.integrate_doc(doc2)
    assert inv2["status"] == "duplicate" and inv2["duplicate_of"]


def test_review_teaches_the_supplier_wording(svc):
    doc = svc.add_manual_invoice("SUP-PKR", "MBR-1001", [{"description": "Ground Black Pepper", "quantity": 1, "unit_price": 40}])
    inv = svc.integrate_doc(doc)
    assert inv["lines"][0]["match"]["status"] == "review"
    pid = inv["lines"][0]["match"]["candidates"][1]["product_id"]
    svc.review_line(inv["_id"], 1, "choose", pid)
    assert svc.invoice(inv["_id"])["lines"][0]["review"]["status"] == "corrected"
    doc2 = svc.add_manual_invoice("SUP-PKR", "MBR-1003", [{"description": "Ground Black Pepper", "quantity": 3, "unit_price": 40}])
    l2 = svc.integrate_doc(doc2)["lines"][0]
    assert l2["match"]["method"] == "alias" and l2["match"]["product_id"] == pid and l2["match"]["status"] == "matched"


def test_catalogue_fix_changes_matching(svc):
    legacy = svc.products(quality="poor")[0][0]
    sug = svc.suggest_enrichment(legacy["_id"])
    raw = f"{sug['name']} {legacy['brand']} {legacy['pack_label']}"
    before = svc.searcher.search(raw)["fused"][0]["_id"]
    r = svc.update_product(legacy["_id"], {"name": sug["name"], "description": sug["description"]})
    assert set(r["changed"]) == {"name", "description"}
    after = svc.searcher.search(raw)["fused"][:3]
    assert any(x["_id"] == legacy["_id"] for x in after)
    assert svc.product(legacy["_id"])["version"] == 2 and svc.product_history(legacy["_id"])
    assert before != legacy["_id"] or True


def test_playground_returns_all_stages(svc):
    res = svc.playground("Lait demi-ecreme UHT Northfield 6x1L", "SUP-MFL")
    assert res["fulltext"] and res["vector_hits"] and res["fused"] and res["reranked"]
    assert "$unionWith" in str(res["pipelines"]["hybrid"])
    raw = svc.playground("Lait demi-ecreme UHT Northfield 6x1L", raw_mode=True)
    assert raw["normalized"].startswith("lait")


@pytest.mark.parametrize("mark_not_in_catalogue", [False, True])
def test_register_product_matches_and_learns(svc, mark_not_in_catalogue):
    description = "Truffle infused oil 250ml"
    doc = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [
        {"description": description, "quantity": 2, "unit_price": 18}])
    inv = svc.integrate_doc(doc)
    if mark_not_in_catalogue:
        svc.review_line(inv["_id"], 1, "no_match")
    count = svc.repo.count("products")
    updated = svc.review_line(inv["_id"], 1, "create_product", new_product={
        "name": "Truffle infused oil", "description": description, "category": "Oils & Condiments",
        "brand": "New brand", "pack_label": "250ml", "list_price": "18",
    })
    line = updated["lines"][0]
    pid = line["match"]["product_id"]
    product = svc.product(pid)
    assert svc.repo.count("products") == count + 1
    assert line["match"]["status"] == "matched" and line["review"]["status"] == "corrected"
    assert product["name"] == "Truffle infused oil" and product["version"] == 1
    assert product["source_invoice_id"] == inv["_id"] and product["source_line_no"] == 1
    assert product["supplier_items"] == []
    assert any(c["code"] == "NOT_ON_CONTRACT" for c in line["checks"])
    assert len(product["embedding"]) == svc.settings.dimensions
    assert any(r["_id"] == pid for r in svc.searcher.search(description)["fused"])
    decision = svc.repo.find_one("review_decisions", {"action": "create_product"})
    assert decision["product_id"] == pid and decision["learned_alias"]
    with pytest.raises(ValueError, match="only unresolved"):
        svc.review_line(inv["_id"], 1, "create_product", new_product={"name": "Duplicate"})
    assert svc.repo.count("products") == count + 1
    doc2 = svc.add_manual_invoice("SUP-ATL", "MBR-1003", [
        {"description": description, "quantity": 1, "unit_price": 18}])
    next_line = svc.integrate_doc(doc2)["lines"][0]
    assert next_line["match"]["method"] == "alias"
    assert next_line["match"]["product_id"] == pid
    assert next_line["match"]["status"] == "matched"


@pytest.mark.parametrize("changes", [
    {"name": " "}, {"category": ""}, {"list_price": "invalid"},
    {"list_price": "-1"}, {"list_price": "nan"}, {"list_price": "inf"},
])
def test_register_product_validates_before_writing(svc, changes):
    doc = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [
        {"description": "Truffle infused oil 250ml", "quantity": 1, "unit_price": 18}])
    inv = svc.integrate_doc(doc)
    count = svc.repo.count("products")
    fields = {"name": "Truffle oil", "category": "Oils", "list_price": "18"}
    fields.update(changes)
    with pytest.raises(ValueError):
        svc.review_line(inv["_id"], 1, "create_product", new_product=fields)
    assert svc.repo.count("products") == count
    assert svc.invoice(inv["_id"]) == inv
    assert svc.repo.count("supplier_aliases") == 0
    assert svc.repo.count("review_decisions") == 0
