from __future__ import annotations

import csv
import io
import re
import statistics
from dataclasses import dataclass, asdict
from typing import Any

from bs4 import BeautifulSoup


DEFAULT_SUSPICIOUS_WORDS = [
    "neispravno",
    "oštećeno",
    "osteceno",
    "pokvareno",
    "delovi",
    "ne radi",
    "za delove",
    "bez garancije",
    "hitno",
]

DEFAULT_PLACEHOLDER_PHRASES = [
    "više modela",
    "vise modela",
    "razni modeli",
    "sve cene",
    "cene u opisu",
    "cena u opisu",
    "cena po dogovoru",
    "dogovor",
    "pitajte za cenu",
    "lager",
    "ponuda",
    "dostupno više",
    "dostupno vise",
    "od 20e",
    "od 30e",
    "već od",
    "vec od",
]

DEFAULT_DEALER_PHRASES = ["lager", "ponuda", "dostupno", "cenovnik", "uvoz", "prodavnica"]
DEFAULT_BROKEN_PHRASES = ["neispravno", "oštećeno", "osteceno", "pokvareno", "ne radi", "za delove", "delovi"]
DEFAULT_GPU_MODELS = [
    "2060", "2070", "2080", "3060", "3070", "3080", "3090", "4060", "4070", "4080", "4090",
    "5060", "5070", "5080", "5090", "1060", "1070", "1080", "1660", "580", "590", "5600",
    "5700", "6600", "6700", "6800", "6900", "7600", "7700", "7800", "7900",
]

PRICE_RE = re.compile(
    r"(?P<amount>\d{1,3}(?:[.\s]\d{3})*(?:,\d+)?|\d+(?:,\d+)?)\s*(?P<currency>rsd|din|dinara|eur|€)",
    re.IGNORECASE,
)


@dataclass
class MarketListing:
    title: str
    original_price: str
    currency: str
    price_rsd: float
    price_eur: float
    location: str = ""
    url: str = ""
    description: str = ""
    included: bool = True
    exclusion_reason: str = ""
    listing_type: str = "normal_listing"


def extract_price(text: str, eur_to_rsd: float) -> tuple[str, str, float, float] | None:
    match = PRICE_RE.search(text)
    if not match:
        return None
    raw_amount = match.group("amount")
    currency = match.group("currency").upper().replace("DINARA", "RSD").replace("DIN", "RSD").replace("€", "EUR")
    amount = float(raw_amount.replace(".", "").replace(" ", "").replace(",", "."))
    if currency == "EUR":
        return f"{raw_amount} EUR", "EUR", round(amount * eur_to_rsd, 2), round(amount, 2)
    return f"{raw_amount} RSD", "RSD", round(amount, 2), round(amount / eur_to_rsd, 2)


def extract_from_text(text: str, eur_to_rsd: float) -> list[MarketListing]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    if len(blocks) <= 1:
        blocks = split_messy_lines(text)
    listings: list[MarketListing] = []
    for block in blocks:
        price = extract_price(block, eur_to_rsd)
        if not price:
            continue
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        title = pick_title(lines)
        location = pick_location(lines)
        original_price, currency, price_rsd, price_eur = price
        listings.append(
            MarketListing(
                title=title or "Untitled listing",
                original_price=original_price,
                currency=currency,
                price_rsd=price_rsd,
                price_eur=price_eur,
                location=location,
                description=block[:300],
            )
        )
    return listings


def split_messy_lines(text: str) -> list[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    blocks: list[str] = []
    current: list[str] = []
    for line in lines:
        current.append(line)
        if PRICE_RE.search(line) and len(current) >= 2:
            blocks.append("\n".join(current))
            current = []
    if current:
        blocks.append("\n".join(current))
    return blocks


def pick_title(lines: list[str]) -> str:
    for line in lines:
        lowered = line.lower()
        if PRICE_RE.search(line) or lowered.startswith("cena:"):
            continue
        if len(line) <= 2:
            continue
        return line
    return ""


def pick_location(lines: list[str]) -> str:
    for line in reversed(lines):
        if not PRICE_RE.search(line) and len(line.split()) <= 4 and line != pick_title(lines):
            return line
    return ""


def extract_from_csv_bytes(content: bytes, eur_to_rsd: float) -> list[MarketListing]:
    text = content.decode("utf-8-sig")
    listings: list[MarketListing] = []
    for row in csv.DictReader(io.StringIO(text)):
        title = (row.get("title") or row.get("name") or "").strip()
        price_text = (row.get("price") or row.get("original_price") or "").strip()
        currency = (row.get("currency") or "").strip()
        if currency and currency.lower() not in price_text.lower():
            price_text = f"{price_text} {currency}"
        price = extract_price(price_text, eur_to_rsd)
        if not title or not price:
            continue
        original_price, normalized_currency, price_rsd, price_eur = price
        listings.append(
            MarketListing(
                title=title,
                original_price=original_price,
                currency=normalized_currency,
                price_rsd=price_rsd,
                price_eur=price_eur,
                location=(row.get("location") or "").strip(),
                url=(row.get("url") or "").strip(),
                description=(row.get("description") or "").strip()[:300],
            )
        )
    return listings


def extract_from_html(content: str, eur_to_rsd: float) -> list[MarketListing]:
    soup = BeautifulSoup(content, "html.parser")
    cards = soup.select("[data-listing], article, .listing, .ad, .item, li")
    listings: list[MarketListing] = []
    for card in cards:
        text = card.get_text("\n", strip=True)
        price = extract_price(text, eur_to_rsd)
        if not price:
            continue
        title_node = card.select_one("[data-title], .title, h2, h3, a")
        link_node = card.select_one("a[href]")
        original_price, currency, price_rsd, price_eur = price
        listings.append(
            MarketListing(
                title=title_node.get_text(" ", strip=True) if title_node else pick_title(text.splitlines()),
                original_price=original_price,
                currency=currency,
                price_rsd=price_rsd,
                price_eur=price_eur,
                url=link_node["href"] if link_node else "",
                description=text[:300],
            )
        )
    return listings


def analyze_market(
    listings: list[MarketListing],
    config: dict[str, Any],
    target_profit_eur: float,
    estimated_costs_eur: float,
    desired_roi_percent: float,
    target_buy_price_eur: float | None,
    include_suspicious: bool = False,
    include_placeholder_listings: bool = False,
    include_dealer_catalog: bool = False,
    include_broken_parts: bool = False,
    apply_min_realistic_price: bool = True,
    min_valid_price_eur: float | None = None,
    max_valid_price_eur: float | None = None,
    item_query: str = "",
) -> dict[str, Any]:
    eur_to_rsd = float(config.get("currency", {}).get("eur_to_rsd", 117.0))
    suspicious_words = config.get("suspicious_words") or DEFAULT_SUSPICIOUS_WORDS
    scanner_config = config.get("market_scanner", {})
    category_key = infer_market_category(item_query, listings, scanner_config)
    classify_listings(listings, scanner_config, category_key)
    cleaned = apply_market_filters(
        listings,
        suspicious_words,
        scanner_config,
        category_key,
        include_suspicious,
        include_placeholder_listings,
        include_dealer_catalog,
        include_broken_parts,
        apply_min_realistic_price,
        min_valid_price_eur,
        max_valid_price_eur,
    )
    mark_duplicates(cleaned)
    mark_outliers(cleaned, keep_placeholder_listings=include_placeholder_listings)
    valid = [listing for listing in cleaned if listing.included]
    prices = [listing.price_eur for listing in valid]
    stats = calculate_stats(prices, target_profit_eur, estimated_costs_eur, desired_roi_percent, target_buy_price_eur)
    stats["eur_to_rsd"] = eur_to_rsd
    stats["valid_count"] = len(valid)
    stats["total_count"] = len(cleaned)
    stats["category_key"] = category_key
    stats["placeholder_excluded_count"] = count_excluded(cleaned, "placeholder_listing")
    stats["dealer_excluded_count"] = count_excluded(cleaned, "dealer_catalog")
    stats["broken_excluded_count"] = count_excluded(cleaned, "broken_or_parts")
    stats["outlier_excluded_count"] = len([listing for listing in cleaned if listing.exclusion_reason == "Price outlier"])
    stats["listings"] = [asdict(listing) for listing in cleaned]
    return stats


def classify_listings(listings: list[MarketListing], scanner_config: dict[str, Any], category_key: str) -> None:
    for listing in listings:
        text = f"{listing.title} {listing.description}".lower()
        if contains_any(text, scanner_config.get("broken_phrases", DEFAULT_BROKEN_PHRASES)):
            listing.listing_type = "broken_or_parts"
        elif is_dealer_catalog(text, scanner_config):
            listing.listing_type = "dealer_catalog"
        elif is_placeholder_listing(listing, scanner_config, category_key):
            listing.listing_type = "placeholder_listing"
        else:
            listing.listing_type = "normal_listing"


def apply_market_filters(
    listings: list[MarketListing],
    suspicious_words: list[str],
    scanner_config: dict[str, Any],
    category_key: str,
    include_suspicious: bool,
    include_placeholder_listings: bool,
    include_dealer_catalog: bool,
    include_broken_parts: bool,
    apply_min_realistic_price: bool,
    min_valid_price_eur: float | None,
    max_valid_price_eur: float | None,
) -> list[MarketListing]:
    for listing in listings:
        if min_valid_price_eur and listing.price_eur < min_valid_price_eur:
            exclude_listing(listing, "Below minimum valid price")
            continue
        if max_valid_price_eur and listing.price_eur > max_valid_price_eur:
            exclude_listing(listing, "Above maximum valid price")
            continue
        if listing.listing_type == "placeholder_listing" and not include_placeholder_listings:
            exclude_listing(listing, "Possible multi-model / placeholder price listing")
            continue
        if listing.listing_type == "dealer_catalog" and not include_dealer_catalog:
            exclude_listing(listing, "Dealer catalog listing")
            continue
        if listing.listing_type == "broken_or_parts" and not include_broken_parts:
            exclude_listing(listing, "Broken/parts listing")
            continue
        if apply_min_realistic_price and listing.listing_type != "broken_or_parts":
            threshold = category_rule(scanner_config, category_key).get("min_realistic_price_eur")
            placeholder_threshold = category_rule(scanner_config, category_key).get("placeholder_price_threshold_eur")
            floor = float(placeholder_threshold or threshold or 0)
            if floor > 0 and listing.price_eur < floor:
                listing.listing_type = "placeholder_listing"
                exclude_listing(listing, "Possible multi-model / placeholder price listing")
                continue
        text = f"{listing.title} {listing.description}".lower()
        hits = [word for word in suspicious_words if word.lower() in text]
        if hits and not include_suspicious:
            exclude_listing(listing, "Suspicious words: " + ", ".join(hits[:3]))
    return listings


def exclude_listing(listing: MarketListing, reason: str) -> None:
    listing.included = False
    listing.exclusion_reason = reason


def count_excluded(listings: list[MarketListing], listing_type: str) -> int:
    return len([listing for listing in listings if not listing.included and listing.listing_type == listing_type])


def infer_market_category(item_query: str, listings: list[MarketListing], scanner_config: dict[str, Any]) -> str:
    text = " ".join([item_query, *(listing.title for listing in listings[:5])]).lower()
    if any(term in text for term in ["rtx", "gtx", "radeon", " rx ", "gpu", "grafič", "grafic"]):
        return "GPUs"
    return scanner_config.get("default_category", "default")


def category_rule(scanner_config: dict[str, Any], category_key: str) -> dict[str, Any]:
    rules = scanner_config.get("category_rules", {})
    return rules.get(category_key, rules.get("default", {}))


def contains_any(text: str, phrases: list[str]) -> bool:
    return any(phrase.lower() in text for phrase in phrases)


def is_dealer_catalog(text: str, scanner_config: dict[str, Any]) -> bool:
    return contains_any(text, scanner_config.get("dealer_phrases", DEFAULT_DEALER_PHRASES))


def is_placeholder_listing(listing: MarketListing, scanner_config: dict[str, Any], category_key: str) -> bool:
    text = f"{listing.title} {listing.description}".lower()
    if contains_any(text, scanner_config.get("placeholder_phrases", DEFAULT_PLACEHOLDER_PHRASES)):
        return True
    if re.search(r"\bod\s+\d+\s*(e|eur|€)\b", text):
        return True
    if category_key == "GPUs":
        models = extract_gpu_models(listing.title, scanner_config)
        if len(models) >= int(category_rule(scanner_config, category_key).get("multi_model_count_threshold", 3)):
            return True
        has_nvidia = any(term in text for term in ["rtx", "gtx", "nvidia"])
        has_amd = any(term in text for term in ["radeon", " rx", "amd"])
        if has_nvidia and has_amd and len(models) >= 2:
            return True
    slash_chunks = re.findall(r"\b(?:\d{3,4}\s*/\s*){2,}\d{3,4}\b", text)
    return bool(slash_chunks)


def extract_gpu_models(title: str, scanner_config: dict[str, Any] | None = None) -> set[str]:
    scanner_config = scanner_config or {}
    configured = scanner_config.get("gpu_model_numbers", DEFAULT_GPU_MODELS)
    allowed = {str(model) for model in configured}
    found = set()
    for model in re.findall(r"\b(?:rtx|gtx|rx)?\s*(\d{3,4})(?:\s*xt|ti|super)?\b", title.lower()):
        if model in allowed:
            found.add(model)
    return found


def mark_duplicates(listings: list[MarketListing]) -> None:
    seen: list[MarketListing] = []
    for listing in listings:
        duplicate = any(
            round(existing.price_rsd) == round(listing.price_rsd)
            and title_similarity(existing.title, listing.title) >= 0.72
            for existing in seen
        )
        if duplicate and listing.included:
            listing.included = False
            listing.exclusion_reason = "Duplicate title and price"
        seen.append(listing)


def mark_outliers(listings: list[MarketListing], keep_placeholder_listings: bool = False) -> None:
    included = [listing for listing in listings if listing.included]
    prices = sorted(listing.price_eur for listing in included)
    if len(prices) < 4:
        return
    q1 = percentile(prices, 25)
    q3 = percentile(prices, 75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    for listing in included:
        if keep_placeholder_listings and listing.listing_type == "placeholder_listing":
            continue
        if listing.price_eur < lower or listing.price_eur > upper:
            listing.included = False
            listing.exclusion_reason = "Price outlier"


def calculate_stats(
    prices_eur: list[float],
    target_profit_eur: float,
    estimated_costs_eur: float,
    desired_roi_percent: float,
    target_buy_price_eur: float | None,
) -> dict[str, Any]:
    if not prices_eur:
        return empty_stats(target_profit_eur, estimated_costs_eur, target_buy_price_eur)
    average = statistics.mean(prices_eur)
    median = statistics.median(prices_eur)
    minimum = min(prices_eur)
    maximum = max(prices_eur)

    # Core flipping formulas. Tweak these multipliers to make the scanner more conservative or aggressive.
    fair_market_price = median
    conservative_resale_price = fair_market_price * 0.90
    aggressive_resale_price = fair_market_price * 1.05
    recommended_max_buy_price = conservative_resale_price - target_profit_eur - estimated_costs_eur
    opening_offer = recommended_max_buy_price * 0.85

    buy_price = target_buy_price_eur if target_buy_price_eur and target_buy_price_eur > 0 else recommended_max_buy_price
    expected_profit = conservative_resale_price - buy_price - estimated_costs_eur
    expected_roi = (expected_profit / buy_price * 100) if buy_price and buy_price > 0 else 0
    verdict = choose_verdict(len(prices_eur), minimum, maximum, fair_market_price, expected_profit, expected_roi, desired_roi_percent)
    return {
        "average_price_eur": round(average, 2),
        "median_price_eur": round(median, 2),
        "min_price_eur": round(minimum, 2),
        "max_price_eur": round(maximum, 2),
        "fair_market_price_eur": round(fair_market_price, 2),
        "conservative_resale_price_eur": round(conservative_resale_price, 2),
        "aggressive_resale_price_eur": round(aggressive_resale_price, 2),
        "recommended_max_buy_price_eur": round(max(0, recommended_max_buy_price), 2),
        "opening_offer_eur": round(max(0, opening_offer), 2),
        "target_buy_price_eur": round(buy_price, 2) if buy_price else 0,
        "expected_profit_eur": round(expected_profit, 2),
        "expected_roi_percent": round(expected_roi, 2),
        "target_profit_eur": round(target_profit_eur, 2),
        "estimated_costs_eur": round(estimated_costs_eur, 2),
        "desired_roi_percent": round(desired_roi_percent, 2),
        "verdict": verdict,
    }


def choose_verdict(count: int, minimum: float, maximum: float, fair: float, profit: float, roi: float, desired_roi: float) -> str:
    if count < 3:
        return "Not enough data"
    if fair > 0 and maximum / fair > 1.7:
        return "Market is too inconsistent"
    if profit <= 0:
        return "Too expensive"
    if roi >= desired_roi + 15:
        return "Strong flip opportunity"
    if roi >= desired_roi:
        return "Possible flip, negotiate hard"
    return "Too expensive"


def empty_stats(target_profit_eur: float, estimated_costs_eur: float, target_buy_price_eur: float | None) -> dict[str, Any]:
    return {
        "average_price_eur": 0,
        "median_price_eur": 0,
        "min_price_eur": 0,
        "max_price_eur": 0,
        "fair_market_price_eur": 0,
        "conservative_resale_price_eur": 0,
        "aggressive_resale_price_eur": 0,
        "recommended_max_buy_price_eur": 0,
        "opening_offer_eur": 0,
        "target_buy_price_eur": target_buy_price_eur or 0,
        "expected_profit_eur": 0,
        "expected_roi_percent": 0,
        "target_profit_eur": target_profit_eur,
        "estimated_costs_eur": estimated_costs_eur,
        "desired_roi_percent": 0,
        "verdict": "Not enough data",
    }


def percentile(values: list[float], percent: float) -> float:
    if not values:
        return 0
    index = (len(values) - 1) * percent / 100
    lower = int(index)
    upper = min(lower + 1, len(values) - 1)
    weight = index - lower
    return values[lower] * (1 - weight) + values[upper] * weight


def normalize_title(title: str) -> str:
    words = re.findall(r"[a-z0-9šđčćž]+", title.lower())
    return " ".join(words)


def title_similarity(left: str, right: str) -> float:
    left_words = set(normalize_title(left).split())
    right_words = set(normalize_title(right).split())
    if not left_words or not right_words:
        return 0
    return len(left_words & right_words) / len(left_words | right_words)


def report_to_csv_rows(item_query: str, platform: str, analysis: dict[str, Any]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["item_query", item_query])
    writer.writerow(["platform", platform])
    writer.writerow(["median_price_eur", analysis.get("median_price_eur", 0)])
    writer.writerow(["average_price_eur", analysis.get("average_price_eur", 0)])
    writer.writerow(["recommended_max_buy_price_eur", analysis.get("recommended_max_buy_price_eur", 0)])
    writer.writerow([])
    writer.writerow(["title", "listing_type", "original_price", "price_eur", "price_rsd", "location", "included_in_average", "reason", "url"])
    for listing in analysis.get("listings", []):
        writer.writerow(
            [
                listing["title"],
                listing.get("listing_type", "unknown"),
                listing["original_price"],
                listing["price_eur"],
                listing["price_rsd"],
                listing.get("location", ""),
                "yes" if listing["included"] else "no",
                listing.get("exclusion_reason", ""),
                listing.get("url", ""),
            ]
        )
    return output.getvalue()
