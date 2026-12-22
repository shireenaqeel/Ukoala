# Ukoala — Ukulele Learning App

A free, focused, step-by-step web app that teaches ukulele from zero: chords → switching cleanly between them → strumming in rhythm → playing real songs → writing your own. A game layer (scores, streaks, XP) makes practice feel like progress rather than homework.

**Platform:** web app only (responsive desktop + mobile browser). Built as a single Python process — no separate frontend build step.

## Tech Stack

- **NiceGUI** — pure-Python UI + backend (FastAPI + Vue under the hood, but no JS/Vue written by hand)
- **SQLite** — local user-progress storage (chords learned, switch speeds, scores, streak)
- **numpy** — server-side audio synthesis (plucked-tone chords, metronome)
- **scikit-learn + numpy** — the personal ML models (chord classifier, tempo model, learning curves, half-life-regression memory model); audio features are a pure-numpy FFT chroma

## Project Structure

```
src/koa/
  app.py        # NiceGUI app entry + page routing
  lessons.py    # lesson-plan builder (30/45-day courses, song quests) + plan progress
  data/         # content layer: chords, strumming patterns, songs, curriculum (data, not UI)
  drop.py       # Chord Drop charts + server-side scoring
  gamification.py, stars.py, quests.py, shop.py  # game layer: XP/ranks, stars, quests, leaves + Koala's Den
  pages/        # UI: one module per page; art.py = illustration set, theme.py = design tokens
  static/       # chord_drop.js — the canvas game (runs in the browser)
  audio/        # pluck/metronome synthesis
  ml/           # personal models (tempo, learning curve, memory/HLR, chord recogniser) + glue
run.py          # launcher
tests/          # pytest suite (tests/js: Node tests for the game's browser helpers)
docs/           # design notes and the build plan
```

The content layer (chords/patterns/songs) is kept separate from the UI so adding content later is trivial. One fretboard renderer and one audio-pluck function are reused across all modules.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate       # Windows
pip install -r requirements.txt
```

## Run

```bash
python run.py
```

Then open the URL NiceGUI prints (default http://localhost:8080). Run like this, it's a single-user app with no log-in, and progress is saved in `koa.db`.

### Run with accounts (how the hosted version runs)

```bash
KOA_ACCOUNTS=1 KOA_STORAGE_SECRET=$(openssl rand -hex 32) KOA_HTTPS_ONLY=0 python run.py
```

With `KOA_ACCOUNTS=1`, visitors sign up with a username and password, and each person's progress is a separate SQLite file under `data/users/` (`KOA_DATA_DIR` changes the folder). `KOA_STORAGE_SECRET` signs the log-in cookie. `KOA_HTTPS_ONLY=0` allows the cookie over plain http for local testing; leave it unset in production.

## Deploy (Render + Neon, free)

[Render](https://render.com) runs the Docker image and [Neon](https://neon.com) stores accounts, progress and log-ins in Postgres. Render's free plan wipes its disk whenever the app sleeps, so with `DATABASE_URL` set the SQLite files are only working copies: they are downloaded when needed and uploaded a few seconds after each change ([`src/koa/cloud.py`](src/koa/cloud.py)).

1. Create a Neon project in the Singapore region and copy its connection string.
2. In Render, choose **New > Blueprint** and pick this repository. It reads `render.yaml`.
3. Paste the connection string as `DATABASE_URL` when asked. Never commit it.

The app sleeps after 15 minutes without visitors, and the next visit takes about a minute. A sudden crash can lose the last few seconds of practice.

## Deploy (Fly.io)

The app ships as a Docker image (`Dockerfile`) and runs on [Fly.io](https://fly.io) with one small machine and a 1 GB volume mounted at `/data`. Accounts, everyone's progress and log-in sessions live on that volume. `fly.toml` holds the settings.

```bash
fly auth login
fly apps create <app-name>                 # once; match `app` in fly.toml
fly volumes create ukoala_data --region sin --size 1 --app <app-name>   # once
fly secrets set KOA_STORAGE_SECRET=$(openssl rand -hex 32) --app <app-name>   # once
fly deploy
```

- Keep it to **one machine**: progress is SQLite on a single volume. Fly takes daily volume snapshots (five kept).
- The machine stops when nobody is using it and starts again on the next visit (a few seconds' wait), which keeps the cost low.
- Changing `KOA_STORAGE_SECRET` logs everyone out but keeps all progress.

## Tests

```bash
pytest
```

The Postgres tests are skipped unless `KOA_TEST_DATABASE_URL` points to a throwaway database (they empty its tables).

## Status

**MVP complete (Phases 1–3).**

- **Journey (lesson plans)** — follow a daily plan instead of picking trainers yourself. Choose a **30-day** beginner path, a **45-day** version with a practice day after roughly every two lessons, or a **song quest** ("learn *Riptide* in 7 days"). Each day is a level on a 2D world map (four themed worlds, a winding path, the koala standing on today's level). A day is a short list of tasks; each task deep-links into the right trainer with the chords, pattern and tempo already set. Ticking every task clears the level, awards XP and unlocks the next day. Missed days don't break anything — the plan waits, and it can be rescheduled to start from today. Song quests teach only the chords you don't know yet, drill the song's own chord changes, then raise the play-along tempo each day until performance day at full speed.
- **Smart Journey (personal ML)** — four models learn from your own practice ([`docs/ml.md`](docs/ml.md)):
  - a Bayesian logistic-regression **tempo model** that sets each lesson's tempo to where you'll hit about 80%;
  - a power-law **learning curve** for chord switching that sets personal targets and forecasts progress;
  - a **half-life-regression memory model** (Settles & Meeder, 2016) that picks a daily "Coach's pick" review of whatever is fading;
  - a **chord recogniser personalised to your ukulele** through a short calibration, which reports cross-validated accuracy on your real recordings.

  Drill and arcade results tick Journey tasks off automatically, and "learn a chord" tasks can be checked by playing the chord into the mic. An insights panel shows what each model currently believes.
- **Chord Library** — 12 chords rendered from data on a realistic wooden neck (`render_wood_fretboard`) or as simple diagrams (`render_fretboard`), each playable via server-synthesized audio (`koa.audio.synth`) and markable as "learned", persisted to SQLite across reloads.
- **Chord Switching Trainer** — metronome (adjustable tempo + click), timed switch test over preset beginner pairs / 3- and 4-chord loops (or any custom pair), counts clean switches via tap or spacebar, and tracks the best switch count per drill across sessions.
- **Strumming Pattern Trainer** — six named patterns shown as a down/up/rest beat grid, play-along at adjustable tempo with the current beat highlighted and the chosen chord strummed on each stroke.
- **Chord Drop** — a falling-chords rhythm game. Eucalyptus leaves (one per strum) travel along a 3D ukulele neck in a down-strum lane and an up-strum lane, over coloured bands showing which chord to hold. Your koala plays beside it. A "3D view" switch brings back the flat game. NOW/NEXT chord diagrams count down the beats to each change. Play any song (easy/normal/hard) or chord loop. **Tap mode** uses keys or touch. **Play-my-uke mode** listens to your real ukulele: it detects each strum's timing and checks each chord with your personalised recogniser. A **Demo** plays the round so you can hear it first, and **Calibrate timing** corrects for keyboard or mic delay. The browser only reports tap times; the server re-scores them with the same engine as the Strum Arcade. Rounds feed the tempo and memory models, and each Journey world ends with a Chord Drop boss level that ticks itself off when you hit the target.
- **Strum Arcade** — a scored rhythm game over any pattern: tap in time with each stroke (Space or button), judged Perfect/Good/Miss with a combo multiplier and per-pattern high scores.
- **Song Mode** — play a real song end to end: lyrics and chord changes scroll in time with the tempo, the current line is highlighted, and the current chord's diagram shows on the side. Ships public-domain songs with full lyrics plus copyrighted starters as chord-chart-only (progression + link out, no verbatim lyrics). Completed songs are tracked.
- **Song Composer** — build a chord progression (add/reorder/remove), add optional lyrics in a ChordPro-style format (`[C]Twinkle [F]little`), preview it, and save. Composed songs are stored and play back in the same Song Mode player as curated ones, listed as "My songs", and can be deleted or exported as a text chord chart.
- **Notation Reading Track** — an optional skill track with three progressive sub-tracks (rhythm durations → treble-staff notes → 4-line ukulele tab), each a short multiple-choice drill session with SVG-rendered prompts, instant feedback, and per-track level progress. Kept separate from the chord/song path.
- **Gamification** — every practice action awards XP; XP drives levels with rank titles (Gum-Leaf Sprout → Ukulele Legend), a daily practice streak, and unlockable badges (chords learned, switch/arcade milestones, songs, streaks, Journey and Chord Drop). Rewards come with toasts, confetti and a short chime.
- **The game layer** — the whole app plays as one game:
  - **Leaves**, a currency earned with every bit of XP and as bonuses for levelling up, badges, stars and quests.
  - **Mastery stars**: up to three per song, strum pattern and chord, with a "next star" hint on each (e.g. "90% at full tempo, or 85% on your real uke"). Stars appear on song cards and Chord Drop results.
  - **Daily quests**: three a day. One comes from the memory model (whatever you're forgetting), one rotates through the app's games, and one is a stretch goal (today's Journey day, or an XP target). Claim them on Home for leaves, and claim all three to open a treasure chest.
  - **Koala's Den** (`/den`): spend leaves on hats, glasses, ukulele colours and Chord Drop scenes. Some are locked behind levels, badges or stars. Your koala wears its outfit everywhere, including inside Chord Drop.
  - **Streak freezes** cover a missed day automatically.
  - Header chips show level, streak, quests, leaves and stars, and update live.
- **Progress Dashboard** — level/XP/streak and badges, chords learned, best switch speeds per drill, arcade high scores, songs completed, notation levels, and available patterns, all populated from real stored data.
- **Accounts (hosted version)** — sign up with a username and password (no email needed); every person's progress is a separate database file, so nobody can see or change anyone else's. Passwords are hashed with scrypt and a per-account salt. Repeated wrong passwords lock that username for 10 minutes, and sign-ups are rate-limited per address. The account page can change the password, log out, or permanently delete the account and its progress. Signed-out visitors are sent to the log-in page and then on to the page they asked for. There's no password reset by email, so the backup button is the safety net.
- **Your progress is saved automatically.** Every action is written straight to `koa.db` in the project folder (or the path in `KOA_DB_PATH`), so closing the tab or restarting the app loses nothing. The file is git-ignored, so it is never pushed. **Back up / restore** on the Progress page downloads the whole database as one `.ukoala` file and loads it back on any computer. Before restoring, it shows the backup next to your current progress and saves a safety copy (`koa.db.before-restore-<time>`, newest three kept). It rejects files that aren't Ukoala backups or are damaged. Backups from older versions gain any newer tables when restored.
- **Coach (adaptive)** — a rule-based recommender (`koa.ml.adaptive`) over your progress: the next chord that unlocks the most songs, your weakest switch drills (deep-linked into the trainer), songs you can play now, and songs one chord away.
- **Ear Trainer (mic ML)** — play a chord on a real ukulele and the app listens: the browser records a short clip, the server extracts a 12-bin chroma feature (pure numpy FFT), and a classifier trained on synthetic chroma from the app's own synth predicts the chord and compares it to your target. Uses scikit-learn when available, with a numpy nearest-centroid fallback.

- **Look and feel** — a hand-drawn illustration set replaces emoji across the app. About 60 flat two-tone SVG objects (gum leaves, scrolls, chests, medals, map props, trainer icons) share one muted palette (slate, eucalyptus, honey, coral, plum on warm paper) and live in `koa/pages/art.py`. Theme tokens (colours, radii, shadows, Fraunces + Nunito type) are in `koa/pages/theme.py`. Home opens on a meadow that follows the time of day, with a live 3D koala under a gum tree; the same koala models your outfit in the Den (see `docs/koala3d.md`). Every page has an illustrated title tile. Badges are ribboned medals, rewards arrive as illustrated toasts, chord diagrams sit on a wooden fretboard with one colour per finger, and songs get generated cover art. The top bar groups trainers into Play and Practise menus and keeps live stat pills. On phones it becomes one scrolling row.

**All 16 phases complete.** 258 tests passing (including simulated-user checks of the Journey and its ML features, and the Chord Drop browser helpers via Node). Full plan and status in [`docs/build-plan.md`](docs/build-plan.md).
