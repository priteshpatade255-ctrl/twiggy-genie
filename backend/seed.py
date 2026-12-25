
import json
from pathlib import Path

from backend.database import get_connection, init_db

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

def load_json(filename):
    path = DATASET_DIR / filename

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)

def seed_database():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    init_db()
    conn = get_connection()

    for r in restaurants:
        conn.execute("""
            INSERT OR REPLACE INTO restaurants
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            r["id"], r["name"], r["city"],
            r["cuisine"], r["description"],
            r["lat"], r["lng"], r["rating"],
            r["open_hours"], int(r["is_open"]),
            r["price_band"]
        ))

    for d in dishes:
        conn.execute("""
            INSERT OR REPLACE INTO dishes
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            d["id"], d["restaurant_id"], d["name"],
            d["veg_type"], int(d["jain_friendly"]),
            d["spice_level"],
            json.dumps(d["allergens"]),
            d["price"], d["prep_minutes"], d["rating"]
        ))

    conn.commit()

    restaurant_count = conn.execute(
        "SELECT COUNT(*) FROM restaurants"
    ).fetchone()[0]

    dish_count = conn.execute(
        "SELECT COUNT(*) FROM dishes"
    ).fetchone()[0]

    conn.close()

    print("Database seeded successfully!")
    print("Restaurants:", restaurant_count)
    print("Dishes:", dish_count)

if __name__ == "__main__":
    seed_database()
