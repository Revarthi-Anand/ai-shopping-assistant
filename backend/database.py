import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

client = MongoClient(os.getenv("MONGO_URI"))
db = client["shopping_db"]
products_collection = db["products"]
users_collection = db["users"]