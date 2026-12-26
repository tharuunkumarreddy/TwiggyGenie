from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .auth import issue_token
from .db import get_db
from .models import User
from .seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()
    yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)


class EvalProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int = Field(default=500, gt=0)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/api/eval/token")
def eval_token(profile: EvalProfile, db: Session = Depends(get_db)):
    """Contract required by the graders: create a fresh user and return its token."""
    data = profile.model_dump()
    data["allergens"] = [a.strip().lower() for a in data["allergens"]]
    user = User(**data)
    db.add(user)
    db.flush()
    return {"token": issue_token(db, user)}
