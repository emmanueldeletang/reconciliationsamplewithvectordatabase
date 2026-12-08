"""Command-line walkthrough of the whole demo (no browser needed).

    python demo_script.py                 # offline: in-memory DocumentDB emulation
    DATA_BACKEND=documentdb DOCUMENTDB_URI=... python demo_script.py   # against a real cluster

Steps: seed 500 products -> receive supplier invoices -> integrate them 5 by 5 -> show a few
lines in detail -> fix a legacy catalogue record -> re-run open lines -> learn from a reviewer
-> print KPIs and accuracy against the synthetic answer key.
"""

from __future__ import annotations

import argparse
import sys

from recon.config import Settings
from recon.service import ReconService


def hr(title: str) -> None:
    print("\n" + "=" * 100 + f"\n{title}\n" + "=" * 100)


def show_invoice(svc: ReconService, inv: dict, max_lines: int = 12) -> None:
    print(f"\n{inv['invoice_number']}  [{inv['status']}]  {inv['supplier_name']} -> {inv['member_name']}  "
          f"${inv['total']:,.2f}  ({'scan' if inv['scanned'] else 'pdf'}, agent {inv['agent_ms']:.0f} ms)")
    for l in inv["lines"][:max_lines]:
        m = l["match"]
        prod = f"{m['product_id']} {m.get('product_name') or ''} | {m.get('brand') or ''} | {m.get('pack_label') or ''}" if m.get("product_id") else "-"
        checks = ",".join(c["code"] for c in l["checks"] if c["severity"] in ("high", "medium"))
        print(f"  L{l['line_no']:<2} {m['status']:<9} {m.get('confidence', 0):.2f}  {l['description'][:46]:<46} -> {prod[:60]:<60} {checks}")
    print(f"  Agent: {inv['summary']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--invoices", type=int, default=30, help="supplier invoices to generate")
    ap.add_argument("--batch", type=int, default=5, help="invoices integrated per batch")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()

    s = Settings()
    s.initial_invoices = a.invoices
    svc = ReconService(s)

    hr("1. Seed the catalogue and the inbox")
    r = svc.reset_demo()
    print(f"{r['products']} products, {r['suppliers']} distributors, {r['members']} member sites, "
          f"{r['invoices']} invoices in the inbox ({r['seconds']} s)")
    print("Backend:", svc.repo.describe())
    for i in r["indexes"]:
        print("  index:", i)

    hr(f"2. Integrate the inbox {a.batch} by {a.batch}")
    first = None
    while True:
        b = svc.integrate_next(a.batch)
        if not b:
            break
        first = first or b
        sm = b["summary"]
        print(f"{b['_id']}: {sm['invoices']} invoices, {sm['lines']} lines -> {sm['matched']} auto, {sm['review']} review, "
              f"{sm['no_match']} no match, {sm['touchless']} touchless, {sm['duplicates']} duplicate(s), "
              f"overcharge ${sm['overcharge']:,.2f}  [{b['duration_ms']:.0f} ms]")

    if not a.quiet and first:
        hr("3. Look inside the first batch")
        for inv_id in first["invoice_ids"]:
            show_invoice(svc, svc.invoice(inv_id))

    hr("4. Catalogue quality: fix a legacy record and let the agent re-run")
    gap = next((it for it in svc.review_queue() if it["line"]["match"].get("catalogue_hints")), None)
    if gap:
        pid = gap["line"]["match"]["catalogue_hints"][0]["product_id"]
        print(f"Open line {gap['invoice']['_id']} L{gap['line']['line_no']}: '{gap['line']['description']}' -> "
              f"{gap['line']['match']['status']} (hint: {pid} has a legacy description)")
        sug = svc.suggest_enrichment(pid)
        upd = svc.update_product(pid, {"name": sug["name"], "description": sug["description"]})
        print(f"Updated {pid}: {list(upd['changed'])} (re-indexed in {upd['reindex_ms']} ms)")
        rr = svc.rerun_open_lines()
        line = next(l for l in svc.invoice(gap["invoice"]["_id"])["lines"] if l["line_no"] == gap["line"]["line_no"])
        print(f"Re-run: {rr}. That line is now {line['match']['status']} -> {line['match']['product_id']} "
              f"({line['match']['confidence']:.2f})")
    else:
        print("No catalogue gap in this run (generate more invoices to see one).")

    hr("5. A reviewer confirms a line: the wording is learned")
    q = svc.review_queue()
    if q:
        it = q[0]
        svc.review_line(it["invoice"]["_id"], it["line"]["line_no"], "confirm")
        print(f"Confirmed '{it['line']['description']}' -> {it['line']['match']['product_id']} for {it['invoice']['supplier_id']}")
        doc = svc.add_manual_invoice(it["invoice"]["supplier_id"], "MBR-1001",
                                     [{"description": it["line"]["description"], "quantity": 2, "unit_price": it["line"]["unit_price"]}])
        inv = svc.integrate_doc(doc)
        l = inv["lines"][0]
        print(f"Same wording on a new invoice -> {l['match']['status']} via {l['match']['method']} ({l['match']['confidence']:.2f})")

    hr("6. Results")
    k = svc.kpis()
    print(f"Invoices {k['invoices']} | lines {k['lines']} | auto-matched {k['auto']} ({k['auto_rate']}%) | review {k['review']} | "
          f"no match {k['no_match']} | touchless invoices {k['touchless']}")
    print(f"Overcharge vs contract ${k['overcharge']:,.2f} | duplicates stopped {k['duplicates']} (${k['duplicate_value']:,.2f})")
    acc = k["accuracy"]
    print(f"Answer key (synthetic): accuracy {acc['accuracy']}% | automatic matches {acc['auto']} with {acc['auto_wrong']} wrong "
          f"(precision {acc['auto_precision']}%) | top-1 recall {acc['top1_recall']}%")
    print("Exceptions:", k["exceptions"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
