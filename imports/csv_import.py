from __future__ import annotations

import csv
from pathlib import Path

from database.models import ListingInput


def rows_from_csv(path: str | Path) -> list[ListingInput]:
    listings: list[ListingInput] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            listings.append(
                ListingInput(
                    title=row.get("title", "").strip(),
                    price=float(row.get("price") or 0),
                    url=row.get("url", "").strip(),
                    platform=row.get("platform", "other").strip() or "other",
                    location=row.get("location", "").strip(),
                    seller_name=row.get("seller_name", "").strip(),
                    description=row.get("description", "").strip(),
                    image_url=row.get("image_url", "").strip(),
                    date_found=row.get("date_found", "").strip(),
                    category=row.get("category", "").strip(),
                    model_target=row.get("model_target", "").strip(),
                )
            )
    return [listing for listing in listings if listing.title and listing.price > 0]
