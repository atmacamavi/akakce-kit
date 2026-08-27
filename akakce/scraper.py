#!/usr/bin/env python3
"""Akakçe search scraper — entity-encoded embedded JSON parser.

The search results page embeds product cards as entity-encoded JSON
(`&quot;name&quot;:[0,&quot;...&quot;]`-style). We unescape and regex out
the cards. No JavaScript execution needed.

Rate limiting is respected: 429/anti-bot responses trigger exponential
backoff. Akakçe is a comparison site; treat it gently (see README).
"""
import html
import json
import re
import subprocess
import time
import urllib.parse

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
BASE = "https://www.akakce.com"
SEARCH_URL = "https://www.akakce.com/arama/?q={q}"


def fetch(url: str, referer: str = "https://www.akakce.com/",
          retries: int = 3) -> str:
    """Fetch a page with curl (urllib gets 403 on some requests; curl
    returns 200 with the same headers).

    Backs off 15s * attempt on short/blocked responses.
    """
    args = ["curl", "-sL", "--max-time", "30",
            "-A", UA, "-H", "Accept-Language: tr-TR,tr;q=0.9"]
    if referer:
        args += ["-H", f"Referer: {referer}"]
    body = ""
    for attempt in range(retries):
        r = subprocess.run(args + [url], capture_output=True, text=True,
                           timeout=45)
        body = r.stdout
        if len(body) > 50000:  # a real page came back
            return body
        time.sleep(15 * (attempt + 1))  # 429 / anti-bot → wait
    return body


def parse_products(raw_html: str) -> list:
    """Extract product cards from the embedded entity-encoded JSON.

    Returns a list of dicts:
      name, price, url, imageurl, brand, vendor, drop_ratio, code
    Deduplicated by url.
    """
    dec = html.unescape(raw_html)
    products = []
    blocks = re.findall(r'\[0,\{&quot;code&quot;:\[0,\d+\].*?\}\]', raw_html)
    if not blocks:
        blocks = re.findall(r'\[0,\{"code":\[0,\d+\].*?\}\]', dec)
    for b in blocks:
        bd = html.unescape(b)
        try:
            name = re.search(r'"name":\[0,"([^"]{5,200})"\]', bd)
            price = re.search(r'"price":\[0,([0-9.]+)\]', bd)
            if not name or not price:
                continue
            p = {
                "name": name.group(1),
                "price": float(price.group(1)),
            }
            for key in ("imageUrl", "url", "mkName", "vdName"):
                m = re.search(rf'"{key}":\[0,"([^"]+)"\]', bd)
                if m:
                    p[key.lower() if key != "mkName" else "brand"] = m.group(1)
            if "vdName" in bd:
                m = re.search(r'"vdName":\[0,"([^"]+)"\]', bd)
                if m:
                    p["vendor"] = m.group(1)
            m = re.search(r'"dropRatio":\[0,([0-9.]+)\]', bd)
            if m:
                p["drop_ratio"] = float(m.group(1))
            m = re.search(r'"code":\[0,(\d+)\]', bd)
            if m:
                p["code"] = m.group(1)
            if "url" in p and p["url"].startswith("/"):
                p["url"] = BASE + p["url"]
            products.append(p)
        except Exception:
            continue
    # dedupe by url (or name)
    seen, out = set(), []
    for p in products:
        k = p.get("url") or p["name"]
        if k in seen:
            continue
        seen.add(k)
        out.append(p)
    return out


def search(q: str) -> list:
    """Search Akakçe and return parsed product cards."""
    return parse_products(fetch(SEARCH_URL.format(q=urllib.parse.quote(q))))


def product_code(url: str):
    """Extract the numeric product code from an Akakçe product URL
    (…,12345.html → '12345')."""
    m = re.search(r",(\d+)\.html", url or "")
    return m.group(1) if m else None


if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else "kulaklik"
    prods = search(q)
    print(f"Products: {len(prods)}")
    for p in prods[:8]:
        dr = p.get("drop_ratio")
        print(f"  {p['price']:>10.2f} TL | %{dr if dr else '-'} | "
              f"{p.get('vendor', '?'):15} | {p['name'][:60]}")
    print(json.dumps(prods[:2], ensure_ascii=False, indent=1))
