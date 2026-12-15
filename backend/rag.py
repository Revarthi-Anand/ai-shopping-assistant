import json
import math
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
EMBED_MODEL = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001")
DIMENSIONS = 768
INDEX_PATH = Path(__file__).parent / "catalog_index.json"

_index = None


def embed(texts, task):
    """Turn texts into meaning vectors with the Gemini embeddings API."""
    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(task_type=task, output_dimensionality=DIMENSIONS),
    )
    return [e.values for e in result.embeddings]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def load_index():
    global _index
    if _index is None:
        _index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    return _index


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def search_products(question, n_results=4, max_price=None, category=None):
    """Semantic search over the catalog, with hard filters on price and category."""
    items = [
        p for p in load_index()
        if (max_price is None or p["price"] <= max_price)
        and (not category or p["category"] == category)
    ]
    if not items:
        return []

    try:
        query_vector = embed([question], "RETRIEVAL_QUERY")[0]
        ranked = sorted(items, key=lambda p: cosine(query_vector, p["embedding"]), reverse=True)
    except Exception:
        # Embedding service unavailable: fall back to simple keyword overlap
        q = words(question)
        ranked = sorted(items, key=lambda p: len(q & words(p["text"])), reverse=True)

    return [{k: v for k, v in p.items() if k != "embedding"} for p in ranked[:n_results]]