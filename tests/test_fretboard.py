import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from koa.data.chords import get_chord
from koa.fretboard import DOT_CLASS, render_fretboard


def test_renders_svg():
    svg = render_fretboard(get_chord("C"))
    assert svg.startswith("<svg")
    assert svg.rstrip().endswith("</svg>")


def test_dot_count_matches_fingered_strings():
    chord = get_chord("G7")  # three fretted strings
    svg = render_fretboard(chord)
    fretted = sum(1 for f in chord["frets"].values() if f and f > 0)
    assert svg.count('class="koa-fret-dot"') == fretted


def test_open_string_marker_present():
    # C major has three open strings -> three open-circle markers.
    svg = render_fretboard(get_chord("C"))
    assert svg.count("fill=\"none\"") == 3


def test_wood_fretboard_places_every_finger_between_its_frets():
    from koa.data.chords import CHORDS
    from koa.fretboard import WOOD_FRETS, WOOD_STRINGS, render_wood_fretboard, wood_fret_y

    for chord in CHORDS:
        svg = render_wood_fretboard(chord, "/neck.webp")
        assert 'href="/neck.webp"' in svg
        dots = [(float(x), float(y)) for x, y in re.findall(rf'class="{DOT_CLASS}" cx="([\d.]+)" cy="([\d.]+)"', svg)]
        want = [(WOOD_STRINGS[s], f) for s, f in chord["frets"].items() if f]
        assert len(dots) == len(want)
        for x, fret in want:
            assert fret <= WOOD_FRETS, "the neck picture stops at fret 4"
            assert any(dx == x and wood_fret_y(fret - 1) < y < wood_fret_y(fret) for dx, y in dots), chord["id"]
