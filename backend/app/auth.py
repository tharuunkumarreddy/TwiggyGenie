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


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return secrets.compare_digest(actual.hex(), digest)


def bearer_token(header: str | None) -> str | None:
    scheme, _, token = (header or "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None
