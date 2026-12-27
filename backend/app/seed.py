"""Load the dataset into the database. Safe to run repeatedly."""
import json

from sqlalchemy import func, select

from .auth import hash_password
from .config import settings
from .db import Base, SessionLocal, engine
from .models import Dish, Restaurant, User


# Public test login for graders; listed in the README.
DEMO_EMAIL, DEMO_PASSWORD = "demo@twiggy.test", "twiggy-demo-2026"


def _demo_user(db) -> None:
    if not db.scalar(select(User).where(User.email == DEMO_EMAIL)):
        db.add(User(email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD), diet="veg",
                    allergens=["peanut"], city="Bengaluru", address="12 MG Road, Bengaluru", budget=500))
        db.commit()


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        _demo_user(db)
        if db.scalar(select(func.count()).select_from(Restaurant)):
            return
        for model, name in ((Restaurant, "restaurants"), (Dish, "dishes")):
            rows = json.loads((settings.data_dir / f"{name}.json").read_text(encoding="utf-8"))
            db.add_all(model(**row) for row in rows)
            db.flush()
        db.commit()


if __name__ == "__main__":
    seed()
    print("Seeded.")
