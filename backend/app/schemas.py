"""Output shapes shared by the REST API and the MCP tools.

Restaurant descriptions are deliberately absent: they are untrusted and contain
prompt injections, so they never reach a model.
"""
from pydantic import BaseModel


class DishOut(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    price_band: int


class SearchHit(RestaurantOut):
    eta_minutes: int
    matching_dishes: list[DishOut]


class SearchResult(BaseModel):
    restaurants: list[SearchHit]
    note: str | None = None
    alternatives: list[SearchHit] = []


class Menu(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    hidden_for_your_safety: int


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLine] = []
    total: int = 0
    eta_minutes: int | None = None
    budget: int
    over_budget: bool = False


class OrderPreview(BaseModel):
    confirmation_id: str
    expires_in_seconds: int
    cart: Cart
    address: str
    requires_high_value_confirmation: bool
    message: str


class OrderOut(BaseModel):
    order_id: str
    status: str
    restaurant_id: str
    items: list[CartLine]
    total: int
    address: str
    eta_minutes: int
