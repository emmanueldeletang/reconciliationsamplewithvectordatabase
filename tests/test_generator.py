from recon.generator import DataGenerator


def test_catalog_has_500_products_from_many_companies():
    products, suppliers, members = DataGenerator(2026).build_catalog(500)
    assert len(products) == 500
    assert len({p["manufacturer"] for p in products}) >= 25
    assert len(suppliers) == 8 and len(members) == 10
    assert all(p["supplier_items"] for p in products)
    assert all(len(p["gtin"]) == 14 for p in products)
    assert sum(p["description_quality"] == "poor" for p in products) == 20


def test_invoices_are_deterministic_and_labelled():
    g = DataGenerator(2026)
    products, suppliers, members = g.build_catalog(500)
    a = g.generate_invoices(products, suppliers, members, 10, 1)
    b = g.generate_invoices(products, suppliers, members, 10, 1)
    assert [d["printed"] for d, _ in a] == [d["printed"] for d, _ in b]
    for doc, truth in a:
        if truth["duplicate_of"]:
            continue
        assert len(doc["printed"]["lines"]) == len(truth["lines"])
        assert abs(sum(l["amount"] for l in doc["printed"]["lines"]) - doc["printed"]["subtotal"]) < 0.01
