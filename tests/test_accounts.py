import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from nicegui.testing.user_simulation import user_simulation  # noqa: E402

from koa import accounts  # noqa: E402

MAIN = str(Path(__file__).parent / "ui_app.py")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KOA_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("KOA_DB_PATH", raising=False)
    accounts.reset_throttles()
    yield tmp_path
    accounts.reset_throttles()


# --- passwords and validation -------------------------------------------------------

def test_passwords_are_hashed_with_a_salt():
    a, b = accounts.hash_password("correct horse"), accounts.hash_password("correct horse")
    assert a != b and "correct horse" not in a
    assert a.startswith("scrypt$")
    assert accounts.check_password("correct horse", a)
    assert not accounts.check_password("wrong horse", a)
    assert not accounts.check_password("anything", "not-a-hash")


@pytest.mark.parametrize("name, password, message", [
    ("ab", "longenough", "3 to 24"),
    ("has space", "longenough", "3 to 24"),
    ("_starts", "longenough", "3 to 24"),
    ("x" * 25, "longenough", "3 to 24"),
    ("koala", "short", "at least 8"),
    ("koala", "x" * 201, "too long"),
    ("koalafan", "KoalaFan", "isn't your username"),
])
def test_validation(name, password, message):
    with pytest.raises(accounts.AccountError, match=message):
        accounts.validate(name, password)


def test_usernames_are_case_insensitive(data):
    accounts.create_account("Shireen", "ukulele-123")
    with pytest.raises(accounts.AccountError, match="taken"):
        accounts.create_account("shireen", "another-pass")
    assert accounts.authenticate("SHIREEN", "ukulele-123")["username"] == "shireen"


def test_wrong_password_and_unknown_user_give_the_same_message(data):
    accounts.create_account("koala", "ukulele-123")
    with pytest.raises(accounts.AccountError) as wrong:
        accounts.authenticate("koala", "nope-nope-nope")
    with pytest.raises(accounts.AccountError) as unknown:
        accounts.authenticate("nobody", "nope-nope-nope")
    assert str(wrong.value) == str(unknown.value)


def test_repeated_failures_lock_the_username_for_a_while(data):
    accounts.create_account("koala", "ukulele-123")
    for _ in range(accounts.MAX_FAILED_LOGINS):
        with pytest.raises(accounts.AccountError):
            accounts.authenticate("koala", "wrong-password", now=1000)
    with pytest.raises(accounts.AccountError, match="Too many tries"):
        accounts.authenticate("koala", "ukulele-123", now=1001)  # even the right password
    later = 1000 + accounts.LOCKOUT_SECONDS + 1
    assert accounts.authenticate("koala", "ukulele-123", now=later)["username"] == "koala"


def test_signups_are_rate_limited_per_address(data):
    for i in range(accounts.MAX_SIGNUPS_PER_HOUR):
        accounts.create_account(f"player{i}", "ukulele-123", "1.2.3.4", now=0)
    with pytest.raises(accounts.AccountError, match="Too many new accounts"):
        accounts.create_account("one-more", "ukulele-123", "1.2.3.4", now=10)
    accounts.create_account("elsewhere", "ukulele-123", "5.6.7.8", now=10)
    accounts.create_account("tomorrow", "ukulele-123", "1.2.3.4", now=3601)


def test_change_password(data):
    user = accounts.create_account("koala", "ukulele-123")
    with pytest.raises(accounts.AccountError):
        accounts.change_password(user["id"], "wrong-old-pw", "new-password-1")
    accounts.change_password(user["id"], "ukulele-123", "new-password-1")
    assert accounts.authenticate("koala", "new-password-1")


def test_delete_account_removes_progress_files(data):
    user = accounts.create_account("koala", "ukulele-123")
    path = accounts.user_db_path(user["id"])
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    path.with_name(path.name + ".before-restore-1").write_bytes(b"x")
    with pytest.raises(accounts.AccountError):
        accounts.delete_account(user["id"], "wrong-password")
    accounts.delete_account(user["id"], "ukulele-123")
    assert accounts.get_account(user["id"]) is None
    assert list(path.parent.iterdir()) == []


def test_user_db_path_only_accepts_real_ids(data):
    with pytest.raises(ValueError):
        accounts.user_db_path("../../etc/passwd")


def test_safe_next_only_allows_local_pages():
    from koa.pages.auth import safe_next

    assert safe_next("/journey?day=3") == "/journey?day=3"
    for bad in (None, "", "https://evil.example", "//evil.example", "/\\evil.example", "journey"):
        assert safe_next(bad) == "/"


# --- per-person progress ------------------------------------------------------------

def test_each_person_gets_their_own_database(data, monkeypatch):
    from koa import db, session

    importlib.reload(db)
    alice = accounts.create_account("alice", "ukulele-123")
    bob = accounts.create_account("bob-the-koala", "ukulele-123")
    who = {"user": alice}
    monkeypatch.setattr(session, "current_user", lambda: who["user"])
    session.install()
    try:
        db.mark_learned("C")
        db.add_leaves("test", 40)
        who["user"] = bob
        assert db.get_learned() == set()
        assert db.get_leaves() == 0
        db.mark_learned("G")
        who["user"] = alice
        assert db.get_learned() == {"C"}
        who["user"] = None
        with pytest.raises(RuntimeError, match="No one is signed in"):
            db.get_learned()
    finally:
        db.set_path_resolver(None)
    assert accounts.user_db_path(alice["id"]).exists() and accounts.user_db_path(bob["id"]).exists()


def test_each_person_gets_their_own_ear_model(data, monkeypatch):
    from koa import db
    from koa.ml import ear_profile

    paths = {"a": data / "a.db", "b": data / "b.db"}
    for p in paths.values():
        db.init_db(p)
    current = {"key": "a"}
    db.set_path_resolver(lambda: paths[current["key"]])
    try:
        model_a = ear_profile.recognizer()
        current["key"] = "b"
        model_b_new = ear_profile.apply()
        assert ear_profile.recognizer() is model_b_new
        current["key"] = "a"
        assert ear_profile.recognizer() is model_a
    finally:
        db.set_path_resolver(None)


# --- the real pages ---------------------------------------------------------------------

@pytest.fixture
def hosted(data, monkeypatch):
    monkeypatch.setenv("KOA_ACCOUNTS", "1")
    yield data
    from koa import db

    db.set_path_resolver(None)


def _seed_leaves(user_id: str, amount: int, monkeypatch) -> None:
    from koa import db

    path = accounts.user_db_path(user_id)
    db.init_db(path)
    monkeypatch.setenv("KOA_DB_PATH", str(path))
    db.add_leaves("seed", amount)
    db.set_state("back_paid", True)
    monkeypatch.delenv("KOA_DB_PATH")


@pytest.mark.anyio
async def test_sign_up_log_out_and_log_in(hosted):
    async with user_simulation(main_file=MAIN) as user:
        await user.open("/journey")
        await user.should_see("Welcome back")  # signed-out visitors land on log-in

        await user.open("/signup?next=/den")
        await user.should_see("Create your account")
        user.find(marker="signup-username").type("Koala-Fan")
        user.find(marker="signup-password").type("strum-strum-1")
        user.find(marker="signup-confirm").type("strum-strum-2")
        user.find(marker="signup-submit").click()
        await user.should_see("The two passwords don't match.")
        user.find(marker="signup-confirm").clear().type("strum-strum-1")
        user.find(marker="signup-submit").click()
        await user.should_see("Wardrobe & shop")  # went on to the page they asked for

        await user.open("/account")
        await user.should_see("Signed in as koala-fan")
        user.find(marker="account-logout").click()
        await user.should_see("Welcome back")

        user.find(marker="login-username").type("koala-fan")
        user.find(marker="login-password").type("wrong-password")
        user.find(marker="login-submit").click()
        await user.should_see("That username and password don't match.")
        user.find(marker="login-password").type("strum-strum-1")
        user.find(marker="login-submit").click()
        await user.should_see("Daily quests")


@pytest.mark.anyio
async def test_people_only_see_their_own_progress(hosted, monkeypatch):
    rich = accounts.create_account("rich-koala", "ukulele-123")
    accounts.create_account("new-koala", "ukulele-123")
    _seed_leaves(rich["id"], 4321, monkeypatch)
    async with user_simulation(main_file=MAIN) as user:
        await user.open("/login")
        user.find(marker="login-username").type("new-koala")
        user.find(marker="login-password").type("ukulele-123")
        user.find(marker="login-submit").click()
        await user.should_see("Daily quests")
        await user.should_not_see("4321")
        await user.open("/den")
        await user.should_see("0 leaves")

    async with user_simulation(main_file=MAIN) as user:
        await user.open("/login")
        user.find(marker="login-username").type("rich-koala")
        user.find(marker="login-password").type("ukulele-123")
        user.find(marker="login-submit").click()
        await user.should_see("Daily quests")
        await user.open("/den")
        await user.should_see("4321 leaves")


@pytest.mark.anyio
async def test_delete_account_from_the_account_page(hosted):
    async with user_simulation(main_file=MAIN) as user:
        await user.open("/signup")
        user.find(marker="signup-username").type("short-stay")
        user.find(marker="signup-password").type("ukulele-123")
        user.find(marker="signup-confirm").type("ukulele-123")
        user.find(marker="signup-submit").click()
        await user.should_see("Daily quests")
        await user.open("/account")
        user.find(marker="delete-password").type("ukulele-123")
        user.find(marker="delete-submit").click()
        await user.should_see("Create your account")
    with pytest.raises(accounts.AccountError):
        accounts.authenticate("short-stay", "ukulele-123")
    assert not any((hosted / "users").glob("*.db"))
