"""Chord Drop page: settings, the game canvas, and server-side scoring of each round."""

import base64
import json
from pathlib import Path

import numpy as np
from nicegui import run, ui

from koa import db, drop, shop, stars
from koa.data.chords import CHORDS_BY_ID, get_chord
from koa.data.drills import DRILLS
from koa.data.songs import SONGS, SONGS_BY_ID
from koa.fretboard import render_fretboard
from koa.ml import ear_profile, personal, recognition, tempo
from koa.ml.recognition import extract_chroma
from koa.pages import art, fx, koala3d
from koa.pages.common import clamp_bpm, page_header, page_title, preference, set_preference
from koa.pages.mascot import outfit_layer_svg

_JS = Path(__file__).resolve().parent.parent / "static" / "chord_drop.js"
_LOOPS = {"-".join(d["chords"]): d["label"] for d in DRILLS}


_DROP_CSS = """
.drop-screen { position: relative; width: 100%; display: flex; justify-content: center; }
.drop-stage { position: absolute; top: 0; left: 50%; transform: translateX(-50%); border-radius: 24px; }
.drop-screen > canvas:last-child { position: relative; }
.drop-legend svg { width: 100%; height: auto; }
.drop-layout { display: grid; width: 100%; gap: 24px; align-items: start; grid-template-columns: 320px minmax(0, 1fr); }
.drop-phone { display: none !important; }
@media (max-width: 760px) {
  .drop-layout { grid-template-columns: minmax(0, 1fr); }
  .drop-phone { display: inline-flex !important; }
  .drop-side { display: contents; }
  .drop-game { order: 0; }
  .drop-legend { order: 1; }
  .drop-settings { position: fixed !important; left: 0; right: 0; bottom: 0; z-index: 70; max-height: 82vh;
    overflow-y: auto; border-radius: 26px 26px 0 0 !important; box-shadow: 0 -12px 40px rgba(51,65,78,.3) !important;
    padding-bottom: calc(20px + env(safe-area-inset-bottom)) !important; transform: translateY(105%);
    visibility: hidden; transition: transform .28s ease, visibility .28s; }
  .drop-settings.open { transform: none; visibility: visible; }
  .drop-shade { position: fixed; inset: 0; z-index: 65; background: rgba(51,65,78,.4); }
}
"""


def _script_tag() -> str:
    version = int(_JS.stat().st_mtime) if _JS.exists() else 0
    return f'<script src="/static/chord_drop.js?v={version}"></script>'


def build_drop(song: str | None = None, loop: str | None = None, difficulty: str | None = None,
               bpm: str | None = None, mode: str | None = None) -> None:
    page_header("/drop")
    ui.add_head_html(_script_tag())
    koala3d.load()
    ui.add_css(_DROP_CSS)

    loop_ok = loop in _LOOPS or (loop and all(get_chord(c) for c in loop.split("-")))
    state = {
        "source": "loop" if loop_ok and not song else "song",
        "song": song if song in SONGS_BY_ID else "twinkle",
        "loop": loop if loop_ok else next(iter(_LOOPS)),
        "pattern": "basic_down",
        "difficulty": difficulty if difficulty in drop.DIFFICULTIES else "normal",
        "bpm": None,
        "stage": preference("drop_3d", True),
        "mode": mode if mode in ("tap", "mic") else "tap",
        "metronome": mode != "mic",  # the mic would hear the click without headphones
        "chart": None,
        "checks": {},
    }
    if bpm is not None:
        state["bpm"] = clamp_bpm(bpm, drop.MIN_BPM, drop.MAX_BPM, 70)

    with ui.column().classes("w-full max-w-6xl mx-auto gap-4 p-6"):
        with ui.row().classes("w-full items-end justify-between flex-wrap gap-2"):
            page_title("drop", "Chord Drop",
                       "Strum as each leaf lands. The coloured bands show which chord to hold.")

        def show_settings(is_open: bool) -> None:
            """Phones only: slide the settings panel up or away."""
            settings.classes(add="open" if is_open else "", remove="" if is_open else "open")
            shade.set_visibility(is_open)

        shade = ui.element("div").classes("drop-shade drop-phone").on("click", lambda: show_settings(False))
        shade.set_visibility(False)
        with ui.element("div").classes("drop-layout"):
            # ---------------------------------------------------------- settings
            with ui.column().classes("drop-side gap-3"):
                with ui.card().classes("drop-settings w-full gap-3 p-4") as settings:
                    with ui.row().classes("drop-phone w-full items-center justify-between"):
                        ui.label("Song and settings").classes("koa-section")
                        ui.button("Done", on_click=lambda: show_settings(False)).props("unelevated")
                    source = ui.toggle({"song": "Song", "loop": "Chord loop"}, value=state["source"])
                    song_select = ui.select(
                        {s["id"]: f"{s['title']} ({'/'.join(s['chords_used'])})" for s in SONGS},
                        value=state["song"], label="Song",
                    ).classes("w-full")
                    loop_select = ui.select(_LOOPS, value=state["loop"], label="Chord loop").classes("w-full")
                    diff = ui.toggle({"easy": "Easy", "normal": "Normal", "hard": "Hard"},
                                     value=state["difficulty"])
                    with ui.row().classes("w-full items-center gap-2 no-wrap mt-6"):
                        ui.label("Tempo").classes("text-sm")
                        bpm_slider = ui.slider(min=drop.MIN_BPM, max=drop.MAX_BPM, value=70).props(
                            "label-always"
                        ).classes("flex-1")
                    tuned = ui.button("", on_click=lambda: use_tuned()).props("flat dense size=sm no-caps")
                    mode_toggle = ui.toggle({"tap": "Tap keys", "mic": "Play my uke"}, value=state["mode"])
                    metro = ui.switch("Metronome click", value=state["metronome"])
                    view = ui.switch("3D view", value=state["stage"]).tooltip(
                        "Turn this off for the flat game if your device feels slow")
                    mode_note = ui.label("").classes("text-xs text-gray-500")
                legend = ui.row().classes("w-full gap-2 flex-wrap justify-center drop-legend")

            # -------------------------------------------------------------- game
            with ui.column().classes("drop-game min-w-0 items-center gap-3"):
                ui.button("Song and settings", icon="tune", on_click=lambda: show_settings(True)).props(
                    "outline").classes("drop-phone w-full")
                with ui.row().classes("gap-2 flex-wrap justify-center"):
                    ui.button("Play", icon="play_arrow").props("size=lg unelevated").on(
                        "click", js_handler="() => ukoDrop.play()")
                    ui.button("Demo", icon="hearing").props("outline").on(
                        "click", js_handler="() => ukoDrop.play({demo: true})").tooltip(
                        "Watch and hear the koala play it first")
                    ui.button("Stop", icon="stop").props("flat").on(
                        "click", js_handler="() => ukoDrop.stop()")
                    ui.button("Calibrate timing", icon="timer").props("flat").on(
                        "click", js_handler="() => ukoDrop.play({calibrate: true})").tooltip(
                        "Tap or strum along with 8 clicks so the game can correct for "
                        "your keyboard / microphone delay")
                with ui.element("div").classes("drop-screen"):
                    canvas = ui.element("canvas").props(
                        'tabindex=0 role=img aria-label="Chord Drop game. Press F or left arrow for down-strums, '
                        'J or right arrow for up-strums."').classes("rounded-3xl").style(
                        "box-shadow:0 10px 30px rgba(60,70,80,.16); touch-action:none")
                best_label = ui.label("").classes("text-sm text-gray-500")
                results = ui.column().classes("w-full max-w-xl items-stretch")
                koala3d.credit()

    # ------------------------------------------------------------------ logic
    def models():
        return personal.load_models()

    def current_chart() -> dict:
        if state["source"] == "song":
            return drop.song_chart(SONGS_BY_ID[state["song"]], state["difficulty"], state["bpm"])
        chords = state["loop"].split("-")
        return drop.loop_chart(chords, "basic_down" if state["difficulty"] == "easy" else "island",
                               state["bpm"] or 70, beats_each=2 if state["difficulty"] == "hard" else 4)

    def refresh(push: bool = True) -> None:
        song_select.set_visibility(state["source"] == "song")
        loop_select.set_visibility(state["source"] == "loop")
        chart = current_chart()
        state["chart"] = chart
        state["checks"] = {}
        bpm_slider.value = round(chart["bpm"])
        model = personal.tempo_model_for(models(), chart["pattern_id"])
        if model is not None:
            rec = tempo.recommend_bpm(model, 0.8, drop.MIN_BPM, drop.MAX_BPM)
            tuned.text = f"Use my sweet-spot tempo ({rec} BPM, ~80% predicted)"
            tuned.set_visibility(True)
            state["recommended"] = rec
        else:
            tuned.set_visibility(False)
        mode_note.text = (
            "Mic mode listens for your strums (any direction) and checks each chord with your "
            "ear model. Use headphones if the metronome is on, and calibrate once."
            if state["mode"] == "mic" else
            "F / ← = down-strum, J / → = up-strum, Space = either. On a phone, tap the lanes."
        )
        legend.clear()
        with legend:
            for chord in chart["chords"]:
                with ui.card().classes("items-center p-2 gap-0"):
                    ui.label(chord).classes("font-bold")
                    ui.html(render_fretboard(get_chord(chord))).style("width:84px")
        best = db.get_drop_best(drop.chart_key(chart), state["mode"])
        best_label.text = (f"Best here ({'mic' if state['mode'] == 'mic' else 'tap'}): {best['score']} pts · "
                           f"{best['hits'] / best['notes']:.0%}" if best else "No score on this chart yet")
        if push:
            push_config()

    def push_config() -> None:
        chart = state["chart"]
        calibration = drop.loop_chart(["C"], "basic_down", 90, beats_each=4, loops=2)
        calibration["title"] = "Calibrate: tap/strum on each click"
        chords = set(chart["chords"]) | {"C"}
        cfg = {
            "canvasId": canvas.html_id,
            "chart": chart,
            "calibration": calibration,
            "frets": {c: CHORDS_BY_ID[c]["frets"] for c in chords if c in CHORDS_BY_ID},
            "mode": state["mode"],
            "metronome": state["metronome"],
            "stage": state["stage"],
            "skin": _skin(),
        }
        ui.run_javascript(f"window.ukoDrop && ukoDrop.load({json.dumps(cfg)})")

    def use_tuned() -> None:
        state["bpm"] = state.get("recommended")
        refresh()

    def on_source(e) -> None:
        state["source"] = e.value
        state["bpm"] = None
        refresh()

    def on_song(e) -> None:
        state["song"] = e.value
        state["bpm"] = None
        refresh()

    def on_loop(e) -> None:
        state["loop"] = e.value
        refresh()

    def on_diff(e) -> None:
        state["difficulty"] = e.value
        state["bpm"] = None
        refresh()

    def on_bpm(e) -> None:
        if state["chart"] and round(state["chart"]["bpm"]) != e.value:
            state["bpm"] = e.value
            refresh()

    def on_mode(e) -> None:
        state["mode"] = e.value
        if e.value == "mic":
            metro.value = False
        refresh()

    def on_metro(e) -> None:
        state["metronome"] = bool(e.value)
        push_config()

    def on_view(e) -> None:
        state["stage"] = bool(e.value)
        set_preference("drop_3d", state["stage"])
        push_config()

    source.on_value_change(on_source)
    song_select.on_value_change(on_song)
    loop_select.on_value_change(on_loop)
    diff.on_value_change(on_diff)
    bpm_slider.on("change", lambda e: on_bpm(type("E", (), {"value": int(e.args)})()))
    mode_toggle.on_value_change(on_mode)
    metro.on_value_change(on_metro)
    view.on_value_change(on_view)

    # ------------------------------------------------------ events from game
    def on_done(e) -> None:
        payload = _payload(e)
        chart = state["chart"]
        if not chart or payload.get("chart_id") != chart["id"]:
            return
        results.clear()
        if payload.get("demo"):
            with results:
                ui.label("That's how it should sound. Press Play and have a go!").classes(
                    "text-center text-gray-500")
            return
        outcome = record_round(chart, payload.get("taps") or [], payload.get("mode", "tap"),
                               state["checks"])
        fx.celebrate(outcome["award"])
        if outcome["result"]["accuracy"] >= 0.9:
            fx.confetti()
        with results:
            _results_card(outcome["result"], payload.get("mode", "tap"), state["checks"], chart)
        refresh(push=False)

    async def on_chord(e) -> None:
        payload = _payload(e)
        try:
            samples = np.frombuffer(base64.b64decode(payload["b64"]), dtype=np.float32)
            seg, chord, sr = int(payload["seg"]), str(payload["chord"]), int(payload["sr"])
        except (KeyError, ValueError, TypeError):
            return
        if samples.size < 2048:
            return
        chroma = extract_chroma(samples, sr)
        await run.io_bound(recognition.get_baseline)  # may still be training just after start-up
        heard, conf = ear_profile.recognizer().predict(chroma)
        ok = heard == chord
        state["checks"][seg] = {"chord": chord, "heard": heard, "ok": ok, "confidence": conf}
        db.add_ear_sample(chord, chroma, heard, conf, "check")
        ui.run_javascript(f"ukoDrop.chordResult({seg}, {json.dumps(ok)}, {json.dumps(heard)})")

    def on_calibrated(e) -> None:
        payload = _payload(e)
        off = payload.get("offset")
        if off is None:
            ui.notify("Calibration needs a few taps near the clicks — try again.", type="warning")
        else:
            fx.toast("clock", "Timing calibrated",
                     f"{abs(off) * 1000:.0f} ms {'late' if off >= 0 else 'early'}, corrected from now on", "slate")

    ui.on("drop_done", on_done)
    ui.on("drop_chord", on_chord)
    ui.on("drop_calibrated", on_calibrated)

    refresh(push=False)
    ui.timer(0.3, push_config, once=True)


def _payload(e) -> dict:
    args = e.args
    if isinstance(args, list):
        args = args[0] if args else {}
    return args if isinstance(args, dict) else {}


def record_round(chart: dict, taps: list, mode: str, checks: dict) -> dict:
    """Score a finished round, save it, and feed the personal models."""
    clean = []
    for tap in taps[: drop.MAX_NOTES * 4]:
        try:
            lane = tap.get("lane")
            clean.append({"t": float(tap["t"]), "lane": lane if lane in ("D", "U") else None})
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    mode = "mic" if mode == "mic" else "tap"
    result = drop.score_run(chart, clean, mode)
    db.record_drop_score(chart["id"], drop.chart_key(chart), mode, chart["pattern_id"],
                         round(chart["bpm"]), result)
    db.log_event(personal.pattern_item(chart["pattern_id"]), result["accuracy"], "drop")
    if mode == "mic":
        # With a real ukulele, landing the first strum after a change on time means
        # the fingers got there: evidence about that chord change.
        for pair, landed in drop.change_pairs(chart, result["grades"]).items():
            db.log_event(personal.change_item(list(pair)), sum(landed) / len(landed), "drop")
        for check in checks.values():
            db.log_event(personal.chord_item(check["chord"]), 1.0 if check["ok"] else 0.0, "drop-mic")
    return {"result": result, "award": _award()}


def _skin() -> dict:
    """The koala's outfit and scene from the Koala's Den, for the canvas."""
    outfit = shop.outfit()
    return {"scene": outfit.get("scene"), "uke": shop.UKE_COLOURS.get(outfit.get("uke")),
            "outfit": {slot: outfit.get(slot) for slot in ("hat", "glasses", "uke")},
            "layer": outfit_layer_svg(outfit)}


def _award() -> dict:
    from koa import gamification

    return gamification.award("drop_game")


def _results_card(result: dict, mode: str, checks: dict, chart: dict) -> None:
    c = result["counts"]
    with ui.card().classes("w-full gap-1 p-4 items-center"):
        ui.label(f"{result['score']} points · {result['accuracy']:.0%} accuracy").classes(
            "text-2xl font-bold")
        ui.label(f"Perfect {c['perfect']} · Good {c['good']} · Miss {result['notes'] - result['hits']}"
                 f" · Max combo {result['max_combo']}").classes("text-gray-500")
        if result["changes"]:
            ui.label(f"Chord changes on time: {result['changes_hit']}/{result['changes']}").classes(
                "font-semibold")
        if mode == "mic" and checks:
            right = sum(ch["ok"] for ch in checks.values())
            wrong = sorted({f"{ch['chord']} (heard {ch['heard']})" for ch in checks.values() if not ch["ok"]})
            ui.label(f"Chords that sounded right: {right}/{len(checks)}").classes("font-semibold")
            if wrong:
                ui.label("Check these shapes: " + ", ".join(wrong)).classes("text-sm text-gray-500")
        if chart["id"].startswith("song:"):
            item = chart["id"]
            n = stars.current_board().get(item, 0)
            hint, _ = stars.next_step(item, n)
            art.stars_row(n, 34).classes("mt-1")
            ui.label(("Next star: " + art.plain(hint)) if n < 3 else "All three stars on this song!").classes(
                "text-sm text-gray-500")
        tip = _tip(result, mode, chart)
        if tip:
            with ui.row().classes("items-center gap-2 mt-1 no-wrap"):
                art.icon("koala", 26)
                ui.label(tip).classes("text-sm")


def _tip(result: dict, mode: str, chart: dict) -> str:
    if result["accuracy"] >= 0.9:
        return "Brilliant! Try the next difficulty or nudge the tempo up by 10."
    if result["changes"] and result["changes_hit"] / result["changes"] < 0.5 <= result["accuracy"]:
        return ("Most misses are right after chord changes — practise those changes in the "
                "Switching trainer, then come back.")
    if result["accuracy"] < 0.5:
        return "Lower the tempo by 10–15 BPM — clean and slow beats fast and messy."
    if mode == "tap":
        return "Nice! When it feels easy, switch to Play my uke and play it on your real ukulele."
    return "Keep going — each round teaches your tempo model a little more about you."
