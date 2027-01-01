"""Accounts and logins. Only hashes of passwords and session tokens are stored."""
import hashlib
import hmac
import secrets
import time
from collections import defaultdict

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import text

from db import engine

SESSION_HOURS = 12
MIN_PASSWORD_LENGTH = 10
MAX_FAILURES, FAILURE_WINDOW = 10, 15 * 60

_bearer = HTTPBearer(auto_error=False)
_failures: dict[str, list[float]] = defaultdict(list)


class User(BaseModel):
    user_id: int
    username: str
    full_name: str


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt)}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), digest)


# Compared against when the username does not exist, so both cases take the same time
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def save_user(conn, username: str, full_name: str, password: str) -> None:
    """Create a user, or reset the password of an existing one and sign them out."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
    user_id = conn.execute(text("""
        INSERT INTO users (username, full_name, password_hash) VALUES (:u, :n, :p)
        ON CONFLICT (username) DO UPDATE
            SET full_name = EXCLUDED.full_name, password_hash = EXCLUDED.password_hash, is_active = TRUE
        RETURNING user_id
    """), {"u": username.strip().lower(), "n": full_name, "p": hash_password(password)}).scalar_one()
    conn.execute(text("DELETE FROM sessions WHERE user_id = :id"), {"id": user_id})


def login(username: str, password: str, address: str) -> tuple[str, User]:
    username = username.strip().lower()
    key, now = f"{address}|{username}", time.monotonic()
    _failures[key] = [t for t in _failures[key] if now - t < FAILURE_WINDOW]
    if len(_failures[key]) >= MAX_FAILURES:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")

    with engine.begin() as conn:
        row = conn.execute(text("""
            SELECT user_id, username, full_name, password_hash FROM users
            WHERE username = :u AND is_active
        """), {"u": username}).mappings().fetchone()
        ok = verify_password(password, row["password_hash"] if row else _DUMMY_HASH)
        if not row or not ok:
            _failures[key].append(now)
            raise HTTPException(401, "Wrong username or password.")
        _failures.pop(key, None)
        token = secrets.token_urlsafe(32)
        conn.execute(text("DELETE FROM sessions WHERE expires_at < now()"))
        conn.execute(text("""
            INSERT INTO sessions (token_hash, user_id, expires_at)
            VALUES (:t, :id, now() + make_interval(hours => :h))
        """), {"t": _token_hash(token), "id": row["user_id"], "h": SESSION_HOURS})
    return token, User(**{k: row[k] for k in ("user_id", "username", "full_name")})


def logout(token: str) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM sessions WHERE token_hash = :t"), {"t": _token_hash(token)})


def current_user(
    request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> User:
    if credentials:
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT u.user_id, u.username, u.full_name FROM sessions s JOIN users u USING (user_id)
                WHERE s.token_hash = :t AND s.expires_at > now() AND u.is_active
            """), {"t": _token_hash(credentials.credentials)}).mappings().fetchone()
        if row:
            request.state.token = credentials.credentials
            return User(**row)
    raise HTTPException(401, "Please sign in.")
