from __future__ import annotations

from market.scanner import analyze_market, extract_from_text, extract_gpu_models


CONFIG = {
    "currency": {"eur_to_rsd": 117.0},
    "suspicious_words": ["neispravno", "oštećeno", "pokvareno", "delovi", "ne radi", "za delove", "bez garancije", "hitno"],
    "market_scanner": {
        "category_rules": {
            "default": {"min_realistic_price_eur": 0, "placeholder_price_threshold_eur": 0, "multi_model_count_threshold": 3},
            "GPUs": {"min_realistic_price_eur": 80, "placeholder_price_threshold_eur": 60, "multi_model_count_threshold": 3},
        }
    },
}


def test_price_extraction_from_messy_text_and_currency_conversion():
    text = """
    RTX 3070 Ti Gigabyte Gaming OC
    Cena: 34.000 RSD
    Novi Sad

    RTX 3070 Ti ASUS TUF
    300 EUR
    Beograd
    """
    listings = extract_from_text(text, 117.0)
    assert len(listings) == 2
    assert listings[0].price_rsd == 34000
    assert listings[0].price_eur == round(34000 / 117.0, 2)
    assert listings[1].price_eur == 300
    assert listings[1].price_rsd == 35100


def test_duplicate_detection_marks_similar_title_same_price():
    text = """
    RTX 3070 Ti ASUS TUF
    300 EUR
    Beograd

    ASUS TUF RTX 3070 Ti
    300 EUR
    Beograd
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 35, 5, 30, None)
    excluded = [listing for listing in analysis["listings"] if not listing["included"]]
    assert excluded[0]["exclusion_reason"] == "Duplicate title and price"


def test_outlier_removal_and_median_average_calculation():
    text = """
    Item one
    100 EUR

    Item two
    110 EUR

    Item three
    115 EUR

    Item wild
    1000 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 20, 5, 25, None)
    assert analysis["valid_count"] == 3
    assert analysis["median_price_eur"] == 110
    assert analysis["average_price_eur"] == 108.33


def test_max_buy_price_calculation():
    text = """
    Item one
    100 EUR

    Item two
    110 EUR

    Item three
    120 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 20, 5, 25, None)
    assert analysis["fair_market_price_eur"] == 110
    assert analysis["conservative_resale_price_eur"] == 99
    assert analysis["recommended_max_buy_price_eur"] == 74
    assert analysis["opening_offer_eur"] == 62.9


def test_suspicious_keyword_exclusion():
    text = """
    RTX 3070 Ti ispravna
    300 EUR

    RTX 3070 Ti bez garancije
    100 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 35, 5, 30, None)
    excluded = [listing for listing in analysis["listings"] if not listing["included"]]
    assert excluded
    assert "Suspicious words" in excluded[0]["exclusion_reason"]


def test_multi_model_gpu_title_detection():
    models = extract_gpu_models("RTX 4070/3090/3080/3070/3060 RX6900/6800/6700/6600/580")
    assert {"4070", "3090", "3080", "3070", "3060", "6900", "6800", "6700", "6600", "580"}.issubset(models)


def test_slash_separated_model_listing_is_excluded():
    text = """
    RTX 3060/3070/3080/3090 sve cene u opisu
    30 EUR

    RTX 3070 Ti ASUS TUF
    300 EUR

    RTX 3070 Ti MSI
    310 EUR

    RTX 3070 Ti Gigabyte
    320 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 35, 5, 30, None, item_query="RTX 3070 Ti")
    placeholder = analysis["listings"][0]
    assert placeholder["listing_type"] == "placeholder_listing"
    assert placeholder["included"] is False
    assert placeholder["exclusion_reason"] == "Possible multi-model / placeholder price listing"


def test_low_price_placeholder_detection():
    text = """
    RTX 3070 Ti ASUS TUF
    30 EUR

    RTX 3070 Ti MSI
    300 EUR

    RTX 3070 Ti Gigabyte
    320 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 35, 5, 30, None, item_query="RTX 3070 Ti")
    assert analysis["listings"][0]["listing_type"] == "placeholder_listing"
    assert analysis["listings"][0]["included"] is False


def test_placeholder_excluded_from_average_calculation():
    text = """
    RTX 3060/3070/3080/3090
    30 EUR

    RTX 3070 Ti MSI
    300 EUR

    RTX 3070 Ti Gigabyte
    320 EUR

    RTX 3070 Ti ASUS
    340 EUR
    """
    analysis = analyze_market(extract_from_text(text, 117.0), CONFIG, 35, 5, 30, None, item_query="RTX 3070 Ti")
    assert analysis["valid_count"] == 3
    assert analysis["median_price_eur"] == 320
    assert analysis["average_price_eur"] == 320


def test_manual_override_includes_placeholder_listings():
    text = """
    RTX 3060/3070/3080/3090
    30 EUR

    RTX 3070 Ti MSI
    300 EUR

    RTX 3070 Ti Gigabyte
    320 EUR

    RTX 3070 Ti ASUS
    340 EUR
    """
    analysis = analyze_market(
        extract_from_text(text, 117.0),
        CONFIG,
        35,
        5,
        30,
        None,
        include_placeholder_listings=True,
        apply_min_realistic_price=False,
        item_query="RTX 3070 Ti",
    )
    assert analysis["valid_count"] == 4
    assert analysis["listings"][0]["listing_type"] == "placeholder_listing"
    assert analysis["listings"][0]["included"] is True
