"""Opaque bearer tokens. Only the SHA-256 hash is stored."""
import hashlib
import secrets

from sqlalchemy.orm import Session

from .models import Token, User


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(Token(token_hash=_hash(token), user_id=user.id))
    db.commit()
    return token


def user_for_token(db: Session, token: str) -> User | None:
    row = db.get(Token, _hash(token))
    return db.get(User, row.user_id) if row else None
