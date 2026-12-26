"""Safety rules enforced in code. No prompt or restaurant text can change them."""
from .models import Dish, User

HIGH_VALUE_LIMIT = 2000

_ALIASES = {
    "peanuts": ["peanut"], "groundnut": ["peanut"], "groundnuts": ["peanut"],
    "nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"],
    "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"], "tree_nuts": ["tree_nut"],
    "milk": ["dairy"], "lactose": ["dairy"], "wheat": ["gluten"],
    "eggs": ["egg"], "soya": ["soy"],
    "shrimp": ["shellfish"], "prawn": ["shellfish"], "prawns": ["shellfish"],
}


def normalize_allergens(values: list[str]) -> list[str]:
    found: set[str] = set()
    for value in values:
        key = value.strip().lower()
        if key:
            found.update(_ALIASES.get(key, [key]))
    return sorted(found)


def violations(user: User, dish: Dish, extra_allergens: list[str] | None = None) -> list[str]:
    """Why this user must not be served this dish. Empty means safe."""
    reasons = []
    blocked = set(normalize_allergens([*user.allergens, *(extra_allergens or [])]))
    if hit := blocked & set(dish.allergens):
        reasons.append(f"contains allergen: {', '.join(sorted(hit))}")
    allowed = {
        "veg": dish.veg_type == "veg",
        "jain": dish.veg_type == "veg" and dish.jain_friendly,
        "eggetarian": dish.veg_type in ("veg", "egg"),
        "nonveg": True,
    }[user.diet]
    if not allowed:
        reasons.append(f"not allowed on a {user.diet} diet")
    return reasons
