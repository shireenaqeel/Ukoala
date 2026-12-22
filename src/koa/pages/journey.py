"""Journey: lesson plans shown as a 2D world map.

Each plan day is a level node on a winding path through themed worlds. The
koala stands on today's level; finishing every task on a day clears the level
and unlocks the next. Plans are chosen on /plans.
"""

import math
from datetime import date
from html import escape

from nicegui import ui

from koa import db, gamification, lessons
from koa.data import curriculum
from koa.data.songs import SONGS, SONGS_BY_ID
from koa.ml import personal
from koa.pages import art, fx
from koa.pages.common import clickable, page_header, page_title, squircle
from koa.pages.insights import coach_pick_card, insights_panel
from koa.pages.mascot import koala_svg
from koa.pages.mic import record_chord

MIC_PASS_CONFIDENCE = 0.45
MAP_WIDTH = 420
NODE_GAP = 104
BANNER_HEIGHT = 96
AMPLITUDE = 118
_SONG_PROPS = ["notes", "star", "sparkle", "moon"]

_CSS = """
.jr-map { position: relative; width: %(w)spx; margin: 0 auto; border-radius: 26px; overflow: hidden;
  box-shadow: 0 10px 30px rgba(60,70,80,.14); }
.jr-band { position: absolute; left: 0; width: 100%%; }
.jr-banner { position: absolute; left: 50%%; transform: translateX(-50%%); white-space: nowrap;
  background: #FDFBF6; border-radius: 16px; padding: 8px 18px; text-align: center;
  box-shadow: 0 6px 16px rgba(60,70,80,.15); border: 2px solid rgba(78,110,142,.15); }
.jr-deco { position: absolute; opacity: .9; pointer-events: none; transform-origin: 50%% 100%%;
  animation: jr-sway 5s ease-in-out infinite; filter: drop-shadow(0 3px 3px rgba(60,70,80,.12)); }
@keyframes jr-sway { 0%%,100%% { transform: rotate(-4deg); } 50%% { transform: rotate(4deg); } }
.jr-node { position: absolute; width: 66px; height: 66px; margin: -33px 0 0 -33px;
  border-radius: 50%%; display: flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 20px; cursor: pointer; user-select: none;
  transition: transform .15s ease; box-shadow: 0 6px 0 rgba(0,0,0,.18), 0 10px 18px rgba(0,0,0,.12); }
.jr-node:hover { transform: translateY(-3px) scale(1.05); }
.jr-done { background: radial-gradient(circle at 35%% 30%%, #F2D27A, #CDA349); color: #fff; }
.jr-current { background: radial-gradient(circle at 35%% 30%%, #7FA0C2, #4E6E8E); color: #fff;
  width: 80px; height: 80px; margin: -40px 0 0 -40px; font-size: 24px; animation: jr-pulse 1.8s infinite; }
@keyframes jr-pulse { 0%% { box-shadow: 0 0 0 0 rgba(78,110,142,.55), 0 6px 0 rgba(0,0,0,.18); }
  70%% { box-shadow: 0 0 0 18px rgba(78,110,142,0), 0 6px 0 rgba(0,0,0,.18); }
  100%% { box-shadow: 0 0 0 0 rgba(78,110,142,0), 0 6px 0 rgba(0,0,0,.18); } }
.jr-locked { background: #D9D3C7; color: #9b927f; }
.jr-boss { border-radius: 22px; }
.jr-practice { width: 54px; height: 54px; margin: -27px 0 0 -27px; font-size: 16px; }
.jr-badge { position: absolute; top: -10px; right: -10px; }
.jr-banner-row { display: flex; align-items: center; gap: 10px; text-align: left; }
.jr-layout { display: grid; grid-template-columns: 440px minmax(0, 1fr); gap: 28px; align-items: start; }
.jr-side { position: sticky; top: 84px; display: flex; flex-direction: column; gap: 14px; }
@media (max-width: 980px) { .jr-layout { grid-template-columns: 1fr; } .jr-side { position: static; order: -1; } }
.jr-task { border-radius: 16px; padding: 10px 10px 10px 6px; transition: background .15s ease; }
.jr-task:hover { background: rgba(78,110,142,.05); }
.jr-koala { position: absolute; pointer-events: none; z-index: 5; }
.jr-koala svg { animation: koala-bob 1.6s ease-in-out infinite; }
.jr-tip { background: #EEF1F3; border-radius: 16px; padding: 10px 14px; }
.jr-task-done .jr-task-label { text-decoration: line-through; opacity: .55; }
.jr-plan-card { cursor: pointer; }
.jr-start { display: flex; align-items: center; gap: 24px; width: 100%%; }
.jr-worlds { display: grid; width: 100%%; gap: 14px; grid-template-columns: repeat(4, minmax(0, 1fr)); }
.jr-world { position: relative; border-radius: 20px; padding: 18px 16px; min-height: 150px; display: flex;
  flex-direction: column; gap: 4px; box-shadow: var(--shadow-1); color: var(--ink); }
.jr-world-n { position: absolute; top: 12px; right: 14px; font-weight: 800; font-size: 13px; }
@media (max-width: 760px) { .jr-worlds { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .jr-start { flex-direction: column; text-align: center; gap: 8px; } .jr-start svg { height: 120px; width: auto; } }
.jr-tuned { font-size: 11px; color: #4E6E8E; background: rgba(78,110,142,.10);
  border-radius: 8px; padding: 2px 8px 2px 4px; margin-top: 4px; display: inline-flex; align-items: center; gap: 4px; }
""" % {"w": MAP_WIDTH}


# --------------------------------------------------------------------------- #
# Map geometry (pure)
# --------------------------------------------------------------------------- #
def map_layout(days: list[dict]) -> dict:
    """Node positions, world bands and total height for the journey map.

    Nodes zig-zag along a sine wave; a banner opens each new world.
    """
    nodes = []
    bands = []
    y = 40
    current_world = None
    for i, day in enumerate(days):
        if day["world"] != current_world:
            if bands:
                bands[-1]["bottom"] = y - NODE_GAP / 2 + 20
            current_world = day["world"]
            bands.append({"world": current_world, "top": y - 40 if bands else 0, "banner_y": y})
            y += BANNER_HEIGHT
        x = MAP_WIDTH / 2 + AMPLITUDE * math.sin(i * 0.85)
        nodes.append({"x": round(x), "y": round(y)})
        y += NODE_GAP
    height = y + 20
    if bands:
        bands[-1]["bottom"] = height
    return {"nodes": nodes, "bands": bands, "height": height}


def _path_svg(nodes: list[dict], height: int, done_upto: int) -> str:
    def seg(a, b):
        mid = (a["y"] + b["y"]) / 2
        return f'C {a["x"]} {mid}, {b["x"]} {mid}, {b["x"]} {b["y"]} '

    if not nodes:
        return ""
    full = f'M {nodes[0]["x"]} {nodes[0]["y"]} ' + "".join(
        seg(a, b) for a, b in zip(nodes, nodes[1:])
    )
    done = ""
    if done_upto > 0:
        upto = nodes[: done_upto + 1]
        done = f'M {upto[0]["x"]} {upto[0]["y"]} ' + "".join(seg(a, b) for a, b in zip(upto, upto[1:]))
    return (
        f'<svg width="{MAP_WIDTH}" height="{height}" style="position:absolute;left:0;top:0">'
        f'<path d="{full}" fill="none" stroke="#FDFBF6" stroke-width="22" stroke-linecap="round" opacity=".8"/>'
        f'<path d="{full}" fill="none" stroke="#C9BFAE" stroke-width="6" stroke-dasharray="2 16" '
        f'stroke-linecap="round"/>'
        + (f'<path d="{done}" fill="none" stroke="#CDA349" stroke-width="8" stroke-linecap="round"/>'
           if done else "")
        + "</svg>"
    )


# --------------------------------------------------------------------------- #
# Shared pieces
# --------------------------------------------------------------------------- #
def _day_date(plan: dict, i: int) -> str:
    return lessons.scheduled_date(plan["start_date"], i).strftime("%a %d %b")


def _is_boss(days: list[dict], i: int) -> bool:
    return i == len(days) - 1 or days[i + 1]["world"] != days[i]["world"]


def _complete_day(plan: dict, day_index: int) -> None:
    """Award XP once, when the last task of a day gets ticked."""
    days = plan["days"]
    result = gamification.award("lesson_day", gamification.XP["lesson_day"]
                                + gamification.XP["lesson_task"] * len(days[day_index]["tasks"]))
    fx.celebrate(result)
    fx.confetti()
    progress = lessons.plan_progress(days, db.get_done_tasks(plan["id"]))
    if progress["finished"]:
        fx.celebrate(gamification.award("plan_finished"))
        fx.toast("cap", "Journey complete!", f"You finished {art.plain(plan['title'])}", "slate", 6000)
    else:
        fx.toast("star", f"Level {day_index + 1} cleared!", "On to the next one", "honey", 3500)


def day_panel(plan: dict, day_index: int, editable: bool, on_change, models: dict | None = None) -> None:
    """A day's tip and tasks. Ticks persist immediately; a finished day is sealed.

    With ``models``, the open day's tasks are shown tuned to the learner (tempo
    and targets); the stored plan itself never changes.
    """
    days = plan["days"]
    day = days[day_index]
    if models is not None and editable:
        day = personal.personalize_day(day, models)
    done = db.get_done_tasks(plan["id"])
    sealed = lessons.is_day_done(days, done, day_index)
    minutes = sum(t["minutes"] for t in day["tasks"])
    mic_logged: set[int] = set()

    with ui.row().classes("w-full items-center justify-between gap-2"):
        with ui.column().classes("gap-0"):
            ui.label(f"Day {day_index + 1} · {_day_date(plan, day_index)}").classes(
                "text-xs text-gray-400 uppercase tracking-wide"
            )
            ui.label(art.plain(day["title"])).classes("text-xl font-bold")
        with ui.element("div").classes("koa-chip"):
            art.icon("clock", 16)
            ui.label(f"~{minutes} min")

    with ui.row().classes("jr-tip w-full items-start gap-2 no-wrap"):
        ui.html(koala_svg(38), sanitize=False)
        ui.label(art.plain(day["tip"])).classes("text-sm")

    for t_index, task in enumerate(day["tasks"]):
        is_done = (day_index, t_index) in done
        row = ui.row().classes(
            "jr-task w-full items-center gap-2 no-wrap" + (" jr-task-done" if is_done else "")
        )
        with row:
            box = ui.checkbox(value=is_done)
            if not editable or sealed:
                box.props("disable")
            squircle(art.KIND_ART.get(task["kind"], "star"), 40)
            with ui.column().classes("gap-0 flex-1"):
                ui.label(art.plain(task["label"])).classes("jr-task-label font-bold")
                ui.label(art.plain(task["detail"])).classes("text-xs text-gray-500")
                if task.get("tuned") and editable and not sealed:
                    with ui.element("div").classes("jr-tuned"):
                        art.icon("brain", 16)
                        ui.label(task["tuned"])
            if task["kind"] == "learn" and editable and not sealed and not is_done:
                ui.button(icon="mic", on_click=lambda i=t_index, t=task, b=box: mic_check(i, t, b)).props(
                    "dense round flat color=primary size=sm"
                ).tooltip(f"Play {task['chord']} and let the app check it")
            if task["link"] and editable:
                ui.button("Go", icon="play_arrow",
                          on_click=lambda link=task["link"]: ui.navigate.to(link)).props(
                    "dense unelevated color=primary size=sm"
                )

        def toggled(e, t=t_index, r=row, task=task) -> None:
            db.set_task_done(plan["id"], day_index, t, bool(e.value))
            if e.value:
                # A self-reported tick on a chord task is a (weak) memory signal;
                # a mic check already logged a measured one.
                if task["kind"] in ("learn", "review") and t not in mic_logged:
                    for chord in task.get("chords") or [task.get("chord")]:
                        db.log_event(personal.chord_item(chord), 1.0, "journey")
                r.classes(add="jr-task-done")
            else:
                r.classes(remove="jr-task-done")
            now_done = db.get_done_tasks(plan["id"])
            if lessons.is_day_done(days, now_done, day_index):
                _complete_day(plan, day_index)
            on_change()

        box.on_value_change(toggled)

    async def mic_check(t_index: int, task: dict, box) -> None:
        chord = task["chord"]
        ui.notify(f"Listening… strum {chord} now", position="top", timeout=1800)
        result = await record_chord()
        if "error" in result:
            ui.notify(result["error"], type="warning")
            return
        heard, conf = result["chord"], result["confidence"]
        db.add_ear_sample(chord, result["chroma"], heard, conf, "check")
        ok = heard == chord and conf >= MIC_PASS_CONFIDENCE
        db.log_event(personal.chord_item(chord), 1.0 if ok else 0.0, "journey-mic")
        if ok:
            mic_logged.add(t_index)
            fx.toast("check", f"Heard a clean {chord}", f"{conf:.0%} sure. Ticked!", "euc")
            box.value = True
        else:
            ui.notify(f"Sounded like {heard} ({conf:.0%}). Check each string rings, then try again.",
                      type="warning", timeout=4000)

    if sealed:
        with ui.row().classes("items-center gap-2"):
            art.icon("check", 26)
            ui.label("Level cleared").classes("font-bold").style("color:var(--euc-d)")
    elif not editable:
        with ui.row().classes("items-center gap-2"):
            art.icon("lock", 24)
            ui.label("Finish the earlier days to unlock this one.").classes("text-sm text-gray-500")


# --------------------------------------------------------------------------- #
# /journey
# --------------------------------------------------------------------------- #
def build_journey() -> None:
    page_header("/journey")
    ui.add_css(_CSS)

    plan = db.get_active_plan()
    if plan is None:
        _empty_state()
        return

    today = date.today().isoformat()
    models = {"value": personal.load_models()}
    _sync_auto_ticks(plan, models["value"])

    @ui.refreshable
    def header() -> None:
        progress = lessons.plan_progress(plan["days"], db.get_done_tasks(plan["id"]))
        with ui.card().classes("w-full gap-3 p-5"):
            with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
                page_title("map", art.plain(plan["title"]),
                           f"Started {lessons.scheduled_date(plan['start_date'], 0).strftime('%d %b %Y')}"
                           f" · {progress['completed']}/{progress['total']} levels cleared", "Your journey")
                ui.button("Plans", icon="swap_horiz", on_click=lambda: ui.navigate.to("/plans")).props(
                    "outline"
                )
            ui.linear_progress(value=progress["fraction"], show_value=False).props(
                "rounded size=12px color=accent"
            )
            offset = lessons.schedule_offset(plan["start_date"], progress["current"], today)
            if offset > 0:
                with ui.row().classes("items-center gap-2"):
                    ui.label(
                        f"You're {offset} day{'s' if offset != 1 else ''} behind the calendar — "
                        "no stress, just pick up where you left off."
                    ).classes("text-sm text-gray-500")
                    ui.button("Reschedule from today", on_click=lambda: reschedule(progress["current"])
                              ).props("flat dense size=sm")
            elif offset < 0:
                ui.label(f"You're {-offset} day{'s' if offset != -1 else ''} ahead of schedule. Nice!").classes(
                    "text-sm text-gray-500"
                )

    def reschedule(current: int) -> None:
        db.set_plan_start(plan["id"], lessons.restart_date(current, today))
        plan["start_date"] = lessons.restart_date(current, today)
        refresh_all()

    @ui.refreshable
    def quest() -> None:
        progress = lessons.plan_progress(plan["days"], db.get_done_tasks(plan["id"]))
        with ui.card().classes("w-full gap-3 p-5"):
            if progress["finished"]:
                ui.html(koala_svg(120), sanitize=False).classes("self-center koala-bob")
                with ui.row().classes("items-center gap-2 self-center"):
                    art.icon("cap", 36)
                    ui.label("Journey complete!").classes("text-2xl font-bold")
                ui.label("Every level cleared. Start a song quest or a new plan to keep going.").classes(
                    "text-gray-500 text-center"
                )
                ui.button("Pick a new plan", on_click=lambda: ui.navigate.to("/plans")).classes(
                    "self-center"
                )
                return
            with ui.row().classes("items-center gap-2"):
                art.icon("target", 22)
                ui.label("Today's lesson").classes("koa-eyebrow")
            day_panel(plan, progress["current"], True, refresh_all, models["value"])
        coach_pick_card(models["value"])

    @ui.refreshable
    def world_map() -> None:
        days = plan["days"]
        done = db.get_done_tasks(plan["id"])
        progress = lessons.plan_progress(days, done)
        current = progress["current"]
        layout = map_layout(days)
        nodes = layout["nodes"]
        cleared = [lessons.is_day_done(days, done, i) for i in range(len(days))]
        done_upto = (current if current is not None else len(days) - 1)

        with ui.element("div").classes("jr-map").style(f"height:{layout['height']}px"):
            for band in layout["bands"]:
                world = plan["worlds"][band["world"]]
                ui.element("div").classes("jr-band").style(
                    f"top:{band['top']}px;height:{band['bottom'] - band['top']}px;background:{world['bg']}"
                )
            # decorations on the side of the path the nodes aren't on
            for i, node in enumerate(nodes):
                if i % 2:
                    continue
                world = plan["worlds"][days[i]["world"]]
                props = art.WORLD_PROPS.get(world["name"], _SONG_PROPS)
                side = 26 if node["x"] > MAP_WIDTH / 2 else MAP_WIDTH - 74
                ui.html(art.svg(props[(i // 2) % len(props)], 48), sanitize=False).classes("jr-deco").style(
                    f"left:{side}px;top:{node['y'] - 26}px;animation-delay:{(i % 5) * .7}s"
                )
            ui.html(_path_svg(nodes, layout["height"], done_upto), sanitize=False)
            for band in layout["bands"]:
                world = plan["worlds"][band["world"]]
                with ui.element("div").classes("jr-banner").style(f"top:{band['banner_y'] - 8}px"):
                    with ui.element("div").classes("jr-banner-row"):
                        art.icon(art.WORLD_ART.get(world["name"], "notes"), 40)
                        with ui.column().classes("gap-0"):
                            ui.label(world["name"]).classes("font-extrabold text-lg leading-tight")
                            ui.label(world["subtitle"]).classes("text-xs text-gray-500")

            for i, node in enumerate(nodes):
                state = "done" if cleared[i] else ("current" if i == current else "locked")
                cls = f"jr-node jr-{state}"
                if _is_boss(days, i):
                    cls += " jr-boss"
                if days[i]["kind"] == "practice":
                    cls += " jr-practice"
                node_el = ui.element("div").classes(f"{cls} jr-node-{i}").style(
                    f"left:{node['x']}px;top:{node['y']}px")
                with clickable(node_el, lambda i=i: open_day(i),
                               f"Day {i + 1}: {art.plain(days[i]['title'])} ({state})"):
                    if days[i]["kind"] == "practice" and state == "locked":
                        art.icon("review", 26)
                    else:
                        ui.label(str(i + 1))
                    if state == "done":
                        art.icon("star", 26).classes("jr-badge")
                    elif _is_boss(days, i):
                        art.icon("trophy" if state != "locked" else "lock", 26).classes("jr-badge")
                    ui.tooltip(art.plain(days[i]["title"]))

            koala_at = nodes[current if current is not None else -1]
            dx = -96 if koala_at["x"] > MAP_WIDTH / 2 else 46
            ui.html(koala_svg(58), sanitize=False).classes("jr-koala").style(
                f"left:{koala_at['x'] + dx}px;top:{koala_at['y'] - 40}px"
            )

    def open_day(i: int) -> None:
        progress = lessons.plan_progress(plan["days"], db.get_done_tasks(plan["id"]))
        editable = i == progress["current"]

        def changed() -> None:
            if lessons.is_day_done(plan["days"], db.get_done_tasks(plan["id"]), i):
                dialog.close()
            refresh_all()

        # Host the dialog outside the refreshable map so a refresh can't delete it.
        with dialog_host, ui.dialog() as dialog, ui.card().classes("w-full max-w-xl gap-3 p-5"):
            day_panel(plan, i, editable, changed)
            ui.button("Close", on_click=dialog.close).props("flat").classes("self-end")
        dialog.on("hide", dialog.delete)
        dialog.open()

    def refresh_all() -> None:
        models["value"] = personal.load_models()
        header.refresh()
        quest.refresh()
        world_map.refresh()

    dialog_host = ui.element("div")
    with ui.column().classes("w-full max-w-6xl mx-auto gap-5 p-6"):
        header()
        # Map on the left, today's lesson pinned on the right (on phones: lesson first).
        with ui.element("div").classes("jr-layout w-full"):
            with ui.column().classes("items-center"):
                world_map()
            with ui.element("div").classes("jr-side"):
                quest()
                insights_panel(models["value"])

    current = lessons.plan_progress(plan["days"], db.get_done_tasks(plan["id"]))["current"]
    if current is not None:
        ui.timer(0.4, lambda: ui.run_javascript(
            f"document.querySelector('.jr-node-{current}')?.scrollIntoView("
            "{behavior:'smooth', block:'center'})"
        ), once=True)


def _day_started_at(plan: dict, day_index: int) -> str:
    """When a day became the current one: the last tick of the day before it."""
    if day_index == 0:
        return plan["created_at"]
    times = db.get_task_times(plan["id"])
    previous = [at for (d, _), at in times.items() if d == day_index - 1]
    return max(previous) if previous else plan["created_at"]


def _sync_auto_ticks(plan: dict, models: dict) -> None:
    """Tick switch/arcade tasks already achieved in the trainers since the day opened."""
    done = db.get_done_tasks(plan["id"])
    current = lessons.plan_progress(plan["days"], done)["current"]
    if current is None:
        return
    day = personal.personalize_day(plan["days"][current], models)
    achieved = personal.auto_ticks(
        day["tasks"], db.get_switch_sessions(), db.get_arcade_sessions(),
        since=_day_started_at(plan, current), drop_sessions=db.get_drop_sessions(),
    )
    fresh = [i for i in achieved if (current, i) not in done]
    for i in fresh:
        db.set_task_done(plan["id"], current, i)
    if fresh:
        names = ", ".join(day["tasks"][i]["label"] for i in fresh)
        ui.notify(f"Auto-checked from your results: {names}", type="positive",
                  position="top", timeout=4000)
        if lessons.is_day_done(plan["days"], db.get_done_tasks(plan["id"]), current):
            _complete_day(plan, current)


def _empty_state() -> None:
    today = date.today().isoformat()
    with ui.column().classes("w-full max-w-5xl mx-auto gap-6 p-6"):
        with ui.element("div").classes("jr-start"):
            ui.html(koala_svg(150), sanitize=False).classes("koala-bob")
            with ui.column().classes("gap-2 min-w-0"):
                ui.label("Your ukulele journey starts here").classes("text-4xl")
                ui.label("Pick a plan and follow one short lesson a day. Each day is a level on the map. "
                         "Clear it to move the koala forward.").classes("text-gray-500")
        _course_cards(lambda: today)
        with ui.row().classes("w-full items-center justify-between gap-3"):
            ui.label("Got one song in mind? Learn it in a set number of days.").classes("text-gray-500")
            ui.button("Set up a song quest", icon="music_note",
                      on_click=lambda: ui.navigate.to("/plans")).props("outline")
        ui.label("Where you'll go").classes("koa-section")
        with ui.element("div").classes("jr-worlds"):
            for i, world in enumerate(curriculum.WORLDS):
                with ui.element("div").classes("jr-world").style(f"background:{world['bg']}"):
                    ui.label(str(i + 1)).classes("jr-world-n")
                    art.icon(art.WORLD_ART.get(world["name"], "notes"), 52)
                    ui.label(world["name"]).classes("font-extrabold leading-tight")
                    ui.label(world["subtitle"]).classes("text-sm")


# --------------------------------------------------------------------------- #
# /plans
# --------------------------------------------------------------------------- #
def course_summary(days: list[dict]) -> dict:
    chords = {t["chord"] for d in days for t in d["tasks"] if t["kind"] == "learn"}
    songs = {t["link"].split("?")[0] for d in days for t in d["tasks"] if t["kind"] == "song"}
    minutes = [sum(t["minutes"] for t in d["tasks"]) for d in days]
    return {
        "chords": len(chords),
        "songs": len(songs),
        "avg_minutes": round(sum(minutes) / len(minutes)) if minutes else 0,
    }


def _course_cards(start_date) -> None:
    """The two beginner courses. ``start_date`` is called when one is chosen."""
    with ui.row().classes("w-full gap-4 items-stretch flex-wrap"):
        for total, blurb in [
            (30, "The full beginner path at a brisk pace. Best if you can play most days."),
            (45, "Same lessons with a practice day after every two — more time for chords "
                 "to stick. Recommended for complete beginners."),
        ]:
            summary = course_summary(lessons.build_course(total))
            with ui.card().classes("flex-1 min-w-[260px] gap-2 p-5 koa-lift"):
                with ui.row().classes("items-center gap-3"):
                    squircle("island" if total == 30 else "hills", 52)
                    ui.label(f"{total}-Day Journey").classes("text-2xl")
                ui.label(blurb).classes("text-sm text-gray-500")
                ui.label(
                    f"{summary['chords']} chords · {summary['songs']} songs · "
                    f"~{summary['avg_minutes']} min/day · 4 worlds"
                ).classes("text-sm font-semibold")
                ui.space()
                ui.button(f"Start {total}-day plan",
                          on_click=lambda total=total: _start_course(total, start_date())).props("unelevated")


def _start_course(total: int, start: str) -> None:
    days = lessons.build_course(total)
    db.create_plan("course", f"{total}-Day Ukulele Journey", start, curriculum.WORLDS, days)
    ui.navigate.to("/journey")


def _start_song(song_id: str, total: int, start: str) -> None:
    song = SONGS_BY_ID[song_id]
    days = lessons.build_song_plan(song, total, db.get_learned())
    title = f"Learn {song['title']} in {total} day{'s' if total != 1 else ''}"
    db.create_plan("song", title, start, [lessons.song_world(song)], days)
    ui.navigate.to("/journey")


def build_plans() -> None:
    page_header("/journey")
    ui.add_css(_CSS)
    learned = db.get_learned()
    today = date.today().isoformat()

    with ui.column().classes("w-full max-w-5xl mx-auto gap-5 p-6"):
        page_title("map", "Choose your plan",
                   "One short lesson a day. Every task opens the right trainer with the chords and "
                   "tempo already set. Tick it off when you're done.")
        start_input = ui.input("Start date", value=today).props("type=date dense").classes("w-48")

        _course_cards(lambda: start_input.value or today)

        with ui.card().classes("w-full gap-3 p-5"):
            with ui.row().classes("items-center gap-3"):
                squircle("notes", 52)
                ui.label("Song quest: learn one song in a set number of days").classes("text-2xl")
            ui.label(
                "Builds a plan around the song: the chords you don't know yet, its chord "
                "changes, its strum, then play-alongs that speed up each day until "
                "performance day at full tempo."
            ).classes("text-sm text-gray-500")
            options = {
                s["id"]: f"{s['title']} — {s['artist']} ({'/'.join(s['chords_used'])})" for s in SONGS
            }
            with ui.row().classes("items-end gap-4 flex-wrap"):
                song_select = ui.select(options, value=SONGS[0]["id"], label="Song").classes("w-96")
                days_input = ui.number("Days", value=7, min=1, max=lessons.MAX_SONG_DAYS,
                                       precision=0).classes("w-24")
            info = ui.label("").classes("text-sm")
            preview = ui.column().classes("gap-0")

            def update(_=None) -> None:
                song = SONGS_BY_ID[song_select.value]
                missing = [c for c in song["chords_used"] if c not in learned]
                rec = lessons.recommended_song_days(song, learned)
                info.text = (
                    (f"New chords for you: {', '.join(missing)}. " if missing
                     else "You already know every chord in this song. ")
                    + f"Comfortable length: {rec} days."
                )
                total = int(days_input.value or rec)
                total = max(1, min(lessons.MAX_SONG_DAYS, total))
                preview.clear()
                with preview:
                    for i, day in enumerate(lessons.build_song_plan(song, total, learned)):
                        ui.label(f"Day {i + 1}: {art.plain(day['title'])}").classes("text-xs text-gray-500")

            def song_changed(_=None) -> None:
                song = SONGS_BY_ID[song_select.value]
                days_input.value = lessons.recommended_song_days(song, learned)
                update()

            song_select.on_value_change(song_changed)
            days_input.on_value_change(update)
            song_changed()
            ui.button(
                "Start song quest",
                on_click=lambda: _start_song(
                    song_select.value,
                    max(1, min(lessons.MAX_SONG_DAYS, int(days_input.value or 1))),
                    start_input.value or today,
                ),
            ).props("unelevated").classes("self-start")

        plans = db.get_plans()
        if plans:
            ui.label("Your plans").classes("text-xl font-bold mt-2")
            for plan in plans:
                progress = lessons.plan_progress(plan["days"], db.get_done_tasks(plan["id"]))
                with ui.card().classes("w-full p-4"):
                    with ui.row().classes("w-full items-center justify-between gap-2 flex-wrap"):
                        with ui.column().classes("gap-0"):
                            ui.label(art.plain(plan["title"]) + ("  · active" if plan["active"] else "")).classes(
                                "font-bold"
                            )
                            ui.label(
                                f"{progress['completed']}/{progress['total']} days · started "
                                f"{escape(plan['start_date'])}"
                            ).classes("text-xs text-gray-500")
                        with ui.row().classes("gap-2"):
                            ui.button("Open", on_click=lambda p=plan: _resume(p["id"])).props(
                                "outline dense"
                            )
                            ui.button(icon="delete", on_click=lambda p=plan: _confirm_delete(p)).props(
                                "flat dense round color=negative"
                            )


def _resume(plan_id: int) -> None:
    db.set_active_plan(plan_id)
    ui.navigate.to("/journey")


def _confirm_delete(plan: dict) -> None:
    with ui.dialog() as dialog, ui.card():
        ui.label(f"Delete “{plan['title']}” and its progress?")
        with ui.row().classes("justify-end w-full"):
            ui.button("Cancel", on_click=dialog.close).props("flat")
            ui.button("Delete", on_click=lambda: (db.delete_plan(plan["id"]), dialog.close(),
                                                  ui.navigate.to("/plans"))).props("color=negative")
    dialog.open()
