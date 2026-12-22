import asyncio
import os
import threading
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from nicegui import app, ui
from starlette.middleware.base import BaseHTTPMiddleware

from koa import accounts, cloud, db, session, shop
from koa.pages import koala3d
from koa.pages.arcade import build_arcade
from koa.pages.coach import build_coach
from koa.pages.composer import build_composer
from koa.pages.drop import build_drop
from koa.pages.dashboard import build_dashboard
from koa.pages.den import build_den
from koa.pages.home import build_home
from koa.pages.journey import build_journey, build_plans
from koa.pages.library import build_library
from koa.pages.listen import build_listen
from koa.pages.notation import build_notation_home, build_notation_practice
from koa.pages.songs import build_song_list, build_song_player
from koa.pages.strumming import build_strumming
from koa.pages.switching import build_switching


WARM_UP_DELAY_SECONDS = 10  # lets the first page load before training starts

# The 3D files carry a content hash in their address, so browsers may keep them for a month.
app.add_static_files(koala3d.URL, koala3d.FOLDER, max_cache_age=30 * 24 * 3600)
app.add_static_files("/static", Path(__file__).resolve().parent / "static")

# --- accounts (hosted mode) -------------------------------------------------------
_PUBLIC_PATHS = {"/login", "/signup", "/favicon.ico"}
_PUBLIC_PREFIXES = ("/_nicegui", "/static/")


_UNREACHABLE_PAGE = """<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="10">
<title>Ukoala</title><body style="font-family:sans-serif;text-align:center;padding:20vh 24px">
<h1>One moment</h1><p>We can't reach your saved progress right now. This page will try again by itself.</p>"""


class AuthMiddleware(BaseHTTPMiddleware):
    """Send anyone who isn't signed in to the log-in page (accounts mode only)."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in _PUBLIC_PATHS or path.startswith(_PUBLIC_PREFIXES):
            return await call_next(request)
        stored = app.storage.user.get("account")
        try:
            user = await asyncio.to_thread(session.check, stored, request.session["id"])
        except cloud.Unavailable:
            return HTMLResponse(_UNREACHABLE_PAGE, status_code=503, headers={"Retry-After": "10"})
        if user and not stored:
            app.storage.user["account"] = user
        elif stored and not user:  # deleted from another device
            app.storage.user.pop("account", None)
        if not user:
            target = path + (f"?{request.url.query}" if request.url.query else "")
            from urllib.parse import quote

            return RedirectResponse(f"/login?next={quote(target, safe='/')}")
        return await call_next(request)


if accounts.enabled():
    from koa.pages.auth import build_account, build_login, build_signup

    session.install()
    if cloud.enabled():
        app.on_startup(cloud.start)
        app.on_shutdown(cloud.stop)
    app.add_middleware(AuthMiddleware)

    @ui.page("/login")
    def login(next: str | None = None) -> None:  # noqa: A002 - query parameter name
        build_login(next)

    @ui.page("/signup")
    def signup(next: str | None = None) -> None:  # noqa: A002
        build_signup(next)

    @ui.page("/account")
    def account() -> None:
        build_account()


@ui.page("/")
def index() -> None:
    build_home()


@ui.page("/journey")
def journey() -> None:
    build_journey()


@ui.page("/plans")
def plans() -> None:
    build_plans()


@ui.page("/library")
def library() -> None:
    build_library()


@ui.page("/switching")
def switching(
    a: str | None = None, b: str | None = None, loop: str | None = None, bpm: str | None = None
) -> None:
    build_switching(a, b, loop, bpm)


@ui.page("/coach")
def coach() -> None:
    build_coach()


@ui.page("/strumming")
def strumming(pattern: str | None = None, chord: str | None = None, bpm: str | None = None) -> None:
    build_strumming(pattern, chord, bpm)


@ui.page("/arcade")
def arcade(pattern: str | None = None, bpm: str | None = None) -> None:
    build_arcade(pattern, bpm)


@ui.page("/drop")
def chord_drop(
    song: str | None = None,
    loop: str | None = None,
    difficulty: str | None = None,
    bpm: str | None = None,
    mode: str | None = None,
) -> None:
    build_drop(song, loop, difficulty, bpm, mode)


@ui.page("/den")
def koala_den() -> None:
    build_den()


@ui.page("/songs")
def songs() -> None:
    build_song_list()


@ui.page("/song/{song_id}")
def song_player(song_id: str, bpm: str | None = None) -> None:
    build_song_player(song_id, bpm)


@ui.page("/composer")
def composer() -> None:
    build_composer()


@ui.page("/notation")
def notation() -> None:
    build_notation_home()


@ui.page("/notation/{track}")
def notation_practice(track: str) -> None:
    build_notation_practice(track)


@ui.page("/listen")
def listen() -> None:
    build_listen()


@ui.page("/dashboard")
def dashboard() -> None:
    build_dashboard()


def main() -> None:
    if accounts.enabled():
        _serve_hosted()
        return
    db.init_db()
    shop.back_pay()
    # Train the chord recogniser up front (including the learner's calibration
    # recordings, if any) so the first mic check isn't slow.
    from koa.ml import ear_profile

    ear_profile.apply()
    ui.run(title="Ukoala — Ukulele Learning", reload=False)



def _serve_hosted() -> None:
    """Accounts on: progress is per person, so nothing user-specific is loaded at start-up."""
    secret = os.environ.get("KOA_STORAGE_SECRET")
    if not secret:
        raise SystemExit("Set KOA_STORAGE_SECRET (a long random string) to run with accounts.")
    if os.environ.get("RENDER") and not cloud.enabled():
        raise SystemExit("Set DATABASE_URL: this host wipes its disk, so progress would be lost.")
    from koa.ml import recognition

    # Open for visitors first, then get the shared chord model ready in the
    # background. A mic check that comes sooner waits for it.
    def warm_up() -> None:
        timer = threading.Timer(WARM_UP_DELAY_SECONDS, recognition.get_baseline)
        timer.daemon = True
        timer.start()

    app.on_startup(warm_up)
    https_only = os.environ.get("KOA_HTTPS_ONLY", "1") == "1"
    ui.run(
        title="Ukoala — Ukulele Learning",
        reload=False,
        show=False,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
        storage_secret=secret,
        session_middleware_kwargs={"https_only": https_only, "same_site": "lax", "max_age": 60 * 60 * 24 * 60},
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
