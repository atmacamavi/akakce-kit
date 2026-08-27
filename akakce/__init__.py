"""akakce-kit: Akakçe search & product data for Python."""
from .scraper import search, fetch, parse_products, product_code
from .offers import parse_offers, best_direct_offer, marketplace_from_url

__version__ = "0.1.0"
__all__ = [
    "search", "fetch", "parse_products", "product_code",
    "parse_offers", "best_direct_offer", "marketplace_from_url",
]
