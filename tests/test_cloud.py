"""Postgres storage. The saver is tested against a stand-in; the rest needs a real
(throwaway) database: set KOA_TEST_DATABASE_URL to run it."""

import os
import sqlite3
from pathlib import Path

import pytest
from nicegui.testing.user_simulation import user_simulation

from koa import accounts, cloud, db, session

MAIN = str(Path(__file__).parent / "ui_app.py")
TEST_URL = os.environ.get("KOA_TEST_DATABASE_URL")
needs_postgres = pytest.mark.skipif(not TEST_URL, reason="KOA_TEST_DATABASE_URL not set")

UID = "a" * 32


@pytest.fixture
def anyio_backend():
    return "asyncio"


def restart_app(folder: Path) -> None:
    """What a free host does: the process ends and the disk is wiped."""
    cloud._copies.clear()
    session._ready.clear()
    session._known.clear()
    for f in folder.rglob("*"):
        if f.is_file():
            f.unlink()


@pytest.fixture
def clean(tmp_path, monkeypatch):
    monkeypatch.setenv("KOA_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("KOA_DB_PATH", raising=False)
    accounts.reset_throttles()
    restart_app(tmp_path)
    yield tmp_path
    cloud._copies.clear()
    session._ready.clear()
    session._known.clear()
    db.set_path_resolver(None)
    accounts.reset_throttles()


# --- the saver, against a stand-in --------------------------------------------------

@pytest.fixture
def rows(clean, monkeypatch):
    stored: dict[str, tuple[int, bytes]] = {}

    def store(user_id, based_on, data):
        if stored.get(user_id, (0,))[0] != based_on:
            return False
        stored[user_id] = (based_on + 1, data)
        return True

    monkeypatch.setattr(cloud, "fetch_progress", stored.get)
    monkeypatch.setattr(cloud, "store_progress", store)
    return stored


def write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute("CREATE TABLE IF NOT EXISTS t (v TEXT)")
        conn.execute("INSERT INTO t VALUES (?)", (value,))
    conn.close()


def read(path: Path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return [r[0] for r in conn.execute("SELECT v FROM t ORDER BY rowid")]
    finally:
        conn.close()


def test_progress_survives_a_wiped_disk(rows, clean):
    path = accounts.user_db_path(UID)
    cloud.ensure_local(UID, path)
    write(path, "one")
    assert cloud.save(UID)
    assert not cloud.save(UID)  # nothing new, nothing sent
    write(path, "two")
    assert cloud.save(UID)
    restart_app(clean)
    cloud.ensure_local(UID, path)
    assert read(path) == ["one", "two"]
    assert not cloud.save(UID)  # a fresh download isn't a change


def test_a_stale_copy_never_overwrites_newer_progress(rows):
    path = accounts.user_db_path(UID)
    cloud.ensure_local(UID, path)
    write(path, "one")
    cloud.save(UID)
    newer = (7, rows[UID][1])
    rows[UID] = newer
    write(path, "stale")
    assert not cloud.save(UID)
    assert rows[UID] == newer
    cloud.ensure_local(UID, path)
    assert read(path) == ["one"]


def test_failed_download_does_not_start_an_empty_database(clean, monkeypatch):
    def down(_):
        raise cloud.Unavailable("down")

    monkeypatch.setenv("DATABASE_URL", "unused")
    monkeypatch.setattr(cloud, "fetch_progress", down)
    monkeypatch.setattr(session, "current_user", lambda: {"id": UID})
    session.install()
    with pytest.raises(cloud.Unavailable):
        db.get_learned()
    assert not accounts.user_db_path(UID).exists() and UID not in cloud._copies


def test_failed_upload_is_retried(rows, monkeypatch):
    path = accounts.user_db_path(UID)
    cloud.ensure_local(UID, path)
    write(path, "one")
    working = cloud.store_progress

    def down(*_):
        raise cloud.Unavailable("down")

    monkeypatch.setattr(cloud, "store_progress", down)
    assert cloud.save_all() is False
    assert not rows
    monkeypatch.setattr(cloud, "store_progress", working)
    assert cloud.save_all() is True
    assert rows[UID][0] == 1


def test_stop_saves_what_is_left(rows):
    path = accounts.user_db_path(UID)
    cloud.ensure_local(UID, path)
    cloud.start()
    write(path, "last second")
    cloud.stop()
    assert UID in rows


def test_unreachable_database_gives_a_friendly_login_error(clean, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:secret@127.0.0.1:1/x")
    with pytest.raises(accounts.AccountError, match="try again in a minute") as exc:
        accounts.authenticate("koala", "ukulele-123")
    assert "secret" not in repr(exc.value.__cause__)


def test_failure_reason_is_logged_without_secrets(clean, monkeypatch, caplog):
    monkeypatch.setenv("DATABASE_URL", " postgresql://someone:secret@127.0.0.1:1/x\n")
    with pytest.raises(cloud.Unavailable, match="connection refused"):
        cloud.find_account("username", "koala")
    assert "connection refused" in caplog.text
    assert "secret" not in caplog.text and "someone" not in caplog.text


# --- with a real Postgres -------------------------------------------------------------

@pytest.fixture
def postgres(clean, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", TEST_URL)
    monkeypatch.setenv("KOA_ACCOUNTS", "1")
    with cloud._connect() as conn:
        conn.execute("TRUNCATE accounts CASCADE")
    yield clean


@needs_postgres
def test_accounts_in_postgres(postgres):
    user = accounts.create_account("Koala", "ukulele-123")
    with pytest.raises(accounts.AccountError, match="taken"):
        accounts.create_account("koala", "ukulele-456")
    assert accounts.authenticate("koala", "ukulele-123")["id"] == user["id"]
    accounts.change_password(user["id"], "ukulele-123", "new-password-1")
    assert accounts.authenticate("koala", "new-password-1")
    assert len(accounts.get_account(user["id"])["created_at"]) == 19


@needs_postgres
def test_versions_and_deletion_in_postgres(postgres):
    user = accounts.create_account("koala", "ukulele-123")["id"]
    assert cloud.store_progress(user, 0, b"1")
    assert not cloud.store_progress(user, 0, b"other first save")
    assert cloud.store_progress(user, 1, b"2")
    assert not cloud.store_progress(user, 1, b"stale")
    assert cloud.fetch_progress(user) == (2, b"2")
    cloud.save_session("browser", user)
    assert cloud.find_session("browser") == {"id": user, "username": "koala"}
    assert cloud.find_session("someone else") is None
    accounts.delete_account(user, "ukulele-123")
    assert cloud.fetch_progress(user) is None and cloud.find_session("browser") is None
    assert not cloud.store_progress(user, 0, b"after deletion")


@needs_postgres
@pytest.mark.anyio
async def test_sign_up_log_out_and_delete_in_postgres(postgres):
    async with user_simulation(main_file=MAIN) as user:
        await user.open("/signup")
        user.find(marker="signup-username").type("koala-fan")
        user.find(marker="signup-password").type("strum-strum-1")
        user.find(marker="signup-confirm").type("strum-strum-1")
        user.find(marker="signup-submit").click()
        await user.should_see("Daily quests")
        await user.open("/account")
        user.find(marker="account-logout").click()
        await user.should_see("Welcome back")
        await user.open("/journey")
        await user.should_see("Welcome back")  # the saved log-in is gone too
        user.find(marker="login-username").type("koala-fan")
        user.find(marker="login-password").type("strum-strum-1")
        user.find(marker="login-submit").click()
        await user.should_see("Journey")
        await user.open("/account")
        user.find(marker="delete-password").type("strum-strum-1")
        user.find(marker="delete-submit").click()
        await user.should_see("Create your account")
    with cloud._connect() as conn:
        assert conn.execute("SELECT count(*) FROM accounts").fetchone()[0] == 0
