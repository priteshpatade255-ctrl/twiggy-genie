
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "twiggy.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS restaurants (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            cuisine TEXT,
            description TEXT,
            lat REAL,
            lng REAL,
            rating REAL,
            open_hours TEXT,
            is_open INTEGER,
            price_band INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS dishes (
            id TEXT PRIMARY KEY,
            restaurant_id TEXT NOT NULL,
            name TEXT NOT NULL,
            veg_type TEXT,
            jain_friendly INTEGER,
            spice_level INTEGER,
            allergens TEXT,
            price REAL,
            prep_minutes INTEGER,
            rating REAL,
            FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            address TEXT,
            diet TEXT NOT NULL DEFAULT 'veg',
            allergens TEXT NOT NULL DEFAULT '[]',
            city TEXT NOT NULL,
            default_budget REAL NOT NULL DEFAULT 500,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS carts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cart_id INTEGER NOT NULL,
            dish_id TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (cart_id) REFERENCES carts(id),
            FOREIGN KEY (dish_id) REFERENCES dishes(id),
            UNIQUE(cart_id, dish_id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_confirmations (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            cart_id INTEGER NOT NULL,
            total REAL NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            used_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            over_limit_approved INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (cart_id) REFERENCES carts(id)
        )
    """)

    # Migration for existing databases
    confirmation_columns = {
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(order_confirmations)"
        ).fetchall()
    }

    if "over_limit_approved" not in confirmation_columns:
        conn.execute("""
            ALTER TABLE order_confirmations
            ADD COLUMN over_limit_approved INTEGER NOT NULL DEFAULT 0
        """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            confirmation_id TEXT UNIQUE NOT NULL,
            total REAL NOT NULL,
            delivery_address TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PLACED',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (confirmation_id)
                REFERENCES order_confirmations(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            dish_id TEXT NOT NULL,
            dish_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            subtotal REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (dish_id) REFERENCES dishes(id)
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_dishes_restaurant
        ON dishes(restaurant_id)
    """)

    conn.commit()
    conn.close()
