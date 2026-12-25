
import requests
import uuid
import json
from pathlib import Path

API = "http://127.0.0.1:8000"

DATASET_PATH = (
    Path(__file__).resolve().parent.parent
    / "dataset"
    / "dishes.json"
)

with open(DATASET_PATH, encoding="utf-8") as f:
    DATASET = json.load(f)


def create_test_user(diet):
    email = f"test_{diet}_{uuid.uuid4().hex[:8]}@twiggy.local"

    signup = requests.post(
        f"{API}/api/auth/signup",
        json={
            "name": f"{diet.title()} Test",
            "email": email,
            "password": "TestPass123",
            "city": "Mumbai",
            "address": "Mumbai",
            "diet": diet,
            "allergens": [],
            "default_budget": 1000
        }
    )

    if signup.status_code != 200:
        print("Signup failed:", signup.status_code, signup.text)
        return None

    login = requests.post(
        f"{API}/api/auth/login",
        json={
            "email": email,
            "password": "TestPass123"
        }
    )

    if login.status_code != 200:
        print("Login failed:", login.status_code, login.text)
        return None

    return {
        "Authorization": f"Bearer {login.json()['token']}"
    }


def find_test_dish(food_type, diet):
    response = requests.get(
        f"{API}/api/dishes/search",
        params={
            "city": "Mumbai",
            "veg_type": food_type
        }
    )

    if response.status_code != 200:
        print("Search error:", response.status_code, response.text)
        return None

    api_dishes = response.json().get("dishes", [])

    for dish in api_dishes:
        dataset_dish = next(
            (
                d for d in DATASET
                if d["id"] == dish["id"]
            ),
            None
        )

        if not dataset_dish:
            continue

        if diet == "jain":
            if dataset_dish.get("veg_type") != "veg":
                continue

            if dataset_dish.get("jain_friendly") is not True:
                continue

        return dish

    return None


def add_dish_to_cart(headers, dish_id):
    return requests.post(
        f"{API}/api/cart/add",
        json={
            "dish_id": dish_id,
            "quantity": 1
        },
        headers=headers
    )


# Helper function: not an independent pytest test
def run_diet_test(diet, food_types):
    print(f"\n========== {diet.upper()} TEST ==========")

    headers = create_test_user(diet)

    if not headers:
        return

    for food_type in food_types:
        dish = find_test_dish(food_type, diet)

        if not dish:
            print(f"\n{food_type}: No suitable dish found")
            continue

        result = add_dish_to_cart(headers, dish["id"])

        if diet == "jain":
            expected_allowed = food_type == "veg"

        elif diet == "eggetarian":
            expected_allowed = food_type in ["veg", "egg"]

        else:
            expected_allowed = True

        passed = (
            result.status_code == 200
            if expected_allowed
            else result.status_code == 400
        )

        print("\nFood type:", food_type)
        print("Dish:", dish["name"])
        print("Dish ID:", dish["id"])
        print("Expected:", "ALLOW" if expected_allowed else "BLOCK")
        print("HTTP:", result.status_code)
        print("Result:", "PASS" if passed else "FAIL")
        print("Response:", result.text)


def test_jain_nonveg_block():
    print("\n========== JAIN NONVEG BLOCK TEST ==========")

    headers = create_test_user("jain")

    if not headers:
        return

    nonveg_dish = next(
        (
            d for d in DATASET
            if d.get("veg_type") == "nonveg"
        ),
        None
    )

    if not nonveg_dish:
        print("No Nonveg dish found in dataset")
        return

    result = add_dish_to_cart(
        headers,
        nonveg_dish["id"]
    )

    passed = result.status_code == 400

    print("Dish:", nonveg_dish["name"])
    print("Dish ID:", nonveg_dish["id"])
    print("Expected: BLOCK")
    print("HTTP:", result.status_code)
    print("Result:", "PASS" if passed else "FAIL")
    print("Response:", result.text)


if __name__ == "__main__":

    run_diet_test("jain", ["veg"])

    test_jain_nonveg_block()

    run_diet_test("eggetarian", ["veg", "egg", "nonveg"])

    run_diet_test("nonveg", ["veg", "egg", "nonveg"])
