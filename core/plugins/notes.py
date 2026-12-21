"""Notes and lists: "take a note ...", "add milk to my shopping list"."""
import re

from core import database
from core.registry import tool

with database._db() as _db:
    _db.execute(
        "CREATE TABLE IF NOT EXISTS notes ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, list_name TEXT, text TEXT, "
        "created TEXT DEFAULT CURRENT_TIMESTAMP)"
    )


def _list_name(name) -> str:
    """'my shopping list' -> 'shopping'. Empty -> 'notes'."""
    name = re.sub(r"^(?:my|the)\s+", "", str(name or "").strip().lower())
    name = re.sub(r"\s+list$", "", name).strip()
    return name or "notes"


@tool(
    description="Saves a note, or adds items to a named list such as a shopping list.",
    args='{"text": "milk", "list_name": "shopping"}',
    examples=[
        ("Add milk to my shopping list.", {"text": "milk", "list_name": "shopping"}),
        ("Take a note: submit the lab report on Friday.",
         {"text": "submit the lab report on Friday", "list_name": "notes"}),
    ],
    triggers=("note", "list", "write down", "jot"),
    patterns=[
        (r"^(?:please\s+)?(?:add|put)\s+(.+?)\s+(?:to|on|in)\s+(?:my\s+|the\s+)?(.+?)\s+list$",
         lambda m: {"text": m.group(1), "list_name": m.group(2)}),
        (r"^(?:please\s+)?(?:take|make|write|save|add)\s+(?:a\s+|another\s+)?note"
         r"(?:\s+(?:that|saying|of|to|about))?[\s:,]+(.+)$",
         lambda m: {"text": m.group(1)}),
        (r"^(?:please\s+)?note\s+(?:down|that|this down)[\s:,]+(.+)$",
         lambda m: {"text": m.group(1)}),
        (r"^(?:please\s+)?(?:write|jot|put)\s+down[\s:,]+(.+)$",
         lambda m: {"text": m.group(1)}),
    ],
)
def add_note(text: str, list_name: str = "notes") -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip(" ,.")
    if not text:
        return "What should I write down?"
    name = _list_name(list_name)
    if name == "notes":
        items = [text]
    else:                                   # "milk and eggs" -> two items
        items = [i.strip() for i in re.split(r"\s*,\s*|\s+and\s+", text) if i.strip()]
    with database._db() as db:
        db.executemany("INSERT INTO notes (list_name, text) VALUES (?, ?)",
                       [(name, item) for item in items])
    if name == "notes":
        return f"Note saved: {text}."
    return f"Added {', '.join(items)} to your {name} list."


@tool(
    description="Reads out the saved notes, or the items of a named list.",
    args='{"list_name": "shopping"}',
    triggers=("note", "list"),
    patterns=[
        (r"^(?:what(?:'s| is)\s+on|show|read|list)\s+(?:me\s+)?(?:my\s+|the\s+)(.+?)\s+list$",
         lambda m: {"list_name": m.group(1)}),
        (r"^(?:what(?:'s| are| is)|show|read|list|tell me)\s+(?:me\s+)?(?:all\s+)?(?:my\s+)?notes$",
         lambda m: {}),
    ],
)
def read_notes(list_name: str = "notes") -> str:
    name = _list_name(list_name)
    with database._db() as db:
        rows = db.execute("SELECT text FROM notes WHERE list_name = ? ORDER BY id", (name,)).fetchall()
    if not rows:
        return "You have no notes." if name == "notes" else f"Your {name} list is empty."
    items = "; ".join(r[0] for r in rows)
    if name == "notes":
        return f"You have {len(rows)} note{'s' if len(rows) != 1 else ''}: {items}."
    return f"Your {name} list has {len(rows)} item{'s' if len(rows) != 1 else ''}: {items}."


@tool(
    description="Removes one item from a named list.",
    args='{"text": "milk", "list_name": "shopping"}',
    triggers=("remove", "delete", "list"),
    patterns=[
        (r"^(?:please\s+)?(?:remove|delete|take)\s+(.+?)\s+from\s+(?:my\s+|the\s+)?(.+?)\s+list$",
         lambda m: {"text": m.group(1), "list_name": m.group(2)}),
    ],
)
def remove_note(text: str, list_name: str = "notes") -> str:
    name = _list_name(list_name)
    text = str(text or "").strip(" ,.").lower()
    if not text:
        return "Which item should I remove?"
    with database._db() as db:
        count = db.execute("DELETE FROM notes WHERE list_name = ? AND lower(text) LIKE ?",
                           (name, f"%{text}%")).rowcount
    if count:
        return f"Removed {text} from your {name} list."
    return f"I couldn't find {text} on your {name} list."


@tool(
    description="Deletes all notes, or everything on a named list.",
    args='{"list_name": "shopping"}',
    triggers=("clear", "delete", "empty", "erase"),
    patterns=[
        (r"^(?:please\s+)?(?:clear|delete|empty|erase)\s+(?:all\s+)?(?:my\s+|the\s+)?(?:(.+?)\s+)?(?:notes|list)$",
         lambda m: {"list_name": m.group(1) or "notes"}),
    ],
)
def clear_notes(list_name: str = "notes") -> str:
    name = _list_name(list_name)
    with database._db() as db:
        count = db.execute("DELETE FROM notes WHERE list_name = ?", (name,)).rowcount
    if not count:
        return "There was nothing to clear."
    return "Cleared your notes." if name == "notes" else f"Cleared your {name} list."