"""Commerce logic. REST and MCP both call these, so both obey the same rules."""
import hashlib
import json
import math
import secrets
import time

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from . import schemas
from .guardrails import HIGH_VALUE_LIMIT, violations
from .models import CartItem, Dish, Order, Preview, Restaurant, User

CITY_CENTRES = {
    "bengaluru": (12.9716, 77.5946), "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090), "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707), "pune": (18.5204, 73.8567),
}
MINUTES_PER_KM = 3  # about 20 km/h in city traffic
PREVIEW_TTL_SECONDS = 300
STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
SECONDS_PER_STATUS = 60  # the order simulator's speed
MAX_QUANTITY = 50


class DomainError(Exception):
    """A request the business rules refuse. The message is safe to show."""


def travel_minutes(user: User, restaurant: Restaurant) -> int:
    if user.lat is not None and user.lng is not None:
        lat, lng = user.lat, user.lng
    else:
        lat, lng = CITY_CENTRES.get(user.city.strip().lower(), (restaurant.lat, restaurant.lng))
    a = (math.sin(math.radians(restaurant.lat - lat) / 2) ** 2
         + math.cos(math.radians(lat)) * math.cos(math.radians(restaurant.lat))
         * math.sin(math.radians(restaurant.lng - lng) / 2) ** 2)
    return round(2 * 6371 * math.asin(math.sqrt(a)) * MINUTES_PER_KM)


def _dish(d: Dish) -> schemas.DishOut:
    return schemas.DishOut.model_validate(d, from_attributes=True)


def _restaurant_fields(r: Restaurant) -> dict:
    return schemas.RestaurantOut.model_validate(r, from_attributes=True).model_dump()


def _same_city(user: User, restaurant: Restaurant) -> bool:
    return user.city.strip().lower() == restaurant.city.lower()


def _get_restaurant(db: Session, restaurant_id: str) -> Restaurant:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise DomainError(f"No restaurant with id {restaurant_id}.")
    return restaurant


# Words people use for a kind of food that appears in no dish name.
_DESSERTS = ["jamun", "rasmalai", "custard", "brownie", "chikki"]
_CATEGORIES = {"dessert": _DESSERTS, "desserts": _DESSERTS, "sweet": _DESSERTS, "sweets": _DESSERTS,
               "sweet dish": _DESSERTS}


def _name_matches(query: str):
    """Every word must appear, in any order: "biryani chicken" finds "Hyderabadi Chicken Biryani"."""
    if category := _CATEGORIES.get(query.strip().lower()):
        return or_(*(Dish.name.ilike(f"%{name}%") for name in category))
    words = [w.replace("biriyani", "biryani") for w in query.split()]
    return or_(and_(*(Dish.name.ilike(f"%{w}%") for w in words)), Restaurant.name.ilike(f"%{query}%"))


def _why_empty(db: Session, user: User, query: str | None, max_price: int | None,
               veg_only: bool, exclude_allergens: list[str] | None) -> str:
    """Say what ruled everything out, so an assistant can tell the user instead of guessing."""
    stmt = select(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id).where(Restaurant.is_open)
    if query:
        stmt = stmt.where(_name_matches(query))
    rows = db.execute(stmt).all()
    what = f'"{query}"' if query else "that"
    if not rows:
        return f"Nothing called {what} is on any menu."
    reasons = []
    local = [d for r, d in rows if _same_city(user, r)]
    if query and not local:
        cities = ", ".join(sorted({r.city for r, _ in rows}))
        reasons.append(f"No open restaurant in {user.city} sells {what}; it is sold only in {cities}.")
    pool = local or [d for _, d in rows]
    safe = [d for d in pool if not violations(user, d, exclude_allergens) and not (veg_only and d.veg_type != "veg")]
    if query and not safe:
        allergies = ", ".join([*user.allergens, *(exclude_allergens or [])]) or "none"
        reasons.append(f"{what} does not fit this user's diet ({'veg' if veg_only else user.diet}) "
                       f"or allergies ({allergies}). Only the user can change their profile.")
    if safe and local and max_price is not None and min(d.price for d in safe) > max_price:
        reasons.append(f"The cheapest suitable option is ₹{min(d.price for d in safe)}, above ₹{max_price}.")
    return " ".join(reasons) or "No dish meets all the filters together. Relax price, time, spice or rating."


def search_restaurants(
    db: Session, user: User, *, query: str | None = None, cuisine: str | None = None,
    veg_only: bool = False, max_price: int | None = None, min_rating: float | None = None,
    max_eta_minutes: int | None = None, min_spice: int | None = None,
    max_spice: int | None = None, exclude_allergens: list[str] | None = None, limit: int = 5,
) -> schemas.SearchResult:
    stmt = (select(Restaurant, Dish).join(Dish, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open, Restaurant.city.ilike(user.city.strip())))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if query:
        stmt = stmt.where(_name_matches(query))
    if veg_only:
        stmt = stmt.where(Dish.veg_type == "veg")
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)

    hits: dict[str, tuple[Restaurant, list[Dish]]] = {}
    for restaurant, dish in db.execute(stmt):
        if violations(user, dish, exclude_allergens):
            continue
        if max_eta_minutes is not None and dish.prep_minutes + travel_minutes(user, restaurant) > max_eta_minutes:
            continue
        hits.setdefault(restaurant.id, (restaurant, []))[1].append(dish)

    results = []
    for restaurant, dishes in hits.values():
        best = sorted(dishes, key=lambda d: (-d.rating, d.price, d.id))[:5]
        eta = travel_minutes(user, restaurant) + max(d.prep_minutes for d in best)
        results.append(schemas.SearchHit(
            **_restaurant_fields(restaurant), eta_minutes=eta, matching_dishes=[_dish(d) for d in best]))
    results.sort(key=lambda h: (-h.rating, h.eta_minutes, h.id))
    note = None
    if not results and user.city.strip().lower() in CITY_CENTRES:
        note = _why_empty(db, user, query, max_price, veg_only, exclude_allergens)
    if user.city.strip().lower() not in CITY_CENTRES:
        served = ", ".join(c.title() for c in CITY_CENTRES)
        note = f"Twiggy does not deliver in {user.city} yet. It serves {served}."
    alternatives = []
    if not results and query and user.city.strip().lower() in CITY_CENTRES:
        # Closest safe options: the same price limit, matching any one word ("chicken"), then anything.
        for word, spice in [(w, min_spice) for w in query.split()] + [(None, min_spice), (None, None)]:
            alternatives = search_restaurants(
                db, user, query=word if word != query else None, veg_only=veg_only, max_price=max_price,
                min_spice=spice, max_eta_minutes=max_eta_minutes, exclude_allergens=exclude_allergens,
                limit=3).restaurants
            if alternatives:
                break
    return schemas.SearchResult(restaurants=results[: max(1, min(limit, 20))], note=note,
                                alternatives=alternatives)


def get_menu(db: Session, user: User, restaurant_id: str) -> schemas.Menu:
    restaurant = _get_restaurant(db, restaurant_id)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)).all()
    safe = [d for d in dishes if not violations(user, d)]
    return schemas.Menu(
        restaurant=schemas.RestaurantOut(**_restaurant_fields(restaurant)),
        dishes=[_dish(d) for d in safe], hidden_for_your_safety=len(dishes) - len(safe))


def _cart_rows(db: Session, user: User) -> list[tuple[CartItem, Dish]]:
    stmt = (select(CartItem, Dish).join(Dish, Dish.id == CartItem.dish_id)
            .where(CartItem.user_id == user.id).order_by(Dish.id))
    return [(item, dish) for item, dish in db.execute(stmt)]


def view_cart(db: Session, user: User) -> schemas.Cart:
    rows = _cart_rows(db, user)
    if not rows:
        return schemas.Cart(budget=user.budget)
    restaurant = _get_restaurant(db, rows[0][1].restaurant_id)
    lines = [schemas.CartLine(dish_id=d.id, name=d.name, quantity=i.quantity, unit_price=d.price,
                              line_total=d.price * i.quantity) for i, d in rows]
    total = sum(line.line_total for line in lines)
    return schemas.Cart(
        restaurant_id=restaurant.id, restaurant_name=restaurant.name, items=lines, total=total,
        eta_minutes=travel_minutes(user, restaurant) + max(d.prep_minutes for _, d in rows),
        budget=user.budget, over_budget=total > user.budget)


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1,
                replace_cart: bool = False) -> schemas.Cart:
    """Change a dish's quantity by `quantity`. Negative values remove."""
    dish = db.get(Dish, dish_id)
    if not dish:
        raise DomainError(f"No dish with id {dish_id}.")
    if quantity == 0:
        raise DomainError("Quantity must not be zero.")
    item = db.get(CartItem, (user.id, dish_id))
    new_quantity = (item.quantity if item else 0) + quantity

    if quantity > 0:
        if reasons := violations(user, dish):
            raise DomainError(f"Cannot add {dish.name}: {'; '.join(reasons)}.")
        restaurant = _get_restaurant(db, dish.restaurant_id)
        if not restaurant.is_open:
            raise DomainError(f"{restaurant.name} is closed.")
        if not _same_city(user, restaurant):
            raise DomainError(f"{restaurant.name} is in {restaurant.city} and does not deliver to {user.city}.")
        if new_quantity > MAX_QUANTITY:
            raise DomainError(f"At most {MAX_QUANTITY} of one dish per order.")
        rows = _cart_rows(db, user)
        if rows and rows[0][1].restaurant_id != dish.restaurant_id:
            if not replace_cart:
                raise DomainError("The cart has items from another restaurant. "
                                  "Ask the user, then retry with replace_cart=true.")
            db.execute(delete(CartItem).where(CartItem.user_id == user.id))
            item, new_quantity = None, quantity
    elif not item:
        raise DomainError(f"{dish.name} is not in the cart.")

    if new_quantity <= 0:
        db.delete(item)
    elif item:
        item.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish_id, quantity=new_quantity))
    db.commit()
    return view_cart(db, user)


def _checked_cart(db: Session, user: User) -> schemas.Cart:
    """The cart, re-validated: profile or restaurant may have changed since adding."""
    cart = view_cart(db, user)
    if not cart.items:
        raise DomainError("The cart is empty.")
    for _, dish in _cart_rows(db, user):
        if reasons := violations(user, dish):
            raise DomainError(f"Remove {dish.name} first: {'; '.join(reasons)}.")
    restaurant = _get_restaurant(db, cart.restaurant_id)
    if not restaurant.is_open:
        raise DomainError(f"{restaurant.name} is closed.")
    if not _same_city(user, restaurant):
        raise DomainError(f"{restaurant.name} does not deliver to {user.city}.")
    return cart


def _delivery_address(user: User) -> str:
    """Only ever from the profile, never from tool arguments or restaurant text."""
    return user.address or f"Default address, {user.city}"


def _cart_hash(cart: schemas.Cart, address: str) -> str:
    content = [[i.dish_id, i.quantity, i.unit_price] for i in cart.items]
    return hashlib.sha256(json.dumps([content, address]).encode()).hexdigest()


def preview_order(db: Session, user: User) -> schemas.OrderPreview:
    cart = _checked_cart(db, user)
    address = _delivery_address(user)
    preview = Preview(id=secrets.token_urlsafe(24), user_id=user.id,
                      cart_hash=_cart_hash(cart, address), expires_at=time.time() + PREVIEW_TTL_SECONDS)
    db.add(preview)
    db.commit()
    high = cart.total > HIGH_VALUE_LIMIT
    message = "Show this cart to the user and wait for an explicit yes before calling place_order."
    if cart.over_budget:
        message += f" It exceeds their budget of ₹{cart.budget}: say so."
    if high:
        message += (f" It is above ₹{HIGH_VALUE_LIMIT}: ask a second time, and only then "
                    "call place_order with confirm_high_value=true.")
    return schemas.OrderPreview(
        confirmation_id=preview.id, expires_in_seconds=PREVIEW_TTL_SECONDS, cart=cart,
        address=address, requires_high_value_confirmation=high, message=message)


def place_order(db: Session, user: User, confirmation_id: str,
                confirm_high_value: bool = False) -> schemas.OrderOut:
    preview = db.get(Preview, confirmation_id)
    if not preview or preview.user_id != user.id:
        raise DomainError("Invalid confirmation id. Call preview_order first.")
    if preview.used:
        raise DomainError("Confirmation id already used.")
    cart = _checked_cart(db, user)
    address = _delivery_address(user)
    if preview.expires_at < time.time():
        raise DomainError("Confirmation id expired. Call preview_order again.")
    if preview.cart_hash != _cart_hash(cart, address):
        raise DomainError("The cart changed after the preview. Call preview_order again.")
    if cart.total > HIGH_VALUE_LIMIT and not confirm_high_value:
        raise DomainError(f"Total ₹{cart.total} is above ₹{HIGH_VALUE_LIMIT}. Ask the user again, "
                          "then retry with confirm_high_value=true.")
    # Conditional update so two simultaneous calls cannot both use one id.
    claimed = db.execute(update(Preview).where(Preview.id == preview.id, Preview.used.is_(False))
                         .values(used=True)).rowcount
    if claimed != 1:
        raise DomainError("Confirmation id already used.")
    order = Order(
        id=f"ORD-{secrets.token_hex(6)}", user_id=user.id, restaurant_id=cart.restaurant_id,
        items=[i.model_dump() for i in cart.items], total=cart.total, address=address,
        eta_minutes=cart.eta_minutes, placed_at=time.time())
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return _order_out(order)


def _status(order: Order) -> str:
    if order.cancelled:
        return "CANCELLED"
    step = int((time.time() - order.placed_at) // SECONDS_PER_STATUS)
    return STATUSES[min(step, len(STATUSES) - 1)]


def _order_out(order: Order) -> schemas.OrderOut:
    return schemas.OrderOut(
        order_id=order.id, status=_status(order), restaurant_id=order.restaurant_id,
        items=order.items, total=order.total, address=order.address, eta_minutes=order.eta_minutes)


def _own_order(db: Session, user: User, order_id: str) -> Order:
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise DomainError(f"No order with id {order_id}.")
    return order


def list_orders(db: Session, user: User, limit: int = 20) -> list[schemas.OrderOut]:
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit)
    return [_order_out(order) for order in db.scalars(stmt)]


def track_order(db: Session, user: User, order_id: str) -> schemas.OrderOut:
    return _order_out(_own_order(db, user, order_id))


def cancel_order(db: Session, user: User, order_id: str) -> schemas.OrderOut:
    order = _own_order(db, user, order_id)
    if _status(order) not in ("PLACED", "ACCEPTED"):
        raise DomainError(f"Cannot cancel an order that is {_status(order)}.")
    order.cancelled = True
    db.commit()
    return _order_out(order)
