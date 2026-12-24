"""Daily briefing: greeting, date, weather and today's reminders."""
from datetime import datetime

from core import config, database, tools
from core.plugins import reminders
from core.registry import tool


def done_today() -> bool:
    return database.get_setting("last_briefing") == datetime.now().strftime("%Y-%m-%d")


def _greeting(hour: int) -> str:
    return "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"


@tool(
    description="Gives a short daily briefing: date, weather and today's reminders.",
    triggers=("briefing", "brief me", "my day", "morning"),
    patterns=[
        (r"^(?:please\s+)?(?:give\s+me\s+)?(?:my\s+)?(?:daily\s+|morning\s+)?briefing$", lambda m: {}),
        (r"^(?:please\s+)?brief\s+me$", lambda m: {}),
        (r"^(?:what(?:'s| is)\s+)?(?:on\s+)?(?:my\s+)?(?:day|schedule)(?:\s+look(?:s)?\s+like)?(?:\s+today)?$",
         lambda m: {}),
    ],
)
def daily_briefing() -> str:
    now = datetime.now()
    parts = [f"{_greeting(now.hour)} {config.USER_NAME}.", now.strftime("Today is %A, %d %B.")]
    weather = tools.get_weather()
    if not weather.startswith("I couldn't"):
        parts.append(weather.split(", humidity")[0] + ".")      # short version, it is read aloud
    items = []
    for _id, task, kind, due in reminders._pending():
        when = datetime.fromtimestamp(due)
        if when.date() != now.date() or kind == "timer":
            continue
        items.append("an alarm " if kind == "alarm" else f"{task} ")
        items[-1] += reminders._when_text(when, now)
    if items:
        parts.append(f"You have {len(items)} reminder{'s' if len(items) != 1 else ''} today: "
                     + "; ".join(items[:3]) + ".")
    else:
        parts.append("You have no reminders today.")
    database.set_setting("last_briefing", now.strftime("%Y-%m-%d"))
    return " ".join(parts)