"""Synthetic data generator for the Entegra reconciliation demo.

* build_catalog(): 500 products from ~25 fictitious manufacturers, each sold by one or
  more fictitious distributors under a contract price (supplier SKU + contract price).
* generate_invoices(): supplier invoices for Entegra member sites. Each invoice is a
  "printed" document (what is on the PDF / scan) plus a hidden ground-truth record
  used only to measure accuracy. The agent never reads the ground truth.

Everything is deterministic for a given seed, so a demo can be replayed identically.
"""

from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta, timezone

from .catalog_data import BASE_ITEMS, LEGACY_NAME_CODES, MANUFACTURERS, MARKETING, MEMBERS, OFF_CATALOGUE, SUPPLIERS
from .text import gtin_check_digit, normalize, parse_pack

CATEGORY_TEXT = {
    "Grocery & Dry Goods": "Ambient storage, shelf stable",
    "Dairy & Eggs": "Keep refrigerated at 0-4 C",
    "Meat & Poultry": "Keep frozen at -18 C or refrigerated as labelled",
    "Seafood": "Keep frozen at -18 C",
    "Frozen": "Keep frozen at -18 C",
    "Produce": "Fresh produce, store cool and dry",
    "Bakery": "Bakery item, store as labelled",
    "Beverages": "Beverage, ambient storage",
    "Disposables & Packaging": "Foodservice disposable",
    "Cleaning & Hygiene": "Professional cleaning and hygiene product",
}

LINE_SCENARIOS = {  # base weights, adjusted by supplier style
    "clean": 0.22, "supplier_sku": 0.12, "gtin": 0.04, "abbreviated": 0.16, "typo": 0.12,
    "translated": 0.07, "reordered": 0.08, "ambiguous": 0.05, "off_catalogue": 0.05,
}
STYLE_BOOST = {
    "caps_abbrev": {"abbreviated": 0.25, "supplier_sku": 0.08},
    "mixed": {"reordered": 0.08, "typo": 0.05},
    "clean": {"clean": 0.20, "gtin": 0.10},
    "typos": {"typo": 0.25},
    "french": {"translated": 0.45},
    "spanish": {"translated": 0.40},
}


def _h(*parts: object) -> int:
    return int(hashlib.blake2b("|".join(map(str, parts)).encode(), digest_size=8).hexdigest(), 16)


def pack_compact(label: str) -> str:
    return label.upper().replace(" X ", "X").replace(" ", "")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class DataGenerator:
    def __init__(self, seed: int = 2026):
        self.seed = seed

    # ------------------------------------------------------------------ catalogue
    def build_catalog(self, size: int = 500) -> tuple[list[dict], list[dict], list[dict]]:
        rng = random.Random(self.seed)
        combos = []
        for item in BASE_ITEMS:
            name, category, packs, ref_price, abbr, fr, es = item
            for maker, mcode in MANUFACTURERS[category]:
                for pi, pack in enumerate(packs):
                    combos.append((item, maker, mcode, pi, pack))
        # keep every base item, drop surplus combos deterministically
        rng.shuffle(combos)
        keep, seen_items, surplus = [], set(), []
        for c in combos:
            if c[0][0] not in seen_items:
                keep.append(c)
                seen_items.add(c[0][0])
            else:
                surplus.append(c)
        keep += surplus[: max(0, size - len(keep))]
        keep.sort(key=lambda c: (BASE_ITEMS.index(c[0]), c[1], c[3]))

        suppliers = [dict(s) for s in SUPPLIERS]
        products: list[dict] = []
        legacy_slots = set(rng.sample(range(len(keep)), k=max(1, len(keep) // 25)))  # ~4 % legacy records
        now = _now().isoformat()
        for i, (item, maker, mcode, pi, pack) in enumerate(keep):
            name, category, packs, ref_price, abbr, fr, es = item
            pid = f"ENT-{100001 + i}"
            p0 = parse_pack(normalize(packs[0]))
            p1 = parse_pack(normalize(pack))
            scale = (p1.total / p0.total) if (p0 and p1 and p0.unit == p1.unit and p0.total) else 1.0
            brand_factor = 0.88 + (_h(self.seed, maker, name) % 30) / 100
            list_price = round(ref_price * scale * (0.96 if scale > 1 else 1.0) * brand_factor, 2)
            body = "20" + str(_h(self.seed, pid) % 10**10).zfill(10)
            gtin = "0" + body + gtin_check_digit(body)
            label = p1.label() if p1 else pack
            carriers = [s for s in suppliers if category in s["categories"]]
            rng_p = random.Random(_h(self.seed, pid))
            chosen = rng_p.sample(carriers, k=min(len(carriers), 1 + (rng_p.random() < 0.45)))
            supplier_items = [{
                "supplier_id": s["_id"],
                "supplier_sku": f"{s['code']}-{100000 + _h(s['_id'], pid) % 900000}",
                "contract_price": round(list_price * rng_p.uniform(0.92, 0.99), 2),
                "uom": "CS",
            } for s in chosen]
            description = (
                f"{maker} {name.lower()}. {CATEGORY_TEXT[category]}. "
                f"Sold by the case: {label}. Manufacturer ref {mcode}-{1000 + i}."
            )
            doc = {
                "_id": pid,
                "item_number": pid,
                "name": name,
                "brand": maker,
                "manufacturer": maker,
                "manufacturer_code": mcode,
                "category": category,
                "pack": (p1.as_dict() if p1 else {"label": pack}),
                "pack_label": label,
                "uom": "CS",
                "gtin": gtin,
                "list_price": list_price,
                "currency": "USD",
                "description": description,
                "keywords": [],
                "aliases": [],
                "supplier_items": supplier_items,
                "status": "active",
                "description_quality": "good",
                "version": 1,
                "updated_at": now,
                "updated_by": "seed",
                "_i18n": {"abbr": abbr, "fr": fr, "es": es},
            }
            if i in legacy_slots:
                code = LEGACY_NAME_CODES[i % len(LEGACY_NAME_CODES)]
                doc["suggested_description"] = description
                doc["suggested_name"] = name
                doc["name"] = f"{code} {mcode}{1000 + i} {pack_compact(label)}"
                doc["description"] = "Legacy item migrated from the previous ERP. Description to be completed."
                doc["description_quality"] = "poor"
            products.append(doc)
        members = [dict(m) for m in MEMBERS]
        return products, suppliers, members

    # ------------------------------------------------------------------ invoices
    def _scenario(self, rng: random.Random, style: str) -> str:
        weights = dict(LINE_SCENARIOS)
        for k, v in STYLE_BOOST.get(style, {}).items():
            weights[k] = weights.get(k, 0) + v
        keys = list(weights)
        return rng.choices(keys, weights=[weights[k] for k in keys])[0]

    @staticmethod
    def _typo(word: str, rng: random.Random) -> str:
        if len(word) < 4 or not word.isalpha():
            return word
        i = rng.randrange(1, len(word) - 1)
        op = rng.choice(["drop", "double", "swap", "vowel"])
        if op == "drop":
            return word[:i] + word[i + 1:]
        if op == "double":
            return word[:i] + word[i] + word[i:]
        if op == "swap" and i < len(word) - 1:
            return word[:i] + word[i + 1] + word[i] + word[i + 2:]
        vowels = "aeiou"
        return "".join((rng.choice(vowels) if (c in vowels and j == i) else c) for j, c in enumerate(word)) if word[i] in vowels else word[:i] + word[i + 1:]

    def render_description(self, product: dict, supplier: dict, scenario: str, rng: random.Random) -> tuple[str, str | None]:
        """Return (printed description, printed product code)."""
        name = product.get("suggested_name") or product["name"]
        brand = product["brand"]
        label = product["pack_label"]
        i18n = product["_i18n"]
        sku = next((si["supplier_sku"] for si in product["supplier_items"] if si["supplier_id"] == supplier["_id"]), None)
        code = sku if (sku and rng.random() < supplier["sku_rate"]) else None
        if scenario == "supplier_sku" and sku:
            return f"{i18n['abbr'] if rng.random() < 0.5 else name} {pack_compact(label)}", sku
        if scenario == "gtin":
            return f"{name} {label} GTIN {product['gtin']}", code
        if scenario == "abbreviated":
            return f"{i18n['abbr']} {brand.split()[0].upper()} {pack_compact(label)}", code
        if scenario == "typo":
            words = f"{brand} {name}".split()
            idx = rng.sample(range(len(words)), k=min(2, len(words)))
            for j in idx:
                words[j] = self._typo(words[j], rng)
            return f"{' '.join(words)} {label}", code
        if scenario == "translated":
            lang = supplier["lang"] if supplier["lang"] in ("fr", "es") else rng.choice(["fr", "es"])
            return f"{i18n[lang]} {brand} {pack_compact(label).lower()}", code
        if scenario == "reordered":
            words = name.split()
            mid = max(1, len(words) // 2)
            mk = rng.choice(MARKETING)
            return f"{mk[0].upper() + mk[1:]} {' '.join(words[mid:] + words[:mid])} {label} - {brand}", code
        if scenario == "ambiguous":
            return name, None
        if rng.random() < 0.5:
            return f"{brand} {name} {label}", code
        return f"{name} {label} ({brand})", code

    def generate_invoices(self, products: list[dict], suppliers: list[dict], members: list[dict],
                          count: int, seq_start: int, previous: list[dict] | None = None,
                          now: datetime | None = None) -> list[tuple[dict, dict]]:
        """Return a list of (inbox_document, ground_truth) pairs."""
        now = now or _now()
        out: list[tuple[dict, dict]] = []
        by_supplier: dict[str, list[dict]] = {s["_id"]: [] for s in suppliers}
        off_contract: dict[str, list[dict]] = {s["_id"]: [] for s in suppliers}
        for p in products:
            carried = {si["supplier_id"] for si in p["supplier_items"]}
            for s in suppliers:
                if s["_id"] in carried:
                    by_supplier[s["_id"]].append(p)
                elif p["category"] in s["categories"]:
                    off_contract[s["_id"]].append(p)
        previous = list(previous or [])
        for k in range(count):
            seq = seq_start + k
            rng = random.Random(_h(self.seed, "invoice", seq))
            received = now - timedelta(minutes=(count - k) * 7)
            if previous and rng.random() < 0.04:
                src = rng.choice(previous)
                doc = {**src, "_id": f"DOC-{seq:06d}", "seq": seq, "status": "pending",
                       "received_at": received.isoformat(), "channel": "email (resent)",
                       "file_name": src["file_name"].replace(".", "_resent."),}
                truth = {"_id": doc["_id"], "duplicate_of": src["_id"], "lines": []}
                out.append((doc, truth))
                continue
            supplier = rng.choices(suppliers, weights=[3, 3, 2, 2, 1.5, 1.5, 2, 1.5])[0]
            member = rng.choice(members)
            pool = by_supplier[supplier["_id"]]
            if not pool:
                continue
            scanned = rng.random() < supplier["scan_rate"]
            inv_date = (received - timedelta(days=rng.randint(1, 12))).date()
            inv_no = f"{supplier['code']}-{inv_date.year}-{(_h(supplier['_id'], seq) % 90000) + 10000}"
            lines, truth_lines = [], []
            n_lines = rng.randint(3, 9)
            used = set()
            for ln in range(1, n_lines + 1):
                scenario = self._scenario(rng, supplier["style"])
                issues = []
                if scenario == "off_catalogue":
                    desc, base_price = rng.choice(OFF_CATALOGUE)
                    product, code, unit_price = None, None, base_price
                else:
                    product_pool = pool
                    if rng.random() < 0.04 and off_contract[supplier["_id"]]:
                        product_pool = off_contract[supplier["_id"]]
                        issues.append("off_contract")
                    product = rng.choice(product_pool)
                    tries = 0
                    while product["_id"] in used and tries < 5:
                        product = rng.choice(product_pool)
                        tries += 1
                    used.add(product["_id"])
                    desc, code = self.render_description(product, supplier, scenario, rng)
                    contract = next((si["contract_price"] for si in product["supplier_items"] if si["supplier_id"] == supplier["_id"]), None)
                    unit_price = contract if contract is not None else product["list_price"]
                    if rng.random() < 0.08:
                        unit_price = round(unit_price * rng.uniform(1.06, 1.18), 2)
                        issues.append("price_above_contract")
                qty = rng.choice([1, 1, 2, 2, 3, 4, 5, 6, 8, 10, 12])
                amount = round(qty * unit_price, 2)
                if rng.random() < 0.025:
                    amount = round((qty + 1) * unit_price, 2)
                    issues.append("amount_error")
                lines.append({"line_no": ln, "product_code": code, "description": desc, "quantity": qty,
                              "uom": "CS", "unit_price": round(unit_price, 2), "amount": amount})
                truth_lines.append({"line_no": ln, "expected_product_id": product["_id"] if product else None,
                                    "scenario": scenario, "issues": issues})
            subtotal = round(sum(l["amount"] for l in lines), 2)
            taxable = sum(l["amount"] for l, t in zip(lines, truth_lines)
                          if t["expected_product_id"] and next(p for p in pool + off_contract[supplier["_id"]] if p["_id"] == t["expected_product_id"])["category"] in ("Disposables & Packaging", "Cleaning & Hygiene"))
            tax = round(taxable * 0.06, 2)
            printed = {
                "vendor_name": supplier["name"],
                "vendor_id": supplier["_id"],
                "vendor_address": f"{100 + _h(supplier['_id']) % 800} Commerce Way, Distribution Park",
                "invoice_number": inv_no,
                "invoice_date": inv_date.isoformat(),
                "due_date": (inv_date + timedelta(days=30)).isoformat(),
                "po_number": f"PO-{member['_id'][-4:]}-{_h(seq, 'po') % 90000 + 10000}" if rng.random() > 0.06 else None,
                "customer_name": member["name"],
                "customer_id": member["_id"],
                "ship_to": member["city"],
                "currency": "USD",
                "lines": lines,
                "subtotal": subtotal,
                "tax": tax,
                "total": round(subtotal + tax, 2),
            }
            ext = "png" if scanned else "pdf"
            doc = {
                "_id": f"DOC-{seq:06d}",
                "seq": seq,
                "file_name": f"{inv_no}.{ext}",
                "content_type": "image/png" if scanned else "application/pdf",
                "scanned": scanned,
                "channel": rng.choice(["email", "supplier portal", "email", "scan station"]) if scanned else rng.choice(["email", "supplier portal", "EDI-to-PDF"]),
                "received_at": received.isoformat(),
                "status": "pending",
                "printed": printed,
            }
            out.append((doc, {"_id": doc["_id"], "duplicate_of": None, "lines": truth_lines}))
            previous.append(doc)
        return out
