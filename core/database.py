"""SQLite storage: command history and the fast file index."""
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path.home() / ".ai_assistant" / "assistant.db"


@contextmanager
def _db():
    """Opens a short-lived connection (safe to use from any thread)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _db() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, "
            "created TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, name TEXT, is_dir INTEGER)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_files_name ON files(name)")
        db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")


# ---------- HISTORY ----------

def save_message(role: str, content: str):
    with _db() as db:
        db.execute("INSERT INTO history (role, content) VALUES (?, ?)", (role, content))


def load_recent_messages(limit: int = 8) -> list:
    with _db() as db:
        rows = db.execute(
            "SELECT role, content FROM history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


def clear_history():
    with _db() as db:
        db.execute("DELETE FROM history")


# ---------- FILE INDEX ----------

def _set_meta(db, key: str, value: str):
    db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))


def _get_meta(key: str):
    with _db() as db:
        row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def is_index_ready() -> bool:
    return _get_meta("ready") == "1"


def index_age_hours() -> float:
    stamp = _get_meta("indexed_at")
    return (time.time() - float(stamp)) / 3600 if stamp else 9999.0


def build_index(roots, skip_dirs):
    """Scans every root and rewrites the file table. Runs in a background thread.
    Rows are saved in batches, so even a huge drive does not fill the RAM."""
    with _db() as db:
        _set_meta(db, "ready", "0")        # searches use the slow fallback until we finish
        db.execute("DELETE FROM files")
    batch = []

    def flush():
        if batch:
            with _db() as db:
                db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?, ?)", batch)
            batch.clear()

    for root in roots:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in skip_dirs and not d.startswith(".")]
            for d in dirs:
                batch.append((os.path.join(dirpath, d), d.lower(), 1))
            for f in files:
                batch.append((os.path.join(dirpath, f), f.lower(), 0))
            if len(batch) >= 5000:
                flush()
    flush()
    with _db() as db:
        _set_meta(db, "ready", "1")
        _set_meta(db, "indexed_at", str(time.time()))


def search_index(words, folders_only: bool, limit: int = 30) -> list:
    """All words must appear in the name. Shorter names come first."""
    words = [re.sub(r"[%_]", "", w) for w in words if w]
    words = [w for w in words if w]
    if not words:
        return []
    clauses = " AND ".join(["name LIKE ?"] * len(words))
    params = [1 if folders_only else 0] + [f"%{w}%" for w in words] + [limit]
    with _db() as db:
        rows = db.execute(
            f"SELECT path FROM files WHERE is_dir = ? AND {clauses} "
            "ORDER BY length(name) LIMIT ?", params
        ).fetchall()
    return [r[0] for r in rows]

# ---------- SETTINGS ----------

def get_setting(key: str, default: str = "") -> str:
    value = _get_meta("setting_" + key)
    return default if value is None else value


def set_setting(key: str, value) -> None:
    with _db() as db:
        _set_meta(db, "setting_" + key, str(value))

def load_history_rows(limit: int = 200) -> list:
    """Returns (role, content, created) for the History page, oldest first."""
    with _db() as db:
        rows = db.execute(
            "SELECT role, content, created FROM history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return list(reversed(rows))        

init_db()