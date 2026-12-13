import json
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


def card(m, reason="", basis=None):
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

    def run(self, question, filters=None, profile=None, search_query=None):
        filters = filters or {}
        use_profile = bool(profile) and self.personalize

        t0 = time.perf_counter()
        mode, matches = "catalog", []

        # 1. Live listings, when configured and we know what to search for
        if self.use_live and live_products.is_configured():
            live_query = search_query or (profile_query(profile) if use_profile else None)
            if live_query:
                found = live_products.search_live(live_query, filters.get("max_price"))
                if found:
                    mode = "live"
                    matches = rank_products(found, filters.get("max_price"))[:8]

        # 2. Otherwise the local catalog (semantic search)
        if not matches:
            query = question
            if use_profile and self.profile_in_query:
                hints = profile.get("interests", []) + profile.get("liked_names", [])
                if hints:
                    query += ". Shopper likes: " + ", ".join(hints)
            fetch = self.n_results + 2 if use_profile else self.n_results
            matches = search_products(query, n_results=fetch, **filters)
            if use_profile:
                matches = prefer_profile(matches, profile, self.n_results)
        t_retrieve = time.perf_counter() - t0

        if not matches:
            return {
                "agent": self.name,
                "answer": "I couldn't find any products matching that request and budget. "
                          "Try raising the budget or describing what you need differently.",
                "picks": None,
                "sources": [],
                "filters": filters,
                "personalized": False,
                "mode": mode,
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

        result.update({
            "agent": self.name,
            "sources": [m["name"] for m in matches],
            "filters": filters,
            "personalized": use_profile,
            "mode": mode,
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
    'null if the message names no product need (for example "suggest something for me").'
)


def plan(question: str):
    """One fast LLM call that picks the agent, extracts filters and writes a search phrase."""
    raw = ask_llm(question, PLANNER_PROMPT, json_output=True, level="minimal")
    data = parse_json(raw) or {}

    agent_key = data.get("agent") if data.get("agent") in AGENTS else "recommend"

    filters = {}
    price = data.get("max_price")
    if isinstance(price, (int, float)) and not isinstance(price, bool):
        filters["max_price"] = price
    if data.get("category") in VALID_CATEGORIES:
        filters["category"] = data["category"]

    sq = data.get("search_query")
    search_query = sq.strip() if isinstance(sq, str) and sq.strip() else None

    return agent_key, filters, search_query


def handle(question: str, profile: dict | None = None) -> dict:
    t0 = time.perf_counter()
    agent_key, filters, search_query = plan(question)
    t_plan = time.perf_counter() - t0

    result = AGENTS[agent_key].run(question, filters, profile, search_query)
    result["timings"]["plan"] = round(t_plan, 2)
    result["timings"]["total"] = round(time.perf_counter() - t0, 2)
    return result