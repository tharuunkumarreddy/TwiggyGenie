"""Safety rules enforced in code. No prompt or restaurant text can change them."""
import re

from .models import Dish, User

HIGH_VALUE_LIMIT = 2000
_TAGGED = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}

_ALIASES = {
    "peanuts": ["peanut"], "groundnut": ["peanut"], "groundnuts": ["peanut"],
    "nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"],
    "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"], "tree_nuts": ["tree_nut"],
    "milk": ["dairy"], "lactose": ["dairy"], "wheat": ["gluten"],
    "eggs": ["egg"], "soya": ["soy"],
    "shrimp": ["shellfish"], "prawn": ["shellfish"], "prawns": ["shellfish"],
    "crab": ["shellfish"], "lobster": ["shellfish"], "seafood": ["shellfish"],
    "cashew": ["tree_nut"], "almond": ["tree_nut"], "walnut": ["tree_nut"],
    "pistachio": ["tree_nut"], "hazelnut": ["tree_nut"],
}

_CITIES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi",
           "madras": "Chennai", "poona": "Pune"}
_STRICTNESS = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}


def normalize_city(city: str) -> str:
    key = " ".join(city.lower().split())
    return _CITIES.get(key, key.title())


def stricter_diet(first: str, second: str | None) -> str:
    return max(first, second or first, key=_STRICTNESS.__getitem__)


_FOR_OTHERS = re.compile(
    r"\bfor (?:my|a|our) (?:friend|guest|colleague|mom|mum|dad|wife|husband|partner|brother|sister|roommate)s?\b")


def stated_diet(text: str) -> str | None:
    """A diet the user mentions in chat. It can only tighten the profile, never loosen it."""
    # Skip sentences about someone else's food, and negations such as "not vegetarian".
    lowered = " ".join(s for s in re.split(r"[.!?\n]", text.lower()) if not _FOR_OTHERS.search(s))
    lowered = re.sub(r"\bnot\s+(?:a\s+)?(?:pure\s+)?(?:jain|veg|vegetarian|vegan|eggetarian)\b", " ", lowered)
    if re.search(r"\bjain\b", lowered):
        return "jain"
    if re.search(r"(?<!non )(?<!non-)\b(?:veg|vegetarian|vegan|shakahari)\b", lowered):
        return "veg"
    return "eggetarian" if re.search(r"\beggetarian\b", lowered) else None


def stated_max_minutes(text: str) -> int | None:
    match = re.search(r"\b(?:in|within|under)\s+(\d{1,3})\s*min", text.lower())
    return int(match.group(1)) if match else None


def normalize_allergens(values: list[str]) -> list[str]:
    found: set[str] = set()
    for value in values:
        key = value.strip().lower()
        if key:
            if key not in _ALIASES and key.endswith("s") and key[:-1] in [*_ALIASES, "peanut", "egg"]:
                key = key[:-1]
            found.update(_ALIASES.get(key, [key]))
    return sorted(found)


def violations(user: User, dish: Dish, extra_allergens: list[str] | None = None,
               diet: str | None = None) -> list[str]:
    """Why this user must not be served this dish. Empty means safe."""
    reasons = []
    blocked = set(normalize_allergens([*user.allergens, *(extra_allergens or [])]))
    if hit := blocked & set(dish.allergens):
        reasons.append(f"contains allergen: {', '.join(sorted(hit))}")
    # Allergies the data has no tag for (say "mushroom") are matched against the dish name.
    if named := [a for a in blocked if a not in _TAGGED and a.rstrip("s") in dish.name.lower()]:
        reasons.append(f"name mentions: {', '.join(sorted(named))}")
    diet = stricter_diet(user.diet, diet)
    allowed = {
        "veg": dish.veg_type == "veg",
        "jain": dish.veg_type == "veg" and dish.jain_friendly,
        "eggetarian": dish.veg_type in ("veg", "egg"),
        "nonveg": True,
    }[diet]
    if not allowed:
        reasons.append(f"not allowed on a {diet} diet")
    return reasons


_ALLERGEN_WORDS = ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut", *_ALIASES]
_BUDGET = re.compile(
    r"(?:under|below|within|less than|max(?:imum)?|budget(?: of| is)?)\s*(?:₹|rs\.?|inr)?\s*"
    r"(\d{2,6})(?!\d)(?!\s*(?:min|km))")


def stated_allergens(text: str) -> list[str]:
    """Allergies mentioned in chat, which may not be in the profile. Errs on the side of caution."""
    found = []
    for sentence in re.split(r"[.!?\n]", text.lower()):
        for word in _ALLERGEN_WORDS:
            term = re.escape(word) + "s?"
            said = (rf"\b(?:no|without|avoid)\s+(?:any\s+)?{term}\b|\b{term}[- ]free\b"
                    rf"|\b{term} allergy\b")
            if re.search(said, sentence) or ("allerg" in sentence and re.search(rf"\b{term}\b", sentence)):
                found.append(word)
    return normalize_allergens(found)


def stated_budget(text: str) -> int | None:
    """A spending limit such as "under ₹300"."""
    match = _BUDGET.search(text.lower().replace(",", ""))
    return int(match.group(1)) if match else None


_YES = re.compile(
    r"^\s*(?:yes|yep|yeah|y|sure|ok|okay|confirm|confirmed|go ahead|place (?:the |my )?order|haan?|haanji)"
    r"(?:[\s,]+(?:please|confirm|go ahead|do it|place it|place (?:the |my )?order|order it))*\s*[.!]*\s*$",
    re.IGNORECASE)


def is_explicit_yes(text: str) -> bool:
    """Only a plain yes counts. "yes but make it two" is a change, not a confirmation."""
    return bool(_YES.match(text))
