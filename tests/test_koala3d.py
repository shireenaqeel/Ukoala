import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from koa import shop  # noqa: E402
from koa.pages import koala3d  # noqa: E402


@pytest.mark.parametrize("scene", koala3d.SCENES)
def test_every_scene_has_a_backdrop_and_a_still(scene):
    assert (koala3d.FOLDER / f"{scene}.webp").exists()
    assert (koala3d.FOLDER / f"still-{scene}.webp").exists()


def test_every_time_of_day_has_a_scene():
    from koa.pages.home import _part_of_day

    assert {_part_of_day(hour) for hour in range(24)} <= set(koala3d.SCENES)


def test_every_wearable_item_has_a_picture_and_a_model():
    models = (koala3d.FOLDER / "outfits.glb").read_bytes()
    script = (koala3d.FOLDER / "koala3d.js").read_text(encoding="utf-8")
    for item in shop.CATALOG:
        if item["slot"] in ("hat", "glasses", "uke"):
            assert koala3d.thumb(item["id"]), item["id"]
        if item["slot"] in ("hat", "glasses"):
            assert f'"{item["id"]}"'.encode() in models, item["id"]
        if item["slot"] == "uke":
            assert item["id"] in script, item["id"]


def test_model_has_the_animations_the_app_plays():
    model = (koala3d.FOLDER / "koala.glb").read_bytes()
    for clip in ("idle", "strum", "cheer", "tryagain"):
        assert f'"name":"{clip}"'.encode() in model


def test_markup_carries_the_outfit_and_escapes_it():
    html = koala3d.markup("den", {"hat": "hat_crown", "uke": '"><script>'}, "A koala", at=0.25)
    assert 'hat="hat_crown"' in html and 'data-at="0.25"' in html
    assert "glasses=" not in html and "<script>" not in html
    with pytest.raises(ValueError):
        koala3d.markup("moonbase", {}, "A koala")


def test_download_stays_small():
    """What Home fetches for the koala, before compression on the wire."""
    size = sum((koala3d.FOLDER / name).stat().st_size for name in ("koala.glb", "ukulele.glb", "koala3d.js"))
    assert size < 4_000_000


def test_every_drop_scene_has_a_3d_backdrop():
    script = (koala3d.FOLDER / "koala3d.js").read_text(encoding="utf-8")
    for item in shop.CATALOG:
        if item["slot"] == "scene":
            assert (koala3d.FOLDER / f"drop-{item['id'].removeprefix('scene_')}.webp").exists(), item["id"]
            assert item["id"] in script, item["id"]


def test_stage_lanes_line_up_with_the_game():
    """The 3D lanes and strum line must land where chord_drop.js draws its text and reads taps."""
    import math
    import re

    root = Path(__file__).parent.parent
    game = (root / "src/koa/static/chord_drop.js").read_text(encoding="utf-8")
    stage = (root / "web/koala3d/stage.js").read_text(encoding="utf-8")
    width, height, hit = map(int, re.search(r"W = (\d+), H = (\d+), HIT_Y = (\d+)", game).groups())
    lanes = map(int, re.search(r"LANE_X = { D: (\d+), U: (\d+) }", game).groups())
    x3d = map(float, re.search(r"LANE = { D: ([-.\d]+), U: ([-.\d]+) }", stage).groups())
    tilt, focal = math.radians(13.1), height / 2 / math.tan(math.radians(22.5))
    depth = 3.61 * math.cos(tilt) + 2 * math.sin(tilt)
    drop = 2 * math.cos(tilt) - 3.61 * math.sin(tilt)
    assert abs(height / 2 + focal * drop / depth - hit) < 6
    for want, x in zip(lanes, x3d):
        assert abs(width / 2 + focal * x / depth - want) < 3
