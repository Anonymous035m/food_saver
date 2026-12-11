"""
Create the database and fill it with realistic demo data.

Run it with:
    python seed.py

Every expiry date is calculated relative to TODAY, not hard-coded. A
fixed date like '2026-03-01' would look sensible this week and nonsense
next month — this way the demo always has genuinely fresh, expiring and
expired items whenever it is shown.

WARNING: this drops all existing tables and starts over.
"""

from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from app import create_app
from app.db import execute, get_db, init_db


def day(offset: int) -> str:
    """A date `offset` days from today, as 'YYYY-MM-DD'."""
    return (date.today() + timedelta(days=offset)).isoformat()


# ── Recipes ──────────────────────────────────────────────────────────
# Ingredients are lowercase and comma-separated. "Use It Soon" matches a
# user's food against these with a plain substring check.
RECIPES = [
    (
        "Vegetable Fried Rice",
        "rice, carrot, peas, onion, capsicum, soy sauce, egg",
        "Cook the rice and let it cool completely.|Chop all the vegetables finely.|"
        "Heat oil in a wok and fry the onion until soft.|Add the harder vegetables and stir-fry on high heat.|"
        "Add the rice and soy sauce, toss well, and serve hot.",
        20, "Main Course",
    ),
    (
        "Banana Walnut Bread",
        "banana, flour, sugar, butter, egg, walnut, baking soda",
        "Heat the oven to 175°C.|Mash the overripe bananas in a bowl.|"
        "Mix in the melted butter, sugar and egg.|Fold in the flour, baking soda and walnuts.|"
        "Pour into a loaf tin and bake for 50 minutes.",
        60, "Baking",
    ),
    (
        "Tomato and Basil Soup",
        "tomato, onion, garlic, basil, cream, butter",
        "Roughly chop the tomatoes, onion and garlic.|Sauté the onion and garlic in butter.|"
        "Add the tomatoes and simmer for 15 minutes.|Blend until smooth and strain.|"
        "Stir in cream and fresh basil before serving.",
        30, "Soup",
    ),
    (
        "Mixed Vegetable Curry",
        "potato, carrot, peas, tomato, onion, ginger, garlic, spices",
        "Dice all the vegetables into even pieces.|Fry the onion, ginger and garlic until golden.|"
        "Add the spices and cook for a minute.|Add the tomatoes and cook until they break down.|"
        "Add the vegetables and water, then simmer until tender.",
        35, "Main Course",
    ),
    (
        "French Toast",
        "bread, egg, milk, sugar, cinnamon, butter",
        "Whisk the eggs, milk, sugar and cinnamon together.|Soak each slice of bread in the mixture.|"
        "Melt butter in a hot pan.|Fry each slice until golden on both sides.|Serve warm with honey or fruit.",
        15, "Breakfast",
    ),
    (
        "Paneer Bhurji",
        "paneer, onion, tomato, capsicum, green chilli, spices",
        "Crumble the paneer with your hands.|Fry the onion until translucent.|"
        "Add the tomato, capsicum and chilli and cook down.|Add the spices and the crumbled paneer.|"
        "Toss for 3 minutes and finish with coriander.",
        20, "Main Course",
    ),
    (
        "Fruit Smoothie Bowl",
        "banana, milk, yogurt, honey, berries, oats",
        "Freeze the banana pieces in advance.|Blend the banana, yogurt and milk until thick.|"
        "Pour into a bowl.|Top with berries, oats and a drizzle of honey.",
        10, "Breakfast",
    ),
    (
        "Garlic Butter Mushrooms",
        "mushroom, garlic, butter, parsley, lemon",
        "Clean and halve the mushrooms.|Melt butter in a wide pan.|"
        "Add garlic and cook for 30 seconds.|Add the mushrooms and cook on high until browned.|"
        "Finish with lemon juice and parsley.",
        15, "Side Dish",
    ),
    (
        "Spinach and Cheese Omelette",
        "egg, spinach, cheese, onion, butter",
        "Beat the eggs with a pinch of salt.|Wilt the spinach with the onion in butter.|"
        "Pour the eggs over and cook on low.|Scatter cheese on one half.|Fold over and slide onto a plate.",
        12, "Breakfast",
    ),
    (
        "Bread Upma",
        "bread, onion, tomato, mustard seeds, curry leaves, turmeric",
        "Cut the bread into cubes.|Temper mustard seeds and curry leaves in oil.|"
        "Add onion and cook until soft, then the tomato and turmeric.|"
        "Toss the bread cubes through until well coated.|Serve immediately while crisp.",
        15, "Breakfast",
    ),
    (
        "Apple Cinnamon Porridge",
        "oats, apple, milk, cinnamon, honey",
        "Simmer the oats in milk until creamy.|Grate the apple into the pot.|"
        "Add cinnamon and cook for two more minutes.|Sweeten with honey and serve.",
        12, "Breakfast",
    ),
    (
        "Curd Rice",
        "rice, yogurt, milk, mustard seeds, curry leaves, ginger",
        "Mash the cooked rice while still warm.|Mix in the yogurt and a little milk.|"
        "Temper mustard seeds, curry leaves and ginger in oil.|Pour the tempering over and mix well.|"
        "Chill before serving.",
        15, "Main Course",
    ),
    (
        "Vegetable Sandwich",
        "bread, cucumber, tomato, onion, butter, cheese",
        "Butter the bread slices.|Slice the vegetables thinly.|Layer them with cheese between slices.|"
        "Toast in a pan or sandwich press until golden.",
        10, "Snack",
    ),
    (
        "Carrot Halwa",
        "carrot, milk, sugar, ghee, cardamom, nuts",
        "Grate the carrots finely.|Cook them in ghee for 5 minutes.|"
        "Add the milk and simmer until it is absorbed.|Add sugar and cardamom, stirring until thick.|"
        "Garnish with nuts.",
        45, "Dessert",
    ),
    (
        "Chicken Stir Fry",
        "chicken, capsicum, onion, garlic, soy sauce, ginger",
        "Slice the chicken into thin strips.|Sear it on high heat and set aside.|"
        "Stir-fry the garlic, ginger, onion and capsicum.|Return the chicken with soy sauce.|"
        "Toss for two minutes and serve.",
        25, "Main Course",
    ),
]


# ── Demo users ───────────────────────────────────────────────────────
USERS = [
    ("Priya Sharma", "priya@example.com", "password123"),
    ("Arjun Mehta",  "arjun@example.com", "password123"),
    ("Neha Verma",   "neha@example.com",  "password123"),
]


# ── Food items for Priya (the main demo account) ─────────────────────
# Tuples: (name, category, qty, unit, purchased, expires, storage, cost, notes, consumed)
# Offsets are chosen to produce a realistic spread across all three
# statuses, including one item expiring tomorrow so the alert wording
# from the specification is visible straight away.
PRIYA_ITEMS = [
    ("Whole Wheat Bread",  "Bakery",        1, "packet", day(-4), day(1),   "Pantry",       45,  "Half a loaf left", 0),
    ("Milk",               "Dairy",         1, "litre",  day(-2), day(2),   "Refrigerator", 62,  "", 0),
    ("Bananas",            "Fruits",        6, "pcs",    day(-5), day(0),   "Pantry",       40,  "Going brown — good for bread", 0),
    ("Paneer",             "Dairy",       200, "g",      day(-3), day(3),   "Refrigerator", 90,  "", 0),
    ("Spinach",            "Vegetables",    1, "bunch",  day(-6), day(-2),  "Refrigerator", 30,  "Wilting", 0),
    ("Tomatoes",           "Vegetables",    6, "pcs",    day(-3), day(5),   "Refrigerator", 35,  "", 0),
    ("Yogurt",             "Dairy",       400, "g",      day(-1), day(6),   "Refrigerator", 55,  "", 0),
    ("Basmati Rice",       "Grains",        5, "kg",     day(-30), day(300),"Pantry",       520, "Bulk buy", 0),
    ("Eggs",               "Dairy",        12, "pcs",    day(-4), day(10),  "Refrigerator", 84,  "", 0),
    ("Carrots",            "Vegetables",  500, "g",      day(-2), day(8),   "Refrigerator", 28,  "", 0),
    ("Orange Juice",       "Beverages",     1, "litre",  day(-5), day(-1),  "Refrigerator", 110, "Opened last week", 0),
    ("Chicken Breast",     "Meat",        500, "g",      day(-1), day(2),   "Refrigerator", 240, "Freeze if not used", 0),
    ("Instant Noodles",    "Packaged Food", 4, "packet", day(-20), day(180),"Pantry",       80,  "", 0),
    ("Apples",             "Fruits",        4, "pcs",    day(-6), day(4),   "Refrigerator", 120, "", 0),
    ("Mushrooms",          "Vegetables",  250, "g",      day(-2), day(1),   "Refrigerator", 75,  "", 0),
    ("Frozen Peas",        "Vegetables",  500, "g",      day(-15), day(120),"Freezer",      65,  "", 0),
    # Already eaten — these drive "money saved" and the waste-reduction %.
    ("Curd",               "Dairy",       200, "g",      day(-12), day(-6), "Refrigerator", 30,  "", 1),
    ("Brown Bread",        "Bakery",        1, "packet", day(-14), day(-8), "Pantry",       45,  "", 1),
    ("Cucumber",           "Vegetables",    3, "pcs",    day(-10), day(-5), "Refrigerator", 25,  "", 1),
    ("Oats",               "Grains",        1, "kg",     day(-25), day(-3), "Pantry",       180, "", 1),
    ("Cheese Slices",      "Dairy",        10, "pcs",    day(-18), day(-9), "Refrigerator", 150, "", 1),
    ("Potatoes",           "Vegetables",    2, "kg",     day(-20), day(-4), "Pantry",       60,  "", 1),
]

ARJUN_ITEMS = [
    ("Mangoes",        "Fruits",        6, "pcs",    day(-2), day(2),   "Refrigerator", 180, "", 0),
    ("Butter",         "Dairy",       100, "g",      day(-8), day(20),  "Refrigerator", 58,  "", 0),
    ("Capsicum",       "Vegetables",    4, "pcs",    day(-3), day(4),   "Refrigerator", 48,  "", 0),
    ("Wheat Flour",    "Grains",        5, "kg",     day(-40), day(150),"Pantry",       230, "", 0),
    ("Cold Coffee",    "Beverages",     2, "bottle", day(-4), day(-1),  "Refrigerator", 90,  "", 0),
    ("Onions",         "Vegetables",    2, "kg",     day(-9), day(25),  "Pantry",       70,  "", 1),
]

NEHA_ITEMS = [
    ("Strawberries",   "Fruits",      250, "g",      day(-1), day(1),   "Refrigerator", 160, "", 0),
    ("Greek Yogurt",   "Dairy",       500, "g",      day(-2), day(7),   "Refrigerator", 120, "", 0),
    ("Garlic",         "Vegetables",  200, "g",      day(-12), day(30), "Pantry",       40,  "", 0),
    ("Croissants",     "Bakery",        4, "pcs",    day(-1), day(0),   "Pantry",       200, "From the bakery", 0),
    ("Almond Milk",    "Beverages",     1, "litre",  day(-6), day(-2),  "Refrigerator", 220, "", 0),
]


def seed() -> None:
    app = create_app()

    with app.app_context():
        print("Creating tables…")
        init_db()

        # ── Users ───────────────────────────────────────────────────
        user_ids = {}
        for name, email, password in USERS:
            uid = execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, generate_password_hash(password)),
            )
            user_ids[email] = uid
            print(f"  user: {email} / {password}")

        priya = user_ids["priya@example.com"]
        arjun = user_ids["arjun@example.com"]
        neha = user_ids["neha@example.com"]

        # ── Recipes ─────────────────────────────────────────────────
        for name, ingredients, steps, minutes, category in RECIPES:
            execute(
                "INSERT INTO recipes (name, ingredients, steps, cooking_time, category) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, ingredients, steps, minutes, category),
            )
        print(f"  {len(RECIPES)} recipes")

        # ── Food items ──────────────────────────────────────────────
        def add_items(user_id: int, rows: list) -> None:
            for (name, cat, qty, unit, bought, expires,
                 storage, cost, notes, consumed) in rows:
                execute(
                    "INSERT INTO food_items (user_id, name, category, quantity, unit, "
                    "purchase_date, expiry_date, storage_location, estimated_cost, "
                    "notes, is_consumed, consumed_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, name, cat, qty, unit, bought, expires, storage,
                     cost, notes, consumed, day(-1) if consumed else None),
                )

        add_items(priya, PRIYA_ITEMS)
        add_items(arjun, ARJUN_ITEMS)
        add_items(neha, NEHA_ITEMS)
        total_items = len(PRIYA_ITEMS) + len(ARJUN_ITEMS) + len(NEHA_ITEMS)
        print(f"  {total_items} food items across 3 users")

        # ── Community listings ──────────────────────────────────────
        shares = [
            (arjun, "Home-made Dal Tadka", "3 boxes, serves 6", "Packaged Food",
             day(1), "Green Park Apartments, Gate 2", "Cooked this morning, far too much for one.", "available"),
            (neha, "Fresh Bananas", "1 dozen", "Fruits",
             day(2), "Sector 14 Market, near the bus stop", "Leaving town tomorrow — these will not keep.", "available"),
            (arjun, "Whole Wheat Bread", "2 loaves", "Bakery",
             day(3), "Campus Hostel B reception", "Bought in bulk by mistake.", "available"),
            (neha, "Mixed Vegetables", "2 kg", "Vegetables",
             day(4), "Rose Villa, Block C", "Carrots, beans and cauliflower from the farmers market.", "available"),
            (priya, "Birthday Cake Slices", "8 slices", "Bakery",
             day(1), "Sunrise Residency lobby", "Left over from a party. Still boxed.", "available"),
        ]
        share_ids = []
        for user_id, name, qty, cat, expiry, location, desc, status in shares:
            sid = execute(
                "INSERT INTO food_shares (user_id, food_name, quantity, category, "
                "expiry_date, pickup_location, description, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, name, qty, cat, expiry, location, desc, status),
            )
            share_ids.append(sid)
        print(f"  {len(shares)} community listings")

        # ── A rescue request mid-flow, and one already completed, so
        #    the lifecycle is visible without clicking through it ────
        execute(
            "INSERT INTO rescue_requests (share_id, requester_id, message, status) "
            "VALUES (?, ?, ?, ?)",
            (share_ids[0], priya, "Could I collect this around 7pm?", "pending"),
        )
        execute("UPDATE food_shares SET status = 'requested' WHERE id = ?", (share_ids[0],))

        completed = execute(
            "INSERT INTO food_shares (user_id, food_name, quantity, category, "
            "expiry_date, pickup_location, description, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (neha, "Surplus Idli Batter", "1 litre", "Other", day(-1),
             "Rose Villa, Block C", "Made too much over the weekend.", "rescued"),
        )
        execute(
            "INSERT INTO rescue_requests (share_id, requester_id, message, status) "
            "VALUES (?, ?, ?, ?)",
            (completed, priya, "Perfect, I will take it.", "collected"),
        )
        print("  2 rescue requests (1 pending, 1 collected)")

        get_db().commit()

    print("\nDone. Start the app with:  python run.py")
    print("Log in as  priya@example.com  /  password123")


if __name__ == "__main__":
    seed()
