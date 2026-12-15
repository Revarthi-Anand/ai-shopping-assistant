import json
from database import products_collection
from rag import embed, INDEX_PATH

products = list(products_collection.find({}, {"_id": 0}))
texts = [f"{p['name']}. {p['category']}. {p['description']}" for p in products]
vectors = embed(texts, "RETRIEVAL_DOCUMENT")

index = [
    {
        "id": p["id"],
        "name": p["name"],
        "category": p["category"],
        "price": p["price"],
        "rating": p["rating"],
        "text": text,
        "embedding": vector,
    }
    for p, text, vector in zip(products, texts, vectors)
]

INDEX_PATH.write_text(json.dumps(index), encoding="utf-8")
print(f"Indexed {len(index)} products into {INDEX_PATH.name}")