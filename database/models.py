from __future__ import annotations

from dataclasses import dataclass


STATUSES = ("new", "contacted", "negotiating", "bought", "skipped", "sold")


@dataclass
class ListingInput:
    title: str
    price: float
    url: str = ""
    platform: str = "other"
    location: str = ""
    seller_name: str = ""
    description: str = ""
    image_url: str = ""
    date_found: str = ""
    category: str = ""
    model_target: str = ""
    status: str = "new"
    notes: str = ""
