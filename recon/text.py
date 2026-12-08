"""Text normalisation for invoice lines and catalogue records.

Turns noisy invoice text ("EVOO CASA VERDELI 6X1L", "Lait demi-ecreme UHT 6x1L",
"Chkn brst bnls sknls frz 2x2.5kg") into a canonical English form that both
search engines can use, and extracts pack sizes and identifiers.
The lexicons are demo seeds: in production a catalogue manager maintains them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# --------------------------------------------------------------------------------------
# Lexicons
# --------------------------------------------------------------------------------------
ABBREVIATIONS: dict[str, str] = {
    "chkn": "chicken", "chk": "chicken", "ckn": "chicken", "brst": "breast", "bnls": "boneless",
    "sknls": "skinless", "frz": "frozen", "frzn": "frozen", "fz": "frozen", "iqf": "frozen",
    "evoo": "extra virgin olive oil", "veg": "vegetable", "vegs": "vegetables", "mozz": "mozzarella",
    "shrd": "shredded", "shred": "shredded", "whl": "whole", "org": "organic", "slcd": "sliced",
    "slc": "sliced", "unsltd": "unsalted", "unslt": "unsalted", "bttr": "butter", "btr": "butter",
    "crm": "cream", "hvy": "heavy", "tom": "tomato", "toms": "tomatoes", "dcd": "diced", "pot": "potato",
    "frs": "fries", "fry": "fries", "napk": "napkins", "nap": "napkins", "disp": "disposable",
    "glv": "gloves", "glvs": "gloves", "nitr": "nitrile", "lg": "large", "lrg": "large", "med": "medium",
    "sm": "small", "choc": "chocolate", "crois": "croissant", "crsnt": "croissant", "spkl": "sparkling",
    "sprk": "sparkling", "wtr": "water", "jce": "juice", "jc": "juice", "orng": "orange", "flr": "flour",
    "ap": "all purpose", "sug": "sugar", "gran": "granulated", "bsmt": "basmati", "spag": "spaghetti",
    "parm": "parmesan", "grtd": "grated", "smkd": "smoked", "slmn": "salmon", "flt": "fillet",
    "filt": "fillet", "flts": "fillets", "det": "detergent", "sani": "sanitizer", "sanit": "sanitizer",
    "skmd": "skimmed", "cof": "coffee", "cofe": "coffee", "bns": "beans", "arab": "arabica",
    "decaf": "decaffeinated", "cnd": "canned", "pld": "peeled", "chpd": "chopped", "grnd": "ground",
    "bf": "beef", "prk": "pork", "lq": "liquid", "liq": "liquid", "wht": "white", "brn": "brown",
    "bgt": "baguette", "ctlry": "cutlery", "cmpst": "compostable", "ctnr": "container", "cont": "container",
    "papr": "paper", "twl": "towels", "twls": "towels", "rl": "roll", "dshwsh": "dishwasher",
    "srfc": "surface", "clnr": "cleaner", "deg": "degreaser", "dgrsr": "degreaser", "yog": "yogurt",
    "ygt": "yogurt", "grk": "greek", "pln": "plain", "ched": "cheddar", "brcl": "broccoli", "flrt": "florets",
    "grn": "green", "mxd": "mixed", "bnna": "bananas", "ltr": "l", "pce": "piece", "pnne": "penne",
    "lng": "long", "grn rice": "grain rice", "mayo": "mayonnaise", "ktchp": "ketchup", "mstrd": "mustard",
    "vin": "vinegar", "bals": "balsamic", "stk": "stock", "chix": "chicken", "trky": "turkey",
    "hm": "ham", "bcn": "bacon", "shrmp": "shrimp", "tna": "tuna", "swt": "sweet", "pots": "potatoes",
    "lett": "lettuce", "rom": "romaine", "onn": "onions", "crrt": "carrots", "appl": "apples",
    "lmn": "lemons", "bns2": "buns", "brgr": "burger", "hmbgr": "hamburger", "trtla": "tortilla",
    "wrp": "wraps", "cola": "cola", "sda": "soda", "hnd": "hand", "sp": "soap", "tlt": "toilet",
    "tss": "tissue", "flr2": "floor", "glss": "glass", "alum": "aluminium", "alu": "aluminium",
    "fl": "foil", "clng": "cling", "flm": "film", "trsh": "trash", "bgs": "bags", "lds": "lids",
    "cps": "cups", "hot": "hot", "cld": "cold", "rinse": "rinse", "tbg": "tea bags", "tbgs": "tea bags",
    "eng": "english", "bkfst": "breakfast", "hc": "hot chocolate", "grnt": "green tea",
    "cpsc": "capsicum", "ppr": "pepper", "blk": "black", "pprka": "paprika", "slt": "salt", "iod": "iodized",
    "cnla": "canola", "rpsd": "rapeseed", "sunfl": "sunflower", "pst": "paste", "lgr": "lager",
    "qt": "quart", "eggs": "eggs", "lqd": "liquid", "pstz": "pasteurized", "frnch": "french",
    "gr": "g", "pcs": "pieces", "ea": "each", "ct": "count", "cs": "case",
    "thgh": "thigh", "rld": "rolled", "chkpeas": "chickpeas", "chs": "cheese", "mat": "mature",
    "ckd": "cooked", "saus": "sausages", "lns": "loins", "brd": "breaded", "fngrs": "fingers",
    "van": "vanilla", "ylw": "yellow", "pb": "part baked", "rst": "roast", "caps": "capsules",
    "pwdr": "powder", "min": "mineral", "clr": "clear", "hd": "heavy duty", "pf": "powder free",
    "quat": "quaternary", "antibac": "antibacterial", "sce": "sauce", "zfold": "z fold",
    "2ply": "2 ply", "chips": "chip", "orng jce": "orange juice",
}

PHRASES: dict[str, str] = {
    "huile d olive vierge extra": "extra virgin olive oil",
    "aceite de oliva virgen extra": "extra virgin olive oil",
    "huile d olive": "olive oil",
    "aceite de oliva": "olive oil",
    "huile de colza": "canola oil",
    "pommes de terre": "potatoes",
    "pomme de terre": "potato",
    "liquide vaisselle": "dish detergent",
    "lait demi ecreme": "semi skimmed milk",
    "leche semidesnatada": "semi skimmed milk",
    "lait entier": "whole milk",
    "leche entera": "whole milk",
    "creme fraiche": "cream",
    "creme liquide": "cream",
    "eau gazeuse": "sparkling water",
    "eau petillante": "sparkling water",
    "agua con gas": "sparkling water",
    "eau minerale plate": "still mineral water",
    "eau plate": "still water",
    "agua mineral": "mineral water",
    "jus d orange": "orange juice",
    "zumo de naranja": "orange juice",
    "jus de pomme": "apple juice",
    "zumo de manzana": "apple juice",
    "the vert": "green tea",
    "te verde": "green tea",
    "the noir": "black tea",
    "filet de saumon": "salmon fillet",
    "saumon fume": "smoked salmon",
    "salmon ahumado": "smoked salmon",
    "blanc de poulet": "chicken breast",
    "filet de poulet": "chicken breast fillet",
    "pechuga de pollo": "chicken breast",
    "cuisses de poulet": "chicken thighs",
    "steak hache": "beef burger patties",
    "boeuf hache": "ground beef",
    "carne picada": "ground beef",
    "papel higienico": "toilet tissue",
    "papier toilette": "toilet tissue",
    "essuie mains": "paper towels",
    "gants nitrile": "nitrile gloves",
    "guantes de nitrilo": "nitrile gloves",
    "petits pois": "green peas",
    "haricots verts": "green beans",
    "frites surgelees": "frozen french fries",
    "patatas fritas": "french fries",
    "tomates concassees": "diced tomatoes",
    "tomate triturado": "crushed tomatoes",
    "concentre de tomate": "tomato paste",
    "pate de tomate": "tomato paste",
    "farine de ble": "wheat flour",
    "harina de trigo": "wheat flour",
    "sucre en poudre": "granulated sugar",
    "azucar blanco": "white sugar",
    "riz basmati": "basmati rice",
    "arroz basmati": "basmati rice",
    "riz long": "long grain rice",
    "arroz largo": "long grain rice",
    "cafe en grains": "coffee beans",
    "cafe en grano": "coffee beans",
    "cafe moulu": "ground coffee",
    "cafe molido": "ground coffee",
    "chocolat chaud": "hot chocolate",
    "beurre doux": "unsalted butter",
    "mantequilla sin sal": "unsalted butter",
    "fromage rape": "grated cheese",
    "yaourt grec": "greek yogurt",
    "yogur griego": "greek yogurt",
    "oeufs frais": "fresh eggs",
    "huevos frescos": "fresh eggs",
    "pain de mie": "sliced white bread",
    "pan de molde": "sliced white bread",
    "pains burger": "burger buns",
    "sacs poubelle": "trash bags",
    "bolsas de basura": "trash bags",
    "film etirable": "cling film",
    "papier aluminium": "aluminium foil",
    "gobelets carton": "paper hot cups",
    "serviettes papier": "paper napkins",
    "servilletas de papel": "paper napkins",
    "savon mains": "hand soap",
    "jabon de manos": "hand soap",
    "nettoyant sol": "floor cleaner",
    "limpiador de suelos": "floor cleaner",
    "nettoyant vitres": "glass cleaner",
    "sparkling mineral water": "sparkling water",
    "paprika doux": "sweet paprika",
    "fond de volaille": "chicken stock base",
    "caldo de pollo": "chicken stock base",
    "pois chiches": "chickpeas",
    "flocons d avoine": "rolled oats",
    "copos de avena": "rolled oats",
    "nata liquida": "heavy cream",
    "fromage a la creme": "cream cheese",
    "queso crema": "cream cheese",
    "filets de poulet": "chicken breast fillets",
    "blanc de dinde": "turkey breast",
    "pechuga de pavo": "turkey breast",
    "patate douce": "sweet potato",
    "fruits rouges": "mixed berries",
    "frutos rojos": "mixed berries",
    "panes de hamburguesa": "burger buns",
    "sin gas": "still",
    "papel de aluminio": "aluminium foil",
    "film transparente": "cling film",
    "gel hydroalcoolique": "hand sanitizer gel",
    "gel hidroalcoholico": "hand sanitizer gel",
    "liquide de rincage": "rinse aid",
    "sans gluten": "gluten free",
    "a mano": "",
}

GLOSSARY: dict[str, str] = {
    # French
    "huile": "oil", "vierge": "virgin", "lait": "milk", "entier": "whole", "beurre": "butter",
    "doux": "unsalted", "farine": "flour", "sucre": "sugar", "poulet": "chicken", "filet": "fillet",
    "filets": "fillets", "saumon": "salmon", "fume": "smoked", "frites": "fries", "surgele": "frozen",
    "surgelee": "frozen", "surgeles": "frozen", "surgelees": "frozen", "cafe": "coffee", "grains": "beans",
    "eau": "water", "gazeuse": "sparkling", "jus": "juice", "riz": "rice", "pates": "pasta",
    "tomates": "tomatoes", "tomate": "tomato", "concassees": "diced", "pelees": "peeled", "gants": "gloves",
    "serviettes": "napkins", "nettoyant": "cleaner", "fromage": "cheese", "rape": "grated", "creme": "cream",
    "oeufs": "eggs", "oeuf": "egg", "pain": "bread", "sel": "salt", "poivre": "pepper", "noir": "black",
    "moulu": "ground", "boeuf": "beef", "porc": "pork", "jambon": "ham", "cuit": "cooked", "yaourt": "yogurt",
    "nature": "plain", "grec": "greek", "bio": "organic", "framboises": "raspberries", "fraises": "strawberries",
    "brocolis": "broccoli", "fleurettes": "florets", "carottes": "carrots", "oignons": "onions",
    "pommes": "apples", "citrons": "lemons", "bananes": "bananas", "laitue": "lettuce", "romaine": "romaine",
    "crevettes": "shrimp", "thon": "tuna", "cabillaud": "cod", "dinde": "turkey", "lardons": "bacon",
    "moutarde": "mustard", "vinaigre": "vinegar", "balsamique": "balsamic", "sauce": "sauce", "soja": "soy",
    "bouillon": "stock", "poudre": "powder", "the": "tea", "sachets": "bags", "degraissant": "degreaser",
    "desinfectant": "sanitizer", "savon": "soap", "couvercles": "lids", "gobelets": "cups", "couverts": "cutlery",
    "barquette": "container", "kraft": "kraft", "colza": "canola", "paprika": "paprika", "cola": "cola",
    "petillante": "sparkling", "plate": "still", "minerale": "mineral", "rincage": "rinse",
    "lave": "dish", "vaisselle": "dishwasher", "croissants": "croissants", "baguettes": "baguettes",
    # Spanish
    "aceite": "oil", "oliva": "olive", "virgen": "virgin", "leche": "milk", "entera": "whole",
    "mantequilla": "butter", "harina": "flour", "azucar": "sugar", "pollo": "chicken", "pechuga": "breast",
    "ahumado": "smoked", "patatas": "potatoes", "fritas": "fries", "congelado": "frozen", "congelada": "frozen",
    "congeladas": "frozen", "congelados": "frozen", "agua": "water", "zumo": "juice", "naranja": "orange",
    "arroz": "rice", "guantes": "gloves", "queso": "cheese", "rallado": "grated", "nata": "cream",
    "huevos": "eggs", "manzanas": "apples", "limones": "lemons", "zanahorias": "carrots", "cebollas": "onions",
    "gambas": "shrimp", "atun": "tuna", "bacalao": "cod", "pavo": "turkey", "jamon": "ham", "tocino": "bacon",
    "mostaza": "mustard", "vinagre": "vinegar", "limpiador": "cleaner", "desengrasante": "degreaser",
    "jabon": "soap", "vasos": "cups", "tapas": "lids", "servilletas": "napkins", "pimienta": "pepper",
    "negra": "black", "sal": "salt", "trigo": "wheat", "tomates": "tomatoes", "triturado": "crushed",
    "verde": "green", "te": "tea", "bolsitas": "bags", "cafe": "coffee", "molido": "ground", "grano": "beans",
    "con": "with", "gas": "sparkling",
    # added for the generated catalogue
    "tournesol": "sunflower", "girasol": "sunflower", "dados": "diced", "concentrado": "paste",
    "boulangere": "bread", "espagueti": "spaghetti", "roux": "brown", "moreno": "brown", "iode": "iodized",
    "yodada": "iodized", "molida": "ground", "mayonesa": "mayonnaise", "ketchup": "ketchup",
    "balsamico": "balsamic", "salsa": "sauce", "conserve": "canned", "conserva": "canned",
    "garbanzos": "chickpeas", "affine": "mature", "curado": "mature", "rallada": "shredded",
    "parmesano": "parmesan", "yogur": "yogurt", "griego": "greek", "natural": "plain", "liquides": "liquid",
    "entiers": "whole", "pasteurises": "pasteurized", "huevo": "egg", "liquido": "liquid",
    "pasteurizado": "pasteurized", "desossees": "boneless", "desossee": "boneless", "muslos": "thighs",
    "deshuesados": "boneless", "deshuesado": "boneless", "vacuno": "beef", "hamburguesa": "burger",
    "longe": "loin", "lomo": "loin", "cerdo": "pork", "tranche": "sliced", "lonchas": "sliced",
    "cocido": "cooked", "saucisses": "sausages", "salchichas": "sausages", "filete": "fillet",
    "dos": "loins", "lomos": "loins", "cuites": "cooked", "decortiquees": "peeled", "cocidas": "cooked",
    "peladas": "peeled", "batonnets": "fingers", "poisson": "fish", "panes": "breaded", "varitas": "fingers",
    "pescado": "fish", "empanadas": "breaded", "batata": "sweet potato", "guisantes": "green peas",
    "brocoli": "broccoli", "floretes": "florets", "macedoine": "mixed", "legumes": "vegetables",
    "menestra": "mixed", "verduras": "vegetables", "glace": "ice cream", "vanille": "vanilla",
    "helado": "ice cream", "vainilla": "vanilla", "coeurs": "hearts", "cogollos": "hearts",
    "lechuga": "lettuce", "romana": "romaine", "fraiches": "fresh", "frais": "fresh", "pera": "roma",
    "frescos": "fresh", "jaunes": "yellow", "amarillas": "yellow", "platanos": "bananas",
    "cruasanes": "croissants", "galettes": "wraps", "ble": "wheat", "tortillas": "tortilla wraps",
    "precuites": "part baked", "precocidas": "part baked", "pepites": "chip", "chocolat": "chocolate",
    "magdalenas": "muffins", "pepitas": "chip", "torrefaction": "roast", "moyenne": "medium",
    "tueste": "roast", "medio": "medium", "decafeine": "decaffeinated", "capsulas": "capsules",
    "descafeinado": "decaffeinated", "cacao": "hot chocolate", "soluble": "powder", "canettes": "cans",
    "refresco": "soft drink", "latas": "cans", "blanches": "white", "plis": "ply", "blancas": "white",
    "capas": "ply", "compostables": "compostable", "transparents": "clear", "transparentes": "clear",
    "envase": "container", "cubiertos": "cutlery", "toallas": "towels", "lavavajillas": "dishwasher detergent",
    "abrillantador": "rinse aid", "puissant": "heavy duty", "industrial": "heavy duty",
    "quaternaire": "quaternary", "cuaternario": "quaternary", "desinfectante": "sanitizer",
    "antibacterien": "antibacterial", "antibacteriano": "antibacterial", "neutre": "neutral",
    "neutro": "neutral", "limpiacristales": "glass cleaner", "plume": "", "poubelle": "trash",
    "basura": "trash", "bolsas": "bags", "sacs": "bags", "nitrilo": "nitrile", "polvo": "powder",
    "poudres": "powder", "detergente": "detergent", "lait": "milk", "semidesnatada": "semi skimmed",
    "manzana": "apple", "pomme": "apple", "largo": "long", "blanco": "white", "papel": "paper",
    "higienico": "toilet tissue", "suelos": "floor", "sol": "floor", "vitres": "glass", "mains": "hand",
    "manos": "hand", "essuie": "towels", "vasos": "cups", "pliage": "fold", "rollos": "rolls", "rouleaux": "rolls",
}

STOPWORDS = frozenset({
    "the", "a", "an", "of", "and", "with", "for", "in", "x", "per", "de", "du", "des", "la", "le", "les",
    "d", "l", "et", "en", "au", "aux", "el", "los", "las", "y", "pack", "approx", "ca", "premium",
    "foodservice", "quality", "item", "product", "bulk", "food", "service", "catering", "best", "para",
    "sin", "non", "chef", "choice", "supreme",
})
MARKETING_WORDS = ("premium", "foodservice", "catering", "bulk", "quality", "chef's choice")

# --------------------------------------------------------------------------------------
# Units and packs
# --------------------------------------------------------------------------------------
_UNITS: dict[str, tuple[str, float]] = {
    "kg": ("mass", 1000.0), "g": ("mass", 1.0), "lb": ("mass", 453.592), "oz": ("mass", 28.3495),
    "l": ("volume", 1000.0), "ml": ("volume", 1.0), "cl": ("volume", 10.0), "ea": ("count", 1.0),
    "m": ("length", 1.0),
}
UNIT_ALIASES = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "g": "g", "gr": "g", "grs": "g", "lb": "lb", "lbs": "lb",
    "oz": "oz", "l": "l", "lt": "l", "ltr": "l", "litre": "l", "liter": "l", "ml": "ml", "cl": "cl",
    "m": "m", "ct": "ea", "count": "ea", "pcs": "ea", "pc": "ea", "ea": "ea",
}
UOM_ALIASES = {
    "ea": "EA", "each": "EA", "pc": "EA", "pcs": "EA", "unit": "EA", "un": "EA", "u": "EA",
    "cs": "CS", "case": "CS", "cases": "CS", "ctn": "CS", "carton": "CS", "colis": "CS", "caja": "CS",
    "pk": "PK", "pack": "PK", "bx": "BX", "box": "BX", "kg": "KG", "l": "L", "btl": "BTL", "bag": "BAG",
}

_PACK_MULTI = re.compile(r"(?P<count>\d+)\s*(?:x|\*)\s*(?P<size>\d+(?:\.\d+)?)\s*(?P<unit>kg|g|gr|lb|oz|l|lt|ltr|ml|cl|m)\b")
_PACK_SINGLE = re.compile(r"(?P<size>\d+(?:\.\d+)?)\s*(?P<unit>kgs?|g|gr|lbs?|oz|l|lt|ltr|ml|cl|m)\b")
_PACK_MULTI_COUNT = re.compile(r"(?P<count>\d+)\s*x\s*(?P<inner>\d+)\s*(?:ct|count|pcs|pc|pieces|each|ea|rolls?)\b")
_PACK_COUNT = re.compile(r"(?P<count>\d+)\s*(?:ct|count|pcs|pc|pieces|each|ea|rolls?|sheets)\b")
_GTIN = re.compile(r"\b(\d{14}|\d{13})\b")
_SUPPLIER_SKU = re.compile(r"\b([A-Z]{3}-\d{5,6})\b")


@dataclass(frozen=True)
class Pack:
    count: int
    size: float  # per item, base unit (g / ml / ea / m)
    unit: str

    @property
    def total(self) -> float:
        return self.count * self.size

    def label(self) -> str:
        def fmt(v: float, u: str) -> str:
            if u == "g" and v >= 1000:
                return f"{v / 1000:g} kg"
            if u == "ml" and v >= 1000:
                return f"{v / 1000:g} L"
            if u == "ea":
                return f"{v:g} ct"
            return f"{v:g} {u}"
        return fmt(self.size, self.unit) if self.count == 1 else f"{self.count} x {fmt(self.size, self.unit)}"

    def as_dict(self) -> dict:
        return {"count": self.count, "size": self.size, "unit": self.unit, "label": self.label()}


def _to_base(size: float, unit: str) -> tuple[float, str]:
    canon = UNIT_ALIASES.get(unit, unit)
    dim, factor = _UNITS[canon]
    return round(size * factor, 3), {"mass": "g", "volume": "ml", "count": "ea", "length": "m"}[dim]


def parse_pack(text: str) -> Pack | None:
    """Extract a pack from normalised text: '6 x 1 l' -> Pack(6, 1000, 'ml')."""
    if not text:
        return None
    mc = _PACK_MULTI_COUNT.search(text)
    if mc:
        return Pack(int(mc.group("count")), float(mc.group("inner")), "ea")
    m = _PACK_MULTI.search(text)
    if m:
        size, unit = _to_base(float(m.group("size")), m.group("unit"))
        return Pack(int(m.group("count")), size, unit)
    c = _PACK_COUNT.search(text)
    if c:
        return Pack(1, float(c.group("count")), "ea")
    s = _PACK_SINGLE.search(text)
    if s:
        unit = s.group("unit")
        unit = unit[:-1] if unit in ("lbs", "kgs") else unit
        size, base = _to_base(float(s.group("size")), unit)
        return Pack(1, size, base)
    return None


def pack_token(p: Pack | None) -> str:
    """Single search token for a pack, e.g. 6 x 1 L -> 'pk6x1000ml' (lets BM25 prefer the right pack)."""
    if p is None:
        return ""
    return f"pk{p.count}x{p.size:g}{p.unit}".replace(".", "p")


def packs_equivalent(a: Pack | None, b: Pack | None, tol: float = 0.02) -> bool | None:
    """True / False when comparable, None when unknown."""
    if a is None or b is None or a.unit != b.unit:
        return None
    same_total = abs(a.total - b.total) <= tol * max(a.total, b.total)
    if a.unit == "ea":
        return same_total
    if a.count == b.count:
        return abs(a.size - b.size) <= tol * max(a.size, b.size)
    # "10 kg" written for a 4 x 2.5 kg case is acceptable; 40 x 250 g vs 4 x 2.5 kg is a different pack
    return same_total and min(a.count, b.count) == 1


# --------------------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------------------
def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_OCR_IN_WORD = str.maketrans({"0": "o", "1": "l", "5": "s"})


def _fix_ocr_token(tok: str) -> str:
    # '0il' -> 'oil', 'Watter' stays: only digits inside alphabetic words are fixed
    qty = re.fullmatch(r"\d+(?:\.\d+)?([a-z]{1,3})", tok)
    if qty and qty.group(1) in UNIT_ALIASES:
        return tok
    if any(c.isalpha() for c in tok) and any(c.isdigit() for c in tok):
        letters = sum(c.isalpha() for c in tok)
        if letters >= max(2, len(tok) - 2):
            return tok.translate(_OCR_IN_WORD)
    return tok


def basic_clean(text: str) -> str:
    s = strip_accents(text or "").lower()
    s = s.replace("&", " and ").replace("'", " ")
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    s = re.sub(r"(\d)\s*[x×*]\s*(\d)", r"\1 x \2", s)       # 6X1L -> 6 x 1l
    s = re.sub(r"(\d(?:\.\d+)?)(kg|kgs|g|gr|l|lt|ltr|ml|cl|lb|lbs|oz|ct|pcs|m)\b", r"\1 \2", s)
    s = re.sub(r"[^a-z0-9.\s-]", " ", s)
    s = re.sub(r"(?<![0-9])\.|\.(?![0-9])", " ", s)
    s = s.replace("-", " ")
    toks = [_fix_ocr_token(t) for t in s.split()]
    return " ".join(toks)


def normalize(text: str) -> str:
    """Canonical English text: phrases, abbreviations and translations expanded."""
    s = " " + basic_clean(text) + " "
    for src in sorted(PHRASES, key=len, reverse=True):
        s = s.replace(" " + src + " ", " " + PHRASES[src] + " ")
    out: list[str] = []
    for tok in s.split():
        if tok in ABBREVIATIONS:
            out.extend(ABBREVIATIONS[tok].split())
        elif tok in GLOSSARY:
            out.extend(GLOSSARY[tok].split())
        else:
            out.append(tok)
    return " ".join(out)


def _singular(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("oes"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokens(text: str, already_normalized: bool = False) -> list[str]:
    """Search tokens: normalised, singularised, no stopwords, no pure numbers/units."""
    s = text if already_normalized else normalize(text)
    out = []
    for t in s.split():
        if t in STOPWORDS or t in UNIT_ALIASES or re.fullmatch(r"\d+(\.\d+)?", t):
            continue
        if len(t) < 2:
            continue
        out.append(_singular(t))
    return out


def find_gtin(text: str) -> str | None:
    m = _GTIN.search(text or "")
    return m.group(1).zfill(14) if m else None


def find_supplier_sku(text: str) -> str | None:
    m = _SUPPLIER_SKU.search((text or "").upper())
    return m.group(1) if m else None


def edit_distance_le(a: str, b: str, k: int) -> bool:
    """True when Levenshtein(a, b) <= k (banded, fast for k in {1, 2})."""
    if abs(len(a) - len(b)) > k:
        return False
    if a == b:
        return True
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        lo = max(1, i - k)
        hi = min(len(b), i + k)
        if lo > 1:
            cur[lo - 1] = k + 1
        for j in range(lo, hi + 1):
            cost = 0 if ca == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        if hi < len(b):
            cur[hi + 1:] = [k + 1] * (len(b) - hi)
        if min(cur) > k:
            return False
        prev = cur
    return prev[-1] <= k


def gtin_check_digit(body13: str) -> str:
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body13)))
    return str((10 - total % 10) % 10)
