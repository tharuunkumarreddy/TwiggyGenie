"""Load the dataset into the database. Safe to run repeatedly."""
import json

from sqlalchemy import func, select

from .config import settings
from .db import Base, SessionLocal, engine
from .models import Dish, Restaurant


def seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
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
