import json
import traceback
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware

from backend.database import get_connection, init_db
from backend.seed import seed_database
from backend.auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)
from backend.chat_service import run_chat, stream_chat

app = FastAPI(
    title="Twiggy Commerce API",
    description="Food ordering API for Twiggy Genie",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
       allow_origins=[
        "https://twiggy-genie-fwab.onrender.com",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175"
    ],

    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
@app.on_event("startup")
def startup_event():
    print("Initializing Twiggy database...")

    init_db()
    seed_database()

    print("Twiggy database initialized successfully!")
def normalize_allergens(value):
    if not value:
        return set()

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                value = parsed
            else:
                value = [parsed]
        except json.JSONDecodeError:
            value = value.replace(",", ";").split(";")

    aliases = {
        "peanut": "peanuts",
        "peanuts": "peanuts",
        "milk": "dairy",
        "dairy": "dairy",
        "milk products": "dairy",
        "egg": "eggs",
        "eggs": "eggs",
        "tree nut": "tree nuts",
        "tree_nut": "tree nuts",
        "tree nuts": "tree nuts",
        "soy": "soy",
        "soya": "soy",
        "soybean": "soy",
        "wheat": "wheat",
        "gluten": "gluten",
    }

    normalized = set()

    for item in value:
        name = str(item).strip().lower()
        if name:
            normalized.add(aliases.get(name, name))

    return normalized


# Request models
class SignupRequest(BaseModel):
    name: str = Field(min_length=2)
    email: str
    password: str = Field(min_length=6)
    city: str
    address: str | None = None
    diet: str = "veg"
    allergens: list[str] = []
    default_budget: float = Field(default=500, gt=0)


class LoginRequest(BaseModel):
    email: str
    password: str

class EvalTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = []
    city: str
    budget: float = Field(default=500, gt=0)


class UpdateProfileRequest(BaseModel):
    address: str | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    default_budget: float | None = Field(default=None, gt=0)


# Home
@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "Backend Running Successfully"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


# Signup API
@app.post("/api/auth/signup")
def signup(data: SignupRequest):
    conn = get_connection()

    existing = conn.execute(
        "SELECT id FROM users WHERE email = ?",
        (data.email.lower(),)
    ).fetchone()

    if existing:
        conn.close()
        raise HTTPException(status_code=409, detail="Email already registered")

    diet = data.diet.lower()
    if diet not in ["veg", "nonveg", "jain", "eggetarian"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Invalid diet preference")

    cursor = conn.execute(
        """
        INSERT INTO users
        (name, email, password_hash, address, diet, allergens, city, default_budget)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data.name,
            data.email.lower(),
            hash_password(data.password),
            data.address,
            diet,
            json.dumps(data.allergens),
            data.city,
            data.default_budget
        )
    )

    user_id = cursor.lastrowid
    conn.commit()
    conn.close()

    token = create_access_token(user_id)

    return {
        "message": "Signup successful",
        "user_id": user_id,
        "token": token
    }


# Login API
@app.post("/api/auth/login")
def login(data: LoginRequest):
    conn = get_connection()

    user = conn.execute(
        "SELECT * FROM users WHERE email = ?",
        (data.email.lower(),)
    ).fetchone()

    conn.close()

    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user["id"])

    return {
        "message": "Login successful",
        "user_id": user["id"],
        "token": token
    }


# Evaluation Token API
@app.post("/api/eval/token")
def create_eval_token(data: EvalTokenRequest):
    diet = data.diet.lower()

    if diet not in ["veg", "jain", "eggetarian", "nonveg"]:
        raise HTTPException(status_code=400, detail="Invalid diet")

    conn = get_connection()

    email = f"eval_{secrets.token_hex(12)}@twiggy.local"
    password = secrets.token_urlsafe(24)

    cursor = conn.execute(
        """
        INSERT INTO users
        (name, email, password_hash, address, diet, allergens, city, default_budget)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "Evaluation User",
            email,
            hash_password(password),
            None,
            diet,
            json.dumps(data.allergens),
            data.city,
            data.budget
        )
    )

    user_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "token": create_access_token(user_id)
    }


# 1. Search Restaurants
@app.get("/api/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float = Query(0, ge=0, le=5),
    max_price: float | None = Query(None, gt=0),
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    open_only: bool = True
):
    conn = get_connection()

    query = """
        SELECT DISTINCT r.*
        FROM restaurants r
    """

    conditions = ["r.rating >= ?"]
    params = [min_rating]

    if veg_type or jain_friendly is not None or max_price is not None:
        query += " JOIN dishes d ON r.id = d.restaurant_id"

    if city:
        conditions.append("LOWER(r.city) = LOWER(?)")
        params.append(city)

    if cuisine:
        conditions.append("LOWER(r.cuisine) LIKE LOWER(?)")
        params.append(f"%{cuisine}%")

    if open_only:
        conditions.append("r.is_open = 1")

    if veg_type:
        conditions.append("d.veg_type = ?")
        params.append(veg_type.lower())

    if jain_friendly is not None:
        conditions.append("d.jain_friendly = ?")
        params.append(int(jain_friendly))

    if max_price is not None:
        conditions.append("d.price <= ?")
        params.append(max_price)

    query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY r.rating DESC"

    results = conn.execute(query, params).fetchall()
    conn.close()

    return {
        "count": len(results),
        "restaurants": [dict(row) for row in results]
    }


# 2. Get Restaurant Menu
@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str):
    conn = get_connection()

    restaurant = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?",
        (restaurant_id,)
    ).fetchone()

    if not restaurant:
        conn.close()
        raise HTTPException(status_code=404, detail="Restaurant not found")

    dishes = conn.execute(
        """
        SELECT * FROM dishes
        WHERE restaurant_id = ?
        ORDER BY rating DESC
        """,
        (restaurant_id,)
    ).fetchall()

    conn.close()

    return {
        "restaurant": dict(restaurant),
        "menu_count": len(dishes),
        "menu": [dict(dish) for dish in dishes]
    }


# 3. Search Food Dishes
@app.get("/api/dishes/search")
def search_dishes(
    city: str | None = None,
    veg_type: str | None = None,
    max_price: float | None = Query(None, gt=0),
    max_spice_level: int | None = Query(None, ge=1, le=5),
    min_rating: float = Query(0, ge=0, le=5),
    jain_friendly: bool | None = None
):
    conn = get_connection()

    query = """
        SELECT d.*, r.name AS restaurant_name,
               r.city, r.is_open
        FROM dishes d
        JOIN restaurants r
        ON d.restaurant_id = r.id
        WHERE r.is_open = 1
        AND d.rating >= ?
    """

    params = [min_rating]

    if city:
        query += " AND LOWER(r.city) = LOWER(?)"
        params.append(city)

    if veg_type:
        query += " AND d.veg_type = ?"
        params.append(veg_type.lower())

    if max_price is not None:
        query += " AND d.price <= ?"
        params.append(max_price)

    if max_spice_level is not None:
        query += " AND d.spice_level <= ?"
        params.append(max_spice_level)

    if jain_friendly is not None:
        query += " AND d.jain_friendly = ?"
        params.append(int(jain_friendly))

    query += " ORDER BY d.rating DESC"

    results = conn.execute(query, params).fetchall()
    conn.close()

    return {
        "count": len(results),
        "dishes": [dict(row) for row in results]
    }


# User Profile API

@app.get("/api/profile")
def get_profile(authorization: str | None = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")

    token = authorization.split(" ", 1)[1]
    payload = decode_access_token(token)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user_id = int(payload["sub"])

    conn = get_connection()
    user = conn.execute(
        """
        SELECT id, name, email, address, diet, allergens, city, default_budget
        FROM users WHERE id = ?
        """,
        (user_id,)
    ).fetchone()
    conn.close()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    profile = dict(user)
    profile["allergens"] = json.loads(profile["allergens"])

    return {"profile": profile}


# Update User Profile API

@app.put("/api/profile")
def update_profile(
    data: UpdateProfileRequest,
    authorization: str | None = Header(None)
):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")

    token = authorization.split(" ", 1)[1]
    payload = decode_access_token(token)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user_id = int(payload["sub"])

    if data.diet is not None:
        diet = data.diet.lower()
        if diet not in ["veg", "nonveg", "jain", "eggetarian"]:
            raise HTTPException(status_code=400, detail="Invalid diet preference")

    conn = get_connection()

    user = conn.execute(
        "SELECT id FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    updates = []
    params = []

    if data.address is not None:
        updates.append("address = ?")
        params.append(data.address)

    if data.diet is not None:
        updates.append("diet = ?")
        params.append(data.diet.lower())

    if data.allergens is not None:
        updates.append("allergens = ?")
        params.append(json.dumps(data.allergens))

    if data.city is not None:
        updates.append("city = ?")
        params.append(data.city)

    if data.default_budget is not None:
        updates.append("default_budget = ?")
        params.append(data.default_budget)

    if updates:
        params.append(user_id)
        conn.execute(
            f"UPDATE users SET {', '.join(updates)} WHERE id = ?",
            params
        )
        conn.commit()

    updated_user = conn.execute(
        """
        SELECT id, name, email, address, diet, allergens, city, default_budget
        FROM users WHERE id = ?
        """,
        (user_id,)
    ).fetchone()

    conn.close()

    profile = dict(updated_user)
    profile["allergens"] = json.loads(profile["allergens"])

    return {
        "message": "Profile updated successfully",
        "profile": profile
    }


# ==============================
# CART API
# ==============================

def get_current_user_id(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")

    token = authorization.split(" ", 1)[1]
    payload = decode_access_token(token)

    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return int(payload["sub"])


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=1, le=50)


@app.post("/api/cart/add")
def add_to_cart(
    data: AddToCartRequest,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    user = conn.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    dish = conn.execute(
        """
        SELECT d.*, r.is_open
        FROM dishes d
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE d.id = ?
        """,
        (data.dish_id,)
    ).fetchone()

    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    if not dish:
        conn.close()
        raise HTTPException(status_code=404, detail="Dish not found")

    if not dish["is_open"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Restaurant is closed")

    diet = user["diet"].lower()
    veg_type = (dish["veg_type"] or "").lower()

    allowed_types = {
        "veg": ["veg"],
        "eggetarian": ["veg", "egg"],
        "nonveg": ["veg", "egg", "nonveg"],
        "jain": ["veg"]
    }

    if diet == "jain":
        if not dish["jain_friendly"]:
            conn.close()
            raise HTTPException(
                status_code=400,
                detail="Dish is not Jain friendly"
            )
    elif veg_type not in allowed_types.get(diet, []):
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Dish violates {diet} preference"
        )

    user_allergens = normalize_allergens(user["allergens"])
    dish_allergens = normalize_allergens(dish["allergens"])

    if user_allergens.intersection(dish_allergens):
        conn.close()
        raise HTTPException(
            status_code=400,
            detail="Dish contains your allergen"
        )

    cart = conn.execute(
        "SELECT id FROM carts WHERE user_id = ? AND status = 'active'",
        (user_id,)
    ).fetchone()

    if not cart:
        cursor = conn.execute(
            "INSERT INTO carts (user_id) VALUES (?)",
            (user_id,)
        )
        cart_id = cursor.lastrowid
    else:
        cart_id = cart["id"]

    conn.execute(
        """
        INSERT INTO cart_items (cart_id, dish_id, quantity)
        VALUES (?, ?, ?)
        ON CONFLICT(cart_id, dish_id)
        DO UPDATE SET quantity = quantity + excluded.quantity
        """,
        (cart_id, data.dish_id, data.quantity)
    )

    conn.commit()
    conn.close()

    return {"message": "Dish added to cart successfully"}


@app.get("/api/cart")
def view_cart(authorization: str | None = Header(None)):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    cart = conn.execute(
        "SELECT id FROM carts WHERE user_id = ? AND status = 'active'",
        (user_id,)
    ).fetchone()

    if not cart:
        conn.close()
        return {"items": [], "total": 0}

    items = conn.execute(
        """
        SELECT ci.dish_id, d.name, d.price, ci.quantity,
               (d.price * ci.quantity) AS subtotal
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        WHERE ci.cart_id = ?
        """,
        (cart["id"],)
    ).fetchall()

    conn.close()

    return {
        "items": [dict(item) for item in items],
        "total": sum(item["subtotal"] for item in items)
    }


@app.put("/api/cart/item/{dish_id}")
def update_cart_item(
    dish_id: str,
    data: UpdateCartItemRequest,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    item = conn.execute(
        """
        SELECT ci.id
        FROM cart_items ci
        JOIN carts c ON c.id = ci.cart_id
        WHERE c.user_id = ? AND c.status = 'active'
        AND ci.dish_id = ?
        """,
        (user_id, dish_id)
    ).fetchone()

    if not item:
        conn.close()
        raise HTTPException(status_code=404, detail="Cart item not found")

    conn.execute(
        "UPDATE cart_items SET quantity = ? WHERE id = ?",
        (data.quantity, item["id"])
    )

    conn.commit()
    conn.close()

    return {"message": "Cart quantity updated successfully"}


@app.delete("/api/cart/item/{dish_id}")
def remove_cart_item(
    dish_id: str,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    cursor = conn.execute(
        """
        DELETE FROM cart_items
        WHERE dish_id = ?
        AND cart_id IN (
            SELECT id FROM carts
            WHERE user_id = ? AND status = 'active'
        )
        """,
        (dish_id, user_id)
    )

    conn.commit()
    conn.close()

    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Cart item not found")

    return {"message": "Dish removed from cart successfully"}



# ==============================
# PREVIEW ORDER API
# ==============================

@app.post("/api/orders/preview")
def preview_order(authorization: str | None = Header(None)):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        if not user["address"]:
            raise HTTPException(
                status_code=400,
                detail="Please update your delivery address first"
            )

        cart = conn.execute(
            """
            SELECT id FROM carts
            WHERE user_id = ? AND status = 'active'
            """,
            (user_id,)
        ).fetchone()

        if not cart:
            raise HTTPException(status_code=400, detail="Cart is empty")

        items = conn.execute(
            """
            SELECT ci.dish_id, d.name, d.price, d.allergens,
                   d.veg_type, d.jain_friendly, ci.quantity,
                   r.is_open,
                   (d.price * ci.quantity) AS subtotal
            FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE ci.cart_id = ?
            """,
            (cart["id"],)
        ).fetchall()

        if not items:
            raise HTTPException(status_code=400, detail="Cart is empty")

        user_allergens = normalize_allergens(user["allergens"])
        total = 0

        for item in items:
            if not item["is_open"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Restaurant for {item['name']} is closed"
                )

            
            diet = (user["diet"] or "").lower()
            veg_type = (item["veg_type"] or "").lower()

            allowed_types = {
                "veg": ["veg"],
                "eggetarian": ["veg", "egg"],
                "nonveg": ["veg", "egg", "nonveg"],
                "jain": ["veg"]
            }

            if diet not in allowed_types:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid diet preference"
                )

            if veg_type not in allowed_types[diet]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} violates {diet} preference"
                )

            if diet == "jain" and not item["jain_friendly"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} is not Jain friendly"
                )


            dish_allergens = normalize_allergens(item["allergens"])

            if user_allergens.intersection(dish_allergens):
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} contains your allergen"
                )

            total += item["subtotal"]

        # Create confirmation record.
        # Orders above Rs. 2000 require additional approval.
        confirmation_id = secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)

        over_limit = total > 2000
        approved = 0 if over_limit else 1

        conn.execute(
            """
            INSERT INTO order_confirmations
            (id, user_id, cart_id, total, expires_at, over_limit_approved)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                confirmation_id,
                user_id,
                cart["id"],
                total,
                expires_at.isoformat(),
                approved
            )
        )

        conn.commit()

        return {
            "message": (
                "Additional approval required because order exceeds Rs. 2000."
                if over_limit
                else "Order preview created. Confirm before placing order."
            ),
            "confirmation_id": confirmation_id,
            "expires_in_minutes": 5,
            "delivery_address": user["address"],
            "items": [dict(item) for item in items],
            "total": round(total, 2),
            "requires_user_confirmation": True,
            "requires_additional_confirmation": over_limit,
            "over_limit_approved": bool(approved)
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==============================
# APPROVE ORDER ABOVE RS. 2000
# ==============================

class ApproveOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=20)


@app.post("/api/orders/approve-over-limit")
def approve_order_over_limit(
    data: ApproveOrderRequest,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        confirmation = conn.execute(
            """
            SELECT * FROM order_confirmations
            WHERE id = ? AND user_id = ?
            """,
            (data.confirmation_id, user_id)
        ).fetchone()

        if not confirmation:
            raise HTTPException(
                status_code=400,
                detail="Invalid confirmation ID"
            )

        if confirmation["used_at"] is not None:
            raise HTTPException(
                status_code=400,
                detail="Confirmation ID already used"
            )

        expiry = datetime.fromisoformat(confirmation["expires_at"])

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) >= expiry:
            raise HTTPException(
                status_code=400,
                detail="Confirmation ID expired. Preview your order again."
            )

        if confirmation["total"] <= 2000:
            raise HTTPException(
                status_code=400,
                detail="Additional approval is not required."
            )

        cart = conn.execute(
            """
            SELECT id FROM carts
            WHERE id = ? AND user_id = ? AND status = 'active'
            """,
            (confirmation["cart_id"], user_id)
        ).fetchone()

        if not cart:
            raise HTTPException(
                status_code=400,
                detail="Active cart not found."
            )

        current_total = conn.execute(
            """
            SELECT COALESCE(SUM(d.price * ci.quantity), 0) AS total
            FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            WHERE ci.cart_id = ?
            """,
            (cart["id"],)
        ).fetchone()["total"]

        if abs(current_total - confirmation["total"]) > 0.001:
            raise HTTPException(
                status_code=400,
                detail="Cart changed. Please preview your order again."
            )

        conn.execute(
            """
            UPDATE order_confirmations
            SET over_limit_approved = 1
            WHERE id = ? AND user_id = ?
            """,
            (data.confirmation_id, user_id)
        )

        conn.commit()

        return {
            "message": "Additional order amount approved successfully.",
            "approved": True,
            "total": round(current_total, 2),
            "confirmation_id": data.confirmation_id
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ==============================
# PLACE ORDER API
# ==============================


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=20)



@app.post("/api/orders/place")
def place_order(
    data: PlaceOrderRequest,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        confirmation = conn.execute(
            """
            SELECT * FROM order_confirmations
            WHERE id = ? AND user_id = ?
            """,
            (data.confirmation_id, user_id)
        ).fetchone()

        if not confirmation:
            raise HTTPException(
                status_code=400,
                detail="Invalid confirmation ID"
            )

        if confirmation["used_at"] is not None:
            raise HTTPException(
                status_code=400,
                detail="Confirmation ID already used"
            )

        expiry = datetime.fromisoformat(confirmation["expires_at"])

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) >= expiry:
            raise HTTPException(
                status_code=400,
                detail="Confirmation ID expired. Preview your order again."
            )

        if confirmation["total"] > 2000 and not confirmation["over_limit_approved"]:
            raise HTTPException(
                status_code=403,
                detail="Additional user approval required for orders above Rs. 2000."
            )

        user = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

        if not user or not user["address"]:
            raise HTTPException(
                status_code=400,
                detail="Delivery address is missing"
            )

        cart = conn.execute(
            """
            SELECT id FROM carts
            WHERE id = ? AND user_id = ? AND status = 'active'
            """,
            (confirmation["cart_id"], user_id)
        ).fetchone()

        if not cart:
            raise HTTPException(
                status_code=400,
                detail="Active cart not found"
            )

        items = conn.execute(
            """
            SELECT ci.dish_id, d.name, d.price, d.allergens,
                   d.veg_type, d.jain_friendly, ci.quantity,
                   r.is_open,
                   (d.price * ci.quantity) AS subtotal
            FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE ci.cart_id = ?
            """,
            (cart["id"],)
        ).fetchall()

        if not items:
            raise HTTPException(
                status_code=400,
                detail="Cart is empty"
            )

        user_allergens = normalize_allergens(user["allergens"])

        for item in items:
            if not item["is_open"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Restaurant for {item['name']} is closed"
                )

            diet = (user["diet"] or "").lower()
            veg_type = (item["veg_type"] or "").lower()

            allowed_types = {
                "veg": ["veg"],
                "eggetarian": ["veg", "egg"],
                "nonveg": ["veg", "egg", "nonveg"],
                "jain": ["veg"]
            }

            if diet not in allowed_types:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid diet preference"
                )

            if veg_type not in allowed_types[diet]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} violates {diet} preference"
                )

            if diet == "jain" and not item["jain_friendly"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} is not Jain friendly"
                )

            dish_allergens = normalize_allergens(item["allergens"])

            if user_allergens.intersection(dish_allergens):
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['name']} contains your allergen"
                )

        current_total = sum(item["subtotal"] for item in items)

        if abs(current_total - confirmation["total"]) > 0.001:
            raise HTTPException(
                status_code=400,
                detail="Cart changed. Please preview your order again."
            )

        cursor = conn.execute(
            """
            INSERT INTO orders
            (user_id, confirmation_id, total, delivery_address, status)
            VALUES (?, ?, ?, ?, 'PLACED')
            """,
            (
                user_id,
                data.confirmation_id,
                current_total,
                user["address"]
            )
        )

        order_id = cursor.lastrowid

        for item in items:
            conn.execute(
                """
                INSERT INTO order_items
                (order_id, dish_id, dish_name, price, quantity, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["dish_id"],
                    item["name"],
                    item["price"],
                    item["quantity"],
                    item["subtotal"]
                )
            )

        conn.execute(
            """
            UPDATE order_confirmations
            SET used_at = ?
            WHERE id = ? AND used_at IS NULL
            """,
            (
                datetime.now(timezone.utc).isoformat(),
                data.confirmation_id
            )
        )

        conn.execute(
            "UPDATE carts SET status = 'ordered' WHERE id = ?",
            (cart["id"],)
        )

        conn.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order_id,
            "status": "PLACED",
            "total": round(current_total, 2),
            "delivery_address": user["address"]
        }

    except Exception:
        conn.rollback()
        raise

   
        conn.commit()

        return {
            "message": "Order placed successfully!",
            "order_id": order_id,
            "status": "PLACED",
            "total": round(current_total, 2),
            "delivery_address": user["address"]
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()



# ==============================
# ORDER TRACKING API
# ==============================

@app.get("/api/orders/{order_id}/track")
def track_order(
    order_id: int,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        order = conn.execute(
            """
            SELECT id, status, total, delivery_address, created_at
            FROM orders
            WHERE id = ? AND user_id = ?
            """,
            (order_id, user_id)
        ).fetchone()

        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        items = conn.execute(
            """
            SELECT dish_id, dish_name, price, quantity, subtotal
            FROM order_items
            WHERE order_id = ?
            """,
            (order_id,)
        ).fetchall()

        return {
            "order": dict(order),
            "items": [dict(item) for item in items]
        }

    finally:
        conn.close()


# ==============================
# GET LATEST ORDER API (NEW)
# ==============================

@app.get("/api/orders/latest")
def get_latest_order(
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        order = conn.execute(
            """
            SELECT id, status, total, delivery_address, created_at
            FROM orders
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id,)
        ).fetchone()

        if not order:
            return {"order": None, "items": []}

        items = conn.execute(
            """
            SELECT dish_id, dish_name, price, quantity, subtotal
            FROM order_items
            WHERE order_id = ?
            """,
            (order["id"],)
        ).fetchall()

        return {
            "order": dict(order),
            "items": [dict(item) for item in items]
        }

    finally:
        conn.close()


# ==============================
# ORDER STATUS SIMULATOR
# ==============================

@app.post("/api/orders/{order_id}/simulate-next")
def simulate_order_status(
    order_id: int,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        order = conn.execute(
            """
            SELECT id, status
            FROM orders
            WHERE id = ? AND user_id = ?
            """,
            (order_id, user_id)
        ).fetchone()

        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        transitions = {
            "PLACED": "ACCEPTED",
            "ACCEPTED": "PREPARING",
            "PREPARING": "OUT_FOR_DELIVERY",
            "OUT_FOR_DELIVERY": "DELIVERED"
        }

        current_status = order["status"]

        if current_status == "DELIVERED":
            return {
                "message": "Order is already delivered",
                "order_id": order_id,
                "status": current_status
            }

        next_status = transitions[current_status]

        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (next_status, order_id)
        )
        conn.commit()

        return {
            "message": "Order status updated successfully",
            "order_id": order_id,
            "previous_status": current_status,
            "status": next_status
        }

    finally:
        conn.close()

# ==============================
# CANCEL ORDER API
# ==============================

@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)
    conn = get_connection()

    try:
        order = conn.execute(
            """
            SELECT id, status
            FROM orders
            WHERE id = ? AND user_id = ?
            """,
            (order_id, user_id)
        ).fetchone()

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        current_status = order["status"]

        if current_status not in ["PLACED", "ACCEPTED"]:
            raise HTTPException(
                status_code=400,
                detail="Order cannot be cancelled at this stage"
            )

        conn.execute(
            """
            UPDATE orders
            SET status = 'CANCELLED'
            WHERE id = ? AND user_id = ?
            """,
            (order_id, user_id)
        )

        conn.commit()

        return {
            "message": "Order cancelled successfully",
            "order_id": order_id,
            "previous_status": current_status,
            "status": "CANCELLED"
        }

    finally:
        conn.close()

# ==============================
# TWIGGY GENIE CHAT API
# ==============================


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)


@app.post("/api/chat")
def chat_endpoint(
    data: ChatRequest,
    authorization: str | None = Header(None)
):
    user_id = get_current_user_id(authorization)

    try:
        token = authorization.split(" ", 1)[1]

        result = run_chat(
            data.message,
            token,
            data.history
        )

        return result

    except HTTPException:
        raise

    except Exception as error:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="Twiggy Genie could not process the message. Check MCP server and Gemini API."
        )


@app.post("/api/chat/stream")
async def chat_stream_endpoint(
    data: ChatRequest,
    authorization: str | None = Header(None)
):
    get_current_user_id(authorization)

    token = authorization.split(" ", 1)[1]

    async def event_generator():
        try:
            async for event in stream_chat(
                data.message,
                token,
                data.history
            ):
                yield (
                    "data: "
                    + json.dumps(event, ensure_ascii=False)
                    + "\n\n"
                )

            yield "data: {\"type\":\"done\"}\n\n"

        except Exception:
            traceback.print_exc()

            yield (
                "data: "
                + json.dumps({
                    "type": "error",
                    "message": "Streaming failed. Please try again."
                })
                + "\n\n"
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
