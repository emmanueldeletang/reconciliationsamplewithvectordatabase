from recon.text import edit_distance_le, find_gtin, find_supplier_sku, normalize, pack_token, packs_equivalent, parse_pack, tokens


def test_abbreviations_and_languages():
    assert normalize("EVOO CASA VERDELLI 6X1L").startswith("extra virgin olive oil")
    assert "semi skimmed milk" in normalize("Lait demi-écrémé UHT 6x1L")
    assert "chicken breast boneless skinless frozen" in normalize("Chkn brst bnls sknls frz 2x2.5kg")
    assert "nitrile gloves" in normalize("Guantes de nitrilo sin polvo L")


def test_ocr_digits_inside_words_are_fixed():
    assert "oil" in tokens("Olive 0il 6x1L")


def test_packs():
    assert parse_pack(normalize("6X1L")).label() == "6 x 1 L"
    assert parse_pack(normalize("10x100ct")).total == 1000
    assert packs_equivalent(parse_pack("10 x 100 ct"), parse_pack("1000 ct")) is True
    assert packs_equivalent(parse_pack("40 x 250 g"), parse_pack("4 x 2.5 kg")) is False
    assert packs_equivalent(parse_pack("10 kg"), parse_pack("4 x 2.5 kg")) is True
    assert packs_equivalent(None, parse_pack("6 x 1 l")) is None
    assert pack_token(parse_pack("6 x 1 l")) == "pk6x1000ml"


def test_identifiers_and_fuzzy():
    assert find_gtin("Salmon GTIN 0204529515384") == "00204529515384"
    assert find_supplier_sku("atl-104523 diced") == "ATL-104523"
    assert edit_distance_le("verdeli", "verdelli", 1)
    assert not edit_distance_le("breast", "thighs", 2)
