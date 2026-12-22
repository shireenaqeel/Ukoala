"""Home: a living scene with your koala, today's plan, your stats and quests."""

from datetime import datetime

from nicegui import ui

from koa import db, gamification, lessons, quests, stars
from koa.ml import adaptive
from koa.pages import art, fx
from koa.pages.common import PAGES, clickable, page_header, refresh_hud, squircle
from koa.pages.mascot import koala_svg

_HOME_CSS = """
.koa-hero { position: relative; overflow: hidden; border-radius: 28px; min-height: 300px;
  box-shadow: var(--shadow-2); }
.koa-hero-bg { position: absolute; inset: 0; }
.koa-hero-bg svg { width: 100%; height: 100%; display: block; }
.koa-koala-sit { animation: koa-sit 3.4s ease-in-out infinite; }
@keyframes koa-sit { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
.koa-hero-content { position: relative; z-index: 3; padding: 34px 40px; max-width: 560px; }
.koa-hero-title { font-size: 42px; line-height: 1.05; }
.koa-cloud { animation: koa-drift 40s linear infinite; }
@keyframes koa-drift { from { transform: translateX(-140px); } to { transform: translateX(1240px); } }
.koa-sway { transform-origin: 50% 100%; animation: koa-sway 6s ease-in-out infinite; }
@keyframes koa-sway { 0%,100% { transform: rotate(-1deg); } 50% { transform: rotate(1.2deg); } }
.koa-bubble { position: absolute; z-index: 3; right: calc(24% + 30px); top: 34px; background: #fff;
  border-radius: 18px; padding: 8px 14px; font-weight: 700; font-size: 14px; box-shadow: var(--shadow-1);
  animation: koa-fade-up .6s ease both .4s; max-width: 220px; }
.koa-bubble:after { content: ""; position: absolute; right: 22px; bottom: -8px; border: 8px solid transparent;
  border-top-color: #fff; border-bottom: 0; }
.koa-hero:not(.koa-on-dark) .text-gray-500 { color: var(--ink) !important; }
.koa-hero-phone { display: none; }
.koa-home-grid { display: grid; gap: 24px; grid-template-columns: minmax(300px, 1fr) minmax(0, 2fr); }
@media (max-width: 900px) { .koa-home-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 760px) {
  .koa-hero { min-height: 0; background: var(--card); }
  .koa-hero.koa-on-dark { background: #33414E; }
  .koa-hero-bg:not(.koa-hero-phone) { display: none; }
  .koa-hero-phone { display: block; position: relative; height: 186px; }
  .koa-bubble { right: auto; left: 12px; top: 16px; max-width: 128px; padding: 7px 11px; font-size: 13px;
    line-height: 1.3; }
  .koa-bubble:after { right: 14px; }
  .koa-hero-content { padding: 20px 22px 24px; }
  .koa-hero-title { font-size: 32px; }
}
.koa-ring-num { font-family: 'Fraunces', serif; font-size: 34px; line-height: 1; color: var(--ink); }
.koa-statbox { border-radius: 16px; background: #FAF6EE; padding: 10px 12px; }
.koa-quest { padding: 16px !important; }
.koa-quest-title { font-weight: 800; font-size: 16px; line-height: 1.2; }
.koa-quest-desc { font-size: 13px; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; overflow: hidden; min-height: 36px; }
"""

# Sky colours through the day: (top, bottom, sun colour, sun height 0..1)
_SKIES = {
    "morning": ("#CFE3EE", "#F6E9CF", "#F4CF7A", .55),
    "afternoon": ("#BCD7EA", "#F1EAD8", "#F4CF7A", .25),
    "evening": ("#9FB2D4", "#F4C9A4", "#F2A58C", .62),
    "night": ("#2E3A5E", "#5D5B86", "#F4F1DE", .2),
}


def _part_of_day(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def hero_scene(part: str) -> str:
    """Wide landscape behind the hero: sky, sun, clouds, hills, a gum tree and the koala on its branch."""
    top, bottom, sun, sun_y = _SKIES[part]
    night = part == "night"
    stars_svg = "".join(f'<circle cx="{(i * 137) % 1100}" cy="{(i * 53) % 150 + 10}" r="{1.4 if i % 4 else 2.2}" '
                        f'fill="#FFFFFF" opacity=".8"/>' for i in range(40)) if night else ""
    hill_a, hill_b, hill_c = (("#4B5D72", "#3E4E61", "#33414E") if night else ("#A9C7B8", "#8FB3A2", "#6E9488"))
    clouds = "" if night else (
        f'<g class="koa-cloud" opacity=".9"><g transform="translate(0 40) scale(1.6)">{art.ICONS["cloud"]}</g></g>'
        f'<g class="koa-cloud" style="animation-delay:-18s" opacity=".7"><g transform="translate(0 90) scale(1.1)">'
        f'{art.ICONS["cloud"]}</g></g>')
    return f"""
<svg viewBox="0 0 1100 300" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs>
  <rect width="1100" height="300" fill="url(#sky)"/>
  {stars_svg}
  <circle cx="760" cy="{40 + sun_y * 140:.0f}" r="{30 if night else 44}" fill="{sun}" opacity=".95"/>
  <circle cx="760" cy="{40 + sun_y * 140:.0f}" r="{46 if night else 70}" fill="{sun}" opacity=".18"/>
  {clouds}
  <path d="M0 215 C160 170 300 190 430 205 C560 220 650 160 800 170 C930 178 1020 200 1100 190 V300 H0Z" fill="{hill_a}"/>
  <path d="M0 245 C140 220 260 230 380 245 C520 262 640 225 780 232 C900 238 1000 250 1100 242 V300 H0Z" fill="{hill_b}"/>
  <g class="koa-sway">
    <path d="M905 300 C902 250 898 200 904 150 C908 120 915 100 920 80" fill="none" stroke="#D9CFC2" stroke-width="22" stroke-linecap="round"/>
    <path d="M903 196 C870 190 820 192 770 200" fill="none" stroke="#CFC4B5" stroke-width="13" stroke-linecap="round"/>
    <circle cx="880" cy="78" r="58" fill="{hill_c}"/><circle cx="950" cy="62" r="52" fill="{hill_b}"/>
    <circle cx="915" cy="30" r="48" fill="{hill_a}"/><circle cx="985" cy="110" r="40" fill="{hill_c}"/>
    <circle cx="840" cy="120" r="34" fill="{hill_b}"/>
    <g transform="translate(772 172) scale(.5) rotate(-20 24 24)">{art.ICONS["leaf"]}</g>
    <g class="koa-koala-sit">{koala_svg(138, at=(838, 204))}</g>
  </g>
  <path d="M0 272 C180 258 340 264 520 274 C700 284 880 262 1100 270 V300 H0Z" fill="{hill_c}"/>
</svg>"""


def _greeting(part: str, streak: int) -> tuple[str, str]:
    hello = {"morning": "Good morning", "afternoon": "Good afternoon", "evening": "Good evening",
             "night": "Late-night jam"}[part]
    if streak >= 7:
        line = f"{streak} days in a row. You're on fire!"
    elif streak >= 1:
        line = f"{streak}-day streak. Let's keep it going."
    else:
        line = "Grab your uke. Five minutes counts."
    return hello, line


def build_home() -> None:
    page_header("/")
    ui.add_css(_HOME_CSS)

    level = gamification.level_info(db.get_total_xp())
    streak = db.get_streak()["current"]
    part = _part_of_day(datetime.now().hour)

    with ui.column().classes("w-full max-w-6xl mx-auto gap-7 px-6 pt-6 pb-12"):
        _hero(part, streak)
        with ui.element("div").classes("koa-home-grid w-full"):
            with ui.column().classes("gap-6 min-w-0"):
                _player_card(level, streak)
                _coach_hint()
            with ui.column().classes("gap-0 min-w-0"):
                quest_board()
        _modes()


# --------------------------------------------------------------------------- #
# Hero
# --------------------------------------------------------------------------- #
def _hero(part: str, streak: int) -> None:
    plan = db.get_active_plan()
    hello, line = _greeting(part, streak)
    night = part == "night"
    ink = "#FFFFFF" if night else "var(--ink)"
    with ui.element("div").classes("koa-hero w-full koa-fade-up" + (" koa-on-dark" if night else "")):
        ui.html(hero_scene(part), sanitize=False).classes("koa-hero-bg")
        # Phones get the right-hand part, with the tree and koala, above the text.
        phone = hero_scene(part).replace('viewBox="0 0 1100 300"', 'viewBox="520 0 580 300"', 1)
        ui.html(phone.replace('id="sky"', 'id="sky-phone"').replace("url(#sky)", "url(#sky-phone)"),
                sanitize=False).classes("koa-hero-bg koa-hero-phone")
        ui.label(_koala_says(plan, streak)).classes("koa-bubble")
        with ui.column().classes("koa-hero-content gap-2"):
            ui.label(hello).classes("koa-eyebrow").style(f"color:{'#F4CF7A' if night else 'var(--slate)'}")
            ui.label(line).classes("koa-hero-title koa-display").style(f"color:{ink}")
            _todays_lesson(plan, night)


def _koala_says(plan: dict | None, streak: int) -> str:
    if plan is None:
        return "Pick a plan and I'll walk you through it!"
    if streak == 0:
        return "Fancy a quick song together?"
    return "I tuned up already. Ready when you are!"


def _todays_lesson(plan: dict | None, night: bool) -> None:
    sub = "color:#E6E9F2" if night else ""
    if plan is None:
        ui.label("Follow a 30- or 45-day journey, or learn one song in a set number of days.").classes(
            "text-gray-500").style(sub)
        with ui.row().classes("gap-2 mt-2"):
            ui.button("Choose a plan", on_click=lambda: ui.navigate.to("/plans")).props("unelevated size=lg")
            ui.button("Quick game", on_click=lambda: ui.navigate.to("/drop")).props("outline size=lg")
        return
    done = db.get_done_tasks(plan["id"])
    progress = lessons.plan_progress(plan["days"], done)
    if progress["finished"]:
        ui.label(f"{art.plain(plan['title'])} complete. What a journey!").classes("text-gray-500").style(sub)
        ui.button("Pick a new plan", on_click=lambda: ui.navigate.to("/plans")).props("unelevated size=lg")
        return
    i = progress["current"]
    day = plan["days"][i]
    ticked = sum(1 for t in range(len(day["tasks"])) if (i, t) in done)
    with ui.row().classes("items-center gap-3 mt-1 no-wrap"):
        squircle("map", 44, 30, "rgba(255,255,255,.75)")
        with ui.column().classes("gap-0"):
            ui.label(f"Day {i + 1} of {progress['total']}").classes("koa-eyebrow").style(
                "color:#F4CF7A" if night else "")
            ui.label(art.plain(day["title"])).classes("text-lg font-bold").style(
                "color:#fff" if night else "")
            ui.label(f"{ticked}/{len(day['tasks'])} tasks done").classes("text-sm text-gray-500").style(sub)
    with ui.row().classes("gap-2 mt-2"):
        ui.button("Continue lesson" if ticked else "Start today's lesson", icon="play_arrow",
                  on_click=lambda: ui.navigate.to("/journey")).props("unelevated size=lg")
        ui.button("Quick game", on_click=lambda: ui.navigate.to("/drop")).props(
            "outline size=lg" + (" color=white" if night else ""))


# --------------------------------------------------------------------------- #
# Player card
# --------------------------------------------------------------------------- #
def level_ring(level: dict, size: int = 116) -> str:
    r = 46
    circ = 2 * 3.14159 * r
    frac = level["into_level"] / level["next_level_xp"]
    return (f'<svg viewBox="0 0 110 110" width="{size}" height="{size}" aria-hidden="true">'
            f'<circle cx="55" cy="55" r="{r}" fill="none" stroke="#EEE6D6" stroke-width="10"/>'
            f'<circle cx="55" cy="55" r="{r}" fill="none" stroke="url(#ring)" stroke-width="10" stroke-linecap="round" '
            f'stroke-dasharray="{circ * frac:.1f} {circ:.1f}" transform="rotate(-90 55 55)"/>'
            f'<defs><linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8FB0CC"/>'
            f'<stop offset="1" stop-color="#4E6E8E"/></linearGradient></defs></svg>')


def _player_card(level: dict, streak: int) -> None:
    earned = gamification.earned_badge_ids(gamification.build_snapshot())
    star_total = sum(stars.current_board().values())
    with ui.card().classes("w-full gap-4 p-5 koa-fade-up"):
        with ui.row().classes("items-center gap-4 no-wrap"):
            with ui.element("div").classes("relative").style("width:116px;height:116px"):
                ui.html(level_ring(level), sanitize=False)
                with ui.column().classes("absolute inset-0 items-center justify-center gap-0"):
                    ui.label("LEVEL").classes("koa-eyebrow").style("font-size:10px")
                    ui.label(str(level["level"])).classes("koa-ring-num")
            with ui.column().classes("gap-1"):
                ui.label(level["title"]).classes("text-xl font-bold")
                ui.label(f"{level['next_level_xp'] - level['into_level']} XP to level {level['level'] + 1}").classes(
                    "text-sm text-gray-500")
                nxt = gamification.next_rank(level["level"])
                if nxt:
                    ui.label(f"Next rank: {nxt[1]}").classes("koa-chip")
        with ui.element("div").classes("grid grid-cols-2 gap-2"):
            for name, value, caption, link in [
                ("flame", streak, "day streak", "/den"),
                ("leaf", db.get_leaves(), "leaves", "/den"),
                ("star", star_total, f"of {stars.max_stars()} stars", "/den"),
                ("medal", len(earned), f"of {len(gamification.BADGES)} badges", "/den"),
            ]:
                with ui.link(target=link).classes("koa-statbox flex items-center gap-2 no-underline"):
                    art.icon(name, 34)
                    with ui.column().classes("gap-0"):
                        ui.label(str(value)).classes("text-xl font-extrabold leading-none").style("color:var(--ink)")
                        ui.label(caption).classes("text-xs text-gray-500")


def _coach_hint() -> None:
    recs = adaptive.recommend_chords(db.get_learned())
    if not recs:
        return
    top = recs[0]
    with clickable(ui.card().classes("w-full p-4 gap-1 koa-lift cursor-pointer"),
                   lambda: ui.navigate.to("/library")):
        with ui.row().classes("items-center gap-3 no-wrap"):
            squircle("compass", 48)
            with ui.column().classes("gap-0"):
                ui.label("Coach suggests").classes("koa-eyebrow")
                ui.label(f"Learn {top['chord']}" + (
                    f": unlocks {top['unlocks']} song{'s' if top['unlocks'] != 1 else ''}"
                    if top["unlocks"] > 0 else "")).classes("font-bold")


# --------------------------------------------------------------------------- #
# Quests
# --------------------------------------------------------------------------- #
@ui.refreshable
def quest_board() -> None:
    """Today's three quests with claim buttons, and the daily chest."""
    status = quests.status()
    with ui.card().classes("w-full gap-4 p-5 koa-fade-up"):
        with ui.row().classes("w-full items-center justify-between"):
            with ui.row().classes("items-center gap-3"):
                art.icon("scroll", 40)
                with ui.column().classes("gap-0"):
                    ui.label("Daily quests").classes("koa-section")
                    ui.label("New quests every day").classes("text-xs text-gray-500")
            ui.label(f"{status['claimed']}/{len(status['quests'])} claimed").classes("koa-chip")
        with ui.element("div").classes("w-full grid gap-3").style(
                "grid-template-columns: repeat(auto-fit, minmax(170px, 1fr))"):
            for q in status["quests"]:
                _quest_card(q)
        _chest_strip(status)


def _quest_card(q: dict) -> None:
    with ui.card().classes("koa-quest gap-2 koa-lift " + ("quest-done" if q["done"] else "")).props("flat bordered"):
        with ui.row().classes("w-full items-start justify-between no-wrap"):
            squircle(art.quest_art(q), 48)
            if q["claimed"]:
                art.icon("check", 26)
        ui.label(art.plain(q["title"])).classes("koa-quest-title")
        ui.label(q["desc"]).classes("koa-quest-desc")
        if not q["done"] and q["progress"] > 0:
            ui.linear_progress(value=q["progress"], show_value=False).props("rounded size=6px color=accent")
            ui.label(q["progress_text"]).classes("text-xs text-gray-400 -mt-1")
        if q["claimed"]:
            ui.label("Claimed").classes("text-sm font-bold").style("color:var(--euc-d)")
        elif q["done"]:
            with ui.button(on_click=lambda i=q["id"]: _claim(i)).props("unelevated color=positive").classes("w-full"):
                with ui.row().classes("items-center gap-1 no-wrap"):
                    ui.label(f"Claim +{quests.QUEST_LEAVES}")
                    with ui.element("div").classes("rounded-full bg-white p-0.5 flex"):
                        art.icon("leaf", 16)
        else:
            ui.button("Go", icon="arrow_forward", on_click=lambda link=q["link"]: ui.navigate.to(link)).props(
                "outline").classes("w-full")


def _chest_strip(status: dict) -> None:
    ready, opened = status["chest_ready"], status["chest_opened"]
    with ui.row().classes("w-full items-center gap-4 no-wrap rounded-2xl px-4 py-3").style(
            "background:#FAF3E4"):
        with ui.element("div").classes("chest-wiggle" if ready else ""):
            art.icon("chest_open" if opened else "chest", 56)
        with ui.column().classes("gap-0 grow"):
            if opened:
                ui.label("Chest opened. See you tomorrow for new quests!").classes("font-bold")
            elif ready:
                ui.label("Your treasure chest is ready!").classes("font-bold")
            else:
                ui.label("Claim all three to open a treasure chest.").classes("font-bold")
            ui.label(f"{quests.CHEST_LEAVES[0]}–{quests.CHEST_LEAVES[1]} leaves, sometimes a streak freeze").classes(
                "text-xs text-gray-500")
        if ready:
            ui.button("Open", on_click=_open_chest).props("unelevated color=accent size=lg")


def _claim(quest_id: str) -> None:
    fx.celebrate(quests.claim(quest_id))
    quest_board.refresh()
    refresh_hud()


def _open_chest() -> None:
    reward = quests.open_chest()
    if reward:
        fx.chest_dialog(reward)
    quest_board.refresh()


# --------------------------------------------------------------------------- #
# Modes
# --------------------------------------------------------------------------- #
_SECTIONS = [
    ("Play", ["Journey", "Chord Drop", "Strum Arcade", "Songs"]),
    ("Practise", ["Chord Library", "Switching", "Strumming", "Ear Trainer", "Notation", "Compose", "Coach"]),
    ("You", ["Koala's Den", "Progress"]),
]


def _modes() -> None:
    for title, names in _SECTIONS:
        ui.label(title).classes("koa-section -mb-3")
        with ui.element("div").classes("w-full grid gap-4").style(
                "grid-template-columns: repeat(auto-fill, minmax(230px, 1fr))"):
            for name in names:
                path, a, desc = PAGES[name]
                with clickable(ui.card().classes("koa-mode koa-lift gap-3"), lambda p=path: ui.navigate.to(p)):
                    with ui.row().classes("items-center gap-3 no-wrap"):
                        squircle(a, 56)
                        with ui.column().classes("gap-0"):
                            ui.label(name).classes("text-lg font-extrabold")
                            ui.label(desc).classes("text-sm text-gray-500")
