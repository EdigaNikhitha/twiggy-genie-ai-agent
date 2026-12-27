
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field
from uuid import uuid4
from datetime import datetime, timedelta, timezone

from data_loader import load_dataset

app = FastAPI(
    title="Twiggy Genie AI Food Agent",
    version="0.3.0"
)

# Load dataset
restaurants, dishes, intents = load_dataset()

# In-memory storage
users = {}
carts = {}
orders = {}
confirmations = {}

# Dataset lookup
restaurant_map = {
    r.get("id"): r for r in restaurants
}

dish_map = {
    d.get("id"): d for d in dishes
}


# -------------------------
# MODELS
# -------------------------

class Profile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = []
    city: str = "Bengaluru"
    budget: float = 500


class SearchRequest(BaseModel):
    query: str = ""
    city: str = "Bengaluru"
    diet: str = "veg"
    allergens: list[str] = []
    budget: float = 500
    cuisine: str = ""


class CartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class PreviewRequest(BaseModel):
    pass


class ConfirmRequest(BaseModel):
    confirmation_id: str


# -------------------------
# AUTH
# -------------------------

def get_user(authorization):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization required"
        )

    token = authorization.replace("Bearer ", "").strip()

    if token not in users:
        raise HTTPException(
            status_code=401,
            detail="Invalid token"
        )

    return users[token]


@app.post("/api/eval/token")
def eval_token(profile: Profile):
    token = str(uuid4())

    users[token] = profile.model_dump()
    carts[token] = []

    return {"token": token}


@app.post("/api/signup")
def signup(profile: Profile):
    token = str(uuid4())

    users[token] = profile.model_dump()
    carts[token] = []

    return {
        "message": "Signup successful",
        "token": token,
        "profile": users[token]
    }


@app.get("/api/profile")
def get_profile(
    authorization: str = Header(None)
):
    profile = get_user(authorization)
    return profile


# -------------------------
# RESTAURANTS
# -------------------------

@app.get("/")
def home():
    return {
        "message": "Twiggy Genie AI Food Agent API",
        "status": "running",
        "restaurants": len(restaurants),
        "dishes": len(dishes)
    }


@app.get("/api/restaurants")
def get_restaurants(city: str = ""):
    result = restaurants

    if city:
        result = [
            r for r in result
            if r.get("city", "").lower() == city.lower()
        ]

    return result


@app.get("/api/menu/{restaurant_id}")
def get_menu(restaurant_id: str):
    if restaurant_id not in restaurant_map:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    return [
        d for d in dishes
        if d.get("restaurant_id") == restaurant_id
    ]


# -------------------------
# DIET AND ALLERGEN SAFETY
# -------------------------

def safe_dish(dish, profile):
    diet = profile.get("diet", "veg").lower()
    veg_type = dish.get("veg_type", "").lower()

    if diet == "veg" and veg_type != "veg":
        return False

    if diet == "jain":
        if veg_type != "veg":
            return False

        if not dish.get("jain_friendly", False):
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


# -------------------------
# SEARCH
# -------------------------

@app.post("/api/search")
def search_food(
    request: SearchRequest,
    authorization: str = Header(None)
):
    profile = get_user(authorization)

    result = []

    for dish in dishes:
        restaurant = restaurant_map.get(
            dish.get("restaurant_id"), {}
        )

        if not safe_dish(dish, profile):
            continue

        if dish.get("price", 0) > request.budget:
            continue

        if request.city and restaurant.get("city", "").lower() != request.city.lower():
            continue

        if request.cuisine and restaurant.get("cuisine", "").lower() != request.cuisine.lower():
            continue

        query = request.query.lower()

        if query:
            text = (
                dish.get("name", "") + " " +
                restaurant.get("name", "") + " " +
                restaurant.get("cuisine", "")
            ).lower()

            if query not in text:
                continue

        result.append({
            "dish": dish,
            "restaurant": restaurant
        })

    return {
        "count": len(result),
        "results": result[:100]
    }


# -------------------------
# CART
# -------------------------

@app.post("/api/cart/add")
def add_to_cart(
    item: CartItem,
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    profile = get_user(authorization)

    dish = dish_map.get(item.dish_id)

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

    cart = carts.setdefault(token, [])

    for existing in cart:
        if existing["dish_id"] == item.dish_id:
            existing["quantity"] += item.quantity

            return {
                "message": "Cart quantity updated",
                "cart": cart
            }

    cart.append({
        "dish_id": item.dish_id,
        "quantity": item.quantity
    })

    return {
        "message": "Added to cart",
        "cart": cart
    }


@app.get("/api/cart")
def view_cart(
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    get_user(authorization)

    cart = carts.get(token, [])
    result = []
    total = 0

    for item in cart:
        dish = dish_map.get(item["dish_id"])

        if not dish:
            continue

        subtotal = dish.get("price", 0) * item["quantity"]
        total += subtotal

        result.append({
            "dish": dish,
            "quantity": item["quantity"],
            "subtotal": subtotal
        })

    return {
        "items": result,
        "total": total
    }


# -------------------------
# ORDER PREVIEW
# -------------------------

@app.post("/api/order/preview")
def preview_order(
    request: PreviewRequest,
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    profile = get_user(authorization)

    cart = carts.get(token, [])

    if not cart:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty"
        )

    total = 0

    for item in cart:
        dish = dish_map.get(item["dish_id"])

        if not dish:
            raise HTTPException(
                status_code=400,
                detail="Dish not found"
            )

        if not safe_dish(dish, profile):
            raise HTTPException(
                status_code=400,
                detail="Diet or allergen restriction"
            )

        total += dish.get("price", 0) * item["quantity"]

    if total > profile.get("budget", 500):
        raise HTTPException(
            status_code=400,
            detail="Order exceeds user budget"
        )

    confirmation_id = str(uuid4())

    confirmations[confirmation_id] = {
        "token": token,
        "total": total,
        "cart": list(cart),
        "expires": datetime.now(timezone.utc)
        + timedelta(minutes=5)
    }

    return {
        "confirmation_id": confirmation_id,
        "total": total,
        "items": cart,
        "expires_in_minutes": 5,
        "message": "Review and confirm before placing order"
    }


# -------------------------
# PLACE ORDER
# -------------------------

@app.post("/api/order/place")
def place_order(
    request: ConfirmRequest,
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    get_user(authorization)

    confirmation = confirmations.get(
        request.confirmation_id
    )

    if not confirmation:
        raise HTTPException(
            status_code=400,
            detail="Invalid confirmation ID"
        )

    if confirmation["token"] != token:
        raise HTTPException(
            status_code=403,
            detail="Confirmation belongs to another user"
        )

    if datetime.now(timezone.utc) > confirmation["expires"]:
        del confirmations[request.confirmation_id]

        raise HTTPException(
            status_code=400,
            detail="Confirmation expired. Preview again."
        )

    order_id = str(uuid4())

    orders[order_id] = {
        "order_id": order_id,
        "user_token": token,
        "items": confirmation["cart"],
        "total": confirmation["total"],
        "status": "confirmed",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    carts[token] = []
    del confirmations[request.confirmation_id]

    return {
        "message": "Order placed successfully",
        "order": orders[order_id]
    }


# -------------------------
# TRACK ORDER
# -------------------------

@app.get("/api/order/{order_id}")
def track_order(
    order_id: str,
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    get_user(authorization)

    order = orders.get(order_id)

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["user_token"] != token:
        raise HTTPException(
            status_code=403,
            detail="Not your order"
        )

    return order


# -------------------------
# CANCEL ORDER
# -------------------------

@app.post("/api/order/{order_id}/cancel")
def cancel_order(
    order_id: str,
    authorization: str = Header(None)
):
    token = authorization.replace("Bearer ", "").strip()
    get_user(authorization)

    order = orders.get(order_id)

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["user_token"] != token:
        raise HTTPException(
            status_code=403,
            detail="Not your order"
        )

    if order["status"] != "confirmed":
        raise HTTPException(
            status_code=400,
            detail="Order cannot be cancelled"
        )

    order["status"] = "cancelled"

    return {
        "message": "Order cancelled",
        "order": order
    }
