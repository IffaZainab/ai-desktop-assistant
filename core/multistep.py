"""Multi-step commands: 'open chrome and search for dsa notes' -> two commands.

A sentence is split ONLY if every part starts with a command word. That keeps
'add milk and eggs to my shopping list' or 'play Tom and Jerry' in one piece."""
import re

_VERBS = (
    "open", "launch", "start", "close", "quit", "exit", "minimi[sz]e", "maximi[sz]e", "restore",
    "set", "turn", "switch", "enable", "disable", "mute", "unmute", "increase", "decrease",
    "raise", "lower", "reduce", "play", "pause", "resume", "skip", "next", "previous",
    "search", "find", "google", "show", "take", "lock", "remind", "add", "note", "write",
    "convert", "calculate", "tell", "what", "what's", "whats", "who", "volume", "brightness",
    "cancel", "clear", "read", "wake", "put", "make", "how",
)
_START = re.compile(r"^(?:please\s+)?(?:" + "|".join(_VERBS) + r")\b", re.IGNORECASE)
_SPLIT = re.compile(
    r"\s*,?\s+(?:and\s+then|and\s+after\s+that|after\s+that|and\s+also|then|and)\s+|\s*,\s+",
    re.IGNORECASE,
)
# "can you set a timer ..." / "please open ..." -> "set a timer ..." / "open ..."
_POLITE = re.compile(
    r"^(?:hey[\s,]+)?(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?"
    r"(?:i\s+(?:want|need)\s+you\s+to\s+)?", re.IGNORECASE)

# After one of these was opened, "search for X" means "search X in it"
_BROWSER_THINGS = {"chrome", "google chrome", "edge", "microsoft edge", "msedge", "firefox",
                   "brave", "google", "youtube"}


def split_steps(text: str):
    """Returns a list of 2-4 commands, or None if this is a single command."""
    clean = _POLITE.sub("", text.strip().rstrip(".!?"))
    parts = [_POLITE.sub("", p.strip(" ,.")) for p in _SPLIT.split(clean) if p and p.strip(" ,.")]
    if not 2 <= len(parts) <= 4:
        return None
    if not all(_START.match(p) for p in parts):
        return None
    return parts


def contextualize(step: str, last_opened: str, has_results: bool = False) -> str:
    """Gives a step the context of the one before it.
    'search for dsa notes' right after 'open chrome' -> 'search dsa notes on google'
    'open it' right after a file search          -> 'open number 1'"""
    if has_results and re.match(r"^(?:please\s+)?open\s+(?:it|that|this|the\s+first\s+one)$", step, re.IGNORECASE):
        return "open number 1"
    m = re.match(r"^(?:please\s+)?(?:search|look\s+up|find|google)(?:\s+for)?\s+(.+)$", step, re.IGNORECASE)
    if m and last_opened in _BROWSER_THINGS and not re.search(r"\s(?:on|in)\s+\w+$", step.lower()):
        site = "youtube" if last_opened == "youtube" else "google"
        return f"search {m.group(1)} on {site}"
    return step