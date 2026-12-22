"""The live 3D koala: a ``<koala-3d>`` element over a rendered backdrop.

The page always starts with a light still picture. The browser then loads the 3D model and
swaps it in. Devices without WebGL 2, or with data saver on, keep the still. The JavaScript
source and how to rebuild it are described in ``docs/koala3d.md``.
"""

import hashlib
from functools import lru_cache
from html import escape
from pathlib import Path

from nicegui import ui

FOLDER = Path(__file__).resolve().parent.parent / "static" / "koala3d"
URL = "/static/koala3d"
SCENES = ("morning", "afternoon", "evening", "night", "den")

CSS = """
koala-3d { position: absolute; inset: 0; display: block; overflow: hidden; }
koala-3d > .k3-still, koala-3d > .k3-canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
koala-3d > .k3-still { object-fit: cover; }
koala-3d > .k3-canvas { cursor: grab; touch-action: pan-y; }
koala-3d > .k3-canvas:active { cursor: grabbing; }
koala-3d > .k3-flat { display: none; }
koala-3d.flat > .k3-flat { display: block; position: absolute; inset: 0; background-size: cover; }
.k3-credit a { text-decoration: underline; color: inherit; }
"""


def credit() -> None:
    """The licence of the design the model is based on asks for this line."""
    ui.html('Koala design made with <a href="https://www.meshy.ai" target="_blank" rel="noopener">Meshy</a>, adapted, '
            '<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>',
            sanitize=False).classes("text-xs text-gray-500 k3-credit")


@lru_cache
def version() -> str:
    """Changes whenever any 3D file changes, so browsers can keep them for a long time."""
    digest = hashlib.sha256()
    for path in sorted(FOLDER.glob("*")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


def url(name: str) -> str:
    return f"{URL}/{name}?v={version()}"


def still(scene: str) -> str:
    """Picture of the koala already standing in the scene."""
    return url(f"still-{scene}.webp")


def thumb(item_id: str) -> str | None:
    """Picture of the koala wearing one shop item, if there is one."""
    name = f"item-{item_id}.webp"
    return url(name) if (FOLDER / name).exists() else None


def load() -> None:
    """Add the styles and script. Call once per page."""
    ui.add_css(CSS)
    ui.add_head_html(f'<script type="module" async src="{url("koala3d.js")}"></script>')


def markup(scene: str, outfit: dict, label: str, *, at: float | None = None, at_phone: float | None = None,
           focus: str = "76% 55%", home: bool = False, flat: str = "") -> str:
    """HTML for the koala. ``at`` is where it stands across the box (0..1); ``flat`` is drawn only without 3D."""
    if scene not in SCENES:
        raise ValueError(f"unknown scene {scene!r}")
    attrs = [f'scene="{scene}"', 'role="img"', f'aria-label="{escape(label, quote=True)}"']
    attrs += [f'{slot}="{escape(outfit[slot], quote=True)}"' for slot in ("hat", "glasses", "uke") if outfit.get(slot)]
    attrs += [f'data-at="{at}"'] if at is not None else []
    attrs += [f'data-at-phone="{at_phone}"'] if at_phone is not None else []
    attrs += ["home"] if home else []
    flat_layer = f'<div class="k3-flat" style="background-image:url({url(scene + ".webp")})">{flat}</div>' if flat else ""
    return (f'<koala-3d {" ".join(attrs)}><img class="k3-still" src="{still(scene)}" alt="" '
            f'style="object-position:{focus}">{flat_layer}</koala-3d>')
