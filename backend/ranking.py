M = 200              # how many ratings we need before fully trusting a rating
PRICE_WEIGHT = 0.3   # small bonus for lower price (higher = price matters more)


def rank_products(products, max_price=None):
    """Sort best-first by a confidence-adjusted rating plus a small value-for-money adjustment."""
    rated = [p["rating"] for p in products if p.get("rating")]
    prior = sum(rated) / len(rated) if rated else 3.5
    ref = max_price or max((p["price"] for p in products), default=1) or 1

    def score(p):
        rating = p.get("rating")
        try:
            votes = int(p.get("rating_count") or 0)
        except (TypeError, ValueError):
            votes = 0
        if not rating:
            quality = prior - 0.3     # unrated products rank below rated ones
        else:
            quality = (votes / (votes + M)) * rating + (M / (votes + M)) * prior
        return quality - PRICE_WEIGHT * (p["price"] / ref)

    for p in products:
        p["score"] = round(score(p), 3)
    return sorted(products, key=lambda p: p["score"], reverse=True)