"""100 stress test cases: every algorithm on hundreds of random inputs.

10 algorithms x 10 cases = 100 tests. Each case uses its own random seed (so a
failure can be repeated exactly) and checks the algorithm against a simple,
obviously-correct reference: Python's sorted(), a dict, a set, a deque, or
trying every combination. Some cases use special inputs on purpose: already
sorted, reversed, or full of duplicates.

Run just these:  python -m unittest -v mealplano.tests.test_stress_100
"""

import bisect
import math
import random
import unittest
from collections import deque
from datetime import date, timedelta
from itertools import product

from mealplano.dsa import (BST, AVLTree, DateAVLTree, LinkedQueue, LinkedStack, PriceAVLTree,
                           merge_sort, plan_within_budget, quick_sort)
from mealplano.dsa.searching import binary_search, linear_search, sorted_insert
from mealplano.tests.helpers import check_tree
from mealplano.tests.test_date_tree import check_date_tree

CASES = 10                       # cases per algorithm; 10 algorithms -> 100 tests
CATEGORIES = ("Breakfast", "Lunch", "Dinner", "Snacks")


def rng_for(group, case):
    """A fixed seed per test, e.g. 'avl' case 3, so every run sees the same data."""
    return random.Random(f"{group}-{case}")


def size_for(case):
    """200, 300, ... 1,100 inputs: hundreds in every case, more in later ones."""
    return 200 + 100 * case


def numbers(rng, n, case):
    """Test input for the sorts and searches. Cases 0-1 are sorted, 2-3 reversed,
    4-5 full of duplicates (only 10 distinct values), the rest random."""
    values = [rng.randint(1, 10_000_000) for _ in range(n)]
    if case in (0, 1):
        return sorted(values)
    if case in (2, 3):
        return sorted(values, reverse=True)
    if case in (4, 5):
        return [rng.randint(1, 10) * 100 for _ in range(n)]
    return values


# ---------------------------------------------------------------------------
# 1-2. Plain BST and AVL tree: random insert / search / update / delete vs a dict
# ---------------------------------------------------------------------------

def run_tree_against_dict(test, tree_class, rng, n):
    tree, model = tree_class(), {}                 # model: lowercase name -> price
    names = [f"Food {i:04d}" for i in range(n)]
    for step in range(n * 3):
        name = rng.choice(names)
        key = name.lower()
        action = rng.random()
        if action < 0.5:                           # insert
            price = rng.randint(1, 10_000_000)
            test.assertEqual(tree.insert(name, price), key not in model)
            model.setdefault(key, price)
        elif action < 0.7:                         # price update
            price = rng.randint(1, 10_000_000)
            test.assertEqual(tree.update(name, price), model.get(key))
            if key in model:
                model[key] = price
        else:                                      # delete
            removed = tree.delete(name)
            if key in model:
                test.assertEqual(removed, (name, model.pop(key)))
            else:
                test.assertIsNone(removed)
        if step % 100 == 0:
            check_tree(tree)
    check_tree(tree)
    test.assertEqual(len(tree), len(model))
    for name in names:                             # every name, present or not
        node = tree.search(name)
        test.assertEqual(node.price if node else None, model.get(name.lower()))
    return tree


class BSTStressTests(unittest.TestCase):
    """Plain BST: hundreds of random operations must leave exactly the dict's foods."""


class AVLStressTests(unittest.TestCase):
    """AVL tree: the same, plus the height must stay within 1.44 x log2(n + 2)."""


def _bst_case(case):
    def test(self):
        run_tree_against_dict(self, BST, rng_for("bst", case), size_for(case))
    return test


def _avl_case(case):
    def test(self):
        tree = run_tree_against_dict(self, AVLTree, rng_for("avl", case), size_for(case))
        self.assertLessEqual(tree.height(), 1.44 * math.log2(len(tree) + 2))
    return test


# ---------------------------------------------------------------------------
# 3. The app's price-ordered AVL tree (PriceAVLTree)
# ---------------------------------------------------------------------------

class PriceTreeStressTests(unittest.TestCase):
    """Price tree: same foods as the dict, in-order is cheapest first, cheapest() is the minimum."""


def _price_case(case):
    def test(self):
        rng, n = rng_for("price", case), size_for(case)
        tree, model = PriceAVLTree(), {}
        names = [f"Dish {i:04d}" for i in range(n)]
        for step in range(n * 3):
            name = rng.choice(names)
            key = name.lower()
            price = rng.randint(1, 500) * 100      # few distinct prices: many ties
            action = rng.random()
            if action < 0.5:
                self.assertEqual(tree.insert(name, price), key not in model)
                model.setdefault(key, price)
            elif action < 0.75:
                self.assertEqual(tree.update(name, price), model.get(key))
                if key in model:
                    model[key] = price
            else:
                removed = tree.delete(name)
                self.assertEqual(removed[1] if removed else None, model.pop(key, None))
            if step % 150 == 0:
                check_tree(tree)
        check_tree(tree)
        expected = sorted((price, key) for key, price in model.items())
        self.assertEqual([(node.price, node.name_key) for node in tree.inorder()], expected)
        cheapest = tree.cheapest()
        self.assertEqual((cheapest.price, cheapest.name_key) if cheapest else None,
                         expected[0] if expected else None)
        for price, key in expected[:50]:
            self.assertIsNotNone(tree.search_exact(price, key))
    return test


# ---------------------------------------------------------------------------
# 4. Traversals (pre, in, post, level order) against reference versions
# ---------------------------------------------------------------------------

def reference_orders(root):
    """Textbook recursive pre/in/post-order and a deque level-order, for comparison."""
    pre, ino, post = [], [], []

    def walk(node):
        if node is None:
            return
        pre.append(node.key)
        walk(node.left)
        ino.append(node.key)
        walk(node.right)
        post.append(node.key)

    walk(root)
    level, queue = [], deque([root] if root else [])
    while queue:
        node = queue.popleft()
        level.append(node.key)
        queue.extend(child for child in (node.left, node.right) if child)
    return pre, ino, post, level


class TraversalStressTests(unittest.TestCase):
    """All four traversals of a tree with hundreds of foods match the reference versions."""


def _traversal_case(case):
    def test(self):
        rng, n = rng_for("traversal", case), size_for(case)
        tree = AVLTree() if case % 2 else PriceAVLTree()
        for i in rng.sample(range(n * 10), n):
            tree.insert(f"Item {i:05d}", rng.randint(1, 100_000))
        pre, ino, post, level = reference_orders(tree.root)
        self.assertEqual([x.key for x in tree.preorder()], pre)
        self.assertEqual([x.key for x in tree.inorder()], ino)
        self.assertEqual([x.key for x in tree.postorder()], post)
        self.assertEqual([x.key for x in tree.levelorder()], level)
        self.assertEqual(len(level), n)
    return test


# ---------------------------------------------------------------------------
# 5-6. Merge Sort and Quick Sort against sorted()
# ---------------------------------------------------------------------------

class MergeSortStressTests(unittest.TestCase):
    """Merge Sort equals sorted() and is stable (equal prices keep their order)."""


class QuickSortStressTests(unittest.TestCase):
    """Quick Sort equals sorted() on random, sorted, reversed and duplicate-heavy input."""


def _merge_case(case):
    def test(self):
        rng, n = rng_for("merge", case), size_for(case)
        values = numbers(rng, n, case)
        self.assertEqual(merge_sort(values), sorted(values))
        # Stability: sort (price, original position) by price only; sorted() is stable too.
        rows = [(v, i) for i, v in enumerate(values)]
        self.assertEqual(merge_sort(rows, key=lambda r: r[0]), sorted(rows, key=lambda r: r[0]))
    return test


def _quick_case(case):
    def test(self):
        rng, n = rng_for("quick", case), size_for(case)
        values = numbers(rng, n, case)
        original = list(values)
        self.assertEqual(quick_sort(values), sorted(values))
        self.assertEqual(values, original)              # the input list is not changed
    return test


# ---------------------------------------------------------------------------
# 7. Linear search, binary search and sorted insert against a set
# ---------------------------------------------------------------------------

class SearchStressTests(unittest.TestCase):
    """Linear and binary search find exactly the keys a set says are present."""


def _search_case(case):
    def test(self):
        rng, n = rng_for("search", case), size_for(case)
        unsorted, ordered, truth = [], [], {}
        for key in rng.sample(range(n * 5), n):
            price = rng.randint(1, 10_000)
            unsorted.append((key, price))
            self.assertTrue(sorted_insert(ordered, key, price))
            truth[key] = price
        self.assertEqual([k for k, _ in ordered], sorted(truth))
        self.assertFalse(sorted_insert(ordered, unsorted[0][0], 1))   # duplicate rejected
        for key in rng.sample(range(-5, n * 5 + 5), 300):             # hundreds of lookups
            self.assertEqual(linear_search(unsorted, key), truth.get(key))
            self.assertEqual(binary_search(ordered, key), truth.get(key))
    return test


# ---------------------------------------------------------------------------
# 8. Hand-built queue and stack against collections.deque / list
# ---------------------------------------------------------------------------

class QueueStackStressTests(unittest.TestCase):
    """Hundreds of random enqueue/dequeue and push/pop steps match Python's deque and list."""


def _queue_stack_case(case):
    def test(self):
        rng, n = rng_for("queue-stack", case), size_for(case)
        queue, queue_ref = LinkedQueue(), deque()
        capacity = rng.choice([None, 20, 50])
        stack, stack_ref = LinkedStack(capacity), []
        for step in range(n * 2):
            if rng.random() < 0.55:
                queue.enqueue(step)
                queue_ref.append(step)
                stack.push(step)
                stack_ref.append(step)
                if capacity is not None and len(stack_ref) > capacity:
                    stack_ref.pop(0)                    # the stack drops its oldest entry
            else:
                if queue_ref:
                    self.assertEqual(queue.peek(), queue_ref[0])
                    self.assertEqual(queue.dequeue(), queue_ref.popleft())
                else:
                    with self.assertRaises(IndexError):
                        queue.dequeue()
                if stack_ref:
                    self.assertEqual(stack.peek(), stack_ref[-1])
                    self.assertEqual(stack.pop(), stack_ref.pop())
                else:
                    with self.assertRaises(IndexError):
                        stack.pop()
            self.assertEqual(len(queue), len(queue_ref))
            self.assertEqual(len(stack), len(stack_ref))
    return test


# ---------------------------------------------------------------------------
# 9. Budget planner (meet in the middle) against trying every combination
# ---------------------------------------------------------------------------

class BudgetStressTests(unittest.TestCase):
    """The planner's best total equals the best of every possible plan, for many budgets."""


def _budget_case(case):
    def test(self):
        rng = rng_for("budget", case)
        count = 2 + case % 3                            # 2, 3 or 4 categories
        per_category = {2: 250, 3: 50, 4: 16}[count]    # hundreds of foods / plans per case
        chosen = list(CATEGORIES[:count])
        trees = {c: PriceAVLTree() for c in CATEGORIES}
        for c in chosen:
            for i in range(per_category):
                trees[c].insert(f"{c} {i}", rng.randint(1, 600) * 25)
        # Reference: every possible plan's total, sorted once.
        totals = sorted(sum(p) for p in product(*[[n.price for n in trees[c].inorder()]
                                                  for c in chosen]))
        for _ in range(25):                             # 25 budgets per case
            budget = rng.randint(totals[0] // 2, totals[-1] + 1000)
            best_index = bisect.bisect_right(totals, budget) - 1
            expected = totals[best_index] if best_index >= 0 else None
            plan = plan_within_budget(trees, chosen, budget)
            if expected is None:
                self.assertFalse(plan["fits"])
                self.assertEqual(plan["shortfall"], totals[0] - budget)
            else:
                self.assertTrue(plan["fits"])
                self.assertEqual(plan["total"], expected)
                self.assertEqual(sum(price for _, _, price in plan["picks"]), plan["total"])
                self.assertEqual([c for c, _, _ in plan["picks"]], chosen)
    return test


# ---------------------------------------------------------------------------
# 10. Meal calendar date tree: range queries against filtering every day
# ---------------------------------------------------------------------------

class DateTreeStressTests(unittest.TestCase):
    """Hundreds of planned days; range() and range_total() match a brute-force filter."""


def _date_case(case):
    def test(self):
        rng, n = rng_for("date", case), size_for(case)
        start = date(2026, 1, 1)
        tree, model = DateAVLTree(), {}
        for step in range(n * 2):
            day = start + timedelta(days=rng.randrange(n))
            category = rng.choice(CATEGORIES)
            if rng.random() < 0.7:
                price = rng.randint(1, 50_000)
                tree.set_meal(day, category, f"F{step}", price)
                model.setdefault(day, {})[category] = price
            else:
                tree.remove_meal(day, category)
                model.get(day, {}).pop(category, None)
                if day in model and not model[day]:
                    del model[day]
        check_date_tree(tree)
        self.assertEqual(len(tree), len(model))
        for _ in range(200):                            # 200 range queries per case
            a = start + timedelta(days=rng.randrange(-10, n + 10))
            b = a + timedelta(days=rng.randrange(0, 45))
            days = sorted(d for d in model if a <= d <= b)
            self.assertEqual([node.day for node in tree.range(a, b)], days)
            self.assertEqual(tree.range_total(a, b), sum(sum(model[d].values()) for d in days))
    return test


# ---------------------------------------------------------------------------
# Make the 100 test methods: test_case_01 ... test_case_10 in each class.
# ---------------------------------------------------------------------------

for test_class, make in [(BSTStressTests, _bst_case), (AVLStressTests, _avl_case),
                         (PriceTreeStressTests, _price_case), (TraversalStressTests, _traversal_case),
                         (MergeSortStressTests, _merge_case), (QuickSortStressTests, _quick_case),
                         (SearchStressTests, _search_case), (QueueStackStressTests, _queue_stack_case),
                         (BudgetStressTests, _budget_case), (DateTreeStressTests, _date_case)]:
    for _case in range(CASES):
        _method = make(_case)
        _method.__name__ = f"test_case_{_case + 1:02d}"
        _method.__doc__ = f"{test_class.__doc__.split(':')[0].split(';')[0]} (case {_case + 1}, seed fixed)"
        setattr(test_class, _method.__name__, _method)
# Remove the loop names: unittest would otherwise find the last class again under
# the name "test_class" and run its 10 cases twice.
del test_class, make, _case, _method


if __name__ == "__main__":
    unittest.main()
