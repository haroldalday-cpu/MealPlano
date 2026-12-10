"""Tests for the budget planner (FR-17): best plan within the budget."""

import random
import time
import unittest

from mealplano.dsa import (CATEGORIES, AVLTree, BudgetError, PriceAVLTree, cheapest_food,
                           exhaustive_best, plan_within_budget)


class BudgetPlannerTests(unittest.TestCase):
    tree_class = PriceAVLTree

    def setUp(self):
        self.trees = {c: self.tree_class() for c in CATEGORIES}
        menu = {
            "Breakfast": [("Tapsilog", 9500), ("Arroz Caldo", 4000), ("Champorado", 4500)],
            "Lunch": [("Adobo", 8000), ("Sinigang", 12000), ("Tinola", 7500)],
            "Dinner": [("Bistek", 9000), ("Menudo", 8500)],
            "Snacks": [("Turon", 2000), ("Banana Cue", 2000), ("Puto", 1500)],
        }
        for category, foods in menu.items():
            for name, price in foods:
                self.trees[category].insert(name, price)

    def test_best_plan_below_budget(self):
        result = plan_within_budget(self.trees, ["Breakfast", "Lunch", "Dinner"], 29000)
        self.assertEqual(result["picks"], [
            ("Breakfast", "Tapsilog", 9500),
            ("Lunch", "Adobo", 8000),
            ("Dinner", "Bistek", 9000),
        ])
        self.assertEqual(result["total"], 26500)        # no plan lands between 26,500 and 29,000
        self.assertTrue(result["fits"])
        self.assertEqual(result["remaining"], 2500)
        self.assertEqual(result["shortfall"], 0)
        self.assertEqual(result["cheapest_total"], 20000)

    def test_plan_uses_budget_exactly_when_possible(self):
        result = plan_within_budget(self.trees, ["Breakfast", "Lunch", "Dinner"], 30000)
        self.assertEqual([p[1] for p in result["picks"]], ["Tapsilog", "Sinigang", "Menudo"])
        self.assertEqual((result["total"], result["remaining"]), (30000, 0))

    def test_budget_equal_to_cheapest_plan(self):
        result = plan_within_budget(self.trees, list(CATEGORIES), 21500)
        self.assertTrue(result["fits"])
        self.assertEqual(result["total"], 21500)
        self.assertEqual([p[1] for p in result["picks"]], ["Arroz Caldo", "Tinola", "Menudo", "Puto"])

    def test_budget_too_small_shows_cheapest_plan_and_shortfall(self):
        result = plan_within_budget(self.trees, list(CATEGORIES), 10000)
        self.assertFalse(result["fits"])
        self.assertEqual(result["total"], 21500)
        self.assertEqual(result["shortfall"], 11500)
        self.assertEqual(result["remaining"], 0)

    def test_single_category(self):
        result = plan_within_budget(self.trees, ["Lunch"], 10000)
        self.assertEqual(result["picks"], [("Lunch", "Adobo", 8000)])   # largest price <= 100.00

    def test_picks_follow_the_chosen_category_order(self):
        result = plan_within_budget(self.trees, ["Snacks", "Breakfast"], 11000)
        self.assertEqual([p[0] for p in result["picks"]], ["Snacks", "Breakfast"])
        self.assertEqual(result["total"], 11000)                         # 1,500 + 9,500

    def test_cheapest_food_tie_is_alphabetical(self):
        """cheapest_food itself stays alphabetical; the planner randomizes on top of it."""
        tree = self.tree_class()
        tree.insert("Turon", 2000)
        tree.insert("Banana Cue", 2000)
        self.assertEqual(cheapest_food(tree), ("Banana Cue", 2000))

    def tie_menu(self):
        """Three snacks tied at P20 (the winning price for a P20 snack budget), one at P35."""
        trees = {c: self.tree_class() for c in CATEGORIES}
        for name, price in [("Turon", 2000), ("Banana Cue", 2000), ("Puto", 2000), ("Bibingka", 3500)]:
            trees["Snacks"].insert(name, price)
        return trees

    def test_price_tie_is_chosen_fairly_at_random(self):
        trees = self.tie_menu()
        rng = random.Random(42)
        counts = {"Turon": 0, "Banana Cue": 0, "Puto": 0}
        for _ in range(3000):
            plan = plan_within_budget(trees, ["Snacks"], 2000, rng)
            self.assertEqual(plan["total"], 2000)                     # still the best plan
            counts[plan["picks"][0][1]] += 1
        for name, n in counts.items():
            with self.subTest(food=name):
                self.assertTrue(750 <= n <= 1260, f"{name} picked {n} of 3000 times")   # 25%..42%

    def test_same_seed_same_pick(self):
        trees = self.tie_menu()
        first = [plan_within_budget(trees, ["Snacks"], 2000, random.Random(7))["picks"] for _ in range(5)]
        self.assertEqual(len({str(p) for p in first}), 1)

    def test_no_fit_cheapest_plan_ties_are_random_too(self):
        trees = self.tie_menu()
        rng = random.Random(3)
        seen = set()
        for _ in range(200):
            plan = plan_within_budget(trees, ["Snacks"], 1000, rng)
            self.assertFalse(plan["fits"])
            self.assertEqual((plan["cheapest_total"], plan["shortfall"]), (2000, 1000))
            seen.add(plan["picks"][0][1])
        self.assertEqual(seen, {"Turon", "Banana Cue", "Puto"})

    def test_no_tie_means_no_change(self):
        trees = self.tie_menu()
        for seed in range(20):
            plan = plan_within_budget(trees, ["Snacks"], 3600, random.Random(seed))
            self.assertEqual(plan["picks"], [("Snacks", "Bibingka", 3500)])

    def test_invalid_budgets(self):
        for bad in [0, -500, "abc", 12.5, None]:
            with self.subTest(budget=bad):
                with self.assertRaises(BudgetError):
                    plan_within_budget(self.trees, ["Lunch"], bad)

    def test_no_categories(self):
        with self.assertRaises(BudgetError):
            plan_within_budget(self.trees, [], 10000)

    def test_empty_category(self):
        self.trees["Snacks"] = self.tree_class()
        with self.assertRaises(BudgetError) as ctx:
            plan_within_budget(self.trees, ["Lunch", "Snacks"], 10000)
        self.assertIn("Snacks", str(ctx.exception))

    def test_fr17_matches_exhaustive_search_on_random_menus(self):
        # Meet in the middle must find the same best total as trying every plan.
        rng = random.Random(42)
        for trial in range(400):
            trees = {c: self.tree_class() for c in CATEGORIES}
            for c in CATEGORIES:
                for i in range(rng.randint(1, 7)):
                    trees[c].insert(f"{c}{i}", rng.choice([500, 1000, rng.randint(1, 20000)]))  # ties too
            chosen = rng.sample(CATEGORIES, rng.randint(1, 4))
            budget = rng.randint(1, 60000)
            result = plan_within_budget(trees, chosen, budget)
            best = exhaustive_best(trees, chosen, budget)
            if best is None:
                self.assertFalse(result["fits"], f"trial {trial}")
                continue
            self.assertTrue(result["fits"], f"trial {trial}")
            self.assertEqual(result["total"], best, f"trial {trial}")
            # The picks are real foods, one per chosen category, and add up to the total.
            self.assertEqual([p[0] for p in result["picks"]], chosen)
            for category, name, price in result["picks"]:
                self.assertEqual(trees[category].search(name).price, price)
            self.assertEqual(sum(p[2] for p in result["picks"]), result["total"])


class NameOrderedTreeBudgetTests(BudgetPlannerTests):
    """The planner must also work on trees that are not ordered by price."""
    tree_class = AVLTree


class BudgetSpeedTests(unittest.TestCase):
    def test_four_categories_of_200_foods_is_fast(self):
        # Trying every plan would be 200**4 = 1.6 billion plans.
        rng = random.Random(7)
        trees = {c: PriceAVLTree() for c in CATEGORIES}
        for c in CATEGORIES:
            for i in range(200):
                trees[c].insert(f"{c} dish {i}", rng.randint(2000, 30000))
        start = time.perf_counter()
        result = plan_within_budget(trees, list(CATEGORIES), 75_000)
        self.assertLess(time.perf_counter() - start, 2.0)
        self.assertTrue(result["fits"])
        self.assertLessEqual(result["total"], 75_000)


if __name__ == "__main__":
    unittest.main()
