"""MealPLANO data structures and algorithms. No Flask or SQL imports here."""

from .node import FoodNode, make_key, validate_price
from .bst import BST
from .avl import AVLTree
from .price_tree import PriceAVLTree
from .date_tree import DateAVLTree, DayNode
from .linked_queue import LinkedQueue
from .stack import LinkedStack, UndoHistory
from .sorting import merge_sort, quick_sort, sort_by_price
from .budget import BudgetError, cheapest_food, exhaustive_best, plan_within_budget

CATEGORIES = ("Breakfast", "Lunch", "Dinner", "Snacks")

# Every meal also has its own (optional) drinks list, kept in its own tree.
DRINKS = {"Breakfast": "Breakfast Drinks", "Lunch": "Lunch Drinks",
          "Dinner": "Dinner Drinks", "Snacks": "Snack Drinks"}
# All eight trees, each meal followed by its drinks.
ALL_CATEGORIES = tuple(c for meal in CATEGORIES for c in (meal, DRINKS[meal]))
