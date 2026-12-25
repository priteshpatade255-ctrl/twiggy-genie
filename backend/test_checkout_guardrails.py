
import requests
import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone

API = "http://127.0.0.1:8000"
DB_PATH = Path(__file__).resolve().parent.parent / "twiggy.db"


def create_user(diet, allergens=None):
    email = f"checkout_{uuid.uuid4().hex[:8]}@twiggy.local"
    password = "TestPass123"

    signup = requests.post(
        f"{API}/api/auth/signup",
        json={
            "name": "Checkout Test",
            "email": email,
            "password": password,
            "city": "Mumbai",
            "address": "Mumbai",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": 1000
        }
    )
    signup.raise_for_status()

    login = requests.post(
        f"{API}/api/auth/login",
        json={"email": email, "password": password}
    )
    login.raise_for_status()

    return login.json()["token"], email


def insert_test_cart(token, email, dish_type=None, allergen=None):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        user = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if not user:
            print("Test user not found")
            return None

        user_id = user["id"]

        if allergen:
            dishes = conn.execute(
                """
                SELECT d.id, d.allergens
                FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE r.is_open = 1
                """
            ).fetchall()

            dish = None

            for row in dishes:
                try:
                    values = json.loads(row["allergens"])
                except (TypeError, json.JSONDecodeError):
                    values = []

                if allergen.lower() in [
                    str(x).lower() for x in (values or [])
                ]:
                    dish = row
                    break

        else:
            dish = conn.execute(
                """
                SELECT d.id, d.allergens
                FROM dishes d
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE d.veg_type = ?
                AND r.is_open = 1
                LIMIT 1
                """,
                (dish_type,)
            ).fetchone()

        if not dish:
            print("Suitable test dish not found")
            return None

        cart = conn.execute(
            """
            INSERT INTO carts (user_id, status)
            VALUES (?, 'active')
            """,
            (user_id,)
        )

        cart_id = cart.lastrowid

        conn.execute(
            """
            INSERT INTO cart_items (cart_id, dish_id, quantity)
            VALUES (?, ?, 1)
            """,
            (cart_id, dish["id"])
        )

        conn.commit()

        print("Test dish inserted:", dish["id"])
        return dish["id"]

    finally:
        conn.close()


def preview(token):
    return requests.post(
        f"{API}/api/orders/preview",
        headers={"Authorization": f"Bearer {token}"}
    )


def place(token, confirmation_id):
    return requests.post(
        f"{API}/api/orders/place",
        headers={"Authorization": f"Bearer {token}"},
        json={"confirmation_id": confirmation_id}
    )


def check(name, response, expected):
    passed = response.status_code == expected

    print(
        f"{name}: {'PASS' if passed else 'FAIL'} "
        f"(HTTP {response.status_code}, expected {expected})"
    )
    print(response.text)


def test_eggetarian_preview():
    print("\n--- EGGETARIAN NONVEG PREVIEW ---")

    token, email = create_user("eggetarian")
    dish = insert_test_cart(token, email, dish_type="nonveg")

    if dish:
        check("Eggetarian Preview Block", preview(token), 400)


def test_jain_preview():
    print("\n--- JAIN NONVEG PREVIEW ---")

    token, email = create_user("jain")
    dish = insert_test_cart(token, email, dish_type="nonveg")

    if dish:
        check("Jain Preview Block", preview(token), 400)


def test_allergen_preview():
    print("\n--- PEANUT ALLERGY PREVIEW ---")

    token, email = create_user("nonveg", ["peanuts"])
    dish = insert_test_cart(token, email, allergen="peanut")

    if dish:
        check("Peanut Allergy Preview Block", preview(token), 400)


def test_valid_order_and_reuse():
    print("\n--- VALID ORDER AND REUSE ---")

    token, email = create_user("veg")
    dish = insert_test_cart(token, email, dish_type="veg")

    if not dish:
        return

    preview_response = preview(token)
    check("Valid Preview", preview_response, 200)

    if preview_response.status_code != 200:
        return

    confirmation_id = preview_response.json()["confirmation_id"]

    order_response = place(token, confirmation_id)
    check("Valid Place Order", order_response, 200)

    reuse_response = place(token, confirmation_id)
    check("Confirmation Reuse Block", reuse_response, 400)


# Helper function: not an independent pytest test
def run_direct_place_block(diet, dish_type=None, allergen=None):
    token, email = create_user(
        diet,
        ["peanuts"] if allergen else []
    )

    dish_id = insert_test_cart(
        token,
        email,
        dish_type=dish_type,
        allergen=allergen
    )

    if not dish_id:
        print("SKIPPED: Test dish not found")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()["id"]

        cart_id = conn.execute(
            """
            SELECT id FROM carts
            WHERE user_id = ? AND status = 'active'
            ORDER BY id DESC LIMIT 1
            """,
            (user_id,)
        ).fetchone()["id"]

        total = conn.execute(
            "SELECT price FROM dishes WHERE id = ?",
            (dish_id,)
        ).fetchone()["price"]

        confirmation_id = uuid.uuid4().hex + uuid.uuid4().hex

        expires = (
            datetime.now(timezone.utc) + timedelta(minutes=5)
        ).isoformat()

        conn.execute(
            """
            INSERT INTO order_confirmations
            (id, user_id, cart_id, total, expires_at,
             over_limit_approved)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (confirmation_id, user_id, cart_id, total, expires)
        )

        conn.commit()

    finally:
        conn.close()

    response = place(token, confirmation_id)

    check(
        f"{diet.title()} Direct Place Block",
        response,
        400
    )


def test_place_order_guardrails():
    print("\n--- DIRECT PLACE ORDER GUARDRAILS ---")

    run_direct_place_block("eggetarian", dish_type="nonveg")
    run_direct_place_block("jain", dish_type="nonveg")
    run_direct_place_block("nonveg", allergen="peanut")


def create_over_limit_confirmation():
    token, email = create_user("veg")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()["id"]

        cart = conn.execute(
            """
            INSERT INTO carts (user_id, status)
            VALUES (?, 'active')
            """,
            (user_id,)
        )

        cart_id = cart.lastrowid

        dishes = conn.execute(
            """
            SELECT d.id, d.price
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.veg_type = 'veg'
            AND r.is_open = 1
            ORDER BY d.price DESC
            LIMIT 20
            """
        ).fetchall()

        total = 0
        selected = []

        for dish in dishes:
            selected.append(dish)
            total += dish["price"]

            if total > 2000:
                break

        if total <= 2000:
            print("Could not create cart above Rs. 2000")
            return None

        for dish in selected:
            conn.execute(
                """
                INSERT INTO cart_items (cart_id, dish_id, quantity)
                VALUES (?, ?, 1)
                """,
                (cart_id, dish["id"])
            )

        confirmation_id = uuid.uuid4().hex + uuid.uuid4().hex

        expires = (
            datetime.now(timezone.utc) + timedelta(minutes=5)
        ).isoformat()

        conn.execute(
            """
            INSERT INTO order_confirmations
            (id, user_id, cart_id, total, expires_at,
             over_limit_approved)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (confirmation_id, user_id, cart_id, total, expires)
        )

        conn.commit()

        print("Over-limit test total:", round(total, 2))

        return token, confirmation_id, cart_id

    finally:
        conn.close()


def test_over_limit_approval():
    print("\n--- RS. 2000 ADDITIONAL APPROVAL ---")

    result = create_over_limit_confirmation()

    if not result:
        return

    token, confirmation_id, cart_id = result

    response = place(token, confirmation_id)
    check("Order Without Approval", response, 403)

    approval = requests.post(
        f"{API}/api/orders/approve-over-limit",
        headers={"Authorization": f"Bearer {token}"},
        json={"confirmation_id": confirmation_id}
    )

    check("Additional Approval", approval, 200)

    if approval.status_code != 200:
        return

    final_order = place(token, confirmation_id)
    check("Order After Approval", final_order, 200)


def test_cart_change_after_approval():
    print("\n--- CART CHANGE AFTER APPROVAL ---")

    result = create_over_limit_confirmation()

    if not result:
        return

    token, confirmation_id, cart_id = result

    approval = requests.post(
        f"{API}/api/orders/approve-over-limit",
        headers={"Authorization": f"Bearer {token}"},
        json={"confirmation_id": confirmation_id}
    )

    check("Approval Before Cart Change", approval, 200)

    if approval.status_code != 200:
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        conn.execute(
            """
            UPDATE cart_items
            SET quantity = quantity + 1
            WHERE cart_id = ?
            """,
            (cart_id,)
        )
        conn.commit()

    finally:
        conn.close()

    response = place(token, confirmation_id)
    check("Changed Cart Rejection", response, 400)


if __name__ == "__main__":
    test_eggetarian_preview()
    test_jain_preview()
    test_allergen_preview()
    test_valid_order_and_reuse()
    test_place_order_guardrails()
    test_over_limit_approval()
    test_cart_change_after_approval()
