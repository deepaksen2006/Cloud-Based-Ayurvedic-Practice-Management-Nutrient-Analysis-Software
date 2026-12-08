"""Shared food restriction matching for allergies and patient exclusions."""

from typing import Any
import re


RESTRICTION_GROUPS = {
    "dairy": {
        "milk", "dairy", "cow milk", "buffalo milk", "goat milk",
        "cream", "butter", "ghee", "cheese", "paneer", "malai",
        "curd", "yogurt", "dahi", "raita", "lassi", "milkshake",
        "whey", "casein", "caseinate", "sodium caseinate", "milk powder", "buttermilk",
    },
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts", "arachis", "moongfali", "mungfali", "मूंगफली"},
    "egg": {"egg", "eggs", "albumen", "egg white", "egg yolk"},
    "soy": {"soy", "soya", "soybean", "soybeans", "tofu", "tempeh"},
    "sesame": {"sesame", "sesame seeds", "tahini", "til"},
    "wheat": {"wheat", "wheat flour", "semolina", "suji", "sooji", "atta", "maida"},
}


def normalize_term(value: Any) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(value or "").casefold().replace("_", " ")).split())


def contains_term(text, term):
    return bool(term and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text))


def restriction_terms(value: Any) -> set[str]:
    term = normalize_term(value)
    terms = {term} if term else set()
    for group in RESTRICTION_GROUPS.values():
        if term in group or any(contains_term(term, item) for item in group):
            terms.update(group)
    return terms


def food_restriction_text(food: dict[str, Any]) -> set[str]:
    values = [food.get("food_name", "")]
    for field in ("ingredients", "allergens"):
        field_value = food.get(field, [])
        if isinstance(field_value, str):
            values.extend(field_value.replace("|", ",").split(","))
        else:
            values.extend(field_value or [])

    return {normalize_term(value) for value in values if normalize_term(value)}


def matches_food_restriction(food: dict[str, Any], restriction: Any) -> bool:
    food_terms = food_restriction_text(food)
    restricted_terms = restriction_terms(restriction)
    return any(
        contains_term(food_term, restricted_term)
        for food_term in food_terms
        for restricted_term in restricted_terms
    )


def ingredient_uncertainty(food, *, peanut=False):
    """Reject absent/explicitly uncertain composition, never assume an empty recipe is safe."""
    ingredients = food.get("ingredients")
    if isinstance(ingredients, str):
        ingredients = ingredients.replace('|', ',').split(',')
    if not isinstance(ingredients, list) or not ingredients or any(not isinstance(i, str) for i in ingredients):
        return True
    terms = {normalize_term(i) for i in ingredients}
    if food.get('ingredients_complete') is False or terms & {'', 'unknown', 'unspecified', 'not provided', 'mixed ingredients', 'sauce', 'mixed nuts'}:
        return True
    # Generic oil cannot establish its source for a recorded peanut allergy.
    return peanut and bool(terms & {'oil', 'vegetable oil'})
