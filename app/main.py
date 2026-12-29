from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse, Response
from fastapi.templating import Jinja2Templates
import httpx

from app.config import load_config, save_config
from app.sample_data import seed_samples
from database.db import (
    attach_market_scan_to_listing,
    delete_listing,
    get_listing,
    get_market_scan,
    init_db,
    list_listings,
    list_market_scans,
    mark_alert_sent,
    save_market_scan,
    update_listing_status_notes,
    upsert_listing,
)
from database.models import ListingInput, STATUSES
from imports.csv_import import rows_from_csv
from imports.html_import import listings_from_saved_html
from market.scanner import analyze_market, extract_from_html, report_to_csv_rows
from notifications.telegram import send_telegram_alert, should_alert


ROOT = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(ROOT / "templates"))
app = FastAPI(title="Flip Radar")


@app.on_event("startup")
def startup() -> None:
    init_db()
    load_config()


@app.get("/")
def dashboard(request: Request, category: str = "", platform: str = "", min_score: int = 0):
    config = load_config()
    filters = {"category": category, "platform": platform, "min_score": min_score}
    listings = list_listings(filters)
    hot_deals = [listing for listing in listings if listing["score"] >= config.get("alerts", {}).get("score_threshold", 72)]
    platforms = sorted({listing["platform"] for listing in list_listings() if listing["platform"]})
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "listings": listings,
            "hot_deals": hot_deals[:8],
            "categories": config.get("categories", []),
            "platforms": platforms,
            "statuses": STATUSES,
            "filters": filters,
            "config": config,
            "market_scans": list_market_scans(),
        },
    )


@app.post("/listings")
async def add_listing(
    title: str = Form(...),
    price: float = Form(...),
    url: str = Form(""),
    platform: str = Form("other"),
    location: str = Form(""),
    seller_name: str = Form(""),
    description: str = Form(""),
    image_url: str = Form(""),
    date_found: str = Form(""),
    category: str = Form(""),
    model_target: str = Form(""),
):
    config = load_config()
    listing = ListingInput(title, price, url, platform, location, seller_name, description, image_url, date_found, category, model_target)
    listing_id, created, result = upsert_listing(listing, config)
    if created and should_alert(result, config):
        sent = await send_telegram_alert(listing, result, config)
        if sent:
            mark_alert_sent(listing_id)
    return RedirectResponse("/", status_code=303)


@app.post("/listings/{listing_id}")
def update_listing(listing_id: int, status: str = Form("new"), notes: str = Form("")):
    update_listing_status_notes(listing_id, status, notes)
    return RedirectResponse("/", status_code=303)


@app.post("/listings/{listing_id}/delete")
def remove_listing(listing_id: int):
    delete_listing(listing_id)
    return RedirectResponse("/", status_code=303)


@app.post("/listings/{listing_id}/attach-scan")
def attach_scan(listing_id: int, scan_id: int = Form(...)):
    config = load_config()
    eur_to_rsd = float(config.get("currency", {}).get("eur_to_rsd", 117.0))
    attach_market_scan_to_listing(listing_id, scan_id, eur_to_rsd)
    return RedirectResponse(f"/listings/{listing_id}", status_code=303)


@app.get("/market-scanner")
def market_scanner(request: Request, query: str = "", platform: str = "KupujemProdajem"):
    config = load_config()
    return templates.TemplateResponse(
        "market_scanner.html",
        {
            "request": request,
            "query": query,
            "platform": platform,
            "config": config,
            "analysis": None,
            "message": "",
        },
    )


@app.post("/market-scanner/analyze")
async def analyze_market_scan(
    request: Request,
    item_query: str = Form(...),
    platform: str = Form("KupujemProdajem"),
    public_url: str = Form(""),
    include_suspicious: bool = Form(False),
    include_placeholder_listings: bool = Form(False),
    include_dealer_catalog: bool = Form(False),
    include_broken_parts: bool = Form(False),
    apply_min_realistic_price: bool = Form(False),
    min_valid_price_eur: float = Form(0),
    max_valid_price_eur: float = Form(0),
    target_profit_eur: float = Form(35),
    estimated_costs_eur: float = Form(5),
    desired_roi_percent: float = Form(30),
    target_buy_price_eur: float = Form(0),
    save_report: bool = Form(False),
    notes: str = Form(""),
):
    config = load_config()
    eur_to_rsd = float(config.get("currency", {}).get("eur_to_rsd", 117.0))
    message = ""
    listings = []
    fetched_text, message = await fetch_public_search_url(public_url)
    if fetched_text:
        listings = extract_from_html(fetched_text, eur_to_rsd)

    analysis = analyze_market(
        listings,
        config,
        target_profit_eur,
        estimated_costs_eur,
        desired_roi_percent,
        target_buy_price_eur if target_buy_price_eur > 0 else None,
        include_suspicious,
        include_placeholder_listings,
        include_dealer_catalog,
        include_broken_parts,
        apply_min_realistic_price,
        min_valid_price_eur if min_valid_price_eur > 0 else None,
        max_valid_price_eur if max_valid_price_eur > 0 else None,
        item_query,
    )
    if save_report:
        scan_id = save_market_scan(item_query, platform, analysis, notes)
        return RedirectResponse(f"/market-scans/{scan_id}", status_code=303)
    return templates.TemplateResponse(
        "market_scanner.html",
        {
            "request": request,
            "query": item_query,
            "platform": platform,
            "config": config,
            "analysis": analysis,
            "message": message,
            "form": {
                "public_url": public_url,
                "include_suspicious": include_suspicious,
                "include_placeholder_listings": include_placeholder_listings,
                "include_dealer_catalog": include_dealer_catalog,
                "include_broken_parts": include_broken_parts,
                "apply_min_realistic_price": apply_min_realistic_price,
                "min_valid_price_eur": min_valid_price_eur,
                "max_valid_price_eur": max_valid_price_eur,
                "target_profit_eur": target_profit_eur,
                "estimated_costs_eur": estimated_costs_eur,
                "desired_roi_percent": desired_roi_percent,
                "target_buy_price_eur": target_buy_price_eur,
                "notes": notes,
            },
        },
    )


async def fetch_public_search_url(url: str) -> tuple[str, str]:
    if not url:
        return "", "Paste a public search URL to run a market scan."
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent": "FlipRadarLocal/1.0"}) as client:
            response = await client.get(url)
        if response.status_code in {401, 403, 429}:
            return "", "This page blocks automated access, so it cannot be scanned from a public URL."
        response.raise_for_status()
        return response.text, ""
    except Exception:
        return "", "Could not access that public URL safely. Try a public search results URL that opens without login."


@app.get("/market-scans")
def saved_market_scans(request: Request):
    return templates.TemplateResponse("market_scans.html", {"request": request, "scans": list_market_scans()})


@app.get("/market-scans/{scan_id}")
def market_scan_detail(request: Request, scan_id: int):
    scan, listings = get_market_scan(scan_id)
    return templates.TemplateResponse("market_scan_detail.html", {"request": request, "scan": scan, "listings": listings})


@app.get("/market-scans/{scan_id}/export.csv")
def export_market_scan(scan_id: int):
    import json

    scan, _ = get_market_scan(scan_id)
    if not scan:
        return Response("scan not found", status_code=404)
    analysis = json.loads(scan["analysis_json"])
    csv_text = report_to_csv_rows(scan["item_query"], scan["platform"], analysis)
    return Response(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="market-scan-{scan_id}.csv"'},
    )


@app.post("/settings/categories/{category_index}")
def update_category_settings(
    category_index: int,
    keywords: str = Form(""),
    excluded_keywords: str = Form(""),
    location_preference: str = Form(""),
    condition_notes: str = Form(""),
    allow_broken: bool = Form(False),
):
    config = load_config()
    categories = config.setdefault("categories", [])
    if 0 <= category_index < len(categories):
        category = categories[category_index]
        category["keywords"] = split_words(keywords)
        category["excluded_keywords"] = split_words(excluded_keywords)
        category["location_preference"] = location_preference.strip()
        category["condition_notes"] = condition_notes.strip()
        category["allow_broken"] = allow_broken
        save_config(config)
    return RedirectResponse("/#watchlist-settings", status_code=303)


@app.post("/settings/categories/{category_index}/models")
def add_model_target(
    category_index: int,
    name: str = Form(...),
    keywords: str = Form(""),
    excluded_keywords: str = Form(""),
    min_price: float = Form(0),
    max_buy_price: float = Form(0),
    estimated_resale_price: float = Form(0),
    minimum_profit_margin: float = Form(0),
    allow_broken: bool = Form(False),
):
    config = load_config()
    categories = config.setdefault("categories", [])
    if 0 <= category_index < len(categories):
        target = model_target_from_form(
            name,
            keywords,
            excluded_keywords,
            min_price,
            max_buy_price,
            estimated_resale_price,
            minimum_profit_margin,
            allow_broken,
        )
        categories[category_index].setdefault("model_targets", []).append(target)
        save_config(config)
    return RedirectResponse("/#watchlist-settings", status_code=303)


@app.post("/settings/categories/{category_index}/models/{model_index}")
def update_model_target(
    category_index: int,
    model_index: int,
    name: str = Form(...),
    keywords: str = Form(""),
    excluded_keywords: str = Form(""),
    min_price: float = Form(0),
    max_buy_price: float = Form(0),
    estimated_resale_price: float = Form(0),
    minimum_profit_margin: float = Form(0),
    allow_broken: bool = Form(False),
):
    config = load_config()
    categories = config.setdefault("categories", [])
    if 0 <= category_index < len(categories):
        targets = categories[category_index].setdefault("model_targets", [])
        if 0 <= model_index < len(targets):
            targets[model_index] = model_target_from_form(
                name,
                keywords,
                excluded_keywords,
                min_price,
                max_buy_price,
                estimated_resale_price,
                minimum_profit_margin,
                allow_broken,
            )
            save_config(config)
    return RedirectResponse("/#watchlist-settings", status_code=303)


@app.post("/settings/categories/{category_index}/models/{model_index}/delete")
def delete_model_target(category_index: int, model_index: int):
    config = load_config()
    categories = config.setdefault("categories", [])
    if 0 <= category_index < len(categories):
        targets = categories[category_index].setdefault("model_targets", [])
        if 0 <= model_index < len(targets):
            targets.pop(model_index)
            save_config(config)
    return RedirectResponse("/#watchlist-settings", status_code=303)


def model_target_from_form(
    name: str,
    keywords: str,
    excluded_keywords: str,
    min_price: float,
    max_buy_price: float,
    estimated_resale_price: float,
    minimum_profit_margin: float,
    allow_broken: bool,
) -> dict:
    return {
        "name": name.strip(),
        "keywords": split_words(keywords),
        "excluded_keywords": split_words(excluded_keywords),
        "min_price": min_price,
        "max_buy_price": max_buy_price,
        "estimated_resale_price": estimated_resale_price,
        "minimum_profit_margin": minimum_profit_margin,
        "allow_broken": allow_broken,
    }


def split_words(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@app.post("/imports/csv")
async def import_csv(file: UploadFile = File(...)):
    config = load_config()
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        for listing in rows_from_csv(tmp_path):
            listing_id, created, result = upsert_listing(listing, config)
            if created and config.get("defaults", {}).get("alert_on_import", False) and should_alert(result, config):
                sent = await send_telegram_alert(listing, result, config)
                if sent:
                    mark_alert_sent(listing_id)
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    return RedirectResponse("/", status_code=303)


@app.post("/imports/html")
async def import_html(platform: str = Form("other"), file: UploadFile = File(...)):
    config = load_config()
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        for listing in listings_from_saved_html(tmp_path, platform):
            upsert_listing(listing, config)
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    return RedirectResponse("/", status_code=303)


@app.post("/seed")
def seed():
    config = load_config()
    seed_samples(config)
    return RedirectResponse("/", status_code=303)


@app.get("/listings/{listing_id}")
def listing_detail(request: Request, listing_id: int):
    listing = get_listing(listing_id)
    return templates.TemplateResponse(
        "detail.html",
        {"request": request, "listing": listing, "statuses": STATUSES, "market_scans": list_market_scans()},
    )
