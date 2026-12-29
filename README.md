# Flipperator v1.0.0

Flipperator is a local app for comparing marketplace prices and estimating resale profit in RSD and EUR. The dashboard is called **Flip Radar**. Add listings manually, import a CSV or saved HTML file, or research an item with the Market Price Scanner.

## Getting started

Use Python 3.11 or 3.12 for a new installation. From a terminal, run

```bash
git clone https://github.com/aleksacegar/Flipperator.git
cd Flipperator
```

Follow the setup steps for your operating system below. On first launch, the app creates `config.yaml` from `config.example.yaml` and initializes `flip_radar.db`. Both stay local. Open the dashboard and choose **Load sample listings** to try it. The example prices are illustrative.

## What it does

- Stores listings in SQLite.
- Scores deals from 0 to 100 using editable rules in `scoring/deals.py`.
- Calculates expected profit, ROI, max buy price, and a suggested opening offer.
- Avoids duplicate alerts by URL and similar title matching.
- Sends Telegram alerts when score, profit, and ROI thresholds are met.
- Provides a simple FastAPI dashboard for listings, filters, hot deals, notes, and status tracking.
- Keeps watchlist categories in `config.yaml`.

## Project layout

```text
app/              FastAPI app, config loading, sample data
database/         SQLite setup, listing upsert, duplicate detection
scoring/          Profit and deal score formulas
market/           Market Price Scanner extraction and valuation logic
notifications/    Telegram alert formatting and delivery
imports/          CSV and saved HTML import helpers
templates/        Jinja dashboard pages
tests/            Basic pytest coverage
data/             Example CSV listings
```

## Setup on Mac

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## Setup on Windows

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## Telegram alerts

1. Create a Telegram bot with BotFather.
2. Put the token in `config.yaml` under `telegram.bot_token`.
3. Put your chat ID under `telegram.chat_id`.
4. Tune alert thresholds:

```yaml
alerts:
  score_threshold: 72
  min_profit_rsd: 3500
  min_roi_percent: 25
```

Alerts are sent only for newly created manual listings by default. CSV alerts are disabled by `defaults.alert_on_import: false` so a large import does not surprise you.

## CSV format

Use the columns in `data/sample_listings.csv`:

```text
title,price,url,platform,location,seller_name,description,image_url,date_found,category,model_target
```

`category` and `model_target` can be blank. Flip Radar will try to detect the category and exact model from keywords.

## Saved HTML import

The saved HTML importer is deliberately conservative and generic. It looks for common listing card shapes such as `article`, `.listing`, `.ad`, `.item`, or `[data-listing]`, then extracts a title, price, and link if present. For a specific site export, extend `imports/html_import.py` with selectors for your saved file.

## Market Price Scanner

Open `http://127.0.0.1:8000/market-scanner`.

Paste a trusted public search results URL that permits automated access without login. The scanner reads listing cards from the returned HTML. Pages that load results with JavaScript or show a login or CAPTCHA may return no usable listings. Check the included rows before relying on an estimate. Asking prices can differ from final sale prices.

The scanner normalizes RSD and EUR using `currency.eur_to_rsd` from `config.yaml`, excludes suspicious listings unless you opt in, removes duplicate title/price matches, filters extreme outliers, and calculates:

- average and median market price
- min and max price
- conservative and aggressive resale estimate
- recommended max buy price
- opening offer
- expected profit and ROI
- flip verdict

The formulas are in `market/scanner.py`. The main defaults are:

```text
fair_market_price = median price after filtering
conservative_resale_price = fair_market_price * 0.90
aggressive_resale_price = fair_market_price * 1.05
recommended_max_buy_price = conservative_resale_price - target_profit - estimated_costs
opening_offer = recommended_max_buy_price * 0.85
```

You can save a scan as a report, view it under `Saved Market Scans`, export it as CSV, and attach it to an existing listing to update that listing's estimated resale price.

The scanner also filters marketplace placeholder/catalog listings by default. For GPUs it detects titles with many model numbers, slash-separated model lists such as `3060/3070/3080/3090`, mixed Nvidia/AMD families, phrases like `cena u opisu`, `više modela`, `lager`, and unrealistic low prices. Tune these rules in `config.yaml` under `market_scanner`, including `min_realistic_price_eur`, `placeholder_price_threshold_eur`, and `multi_model_count_threshold`.

## Editing watchlists

Edit `config.yaml`:

- `keywords`: words that identify a category.
- `excluded_keywords`: words that usually disqualify a listing.
- `location_preference`: adds a small score bonus.
- `allow_broken`: disables suspicious broken-item penalties when true.
- `model_targets`: exact models inside a category. Put prices here: each model has its own keywords, max buy price, resale estimate, and margin.

## Scoring overview

The formula in `scoring/deals.py` considers:

- Discount versus estimated resale price.
- Expected profit in RSD and EUR.
- ROI percentage.
- Keyword matches.
- Excluded words.
- Preferred location.
- Listing age.
- Suspicious phrases such as `neispravno`, `oštećeno`, and `bez garancije`.

The formula is written as straightforward Python so you can adjust weights without hunting through the app.

## Tests

```bash
python -m pytest
```

Covered basics:

- Profit calculation.
- Score calculation.
- Duplicate detection.
- Excluded keyword penalty.
- Market scanner price extraction, currency conversion, outlier filtering, duplicate filtering, max buy math, and suspicious-word exclusion.

## Safe-use note

Run the dashboard on localhost. It has no user authentication. Use only trusted files and public URLs. The scanner follows redirects and stops on access errors. Respect platform terms, rate limits and login boundaries. Keep your Telegram credentials in the ignored local config file.
