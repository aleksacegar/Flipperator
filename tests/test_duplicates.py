from __future__ import annotations

from database.db import delete_listing, get_connection, init_db, upsert_listing
from database.models import ListingInput


CONFIG = {
    "currency": {"eur_to_rsd": 117.2},
    "defaults": {"costs_rsd": 0, "min_profit_rsd": 1000, "target_roi_percent": 25},
    "categories": [{"name": "GPUs", "keywords": ["rtx"], "excluded_keywords": [], "estimated_resale_price": 50000}],
}


def test_duplicate_url_updates_existing_listing(tmp_path):
    db_path = tmp_path / "flip.db"
    init_db(db_path)
    first = ListingInput("RTX 3070", 30000, url="https://example.test/1", platform="KupujemProdajem")
    second = ListingInput("RTX 3070 updated", 29000, url="https://example.test/1", platform="KupujemProdajem")
    first_id, first_created, _ = upsert_listing(first, CONFIG, db_path)
    second_id, second_created, _ = upsert_listing(second, CONFIG, db_path)
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        row = conn.execute("SELECT title, price FROM listings WHERE id = ?", (first_id,)).fetchone()
    assert first_created is True
    assert second_created is False
    assert first_id == second_id
    assert count == 1
    assert row["title"] == "RTX 3070 updated"
    assert row["price"] == 29000


def test_similar_title_duplicate_updates_existing_listing(tmp_path):
    db_path = tmp_path / "flip.db"
    init_db(db_path)
    first = ListingInput("Beyerdynamic DT 770 Pro 80 Ohm", 10500, platform="Facebook Marketplace")
    second = ListingInput("Beyerdynamic DT 770 Pro 80 Ohm slusalice", 10700, platform="Facebook Marketplace")
    upsert_listing(first, CONFIG, db_path)
    _, created, _ = upsert_listing(second, CONFIG, db_path)
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    assert created is False
    assert count == 1


def test_delete_listing_removes_saved_listing(tmp_path):
    db_path = tmp_path / "flip.db"
    init_db(db_path)
    listing_id, _, _ = upsert_listing(ListingInput("RTX 3070", 30000, url="https://example.test/delete"), CONFIG, db_path)
    delete_listing(listing_id, db_path)
    with get_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    assert count == 0
