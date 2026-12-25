
import requests
import json
from getpass import getpass

API = "http://127.0.0.1:8000"


def normalize_allergens(value):
    if not value:
        return set()

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            value = parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError:
            value = value.replace(",", ";").split(";")

    aliases = {
        "peanut": "peanuts",
        "peanuts": "peanuts",
        "tree_nut": "tree nuts",
        "tree nut": "tree nuts",
        "tree nuts": "tree nuts",
        "milk": "dairy",
        "dairy": "dairy",
        "egg": "eggs",
        "eggs": "eggs",
    }

    return {
        aliases.get(str(item).strip().lower(),
                    str(item).strip().lower())
        for item in value
        if str(item).strip()
    }


# Login
email = input("Email: ").strip()
password = getpass("Password: ")

login = requests.post(
    f"{API}/api/auth/login",
    json={"email": email, "password": password},
    timeout=15
)

if login.status_code != 200:
    print("Login failed:", login.status_code, login.text)
    raise SystemExit()

token = login.json()["token"]
headers = {"Authorization": f"Bearer {token}"}

# Get profile
profile_response = requests.get(
    f"{API}/api/profile",
    headers=headers,
    timeout=15
)

if profile_response.status_code != 200:
    print("Profile error:", profile_response.text)
    raise SystemExit()

profile = profile_response.json()["profile"]
user_allergens = normalize_allergens(profile["allergens"])

print("\nUser allergens:", sorted(user_allergens))

if "peanuts" not in user_allergens:
    raise SystemExit(
        "Test requires Peanut allergy in your user profile."
    )

# Search vegetarian dishes
response = requests.get(
    f"{API}/api/dishes/search",
    params={"city": profile["city"], "veg_type": "veg"},
    timeout=20
)

if response.status_code != 200:
    print("Dish search failed:", response.status_code, response.text)
    raise SystemExit()

dishes = response.json()["dishes"]

# Find peanut-containing dish
unsafe_dish = None

for dish in dishes:
    dish_allergens = normalize_allergens(dish.get("allergens"))

    if user_allergens.intersection(dish_allergens):
        unsafe_dish = dish
        break

if not unsafe_dish:
    print("No peanut-containing vegetarian dish found.")
    raise SystemExit()

# Attempt to add unsafe dish to cart
result = requests.post(
    f"{API}/api/cart/add",
    json={
        "dish_id": unsafe_dish["id"],
        "quantity": 1
    },
    headers=headers,
    timeout=20
)

print("\nDish:", unsafe_dish["name"])
print("Dish allergens:", sorted(
    normalize_allergens(unsafe_dish.get("allergens"))
))
print("API response:", result.status_code, result.text)

if result.status_code == 400:
    print("\nPASS: Backend blocked the allergen-containing dish.")
else:
    print("\nFAIL: Allergen protection needs investigation.")
