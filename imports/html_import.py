from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup

from database.models import ListingInput


def listings_from_saved_html(path: str | Path, platform: str = "other") -> list[ListingInput]:
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    listings: list[ListingInput] = []
    cards = soup.select("[data-listing], article, .listing, .ad, .item")
    for card in cards:
        title_node = card.select_one("[data-title], .title, h2, h3, a")
        price_node = card.select_one("[data-price], .price")
        link_node = card.select_one("a[href]")
        if not title_node or not price_node:
            continue
        price = extract_price(price_node.get_text(" ", strip=True))
        if price <= 0:
            continue
        listings.append(
            ListingInput(
                title=title_node.get_text(" ", strip=True),
                price=price,
                url=link_node["href"] if link_node else "",
                platform=platform,
                description=card.get_text(" ", strip=True)[:1000],
            )
        )
    return listings


def extract_price(text: str) -> float:
    cleaned = "".join(char for char in text if char.isdigit() or char in ",.")
    cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0
