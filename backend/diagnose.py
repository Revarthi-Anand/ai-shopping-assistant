import os
from dotenv import load_dotenv

load_dotenv()


def check(name, fn):
    try:
        print(f"OK    {name}: {fn()}")
    except Exception as e:
        print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:220]}")


def mongo():
    from database import products_collection
    return f"{products_collection.count_documents({})} products"


def index():
    from rag import load_index
    return f"{len(load_index())} products in catalog_index.json"


def embedding():
    from rag import embed
    return f"{len(embed(['test'], 'RETRIEVAL_QUERY')[0])} dimensions"


def model(name, level):
    def run():
        from llm import client, _config
        r = client.models.generate_content(
            model=name, contents="Say OK", config=_config("Reply briefly.", False, level)
        )
        return (r.text or "").strip()[:30]
    return run


def planner():
    from agents import plan
    return plan("Best earbuds under 1500 for daily commute")


def serper():
    from live_products import search_live
    return f"{len(search_live('wireless earbuds', 1500))} products"


main_model = os.getenv("GEMINI_MODEL")
backup_model = os.getenv("GEMINI_FALLBACK_MODEL")
level = os.getenv("THINKING_LEVEL", "low").lower()

check("MongoDB", mongo)
check("Index file", index)
check("Embeddings", embedding)
check(f"Main model ({main_model}) with thinking={level}", model(main_model, level))
check(f"Main model ({main_model}) no thinking setting", model(main_model, None))
check(f"Backup model ({backup_model}) with thinking={level}", model(backup_model, level))
check("Planner", planner)
check("Live products (Serper)", serper)