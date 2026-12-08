"""Reference data used by the synthetic data generator.

Everything here is FICTITIOUS: manufacturers, suppliers, member sites, prices and
identifiers are invented for the demo. No real company, product or price is used.
"""

from __future__ import annotations

# (name, category, packs, reference price USD for the first pack, abbreviated form, French, Spanish)
BASE_ITEMS: list[tuple[str, str, list[str], float, str, str, str]] = [
    # Grocery & Dry Goods
    ("Extra Virgin Olive Oil", "Grocery & Dry Goods", ["6 x 1 L", "4 x 5 L"], 54.0, "EVOO", "Huile d'olive vierge extra", "Aceite de oliva virgen extra"),
    ("Canola Oil", "Grocery & Dry Goods", ["4 x 5 L", "6 x 1 L"], 38.0, "CNLA OIL", "Huile de colza", "Aceite de canola"),
    ("Sunflower Oil", "Grocery & Dry Goods", ["4 x 5 L"], 36.0, "SUNFL OIL", "Huile de tournesol", "Aceite de girasol"),
    ("Diced Tomatoes", "Grocery & Dry Goods", ["6 x 2.5 kg", "12 x 400 g"], 24.0, "DCD TOMS", "Tomates concassees", "Tomates en dados"),
    ("Tomato Paste", "Grocery & Dry Goods", ["6 x 800 g"], 21.0, "TOM PST", "Concentre de tomate", "Tomate concentrado"),
    ("All Purpose Wheat Flour", "Grocery & Dry Goods", ["10 x 1 kg", "1 x 25 kg"], 14.0, "AP FLR", "Farine de ble tous usages", "Harina de trigo"),
    ("Bread Flour", "Grocery & Dry Goods", ["1 x 25 kg"], 22.0, "BREAD FLR", "Farine boulangere", "Harina de fuerza"),
    ("Long Grain Rice", "Grocery & Dry Goods", ["1 x 10 kg", "10 x 1 kg"], 18.0, "LNG GRN RICE", "Riz long", "Arroz largo"),
    ("Basmati Rice", "Grocery & Dry Goods", ["1 x 5 kg", "1 x 10 kg"], 15.0, "BSMT RICE", "Riz basmati", "Arroz basmati"),
    ("Spaghetti Pasta", "Grocery & Dry Goods", ["6 x 1 kg", "4 x 3 kg"], 13.0, "SPAG", "Pates spaghetti", "Pasta espagueti"),
    ("Penne Pasta", "Grocery & Dry Goods", ["6 x 1 kg"], 13.5, "PNNE PASTA", "Pates penne", "Pasta penne"),
    ("Granulated White Sugar", "Grocery & Dry Goods", ["10 x 1 kg", "1 x 25 kg"], 12.0, "GRAN WHT SUG", "Sucre en poudre", "Azucar blanco"),
    ("Brown Sugar", "Grocery & Dry Goods", ["10 x 1 kg"], 15.0, "BRN SUG", "Sucre roux", "Azucar moreno"),
    ("Iodized Salt", "Grocery & Dry Goods", ["12 x 1 kg"], 9.0, "IOD SLT", "Sel iode", "Sal yodada"),
    ("Ground Black Pepper", "Grocery & Dry Goods", ["6 x 500 g"], 42.0, "GRND BLK PPR", "Poivre noir moulu", "Pimienta negra molida"),
    ("Sweet Paprika", "Grocery & Dry Goods", ["6 x 450 g"], 31.0, "SWT PPRKA", "Paprika doux", "Pimenton dulce"),
    ("Mayonnaise", "Grocery & Dry Goods", ["4 x 5 L", "12 x 1 L"], 48.0, "MAYO", "Mayonnaise", "Mayonesa"),
    ("Tomato Ketchup", "Grocery & Dry Goods", ["6 x 2 kg"], 27.0, "KTCHP", "Ketchup tomate", "Ketchup de tomate"),
    ("Dijon Mustard", "Grocery & Dry Goods", ["6 x 1 kg"], 29.0, "DIJON MSTRD", "Moutarde de Dijon", "Mostaza Dijon"),
    ("Balsamic Vinegar", "Grocery & Dry Goods", ["6 x 1 L"], 33.0, "BALS VIN", "Vinaigre balsamique", "Vinagre balsamico"),
    ("Soy Sauce", "Grocery & Dry Goods", ["6 x 1 L"], 22.0, "SOY SCE", "Sauce soja", "Salsa de soja"),
    ("Chicken Stock Base", "Grocery & Dry Goods", ["6 x 1 kg"], 58.0, "CHIX STK BASE", "Fond de volaille", "Caldo de pollo"),
    ("Canned Tuna Chunks", "Grocery & Dry Goods", ["6 x 1.7 kg"], 74.0, "CND TNA CHUNKS", "Thon en conserve", "Atun en conserva"),
    ("Canned Chickpeas", "Grocery & Dry Goods", ["6 x 2.5 kg"], 23.0, "CND CHKPEAS", "Pois chiches en conserve", "Garbanzos en conserva"),
    ("Rolled Oats", "Grocery & Dry Goods", ["1 x 10 kg"], 19.0, "RLD OATS", "Flocons d'avoine", "Copos de avena"),
    # Dairy & Eggs
    ("Semi-Skimmed UHT Milk", "Dairy & Eggs", ["6 x 1 L", "12 x 1 L"], 9.0, "SEMI SKMD MILK UHT", "Lait demi-ecreme UHT", "Leche semidesnatada UHT"),
    ("Whole Milk", "Dairy & Eggs", ["6 x 1 L", "12 x 1 L"], 9.6, "WHL MILK", "Lait entier", "Leche entera"),
    ("Heavy Cream 35%", "Dairy & Eggs", ["6 x 1 L"], 28.0, "HVY CRM 35%", "Creme liquide 35%", "Nata liquida 35%"),
    ("Unsalted Butter", "Dairy & Eggs", ["40 x 250 g", "4 x 2.5 kg"], 96.0, "UNSLTD BTR", "Beurre doux", "Mantequilla sin sal"),
    ("Mature Cheddar Cheese", "Dairy & Eggs", ["2 x 2.5 kg"], 52.0, "MAT CHED", "Fromage cheddar affine", "Queso cheddar curado"),
    ("Shredded Mozzarella", "Dairy & Eggs", ["6 x 1 kg", "4 x 2.5 kg"], 46.0, "SHRD MOZZ", "Mozzarella rapee", "Mozzarella rallada"),
    ("Grated Parmesan", "Dairy & Eggs", ["6 x 1 kg"], 88.0, "GRTD PARM", "Parmesan rape", "Parmesano rallado"),
    ("Greek Yogurt Plain", "Dairy & Eggs", ["6 x 1 kg"], 24.0, "GRK YOG PLN", "Yaourt grec nature", "Yogur griego natural"),
    ("Fresh Large Eggs", "Dairy & Eggs", ["180 ct", "360 ct"], 39.0, "EGGS LG", "Oeufs frais gros", "Huevos frescos L"),
    ("Liquid Whole Egg Pasteurized", "Dairy & Eggs", ["6 x 1 L"], 31.0, "LQD WHL EGG PSTZ", "Oeufs entiers liquides pasteurises", "Huevo liquido pasteurizado"),
    ("Cream Cheese", "Dairy & Eggs", ["6 x 1.5 kg"], 57.0, "CRM CHS", "Fromage a la creme", "Queso crema"),
    # Meat & Poultry
    ("Boneless Skinless Chicken Breast Fillets Frozen", "Meat & Poultry", ["2 x 2.5 kg", "4 x 2.5 kg"], 42.0, "CHKN BRST BNLS SKNLS FRZ", "Filets de poulet surgeles", "Pechuga de pollo congelada"),
    ("Boneless Chicken Thighs Frozen", "Meat & Poultry", ["2 x 2.5 kg"], 33.0, "CHKN THGH BNLS FRZ", "Cuisses de poulet desossees surgelees", "Muslos de pollo deshuesados congelados"),
    ("Ground Beef 80/20", "Meat & Poultry", ["4 x 2.5 kg"], 78.0, "GRND BF 80/20", "Boeuf hache 20% MG", "Carne picada de vacuno"),
    ("Beef Burger Patties", "Meat & Poultry", ["40 x 150 g", "60 x 113 g"], 61.0, "BF BRGR PATTIES", "Steak hache 150g", "Hamburguesa de vacuno"),
    ("Boneless Pork Loin", "Meat & Poultry", ["2 x 4 kg"], 64.0, "PRK LOIN BNLS", "Longe de porc desossee", "Lomo de cerdo deshuesado"),
    ("Smoked Bacon Sliced", "Meat & Poultry", ["4 x 1 kg", "10 x 500 g"], 47.0, "SMKD BCN SLCD", "Bacon fume tranche", "Bacon ahumado en lonchas"),
    ("Cooked Ham Sliced", "Meat & Poultry", ["4 x 1 kg"], 44.0, "CKD HM SLCD", "Jambon cuit tranche", "Jamon cocido en lonchas"),
    ("Turkey Breast Sliced", "Meat & Poultry", ["4 x 1 kg"], 49.0, "TRKY BRST SLCD", "Blanc de dinde tranche", "Pechuga de pavo en lonchas"),
    ("Pork Sausages", "Meat & Poultry", ["5 x 1 kg"], 36.0, "PRK SAUS", "Saucisses de porc", "Salchichas de cerdo"),
    # Seafood
    ("Salmon Fillets Skin-On Frozen", "Seafood", ["4 x 2.5 kg"], 168.0, "SLMN FLT SKIN ON FRZ", "Filet de saumon surgele", "Filete de salmon congelado"),
    ("Smoked Salmon Slices", "Seafood", ["1 x 1 kg", "10 x 200 g"], 36.0, "SMKD SLMN SLCD", "Saumon fume tranche", "Salmon ahumado en lonchas"),
    ("Cod Loins Frozen", "Seafood", ["1 x 6 kg"], 92.0, "COD LNS FRZ", "Dos de cabillaud surgele", "Lomos de bacalao congelados"),
    ("Cooked Peeled Shrimp", "Seafood", ["10 x 1 kg"], 142.0, "CKD PLD SHRMP", "Crevettes cuites decortiquees", "Gambas cocidas peladas"),
    ("Breaded Fish Fingers", "Seafood", ["1 x 5 kg"], 41.0, "BRD FISH FNGRS", "Batonnets de poisson panes", "Varitas de pescado empanadas"),
    # Frozen
    ("French Fries 10 mm Frozen", "Frozen", ["4 x 2.5 kg", "10 x 1 kg"], 26.0, "FRNCH FRS 10MM FRZ", "Frites surgelees 10mm", "Patatas fritas congeladas 10mm"),
    ("Sweet Potato Fries Frozen", "Frozen", ["4 x 2.5 kg"], 39.0, "SWT POT FRS FRZ", "Frites de patate douce surgelees", "Batata frita congelada"),
    ("Green Peas Frozen", "Frozen", ["4 x 2.5 kg"], 22.0, "GRN PEAS FRZ", "Petits pois surgeles", "Guisantes congelados"),
    ("Broccoli Florets Frozen", "Frozen", ["4 x 2.5 kg"], 27.0, "BRCL FLRT FRZ", "Fleurettes de brocolis surgelees", "Brocoli en floretes congelado"),
    ("Mixed Vegetables Frozen", "Frozen", ["4 x 2.5 kg"], 21.0, "MXD VEGS FRZ", "Macedoine de legumes surgelee", "Menestra de verduras congelada"),
    ("Mixed Berries Frozen", "Frozen", ["4 x 1 kg"], 34.0, "MXD BERRIES FRZ", "Fruits rouges surgeles", "Frutos rojos congelados"),
    ("Vanilla Ice Cream", "Frozen", ["1 x 5 L", "4 x 2.5 L"], 23.0, "VAN ICE CRM", "Glace vanille", "Helado de vainilla"),
    # Produce
    ("Romaine Lettuce Hearts", "Produce", ["12 ct"], 18.0, "ROM LETT HEARTS", "Coeurs de laitue romaine", "Cogollos de lechuga romana"),
    ("Roma Tomatoes Fresh", "Produce", ["1 x 5 kg"], 16.0, "ROMA TOMS", "Tomates Roma fraiches", "Tomates pera frescos"),
    ("Yellow Onions", "Produce", ["1 x 10 kg"], 11.0, "YLW ONN", "Oignons jaunes", "Cebollas amarillas"),
    ("Russet Potatoes", "Produce", ["1 x 10 kg", "1 x 25 kg"], 12.0, "RUSSET POTS", "Pommes de terre", "Patatas"),
    ("Carrots", "Produce", ["1 x 10 kg"], 10.0, "CRRT", "Carottes", "Zanahorias"),
    ("Gala Apples", "Produce", ["1 x 12 kg"], 24.0, "GALA APPL", "Pommes Gala", "Manzanas Gala"),
    ("Bananas", "Produce", ["1 x 18 kg"], 21.0, "BNNA", "Bananes", "Platanos"),
    ("Lemons", "Produce", ["1 x 5 kg"], 13.0, "LMN", "Citrons", "Limones"),
    # Bakery
    ("Butter Croissants Frozen", "Bakery", ["60 x 70 g"], 38.0, "BTR CRSNT FRZ", "Croissants pur beurre surgeles", "Cruasanes de mantequilla congelados"),
    ("Brioche Burger Buns", "Bakery", ["48 ct"], 29.0, "BRIOCHE BRGR BUNS", "Pains burger brioche", "Panes de hamburguesa brioche"),
    ("Sliced White Bread", "Bakery", ["10 x 800 g"], 22.0, "SLCD WHT BREAD", "Pain de mie tranche", "Pan de molde"),
    ("Flour Tortilla Wraps 12 in", "Bakery", ["12 x 18 ct"], 46.0, "FLR TRTLA WRP 12IN", "Galettes tortilla ble", "Tortillas de trigo"),
    ("Part-Baked Baguettes", "Bakery", ["30 x 280 g"], 27.0, "PB BGT", "Baguettes precuites", "Baguettes precocidas"),
    ("Chocolate Chip Muffins", "Bakery", ["24 x 110 g"], 31.0, "CHOC CHIP MUFFINS", "Muffins pepites de chocolat", "Magdalenas con pepitas de chocolate"),
    # Beverages
    ("Arabica Coffee Beans", "Beverages", ["6 x 1 kg", "12 x 500 g"], 96.0, "ARAB COF BNS", "Cafe en grains arabica", "Cafe en grano arabica"),
    ("Ground Coffee Medium Roast", "Beverages", ["10 x 500 g"], 71.0, "GRND COF MED RST", "Cafe moulu torrefaction moyenne", "Cafe molido tueste medio"),
    ("Decaffeinated Coffee Capsules", "Beverages", ["10 x 50 ct"], 118.0, "DECAF COF CAPS", "Capsules cafe decafeine", "Capsulas cafe descafeinado"),
    ("English Breakfast Tea Bags", "Beverages", ["10 x 100 ct"], 39.0, "ENG BKFST TBGS", "The noir English Breakfast sachets", "Te negro English Breakfast bolsitas"),
    ("Green Tea Bags", "Beverages", ["10 x 100 ct"], 42.0, "GRNT TBGS", "The vert sachets", "Te verde bolsitas"),
    ("Hot Chocolate Powder", "Beverages", ["6 x 1 kg"], 44.0, "HC PWDR", "Chocolat chaud en poudre", "Cacao soluble"),
    ("Orange Juice 100%", "Beverages", ["12 x 1 L"], 23.0, "ORNG JCE 100%", "Jus d'orange 100%", "Zumo de naranja 100%"),
    ("Apple Juice", "Beverages", ["12 x 1 L"], 19.0, "APPL JCE", "Jus de pomme", "Zumo de manzana"),
    ("Still Mineral Water", "Beverages", ["6 x 1.5 L", "24 x 500 ml"], 5.4, "STILL MIN WTR", "Eau minerale plate", "Agua mineral sin gas"),
    ("Sparkling Mineral Water", "Beverages", ["12 x 1 L", "24 x 330 ml"], 11.0, "SPKL MIN WTR", "Eau gazeuse", "Agua con gas"),
    ("Cola Soft Drink Cans", "Beverages", ["24 x 330 ml"], 14.0, "COLA CANS", "Soda cola canettes", "Refresco de cola latas"),
    # Disposables & Packaging
    ("White Paper Napkins 2 Ply 33 cm", "Disposables & Packaging", ["2000 ct", "4000 ct"], 34.0, "WHT NAPK 2PLY 33CM", "Serviettes papier blanches 2 plis", "Servilletas de papel blancas 2 capas"),
    ("Compostable Hot Cups 12 oz", "Disposables & Packaging", ["1000 ct", "500 ct"], 89.0, "CMPST HOT CPS 12OZ", "Gobelets carton compostables 12oz", "Vasos compostables 12oz"),
    ("Hot Cup Lids 12-16 oz", "Disposables & Packaging", ["1000 ct"], 41.0, "LDS HOT CUP", "Couvercles gobelets", "Tapas para vasos"),
    ("Clear Cold Cups 16 oz", "Disposables & Packaging", ["1000 ct"], 67.0, "CLR CLD CPS 16OZ", "Gobelets transparents 16oz", "Vasos transparentes 16oz"),
    ("Kraft Food Container 750 ml", "Disposables & Packaging", ["300 ct"], 52.0, "KRAFT CTNR 750ML", "Barquette kraft 750ml", "Envase kraft 750ml"),
    ("Compostable Cutlery Kit", "Disposables & Packaging", ["500 ct"], 58.0, "CMPST CTLRY KIT", "Kit couverts compostables", "Kit cubiertos compostables"),
    ("Aluminium Foil Roll 45 cm", "Disposables & Packaging", ["1 x 150 m"], 24.0, "ALUM FL 45CM", "Papier aluminium 45cm", "Papel de aluminio 45cm"),
    ("Cling Film Roll 45 cm", "Disposables & Packaging", ["1 x 300 m"], 19.0, "CLNG FLM 45CM", "Film etirable 45cm", "Film transparente 45cm"),
    ("Paper Hand Towels Z-Fold", "Disposables & Packaging", ["3000 ct"], 37.0, "PAPR TWLS ZFOLD", "Essuie-mains papier pliage Z", "Toallas de papel plegado Z"),
    ("Toilet Tissue 2 Ply", "Disposables & Packaging", ["96 ct"], 49.0, "TLT TSS 2PLY", "Papier toilette 2 plis", "Papel higienico 2 capas"),
    ("Heavy Duty Trash Bags 120 L", "Disposables & Packaging", ["200 ct"], 44.0, "TRSH BGS 120L HD", "Sacs poubelle 120L", "Bolsas de basura 120L"),
    # Cleaning & Hygiene
    ("Nitrile Gloves Powder-Free Medium", "Cleaning & Hygiene", ["10 x 100 ct"], 64.0, "NITR GLVS PF MED", "Gants nitrile non poudres M", "Guantes de nitrilo sin polvo M"),
    ("Nitrile Gloves Powder-Free Large", "Cleaning & Hygiene", ["10 x 100 ct"], 64.0, "NITR GLVS PF LRG", "Gants nitrile non poudres L", "Guantes de nitrilo sin polvo L"),
    ("Dishwashing Liquid", "Cleaning & Hygiene", ["4 x 5 L"], 32.0, "DISH DET LIQ", "Liquide vaisselle", "Lavavajillas a mano"),
    ("Machine Dishwash Detergent", "Cleaning & Hygiene", ["1 x 20 L"], 58.0, "DSHWSH DET", "Detergent lave-vaisselle", "Detergente lavavajillas"),
    ("Rinse Aid", "Cleaning & Hygiene", ["2 x 5 L"], 41.0, "RINSE AID", "Liquide de rincage", "Abrillantador"),
    ("Heavy Duty Degreaser", "Cleaning & Hygiene", ["4 x 5 L"], 46.0, "HD DGRSR", "Degraissant puissant", "Desengrasante industrial"),
    ("Quaternary Sanitizer", "Cleaning & Hygiene", ["2 x 5 L"], 52.0, "QUAT SANI", "Desinfectant quaternaire", "Desinfectante cuaternario"),
    ("Antibacterial Hand Soap", "Cleaning & Hygiene", ["6 x 1 L", "4 x 5 L"], 33.0, "HND SP ANTIBAC", "Savon mains antibacterien", "Jabon de manos antibacteriano"),
    ("Neutral Floor Cleaner", "Cleaning & Hygiene", ["4 x 5 L"], 29.0, "FLOOR CLNR NEUTRAL", "Nettoyant sol neutre", "Limpiador de suelos neutro"),
    ("Glass Cleaner Spray", "Cleaning & Hygiene", ["6 x 750 ml"], 21.0, "GLSS CLNR", "Nettoyant vitres", "Limpiacristales"),
    ("Hand Sanitizer Gel 70%", "Cleaning & Hygiene", ["6 x 1 L"], 39.0, "HND SANI GEL 70%", "Gel hydroalcoolique 70%", "Gel hidroalcoholico 70%"),
]

# Fictitious manufacturers (brand owners) per category.
MANUFACTURERS: dict[str, list[tuple[str, str]]] = {
    "Grocery & Dry Goods": [("Casa Verdelli", "CVD"), ("Golden Furrow Mills", "GFM"), ("Fieldmark", "FMK"),
                            ("Pantry Peak", "PPK"), ("Rivera Foods", "RVF"), ("Spicewell", "SPW")],
    "Dairy & Eggs": [("Northfield Dairy", "NFD"), ("Kestrel Valley Creamery", "KVC"), ("Alpine Crest", "ALC"),
                     ("Sunny Acre Farms", "SAF")],
    "Meat & Poultry": [("Prairie Gold Poultry", "PGP"), ("Redwood Meats", "RWM"), ("Hollow Creek Farms", "HCF")],
    "Seafood": [("Bluecove Seafood", "BCS"), ("Nordhavn Fish", "NHF"), ("Coastal Catch", "CCH")],
    "Frozen": [("Northbridge Select", "NBS"), ("Frostline Foods", "FLF"), ("Harvest Lane", "HVL")],
    "Produce": [("Greenway Growers", "GWG"), ("Sunvale Orchards", "SVO"), ("Harvest Lane", "HVL")],
    "Bakery": [("Maple Ridge Bakery", "MRB"), ("Le Petit Four", "LPF"), ("Stonemill Bakers", "SMB")],
    "Beverages": [("Brewcraft Roasters", "BCR"), ("Aquamonte Springs", "AQM"), ("Sunvale Juices", "SVJ"),
                  ("Oakmont Beverages", "OKB"), ("Teahouse Lane", "THL")],
    "Disposables & Packaging": [("EcoServe Packaging", "ESP"), ("GreenLeaf Paper", "GLP"), ("ClearCup Co", "CCC")],
    "Cleaning & Hygiene": [("PureShine Chemicals", "PSC"), ("CleanPro Hygiene", "CPH"), ("SafeHands", "SFH")],
}

# Fictitious distributors that invoice Entegra members.
SUPPLIERS: list[dict] = [
    {"_id": "SUP-ATL", "name": "Atlas Foodservice Distribution", "code": "ATL", "style": "caps_abbrev",
     "categories": ["Grocery & Dry Goods", "Dairy & Eggs", "Meat & Poultry", "Frozen", "Beverages", "Bakery"],
     "scan_rate": 0.10, "sku_rate": 0.40, "gtin_rate": 0.05, "lang": "en", "country": "US"},
    {"_id": "SUP-NBF", "name": "Northbound Foods", "code": "NBF", "style": "mixed",
     "categories": ["Dairy & Eggs", "Meat & Poultry", "Frozen", "Bakery", "Seafood"],
     "scan_rate": 0.50, "sku_rate": 0.15, "gtin_rate": 0.0, "lang": "en", "country": "US"},
    {"_id": "SUP-CLH", "name": "Clearharbor Supply", "code": "CLH", "style": "clean",
     "categories": ["Disposables & Packaging", "Cleaning & Hygiene"],
     "scan_rate": 0.05, "sku_rate": 0.25, "gtin_rate": 0.30, "lang": "en", "country": "US"},
    {"_id": "SUP-PKR", "name": "Parkway Provisions", "code": "PKR", "style": "typos",
     "categories": ["Grocery & Dry Goods", "Beverages", "Produce"],
     "scan_rate": 0.30, "sku_rate": 0.10, "gtin_rate": 0.0, "lang": "en", "country": "US"},
    {"_id": "SUP-PRS", "name": "Pacific Rim Seafood Traders", "code": "PRS", "style": "caps_abbrev",
     "categories": ["Seafood", "Frozen"],
     "scan_rate": 0.40, "sku_rate": 0.30, "gtin_rate": 0.0, "lang": "en", "country": "US"},
    {"_id": "SUP-LBC", "name": "Lakeside Beverage Co", "code": "LBC", "style": "clean",
     "categories": ["Beverages"], "scan_rate": 0.05, "sku_rate": 0.50, "gtin_rate": 0.10, "lang": "en", "country": "US"},
    {"_id": "SUP-MFL", "name": "Metro Fresh Logistique", "code": "MFL", "style": "french",
     "categories": ["Produce", "Dairy & Eggs", "Bakery", "Meat & Poultry"],
     "scan_rate": 0.35, "sku_rate": 0.10, "gtin_rate": 0.0, "lang": "fr", "country": "CA"},
    {"_id": "SUP-SJS", "name": "Summit Janitorial Supply", "code": "SJS", "style": "spanish",
     "categories": ["Cleaning & Hygiene", "Disposables & Packaging"],
     "scan_rate": 0.20, "sku_rate": 0.20, "gtin_rate": 0.10, "lang": "es", "country": "US"},
]

# Fictitious Entegra member sites (the GPO's clients that receive the invoices).
MEMBERS: list[dict] = [
    {"_id": "MBR-1001", "name": "St. Aldric Regional Hospital", "segment": "Healthcare", "city": "Chicago, IL"},
    {"_id": "MBR-1002", "name": "Lakeview University Dining", "segment": "Education", "city": "Madison, WI"},
    {"_id": "MBR-1003", "name": "Harbor Point Conference Hotel", "segment": "Hospitality", "city": "Boston, MA"},
    {"_id": "MBR-1004", "name": "Maplewood Senior Living", "segment": "Senior living", "city": "Columbus, OH"},
    {"_id": "MBR-1005", "name": "Northgate Corporate Campus", "segment": "Corporate services", "city": "Seattle, WA"},
    {"_id": "MBR-1006", "name": "Riverside School District", "segment": "Education K-12", "city": "Sacramento, CA"},
    {"_id": "MBR-1007", "name": "Summit Arena & Events", "segment": "Sports & leisure", "city": "Denver, CO"},
    {"_id": "MBR-1008", "name": "Bayfront Medical Center", "segment": "Healthcare", "city": "Tampa, FL"},
    {"_id": "MBR-1009", "name": "Pinecrest Remote Camp", "segment": "Energy & resources", "city": "Fort McMurray, AB"},
    {"_id": "MBR-1010", "name": "College Lakeshore Montreal", "segment": "Education", "city": "Montreal, QC"},
]

# Items that are NOT in the catalogue: the right answer is "no match".
OFF_CATALOGUE: list[tuple[str, float]] = [
    ("Saffron threads Spanish 1g", 9.5), ("Truffle infused oil 250ml", 18.0), ("Dragon fruit fresh 5kg", 41.0),
    ("Matcha powder ceremonial 100g", 26.0), ("Bamboo skewers 15cm 1000ct", 12.0), ("Kombucha ginger 12x330ml", 28.0),
    ("Wagyu striploin A5 2kg", 410.0), ("Edible gold leaf 25 sheets", 64.0), ("Charcoal briquettes 10kg", 19.0),
    ("Birthday candles assorted 24ct", 4.5), ("Printer toner black", 89.0), ("Delivery surcharge", 35.0),
    ("Fuel surcharge", 18.0), ("Pallet deposit", 25.0), ("Quinoa tricolour 5kg", 38.0), ("Coconut water 12x1L", 31.0),
]

# Products whose catalogue record is "legacy": an opaque code name and almost no description.
# They show why catalogue description quality matters (and are fixed live in the demo).
LEGACY_NAME_CODES = ["ITM", "SKU", "REF", "ART"]

MARKETING = ["premium", "foodservice", "catering", "chef's choice", "bulk"]
