"""Tests for the optional drinks list of each meal: trees, planner, calendar, pages, migration."""

import html
import random
import sqlite3
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

from mealplano import auth, db
from mealplano.dsa import (ALL_CATEGORIES, CATEGORIES, DRINKS, BudgetError, PriceAVLTree,
                           exhaustive_best, plan_within_budget)
from mealplano.food_service import FoodService
from mealplano.tests.test_food_routes import FoodPageCase
from mealplano.tests.test_food_service import DatabaseCase
from mealplano.validation import InputError

TODAY = date.today()
MENU = [("Breakfast", "Taho", 2500), ("Lunch", "Adobo", 8000), ("Dinner", "Menudo", 8500),
        ("Snacks", "Turon", 2000), ("Breakfast Drinks", "Kape", 2000),
        ("Lunch Drinks", "Iced Tea", 2500), ("Lunch Drinks", "Buko Juice", 3500),
        ("Dinner Drinks", "Iced Tea", 3000)]          # no Snack Drinks on purpose


class DrinksServiceTests(DatabaseCase):
    def setUp(self):
        super().setUp()
        self.uid = auth.register(self.db_path, "harold", "password123")
        self.service = FoodService(self.db_path)
        for item in MENU:
            self.service.add_food(self.uid, *item)

    def test_eight_lists_each_meal_followed_by_its_drinks(self):
        self.assertEqual(ALL_CATEGORIES, ("Breakfast", "Breakfast Drinks", "Lunch", "Lunch Drinks",
                                          "Dinner", "Dinner Drinks", "Snacks", "Snack Drinks"))

    def test_same_drink_in_two_meals_at_different_prices(self):
        self.assertEqual(self.service.find(self.uid, "iced tea"),
                         [("Lunch Drinks", "Iced Tea", 2500), ("Dinner Drinks", "Iced Tea", 3000)])
        with self.assertRaises(InputError):
            self.service.add_food(self.uid, "Lunch Drinks", "ICED TEA", 100)

    def test_update_delete_undo_and_restart(self):
        self.service.update_price(self.uid, "Lunch Drinks", "Iced Tea", 4000)
        self.assertEqual([n for n, _ in self.service.menu(self.uid, "Lunch Drinks")],
                         ["Buko Juice", "Iced Tea"])                     # moved: price is the key
        self.service.delete_food(self.uid, "Lunch Drinks", "Buko Juice")
        self.service.undo(self.uid)
        self.service.undo(self.uid)
        expected = [("Iced Tea", 2500), ("Buko Juice", 3500)]
        self.assertEqual(self.service.menu(self.uid, "Lunch Drinks"), expected)
        self.assertEqual(FoodService(self.db_path).menu(self.uid, "Lunch Drinks"), expected)

    def test_budget_without_drinks_is_unchanged(self):
        plan = self.service.budget(self.uid, CATEGORIES, 50000)
        self.assertEqual([c for c, _, _ in plan["picks"]], list(CATEGORIES))
        self.assertEqual(plan["total"], 21000)

    def test_budget_with_drinks_counts_them_and_skips_empty_lists(self):
        plan = self.service.budget(self.uid, CATEGORIES, 50000, drinks=CATEGORIES)
        self.assertEqual(plan["total"], 21000 + 2000 + 3500 + 3000)
        self.assertEqual(plan["no_drinks"], ["Snacks"])
        tight = self.service.budget(self.uid, ["Lunch"], 10600, drinks=["Lunch"])
        self.assertEqual(tight["picks"], [("Lunch", "Adobo", 8000), ("Lunch Drinks", "Iced Tea", 2500)])
        self.assertFalse(self.service.budget(self.uid, ["Lunch"], 9000, drinks=["Lunch"])["fits"])

    def test_autoplan_drinks_only_when_asked(self):
        self.service.autoplan_day(self.uid, TODAY, 50000)
        view = self.service.day_view(self.uid, TODAY)
        self.assertEqual(set(view["meals"]), set(CATEGORIES))
        with self.assertRaises(InputError):
            self.service.autoplan_day(self.uid, TODAY, 50000)
        self.service.autoplan_day(self.uid, TODAY, 50000, drinks=CATEGORIES)
        view = self.service.day_view(self.uid, TODAY)
        self.assertEqual(len(view["meals"]), 7)
        self.assertEqual((view["meal_count"], view["total"]), (4, 29500))
        reloaded = FoodService(self.db_path).day_view(self.uid, TODAY)
        self.assertEqual(reloaded["meals"], view["meals"])

    def test_each_meal_chooses_its_own_drink(self):
        plan = self.service.budget(self.uid, CATEGORIES, 50000, drinks=["Dinner"])
        self.assertEqual([c for c, _, _ in plan["picks"]],
                         ["Breakfast", "Lunch", "Dinner", "Dinner Drinks", "Snacks"])
        self.assertEqual((plan["total"], plan["no_drinks"]), (24000, []))
        alone = self.service.budget(self.uid, ["Lunch"], 50000, drinks=["Breakfast"])
        self.assertEqual([c for c, _, _ in alone["picks"]], ["Breakfast Drinks", "Lunch"])
        with self.assertRaises(InputError):
            self.service.budget(self.uid, [], 50000, drinks=["Snacks"])       # no snack drinks

    def test_autoplan_fills_only_the_ticked_drink(self):
        self.service.autoplan_day(self.uid, TODAY, 50000, drinks=["Lunch"])
        meals = self.service.day_view(self.uid, TODAY)["meals"]
        self.assertEqual(set(meals) - set(CATEGORIES), {"Lunch Drinks"})

    def test_month_counts_meals_and_drinks_separately(self):
        self.service.plan_meal(self.uid, TODAY, "Lunch Drinks", "Iced Tea")
        month = self.service.month_view(self.uid, TODAY.year, TODAY.month)
        cell = next(c for w in month["weeks"] for c in w["days"] if c["date"] == TODAY)
        self.assertEqual((cell["count"], cell["drinks"], cell["total"]), (0, 1, 2500))


class DrinksPlannerTests(unittest.TestCase):
    def test_eight_lists_match_exhaustive_search(self):
        rng = random.Random(8)
        for _ in range(60):
            trees = {c: PriceAVLTree() for c in ALL_CATEGORIES}
            for c in ALL_CATEGORIES:
                for i in range(rng.randint(1, 3)):
                    trees[c].insert(f"{c} {i}", rng.randint(1, 9000))
            budget = rng.randint(5000, 60000)
            plan = plan_within_budget(trees, list(ALL_CATEGORIES), budget)
            best = exhaustive_best(trees, ALL_CATEGORIES, budget)
            self.assertEqual(plan["total"] if plan["fits"] else None, best)
            self.assertEqual([c for c, _, _ in plan["picks"]], list(ALL_CATEGORIES))

    def test_large_realistic_menu_is_fast(self):
        rng = random.Random(1)
        trees = {c: PriceAVLTree() for c in ALL_CATEGORIES}
        for c in ALL_CATEGORIES:
            for i in range(50):                        # 50 items in each of 8 lists, peso prices
                trees[c].insert(f"{c} {i}", rng.randint(10, 150) * 100)
        start = time.perf_counter()
        self.assertEqual(plan_within_budget(trees, list(ALL_CATEGORIES), 50000)["total"], 50000)
        self.assertLess(time.perf_counter() - start, 2)

    def test_extreme_case_gives_a_message_instead_of_hanging(self):
        rng = random.Random(2)
        trees = {c: PriceAVLTree() for c in ALL_CATEGORIES}
        for c in ALL_CATEGORIES:
            for i in range(60):                        # odd centavo prices: almost no equal subtotals
                trees[c].insert(f"{c} {i}", rng.randint(1, 1_000_000))
        with self.assertRaises(BudgetError):
            plan_within_budget(trees, list(ALL_CATEGORIES), 10_000_000)


class DrinksPageTests(FoodPageCase):
    def setUp(self):
        super().setUp()
        for item in MENU:
            self.service.add_food(self.uid, *item)

    def get(self, url):
        return html.unescape(self.client.get(url).get_data(as_text=True))

    def test_menu_switch_and_adding_a_drink(self):
        page = self.get("/menu?category=Lunch")
        self.assertIn("/menu?category=Lunch+Drinks", page)
        page = html.unescape(self.follow(self.add("Snack Drinks", "Sago't Gulaman", "20")))
        self.assertIn("Added Sago't Gulaman to Snack Drinks at ₱20.00.", page)
        self.assertIn("1 drink, cheapest first", page)

    def test_budget_tick_box(self):
        url = "/budget?amount=300&category=Lunch&category=Snacks&go=1"
        self.assertNotIn("Buko Juice", self.get(url))
        self.assertNotIn("Buko Juice", self.get(url + "&drinks=Snacks"))     # only its own meal
        page = self.get(url + "&drinks=Lunch&drinks=Snacks")
        self.assertIn("Buko Juice", page)
        self.assertIn('name="pick" value="Lunch Drinks|Buko Juice"', page)
        self.assertIn("No drink added for Snacks", page)

    def test_save_plan_with_drinks_and_see_it_on_the_calendar(self):
        page = self.follow(self.post("/budget/save", {"date": TODAY.isoformat(),
                                                      "pick": ["Lunch|Adobo", "Lunch Drinks|Iced Tea"]}))
        self.assertIn("₱105.00", page)
        self.assertIn("1/4 meals, 1 drink<", self.get("/calendar"))
        self.follow(self.post("/calendar/unplan", {"date": TODAY.isoformat(), "category": "Lunch Drinks"}))
        self.assertEqual(self.service.day_view(self.uid, TODAY)["total"], 8000)

    def test_calendar_fill_with_drinks(self):
        self.post("/calendar/autoplan", {"date": TODAY.isoformat(), "amount": "500",
                                         "drinks": ["Dinner", "nonsense"]})
        meals = self.service.day_view(self.uid, TODAY)["meals"]
        self.assertIn("Dinner Drinks", meals)
        self.assertNotIn("Lunch Drinks", meals)

    def test_total_sort_search_and_tree_include_drinks(self):
        self.assertIn("₱105.00", self.get("/total?food=Lunch|Adobo&food=Lunch Drinks|Iced Tea&go=1"))
        self.assertIn("Buko Juice", self.get("/sort?category=Lunch Drinks&go=1"))
        self.assertIn("Found in 2 categories", self.get("/search?q=iced tea"))
        self.assertIn("tree-svg", self.get("/tree?category=Lunch Drinks"))


class DrinksMigrationTests(unittest.TestCase):
    def test_old_database_gets_drinks_and_keeps_everything(self):
        old_check = "CHECK (category IN ('Breakfast','Lunch','Dinner','Snacks'))"
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "old.db")
            with db.connect(path) as conn:
                conn.executescript(f"""
                    CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL COLLATE NOCASE,
                        password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
                    CREATE TABLE foods (id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        category TEXT NOT NULL {old_check}, key TEXT NOT NULL, display_name TEXT NOT NULL,
                        price_centavos INTEGER NOT NULL, UNIQUE (user_id, category, key));
                    CREATE TABLE meal_plans (id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        plan_date TEXT NOT NULL, category TEXT NOT NULL {old_check}, display_name TEXT NOT NULL,
                        price_centavos INTEGER NOT NULL, UNIQUE (user_id, plan_date, category));
                    INSERT INTO users VALUES (1, 'harold', 'x', 'now');
                    INSERT INTO foods VALUES (7, 1, 'Lunch', 'tinola', 'Tinola', 7500),
                                             (9, 1, 'Lunch', 'adobo', 'Adobo', 8050);
                    INSERT INTO meal_plans VALUES (3, 1, '2026-11-20', 'Lunch', 'Adobo', 8050);
                """)
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("INSERT INTO foods VALUES (10, 1, 'Lunch Drinks', 'a', 'A', 1)")
            db.init_db(path)
            db.init_db(path)                                  # a second start changes nothing
            self.assertEqual([r["display_name"] for r in db.load_foods(path, 1)], ["Tinola", "Adobo"])
            self.assertEqual(len(db.load_plans(path, 1)), 1)
            service = FoodService(path)
            service.add_food(1, "Lunch Drinks", "Iced Tea", 2500)
            service.plan_meal(1, date(2026, 11, 20), "Lunch Drinks", "Iced Tea")
            self.assertEqual(len(db.load_plans(path, 1)), 2)


if __name__ == "__main__":
    unittest.main()
