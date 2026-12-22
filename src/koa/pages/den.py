"""Koala's Den: your koala, the shop, your star collection and trophies."""

from nicegui import ui

from koa import db, gamification, shop, stars
from koa.pages import art, fx, koala3d
from koa.pages.common import clickable, page_header, refresh_hud, squircle
from koa.pages.mascot import koala_svg

_DEN_CSS = """
.den-hero { position: relative; overflow: hidden; border-radius: 28px; box-shadow: var(--shadow-2);
  background: #4A2E1C; min-height: 400px; display: flex; align-items: center; justify-content: flex-end; }
.den-stage { position: absolute; inset: 0; }
.den-stage:after { content: ""; position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(90deg, rgba(38,22,12,0) 38%, rgba(38,22,12,.74) 62%, rgba(38,22,12,.82) 100%); }
.den-stage:has(koala-3d.flat) + .den-hint { display: none; }
.den-info { position: relative; z-index: 2; width: 54%; padding: 28px 32px 28px 0; pointer-events: none; }
.den-hint { position: absolute; z-index: 2; left: 18px; bottom: 14px; padding: 5px 12px; border-radius: 999px;
  background: rgba(38,22,12,.62); color: #fff; font-size: 13px; font-weight: 700; pointer-events: none; }
.den-stat { background: rgba(255,255,255,.14); border-radius: 16px; padding: 8px 14px; color: #fff;
  display: flex; align-items: center; gap: 8px; font-weight: 800; }
@media (max-width: 760px) {
  .den-hero { min-height: 0; display: block; }
  .den-stage { position: relative; inset: auto; height: 290px; }
  .den-stage:after { display: none; }
  .den-info { width: 100%; padding: 18px 20px 20px; }
  .den-hint { bottom: auto; top: 12px; left: 12px; }
  .den-slots .q-btn { padding: 4px 10px; font-size: 13px; }
}
.den-grid { display: grid; width: 100%; gap: 16px; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); }
@media (max-width: 760px) { .den-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; } }
.den-slots { max-width: 100%; overflow-x: auto; }
.den-locked .den-pic { opacity: .5; }
.den-pic { width: 100%; max-width: 168px; aspect-ratio: 1; border-radius: 18px; border: 0; padding: 0; overflow: hidden;
  cursor: pointer; background: #E9DFCB; }
.den-pic img { width: 100%; height: 100%; display: block; }
.den-item { padding: 14px !important; }
.den-item.worn { outline: 3px solid var(--honey); outline-offset: -3px; }
.den-price { display: inline-flex; align-items: center; gap: 4px; }
.den-scene { width: 150px; height: 92px; border-radius: 14px; overflow: hidden; }
.den-scene svg { width: 100%; height: 100%; display: block; }
"""


def scene_svg(scene_id: str) -> str:
    """Little preview of each Chord Drop scene."""
    sky, hills, extra = {
        "scene_meadow": (("#E6EDF3", "#F3EBDD"), ("#A9C7B8", "#8FB3A2"), ""),
        "scene_beach": (("#F7C59F", "#F4A988"), ("#7FB2DA", "#5E8FB8"),
                        '<circle cx="48" cy="58" r="16" fill="#FCE38A"/>'),
        "scene_campfire": (("#2B3350", "#5C4A3A"), ("#262B40", "#1E2234"),
                           '<path d="M118 78 C112 70 118 62 120 56 C124 64 130 66 126 78 Z" fill="#F2994A"/>'
                           '<path d="M120 78 C117 73 120 69 121 66 C124 71 125 74 123 78 Z" fill="#F4CF7A"/>'),
        "scene_stars": (("#141B33", "#3A3F6E"), ("#1E2440", "#141933"),
                        '<circle cx="118" cy="22" r="10" fill="#F4F1DE"/>'
                        + "".join(f'<circle cx="{(i * 37) % 150}" cy="{(i * 23) % 50 + 4}" r="1" fill="#fff"/>'
                                  for i in range(18))),
    }[scene_id]
    return (f'<svg viewBox="0 0 150 92" preserveAspectRatio="xMidYMid slice"><defs>'
            f'<linearGradient id="g{scene_id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky[0]}"/>'
            f'<stop offset="1" stop-color="{sky[1]}"/></linearGradient></defs>'
            f'<rect width="150" height="92" fill="url(#g{scene_id})"/>{extra}'
            f'<path d="M0 66 C30 54 60 60 80 64 C104 70 128 56 150 60 V92 H0Z" fill="{hills[0]}"/>'
            f'<path d="M0 80 C40 72 90 84 150 76 V92 H0Z" fill="{hills[1]}"/></svg>')


def shop_ctx() -> dict:
    level = gamification.level_info(db.get_total_xp())["level"]
    return {
        "level": level,
        "badges": gamification.earned_badge_ids(gamification.build_snapshot()),
        "stars": sum(stars.current_board().values()),
        "leaves": db.get_leaves(),
        "owned": shop.owned(),
        "freezes": shop.freezes(),
    }


def build_den() -> None:
    page_header("/den")
    ui.add_css(_DEN_CSS)
    koala3d.load()

    @ui.refreshable
    def den() -> None:
        ctx = shop_ctx()
        outfit = shop.outfit()
        level = gamification.level_info(db.get_total_xp())
        board = stars.current_board()
        with ui.column().classes("w-full max-w-6xl mx-auto gap-6 px-6 pt-6 pb-12"):
            _hero(ctx, outfit, level, board)
            with ui.tabs().classes("w-full").props("align=left no-caps indicator-color=accent") as tabs:
                t_shop = ui.tab("shop", label="Wardrobe & shop", icon="checkroom")
                t_stars = ui.tab("stars", label="Stars", icon="star")
                t_trophies = ui.tab("trophies", label="Trophies", icon="emoji_events")
            with ui.tab_panels(tabs, value=state["tab"]).classes("w-full bg-transparent") as panels:
                panels.on_value_change(lambda e: state.update(tab=e.value))
                with ui.tab_panel(t_shop).classes("px-0"):
                    _shop(ctx, outfit)
                with ui.tab_panel(t_stars).classes("px-0"):
                    _stars(board)
                with ui.tab_panel(t_trophies).classes("px-0"):
                    _trophies()
            koala3d.credit()

    def _hero(ctx, outfit, level, board) -> None:
        with ui.element("div").classes("den-hero w-full koa-fade-up"):
            flat = f'<div style="position:absolute;left:4%;bottom:6%">{koala_svg(200, outfit)}</div>'
            ui.html(koala3d.markup("den", outfit, "Your koala in its den, wearing what you picked", at=.25, at_phone=.5,
                                   focus="0% 55%", flat=flat), sanitize=False).classes("den-stage")
            ui.label("Drag to turn, tap to play").classes("den-hint")
            with ui.element("div").classes("den-info"):
                with ui.column().classes("gap-2"):
                    ui.label("Koala's Den").classes("koa-eyebrow").style("color:#F4CF7A")
                    ui.label(f"{level['title']}").classes("text-4xl").style("color:#fff")
                    ui.label(f"Level {level['level']} · {level['next_level_xp'] - level['into_level']} XP to the next "
                             "level").style("color:#F1E4CF")
                    with ui.row().classes("gap-2 mt-2 flex-wrap"):
                        for name, text in [("leaf", f"{ctx['leaves']} leaves"),
                                           ("star", f"{sum(board.values())} / {stars.max_stars()} stars"),
                                           ("ice", f"{ctx['freezes']} freeze{'s' if ctx['freezes'] != 1 else ''}")]:
                            with ui.element("div").classes("den-stat"):
                                art.icon(name, 26)
                                ui.label(text)
                    ui.label("Earn leaves by practising, finishing daily quests, levelling up, and collecting "
                             "badges and stars.").classes("text-sm").style("color:#FBF3E4")

    def buy(item_id: str) -> None:
        ok, msg = shop.buy(item_id, shop_ctx())
        item = shop.CATALOG_BY_ID.get(item_id, {})
        if ok:
            fx.toast(_item_art(item), art.plain(msg), "Wear it with pride", "euc")
            fx.chime()
            den.refresh()
            refresh_hud()
        else:
            ui.notify(art.plain(msg), type="warning", position="top")
            ui.run_javascript("window.ukoala3d?.play('tryagain')")

    def wear(item_id: str) -> None:
        shop.equip(item_id)
        den.refresh()
        refresh_hud()

    def take_off(slot: str) -> None:
        shop.unequip(slot)
        den.refresh()
        refresh_hud()

    def _shop(ctx: dict, outfit: dict) -> None:
        def pick(slot: str) -> None:
            state["slot"] = slot
            den.refresh()

        ui.toggle({"hat": "Hats", "glasses": "Glasses", "uke": "Ukulele", "scene": "Scenes", "extra": "Extras"},
                  value=state["slot"], on_change=lambda e: pick(e.value)).props("unelevated").classes("den-slots")
        for slot, name in [(state["slot"], {"extra": "ice"}.get(state["slot"], state["slot"]))]:
            with ui.row().classes("items-center gap-3 mt-4 mb-2"):
                art.icon(name, 30)
                ui.label(shop.SLOT_NAMES[slot]).classes("koa-section text-2xl")
            if slot in ("hat", "glasses", "uke"):
                ui.label("Tap a picture to try it on.").classes("text-sm text-gray-500 mb-2")
            with ui.element("div").classes("den-grid"):
                for item in [i for i in shop.CATALOG if i["slot"] == slot]:
                    _item_card(item, ctx, outfit)

    def _item_card(item: dict, ctx: dict, outfit: dict) -> None:
        have = item["id"] in ctx["owned"] and not item.get("consumable")
        worn = outfit.get(item["slot"]) == item["id"]
        locked = not shop.is_unlocked(item, ctx)
        with ui.card().classes("den-item items-center gap-1 koa-lift" + (" worn" if worn else "")
                               + (" den-locked" if locked else "")):
            if item["slot"] == "scene":
                ui.html(scene_svg(item["id"]), sanitize=False).classes("den-scene")
            elif item["slot"] in ("hat", "glasses", "uke"):
                _try_on(item)
            else:
                squircle("ice", 92, 70)
            ui.label(item["name"]).classes("font-extrabold text-center")
            if item.get("desc"):
                ui.label(item["desc"]).classes("text-xs text-gray-500 text-center")
            if worn:
                with ui.row().classes("items-center gap-1"):
                    art.icon("check", 18)
                    ui.label("Wearing").classes("text-sm font-bold").style("color:var(--euc-d)")
                if item["slot"] in ("hat", "glasses"):
                    ui.button("Take off", on_click=lambda s=item["slot"]: take_off(s)).props("flat dense")
            elif have:
                ui.button("Wear", on_click=lambda i=item["id"]: wear(i)).props("outline dense").classes("px-4")
            else:
                ok, why = shop.can_buy(item, ctx)
                with ui.button(on_click=lambda i=item["id"]: buy(i)).props(
                        "unelevated dense" + ("" if ok else " disable")).props(f'data-item="{item["id"]}"').classes(
                        "px-3").mark(f"buy-{item['id']}"):
                    with ui.element("span").classes("den-price"):
                        ui.label(str(item["cost"]))
                        with ui.element("span").classes("rounded-full bg-white p-0.5 flex"):
                            art.icon("leaf", 14)
                if not ok:
                    with ui.row().classes("items-center gap-1 no-wrap"):
                        if locked:
                            art.icon("lock", 14)
                        ui.label(why).classes("text-xs text-gray-500 text-center")

    def _stars(board: dict) -> None:
        groups = [("Songs", "song:", "notes"), ("Strum patterns", "pattern:", "strum"), ("Chords", "chord:", "chords")]
        for title, prefix, a in groups:
            items = [(k, v) for k, v in board.items() if k.startswith(prefix)]
            got = sum(v for _, v in items)
            with ui.row().classes("w-full items-center justify-between mt-4 mb-2"):
                with ui.row().classes("items-center gap-3"):
                    art.icon(a, 30)
                    ui.label(title).classes("koa-section text-2xl")
                with ui.row().classes("items-center gap-1"):
                    art.icon("star", 20)
                    ui.label(f"{got} / {3 * len(items)}").classes("font-extrabold")
            with ui.element("div").classes("w-full grid gap-3").style(
                    "grid-template-columns: repeat(auto-fill, minmax(220px, 1fr))"):
                for item, n in sorted(items, key=lambda kv: -kv[1]):
                    hint, link = stars.next_step(item, n)
                    with clickable(ui.card().classes("p-4 gap-1 cursor-pointer koa-lift"),
                                   lambda link=link: ui.navigate.to(link)):
                        ui.label(stars.label(item)).classes("font-extrabold")
                        art.stars_row(n, 24)
                        ui.label(("Next: " if n < 3 else "") + art.plain(hint)).classes("text-xs text-gray-500")

    def _trophies() -> None:
        earned = gamification.earned_badge_ids(gamification.build_snapshot())
        ui.label(f"{len(earned)} of {len(gamification.BADGES)} badges. Each one is worth "
                 f"{gamification.BADGE_LEAVES} leaves.").classes("text-gray-500 mt-2")
        with ui.element("div").classes("den-grid mt-3"):
            for badge in gamification.BADGES:
                has = badge["id"] in earned
                with ui.card().classes("items-center gap-1 p-4 koa-lift"):
                    ui.html(art.medal_svg(badge["id"], has, 92), sanitize=False)
                    ui.label(badge["name"]).classes("font-extrabold text-center" + ("" if has else " text-gray-500"))
                    ui.label(badge["desc"]).classes("text-xs text-gray-500 text-center")

    state = {"tab": "shop", "slot": "hat"}
    den()


def _try_on(item: dict) -> None:
    """Picture of the item. Pressing it dresses the 3D koala for a look, without buying or wearing it."""
    js = f"() => window.ukoala3d?.preview('{item['slot']}', '{item['id']}')"
    with ui.element("button").props(f'type=button aria-label="Try on: {item["name"]}"').classes("den-pic").on(
            "click", js_handler=js):
        ui.html(f'<img src="{koala3d.thumb(item["id"])}" alt="" loading="lazy">', sanitize=False)


def _item_art(item: dict) -> str:
    return {"hat": "hat", "glasses": "glasses", "uke": "uke", "scene": "scene"}.get(item.get("slot"), "ice")
