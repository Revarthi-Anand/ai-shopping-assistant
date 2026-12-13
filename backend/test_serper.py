import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()

r = requests.post(
    "https://google.serper.dev/shopping",
    headers={"X-API-KEY": os.getenv("SERPER_API_KEY"), "Content-Type": "application/json"},
    json={"q": "wireless earbuds under 1500", "gl": "in", "hl": "en", "num": 5},
    timeout=20,
)
print("status:", r.status_code)
data = r.json()
items = data.get("shopping", [])
print(json.dumps(items[:2] if items else data, indent=2)[:2000])