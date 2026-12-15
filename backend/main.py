import os
import uuid
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from database import products_collection, users_collection
from agents import handle
import traceback

app = FastAPI(title="AI Shopping Assistant")

# Deployed website address(es), set as FRONTEND_ORIGIN on the server (comma separated)
origins = [o.strip().rstrip("/") for o in os.getenv("FRONTEND_ORIGIN", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {"message": "Shopping assistant backend is running"}


@app.get("/products")
def get_products(category: Optional[str] = None, max_price: Optional[int] = None):
    query = {}
    if category:
        query["category"] = category
    if max_price:
        query["price"] = {"$lte": max_price}
    return list(products_collection.find(query, {"_id": 0}))


# ---------------------------------------------------------------- users
class UserCreate(BaseModel):
    name: str
    interests: list[str] = []
    budget: Optional[int] = None


class LikeRequest(BaseModel):
    product_id: int


@app.post("/users")
def create_user(u: UserCreate):
    doc = {
        "user_id": uuid.uuid4().hex[:12],
        "name": u.name.strip(),
        "interests": u.interests,
        "budget": u.budget,
        "liked": [],
    }
    users_collection.insert_one(doc)
    return {k: v for k, v in doc.items() if k != "_id"}


@app.get("/users/{user_id}")
def get_user(user_id: str):
    user = users_collection.find_one({"user_id": user_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@app.post("/users/{user_id}/likes")
def toggle_like(user_id: str, req: LikeRequest):
    user = users_collection.find_one({"user_id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if req.product_id in user.get("liked", []):
        users_collection.update_one({"user_id": user_id}, {"$pull": {"liked": req.product_id}})
    else:
        users_collection.update_one({"user_id": user_id}, {"$addToSet": {"liked": req.product_id}})
    return users_collection.find_one({"user_id": user_id}, {"_id": 0})


def load_profile(user_id: Optional[str]):
    if not user_id:
        return None
    user = users_collection.find_one({"user_id": user_id}, {"_id": 0})
    if not user:
        return None
    liked = user.get("liked", [])
    user["liked_names"] = [
        p["name"] for p in products_collection.find({"id": {"$in": liked}}, {"_id": 0, "name": 1})
    ]
    return user


# ---------------------------------------------------------------- assistant
class AskRequest(BaseModel):
    question: str
    user_id: Optional[str] = None
    context: Optional[dict] = None


@app.post("/ask")
def ask(req: AskRequest):
    profile = load_profile(req.user_id)
    try:
        return handle(req.question, profile, req.context)
    except Exception:
        traceback.print_exc()
        raise HTTPException(    
            status_code=503,
            detail="The AI service is busy right now. Please try again in a moment.",
        )