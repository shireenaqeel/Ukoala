from nicegui import app, ui
from starlette.responses import Response

from koa import db
from koa.audio import synth
from koa.pages import fx, koala3d
from koa.data.chords import CHORDS, fingering_text, get_chord
from koa.fretboard import render_fretboard, render_wood_fretboard
from koa.ml.personal import chord_item
from koa.pages.common import page_header, page_title, preference, set_preference, tag

_LIBRARY_CSS = """
.lib-grid { display: grid; width: 100%; gap: 16px; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
.lib-card svg { max-width: 100%; height: auto; }
.lib-wood .fret-flat, .lib-flat .fret-wood { display: none; }
.fret-wood svg { filter: drop-shadow(0 6px 9px rgba(60,36,18,.28)); }
.fret-wood image { clip-path: inset(0 round 8px); }
@media (max-width: 760px) {
  .lib-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .lib-card { padding: 12px !important; }
  .lib-fingers, .lib-full { display: none; }
  .lib-card .fret { width: 118px; }
  .lib-actions { gap: 0; flex-wrap: nowrap; } .lib-actions .q-toggle__label { font-size: 13px; padding-left: 4px; }
}
"""

_audio_cache: dict[str, bytes] = {}


@app.get("/audio/chord/{chord_id}")
def chord_audio(chord_id: str):
    if chord_id not in _audio_cache:
        chord = get_chord(chord_id)
        if chord is None:
            return Response(status_code=404)
        _audio_cache[chord_id] = synth.chord_wav(chord["frets"])
    return Response(content=_audio_cache[chord_id], media_type="audio/wav")


def chord_card(chord: dict, learned: set[str], on_change):
    with ui.card().classes("lib-card items-center gap-2") as card:
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(chord["name"]).classes("text-2xl font-bold")
            tag(chord["difficulty"], chord["difficulty"])
        ui.label(chord["full_name"]).classes("text-sm text-gray-500 -mt-2 lib-full")

        ui.html(render_wood_fretboard(chord, koala3d.url("neck.webp")), sanitize=False).classes("fret fret-wood")
        ui.html(render_fretboard(chord)).classes("fret fret-flat")

        with ui.column().classes("gap-0 items-center lib-fingers"):
            for line in fingering_text(chord):
                ui.label(line).classes("text-xs text-gray-500")

        audio = ui.audio(f"/audio/chord/{chord['id']}").props("preload=none").classes("hidden")
        with ui.row().classes("lib-actions w-full items-center justify-between mt-auto"):
            ui.button(icon="play_arrow", on_click=audio.play).props(
                f'round flat aria-label="Hear {chord["name"]}"').tooltip("Hear it")
            ui.switch(
                "Learned",
                value=chord["id"] in learned,
                on_change=lambda e, cid=chord["id"]: on_change(cid, e.value),
            ).props("dense")
    return card


def build_library() -> None:
    page_header("/library")
    ui.add_css(_LIBRARY_CSS)
    learned = db.get_learned()

    with ui.column().classes("w-full max-w-6xl mx-auto items-center gap-4 p-6"):
        page_title("chords", "Chord Library", ("Browse every chord, hear it, and mark the ones you've learned."))
        counter = ui.label().classes("text-sm text-gray-400")

        def refresh_counter() -> None:
            counter.text = f"{len(db.get_learned())}/{len(CHORDS)} chords learned"

        def on_change(chord_id: str, value: bool) -> None:
            if value:
                newly = chord_id not in db.get_learned()
                db.mark_learned(chord_id)
                if newly:
                    db.log_event(chord_item(chord_id), 1.0, "library")
                    fx.award("chord_learned")
            else:
                db.unmark_learned(chord_id)
            refresh_counter()

        refresh_counter()

        cards = {}

        def show(which: str) -> None:
            known = db.get_learned()
            for chord_id, card in cards.items():
                card.set_visibility(which == "all" or (chord_id in known) == (which == "learned"))

        def set_board(style: str) -> None:
            grid.classes(add=f"lib-{style}", remove="lib-flat" if style == "wood" else "lib-wood")
            set_preference("library_board", style)

        with ui.row().classes("items-center justify-center gap-3"):
            ui.toggle({"all": "All", "todo": "To learn", "learned": "Learned"}, value="all",
                      on_change=lambda e: show(e.value)).props("unelevated")
            board = "flat" if preference("library_board", "wood") == "flat" else "wood"
            ui.toggle({"wood": "Wooden", "flat": "Simple"}, value=board,
                      on_change=lambda e: set_board(e.value)).props('unelevated aria-label="Fretboard style"')
        with ui.element("div").classes(f"lib-grid lib-{board}") as grid:
            for chord in CHORDS:
                cards[chord["id"]] = chord_card(chord, learned, on_change)
