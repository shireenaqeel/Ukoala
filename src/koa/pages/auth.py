"""Sign-up, log-in and account pages (only used when accounts are switched on)."""

import os

from nicegui import run, ui

from koa import accounts, session
from koa.pages import art, koala3d
from koa.pages.theme import apply_theme

_AUTH_CSS = """
.auth-wrap { width: 100%; min-height: calc(100vh - 32px); display: flex; flex-direction: column; gap: 14px; align-items: center; justify-content: center; padding: 24px; }
.auth-card { width: min(920px, 100%); display: grid; grid-template-columns: 1.05fr 1fr; overflow: hidden;
  border-radius: 28px; background: #FFFDF8; box-shadow: var(--shadow-2); }
.auth-art { position: relative; min-height: 460px; }
.auth-scene { position: absolute; inset: 0; }
.auth-scene img { width: 100%; height: 100%; display: block; object-fit: cover; object-position: 91% 50%; }
.auth-scene:after { content: ""; position: absolute; inset: 0 0 auto; height: 170px;
  background: linear-gradient(180deg, rgba(255,250,238,.96) 0%, rgba(255,250,238,.88) 52%, rgba(255,250,238,0) 100%); }
.auth-art-text { position: absolute; left: 28px; top: 26px; right: 28px; z-index: 2; }
.auth-form { padding: 40px 38px; display: flex; flex-direction: column; gap: 14px; justify-content: center; }
@media (max-width: 760px) {
  .auth-card { grid-template-columns: 1fr; }
  .auth-art { min-height: 200px; }
  .auth-scene img { object-position: 100% 50%; }
  .auth-scene:after { inset: 0; height: auto;
    background: linear-gradient(90deg, rgba(255,250,238,.95) 0%, rgba(255,250,238,.85) 38%, rgba(255,250,238,0) 62%); }
  .auth-art-text { right: 45%; left: 20px; top: 20px; }
  .auth-form { padding: 28px 22px; }
}
"""


def safe_next(target: str | None) -> str:
    """Only follow redirects to pages on this site."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return "/"


def _client_ip() -> str:
    request = ui.context.client.request
    if request is None:
        return ""
    # Only trust the header the current host sets itself; visitors can fake the others.
    header = "cf-connecting-ip" if os.environ.get("RENDER") else "fly-client-ip"
    return request.headers.get(header) or (request.client.host if request.client else "")


def _frame(title: str, subtitle: str):
    apply_theme()
    ui.add_css(_AUTH_CSS)
    wrap = ui.element("div").classes("auth-wrap")
    with wrap:
        card = ui.element("div").classes("auth-card koa-fade-up")
        with card:
            with ui.element("div").classes("auth-art"):
                ui.html(f'<img src="{koala3d.still("morning")}" alt="A koala under a gum tree, holding a ukulele">',
                        sanitize=False).classes("auth-scene")
                with ui.element("div").classes("auth-art-text"):
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        art.icon("koala", 40)
                        ui.label("Ukoala").classes("koa-page-title").style("font-size:30px")
                    ui.label("Learn the ukulele, one small lesson a day.").classes("text-base").style(
                        "color:var(--ink);opacity:.8")
            form = ui.element("div").classes("auth-form")
            with form:
                ui.label(title).classes("koa-page-title").style("font-size:30px")
                if subtitle:
                    ui.label(subtitle).classes("text-gray-500")
        koala3d.credit()
    return form


def build_login(next_path: str | None) -> None:
    target = safe_next(next_path)
    if session.current_user():
        ui.navigate.to(target)
        return
    with _frame("Welcome back", "Log in to pick up where you left off."):
        username = ui.input("Username").props("outlined autocomplete=username autofocus").classes("w-full").mark(
            "login-username")
        password = ui.input("Password", password=True, password_toggle_button=True).props(
            "outlined autocomplete=current-password").classes("w-full").mark("login-password")
        error = ui.label("").classes("text-sm").style("color:#A44A35")

        async def submit() -> None:
            try:
                account = await run.io_bound(accounts.authenticate, username.value, password.value)
            except accounts.AccountError as exc:
                error.text = str(exc)
                password.value = ""
                return
            session.sign_in(account)
            ui.navigate.to(target)

        password.on("keydown.enter", submit)
        ui.button("Log in", on_click=submit).props("unelevated size=lg").classes("w-full").mark("login-submit")
        with ui.row().classes("gap-1 items-center"):
            ui.label("New here?").classes("text-gray-500")
            ui.link("Create an account", f"/signup?next={target}").classes("font-bold")


def build_signup(next_path: str | None) -> None:
    target = safe_next(next_path)
    if session.current_user():
        ui.navigate.to(target)
        return
    with _frame("Create your account", "Free, no email needed. Your progress is saved to your account."):
        username = ui.input("Username").props("outlined autocomplete=username autofocus").classes("w-full").mark(
            "signup-username")
        ui.label("3 to 24 letters, numbers, dots, dashes or underscores.").classes("text-xs text-gray-500 -mt-3")
        password = ui.input("Password", password=True, password_toggle_button=True).props(
            "outlined autocomplete=new-password").classes("w-full").mark("signup-password")
        confirm = ui.input("Password again", password=True).props("outlined autocomplete=new-password").classes(
            "w-full").mark("signup-confirm")
        ui.label(f"At least {accounts.MIN_PASSWORD} characters. There's no email reset, so keep it somewhere "
                 "safe.").classes("text-xs text-gray-500 -mt-3")
        error = ui.label("").classes("text-sm").style("color:#A44A35")

        async def submit() -> None:
            if password.value != confirm.value:
                error.text = "The two passwords don't match."
                return
            try:
                account = await run.io_bound(accounts.create_account, username.value, password.value, _client_ip())
            except accounts.AccountError as exc:
                error.text = str(exc)
                return
            session.sign_in(account)
            ui.navigate.to(target)

        confirm.on("keydown.enter", submit)
        ui.button("Create account", on_click=submit).props("unelevated size=lg").classes("w-full").mark(
            "signup-submit")
        with ui.row().classes("gap-1 items-center"):
            ui.label("Already have one?").classes("text-gray-500")
            ui.link("Log in", f"/login?next={target}").classes("font-bold")


def log_out() -> None:
    session.sign_out()
    ui.navigate.to("/login")


def build_account() -> None:
    from koa.pages.common import page_header, page_title

    page_header("/account")
    user = session.current_user()
    account = accounts.get_account(user["id"]) if user else None
    if account is None:
        ui.navigate.to("/login")
        return
    with ui.column().classes("w-full max-w-2xl mx-auto gap-5 p-6"):
        page_title("koala", "Your account", f"Signed in as {account['username']} since {account['created_at'][:10]}.")

        with ui.card().classes("w-full gap-3"):
            ui.label("Change password").classes("koa-section")
            old = ui.input("Current password", password=True).props("outlined").classes("w-full")
            new = ui.input("New password", password=True).props("outlined autocomplete=new-password").classes("w-full")
            msg = ui.label("").classes("text-sm")

            def change() -> None:
                try:
                    accounts.change_password(account["id"], old.value, new.value)
                except accounts.AccountError as exc:
                    msg.text = str(exc)
                    msg.style(replace="color:#A44A35")
                    return
                old.value = new.value = ""
                msg.text = "Password changed."
                msg.style(replace="color:var(--euc-d)")

            ui.button("Change password", on_click=change).props("unelevated").classes("self-start")

        with ui.card().classes("w-full gap-3"):
            ui.label("Log out").classes("koa-section")
            ui.label("Your progress stays in your account.").classes("text-sm text-gray-500")
            ui.button("Log out", icon="logout", on_click=log_out).props("outline").classes("self-start").mark(
                "account-logout")

        with ui.card().classes("w-full gap-3").style("border:1px solid #F2C9BD"):
            ui.label("Delete account").classes("koa-section")
            ui.label("This permanently deletes your account and all of your progress. Download a backup from "
                     "the Progress page first if you might want it back.").classes("text-sm text-gray-500")
            confirm = ui.input("Password", password=True).props("outlined").classes("w-full").mark("delete-password")
            err = ui.label("").classes("text-sm").style("color:#A44A35")

            def delete() -> None:
                try:
                    accounts.delete_account(account["id"], confirm.value)
                except accounts.AccountError as exc:
                    err.text = str(exc)
                    return
                session.forget(account["id"])
                session.sign_out()
                ui.navigate.to("/signup")

            ui.button("Delete my account", on_click=delete).props("unelevated color=negative").classes(
                "self-start").mark("delete-submit")
