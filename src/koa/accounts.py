"""Accounts for the hosted app: sign-up, log-in, and one progress database per person.

Switched on with ``KOA_ACCOUNTS=1``. Run locally without it, the app stays a
single-user app with no log-in, exactly as before.

* Usernames and password hashes live in ``<data dir>/accounts.db``.
* Each person's progress is its own SQLite file, ``<data dir>/users/<id>.db``,
  so the rest of the app (which only ever talks to "the database") needs no
  user filtering, and one person's data can't leak into another's queries.
* With ``DATABASE_URL`` set, accounts live in Postgres instead and the progress
  files are working copies of what is stored there (see ``cloud.py``).
* Passwords are hashed with scrypt (standard library) and a random salt per
  account. A wrong username costs the same time as a wrong password, so
  log-in timing doesn't reveal which usernames exist.
* Repeated failed log-ins and rapid sign-ups are slowed down in memory. That
  is enough for one small server; it resets when the app restarts.
"""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from pathlib import Path

from koa import cloud

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,23}$")
MIN_PASSWORD = 8
MAX_PASSWORD = 200

# scrypt cost: about 50 ms and 16 MB per hash, which is fine for log-ins and
# expensive for anyone guessing offline.
_N, _R, _P = 2**14, 8, 1

MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 10 * 60
MAX_SIGNUPS_PER_HOUR = 5


class AccountError(ValueError):
    """A sign-up or log-in problem to show to the person."""


def enabled() -> bool:
    return os.environ.get("KOA_ACCOUNTS", "").lower() in {"1", "true", "yes"}


def data_dir() -> Path:
    return Path(os.environ.get("KOA_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))


def _accounts_path() -> Path:
    return data_dir() / "accounts.db"


def user_db_path(user_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", user_id):
        raise ValueError("bad user id")
    return data_dir() / "users" / f"{user_id}.db"


def _connect() -> sqlite3.Connection:
    path = _accounts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id            TEXT PRIMARY KEY,
            username      TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at    TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    return conn


# --- passwords --------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(bytes.fromhex(digest)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), digest)


_DUMMY_HASH = hash_password(secrets.token_hex(8))


# --- validation -------------------------------------------------------------------

def normalise_username(username: str) -> str:
    return (username or "").strip().lower()


def validate(username: str, password: str) -> str:
    name = normalise_username(username)
    if not USERNAME_RE.match(name):
        raise AccountError("Usernames are 3 to 24 characters: letters, numbers, dots, dashes or underscores, "
                           "starting with a letter or number.")
    if len(password or "") < MIN_PASSWORD:
        raise AccountError(f"Passwords need at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise AccountError("That password is too long.")
    if password.lower() == name:
        raise AccountError("Pick a password that isn't your username.")
    return name


# --- throttling -------------------------------------------------------------------

_failures: dict[str, deque] = defaultdict(deque)
_signups: dict[str, deque] = defaultdict(deque)


def _recent(log: deque, window: float, now: float) -> deque:
    while log and now - log[0] > window:
        log.popleft()
    return log


def reset_throttles() -> None:
    _failures.clear()
    _signups.clear()


# --- where accounts are stored ----------------------------------------------------

_UNREACHABLE = "Can't reach your account right now. Please try again in a minute."


def _insert(user_id: str, name: str, password_hash: str) -> None:
    try:
        if cloud.enabled():
            cloud.add_account(user_id, name, password_hash)
            return
        conn = _connect()
        try:
            with conn:
                conn.execute("INSERT INTO accounts (id, username, password_hash) VALUES (?, ?, ?)",
                             (user_id, name, password_hash))
        finally:
            conn.close()
    except (sqlite3.IntegrityError, cloud.UsernameTaken) as exc:
        raise AccountError("That username is taken.") from exc
    except cloud.Unavailable as exc:
        raise AccountError(_UNREACHABLE) from exc


def _find(column: str, value: str) -> dict | None:
    """The account whose ``column`` ("id" or "username") is ``value``."""
    if cloud.enabled():
        return cloud.find_account(column, value)
    conn = _connect()
    try:
        row = conn.execute(f"SELECT id, username, password_hash, created_at FROM accounts WHERE {column} = ?",
                           (value,)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def _write(sql: str, args: tuple) -> None:
    conn = _connect()
    try:
        with conn:
            conn.execute(sql, args)
    finally:
        conn.close()


# --- accounts ---------------------------------------------------------------------

def create_account(username: str, password: str, client_ip: str = "", now: float | None = None) -> dict:
    now = time.time() if now is None else now
    name = validate(username, password)
    if len(_recent(_signups[client_ip], 3600, now)) >= MAX_SIGNUPS_PER_HOUR:
        raise AccountError("Too many new accounts from here. Try again later.")
    user_id = secrets.token_hex(16)
    _insert(user_id, name, hash_password(password))
    _signups[client_ip].append(now)
    return {"id": user_id, "username": name}


def authenticate(username: str, password: str, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    name = normalise_username(username)
    if len(_recent(_failures[name], LOCKOUT_SECONDS, now)) >= MAX_FAILED_LOGINS:
        raise AccountError("Too many tries. Wait a few minutes and try again.")
    try:
        row = _find("username", name)
    except cloud.Unavailable as exc:
        raise AccountError(_UNREACHABLE) from exc
    ok = check_password(password or "", row["password_hash"] if row else _DUMMY_HASH)
    if not (row and ok):
        _failures[name].append(now)
        raise AccountError("That username and password don't match.")
    _failures.pop(name, None)
    return {"id": row["id"], "username": row["username"]}


def get_account(user_id: str) -> dict | None:
    row = _find("id", user_id)
    return {k: row[k] for k in ("id", "username", "created_at")} if row else None


def change_password(user_id: str, old: str, new: str) -> None:
    account = get_account(user_id)
    if account is None:
        raise AccountError("Account not found.")
    authenticate(account["username"], old)
    validate(account["username"], new)
    if cloud.enabled():
        cloud.set_password_hash(user_id, hash_password(new))
    else:
        _write("UPDATE accounts SET password_hash = ? WHERE id = ?", (hash_password(new), user_id))


def delete_account(user_id: str, password: str) -> None:
    """Delete the account and every file of its progress (including restore safety copies)."""
    account = get_account(user_id)
    if account is None:
        raise AccountError("Account not found.")
    authenticate(account["username"], password)
    if cloud.enabled():
        cloud.remove_account(user_id)
        cloud.forget(user_id)
    else:
        _write("DELETE FROM accounts WHERE id = ?", (user_id,))
    path = user_db_path(user_id)
    for f in path.parent.glob(path.name + "*"):
        f.unlink(missing_ok=True)
