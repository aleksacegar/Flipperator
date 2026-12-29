from __future__ import annotations

from database.models import ListingInput
from scoring.deals import calculate_profit, evaluate_listing


CONFIG = {
    "currency": {"eur_to_rsd": 117.2},
    "defaults": {"costs_rsd": 600, "min_profit_rsd": 3500, "target_roi_percent": 30},
    "suspicious_words": ["neispravno", "bez garancije", "ne znam da li radi"],
    "categories": [
        {
            "name": "GPUs",
            "keywords": ["rtx", "3070", "graficka"],
            "excluded_keywords": ["kopano", "neispravno"],
            "estimated_resale_price": 52000,
            "minimum_profit_margin": 25,
            "location_preference": "Beograd",
            "allow_broken": False,
            "model_targets": [
                {
                    "name": "RTX 3070 Ti",
                    "keywords": ["rtx 3070 ti", "3070ti"],
                    "excluded_keywords": [],
                    "estimated_resale_price": 65000,
                    "max_buy_price": 39000,
                    "minimum_profit_margin": 25,
                    "allow_broken": False,
                }
            ],
        }
    ],
}


def test_profit_calculation_max_buy_price_example():
    result = calculate_profit(buy_price=100, resale_price=150, costs=5, target_profit=35)
    assert result["expected_profit_rsd"] == 45
    assert result["roi_percent"] == 45
    assert result["recommended_max_offer"] == 110
    assert result["suggested_opening_offer"] == 99


def test_score_calculation_rewards_good_deal():
    listing = ListingInput("RTX 3070 Ti", 36000, location="Beograd", description="Odlicna graficka", date_found="2026-05-10")
    result = evaluate_listing(listing, CONFIG)
    assert result["category"] == "GPUs"
    assert result["model_target"] == "RTX 3070 Ti"
    assert result["expected_profit_rsd"] == 28400
    assert result["score"] >= 70


def test_model_target_overrides_category_prices():
    listing = ListingInput("RTX 3070 Ti", 36000, location="Beograd")
    result = evaluate_listing(listing, CONFIG)
    assert result["estimated_resale_price"] == 65000
    assert result["recommended_max_offer"] == 39000
    assert "model target: RTX 3070 Ti" in result["flagged_reason"]


def test_selected_model_target_overrides_even_without_title_match():
    listing = ListingInput("Apple laptop 14 inch", 120000, category="GPUs", model_target="RTX 3070 Ti")
    result = evaluate_listing(listing, CONFIG)
    assert result["model_target"] == "RTX 3070 Ti"
    assert result["estimated_resale_price"] == 65000


def test_excluded_keyword_penalty():
    clean = ListingInput("RTX 3070 Ti", 36000, location="Beograd")
    risky = ListingInput("RTX 3070 Ti neispravno", 36000, location="Beograd", description="kopano")
    assert evaluate_listing(risky, CONFIG)["score"] < evaluate_listing(clean, CONFIG)["score"]
