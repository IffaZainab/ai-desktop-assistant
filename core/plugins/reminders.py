"""Timers, alarms and reminders. They are saved in SQLite, so they survive a restart.

The controller calls pop_due() every second; whatever is due gets spoken."""
import re
import time
from datetime import datetime, timedelta

from core import database
from core.registry import tool

with database._db() as _db:
    _db.execute(
        "CREATE TABLE IF NOT EXISTS reminders ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, task TEXT, kind TEXT, "
        "due REAL, fired INTEGER DEFAULT 0)"
    )

# ---------- understanding numbers and times ----------

_ONES = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
         "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
         "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
         "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60}
_NUM_WORDS = "|".join(sorted([*_ONES, *_TENS], key=len, reverse=True))
_TENS_RE = re.compile(
    r"\b(" + "|".join(_TENS) + r")(?:[\s-]+(" + "|".join(k for k, v in _ONES.items() if v < 10) + r"))?\b"
)
_ONES_RE = re.compile(r"\b(" + "|".join(sorted(_ONES, key=len, reverse=True)) + r")\b")


def _digits(text: str) -> str:
    """'forty five minutes' -> '45 minutes' (Whisper sometimes writes numbers as words)."""
    text = _TENS_RE.sub(lambda m: str(_TENS[m.group(1)] + _ONES.get(m.group(2) or "", 0)), text)
    return _ONES_RE.sub(lambda m: str(_ONES[m.group(1)]), text)


_UNIT = r"(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)"
_SECONDS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400}


def parse_duration(text: str):
    """'10 minutes', 'half an hour', '2 hours 30 minutes' -> seconds (or None)."""
    text = _digits(text.lower())
    text = re.sub(r"\b(?:an?|1) hour and a half\b|\b1 and a half hours?\b", "90 minutes", text)
    text = re.sub(r"\bhalf an? hour\b", "30 minutes", text)
    total = 0.0
    for number, unit in re.findall(rf"\b(\d+(?:\.\d+)?|an?)[\s-]*({_UNIT})\b", text):
        total += (1 if number in ("a", "an") else float(number)) * _SECONDS[unit.rstrip("s")]
    return int(total) if total > 0 else None


def parse_when(text: str, now=None):
    """'in 10 minutes', 'at 5 pm', 'tomorrow at 9' -> datetime (or None)."""
    now = now or datetime.now()
    t = _digits(text.lower().replace(".", ""))
    has_clock = re.search(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|\bat\s+\d|\bnoon\b", t)
    if not has_clock:
        seconds = parse_duration(t)
        if seconds:
            return now + timedelta(seconds=seconds)
    tomorrow = "tomorrow" in t
    if "noon" in t:
        hour, minute, meridiem = 12, 0, "pm"
    else:
        m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", t)
        if m:
            hour, minute, meridiem = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        elif "evening" in t or "night" in t:
            hour, minute, meridiem = 7, 0, "pm"
        elif tomorrow:
            hour, minute, meridiem = 9, 0, "am"
        else:
            return None
    if hour > 24 or minute > 59 or (meridiem and not 1 <= hour <= 12):
        return None
    if meridiem:
        hours = [hour % 12 + (12 if meridiem == "pm" else 0)]
    elif hour > 12:
        hours = [hour % 24]
    else:                                   # "at 5": the next 5 o'clock, morning or evening
        hours = [hour % 12, hour % 12 + 12]
    for extra_days in ((1,) if tomorrow else (0, 1)):
        day = now + timedelta(days=extra_days)
        options = sorted(day.replace(hour=h, minute=minute, second=0, microsecond=0) for h in hours)
        options = [o for o in options if o > now]
        if options:
            return options[0]
    return None


_NUM = r"(?:\d+(?:\.\d+)?|an?|half an?|" + _NUM_WORDS + r")"
_CLOCK = r"(?:\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?|noon)"
TIME_RE = re.compile(
    rf"\b(?:tomorrow\s+)?(?:at|around)\s+{_CLOCK}"
    rf"|\bin\s+{_NUM}[\s-]*{_UNIT}(?:\s+and\s+(?:a\s+half|{_NUM}[\s-]*{_UNIT}))?"
    rf"|\btomorrow(?:\s+(?:morning|evening|night))?",
    re.IGNORECASE,
)


def _clean_task(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,.")
    return re.sub(r"^(?:to|about|that)\s+", "", text, flags=re.IGNORECASE)


def split_when(text: str):
    """'call Ammi at 5 pm' -> ('call Ammi', 'at 5 pm')."""
    m = TIME_RE.search(text)
    if not m:
        return _clean_task(text), ""
    return _clean_task(f"{text[:m.start()]} {text[m.end():]}"), m.group(0)


# ---------- saving and speaking ----------

def _duration_text(seconds) -> str:
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    if hours:
        parts.append(f"{hours} hour" + ("s" if hours != 1 else ""))
    if minutes:
        parts.append(f"{minutes} minute" + ("s" if minutes != 1 else ""))
    if secs and not hours:
        parts.append(f"{secs} second" + ("s" if secs != 1 else ""))
    return " ".join(parts) or "0 seconds"


def _when_text(due: datetime, now: datetime) -> str:
    clock = due.strftime("%I:%M %p").lstrip("0")
    if due.date() == now.date():
        return f"at {clock}"
    if due.date() == (now + timedelta(days=1)).date():
        return f"tomorrow at {clock}"
    return f"on {due.strftime('%A')} at {clock}"


def _save(task: str, kind: str, due_timestamp: float):
    with database._db() as db:
        db.execute("INSERT INTO reminders (task, kind, due) VALUES (?, ?, ?)",
                   (task, kind, due_timestamp))


def _pending() -> list:
    with database._db() as db:
        return db.execute(
            "SELECT id, task, kind, due FROM reminders WHERE fired = 0 ORDER BY due"
        ).fetchall()


def _message(task: str, kind: str, late: bool) -> str:
    if kind == "timer":
        text = f"Your timer for {task} is done."
    elif kind == "alarm":
        text = "Your alarm is ringing."
    else:
        text = "Reminder: " + re.sub(r"\bmy\b", "your", task, flags=re.IGNORECASE) + "."
    return ("I was off when this was due. " + text) if late else text


def pop_due() -> list:
    """Messages for everything that is due now (each one is returned only once)."""
    now = time.time()
    with database._db() as db:
        rows = db.execute(
            "SELECT id, task, kind, due FROM reminders WHERE fired = 0 AND due <= ? ORDER BY due",
            (now,),
        ).fetchall()
        for row in rows:
            db.execute("UPDATE reminders SET fired = 1 WHERE id = ?", (row[0],))
    return [_message(task, kind, now - due > 120) for _id, task, kind, due in rows]


# ---------- the tools ----------

_SET = r"^(?:please\s+)?(?:set|start|create|make)\s+"


@tool(
    description="Starts a countdown timer.",
    args='{"duration": "10 minutes"}',
    examples=[("Set a timer for 10 minutes.", {"duration": "10 minutes"})],
    triggers=("timer", "countdown", "minute", "second", "hour"),
    patterns=[
        (_SET + r"(?:a\s+|an\s+)?timer\s+(?:for|of)\s+(.+)$", lambda m: {"duration": m.group(1)}),
        (_SET + r"(?:a\s+|an\s+)?(.+?)[\s-]+timer$", lambda m: {"duration": m.group(1)}),
    ],
)
def set_timer(duration: str) -> str:
    seconds = parse_duration(str(duration))
    if not seconds:
        return "For how long should I set the timer?"
    label = _duration_text(seconds)
    _save(label, "timer", time.time() + seconds)
    return f"Timer set for {label}."


@tool(
    description="Sets a reminder or an alarm for a time. 'when' is a phrase like 'in 10 minutes', 'at 5 pm' or 'tomorrow at 9'.",
    args='{"task": "call Ammi", "when": "at 5 pm"}',
    examples=[("Remind me to call Ammi at 5 pm.", {"task": "call Ammi", "when": "at 5 pm"})],
    triggers=("remind", "reminder", "alarm", "wake"),
    patterns=[
        (r"^(?:please\s+)?remind me\s+(.+)$",
         lambda m: dict(zip(("task", "when"), split_when(m.group(1))))),
        (r"^(?:please\s+)?(?:set|create)\s+(?:an?\s+)?alarm\s+(?:for|at)\s+(.+)$",
         lambda m: {"task": "alarm", "when": m.group(1), "kind": "alarm"}),
        (r"^(?:please\s+)?wake me up\s+(.+)$",
         lambda m: {"task": "alarm", "when": m.group(1), "kind": "alarm"}),
    ],
)
def set_reminder(task: str = "", when: str = "", kind: str = "reminder") -> str:
    kind = kind if kind in ("reminder", "alarm") else "reminder"
    task = _clean_task(str(task or ""))
    if kind == "reminder" and not task:
        return "What should I remind you about?"
    if not when:
        return "When should I remind you? Say something like 'in 10 minutes' or 'at 5 pm'."
    due = parse_when(str(when))
    if due is None:
        return f"I couldn't understand the time '{when}'. Try 'in 10 minutes' or 'at 5 pm'."
    _save(task, kind, due.timestamp())
    when_text = _when_text(due, datetime.now())
    if kind == "alarm":
        return f"Alarm set {when_text}."
    return f"Reminder set to {task} {when_text}."


@tool(
    description="Lists the active timers, alarms and reminders.",
    triggers=("reminder", "timer", "alarm", "left", "remaining"),
    patterns=[
        (r"^(?:what(?:'s| is| are)|show|list|read|tell me|do i have)\b.*\b(?:reminders?|timers?|alarms?)\b",
         lambda m: {}),
        (r"^how (?:much time|long)\b.*\b(?:timer|left|remaining)\b", lambda m: {}),
    ],
)
def list_reminders() -> str:
    rows = _pending()
    if not rows:
        return "You have no timers, alarms or reminders."
    now = datetime.now()
    items = []
    for _id, task, kind, due in rows:
        when = datetime.fromtimestamp(due)
        if kind == "timer":
            items.append(f"timer for {task}, {_duration_text(max(1, int(due - time.time())))} left")
        elif kind == "alarm":
            items.append(f"alarm {_when_text(when, now)}")
        else:
            items.append(f"{task} {_when_text(when, now)}")
    return f"You have {len(rows)} set: " + "; ".join(items) + "."


@tool(
    description="Cancels ALL timers, alarms and reminders.",
    triggers=("cancel", "delete", "clear", "remove", "stop"),
    patterns=[
        (r"^(?:please\s+)?(?:cancel|delete|clear|remove|stop)\s+(?:all\s+)?(?:my\s+)?(?:the\s+)?"
         r"(?:reminders?|timers?|alarms?)$", lambda m: {}),
    ],
)
def cancel_reminders() -> str:
    with database._db() as db:
        count = db.execute("UPDATE reminders SET fired = 1 WHERE fired = 0").rowcount
    return f"Cancelled {count}." if count else "There was nothing to cancel."