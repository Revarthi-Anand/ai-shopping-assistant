from rag import search_products

for m in search_products("something to carry my laptop while traveling", n_results=3):
    print(m["name"], "- Rs", m["price"])