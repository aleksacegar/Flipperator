from __future__ import annotations

from datetime import date, datetime
from typing import Any


def text_contains(text: str, words: list[str]) -> list[str]:
    lowered = text.lower()
    return [word for word in words if word.lower() in lowered]


def pick_category(listing: Any, config: dict[str, Any]) -> dict[str, Any] | None:
    if getattr(listing, "category", ""):
        for category in config.get("categories", []):
            if category["name"].lower() == listing.category.lower():
                return category
    text = f"{listing.title} {listing.description}".lower()
    best = None
    best_hits = 0
    for category in config.get("categories", []):
        hits = len(text_contains(text, category.get("keywords", [])))
        if hits > best_hits:
            best = category
            best_hits = hits
    return best


def pick_model_target(listing: Any, category: dict[str, Any]) -> dict[str, Any] | None:
    selected = getattr(listing, "model_target", "")
    if selected:
        for target in category.get("model_targets", []):
            if target.get("name", "").lower() == selected.lower():
                return target
    text = f"{listing.title} {listing.description}".lower()
    best = None
    best_score = 0
    for target in category.get("model_targets", []):
        name = target.get("name", "")
        terms = [name, *target.get("keywords", [])]
        hits = text_contains(text, [term for term in terms if term])
        target_score = len(hits)
        if name and name.lower() in text:
            target_score += 3
        if target_score > best_score:
            best = target
            best_score = target_score
    return best


def target_value(target: dict[str, Any] | None, category: dict[str, Any], key: str, default: Any = None) -> Any:
    if target and target.get(key) not in (None, ""):
        return target[key]
    return category.get(key, default)


def parse_found_date(value: str) -> date | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value[:19], fmt).date()
        except ValueError:
            continue
    return None


def calculate_profit(
    buy_price: float,
    resale_price: float,
    costs: float,
    target_profit: float,
) -> dict[str, float]:
    expected_profit = resale_price - buy_price - costs
    roi = (expected_profit / buy_price * 100) if buy_price > 0 else 0
    recommended_max_offer = max(0, resale_price - target_profit - costs)
    opening_offer = max(0, recommended_max_offer * 0.9)
    return {
        "buy_price": round(buy_price, 2),
        "estimated_resale_price": round(resale_price, 2),
        "estimated_costs": round(costs, 2),
        "expected_profit_rsd": round(expected_profit, 2),
        "roi_percent": round(roi, 2),
        "recommended_max_offer": round(recommended_max_offer, 2),
        "suggested_opening_offer": round(opening_offer, 2),
    }


def evaluate_listing(listing: Any, config: dict[str, Any]) -> dict[str, Any]:
    defaults = config.get("defaults", {})
    currency = config.get("currency", {})
    eur_to_rsd = float(currency.get("eur_to_rsd", 117.2))
    category = pick_category(listing, config) or {}
    model_target = pick_model_target(listing, category) if category else None
    category_name = category.get("name", getattr(listing, "category", "") or "uncategorized")
    resale_price = float(target_value(model_target, category, "estimated_resale_price", listing.price) or listing.price)
    costs = float(defaults.get("costs_rsd", 0))
    min_profit = float(defaults.get("min_profit_rsd", 3500))
    target_roi = float(target_value(model_target, category, "minimum_profit_margin", defaults.get("target_roi_percent", 30)) or defaults.get("target_roi_percent", 30))
    target_profit = max(min_profit, resale_price * (target_roi / 100))
    profit = calculate_profit(float(listing.price), resale_price, costs, target_profit)
    max_buy_price = float(target_value(model_target, category, "max_buy_price", 0) or 0)
    if max_buy_price > 0:
        profit["recommended_max_offer"] = round(min(profit["recommended_max_offer"], max_buy_price), 2)
        profit["suggested_opening_offer"] = round(profit["recommended_max_offer"] * 0.9, 2)

    text = f"{listing.title} {listing.description}".lower()
    target_keywords = model_target.get("keywords", []) if model_target else []
    keyword_hits = text_contains(text, [*category.get("keywords", []), *target_keywords])
    excluded_hits = text_contains(text, [*category.get("excluded_keywords", []), *(model_target.get("excluded_keywords", []) if model_target else [])])
    suspicious_hits = text_contains(text, config.get("suspicious_words", []))
    if target_value(model_target, category, "allow_broken", False):
        suspicious_hits = []

    score = 0
    reasons: list[str] = []

    discount = ((resale_price - float(listing.price)) / resale_price * 100) if resale_price else 0
    if discount >= 45:
        score += 35
    elif discount >= 30:
        score += 28
    elif discount >= 20:
        score += 20
    elif discount >= 10:
        score += 10
    else:
        score -= 10
    reasons.append(f"{discount:.0f}% below estimated resale")

    roi = profit["roi_percent"]
    if roi >= 60:
        score += 25
    elif roi >= 35:
        score += 20
    elif roi >= 20:
        score += 12
    elif roi < 10:
        score -= 8
    reasons.append(f"ROI {roi:.0f}%")

    if profit["expected_profit_rsd"] >= min_profit * 2:
        score += 15
    elif profit["expected_profit_rsd"] >= min_profit:
        score += 10
    elif profit["expected_profit_rsd"] < 0:
        score -= 20
    reasons.append(f"profit {profit['expected_profit_rsd']:.0f} RSD")

    score += min(15, len(keyword_hits) * 5)
    if keyword_hits:
        reasons.append("matched " + ", ".join(keyword_hits[:3]))
    if model_target:
        score += 8
        reasons.append(f"model target: {model_target.get('name')}")

    if category.get("location_preference") and category["location_preference"].lower() in getattr(listing, "location", "").lower():
        score += 8
        reasons.append("preferred location")

    found_date = parse_found_date(getattr(listing, "date_found", ""))
    if found_date:
        age_days = (date.today() - found_date).days
        if age_days <= 2:
            score += 7
            reasons.append("fresh listing")
        elif age_days > 30:
            score -= 5
            reasons.append("older listing")

    if excluded_hits:
        score -= min(30, len(excluded_hits) * 15)
        reasons.append("excluded words: " + ", ".join(excluded_hits))

    if suspicious_hits:
        score -= min(35, len(suspicious_hits) * 12)
        reasons.append("risk words: " + ", ".join(suspicious_hits[:3]))

    score = max(0, min(100, int(round(score))))
    return {
        **profit,
        "expected_profit_eur": round(profit["expected_profit_rsd"] / eur_to_rsd, 2),
        "score": score,
        "category": category_name,
        "model_target": model_target.get("name", "") if model_target else "",
        "flagged_reason": "; ".join(reasons),
    }
