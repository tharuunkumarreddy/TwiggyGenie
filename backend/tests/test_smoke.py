import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db".replace("\\", "/")

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.auth import user_for_token
from app.db import SessionLocal
from app.main import app
from app.models import Dish, Restaurant


def test_seed_and_eval_token():
    with TestClient(app) as client:
        res = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["Peanut"], "city": "Pune", "budget": 400},
        )
        assert res.status_code == 200
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(Restaurant)) == 120
            assert db.scalar(select(func.count()).select_from(Dish)) == 3000
            user = user_for_token(db, res.json()["token"])
            assert user.allergens == ["peanut"]
            assert user_for_token(db, "wrong") is None
