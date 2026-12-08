import re

import pytest

flask = pytest.importorskip("flask")


def test_pages_render(svc):
    from recon.web import create_app

    app = create_app(svc)
    c = app.test_client()
    assert c.get("/").status_code == 200
    r = c.post("/integrate", data={"size": 5})
    assert r.status_code == 302
    body = c.get(r.location).get_data(as_text=True)
    inv = re.search(r"/invoices/(INV-\d+)", body).group(1)
    for url in ["/inbox", "/batches", "/invoices", f"/invoices/{inv}?truth=1", "/review", "/catalog",
                "/catalog/ENT-100001", "/search?q=EVOO+casa+verdeli+6x1l", "/search?q=EVOO&raw=1", "/architecture",
                "/invoices/new", "/api/kpis", "/healthz"]:
        assert c.get(url).status_code == 200, url


def test_register_new_product_from_invoice(svc):
    from recon.web import create_app

    doc = svc.add_manual_invoice("SUP-ATL", "MBR-1001", [
        {"description": "Truffle infused oil 250ml", "quantity": 1, "unit_price": 18}])
    inv = svc.integrate_doc(doc)
    c = create_app(svc).test_client()
    url = f"/invoices/{inv['_id']}/lines/1/product/new"
    assert url in c.get("/review").get_data(as_text=True)
    c.post(f"/invoices/{inv['_id']}/lines/1", data={"action": "no_match"})
    assert url in c.get(f"/invoices/{inv['_id']}").get_data(as_text=True)
    form = c.get(url)
    assert form.status_code == 200
    assert 'value="Truffle infused oil 250ml"' in form.get_data(as_text=True)
    fields = {"name": "New truffle oil", "description": "Truffle infused oil 250ml",
              "category": "Oils", "brand": "New brand", "pack_label": "250ml", "list_price": "-1"}
    bad = c.post(url, data=fields)
    assert bad.status_code == 400
    assert "Could not register product" in bad.get_data(as_text=True)
    assert 'value="New truffle oil"' in bad.get_data(as_text=True)
    fields["list_price"] = "18"
    saved = c.post(url, data=fields, follow_redirects=True)
    assert saved.status_code == 200
    assert "new product registered and matched" in saved.get_data(as_text=True)
    assert url not in saved.get_data(as_text=True)
    pid = svc.invoice(inv["_id"])["lines"][0]["match"]["product_id"]
    assert c.get(f"/catalog/{pid}").status_code == 200
    assert "New truffle oil" in c.get("/catalog?q=New+truffle+oil").get_data(as_text=True)
    assert c.get(f"/invoices/{inv['_id']}/lines/999/product/new").status_code == 404
    assert c.get("/invoices/missing/lines/1/product/new").status_code == 404
