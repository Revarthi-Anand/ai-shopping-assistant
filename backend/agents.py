import json
import time
from dataclasses import dataclass
from llm import ask_llm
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


def parse_json(raw):
    try:
        return json.loads(raw.replace("```json", "").replace("```", "").strip())
    except Exception:
        return None


def card(m, reason=""):
    """The product fields the frontend needs. Live products will add image, url and store."""
    return {
        "id": m["id"],
        "name": m["name"],
        "category": m.get("category"),
        "price": m["price"],
        "rating": m.get("rating"),
        "image": m.get("image"),
        "url": m.get("url"),
        "store": m.get("store"),
        "reason": reason,
    }


JSON_RULES = (
    ' Reply with ONLY a JSON object: {"summary": "one friendly sentence", '
    '"top_pick": {"id": "P1", "reason": "1-2 specific sentences on why it is the best fit, '
    'mentioning price or key features"}, '
    '"alternatives": [{"id": "P2", "reason": "short reason"}]}. '
    "Use only ids from the candidate list, give at most 2 alternatives, "
    "and set top_pick to null if nothing fits."
)


@dataclass
class Agent:
    name: str
    role: str
    n_results: int = 4
    personalize: bool = True        # use the shopper profile
    profile_in_query: bool = False  # also enrich the search query with the profile
    structured: bool = False        # return a top pick + alternatives instead of free text

    def run(self, question: str, filters: dict | None = None, profile: dict | None = None) -> dict:
        filters = filters or {}
        use_profile = bool(profile) and self.personalize

        t0 = time.perf_counter()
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
                "timings": {"retrieve": round(t_retrieve, 2), "generate": 0},
            }

        t1 = time.perf_counter()
        active_profile = profile if use_profile else None
        if self.structured:
            result = self._structured(question, matches, active_profile)
        else:
            result = self._text(question, matches, active_profile)
        t_generate = time.perf_counter() - t1

        result.update({
            "agent": self.name,
            "sources": [m["name"] for m in matches],
            "filters": filters,
            "personalized": use_profile,
            "timings": {"retrieve": round(t_retrieve, 2), "generate": round(t_generate, 2)},
        })
        return result

    def _text(self, question, matches, profile):
        context = "\n".join(
            f"- {m['text']} | Rs {m['price']} | rating {m['rating']}" for m in matches
        )
        prompt = f"Retrieved products:\n{context}\n\n"
        if profile:
            prompt += profile_text(profile) + "\n\n"
        prompt += f"Customer message: {question}"
        return {"answer": ask_llm(prompt, self.role), "picks": None}

    def _structured(self, question, matches, profile):
        candidates = {f"P{i + 1}": m for i, m in enumerate(matches)}
        context = "\n".join(
            f"{pid}: {m['text']} | Rs {m['price']} | rating {m['rating']}"
            for pid, m in candidates.items()
        )
        prompt = f"Candidate products:\n{context}\n\n"
        if profile:
            prompt += profile_text(profile) + "\n\n"
        prompt += f"Customer message: {question}"

        data = parse_json(ask_llm(prompt, self.role + JSON_RULES, json_output=True))

        # The model's answer could not be read: fall back to the closest match
        if not isinstance(data, dict):
            return {
                "answer": "Here is the closest match I found for your request.",
                "picks": {"top": card(matches[0], "Closest match to your request."), "alternatives": []},
            }

        summary = str(data.get("summary") or "Here is my pick for you.")
        top = data.get("top_pick")
        if not (isinstance(top, dict) and top.get("id") in candidates):
            return {"answer": summary, "picks": None}   # nothing fits

        alternatives = []
        for alt in data.get("alternatives") or []:
            if (isinstance(alt, dict) and alt.get("id") in candidates
                    and alt["id"] != top["id"] and len(alternatives) < 2
                    and all(a["id"] != candidates[alt["id"]]["id"] for a in alternatives)):
                alternatives.append(card(candidates[alt["id"]], str(alt.get("reason", ""))))

        return {
            "answer": summary,
            "picks": {"top": card(candidates[top["id"]], str(top.get("reason", ""))),
                      "alternatives": alternatives},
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
    "clearly names that type of product, otherwise null."
)


def plan(question: str):
    """One fast LLM call that picks the agent AND extracts search filters."""
    raw = ask_llm(question, PLANNER_PROMPT, json_output=True, level="minimal")
    data = parse_json(raw) or {}

    agent_key = data.get("agent") if data.get("agent") in AGENTS else "recommend"

    filters = {}
    price = data.get("max_price")
    if isinstance(price, (int, float)) and not isinstance(price, bool):
        filters["max_price"] = price
    if data.get("category") in VALID_CATEGORIES:
        filters["category"] = data["category"]

    return agent_key, filters


def handle(question: str, profile: dict | None = None) -> dict:
    t0 = time.perf_counter()
    agent_key, filters = plan(question)
    t_plan = time.perf_counter() - t0

    result = AGENTS[agent_key].run(question, filters, profile)
    result["timings"]["plan"] = round(t_plan, 2)
    result["timings"]["total"] = round(time.perf_counter() - t0, 2)
    return result   