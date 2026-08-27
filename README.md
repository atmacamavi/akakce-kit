# akakce-kit

Scrape [Akakçe](https://www.akakce.com) — Turkey's biggest price comparison
site — with plain Python. Search results, product offers, and the one thing
most people miss: **direct marketplace links** to the actual sellers.

No API, no headless browser, no dependencies beyond the standard library
plus `curl`.

## Why

Akakçe aggregates every Turkish marketplace (Trendyol, Hepsiburada, Amazon
TR, n11, Pttavm, idefix…). The catch: their links redirect through Akakçe,
which is useless if you're building a deal/alert channel or bot and want to
send users straight to the store.

Each Akakçe product page embeds JSON-LD `Offer` blocks, and those URLs point
**directly at the selling marketplace**. `akakce-kit` pulls those out, sorts
by price, and hands you the cheapest direct link.

```
search("robot süpürge")  ──►  product cards (name, price, drop%, vendor)
                                    │
parse_offers(product_url) ──►  [{price, seller, marketplace, url}, …]
                                    │
                       cheapest DIRECT marketplace link
```

## Install

```bash
pip install git+https://github.com/atmacamavi/akakce-kit.git
# or just drop the akakce/ folder into your project
```

Requires `curl` on PATH (used instead of urllib — the site blocks Python's
default client with 403).

## Quick start

```python
from akakce import search, product_code, parse_offers, best_direct_offer

# 1. Search
products = search("kablosuz kulaklık")
for p in products[:5]:
    print(p["name"], p["price"], p.get("drop_ratio"))

# 2. Pick one, get its offers
p = products[0]
offers, spot_price, total_sellers = parse_offers(p["url"])
print("cheapest:", offers[0])

# or the one-liner
best, spot, total = best_direct_offer(p["url"])
print(best["marketplace"], best["price"], best["url"])
```

### Price history (optional)

`akakce.history` is a tiny SQLite layer for deal bots: remember prices,
compare across runs, never re-post the same product.

```python
from akakce import history as db

db.init()
db.upsert(code, name, url, image, vendor, price, drop_ratio)
db.was_posted(code)          # dedup across runs
db.last_price(code)          # price recorded before the current one
```

Set `AKAKCE_KIT_DB=/path/to/deals.db` to choose the database location.

### Example: Telegram deal bot

See `examples/telegram_deal_bot.py` — a complete working bot:
search → detect drops (dropRatio or price history) → fetch direct links →
post the cheapest offer to your Telegram channel. Secrets come from env:

```bash
export TG_TOKEN=***      # your bot token
export TG_CHANNEL=@yourchannel # bot must be an admin
python examples/telegram_deal_bot.py
```

## Notes on scraping politely

This code was written against live behavior in August 2026:

- Akakçe returns **HTTP 429** if you hammer it. The fetchers back off
  automatically (15s × attempt for search, 6s × attempt for product pages).
- Keep gaps between requests: the example bot sleeps 8s between searches and
  6s between product pages.
- `dropRatio` is only present on some cards; `PAGE_` params carry the spot
  campaign price, which can be lower than the cheapest JSON-LD offer.

Use this for personal projects and small-scale tooling. If you need serious
volume, talk to Akakçe about an official arrangement — respect their robots
and rate limits.

## License

MIT.
