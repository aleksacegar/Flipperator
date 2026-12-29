from __future__ import annotations

from database.db import upsert_listing
from database.models import ListingInput


SAMPLES = [
    ListingInput("RTX 3070 Ti Asus TUF 8GB", 36000, "sample://rtx-3070-ti", "KupujemProdajem", "Beograd", "Milan", "Radi odlicno, nije kopano.", "", "2026-05-10"),
    ListingInput("Beyerdynamic DT 770 Pro 80 Ohm", 10500, "sample://beyerdynamic-dt770", "Facebook Marketplace", "Beograd", "Ana", "Ocuvane slusalice, kutija.", "", "2026-05-09"),
    ListingInput("Rode NT1 mikrofon komplet", 14500, "sample://rode-nt1", "KupujemProdajem", "Novi Sad", "Studio", "Mikrofon, shock mount, kabl.", "", "2026-05-08"),
    ListingInput("Nintendo DSi crni sa punjacem", 5200, "sample://nintendo-dsi", "other", "Beograd", "Jovan", "Ispravan, ekran bez ogrebotina.", "", "2026-05-10"),
    ListingInput("Sony A7 III body", 108000, "sample://sony-a7iii", "KupujemProdajem", "Beograd", "Marko", "Shutter 42k, dve baterije.", "", "2026-05-07"),
    ListingInput("Tom Ford Oud Wood decants 10ml lot", 4500, "sample://fragrance-decants", "Facebook Marketplace", "Beograd", "Nina", "Original decant set.", "", "2026-05-10"),
]


def seed_samples(config: dict) -> int:
    count = 0
    for sample in SAMPLES:
        _, created, _ = upsert_listing(sample, config)
        if created:
            count += 1
    return count
