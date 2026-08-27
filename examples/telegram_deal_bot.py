#!/usr/bin/env python3
"""Example: Telegram deal bot built on akakce-kit.

Flow:
1. Akakçe search → products with price drops (data layer only)
2. Product page → JSON-LD offers → DIRECT marketplace links
3. Post the cheapest direct offer to a Telegram channel

Never sends users back to the comparison site. All secrets via env:
  TG_TOKEN   — Telegram bot token
  TG_CHANNEL — channel username (bot must be an admin)
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

from akakce import search, product_code, parse_offers
from akakce import history as db

TOKEN = os.environ.get("TG_TOKEN", "")
CHANNEL = os.environ.get("TG_CHANNEL", "")
BASE = f"https://api.telegram.org/bot{TOKEN}"

QUERIES = os.environ.get(
    "DEAL_QUERIES",
    "kablosuz kulaklık,robot süpürge,airfryer,akıllı saat,tablet",
).split(",")
DROP_THRESHOLD = float(os.environ.get("DROP_THRESHOLD", "15"))
MAX_POSTS = int(os.environ.get("MAX_POSTS", "5"))
POST_GAP_S = 5
PRODUCT_GAP_S = 6   # between product pages (429 protection)
SEARCH_GAP_S = 8    # between search requests


def tg(method, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"{BASE}/{method}", data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        return {"ok": False, "error": str(e)}


def is_deal(p):
    dr = p.get("drop_ratio") or 0
    if dr >= DROP_THRESHOLD:
        return True, f"%{dr:.0f} price drop"
    code = p.get("code")
    if code:
        prev = db.last_price(code)
        if prev and p["price"] < prev and prev > 0:
            pct = (prev - p["price"]) / prev * 100
            if pct >= 10:
                return True, f"%{pct:.0f} drop ({prev:,.0f} → {p['price']:,.0f} TL)"
    return False, None


def enrich(p):
    """Pull direct marketplace offers from the product page."""
    offers, spot, total = parse_offers(p["url"])
    p["offers"], p["spot"], p["total_sellers"] = offers, spot, total
    if offers:
        best = offers[0]
        p["best_price"] = best["price"]
        p["best_url"] = best["url"]
        p["best_seller"] = best["seller"]
        p["best_marketplace"] = best["marketplace"]
        return True
    return False


def fmt_price(x):
    return f"{x:,.2f}".replace(",", ".")


def fmt_caption(p, reason):
    name = p["name"][:180]
    mp, seller = p["best_marketplace"], p["best_seller"]
    lines = [
        f"🔥 <b>{name}</b>",
        "",
        f"💰 <b>{fmt_price(p['best_price'])} TL</b>",
        f"📉 {reason}",
        f"🏪 {mp} · seller: {seller}",
    ]
    if p.get("spot") and p["spot"] < p["best_price"]:
        lines.append(f"⚡ Down to {fmt_price(p['spot'])} TL with card campaign")
    if p.get("total_sellers"):
        lines.append(f"🔎 {p['total_sellers']} sellers compared")
    lines += ["", f"🔗 <a href=\"{p['best_url']}\">Open on {mp}</a>"]
    return "\n".join(lines)


def post_deal(p, reason):
    caption = fmt_caption(p, reason)
    img = p.get("imageurl")
    if img:
        res = tg("sendPhoto", chat_id=CHANNEL, photo=img,
                 caption=caption, parse_mode="HTML")
    else:
        res = tg("sendMessage", chat_id=CHANNEL, text=caption,
                 parse_mode="HTML")
    if not res.get("ok") and "parse" in str(res.get("description", "")).lower():
        plain = re.sub(r"<[^>]+>", "", caption)
        res = tg("sendMessage", chat_id=CHANNEL, text=plain)
    return res


def run():
    if not TOKEN or not CHANNEL:
        raise SystemExit("Set TG_TOKEN and TG_CHANNEL env variables.")
    db.init()
    candidates = []
    for q in QUERIES:
        try:
            prods = search(q.strip())
            print(f"[{q}] {len(prods)} products")
            for p in prods:
                code = product_code(p.get("url", ""))
                if code:
                    p["code"] = code
                    candidates.append(p)
        except Exception as e:
            print(f"[{q}] ERROR: {e}")
        time.sleep(SEARCH_GAP_S)

    seen, deals = set(), []
    for p in candidates:
        if p["code"] in seen or db.was_posted(p["code"]):
            continue
        seen.add(p["code"])
        ok, reason = is_deal(p)
        if ok:
            deals.append((p, reason))

    deals.sort(key=lambda x: -(x[0].get("drop_ratio") or 0))
    print(f"Candidates above threshold: {len(deals)}")

    posted = 0
    for p, reason in deals:
        if posted >= MAX_POSTS:
            break
        try:
            if not enrich(p):
                print(f"  SKIPPED (no direct link): {p['name'][:45]}")
                continue
        except Exception as e:
            print(f"  ENRICH ERROR: {p['name'][:40]}: {e}")
            time.sleep(PRODUCT_GAP_S)
            continue
        time.sleep(PRODUCT_GAP_S)

        res = post_deal(p, reason)
        if res.get("ok"):
            db.mark_posted(p["code"], p["best_price"])
            posted += 1
            print(f"POST [{p['best_marketplace']}] {p['name'][:45]} | "
                  f"{fmt_price(p['best_price'])} TL | {reason}")
        else:
            print(f"POST ERROR: {res.get('error') or res.get('description')}")
        time.sleep(POST_GAP_S)

    # refresh price history (including non-posted, for next-run comparison)
    for p in candidates:
        try:
            db.upsert(p["code"], p["name"], p.get("url"), p.get("imageurl"),
                      p.get("vendor"), p["price"], p.get("drop_ratio"))
        except Exception:
            pass
    print(f"DONE: {posted} posts.")
    return posted


if __name__ == "__main__":
    run()
