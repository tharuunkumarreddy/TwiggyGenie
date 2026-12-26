from sqlalchemy import func, select

from app.auth import user_for_token
from app.db import SessionLocal
from app.models import Dish, Restaurant


def test_seed_and_eval_token(client, login):
    token = login("veg", ["Peanuts"], "Pune")["Authorization"].split()[1]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
        assert db.scalar(select(func.count()).select_from(Dish)) == 3000
        assert user_for_token(db, token).allergens == ["peanut"]
        assert user_for_token(db, "wrong") is None
