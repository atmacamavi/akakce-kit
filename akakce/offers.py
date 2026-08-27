#!/usr/bin/env python3
"""Akakçe product-page parser — seller offers + direct marketplace links.

Use Akakçe ONLY as a data layer: each product page embeds JSON-LD `Offer`
blocks whose URLs point straight at the selling marketplace (Trendyol,
Hepsiburada, n11, Amazon TR, Pttavm, idefix…). This module extracts every
offer and returns the cheapest one with its DIRECT marketplace URL, so you
never have to send users back to the comparison site.
"""
import html as H
import re
import subprocess
import time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

MARKETPLACES = [
    ("trendyol.com", "Trendyol"), ("hepsiburada.com", "Hepsiburada"),
    ("amazon.com.tr", "Amazon"), ("n11.com", "n11"),
    ("pttavm.com", "Pttavm"), ("idefix.com", "idefix"),
    ("pazarama.com", "Pazarama"), ("mediamarkt.com.tr", "MediaMarkt"),
    ("vatanbilgisayar.com", "Vatan"), ("teknosa.com", "Teknosa"),
]


def fetch(url, referer=None, retries=2):
    """curl fetch with backoff on anti-bot responses."""
    args = ["curl", "-sL", "--max-time", "30", "-A", UA,
            "-H", "Accept-Language: tr-TR,tr;q=0.9"]
    if referer:
        args += ["-H", f"Referer: {referer}"]
    body = ""
    for i in range(retries + 1):
        r = subprocess.run(args + [url], capture_output=True, text=True,
                           timeout=45)
        body = r.stdout
        if "are you a human" in body.lower() or len(body) < 3000:
            time.sleep(6 * (i + 1))
            continue
        return body
    return body


def marketplace_from_url(url):
    """Map a product URL to its marketplace name."""
    for dom, name in MARKETPLACES:
        if dom in url:
            return name
    return "other"


def parse_offers(product_url):
    """Parse all seller offers from an Akakçe product page.

    Returns: (offers, spot_price, total_sellers)
      offers: list of {"price", "seller", "marketplace", "url"},
              sorted by price ascending, deduplicated by URL base.
      spot_price: best campaign price when visible (may be lower than the
              cheapest JSON-LD offer), or None.
      total_sellers: seller count reported by the page.

    Note: the cheapest *spot* price is not always present in JSON-LD as a
    direct link; compare against spot_price before advertising a deal.
    """
    raw = fetch(product_url, referer="https://www.akakce.com/")
    dec = H.unescape(raw)

    offers = []
    pat = (r'"@type":"Offer","availability":"[^"]*","price":"([0-9.]+)",'
           r'"url":"([^"]+)","seller":\{"@type":"Organization","name":"([^"]+)"')
    for price, url, seller in re.findall(pat, dec):
        price = float(price)
        # junk filter: zero price, akakce internal redirect, empty url
        if price <= 0 or "akakce.com" in url or not url.startswith("http"):
            continue
        offers.append({
            "price": price,
            "seller": seller.split("/")[-1],
            "marketplace": marketplace_from_url(url),
            "url": url,
        })
    # dedupe by URL base (query string often carries trackers)
    seen, uniq = set(), []
    for o in offers:
        key = o["url"].split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(o)
    offers = uniq

    # Spot/best campaign price is sometimes only in the PAGE_ params
    m = re.search(r"PAGE_ = \{Params:'t=p&c=\d+&m=([0-9.]+)&pc=(\d+)", dec)
    spot_price = float(m.group(1)) if m else None
    total_sellers = int(m.group(2)) if m else len(offers)

    offers.sort(key=lambda o: o["price"])
    return offers, spot_price, total_sellers


def best_direct_offer(product_url):
    """Convenience: cheapest offer that carries a direct marketplace link.

    Returns (offer_dict, spot_price, total_sellers) — offer_dict is None
    when no direct link exists on the page.
    """
    offers, spot, total = parse_offers(product_url)
    return (offers[0] if offers else None), spot, total


if __name__ == "__main__":
    import sys
    url = (sys.argv[1] if len(sys.argv) > 1 else
           "https://www.akakce.com/fritoz/en-ucuz-philips-airfryer-l-hd9243-90-"
           "3000-serisi-4-1-lt-yagsiz-fiyati,248390291.html")
    offers, spot, total = parse_offers(url)
    print(f"Sellers: {total} | Spot price: {spot} | Direct-link offers: {len(offers)}")
    for o in offers[:6]:
        print(f"  {o['price']:>9.2f} TL | {o['marketplace']:12} | "
              f"{o['seller'][:22]:22} | {o['url'][:60]}")
    if offers:
        b = offers[0]
        print("\nCHEAPEST DIRECT LINK:")
        print(f"  {b['price']} TL -> {b['marketplace']} ({b['seller']})")
        print(f"  {b['url']}")
