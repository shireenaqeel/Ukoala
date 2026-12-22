"""Who is signed in, and which progress database belongs to them (accounts mode only)."""

from pathlib import Path

from nicegui import app

from koa import accounts, cloud, db

_ready: set[str] = set()
_known: set[str] = set()  # accounts seen since start-up, to avoid a network check per request


def current_user() -> dict | None:
    try:
        return app.storage.user.get("account")
    except RuntimeError:  # outside a request or page
        return None


def sign_in(account: dict) -> None:
    app.storage.user["account"] = {"id": account["id"], "username": account["username"]}
    if cloud.enabled():
        cloud.save_session(app.storage.browser["id"], account["id"])


def sign_out() -> None:
    if cloud.enabled():
        cloud.remove_session(app.storage.browser["id"])
    app.storage.user.pop("account", None)


def check(user: dict | None, browser_id: str) -> dict | None:
    """Who this browser belongs to, or None. Also gets their progress ready.

    Called on every request, off the main thread because it may use the network.
    """
    if not cloud.enabled():
        return user if user and accounts.get_account(user["id"]) else None
    if user is None:  # the app restarted and its disk was wiped
        user = cloud.find_session(browser_id)
        if user is None:
            return None
        _known.add(user["id"])
    if user["id"] not in _known:
        if accounts.get_account(user["id"]) is None:
            return None
        _known.add(user["id"])
    cloud.ensure_local(user["id"], accounts.user_db_path(user["id"]))
    return user


def _resolve() -> Path:
    user = current_user()
    if not user:
        raise RuntimeError("No one is signed in.")
    path = accounts.user_db_path(user["id"])
    if cloud.enabled():
        cloud.ensure_local(user["id"], path)
    key = str(path)
    if key not in _ready:
        # First use of this person's progress since the app started: create or
        # upgrade the tables, then run the one-time leaves back-payment.
        _ready.add(key)
        db.init_db(path)
        from koa import shop

        shop.back_pay()
    return path


def forget(user_id: str) -> None:
    _known.discard(user_id)
    _ready.discard(str(accounts.user_db_path(user_id)))


def install() -> None:
    db.set_path_resolver(_resolve)
