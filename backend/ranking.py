M = 200              # how many ratings we need before fully trusting a rating
PRICE_WEIGHT = 0.3   # small bonus for lower price (higher = price matters more)


def rank_products(products, max_price=None):
    """Sort best-first and attach the numbers behind each score, so the ranking can be explained."""
    rated = [p["rating"] for p in products if p.get("rating")]
    prior = sum(rated) / len(rated) if rated else 3.5
    ref = max_price or max((p["price"] for p in products), default=1) or 1

    for p in products:
        rating = p.get("rating")
        try:
            votes = int(p.get("rating_count") or 0)
        except (TypeError, ValueError):
            votes = 0
        if not rating:
            quality = prior - 0.3     # unrated products rank below rated ones
        else:
            quality = (votes / (votes + M)) * rating + (M / (votes + M)) * prior
        price_part = PRICE_WEIGHT * (p["price"] / ref)
        p["votes"] = votes
        p["quality"] = round(quality, 2)
        p["price_part"] = round(price_part, 2)
        p["score"] = round(quality - price_part, 3)

    return sorted(products, key=lambda p: p["score"], reverse=True)