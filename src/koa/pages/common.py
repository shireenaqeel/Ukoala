from nicegui import app, ui

from koa import db, gamification, quests, shop, stars
from koa.pages import art
from koa.pages.theme import apply_theme

# (label, path, illustration, one-line description)
_PLAY = [
    ("Journey", "/journey", "map", "Your day-by-day lesson plan"),
    ("Chord Drop", "/drop", "drop", "Catch the falling chords"),
    ("Strum Arcade", "/arcade", "arcade", "Score, combo, win"),
    ("Songs", "/songs", "notes", "Play real songs end to end"),
]
_PRACTISE = [
    ("Chord Library", "/library", "chords", "Learn and hear every chord"),
    ("Switching", "/switching", "switch", "Change chords smoothly"),
    ("Strumming", "/strumming", "strum", "Find your rhythm"),
    ("Ear Trainer", "/listen", "ear", "The app listens to you play"),
    ("Notation", "/notation", "notation", "Read rhythm, notes and tab"),
    ("Compose", "/composer", "quill", "Write your own song"),
    ("Coach", "/coach", "compass", "What to practise next"),
]
_YOU = [
    ("Koala's Den", "/den", "koala", "Shop, stars and trophies"),
    ("Progress", "/dashboard", "chart", "Scores and history"),
]
# Every page, for tiles and tests: label → (path, art, description)
PAGES = {label: (path, a, desc) for label, path, a, desc in _PLAY + _PRACTISE + _YOU}

# Tints behind each illustration (light, matching its main colour).
TINT = {"map": "#F3E8D2", "drop": "#E3EEE8", "arcade": "#E3EAF2", "notes": "#ECE6F3", "chords": "#EEF1F3",
        "switch": "#E8F0EA", "strum": "#F9E6DE", "ear": "#F7E8E3", "notation": "#EEF1F3", "quill": "#ECE6F3",
        "compass": "#E3EAF2", "koala": "#ECEEEF", "chart": "#F6EEDC", "scroll": "#F6EEDC", "leaf": "#E3EEE8",
        "star": "#F8EED6", "flame": "#F9E6DE", "level": "#E3EAF2", "target": "#F9E6DE", "bolt": "#F8EED6",
        "mic": "#E3EAF2", "trophy": "#F8EED6", "chest": "#F3E8D2", "palette": "#F3E8D2", "ice": "#E6F3F8",
        "tuning": "#E3EAF2", "review": "#E3EAF2", "uke": "#F8EED6", "metronome": "#F3E8D2"}


def clamp_bpm(value, low: int, high: int, default: int) -> int:
    """Tempo from a URL parameter, falling back to ``default`` and kept in range."""
    try:
        bpm = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, bpm))


def squircle(name: str, size: int = 56, icon_size: int | None = None, tint: str | None = None):
    """An illustration sitting in a soft tinted rounded square."""
    box = ui.element("div").classes("koa-squircle").style(
        f"width:{size}px;height:{size}px;background:{tint or TINT.get(name, '#EEF1F3')}")
    with box:
        art.icon(name, icon_size or int(size * .68))
    return box


def tag(text: str, kind: str = "chord"):
    """A soft pill label (difficulty, chord name, status)."""
    return ui.label(text).classes(f"koa-tag koa-tag-{kind}")


def page_title(name: str, title: str, subtitle: str = "", eyebrow: str = "") -> None:
    """Shared page heading: illustration + display title + one-line subtitle."""
    with ui.row().classes("w-full items-center gap-4 no-wrap koa-fade-up"):
        squircle(name, 64)
        with ui.column().classes("gap-0"):
            if eyebrow:
                ui.label(eyebrow).classes("koa-eyebrow")
            ui.label(title).classes("koa-page-title")
            if subtitle:
                ui.label(subtitle).classes("text-gray-500")


def clickable(element, handler, label: str = ""):
    """Make a card act like a link for the keyboard and screen readers too."""
    element.props("tabindex=0 role=link")
    if label:
        element.props["aria-label"] = label
    element.on("click", handler).on("keydown.enter", handler)
    return element


def _menu_items(items: list, active_path: str) -> None:
    for text, path, a, desc in items:
        with ui.menu_item(on_click=lambda p=path: ui.navigate.to(p)):
            with ui.row().classes("items-center gap-3 no-wrap"):
                squircle(a, 40, 28)
                with ui.column().classes("gap-0"):
                    ui.label(text).classes("font-bold" + (" text-primary" if path == active_path else ""))
                    ui.label(desc).classes("koa-menu-desc")


def _menu(label: str, name: str, items: list, active_path: str) -> None:
    active = any(path == active_path for _, path, _, _ in items)
    with ui.element("div").classes("koa-navbtn" + (" active" if active else "")).props(
            "tabindex=0 role=button aria-haspopup=menu"):
        art.icon(name, 22)
        ui.label(label)
        ui.icon("expand_more", size="18px").classes("-ml-1 opacity-60")
        with ui.menu().classes("koa-menu").props("transition-show=jump-down transition-hide=jump-up"):
            _menu_items(items, active_path)


def _tab_bar(active_path: str) -> None:
    """Phones: every page within two taps, at the bottom where thumbs are."""
    with ui.element("nav").classes("koa-tabbar").props('aria-label="Main"'):
        for label, name, path in [("Home", "home", "/"), ("Journey", "map", "/journey")]:
            with ui.link(target=path).classes("koa-tab" + (" active" if path == active_path else "")):
                art.icon(name, 24)
                ui.label(label)
        for label, name, items in [("Play", "drop", _PLAY[1:]), ("Practise", "chords", _PRACTISE),
                                   ("You", "koala", _YOU)]:
            active = any(path == active_path for _, path, _, _ in items)
            with ui.element("div").classes("koa-tab" + (" active" if active else "")).props(
                    "tabindex=0 role=button aria-haspopup=menu"):
                art.icon(name, 24)
                ui.label(label)
                with ui.menu().classes("koa-menu").props(
                        'anchor="top middle" self="bottom middle" :offset="[0, 10]"'):
                    _menu_items(items, active_path)


def _link(label: str, path: str, name: str, active_path: str) -> None:
    with ui.link(target=path).classes("koa-navbtn" + (" active" if path == active_path else "")):
        art.icon(name, 22)
        ui.label(label)


def page_header(active_path: str) -> None:
    apply_theme()

    with ui.row().classes("koa-nav w-full items-center gap-3 px-5 py-2 flex-wrap justify-between"):
        with ui.row().classes("koa-navlinks items-center gap-1 no-wrap"):
            with ui.link(target="/").classes("koa-brand flex items-center gap-2 mr-3"):
                art.icon("koala", 34)
                ui.label("Ukoala")
            _link("Home", "/", "home", active_path)
            _link("Journey", "/journey", "map", active_path)
            _menu("Play", "drop", _PLAY[1:], active_path)
            _menu("Practise", "chords", _PRACTISE, active_path)
            _link("Den", "/den", "koala", active_path)
            _link("Progress", "/dashboard", "chart", active_path)

        @ui.refreshable
        def hud() -> None:
            with ui.row().classes("items-center gap-2"):
                for name, text, tip, link in hud_items():
                    with ui.link(target=link).classes(f"koa-stat koa-stat-{name}") as chip:
                        chip.props["aria-label"] = tip
                        art.icon(name, 24)
                        ui.label(text)
                        ui.tooltip(tip)

        with ui.row().classes("items-center gap-2 no-wrap"):
            hud()
            _account_menu()
        ui.context.client.koa_refresh_hud = hud.refresh
    _tab_bar(active_path)


def _account_menu() -> None:
    from koa import accounts, session

    user = session.current_user() if accounts.enabled() else None
    if not user:
        return
    with ui.button().props("flat round dense").classes("koa-account").props(
            'aria-label="Account"').mark("account-menu"):
        art.icon("koala", 30)
        with ui.menu().classes("koa-menu").props("anchor='bottom right' self='top right'"):
            ui.label(f"Signed in as {user['username']}").classes("px-4 pt-3 pb-1 text-xs text-gray-500")
            with ui.menu_item(on_click=lambda: ui.navigate.to("/account")):
                ui.label("Account settings").classes("font-bold")
            with ui.menu_item(on_click=_log_out):
                ui.label("Log out").classes("font-bold")


def _log_out() -> None:
    from koa.pages.auth import log_out

    log_out()


def refresh_hud() -> None:
    """Redraw this page's header chips (after XP, leaves or quests change)."""
    refresh = getattr(ui.context.client, "koa_refresh_hud", None)
    if refresh:
        refresh()


def hud_items() -> list[tuple[str, str, str, str]]:
    """(illustration, text, tooltip, link) for each stat pill in the header."""
    level = gamification.level_info(db.get_total_xp())
    streak = db.get_streak()["current"]
    freezes = shop.freezes()
    board = stars.current_board()
    try:
        q = quests.status()
        quest_text = f"{q['claimed']}/{len(q['quests'])}"
    except Exception:  # never let the quest board break a page header
        quest_text = "–"
    return [
        ("level", f"Lv {level['level']}", f"{level['title']} · {level['total_xp']} XP", "/den"),
        ("flame", str(streak) + (f" +{freezes}" if freezes else ""),
         f"{streak}-day streak" + (f" · {freezes} streak freeze(s) ready" if freezes else ""), "/den"),
        ("scroll", quest_text, "Today's quests claimed", "/"),
        ("leaf", str(db.get_leaves()), "Leaves: spend them in the Koala's Den", "/den"),
        ("star", str(sum(board.values())), f"Stars collected (of {stars.max_stars()})", "/den"),
    ]


def preference(name: str, default):
    """A small display choice remembered for this browser."""
    try:
        return app.storage.user.get(f"pref_{name}", default)
    except RuntimeError:  # no browser session, e.g. in a script
        return default


def set_preference(name: str, value) -> None:
    try:
        app.storage.user[f"pref_{name}"] = value
    except RuntimeError:
        pass
