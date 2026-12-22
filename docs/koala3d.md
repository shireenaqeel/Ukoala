# The 3D koala

Home and Koala's Den show a live 3D koala. The log-in page uses a still picture of it. Chord Drop and the
Journey map still use the drawn mascot in `pages/mascot.py`.

## How it works

- `pages/koala3d.py` writes a `<koala-3d>` element that starts as a light still picture.
- `static/koala3d/koala3d.js` then loads the model and replaces the picture. It runs in the visitor's
  browser, so the server only sends files. They are cached for a month and their address changes with their content.
- The still picture stays if WebGL 2 is missing, data saver is on, or something fails to load. The Den then also
  shows the drawn koala, so outfits remain visible.
- With "reduce motion" turned on, the koala stands still but can still be turned.
- Drawing pauses when the koala is off screen or the tab is hidden. If frames take too long, the fur gets
  fewer layers and a lower resolution.
- Clips: `idle`, `strum` (tap the koala), `cheer` (a new outfit) and `tryagain` (an item you can't buy yet).

## Files

| File | What it is |
| --- | --- |
| `koala.glb`, `ukulele.glb`, `outfits.glb` | Models. Hats and glasses are named after their shop ids and load only when needed |
| `morning`, `afternoon`, `evening`, `night`, `den` `.webp` | Backdrops |
| `still-*.webp`, `item-*.webp` | Still scenes and wardrobe pictures |
| `koala3d.js` | Built from `web/koala3d/` |

A new hat or pair of glasses needs a model in `outfits.glb` and an `item-<id>.webp`. A new ukulele colour needs an
entry in `UKES` in `web/koala3d/koala3d.js` and a picture.

## Rebuilding the script

```bash
cd web/koala3d && npm install && npm run build
```

## Credits

The koala's design is adapted from a picture made with [Meshy](https://www.meshy.ai), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the credit line in the app. Three.js is MIT licensed.
