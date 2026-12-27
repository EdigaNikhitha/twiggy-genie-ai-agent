
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from typing import Optional

from data_loader import load_dataset

# MCP Server
from mcp.server.fastmcp import FastMCP


# ==========================================
# APPLICATION
# ==========================================

app = FastAPI(
    title="Twiggy Genie AI Food Agent",
    version="1.0.0",
    description="AI-powered food discovery and ordering API"
)

mcp = FastMCP("Twiggy Genie AI Food Agent")

restaurants, dishes, intents = load_dataset()

users = {}
carts = {}
orders = {}
confirmations = {}

restaurant_map = {
    r.get("id"): r for r in restaurants
}

dish_map = {
    d.get("id"): d for d in dishes
}


# ==========================================
# MODELS
# ==========================================

class Profile(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: float = 500


class SearchRequest(BaseModel):
    query: str = ""
    city: str = "Bengaluru"
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    budget: float = 500
    cuisine: str = ""


class CartItem(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class PreviewRequest(BaseModel):
    pass


class ConfirmRequest(BaseModel):
    confirmation_id: str


# ==========================================
# AUTHENTICATION
# ==========================================

def get_user(authorization: Optional[str]):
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


def get_token(authorization: Optional[str]):
    get_user(authorization)
    return authorization.replace("Bearer ", "").strip()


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
def get_profile(authorization: str = Header(None)):
    return get_user(authorization)


# ==========================================
# HOME
# ==========================================

@app.get("/")
def home():
    return {
        "project": "Twiggy Genie AI Food Agent",
        "status": "running",
        "restaurants": len(restaurants),
        "dishes": len(dishes),
        "test_intents": len(intents),
        "api_docs": "/docs",
        "mcp_endpoint": "/mcp"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "dataset_loaded": len(restaurants) > 0 and len(dishes) > 0
    }


# ==========================================
# RESTAURANTS
# ==========================================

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


# ==========================================
# DIET / ALLERGEN SAFETY
# ==========================================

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


# ==========================================
# SEARCH
# ==========================================

def search_food_data(
    query="",
    city="",
    diet="veg",
    allergens=None,
    budget=500,
    cuisine=""
):
    allergens = allergens or []
    result = []

    profile = {
        "diet": diet,
        "allergens": allergens
    }

    query = query.lower().strip()

    for dish in dishes:
        restaurant = restaurant_map.get(
            dish.get("restaurant_id"), {}
        )

        if not safe_dish(dish, profile):
            continue

        price = dish.get("price", 0)

        if price > budget:
            continue

        if city:
            if restaurant.get("city", "").lower() != city.lower():
                continue

        if cuisine:
            if restaurant.get("cuisine", "").lower() != cuisine.lower():
                continue

        if query:
            text = (
                dish.get("name", "") + " " +
                restaurant.get("name", "") + " " +
                restaurant.get("cuisine", "") + " " +
                restaurant.get("description", "")
            ).lower()

            if query not in text:
                continue

        result.append({
            "dish": dish,
            "restaurant": restaurant
        })

    return result


@app.post("/api/search")
def search_food(
    request: SearchRequest,
    authorization: str = Header(None)
):
    get_user(authorization)

    result = search_food_data(
        query=request.query,
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget,
        cuisine=request.cuisine
    )

    return {
        "count": len(result),
        "results": result[:100]
    }


# ==========================================
# CART
# ==========================================

@app.post("/api/cart/add")
def add_to_cart(
    item: CartItem,
    authorization: str = Header(None)
):
    token = get_token(authorization)
    profile = users[token]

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

    if dish.get("price", 0) * item.quantity > profile.get("budget", 500):
        raise HTTPException(
            status_code=400,
            detail="Dish quantity exceeds budget"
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
def view_cart(authorization: str = Header(None)):
    token = get_token(authorization)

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


@app.delete("/api/cart")
def clear_cart(authorization: str = Header(None)):
    token = get_token(authorization)
    carts[token] = []

    return {"message": "Cart cleared"}


# ==========================================
# RESTAURANT OPEN CHECK
# ==========================================

def restaurant_open(restaurant):
    return restaurant.get("is_open", True)


# ==========================================
# ORDER PREVIEW
# ==========================================

@app.post("/api/order/preview")
def preview_order(
    request: PreviewRequest,
    authorization: str = Header(None)
):
    token = get_token(authorization)
    profile = users[token]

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

        restaurant = restaurant_map.get(
            dish.get("restaurant_id"), {}
        )

        if not restaurant_open(restaurant):
            raise HTTPException(
                status_code=400,
                detail="Restaurant is currently closed"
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


# ==========================================
# PLACE ORDER
# ==========================================

@app.post("/api/order/place")
def place_order(
    request: ConfirmRequest,
    authorization: str = Header(None)
):
    token = get_token(authorization)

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


# ==========================================
# TRACK ORDER
# ==========================================

@app.get("/api/order/{order_id}")
def track_order(
    order_id: str,
    authorization: str = Header(None)
):
    token = get_token(authorization)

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


# ==========================================
# CANCEL ORDER
# ==========================================

@app.post("/api/order/{order_id}/cancel")
def cancel_order(
    order_id: str,
    authorization: str = Header(None)
):
    token = get_token(authorization)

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


# ==========================================
# MCP TOOLS
# ==========================================

@mcp.tool()
def search_restaurants(
    city: str = "Bengaluru",
    cuisine: str = "",
    query: str = ""
) -> list:
    """Search restaurants by city, cuisine and name."""

    results = []

    for restaurant in restaurants:
        if city and restaurant.get("city", "").lower() != city.lower():
            continue

        if cuisine and restaurant.get("cuisine", "").lower() != cuisine.lower():
            continue

        if query:
            text = (
                restaurant.get("name", "") + " " +
                restaurant.get("description", "")
            ).lower()

            if query.lower() not in text:
                continue

        results.append(restaurant)

    return results[:50]


@mcp.tool()
def get_menu(restaurant_id: str) -> list:
    """Get restaurant menu using restaurant ID."""

    if restaurant_id not in restaurant_map:
        return []

    return [
        dish for dish in dishes
        if dish.get("restaurant_id") == restaurant_id
    ]


@mcp.tool()
def add_to_cart(
    user_token: str,
    dish_id: str,
    quantity: int = 1
) -> dict:
    """Add a dish to cart after diet and allergen safety checks."""

    profile = get_user("Bearer " + user_token)

    if quantity < 1 or quantity > 20:
        return {"error": "Quantity must be between 1 and 20"}

    dish = dish_map.get(dish_id)

    if not dish:
        return {"error": "Dish not found"}

    if not safe_dish(dish, profile):
        return {"error": "Diet or allergen restriction"}

    if dish.get("price", 0) * quantity > profile.get("budget", 500):
        return {"error": "Dish quantity exceeds budget"}

    cart = carts.setdefault(user_token, [])

    for item in cart:
        if item["dish_id"] == dish_id:
            item["quantity"] += quantity

            return {
                "message": "Cart quantity updated",
                "cart": cart
            }

    cart.append({
        "dish_id": dish_id,
        "quantity": quantity
    })

    return {
        "message": "Added to cart",
        "cart": cart
    }


@mcp.tool()
def view_cart(user_token: str) -> dict:
    """View cart items and total price."""

    get_user("Bearer " + user_token)

    cart = carts.get(user_token, [])
    items = []
    total = 0

    for item in cart:
        dish = dish_map.get(item["dish_id"])

        if not dish:
            continue

        subtotal = dish.get("price", 0) * item["quantity"]
        total += subtotal

        items.append({
            "dish": dish,
            "quantity": item["quantity"],
            "subtotal": subtotal
        })

    return {
        "items": items,
        "total": total
    }


@mcp.tool()
def preview_order(user_token: str) -> dict:
    """Preview order total and create a five-minute confirmation ID."""

    profile = get_user("Bearer " + user_token)
    cart = carts.get(user_token, [])

    if not cart:
        return {"error": "Cart is empty"}

    total = 0

    for item in cart:
        dish = dish_map.get(item["dish_id"])

        if not dish:
            return {"error": "Dish not found"}

        if not safe_dish(dish, profile):
            return {"error": "Diet or allergen restriction"}

        restaurant = restaurant_map.get(
            dish.get("restaurant_id"), {}
        )

        if not restaurant_open(restaurant):
            return {"error": "Restaurant is currently closed"}

        total += dish.get("price", 0) * item["quantity"]

    if total > profile.get("budget", 500):
        return {"error": "Order exceeds user budget"}

    confirmation_id = str(uuid4())

    confirmations[confirmation_id] = {
        "token": user_token,
        "total": total,
        "cart": list(cart),
        "expires": datetime.now(timezone.utc)
        + timedelta(minutes=5)
    }

    return {
        "confirmation_id": confirmation_id,
        "total": total,
        "items": cart,
        "message": "Explicit user confirmation required"
    }


@mcp.tool()
def place_order(
    user_token: str,
    confirmation_id: str
) -> dict:
    """Place order only after valid preview confirmation."""

    get_user("Bearer " + user_token)

    confirmation = confirmations.get(confirmation_id)

    if not confirmation:
        return {"error": "Invalid confirmation ID"}

    if confirmation["token"] != user_token:
        return {"error": "Confirmation belongs to another user"}

    if datetime.now(timezone.utc) > confirmation["expires"]:
        del confirmations[confirmation_id]
        return {"error": "Confirmation expired"}

    order_id = str(uuid4())

    orders[order_id] = {
        "order_id": order_id,
        "user_token": user_token,
        "items": confirmation["cart"],
        "total": confirmation["total"],
        "status": "confirmed",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    carts[user_token] = []
    del confirmations[confirmation_id]

    return orders[order_id]


@mcp.tool()
def track_order(
    user_token: str,
    order_id: str
) -> dict:
    """Track order status."""

    get_user("Bearer " + user_token)

    order = orders.get(order_id)

    if not order:
        return {"error": "Order not found"}

    if order["user_token"] != user_token:
        return {"error": "Not your order"}

    return order


@mcp.tool()
def cancel_order(
    user_token: str,
    order_id: str
) -> dict:
    """Cancel a confirmed order."""

    get_user("Bearer " + user_token)

    order = orders.get(order_id)

    if not order:
        return {"error": "Order not found"}

    if order["user_token"] != user_token:
        return {"error": "Not your order"}

    if order["status"] != "confirmed":
        return {"error": "Order cannot be cancelled"}

    order["status"] = "cancelled"

    return order


# ==========================================
# MCP STREAMABLE HTTP
# ==========================================

app.mount("/mcp", mcp.streamable_http_app())
