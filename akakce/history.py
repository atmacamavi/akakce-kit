#!/usr/bin/env python3
"""SQLite price history + dedup for deal bots.

Optional layer on top of the scrapers: remember last prices, detect drops
between runs, and never re-post the same product.
"""
import os
import sqlite3

DB = os.environ.get(
    "AKAKCE_KIT_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "deals.db"))


def conn(db=None):
    c = sqlite3.connect(db or DB)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    return c


def init(db=None):
    c = conn(db)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS products (
        code TEXT PRIMARY KEY,
        name TEXT,
        url TEXT,
        image TEXT,
        vendor TEXT,
        first_seen TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS price_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT,
        price REAL,
        drop_ratio REAL,
        ts TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS posted (
        code TEXT PRIMARY KEY,
        posted_at TEXT DEFAULT (datetime('now')),
        price REAL
    );
    """)
    c.commit()
    c.close()


def upsert(code, name, url, image, vendor, price, drop_ratio, db=None):
    c = conn(db)
    c.execute(
        "INSERT INTO products(code,name,url,image,vendor) VALUES(?,?,?,?,?) "
        "ON CONFLICT(code) DO UPDATE SET name=excluded.name",
        (code, name, url, image, vendor))
    c.execute("INSERT INTO price_history(code,price,drop_ratio) VALUES(?,?,?)",
              (code, price, drop_ratio))
    c.commit()
    c.close()


def was_posted(code, db=None):
    c = conn(db)
    r = c.execute("SELECT 1 FROM posted WHERE code=?", (code,)).fetchone()
    c.close()
    return r is not None


def mark_posted(code, price, db=None):
    c = conn(db)
    c.execute("INSERT OR REPLACE INTO posted(code,price) VALUES(?,?)",
              (code, price))
    c.commit()
    c.close()


def last_price(code, db=None):
    """Return the price recorded BEFORE the current one, or None."""
    c = conn(db)
    rows = c.execute(
        "SELECT price FROM price_history WHERE code=? ORDER BY id DESC LIMIT 2",
        (code,)).fetchall()
    c.close()
    if len(rows) == 2:
        return rows[1][0]
    return None


if __name__ == "__main__":
    init()
    print("DB ready:", DB)
