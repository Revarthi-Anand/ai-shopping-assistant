import json
import re
import time
from dataclasses import dataclass
import live_products
from llm import ask_llm
from ranking import rank_products
from rag import search_products

VALID_CATEGORIES = ["Electronics", "Footwear", "Accessories", "Clothing", "Home"]


def profile_text(profile):
    if not profile:
        return ""
    parts = [f"Name: {profile['name']}"]
    if profile.get("interests"):
        parts.append("Interested in: " + ", ".join(profile["interests"]))
    if profile.get("budget"):
        parts.append(f"Usual budget: about Rs {profile['budget']}")
    if profile.get("liked_names"):
        parts.append("Liked products: " + ", ".join(profile["liked_names"]))
    return "Shopper profile -> " + "; ".join(parts)


def prefer_profile(matches, profile, n):
    """Put products matching the shopper's interests or likes first (stable sort keeps relevance order)."""
    interests = set(profile.get("interests", []))
    liked = set(profile.get("liked", []))
    ranked = sorted(matches, key=lambda m: 0 if (m["category"] in interests or m["id"] in liked) else 1)
    return ranked[:n]


def profile_query(profile):
    """A live search phrase built from the profile, for vague questions like 'suggest something for me'."""
    interests = (profile or {}).get("interests") or []
    return f"{interests[0].lower()}" if interests else None


def parse_json(raw):
    try:
        return json.loads(raw.replace("```json", "").replace("```", "").strip())
    except Exception:
        return None


def line(m):
    return f"{m['text']} | Rs {m['price']} | rating {m.get('rating') or 'n/a'}"


def fallback_reason(m):
    if m.get("rating"):
        return f"Rated {m['rating']} from {m.get('rating_count') or 0} ratings at Rs {m['price']}."
    return f"Priced at Rs {m['price']}."


# ---------------------------------------------------------------- trust layer
def warning_for(m):
    """Flag live products whose rating rests on very little evidence."""
    if not m.get("store"):
        return None          # catalog items have no rating counts
    if not m.get("rating"):
        return "No ratings yet, so the quality is unverified."
    try:
        votes = int(m.get("votes") if m.get("votes") is not None else (m.get("rating_count") or 0))
    except (TypeError, ValueError):
        votes = 0
    if votes < 100:
        return f"Only {votes} ratings, so this rating may be unreliable."
    return None


def card(m, reason="", basis=None):
    breakdown = None
    if m.get("score") is not None:
        breakdown = {
            "rating": m.get("rating"),
            "votes": m.get("votes"),
            "adjusted_rating": m.get("quality"),
            "price_penalty": m.get("price_part"),
            "score": m.get("score"),
        }
    return {
        "id": m["id"],
        "name": m["name"],
        "category": m.get("category"),
        "price": m["price"],
        "rating": m.get("rating"),
        "rating_count": m.get("rating_count"),
        "image": m.get("image"),
        "url": m.get("url"),
        "store": m.get("store"),
        "delivery": m.get("delivery"),
        "reason": reason,
        "basis": basis,
        "breakdown": breakdown,
        "warning": warning_for(m),
    }


def reason_ok(reason, allowed):
    """False if the explanation quotes a rupee amount that matches no real price or the budget."""
    for num in re.findall(r"(?:Rs\.?|\u20b9|INR)\s*([\d,]+)", reason or ""):
        try:
            if int(num.replace(",", "")) not in allowed:
                return False
        except ValueError:
            pass
    return True


def verify_picks(picks, matches, max_price, mode):
    """Programmatic checks on what we are about to show. Replaces reasons that quote a wrong price."""
    if not picks:
        return None
    shown = [picks["top"]] + picks["alternatives"]
    by_id = {str(m["id"]): m for m in matches}
    allowed = {int(m["price"]) for m in matches}
    if max_price is not None:
        allowed.add(int(max_price))

    corrected = 0
    for p in shown:
        if not reason_ok(p.get("reason"), allowed):
            p["reason"] = fallback_reason(by_id.get(str(p["id"]), p))
            corrected += 1

    return {
        "grounded": all(str(p["id"]) in by_id for p in shown),
        "budget_ok": None if max_price is None else all(p["price"] <= max_price for p in shown),
        "corrected": corrected,
        "source": "live store listings" if mode == "live" else "product catalog",
    }


# ---------------------------------------------------------------- conversation memory
def clean_context(ctx):
    """Accept only the fields we expect from the browser, with safe types and lengths."""
    if not isinstance(ctx, dict):
        return None
    shown = []
    for s in (ctx.get("shown") or [])[:3]:
        if isinstance(s, dict) and s.get("name") and isinstance(s.get("price"), (int, float)):
            shown.append({
                "id": str(s.get("id", "")),
                "name": str(s["name"])[:80],
                "price": s["price"],
                "rating": s["rating"] if isinstance(s.get("rating"), (int, float)) else None,
                "rating_count": s["rating_count"] if isinstance(s.get("rating_count"), (int, float)) else None,
                "store": str(s["store"])[:40] if s.get("store") else None,
            })
    if not shown:
        return None
    q = ctx.get("search_query")
    mp = ctx.get("max_price")
    return {
        "search_query": str(q)[:60] if q else None,
        "max_price": mp if isinstance(mp, (int, float)) and not isinstance(mp, bool) else None,
        "shown": shown,
    }


def context_text(ctx):
    shown = "; ".join(f"{s['name']} (Rs {s['price']})" for s in ctx["shown"])
    budget = ctx["max_price"] if ctx["max_price"] else "none"
    return (
        f"Previous turn: searched \"{ctx['search_query'] or 'unknown'}\" with budget {budget}. "
        f"Products shown, best first: {shown}.\n\n"
    )


def build_context(result, filters):
    """What the browser sends back with the next question."""
    picks = result.get("picks")
    if not picks:
        return None
    shown = [picks["top"]] + picks["alternatives"]
    return {
        "search_query": result.get("query_used"),
        "max_price": filters.get("max_price"),
        "shown": [
            {
                "id": str(p["id"]),
                "name": p["name"],
                "price": p["price"],
                "rating": p.get("rating"),
                "rating_count": p.get("rating_count"),
                "store": p.get("store"),
            }
            for p in shown
        ],
    }


# Catalog mode: the LLM chooses the top pick from the local catalog
JSON_RULES = (
    ' Reply with ONLY a JSON object: {"summary": "one friendly sentence", '
    '"top_pick": {"id": "P1", "reason": "1-2 specific sentences on why it is the best fit, '
    'mentioning price or key features"}, '
    '"alternatives": [{"id": "P2", "reason": "short reason"}]}. '
    "Use only ids from the candidate list, give at most 2 alternatives, "
    "and set top_pick to null if nothing fits."
)

# Live mode: our code has already ranked the listings; the LLM only filters and explains
LIVE_ROLE = (
    "You help a shopper choose from live store listings that our scoring system has ALREADY ranked. "
    "Do not re-rank. For EVERY candidate, decide whether it is the kind of product the customer asked for "
    "(set relevant to false for accessories, cases, spare parts or clearly different products), "
    "and write a short standalone reason (1-2 sentences) why it fits. Use only the title, price, rating, "
    "number of ratings and store shown, never invent specifications, and never mention ranking. "
    'Reply with ONLY a JSON object: {"summary": "one friendly sentence", '
    '"assessments": [{"id": "P1", "relevant": true, "reason": "..."}]}.'
)


@dataclass
class Agent:
    name: str
    role: str
    n_results: int = 4
    personalize: bool = True        # use the shopper profile
    profile_in_query: bool = False  # also enrich the catalog search query with the profile
    structured: bool = False        # return a top pick + alternatives instead of free text
    use_live: bool = False          # try live store listings before the local catalog

    def run(self, question, filters=None, profile=None, search_query=None, exclude=None):
        filters = filters or {}
        exclude = {str(x) for x in (exclude or [])}
        use_profile = bool(profile) and self.personalize

        t0 = time.perf_counter()
        mode, matches, query_used = "catalog", [], None

        # 1. Live listings, when configured and we know what to search for
        if self.use_live and live_products.is_configured():
            live_query = search_query or (profile_query(profile) if use_profile else None)
            if live_query:
                found = live_products.search_live(live_query, filters.get("max_price"))
                found = [p for p in found if str(p["id"]) not in exclude]
                if found:
                    mode, query_used = "live", live_query
                    matches = rank_products(found, filters.get("max_price"))[:8]

        # 2. Otherwise the local catalog (semantic search)
        if not matches:
            query = question
            if use_profile and self.profile_in_query:
                hints = profile.get("interests", []) + profile.get("liked_names", [])
                if hints:
                    query += ". Shopper likes: " + ", ".join(hints)
            fetch = self.n_results + len(exclude) + (2 if use_profile else 0)
            matches = search_products(query, n_results=fetch, **filters)
            matches = [m for m in matches if str(m["id"]) not in exclude]
            if use_profile:
                matches = prefer_profile(matches, profile, self.n_results)
            else:
                matches = matches[: self.n_results]
        t_retrieve = time.perf_counter() - t0

        if not matches:
            return {
                "agent": self.name,
                "answer": "I couldn't find any products matching that request and budget. "
                          "Try raising the budget or describing what you need differently.",
                "picks": None,
                "verification": None,
                "sources": [],
                "filters": filters,
                "personalized": False,
                "mode": mode,
                "query_used": None,
                "timings": {"retrieve": round(t_retrieve, 2), "generate": 0},
            }

        t1 = time.perf_counter()
        active_profile = profile if use_profile else None
        if mode == "live":
            result = self._ranked_live(question, matches, active_profile)
        elif self.structured:
            result = self._structured(question, matches, active_profile)
        else:
            result = self._text(question, matches, active_profile)
        t_generate = time.perf_counter() - t1

        result["verification"] = verify_picks(result.get("picks"), matches, filters.get("max_price"), mode)
        result.update({
            "agent": self.name,
            "sources": [m["name"] for m in matches],
            "filters": filters,
            "personalized": use_profile,
            "mode": mode,
            "query_used": query_used,
            "timings": {"retrieve": round(t_retrieve, 2), "generate": round(t_generate, 2)},
        })
        return result

    def _text(self, question, matches, profile):
        context = "\n".join(f"- {line(m)}" for m in matches)
        prompt = f"Retrieved products:\n{context}\n\n"
        if profile:
            prompt += profile_text(profile) + "\n\n"
        prompt += f"Customer message: {question}"
        return {"answer": ask_llm(prompt, self.role), "picks": None}

    def _structured(self, question, matches, profile):
        candidates = {f"P{i + 1}": m for i, m in enumerate(matches)}
        context = "\n".join(f"{pid}: {line(m)}" for pid, m in candidates.items())
        prompt = f"Candidate products:\n{context}\n\n"
        if profile:
            prompt += profile_text(profile) + "\n\n"
        prompt += f"Customer message: {question}"

        data = parse_json(ask_llm(prompt, self.role + JSON_RULES, json_output=True))

        if not isinstance(data, dict):
            return {
                "answer": "Here is the closest match I found for your request.",
                "picks": {"top": card(matches[0], "Closest match to your request."), "alternatives": []},
            }

        summary = str(data.get("summary") or "Here is my pick for you.")
        top = data.get("top_pick")
        if not (isinstance(top, dict) and top.get("id") in candidates):
            return {"answer": summary, "picks": None}

        alternatives, used = [], {top["id"]}
        for alt in data.get("alternatives") or []:
            if (isinstance(alt, dict) and alt.get("id") in candidates
                    and alt["id"] not in used and len(alternatives) < 2):
                used.add(alt["id"])
                alternatives.append(card(candidates[alt["id"]], str(alt.get("reason", ""))))

        return {
            "answer": summary,
            "picks": {"top": card(candidates[top["id"]], str(top.get("reason", ""))),
                      "alternatives": alternatives},
        }

    def _ranked_live(self, question, matches, profile):
        """matches are already sorted best-first by our score. The LLM only filters and explains."""
        candidates = {f"P{i + 1}": m for i, m in enumerate(matches)}
        context = "\n".join(f"{pid}: {line(m)}" for pid, m in candidates.items())
        prompt = f"Candidate listings:\n{context}\n\n"
        if profile:
            prompt += profile_text(profile) + "\n\n"
        prompt += f"Customer message: {question}"

        system = LIVE_ROLE + (PERSONAL_NOTE if profile else "")
        data = parse_json(ask_llm(prompt, system, json_output=True))

        summary, assessments = "Here are the best matches I found.", {}
        if isinstance(data, dict):
            summary = str(data.get("summary") or summary)
            for a in data.get("assessments") or []:
                if isinstance(a, dict) and a.get("id") in candidates:
                    assessments[a["id"]] = a

        ordered = []
        for pid, m in candidates.items():          # keeps our ranking order
            a = assessments.get(pid, {})
            if a.get("relevant") is False:
                continue
            ordered.append((m, str(a.get("reason") or fallback_reason(m))))

        if not ordered:
            return {"answer": summary, "picks": None}

        top, top_reason = ordered[0]
        basis = f"Ranked #1 of {len(ordered)} by rating confidence and price"
        return {
            "answer": summary,
            "picks": {
                "top": card(top, top_reason, basis),
                "alternatives": [card(m, r) for m, r in ordered[1:3]],
            },
        }


def compare_shown_products(question, ctx):
    """Compare the products the assistant showed last turn, using only the data we hold about them."""
    t = time.perf_counter()
    listing = "\n".join(
        f"- {s['name']} | Rs {s['price']} | rating {s.get('rating') or 'n/a'} "
        f"({int(s.get('rating_count') or 0)} ratings) | {s.get('store') or 'store not shown'}"
        for s in ctx["shown"]
    )
    system = (
        "You are a product comparison expert. Compare ONLY the listings given, using price, rating, "
        "number of ratings and store. Never invent specifications. Reply with a short markdown table, "
        "then one or two sentences on which is the best value and why. If a rating rests on very few "
        "ratings, say so."
    )
    answer = ask_llm(f"Listings:\n{listing}\n\nCustomer message: {question}", system)
    return {
        "agent": "Comparison Agent",
        "answer": answer,
        "picks": None,
        "verification": None,
        "sources": [s["name"] for s in ctx["shown"]],
        "filters": {},
        "personalized": False,
        "mode": "live" if any(s.get("store") for s in ctx["shown"]) else "catalog",
        "context": ctx,
        "timings": {"retrieve": 0, "generate": round(time.perf_counter() - t, 2)},
    }


PERSONAL_NOTE = (
    " If a shopper profile is given, tailor your picks to it and say briefly why they suit this shopper, "
    "but the customer's current request always comes first."
)

AGENTS = {
    "recommend": Agent(
        name="Recommendation Agent",
        role=(
            "You are a personal shopping advisor. Use ONLY the candidate products. "
            "Choose the single best top pick for the customer's need and budget, plus up to two alternatives. "
            "Give specific reasons, and never invent details."
            + PERSONAL_NOTE
        ),
        n_results=4,
        profile_in_query=True,
        structured=True,
        use_live=True,
    ),
    "compare": Agent(
        name="Comparison Agent",
        role=(
            "You are a product comparison expert. Use ONLY the retrieved products. "
            "Compare the relevant ones side by side on price, rating and key features, "
            "then say which is best value and for whom. Be concise."
            + PERSONAL_NOTE
        ),
        n_results=4,
    ),
    "qa": Agent(
        name="Product Q&A Agent",
        role=(
            "You answer specific questions about product features. Use ONLY the retrieved product "
            "details. If the answer is not in them, say you don't have that information. "
            "Never guess specifications."
        ),
        n_results=2,
        personalize=False,
    ),
}

PLANNER_PROMPT = (
    "You are the planner of a shopping assistant. Read the customer's message and reply with "
    "ONLY a JSON object, no other text, with these keys:\n"
    '"agent": one of "recommend" (wants suggestions, gift ideas, or products for a need), '
    '"compare" (wants products compared, or asks which is better), '
    '"qa" (asks a specific question about one product\'s features).\n'
    '"max_price": a number in rupees if the customer states a budget, otherwise null.\n'
    '"category": one of Electronics, Footwear, Accessories, Clothing, Home ONLY if the customer '
    "clearly names that type of product, otherwise null.\n"
    '"search_query": the plain product type in 2 to 4 words, such as "wireless earbuds" or '
    '"travel backpack", with no budget words and no adjectives like best or cheap; '
    'null if the message names no product need (for example "suggest something for me").\n'
    '"cheaper": true only if the customer asks for a cheaper or less expensive option than the '
    "products already shown, otherwise false.\n"
    '"exclude_shown": true only if the customer asks for different, other or more options than '
    "the products already shown, otherwise false.\n"
    '"compare_shown": true only if the customer asks to compare the products already shown '
    '(for example "compare these", "which of these is better"), otherwise false.\n'
    "FOLLOW-UPS: if previous-turn information is given and the new message is a follow-up "
    "(for example 'cheaper', 'other options', 'what about under 800', 'with a better rating'), "
    "reuse the previous search phrase unless the customer names a new product. "
    "If the follow-up states no new budget, reuse the previous budget. "
    "If the message is a brand-new request, ignore the previous turn."
)


def plan(question: str, ctx=None):
    """One fast LLM call that picks the agent, extracts filters and writes a search phrase."""
    prompt = question
    if ctx:
        prompt = context_text(ctx) + "New customer message: " + question

    raw = ask_llm(prompt, PLANNER_PROMPT, json_output=True, level="minimal")
    data = parse_json(raw) or {}

    agent_key = data.get("agent") if data.get("agent") in AGENTS else "recommend"

    filters = {}
    price = data.get("max_price")
    if isinstance(price, (int, float)) and not isinstance(price, bool):
        filters["max_price"] = price
    if data.get("category") in VALID_CATEGORIES:
        filters["category"] = data["category"]

    # "Cheaper" is computed in code: just below the price of the top pick shown last time
    if data.get("cheaper") is True and ctx:
        limit = ctx["shown"][0]["price"] - 1
        filters["max_price"] = min(filters.get("max_price", limit), limit)

    sq = data.get("search_query")
    search_query = sq.strip() if isinstance(sq, str) and sq.strip() else None
    if search_query is None and ctx and agent_key == "recommend":
        search_query = ctx["search_query"]      # a follow-up without a new product reuses the old one

    exclude_shown = data.get("exclude_shown") is True
    compare_shown = data.get("compare_shown") is True
    return agent_key, filters, search_query, exclude_shown, compare_shown


def handle(question: str, profile: dict | None = None, context: dict | None = None) -> dict:
    ctx = clean_context(context)

    t0 = time.perf_counter()
    agent_key, filters, search_query, exclude_shown, compare_shown = plan(question, ctx)
    t_plan = time.perf_counter() - t0

    if compare_shown and ctx and len(ctx["shown"]) >= 2:
        result = compare_shown_products(question, ctx)
    else:
        exclude = [s["id"] for s in ctx["shown"]] if (ctx and exclude_shown) else []
        result = AGENTS[agent_key].run(question, filters, profile, search_query, exclude)
        result["context"] = build_context(result, filters)

    result["timings"]["plan"] = round(t_plan, 2)
    result["timings"]["total"] = round(time.perf_counter() - t0, 2)
    return result