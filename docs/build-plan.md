# Build Plan

Each phase is a shippable checkpoint. We confirm a phase works before starting the next one (this project has a history of scope creep — phases are the guardrail).

## Phases

| Phase | Deliverable | Status |
|---|---|---|
| 0 | Repo scaffold: venv, structure, runnable NiceGUI landing page, tests | ✅ done |
| 1 | Chord Library: chord data set, data-driven fretboard renderer, audio pluck synth, browse + "mark learned" | ✅ done |
| 2 | Chord Switching Trainer: metronome engine, 2-chord drills, switch-speed tracking per pair | ✅ done |
| 3 | Strumming Pattern Trainer + Progress Dashboard | ✅ done |
| 4 | Strum Arcade (scored rhythm game) | ✅ done |
| 5 | Song Mode (scrolling lyrics + synced chords) | ✅ done |
| 6 | Song Composer | ✅ done |
| 7 | Notation Reading Track | ✅ done |
| 8 | Gamification (XP, levels, streaks, badges) | ✅ done |
| 9 | Adaptive Difficulty (ML, no audio) | ✅ done |
| 10 | Mic-Based Chord Recognition (ML, audio pipeline) | ✅ done |
| 11 | Journey: 30/45-day lesson plans, song quests, 2D world map | ✅ done |
| 12 | Smart Journey: personal tempo / learning-curve / memory models, personalised ear model, auto-checked tasks | ✅ done |
| 13 | Chord Drop: falling-chords game (tap or real-ukulele mic input), Journey boss levels | ✅ done |
| 14 | Game layer: leaves, mastery stars, daily quests + chest, Koala's Den shop/wardrobe, rank titles, streak freezes | ✅ done |
| 15 | Visual redesign: illustration set replaces emoji, design tokens, illustrated Home/Journey/Den, grouped navigation, toasts | ✅ done |
| 16 | Hosting: accounts, one database per person, Docker image, Fly.io deployment | ✅ done |

**MVP = Phases 1–3** (Definition of Done in the project spec, Section 8) — ✅ **complete**. Phases 4–10 make it "the full thing." Phase 11 turns the toolbox into a guided daily course.

## Phase 11 notes — lesson plans

- The curriculum (`src/koa/data/curriculum.py`) is 30 lessons in four worlds. Order: one-finger chords (C, Am, F, G7) and down-strums first, first song at the end of week one, then G/Em/D/A as finger strength builds. Every song is only assigned once its chords have been taught (enforced by a test).
- Longer courses don't add new material; they add practice days that revisit the two latest lessons, spread over the gaps between lessons so the finale stays last.
- Song quests are generated per song: missing chords (easiest first, each paired with a chord you know), the song's own chord changes, its strum, then play-alongs from ~60% tempo up to full speed on the final day. Short quests pack several prep blocks into one day.
- A plan's generated days are stored with it as JSON, so editing the curriculum never shifts lessons under someone mid-plan.
- Days unlock in order (like a game map). A cleared day is sealed, so XP for it is awarded exactly once.

## Phase 13 notes — Chord Drop

- The game runs in the browser (`src/koa/static/chord_drop.js`, plain canvas, no build step) because a falling-notes game needs frame-accurate timing that a server round-trip can't give. Only tap times go back to the server, and `drop.score_run` replays them through the existing `ArcadeEngine`, so scores come from tested Python, not browser code.
- Misses are resolved in time order during the replay (a skipped note breaks the combo). An earlier version resolved them only at the end, and a browser test caught the mismatch with the on-screen score.
- Mic mode detects strums with an attack detector: a ~6 ms block louder than 1.4× the previous ~30 ms. It was tuned on synthetic strums with added noise and found 45–48 of 48 strums with at most one false trigger, except when playing very quietly in a noisy room. Down vs up can't be told apart by ear, so mic mode ignores lanes and doesn't penalise stray sounds.
- After each chord change, ~0.8 s of audio is sent to the server and classified by the personalised recogniser, giving a ✓/✗ per chord.
- Calibration takes the median timing error over 8 clicks and stores it per input mode in the browser.
- Verified end to end in headless Chrome: a scripted tap round, and a mic round fed a synthetic strum recording through Chrome's fake microphone (48/48 strums, 8/8 chords). Not yet tried with a real ukulele and microphone.

## Phase 14 notes — game layer

- **One reward funnel.** Everything still goes through `gamification.award`, which now also works out leaves, newly earned stars, freezes used and newly finished quests. Every page that already awarded XP gets the whole game layer with no extra code.
- **Stars and badges are derived, not stored.** `stars.star_board` computes stars from progress that's already saved. A small `star_awards` table only records what has been celebrated, so each star pays out once.
- **Quests are saved for the day.** They're generated once (seeded by the date) and stored, because finishing the memory-model focus item would otherwise swap it for a new one mid-day. Completion is checked against today's activity (local midnight, converted to the UTC timestamps SQLite stores). XP from quests themselves doesn't count towards the XP quest.
- **The economy.** 1 🍃 per 5 XP, plus 25 for a level-up, 15 per badge, 5 per star, 10 per quest and 20–40 for the chest. A full day of practice earns about 60–90 🍃, so the catalogue (about 1,800 🍃) lasts a few weeks of a plan. Players who started before leaves existed get a one-time back-payment for their XP.
- **Streak freezes** are spent only if they cover *every* missed day; otherwise the streak resets and the freezes are kept.
- **Outfits** are drawn in the mascot SVG, so every koala in the app wears them. The Chord Drop canvas draws the scene and ukulele colour, plus the hat and glasses from the mascot's own artwork (see Phase 15). Dark scenes switch the canvas text colours.
- Verified in headless Chrome: the quest board, claiming a quest, buying and wearing items, the Stars tab, and Chord Drop in the campfire scene. The header chips update live.

## Phase 15 notes — visual redesign

- **One illustration set.** `pages/art.py` holds every icon as inline SVG on a 48×48 grid, drawn flat and two-tone in a shared palette, so nothing depends on the platform's emoji font. `art.icon(name)` renders one; `WORLD_ART`, `KIND_ART`, `BADGE_ART` and `quest_art` map data to art.
- **Old saves still work.** Plans and quests saved before the redesign have emoji in their stored text. The UI picks art by id or kind rather than the stored emoji, and `art.plain` strips emoji from stored titles (arrows like ↔ are kept).
- **Design tokens** (`--ink`, `--slate`, `--euc`, `--honey`, shadows, radius) live in `theme.py`. Shared pieces in `common.py`: `page_title` (illustrated title tile), `squircle`, `tag` (soft pill labels) and the header with Play/Practise menus and live stat pills.
- **Rewards** use `fx.toast`, a small illustrated toast with a coloured edge, instead of plain notifications. Several rewards queue one after another.
- **Chord Drop** draws the koala's hat and glasses from `mascot.outfit_layer_svg`, sent to the canvas as an SVG data URL, so the in-game koala matches the Den.
- **Chord diagrams** sit on a wooden board, and each finger has its own colour (index slate, middle coral, ring honey, pinky eucalyptus) on every diagram.
- **Responsive.** The Journey uses a grid with the lesson panel pinned beside the map; under 980 px the panel moves above it. Under 760 px the nav becomes one sideways-scrolling row and the Home and Den heroes stack.
- Checked in headless Chrome at 1300 px and 420 px wide: Home, Journey, Den, Library, Songs, Switching and Chord Drop.
- **Backup and restore** (Progress page, `pages/backup.py`, `db.export_backup` / `inspect_backup` / `restore_backup`). A backup is the whole SQLite database (SQLite's online backup API, serialised), stamped with when it was made. Restore checks the file header, runs `PRAGMA integrity_check` and requires the core tables before touching anything. It copies the live database to a safety file, writes the backup over the live database, runs `init_db` so older backups gain newer tables, then retrains the ear model from the restored recordings. Verified in headless Chrome: download, wipe, restore through the file picker, and rejection of a non-backup file.

## Phase 16 notes — accounts and hosting

- **One database file per person, not a `user_id` column.** Every function in `db.py` already works on "the database", and there are 20+ tables. `db.db_path()` now asks a resolver (installed by `session.install()` when `KOA_ACCOUNTS=1`) for the signed-in person's file, `data/users/<id>.db`. Nothing else in the app changed, and one person's rows can't leak into another's query because a forgotten `WHERE user_id = ?` isn't possible. The first time a file is used after start-up, `init_db` creates or upgrades its tables.
- **Local mode is unchanged.** Without `KOA_ACCOUNTS` there's no log-in and progress stays in `koa.db`; tests set `KOA_DB_PATH`, which always wins.
- **Accounts** (`accounts.py`) live in `data/accounts.db`: a random 128-bit id, a lower-cased unique username, and a scrypt hash (n=2^14, r=8, p=1, 16-byte salt). Unknown usernames are checked against a dummy hash so timing doesn't reveal which names exist, and both failures give the same message. Five wrong passwords lock that username for 10 minutes. Sign-ups are limited to five per hour per IP (Fly's `Fly-Client-IP`). These counters are in memory, which is fine for one machine.
- **Sessions.** NiceGUI's per-browser storage (`app.storage.user`, signed with `KOA_STORAGE_SECRET`) holds the account id. Its files sit on the volume (`NICEGUI_STORAGE_PATH`), so a restart or deploy doesn't log anyone out. The cookie is HTTPS-only, `SameSite=Lax`, and lasts 60 days.
- **Every request is checked.** A Starlette middleware sends signed-out requests (pages and the audio endpoints) to `/login?next=…`; only the log-in and sign-up pages and NiceGUI's own assets are public. `next` must be a path on this site, so the log-in page can't be used to redirect people elsewhere. If an account is deleted from another device, its other sessions are signed out on their next request.
- **The ear model is per person.** The personalised chord recogniser was one object for the whole process; `ear_profile` now keeps one per database (the 64 most recent, each rebuilt in under a second if dropped), so one person's calibration never affects another's mic checks.
- **Restore copies rows, not the file.** A backup is a SQLite file someone uploads, which could hold triggers or views. Restore now builds a fresh database with the current schema and copies only known tables and columns into it, then swaps it in. This also handles backups from older versions.
- **Container.** `python:3.14-slim` with the pinned requirements. The entrypoint gives the mounted volume to an unprivileged `koala` user and drops root. Memory stayed around 160 MB of the 512 MB machine during testing.
- Verified with the Docker image under a 512 MB limit in headless Chrome: signed-out redirect, sign-up then on to the requested page, progress and log-in surviving a container restart, and a second account starting empty. 21 tests cover passwords, validation, lockout, rate limits, deletion, per-person databases and ear models, and the sign-up, log-in, log-out and delete flows through the real pages.

### Free hosting with Postgres

- **Snapshots, not a rewrite.** Free hosts have no permanent disk. Porting 20+ tables of SQLite queries would touch the whole app, so `cloud.py` stores each person's database as one compressed snapshot in Postgres and the app keeps working on local files.
- **Nothing newer is overwritten.** Each save names the version it was based on. A stale copy (two app instances during a deploy) is refused and downloaded again.
- **A failed download is an error, not an empty start**, because an empty database could be saved over real progress.
- **Log-ins** are stored by a hash of the browser's session id and restored after a restart.
- On Render the app refuses to start without `DATABASE_URL`.

## Reuse contracts (decided up front to avoid duplication)

- One `render_fretboard(chord)` function — used by Chord Library, Switching Trainer, and Song Mode.
- One `pluck(frequency)` / chord-synthesis function — used everywhere audio plays.
- Content (chords / patterns / songs) lives in `src/koa/data/` as plain data, never hardcoded inside UI components.
- ML lives in `src/koa/ml/` as plain functions from day one, wired into the UI only when its phase arrives.

## Working agreement

- Build incrementally; after each phase, stop and summarize what was built + tested + what's left.
- Tests written alongside features (core logic, edge cases, one integration check per major feature).
- Ask before scope-expanding beyond the current phase.
- Commits: conventional, one meaningful change each, no AI attribution anywhere.
