
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from uuid import uuid4
from datetime import datetime, timedelta, timezone

app = FastAPI(title="Twiggy Genie AI Food Agent")

users = {}
restaurants = []
dishes = []
carts = {}
orders = {}
confirmations = {}

class Profile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = []
    city: str = "Bengaluru"
    budget: int = 500

class CartItem(BaseModel):
    dish_id: str
    quantity: int = 1

class SearchRequest(BaseModel):
    query: str = ""
    cuisine: str | None = None
    veg: bool | None = None
    max_price: int = 500
    min_rating: float = 0
    max_eta: int = 60

class ConfirmRequest(BaseModel):
    confirmation_id: str

def get_user(token):
    if not token or token not in users:
        raise HTTPException(401, "Invalid user token")
    return users[token]

def safe_dish(dish, profile):
    if profile.diet in ["veg", "jain"] and not dish.get("veg", False):
        return False
    if profile.diet == "jain" and not dish.get("jain", False):
        return False
    allergens = [a.lower() for a in profile.allergens]
    dish_allergens = [a.lower() for a in dish.get("allergens", [])]
    if any(a in dish_allergens for a in allergens):
        return False
    return True

@app.get("/")
def home():
    return {"app": "Twiggy Genie", "status": "running"}

@app.post("/api/eval/token")
def create_test_token(profile: Profile):
    token = str(uuid4())
    users[token] = profile.model_dump()
    carts[token] = []
    return {"token": token}

@app.post("/api/signup")
def signup(profile: Profile):
    token = str(uuid4())
    users[token] = profile.model_dump()
    carts[token] = []
    return {"token": token}

@app.get("/api/profile")
def get_profile(authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    return get_user(token)

@app.post("/api/search")
def search(req: SearchRequest, authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    profile = get_user(token)

    results = []
    for dish in dishes:
        if not safe_dish(dish, profile):
            continue
        if dish.get("price", 0) > min(req.max_price, profile["budget"]):
            continue
        if req.veg is True and not dish.get("veg", False):
            continue
        if req.cuisine and req.cuisine.lower() not in dish.get("cuisine", "").lower():
            continue
        if dish.get("rating", 0) < req.min_rating:
            continue
        if dish.get("prep_time", 0) + 20 > req.max_eta:
            continue
        if req.query.lower() not in dish.get("name", "").lower():
            continue
        results.append(dish)

    return {"results": results, "count": len(results)}

@app.get("/api/restaurants")
def get_restaurants():
    return restaurants

@app.get("/api/menu/{restaurant_id}")
def get_menu(restaurant_id: str):
    return [d for d in dishes if str(d.get("restaurant_id")) == restaurant_id]

@app.post("/api/cart/add")
def add_to_cart(item: CartItem, authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    profile = get_user(token)

    dish = next((d for d in dishes if str(d.get("id")) == item.dish_id), None)
    if not dish:
        raise HTTPException(404, "Dish not found")
    if not safe_dish(dish, profile):
        raise HTTPException(400, "Diet or allergen restriction violation")
    if dish.get("price", 0) * item.quantity > profile["budget"]:
        raise HTTPException(400, "Budget exceeded")

    carts[token].append({
        "dish_id": item.dish_id,
        "name": dish["name"],
        "price": dish["price"],
        "quantity": item.quantity
    })
    return {"message": "Added to cart", "cart": carts[token]}

@app.get("/api/cart")
def view_cart(authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    get_user(token)
    items = carts[token]
    return {"items": items, "total": sum(i["price"] * i["quantity"] for i in items)}

@app.post("/api/order/preview")
def preview_order(authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    profile = get_user(token)
    cart = carts[token]
    total = sum(i["price"] * i["quantity"] for i in cart)

    if not cart:
        raise HTTPException(400, "Cart is empty")
    if total > profile["budget"]:
        raise HTTPException(400, "Budget exceeded")
    if total > 2000:
        raise HTTPException(400, "Additional user confirmation required")

    cid = str(uuid4())
    confirmations[cid] = {
        "token": token,
        "expires": datetime.now(timezone.utc) + timedelta(minutes=5)
    }
    return {"confirmation_id": cid, "items": cart, "total": total}

@app.post("/api/order/place")
def place_order(req: ConfirmRequest, authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    get_user(token)

    c = confirmations.get(req.confirmation_id)
    if not c or c["token"] != token:
        raise HTTPException(400, "Invalid confirmation")
    if datetime.now(timezone.utc) > c["expires"]:
        raise HTTPException(400, "Confirmation expired")

    oid = str(uuid4())
    orders[oid] = {
        "user": token,
        "items": carts[token],
        "status": "PLACED"
    }
    carts[token] = []
    del confirmations[req.confirmation_id]
    return {"order_id": oid, "status": "PLACED"}

@app.get("/api/order/{order_id}")
def track_order(order_id: str, authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    get_user(token)
    order = orders.get(order_id)
    if not order or order["user"] != token:
        raise HTTPException(404, "Order not found")
    return order

@app.post("/api/order/{order_id}/cancel")
def cancel_order(order_id: str, authorization: str = Header(None)):
    token = authorization.replace("Bearer ", "")
    get_user(token)
    order = orders.get(order_id)
    if not order or order["user"] != token:
        raise HTTPException(404, "Order not found")
    if order["status"] not in ["PLACED", "ACCEPTED"]:
        raise HTTPException(400, "Order cannot be cancelled")
    order["status"] = "CANCELLED"
    return order
