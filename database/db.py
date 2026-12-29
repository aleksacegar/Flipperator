from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

from database.models import ListingInput, STATUSES
from scoring.deals import evaluate_listing


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("FLIP_RADAR_DB", ROOT / "flip_radar.db"))


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                normalized_title TEXT NOT NULL,
                price REAL NOT NULL,
                url TEXT,
                platform TEXT NOT NULL DEFAULT 'other',
                location TEXT,
                seller_name TEXT,
                description TEXT,
                image_url TEXT,
                date_found TEXT,
                category TEXT,
                model_target TEXT,
                market_scan_id INTEGER,
                status TEXT NOT NULL DEFAULT 'new',
                notes TEXT,
                score INTEGER NOT NULL DEFAULT 0,
                expected_profit_rsd REAL NOT NULL DEFAULT 0,
                expected_profit_eur REAL NOT NULL DEFAULT 0,
                roi_percent REAL NOT NULL DEFAULT 0,
                estimated_resale_price REAL NOT NULL DEFAULT 0,
                estimated_costs REAL NOT NULL DEFAULT 0,
                recommended_max_offer REAL NOT NULL DEFAULT 0,
                suggested_opening_offer REAL NOT NULL DEFAULT 0,
                flagged_reason TEXT,
                alert_sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_listings_url ON listings(url) WHERE url IS NOT NULL AND url != ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_title ON listings(normalized_title)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_score ON listings(score)")
        ensure_column(conn, "listings", "model_target", "TEXT")
        ensure_column(conn, "listings", "market_scan_id", "INTEGER")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS market_scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_query TEXT NOT NULL,
                platform TEXT NOT NULL,
                notes TEXT,
                total_count INTEGER NOT NULL DEFAULT 0,
                valid_count INTEGER NOT NULL DEFAULT 0,
                median_price_eur REAL NOT NULL DEFAULT 0,
                average_price_eur REAL NOT NULL DEFAULT 0,
                recommended_max_buy_price_eur REAL NOT NULL DEFAULT 0,
                opening_offer_eur REAL NOT NULL DEFAULT 0,
                verdict TEXT,
                analysis_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS market_scan_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                original_price TEXT,
                currency TEXT,
                price_rsd REAL NOT NULL DEFAULT 0,
                price_eur REAL NOT NULL DEFAULT 0,
                location TEXT,
                url TEXT,
                description TEXT,
                included INTEGER NOT NULL DEFAULT 1,
                listing_type TEXT NOT NULL DEFAULT 'normal_listing',
                exclusion_reason TEXT,
                FOREIGN KEY(scan_id) REFERENCES market_scans(id) ON DELETE CASCADE
            )
            """
        )
        ensure_column(conn, "market_scan_listings", "listing_type", "TEXT NOT NULL DEFAULT 'normal_listing'")


def ensure_column(conn: sqlite3.Connection, table: str, column: str, column_type: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")


def normalize_title(title: str) -> str:
    return " ".join(title.lower().strip().split())


def title_similarity(a: str, b: str) -> float:
    left = set(normalize_title(a).split())
    right = set(normalize_title(b).split())
    if not left or not right:
        return 0
    return len(left & right) / len(left | right)


def find_duplicate(conn: sqlite3.Connection, listing: ListingInput) -> sqlite3.Row | None:
    if listing.url:
        row = conn.execute("SELECT * FROM listings WHERE url = ?", (listing.url,)).fetchone()
        if row:
            return row
    candidates = conn.execute(
        "SELECT * FROM listings WHERE platform = ? AND ABS(price - ?) <= ?",
        (listing.platform, listing.price, max(500, listing.price * 0.05)),
    ).fetchall()
    for candidate in candidates:
        if title_similarity(listing.title, candidate["title"]) >= 0.72:
            return candidate
    return None


def upsert_listing(
    listing: ListingInput,
    config: dict[str, Any],
    db_path: str | Path | None = None,
) -> tuple[int, bool, dict[str, Any]]:
    init_db(db_path)
    result = evaluate_listing(listing, config)
    normalized = normalize_title(listing.title)
    status = listing.status if listing.status in STATUSES else "new"
    fields = {
        "title": listing.title,
        "normalized_title": normalized,
        "price": listing.price,
        "url": listing.url,
        "platform": listing.platform,
        "location": listing.location,
        "seller_name": listing.seller_name,
        "description": listing.description,
        "image_url": listing.image_url,
        "date_found": listing.date_found,
        "category": result["category"],
        "model_target": result["model_target"],
        "status": status,
        "notes": listing.notes,
        "score": result["score"],
        "expected_profit_rsd": result["expected_profit_rsd"],
        "expected_profit_eur": result["expected_profit_eur"],
        "roi_percent": result["roi_percent"],
        "estimated_resale_price": result["estimated_resale_price"],
        "estimated_costs": result["estimated_costs"],
        "recommended_max_offer": result["recommended_max_offer"],
        "suggested_opening_offer": result["suggested_opening_offer"],
        "flagged_reason": result["flagged_reason"],
    }
    with get_connection(db_path) as conn:
        duplicate = find_duplicate(conn, listing)
        if duplicate:
            assignments = ", ".join(f"{key} = :{key}" for key in fields)
            conn.execute(
                f"UPDATE listings SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                {**fields, "id": duplicate["id"]},
            )
            return int(duplicate["id"]), False, result
        columns = ", ".join(fields)
        placeholders = ", ".join(f":{key}" for key in fields)
        cursor = conn.execute(f"INSERT INTO listings ({columns}) VALUES ({placeholders})", fields)
        return int(cursor.lastrowid), True, result


def list_listings(filters: dict[str, Any] | None = None, db_path: str | Path | None = None) -> list[sqlite3.Row]:
    init_db(db_path)
    filters = filters or {}
    clauses = []
    params: list[Any] = []
    if filters.get("category"):
        clauses.append("category = ?")
        params.append(filters["category"])
    if filters.get("platform"):
        clauses.append("platform = ?")
        params.append(filters["platform"])
    if filters.get("min_score"):
        clauses.append("score >= ?")
        params.append(int(filters["min_score"]))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection(db_path) as conn:
        return conn.execute(f"SELECT * FROM listings {where} ORDER BY score DESC, updated_at DESC", params).fetchall()


def get_listing(listing_id: int, db_path: str | Path | None = None) -> sqlite3.Row | None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        return conn.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()


def update_listing_status_notes(listing_id: int, status: str, notes: str, db_path: str | Path | None = None) -> None:
    if status not in STATUSES:
        status = "new"
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE listings SET status = ?, notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (status, notes, listing_id),
        )


def delete_listing(listing_id: int, db_path: str | Path | None = None) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM listings WHERE id = ?", (listing_id,))


def mark_alert_sent(listing_id: int, db_path: str | Path | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute("UPDATE listings SET alert_sent = 1 WHERE id = ?", (listing_id,))


def save_market_scan(
    item_query: str,
    platform: str,
    analysis: dict[str, Any],
    notes: str = "",
    db_path: str | Path | None = None,
) -> int:
    import json

    init_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO market_scans (
                item_query, platform, notes, total_count, valid_count, median_price_eur,
                average_price_eur, recommended_max_buy_price_eur, opening_offer_eur,
                verdict, analysis_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_query,
                platform,
                notes,
                analysis.get("total_count", 0),
                analysis.get("valid_count", 0),
                analysis.get("median_price_eur", 0),
                analysis.get("average_price_eur", 0),
                analysis.get("recommended_max_buy_price_eur", 0),
                analysis.get("opening_offer_eur", 0),
                analysis.get("verdict", ""),
                json.dumps(analysis, ensure_ascii=False),
            ),
        )
        scan_id = int(cursor.lastrowid)
        for listing in analysis.get("listings", []):
            conn.execute(
                """
                INSERT INTO market_scan_listings (
                    scan_id, title, original_price, currency, price_rsd, price_eur,
                    location, url, description, included, listing_type, exclusion_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scan_id,
                    listing.get("title", ""),
                    listing.get("original_price", ""),
                    listing.get("currency", ""),
                    listing.get("price_rsd", 0),
                    listing.get("price_eur", 0),
                    listing.get("location", ""),
                    listing.get("url", ""),
                    listing.get("description", ""),
                    1 if listing.get("included", True) else 0,
                    listing.get("listing_type", "normal_listing"),
                    listing.get("exclusion_reason", ""),
                ),
            )
        return scan_id


def list_market_scans(db_path: str | Path | None = None) -> list[sqlite3.Row]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        return conn.execute("SELECT * FROM market_scans ORDER BY created_at DESC").fetchall()


def get_market_scan(scan_id: int, db_path: str | Path | None = None) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        scan = conn.execute("SELECT * FROM market_scans WHERE id = ?", (scan_id,)).fetchone()
        listings = conn.execute("SELECT * FROM market_scan_listings WHERE scan_id = ? ORDER BY included DESC, price_eur ASC", (scan_id,)).fetchall()
        return scan, listings


def attach_market_scan_to_listing(listing_id: int, scan_id: int, eur_to_rsd: float, db_path: str | Path | None = None) -> None:
    scan, _ = get_market_scan(scan_id, db_path)
    if not scan:
        return
    import json

    analysis = json.loads(scan["analysis_json"])
    resale_rsd = float(analysis.get("conservative_resale_price_eur", 0)) * eur_to_rsd
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE listings
            SET market_scan_id = ?,
                estimated_resale_price = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (scan_id, resale_rsd, listing_id),
        )
