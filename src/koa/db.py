"""SQLite persistence for user progress.

Phase 1 only needs "which chords are marked learned", but the schema is the
seed of the wider UserProgress model (switch speeds, scores, streak) added in
later phases. One SQLite file, no server to run.
"""

import json
import os
import sqlite3
from collections.abc import Callable
from pathlib import Path

_DEFAULT_PATH = Path(__file__).resolve().parents[2] / "koa.db"

# With accounts switched on, each signed-in person has their own database file.
# The app installs a resolver that returns the current person's path; every
# function below goes through db_path(), so none of them need to know about users.
_resolver: Callable[[], Path] | None = None


def set_path_resolver(resolver: Callable[[], Path] | None) -> None:
    global _resolver
    _resolver = resolver


def db_path() -> Path:
    if "KOA_DB_PATH" in os.environ:
        return Path(os.environ["KOA_DB_PATH"])
    if _resolver is not None:
        return _resolver()
    return _DEFAULT_PATH


def _connect(path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: Path | None = None) -> None:
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS learned_chords (
                chord_id   TEXT PRIMARY KEY,
                learned_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS switch_scores (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                drill_key        TEXT NOT NULL,
                switches         INTEGER NOT NULL,
                duration_seconds REAL NOT NULL,
                recorded_at      TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS arcade_scores (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern_id  TEXT NOT NULL,
                score       INTEGER NOT NULL,
                max_combo   INTEGER NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS songs_completed (
                song_id      TEXT PRIMARY KEY,
                completed_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS composed_songs (
                id         TEXT PRIMARY KEY,
                data       TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notation_progress (
                track TEXT PRIMARY KEY,
                level INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS xp_events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                source     TEXT NOT NULL,
                amount     INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS streak (
                id        INTEGER PRIMARY KEY CHECK (id = 1),
                current   INTEGER NOT NULL,
                last_date TEXT
            )
            """
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS awarded_badges (badge_id TEXT PRIMARY KEY)"
        )
        # A plan stores its generated days (JSON) so content edits never move
        # lessons under someone mid-plan. Only one plan is active at a time.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS plans (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                kind       TEXT NOT NULL,
                title      TEXT NOT NULL,
                start_date TEXT NOT NULL,
                data       TEXT NOT NULL,
                active     INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        # Practice history the personal models learn from (see koa.ml).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS practice_events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                item       TEXT NOT NULL,
                outcome    REAL NOT NULL,
                source     TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        # 12-bin chroma features of the learner's own recordings (never raw audio).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ear_samples (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                chord      TEXT NOT NULL,
                chroma     TEXT NOT NULL,
                predicted  TEXT,
                confidence REAL,
                source     TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS drop_scores (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                chart_id    TEXT NOT NULL,
                chart_key   TEXT NOT NULL,
                mode        TEXT NOT NULL,
                pattern_id  TEXT NOT NULL,
                bpm         INTEGER NOT NULL,
                score       INTEGER NOT NULL,
                max_combo   INTEGER NOT NULL,
                hits        INTEGER NOT NULL,
                notes       INTEGER NOT NULL,
                changes     INTEGER NOT NULL,
                changes_hit INTEGER NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        # Columns added after the first release; older databases get them here.
        _add_missing_columns(conn, "arcade_scores", {"bpm": "INTEGER", "hits": "INTEGER", "notes": "INTEGER"})
        _add_missing_columns(conn, "switch_scores", {"bpm": "INTEGER"})
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS plan_tasks (
                plan_id INTEGER NOT NULL,
                day     INTEGER NOT NULL,
                task    INTEGER NOT NULL,
                done_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (plan_id, day, task)
            )
            """
        )
        # Game layer: 🍃 leaves ledger, owned items, small key/value state
        # (equipped outfit, streak freezes), each day's quests, stars celebrated.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS leaf_events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                source     TEXT NOT NULL,
                amount     INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inventory (
                item_id     TEXT PRIMARY KEY,
                acquired_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute("CREATE TABLE IF NOT EXISTS game_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS daily_quests (day TEXT PRIMARY KEY, data TEXT NOT NULL)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quest_claims (
                day        TEXT NOT NULL,
                quest_id   TEXT NOT NULL,
                claimed_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (day, quest_id)
            )
            """
        )
        conn.execute("CREATE TABLE IF NOT EXISTS star_awards (item TEXT PRIMARY KEY, stars INTEGER NOT NULL)")


def _add_missing_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, sql_type in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")


def mark_learned(chord_id: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO learned_chords (chord_id) VALUES (?)", (chord_id,)
        )


def unmark_learned(chord_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM learned_chords WHERE chord_id = ?", (chord_id,))


def is_learned(chord_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM learned_chords WHERE chord_id = ?", (chord_id,)
        ).fetchone()
        return row is not None


def get_learned() -> set[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT chord_id FROM learned_chords").fetchall()
        return {row["chord_id"] for row in rows}


def record_switch_score(
    drill_key: str, switches: int, duration_seconds: float, bpm: int | None = None
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO switch_scores (drill_key, switches, duration_seconds, bpm) VALUES (?, ?, ?, ?)",
            (drill_key, switches, duration_seconds, bpm),
        )


def get_switch_sessions(drill_key: str | None = None) -> list[dict]:
    """Every switch drill session, oldest first (optionally for one drill)."""
    sql = "SELECT drill_key, switches, duration_seconds, bpm, recorded_at FROM switch_scores"
    args: tuple = ()
    if drill_key is not None:
        sql += " WHERE drill_key = ?"
        args = (drill_key,)
    with _connect() as conn:
        rows = conn.execute(sql + " ORDER BY id", args).fetchall()
        return [dict(row) for row in rows]


def get_switch_best(drill_key: str) -> int | None:
    """Best clean-switch count recorded for a drill, or None if never attempted."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT MAX(switches) AS best FROM switch_scores WHERE drill_key = ?", (drill_key,)
        ).fetchone()
        return row["best"] if row and row["best"] is not None else None


def get_switch_history(drill_key: str, limit: int = 20) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT switches, duration_seconds, recorded_at
            FROM switch_scores WHERE drill_key = ?
            ORDER BY recorded_at DESC LIMIT ?
            """,
            (drill_key, limit),
        ).fetchall()
        return [dict(row) for row in rows]


def get_switch_bests() -> dict[str, int]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT drill_key, MAX(switches) AS best FROM switch_scores GROUP BY drill_key"
        ).fetchall()
        return {row["drill_key"]: row["best"] for row in rows}


def record_arcade_score(
    pattern_id: str,
    score: int,
    max_combo: int,
    bpm: int | None = None,
    hits: int | None = None,
    notes: int | None = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO arcade_scores (pattern_id, score, max_combo, bpm, hits, notes) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (pattern_id, score, max_combo, bpm, hits, notes),
        )


def get_arcade_sessions(pattern_id: str | None = None) -> list[dict]:
    """Arcade rounds that recorded tempo and hit counts, oldest first."""
    sql = ("SELECT pattern_id, bpm, hits, notes, recorded_at FROM arcade_scores "
           "WHERE bpm IS NOT NULL AND notes > 0")
    args: tuple = ()
    if pattern_id is not None:
        sql += " AND pattern_id = ?"
        args = (pattern_id,)
    with _connect() as conn:
        rows = conn.execute(sql + " ORDER BY id", args).fetchall()
        return [dict(row) for row in rows]


def get_arcade_best(pattern_id: str) -> int | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT MAX(score) AS best FROM arcade_scores WHERE pattern_id = ?", (pattern_id,)
        ).fetchone()
        return row["best"] if row and row["best"] is not None else None


def get_arcade_bests() -> dict[str, int]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT pattern_id, MAX(score) AS best FROM arcade_scores GROUP BY pattern_id"
        ).fetchall()
        return {row["pattern_id"]: row["best"] for row in rows}


def mark_song_completed(song_id: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO songs_completed (song_id) VALUES (?)", (song_id,)
        )


def get_completed_songs() -> set[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT song_id FROM songs_completed").fetchall()
        return {row["song_id"] for row in rows}


def save_composed_song(song: dict) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO composed_songs (id, data) VALUES (?, ?)",
            (song["id"], json.dumps(song)),
        )


def get_composed_songs() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT data FROM composed_songs ORDER BY created_at"
        ).fetchall()
        return [json.loads(row["data"]) for row in rows]


def get_composed_song(song_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT data FROM composed_songs WHERE id = ?", (song_id,)
        ).fetchone()
        return json.loads(row["data"]) if row else None


def delete_composed_song(song_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM composed_songs WHERE id = ?", (song_id,))


def set_notation_level(track: str, level: int) -> None:
    """Record a track's reached level, never lowering an existing higher one."""
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO notation_progress (track, level) VALUES (?, ?)
            ON CONFLICT(track) DO UPDATE SET level = MAX(level, excluded.level)
            """,
            (track, level),
        )


def get_notation_progress() -> dict[str, int]:
    with _connect() as conn:
        rows = conn.execute("SELECT track, level FROM notation_progress").fetchall()
        return {row["track"]: row["level"] for row in rows}


def add_xp(source: str, amount: int) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO xp_events (source, amount) VALUES (?, ?)", (source, amount)
        )


def get_total_xp() -> int:
    with _connect() as conn:
        row = conn.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM xp_events").fetchone()
        return row["total"]


def set_streak(current: int, last_date: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO streak (id, current, last_date) VALUES (1, ?, ?)",
            (current, last_date),
        )


def get_streak() -> dict:
    with _connect() as conn:
        row = conn.execute("SELECT current, last_date FROM streak WHERE id = 1").fetchone()
        if row is None:
            return {"current": 0, "last_date": None}
        return {"current": row["current"], "last_date": row["last_date"]}


def get_awarded_badges() -> set[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT badge_id FROM awarded_badges").fetchall()
        return {row["badge_id"] for row in rows}


def add_awarded_badges(badge_ids) -> None:
    with _connect() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO awarded_badges (badge_id) VALUES (?)",
            [(bid,) for bid in badge_ids],
        )


def _plan_row(row: sqlite3.Row) -> dict:
    data = json.loads(row["data"])
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "start_date": row["start_date"],
        "active": bool(row["active"]),
        "created_at": row["created_at"],
        "worlds": data["worlds"],
        "days": data["days"],
    }


def create_plan(kind: str, title: str, start_date: str, worlds: list, days: list) -> int:
    """Store a new plan and make it the active one."""
    with _connect() as conn:
        conn.execute("UPDATE plans SET active = 0")
        cur = conn.execute(
            "INSERT INTO plans (kind, title, start_date, data, active) VALUES (?, ?, ?, ?, 1)",
            (kind, title, start_date, json.dumps({"worlds": worlds, "days": days})),
        )
        return cur.lastrowid


def get_plan(plan_id: int) -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
        return _plan_row(row) if row else None


def get_active_plan() -> dict | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM plans WHERE active = 1").fetchone()
        return _plan_row(row) if row else None


def get_plans() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM plans ORDER BY id DESC").fetchall()
        return [_plan_row(row) for row in rows]


def set_active_plan(plan_id: int) -> None:
    with _connect() as conn:
        conn.execute("UPDATE plans SET active = (id = ?)", (plan_id,))


def set_plan_start(plan_id: int, start_date: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE plans SET start_date = ? WHERE id = ?", (start_date, plan_id))


def delete_plan(plan_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM plan_tasks WHERE plan_id = ?", (plan_id,))
        conn.execute("DELETE FROM plans WHERE id = ?", (plan_id,))


def set_task_done(plan_id: int, day: int, task: int, done: bool = True) -> None:
    with _connect() as conn:
        if done:
            conn.execute(
                "INSERT OR IGNORE INTO plan_tasks (plan_id, day, task) VALUES (?, ?, ?)",
                (plan_id, day, task),
            )
        else:
            conn.execute(
                "DELETE FROM plan_tasks WHERE plan_id = ? AND day = ? AND task = ?",
                (plan_id, day, task),
            )


def get_done_tasks(plan_id: int) -> set[tuple[int, int]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT day, task FROM plan_tasks WHERE plan_id = ?", (plan_id,)
        ).fetchall()
        return {(row["day"], row["task"]) for row in rows}


def get_task_times(plan_id: int) -> dict[tuple[int, int], str]:
    """When each finished task was ticked (UTC, SQLite datetime format)."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT day, task, done_at FROM plan_tasks WHERE plan_id = ?", (plan_id,)
        ).fetchall()
        return {(row["day"], row["task"]): row["done_at"] for row in rows}


def log_event(item: str, outcome: float, source: str) -> None:
    """One practice observation: ``item`` (e.g. ``chord:F``) scored 0..1."""
    with _connect() as conn:
        conn.execute(
            "INSERT INTO practice_events (item, outcome, source) VALUES (?, ?, ?)",
            (item, float(max(0.0, min(1.0, outcome))), source),
        )


def get_events() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT item, outcome, source, created_at FROM practice_events ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]


def add_ear_sample(chord: str, chroma, predicted: str | None, confidence: float | None,
                   source: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO ear_samples (chord, chroma, predicted, confidence, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (chord, json.dumps([round(float(v), 6) for v in chroma]), predicted, confidence, source),
        )


def get_ear_samples(source: str | None = None) -> list[dict]:
    sql = "SELECT chord, chroma, predicted, confidence, source, created_at FROM ear_samples"
    args: tuple = ()
    if source is not None:
        sql += " WHERE source = ?"
        args = (source,)
    with _connect() as conn:
        rows = conn.execute(sql + " ORDER BY id", args).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["chroma"] = json.loads(item["chroma"])
            out.append(item)
        return out


def delete_ear_samples(source: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM ear_samples WHERE source = ?", (source,))


def delete_last_ear_sample(source: str) -> None:
    with _connect() as conn:
        conn.execute(
            "DELETE FROM ear_samples WHERE id = "
            "(SELECT MAX(id) FROM ear_samples WHERE source = ?)",
            (source,),
        )


def record_drop_score(chart_id: str, chart_key: str, mode: str, pattern_id: str, bpm: int,
                      result: dict) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO drop_scores (chart_id, chart_key, mode, pattern_id, bpm, score, max_combo, "
            "hits, notes, changes, changes_hit) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (chart_id, chart_key, mode, pattern_id, int(bpm), result["score"], result["max_combo"],
             result["hits"], result["notes"], result["changes"], result["changes_hit"]),
        )


def get_drop_best(chart_key: str, mode: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT score, hits, notes FROM drop_scores WHERE chart_key = ? AND mode = ? "
            "ORDER BY score DESC LIMIT 1",
            (chart_key, mode),
        ).fetchone()
        return dict(row) if row else None


def get_drop_sessions() -> list[dict]:
    """Chord Drop rounds, oldest first (same shape the tempo model uses for arcade rounds)."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT chart_id, mode, pattern_id, bpm, hits, notes, recorded_at FROM drop_scores "
            "WHERE notes > 0 ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]


# --------------------------------------------------------------------------- #
# Game layer
# --------------------------------------------------------------------------- #
def add_leaves(source: str, amount: int) -> None:
    with _connect() as conn:
        conn.execute("INSERT INTO leaf_events (source, amount) VALUES (?, ?)", (source, int(amount)))


def get_leaves() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COALESCE(SUM(amount), 0) AS t FROM leaf_events").fetchone()["t"]


def add_item(item_id: str) -> None:
    with _connect() as conn:
        conn.execute("INSERT OR IGNORE INTO inventory (item_id) VALUES (?)", (item_id,))


def get_items() -> set[str]:
    with _connect() as conn:
        return {row["item_id"] for row in conn.execute("SELECT item_id FROM inventory")}


def get_state(key: str, default=None):
    with _connect() as conn:
        row = conn.execute("SELECT value FROM game_state WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default


def set_state(key: str, value) -> None:
    with _connect() as conn:
        conn.execute("INSERT OR REPLACE INTO game_state (key, value) VALUES (?, ?)",
                     (key, json.dumps(value)))


def get_daily_quests(day: str) -> list[dict] | None:
    with _connect() as conn:
        row = conn.execute("SELECT data FROM daily_quests WHERE day = ?", (day,)).fetchone()
        return json.loads(row["data"]) if row else None


def save_daily_quests(day: str, quests: list[dict]) -> None:
    with _connect() as conn:
        conn.execute("INSERT OR IGNORE INTO daily_quests (day, data) VALUES (?, ?)",
                     (day, json.dumps(quests)))


def claim_quest(day: str, quest_id: str) -> bool:
    """Record a claim; False if it was already claimed (so rewards never pay twice)."""
    with _connect() as conn:
        cur = conn.execute("INSERT OR IGNORE INTO quest_claims (day, quest_id) VALUES (?, ?)",
                           (day, quest_id))
        return cur.rowcount == 1


def get_quest_claims(day: str) -> set[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT quest_id FROM quest_claims WHERE day = ?", (day,)).fetchall()
        return {row["quest_id"] for row in rows}


def get_star_awards() -> dict[str, int]:
    with _connect() as conn:
        return {row["item"]: row["stars"] for row in conn.execute("SELECT item, stars FROM star_awards")}


def set_star_awards(stars: dict[str, int]) -> None:
    with _connect() as conn:
        conn.executemany("INSERT OR REPLACE INTO star_awards (item, stars) VALUES (?, ?)",
                         list(stars.items()))


def get_xp_events_since(since_utc: str) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("SELECT source, amount, created_at FROM xp_events WHERE created_at >= ?",
                            (since_utc,)).fetchall()
        return [dict(row) for row in rows]


# --- backup & restore ---------------------------------------------------------
# A backup is a copy of the whole SQLite file, so it carries every table:
# chords, scores, plans, XP, leaves, outfits, quests and ear recordings.

BACKUP_EXT = ".ukoala"
_SQLITE_MAGIC = b"SQLite format 3\x00"
_REQUIRED_TABLES = {"learned_chords", "xp_events"}
_KEEP_SAFETY_COPIES = 3


class BackupError(ValueError):
    """The uploaded file isn't a usable Ukoala backup."""


def _summary(conn: sqlite3.Connection) -> dict:
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    def scalar(sql: str, table: str) -> int:
        return (conn.execute(sql).fetchone()[0] or 0) if table in tables else 0

    made_at = None
    if "game_state" in tables:
        row = conn.execute("SELECT value FROM game_state WHERE key = 'backup_made_at'").fetchone()
        made_at = json.loads(row[0]) if row else None
    return {
        "xp": scalar("SELECT SUM(amount) FROM xp_events", "xp_events"),
        "leaves": scalar("SELECT SUM(amount) FROM leaf_events", "leaf_events"),
        "chords": scalar("SELECT COUNT(*) FROM learned_chords", "learned_chords"),
        "songs": scalar("SELECT COUNT(*) FROM songs_completed", "songs_completed"),
        "plans": scalar("SELECT COUNT(*) FROM plans", "plans"),
        "sessions": scalar("SELECT COUNT(*) FROM practice_events", "practice_events"),
        "made_at": made_at,
    }


def progress_summary() -> dict:
    """Headline numbers for the live progress (same shape as a backup's summary)."""
    conn = _connect()
    try:
        return _summary(conn)
    finally:
        conn.close()


def export_backup(made_at: str) -> bytes:
    """Return the whole progress database as bytes, stamped with when it was made."""
    live = _connect()
    mem = sqlite3.connect(":memory:")
    try:
        live.backup(mem)
        mem.execute("INSERT OR REPLACE INTO game_state (key, value) VALUES ('backup_made_at', ?)",
                    (json.dumps(made_at),))
        mem.commit()
        return mem.serialize()
    finally:
        mem.close()
        live.close()


def _open_backup(data: bytes) -> sqlite3.Connection:
    if not data.startswith(_SQLITE_MAGIC):
        raise BackupError("That file isn't a Ukoala backup.")
    mem = sqlite3.connect(":memory:")
    try:
        mem.deserialize(data)
        if mem.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise BackupError("That backup file is damaged.")
        tables = {r[0] for r in mem.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError as exc:
        mem.close()
        raise BackupError("That backup file is damaged.") from exc
    except BackupError:
        mem.close()
        raise
    if not _REQUIRED_TABLES <= tables:
        mem.close()
        raise BackupError("That file isn't a Ukoala backup.")
    return mem


def inspect_backup(data: bytes) -> dict:
    """Check a backup and return its summary, without touching the live progress."""
    mem = _open_backup(data)
    try:
        return _summary(mem)
    finally:
        mem.close()


def _prune_safety_copies(live_path: Path) -> None:
    copies = sorted(live_path.parent.glob(live_path.name + ".before-restore-*"))
    for old in copies[:-_KEEP_SAFETY_COPIES]:
        old.unlink(missing_ok=True)


def _tables(conn: sqlite3.Connection, schema: str = "main") -> set[str]:
    return {r[0] for r in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")
            if not r[0].startswith("sqlite_")}


def _columns(conn: sqlite3.Connection, table: str, schema: str = "main") -> list[str]:
    return [r[1] for r in conn.execute(f'PRAGMA {schema}.table_info("{table}")')]


def restore_backup(data: bytes, stamp: str) -> Path:
    """Replace the live progress with a backup.

    Rows are copied table by table into a freshly created database rather than
    using the uploaded file directly, so only known tables and columns come
    across (no triggers or views from the file), and an older backup ends up
    with the current schema. The current progress is copied to
    ``<db>.before-restore-<stamp>`` first (the newest three are kept), so a
    wrong restore can be undone. Returns that path.
    """
    _open_backup(data).close()  # validate before touching anything
    live_path = db_path()
    live_path.parent.mkdir(parents=True, exist_ok=True)
    upload = live_path.with_name(f"{live_path.name}.upload-{stamp}")
    fresh = live_path.with_name(f"{live_path.name}.restoring-{stamp}")
    safety = live_path.with_name(f"{live_path.name}.before-restore-{stamp}")
    try:
        upload.write_bytes(data)
        fresh.unlink(missing_ok=True)
        init_db(fresh)
        conn = sqlite3.connect(fresh)
        try:
            conn.execute("ATTACH DATABASE ? AS b", (str(upload),))
            for table in sorted(_tables(conn) & _tables(conn, "b")):
                keep = [c for c in _columns(conn, table) if c in set(_columns(conn, table, "b"))]
                if keep:
                    cols = ", ".join(f'"{c}"' for c in keep)
                    conn.execute(f'INSERT OR REPLACE INTO main."{table}" ({cols}) SELECT {cols} FROM b."{table}"')
            conn.execute("DELETE FROM main.game_state WHERE key = 'backup_made_at'")
            conn.commit()
            conn.execute("DETACH DATABASE b")
        except sqlite3.DatabaseError as exc:
            raise BackupError("That backup file is damaged.") from exc
        finally:
            conn.close()
        if live_path.exists():
            live = sqlite3.connect(live_path)
            dest = sqlite3.connect(safety)
            try:
                live.backup(dest)
            finally:
                dest.close()
                live.close()
        os.replace(fresh, live_path)
    finally:
        upload.unlink(missing_ok=True)
        fresh.unlink(missing_ok=True)
    _prune_safety_copies(live_path)
    return safety
