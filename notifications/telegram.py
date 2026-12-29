from __future__ import annotations

from typing import Any

import httpx


def should_alert(result: dict[str, Any], config: dict[str, Any]) -> bool:
    alerts = config.get("alerts", {})
    return (
        result["score"] >= float(alerts.get("score_threshold", 72))
        and result["expected_profit_rsd"] >= float(alerts.get("min_profit_rsd", 3500))
        and result["roi_percent"] >= float(alerts.get("min_roi_percent", 25))
    )


def build_message(listing: Any, result: dict[str, Any]) -> str:
    return "\n".join(
        [
            "🚨 Possible Flip Found",
            "",
            f"Title: {listing['title'] if isinstance(listing, dict) else listing.title}",
            f"Price: {result['buy_price']:.0f} RSD",
            f"Estimated resale: {result['estimated_resale_price']:.0f} RSD",
            f"Expected profit: {result['expected_profit_rsd']:.0f} RSD / {result['expected_profit_eur']:.0f} EUR",
            f"ROI: {result['roi_percent']:.0f}%",
            f"Score: {result['score']}/100",
            f"Platform: {listing['platform'] if isinstance(listing, dict) else listing.platform}",
            f"Model: {result.get('model_target') or 'Auto detected'}",
            f"Location: {listing['location'] if isinstance(listing, dict) else listing.location}",
            f"URL: {listing['url'] if isinstance(listing, dict) else listing.url}",
            f"Suggested opening offer: {result['suggested_opening_offer']:.0f} RSD",
            f"Max buy price: {result['recommended_max_offer']:.0f} RSD",
            f"Reason it was flagged: {result['flagged_reason']}",
        ]
    )


async def send_telegram_alert(listing: Any, result: dict[str, Any], config: dict[str, Any]) -> bool:
    telegram = config.get("telegram", {})
    token = telegram.get("bot_token")
    chat_id = telegram.get("chat_id")
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(url, json={"chat_id": chat_id, "text": build_message(listing, result)})
        response.raise_for_status()
    return True
