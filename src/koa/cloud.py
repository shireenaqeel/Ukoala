"""Keeps accounts, progress and log-ins in Postgres, for hosts whose disk is wiped.

Switched on by setting ``DATABASE_URL``. Free hosts throw the disk away whenever
the app sleeps, so the SQLite files the app works on are only a working copy:

* When someone's progress is first needed, their database is downloaded.
* A background thread notices when a file changes and uploads a compressed
  snapshot a few seconds later. Everything left is uploaded on shutdown.
* Each upload names the version it was based on. If another copy of the app
  (e.g. during a deploy) has saved since, the stale copy is dropped and
  downloaded again instead of overwriting newer progress.
* If a download fails the page fails too. Starting with an empty database would
  look like lost progress, and could then be saved over the real thing.
"""

import hashlib
import logging
import os
import sqlite3
import threading
import zlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("koa.cloud")

SAVE_EVERY_SECONDS = 3
RETRY_SECONDS = 15
SESSION_DAYS = 60

_SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id            TEXT PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD HH24:MI:SS')
);
CREATE TABLE IF NOT EXISTS progress (
    user_id    TEXT PRIMARY KEY REFERENCES accounts (id) ON DELETE CASCADE,
    version    BIGINT NOT NULL,
    data       BYTEA NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sessions (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES accounts (id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


class Unavailable(RuntimeError):
    """The database can't be reached right now."""


class UsernameTaken(ValueError):
    pass


def _url() -> str:
    # A pasted value easily picks up a stray space or line break.
    return os.environ.get("DATABASE_URL", "").strip()


def enabled() -> bool:
    return bool(_url())


_schema_ready_for: str | None = None

_REASONS = (
    ("password authentication failed", "wrong user name or password in DATABASE_URL"),
    ("invalid sslmode", "DATABASE_URL has a bad sslmode"),
    ("permission denied", "a certificate file can't be read"),
    ("resolve", "the host name in DATABASE_URL doesn't exist"),
    ("translate host", "the host name in DATABASE_URL doesn't exist"),
    ("does not exist", "the database or role in DATABASE_URL doesn't exist"),
    ("quota", "the database plan's limit is used up"),
    ("timeout", "timed out"),
    ("refused", "connection refused"),
)


def _reason(message: str) -> str:
    """Why connecting failed, without the host and user name the driver's message includes."""
    message = message.lower()
    return next((why for text, why in _REASONS if text in message), "unknown reason")


@contextmanager
def _connect():
    """One short-lived connection per operation: the database sleeps when idle, which kills held ones."""
    global _schema_ready_for
    import psycopg

    url = _url()
    try:
        # No prepared statements, so a pooled connection string works too.
        with psycopg.connect(url, connect_timeout=10, prepare_threshold=None) as conn:
            if _schema_ready_for != url:
                conn.execute(_SCHEMA)
                conn.commit()
                _schema_ready_for = url
            yield conn
    except psycopg.OperationalError as exc:
        reason = _reason(str(exc))
        log.error("Database unavailable: %s", reason)
        raise Unavailable(f"database unavailable ({reason})") from None


# --- accounts ---------------------------------------------------------------------

def add_account(user_id: str, username: str, password_hash: str) -> None:
    with _connect() as conn:
        added = conn.execute("INSERT INTO accounts (id, username, password_hash) VALUES (%s, %s, %s) "
                             "ON CONFLICT (username) DO NOTHING", (user_id, username, password_hash)).rowcount
    if not added:
        raise UsernameTaken(username)


def find_account(column: str, value: str) -> dict | None:
    if column not in {"id", "username"}:
        raise ValueError(column)
    with _connect() as conn:
        row = conn.execute(f"SELECT id, username, password_hash, created_at FROM accounts WHERE {column} = %s",
                           (value,)).fetchone()
    return dict(zip(("id", "username", "password_hash", "created_at"), row)) if row else None


def set_password_hash(user_id: str, password_hash: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE accounts SET password_hash = %s WHERE id = %s", (password_hash, user_id))


def remove_account(user_id: str) -> None:
    """Remove the account; its progress and log-ins go with it."""
    with _connect() as conn:
        conn.execute("DELETE FROM accounts WHERE id = %s", (user_id,))


# --- log-ins ----------------------------------------------------------------------

def _session_key(browser_id: str) -> str:
    return hashlib.sha256(browser_id.encode()).hexdigest()


def save_session(browser_id: str, user_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE created_at < now() - make_interval(days => %s)", (SESSION_DAYS,))
        conn.execute("INSERT INTO sessions (id, user_id) VALUES (%s, %s) ON CONFLICT (id) DO UPDATE "
                     "SET user_id = excluded.user_id, created_at = now()", (_session_key(browser_id), user_id))


def find_session(browser_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT a.id, a.username FROM sessions s JOIN accounts a ON a.id = s.user_id "
            "WHERE s.id = %s AND s.created_at > now() - make_interval(days => %s)",
            (_session_key(browser_id), SESSION_DAYS)).fetchone()
    return {"id": row[0], "username": row[1]} if row else None


def remove_session(browser_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = %s", (_session_key(browser_id),))


# --- progress: rows ---------------------------------------------------------------

def fetch_progress(user_id: str) -> tuple[int, bytes] | None:
    with _connect() as conn:
        row = conn.execute("SELECT version, data FROM progress WHERE user_id = %s", (user_id,)).fetchone()
    return (row[0], bytes(row[1])) if row else None


def store_progress(user_id: str, based_on: int, data: bytes) -> bool:
    """Save version ``based_on + 1``. False if someone else saved first or the account is gone."""
    with _connect() as conn:
        if based_on:
            cur = conn.execute("UPDATE progress SET version = version + 1, data = %s, updated_at = now() "
                               "WHERE user_id = %s AND version = %s", (data, user_id, based_on))
        else:
            cur = conn.execute("INSERT INTO progress (user_id, version, data) "
                               "SELECT id, 1, %s FROM accounts WHERE id = %s ON CONFLICT (user_id) DO NOTHING",
                               (data, user_id))
        return cur.rowcount == 1


# --- progress: working copies -----------------------------------------------------

@dataclass
class _Copy:
    path: Path
    version: int
    saved: tuple | None  # what the file looked like when last saved
    lock: threading.Lock = field(default_factory=threading.Lock)


_copies: dict[str, _Copy] = {}
_load_lock = threading.Lock()


def _signature(path: Path) -> tuple | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return st.st_ino, st.st_mtime_ns, st.st_size


def _snapshot(path: Path) -> bytes:
    live, mem = sqlite3.connect(path), sqlite3.connect(":memory:")
    try:
        live.backup(mem)
        return zlib.compress(mem.serialize())
    finally:
        mem.close()
        live.close()


def ensure_local(user_id: str, path: Path) -> None:
    """Make sure this person's saved progress is on disk (instant after the first call)."""
    if user_id in _copies:
        return
    with _load_lock:
        if user_id in _copies:
            return
        found = fetch_progress(user_id)
        if found is None:
            _copies[user_id] = _Copy(path, 0, None)
            return
        version, data = found
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".download")
        part.write_bytes(zlib.decompress(data))
        os.replace(part, path)
        _copies[user_id] = _Copy(path, version, _signature(path))


def save(user_id: str) -> bool:
    """Upload this person's progress if it changed. True if something was saved."""
    copy = _copies.get(user_id)
    if copy is None:
        return False
    with copy.lock:
        if _copies.get(user_id) is not copy:
            return False
        # Read before the snapshot, so a write during it is picked up next time.
        now = _signature(copy.path)
        if now is None or now == copy.saved:
            return False
        if not store_progress(user_id, copy.version, _snapshot(copy.path)):
            log.warning("Progress was saved elsewhere or the account is gone; reloading on next use.")
            _copies.pop(user_id, None)
            return False
        copy.version += 1
        copy.saved = now
        return True


def save_all() -> bool:
    """Save everything that changed. False if anything failed and should be retried."""
    ok = True
    for user_id in list(_copies):
        try:
            save(user_id)
        except Exception as exc:  # one person's problem must not stop the others being saved
            log.warning("Couldn't save progress, will retry: %s", exc)
            ok = False
    return ok


def forget(user_id: str) -> None:
    """Stop saving this person's progress, waiting for a save in progress to finish."""
    copy = _copies.get(user_id)
    if copy is not None:
        with copy.lock:
            _copies.pop(user_id, None)


_stop = threading.Event()
_thread: threading.Thread | None = None


def _run() -> None:
    wait = SAVE_EVERY_SECONDS
    while not _stop.wait(wait):
        wait = SAVE_EVERY_SECONDS if save_all() else RETRY_SECONDS


def start() -> None:
    global _thread
    if _thread is None or not _thread.is_alive():
        _stop.clear()
        _thread = threading.Thread(target=_run, name="progress-saver", daemon=True)
        _thread.start()


def stop() -> None:
    """Stop the saver, then save whatever is left."""
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=10)
    save_all()
