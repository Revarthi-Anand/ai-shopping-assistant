import os
import re
import time
import requests

SERPER_URL = "https://google.serper.dev/shopping"
CACHE_SECONDS = 600          # reuse results for 10 minutes to save quota and keep results consistent
_cache = {}
FILLER = re.compile(r"\b(best|top|good|great|cheap|cheapest|new|latest)\b", re.I)


def is_configured():
    return bool(os.getenv("SERPER_API_KEY"))


def parse_price(text):
    """Turn a price string such as '₹1,099' into the number 1099."""
    if not text:
        return None
    match = re.search(r"\d[\d,]*(?:\.\d+)?", str(text))
    if not match:
        return None
    try:
        return int(float(match.group(0).replace(",", "")))
    except ValueError:
        return None


def _normalize(item):
    price = parse_price(item.get("price"))
    title = item.get("title")
    if price is None or not title:
        return None

    store = item.get("source") or "Online store"
    delivery = item.get("delivery")
    count = item.get("ratingCount")

    parts = [title, f"sold by {store}"]
    if delivery:
        parts.append(delivery)
    if count:
        parts.append(f"{count} ratings")

    return {
        "id": str(item.get("productId") or item.get("position") or title),
        "name": title,
        "price": price,
        "rating": item.get("rating"),
        "rating_count": count,
        "store": store,
        "image": item.get("imageUrl"),
        "url": item.get("link"),
        "delivery": delivery,
        "category": None,
        "text": ". ".join(parts),
    }


def _fetch(search_text, num=20):
    """One Google Shopping search (cached). Returns every listing, unfiltered."""
    key = " ".join(FILLER.sub("", search_text).lower().split())
    now = time.time()
    cached = _cache.get(key)
    if cached and now - cached[0] < CACHE_SECONDS:
        return cached[1]

    try:
        response = requests.post(
            SERPER_URL,
            headers={"X-API-KEY": os.getenv("SERPER_API_KEY"), "Content-Type": "application/json"},
            json={"q": key, "gl": "in", "hl": "en", "num": num},
            timeout=8,
        )
        response.raise_for_status()
        items = response.json().get("shopping", [])
    except Exception:
        return []

    products, seen = [], set()
    for item in items:
        product = _normalize(item)
        if product and product["id"] not in seen:
            seen.add(product["id"])
            products.append(product)

    if products:
        _cache[key] = (now, products)
    return products


def search_live(query, max_price=None, limit=12):
    """Real listings within budget. The budget is enforced here, in code."""
    pool = _fetch(query)
    within = [p for p in pool if max_price is None or p["price"] <= max_price]

    # Too few in budget? Add a second search that mentions the budget.
    if max_price is not None and len(within) < 4:
        seen = {p["id"] for p in within}
        for p in _fetch(f"{query} under {int(max_price)}"):
            if p["price"] <= max_price and p["id"] not in seen:
                seen.add(p["id"])
                within.append(p)

    return [dict(p) for p in within[:limit]]