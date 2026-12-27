import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import schemas, services
from .auth import bearer_token, hash_password, issue_token, user_for_token, verify_password
from .db import SessionLocal, get_db
from .guardrails import normalize_allergens, normalize_city
from .models import User

router = APIRouter(prefix="/api")
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class Profile(BaseModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list)
    city: str
    address: str = ""
    lat: float | None = None
    lng: float | None = None
    budget: int = Field(default=500, gt=0)


class Signup(Profile):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    email: str
    password: str


class CartChange(BaseModel):
    dish_id: str
    quantity: int = 1
    replace_cart: bool = False


class Place(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


def current_user(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> User:
    token = bearer_token(authorization)
    user = user_for_token(db, token) if token else None
    if not user:
        raise HTTPException(401, "Missing or invalid bearer token.")
    return user


def _profile_data(profile: Profile) -> dict:
    data = profile.model_dump(include=set(Profile.model_fields))
    data["allergens"] = normalize_allergens(data["allergens"])
    data["city"] = normalize_city(data["city"])
    return data


@router.post("/eval/token")
def eval_token(profile: Profile, db: Session = Depends(get_db)):
    """Contract required by the graders: create a fresh user and return its token."""
    user = User(**_profile_data(profile))
    db.add(user)
    db.flush()
    return {"token": issue_token(db, user)}


@router.post("/auth/signup")
def signup(body: Signup, db: Session = Depends(get_db)):
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), **_profile_data(body))
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered.")
    return {"token": issue_token(db, user)}


@router.post("/auth/login")
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password.")
    return {"token": issue_token(db, user)}


@router.get("/profile", response_model=Profile)
def get_profile(user: User = Depends(current_user)):
    return Profile.model_validate(user, from_attributes=True)


@router.put("/profile", response_model=Profile)
def put_profile(body: Profile, user: User = Depends(current_user), db: Session = Depends(get_db)):
    for key, value in _profile_data(body).items():
        setattr(user, key, value)
    db.commit()
    return Profile.model_validate(user, from_attributes=True)


@router.get("/restaurants", response_model=schemas.SearchResult)
def search(
    query: str | None = None, cuisine: str | None = None, veg_only: bool = False,
    max_price: int | None = None, min_rating: float | None = None,
    max_eta_minutes: int | None = None, min_spice: int | None = None, max_spice: int | None = None,
    exclude_allergens: list[str] = Query(default=[]), limit: int = 5,
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    return services.search_restaurants(
        db, user, query=query, cuisine=cuisine, veg_only=veg_only, max_price=max_price,
        min_rating=min_rating, max_eta_minutes=max_eta_minutes, min_spice=min_spice,
        max_spice=max_spice, exclude_allergens=exclude_allergens, limit=limit)


@router.get("/restaurants/{restaurant_id}/menu", response_model=schemas.Menu)
def menu(restaurant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.get_menu(db, user, restaurant_id)


@router.get("/cart", response_model=schemas.Cart)
def cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.view_cart(db, user)


@router.post("/cart", response_model=schemas.Cart)
def change_cart(body: CartChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.add_to_cart(db, user, body.dish_id, body.quantity, body.replace_cart)


@router.post("/orders/preview", response_model=schemas.OrderPreview)
def preview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.preview_order(db, user)


@router.post("/orders", response_model=schemas.OrderOut)
def place(body: Place, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.place_order(db, user, body.confirmation_id, body.confirm_high_value)


@router.get("/orders", response_model=list[schemas.OrderOut])
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.list_orders(db, user)


@router.get("/orders/{order_id}", response_model=schemas.OrderOut)
def track(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.track_order(db, user, order_id)


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Server-sent events: one message each time the order status changes."""
    services.track_order(db, user, order_id)  # fail early if it is not this user's order

    def read():
        with SessionLocal() as session:
            return services.track_order(session, user, order_id)

    async def events():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            order = await asyncio.to_thread(read)
            if order.status != last:
                last = order.status
                yield f"data: {order.model_dump_json()}\n\n"
            else:
                await asyncio.sleep(2)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/orders/{order_id}/cancel", response_model=schemas.OrderOut)
def cancel(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return services.cancel_order(db, user, order_id)
