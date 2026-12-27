
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field
from uuid import uuid4
from datetime import datetime, timedelta, timezone

from data_loader import load_dataset

app = FastAPI(
    title="Twiggy Genie AI Food Agent",
    version="0.2.0"
)

# Load dataset
restaurants, dishes, intents = load_dataset()

users = {}
carts = {}
orders = {}
confirmations = {}


# ---------- MODELS ----------

class Profile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = 500


class CartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1)


class SearchRequest(BaseModel):
    query: str = ""
    cuisine: str | None = None
    veg: bool | None = None
    max_price: int = 500
    min_rating: float = 0
    max_eta: int = 60


class ConfirmRequest(BaseModel):
    confirmation_id: str


# ---------- AUTH ----------

def get_token(authorization):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header required"
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Use Bearer token"
        )

    return authorization.replace("Bearer ", "", 1).strip()


def get_user(token):
    if not token or token not in users:
        raise HTTPException(
            status_code=401,
            detail="Invalid user token"
        )

    return users[token]


def get_profile_from_header(authorization):
    token = get_token(authorization)
    profile = get_user(token)
    return token, profile


# ---------- FOOD SAFETY ----------

def safe_dish(dish, profile):
    diet = profile.get("diet", "veg").lower()

    if diet in ["veg", "jain"] and not dish.get("veg", False):
        return False

    if diet == "jain" and not dish.get("jain", False):
        return False

    profile_allergens = [
        a.lower() for a in profile.get("allergens", [])
    ]

    dish_allergens = [
        a.lower() for a in dish.get("allergens", [])
    ]

    if any(a in dish_allergens for a in profile_allergens):
        return False

    return True


# ---------- HOME ----------

@app.get("/")
def home():
    return {
        "app": "Twiggy Genie AI Food Agent",
        "status": "running",
        "restaurants_loaded": len(restaurants),
        "dishes_loaded": len(dishes)
    }


# ---------- SIGNUP ----------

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
def get_profile(authorization: str | None = Header(default=None)):
    token, profile = get_profile_from_header(authorization)
    return profile


# ---------- RESTAURANTS ----------

@app.get("/api/restaurants")
def get_restaurants():
    return restaurants


@app.get("/api/menu/{restaurant_id}")
def get_menu(restaurant_id: str):
    menu = [
        d for d in dishes
        if str(d.get("restaurant_id")) == restaurant_id
    ]

    return menu


# ---------- SEARCH ----------

@app.post("/api/search")
def search(
    req: SearchRequest,
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    results = []

    for dish in dishes:
        if not safe_dish(dish, profile):
            continue

        price = dish.get("price", 0)

        if price > min(req.max_price, profile["budget"]):
            continue

        if req.veg is True and not dish.get("veg", False):
            continue

        if req.cuisine:
            cuisine = dish.get("cuisine", "")
            if req.cuisine.lower() not in cuisine.lower():
                continue

        if dish.get("rating", 0) < req.min_rating:
            continue

        eta = dish.get("prep_time", 0) + 20

        if eta > req.max_eta:
            continue

        if req.query and req.query.lower() not in dish.get("name", "").lower():
            continue

        results.append(dish)

    return {
        "results": results,
        "count": len(results)
    }


# ---------- CART ----------

@app.post("/api/cart/add")
def add_to_cart(
    item: CartItem,
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    dish = next(
        (
            d for d in dishes
            if str(d.get("id")) == item.dish_id
        ),
        None
    )

    if not dish:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    if not safe_dish(dish, profile):
        raise HTTPException(
            status_code=400,
            detail="Diet or allergen restriction"
        )

    if dish.get("price", 0) * item.quantity > profile["budget"]:
        raise HTTPException(
            status_code=400,
            detail="Budget exceeded"
        )

    carts[token].append({
        "dish_id": item.dish_id,
        "name": dish.get("name", "Food"),
        "price": dish.get("price", 0),
        "quantity": item.quantity
    })

    return {
        "message": "Added to cart",
        "cart": carts[token]
    }


@app.get("/api/cart")
def view_cart(
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    items = carts[token]

    total = sum(
        i["price"] * i["quantity"]
        for i in items
    )

    return {
        "items": items,
        "total": total
    }


# ---------- ORDER PREVIEW ----------

@app.post("/api/order/preview")
def preview_order(
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    cart = carts[token]

    if not cart:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty"
        )

    total = sum(
        i["price"] * i["quantity"]
        for i in cart
    )

    if total > profile["budget"]:
        raise HTTPException(
            status_code=400,
            detail="Budget exceeded"
        )

    if total > 2000:
        raise HTTPException(
            status_code=400,
            detail="Additional confirmation required"
        )

    confirmation_id = str(uuid4())

    confirmations[confirmation_id] = {
        "token": token,
        "expires": datetime.now(timezone.utc)
        + timedelta(minutes=5)
    }

    return {
        "confirmation_id": confirmation_id,
        "items": cart,
        "total": total,
        "message": "Review the cart before placing the order"
    }


# ---------- PLACE ORDER ----------

@app.post("/api/order/place")
def place_order(
    req: ConfirmRequest,
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    confirmation = confirmations.get(req.confirmation_id)

    if not confirmation:
        raise HTTPException(
            status_code=400,
            detail="Invalid confirmation"
        )

    if confirmation["token"] != token:
        raise HTTPException(
            status_code=403,
            detail="Confirmation belongs to another user"
        )

    if datetime.now(timezone.utc) > confirmation["expires"]:
        del confirmations[req.confirmation_id]

        raise HTTPException(
            status_code=400,
            detail="Confirmation expired"
        )

    order_id = str(uuid4())

    orders[order_id] = {
        "order_id": order_id,
        "user": token,
        "items": carts[token],
        "status": "PLACED",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    carts[token] = []

    del confirmations[req.confirmation_id]

    return {
        "order_id": order_id,
        "status": "PLACED"
    }


# ---------- TRACK ORDER ----------

@app.get("/api/order/{order_id}")
def track_order(
    order_id: str,
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    order = orders.get(order_id)

    if not order or order["user"] != token:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return order


# ---------- CANCEL ORDER ----------

@app.post("/api/order/{order_id}/cancel")
def cancel_order(
    order_id: str,
    authorization: str | None = Header(default=None)
):
    token, profile = get_profile_from_header(authorization)

    order = orders.get(order_id)

    if not order or order["user"] != token:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["status"] not in ["PLACED", "ACCEPTED"]:
        raise HTTPException(
            status_code=400,
            detail="Order cannot be cancelled"
        )

    order["status"] = "CANCELLED"

    return order
