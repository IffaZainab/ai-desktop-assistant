import json
import ollama
from core.tools import TOOLS
from core.system_controls import SYSTEM_TOOLS
from core.whatsapp import WHATSAPP_TOOLS
TOOLS.update(SYSTEM_TOOLS)
TOOLS.update(WHATSAPP_TOOLS)
from core.window_control import WINDOW_TOOLS
from core import window_control
TOOLS.update(WINDOW_TOOLS)
from core import registry
import core.plugins  # noqa: F401
import re
from core import tools as file_tools
from difflib import SequenceMatcher
import inspect
from pathlib import Path
from core import database
import time
from core import config, multistep

MODEL = config.LLM_MODEL

# old conversation history
HISTORY = database.load_recent_messages(8)   # chat memory survives restarts
MAX_HISTORY = 8

ROUTER_PROMPT = """You are the brain of a Windows desktop assistant. Pick exactly ONE tool for the user's request.
Reply with JSON only, in this format:
{"tool": "<tool_name>", "args": {<arguments>}}

Available tools:
- get_ram_info: no args. Total/used RAM.
- get_disk_info: args {"drive": "C"}. Free/used storage of a drive.
- list_running_apps: no args. Shows running applications.
- open_app: args {"app_name": "spotify"}. Opens an installed desktop app by name (whatsapp, spotify, word, etc). For websites use open_website instead.
- open_website: args {"url": "google drive"}. Opens a website by its name or address. Optional "browser" (chrome, edge, firefox).
- open_settings: args {"page": "night light"}. Opens ANY Windows Settings page by name (bluetooth, display, night light, battery, hotspot, privacy, update, etc). It does not turn anything on or off.
- search_files: args {"query": "dbms project"}. Lists FILES matching the name.
- search_folders: args {"query": "coal lab"}. Lists FOLDERS matching the name.
- open_file: args {"query": "operating systems"}. Opens a FILE (or shows a numbered list if several match).
- open_folder: args {"query": "coal lab"}. Opens a FOLDER (or shows a numbered list if several match).
- get_weather: args {"city": "Lahore"}. Current weather. Use empty city "" if the user does not name a city.
- get_datetime: no args. Current time and date.
- get_volume: no args. Tells the current volume.
- set_volume: args {"level": 50}. Sets the volume to a percentage from 0 to 100.
- change_volume: args {"direction": "up", "amount": 10}. Makes the volume higher or lower.
- set_mute: args {"state": "on"}. "on" mutes the sound, "off" unmutes it.
- get_brightness: no args. Tells the screen brightness.
- set_brightness: args {"level": 70}. Sets the screen brightness from 0 to 100.
- change_brightness: args {"direction": "down", "amount": 20}. Makes the screen brighter or dimmer.
- set_wifi: args {"state": "on"}. Turns Wi-Fi on or off.
- set_bluetooth: args {"state": "off"}. Turns Bluetooth on or off.
- set_airplane_mode: args {"state": "on"}. Turns airplane mode on or off.
- media_control: args {"action": "play_pause"}. Actions: play_pause, next, previous.
- lock_screen: no args. Locks the computer.
- sleep_computer: no args. Puts the computer to sleep.
- get_battery_info: no args. Battery percentage and charging status.
- take_screenshot: no args. Takes a screenshot.
- set_dark_mode: args {"state": "on"}. Turns dark mode on or off.
- whatsapp_open_chat: args {"contact": "Alishba"}. Opens a person's chat inside the WhatsApp app.
- chat: no args. Use for greetings, small talk, jokes, general knowledge questions, explanations, math, advice, anything that is NOT a computer action.

For "query", use ONLY the name keywords. Remove words like find, open, my, the, file, folder, search.
If the user says "folder" or "directory", use search_folders or open_folder. Otherwise use the file tools.

Examples:
User: Open YouTube in Chrome.
{"tool": "open_website", "args": {"url": "youtube.com", "browser": "chrome"}}
User: How much free space on my D drive?
{"tool": "get_disk_info", "args": {"drive": "D"}}
User: Find my DSA PDF and open it.
{"tool": "open_file", "args": {"query": "dsa"}}
User: Search Downloads for my DBMS project.
{"tool": "search_files", "args": {"query": "dbms project"}}
User: Open Windows Bluetooth settings.
{"tool": "open_settings", "args": {"page": "bluetooth"}}
User: Find my coal lab folder and open it.
{"tool": "open_folder", "args": {"query": "coal lab"}}
User: Show me folders named project.
{"tool": "search_folders", "args": {"query": "project"}}
User: Open Instagram.
{"tool": "open_app", "args": {"app_name": "instagram"}}
User: Open WhatsApp.
{"tool": "open_app", "args": {"app_name": "whatsapp"}}
User: What's the weather in Karachi?
{"tool": "get_weather", "args": {"city": "Karachi"}}
User: Will it rain today?
{"tool": "get_weather", "args": {"city": ""}}
User: What time is it?
{"tool": "get_datetime", "args": {}}
User: Hello
{"tool": "chat", "args": {}}
User: How are you?
{"tool": "chat", "args": {}}
User: Tell me a joke.
{"tool": "chat", "args": {}}
User: What is the capital of France?
{"tool": "chat", "args": {}}
User: Bye
{"tool": "chat", "args": {}}
User: Okay bye
{"tool": "chat", "args": {}}
User: Thanks
{"tool": "chat", "args": {}}
User: Good morning
{"tool": "chat", "args": {}}
User: Open Google Drive.
{"tool": "open_website", "args": {"url": "google drive"}}
User: Open Google Classroom.
{"tool": "open_website", "args": {"url": "google classroom"}}
User: Open LinkedIn.
{"tool": "open_website", "args": {"url": "linkedin"}}
User: Turn the volume up.
{"tool": "change_volume", "args": {"direction": "up", "amount": 10}}
User: Set volume to 40.
{"tool": "set_volume", "args": {"level": 40}}
User: Mute.
{"tool": "set_mute", "args": {"state": "on"}}
User: Unmute the sound.
{"tool": "set_mute", "args": {"state": "off"}}
User: Make the screen dimmer.
{"tool": "change_brightness", "args": {"direction": "down", "amount": 20}}
User: Set brightness to 80 percent.
{"tool": "set_brightness", "args": {"level": 80}}
User: Turn off Wi-Fi.
{"tool": "set_wifi", "args": {"state": "off"}}
User: Turn on Bluetooth.
{"tool": "set_bluetooth", "args": {"state": "on"}}
User: Enable airplane mode.
{"tool": "set_airplane_mode", "args": {"state": "on"}}
User: Pause the music.
{"tool": "media_control", "args": {"action": "play_pause"}}
User: Next song.
{"tool": "media_control", "args": {"action": "next"}}
User: How much battery is left?
{"tool": "get_battery_info", "args": {}}
User: Open Alishba's chat on WhatsApp.
{"tool": "whatsapp_open_chat", "args": {"contact": "Alishba"}}
User: Open night light settings.
{"tool": "open_settings", "args": {"page": "night light"}}
User: Open the Cobra group on WhatsApp.
{"tool": "whatsapp_open_chat", "args": {"contact": "Cobra"}}
"""

CHAT_PROMPT = """You are a friendly voice assistant inside a Windows desktop app.
Keep answers short (1 to 3 sentences), because your replies are read aloud.
Reply in the same language the user writes in (English, Urdu, or Roman Urdu).
You cannot see live information like news or sports scores. If asked, say so honestly instead of guessing.
If the user asks you to do something on the computer that you cannot do, say you can't do that yet."""

def build_router_prompt() -> str:
    """The hand-written prompt plus every tool that registered itself with @tool."""
    prompt = ROUTER_PROMPT.replace("- chat: no args.", registry.prompt_tools() + "- chat: no args.", 1)
    return prompt + registry.prompt_examples()

def _remember(user_text: str, reply: str):
    HISTORY.append({"role": "user", "content": user_text})
    HISTORY.append({"role": "assistant", "content": reply[:300]})
    database.save_message("user", user_text)
    database.save_message("assistant", reply[:300])
    del HISTORY[:-MAX_HISTORY]


def decide(user_text: str) -> dict:
    try:
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": build_router_prompt()},
                {"role": "user", "content": user_text},
            ],
            format="json",
            options={"temperature": 0, "num_ctx": config.LLM_CONTEXT},
            keep_alive=config.LLM_KEEP_ALIVE,
        )
    except Exception as e:
        return {"error": f"Could not reach Ollama. Is it running? ({e})"}

    raw = response["message"]["content"]
    try:
        decision = json.loads(raw)
    except json.JSONDecodeError:
        return {"error": f"Model gave invalid output: {raw}"}
    if not isinstance(decision, dict):
        return {"error": f"Model gave invalid output: {raw}"}
    return decision

# "open <site> on chrome" is always a website. Python handles it directly,
# because the small model often confuses it with an app or a setting.
WEBSITE_ON_BROWSER = re.compile(
    r"^(?:please\s+)?(?:open|launch|start|go to|visit)\s+(.+?)\s+"
    r"(?:on|in|using|with)\s+(chrome|edge|firefox)$",
    re.IGNORECASE,    
)
# "open <name> on WhatsApp" (also "open group named <name> on whatsapp").
# Python handles it directly so the small model cannot confuse it with an app.
WHATSAPP_CHAT = re.compile(
    r"^(?:please\s+)?(?:open|find|go to|show|search)\s+(?:the\s+)?"
    r"(?:(?:group|chat)\s+(?:named\s+|called\s+|of\s+|with\s+)?)?"
    r"(.+?)(?:'s)?(?:\s+(?:chat|group))?\s+(?:on|in)\s+whats?app$",
    re.IGNORECASE,
)

IGNORED_TOKENS = {"com", "www", "org", "net", "pk", "edu", "http", "https"}

# Which argument holds the "name" for each tool
NAME_ARGUMENT = {
    "open_app": "app_name",
    "open_website": "url",
    "open_file": "query",
    "open_folder": "query",
    "search_files": "query",
    "search_folders": "query",
    "whatsapp_open_chat": "contact",
    "search_site": "query",
    "search_web": "query",
    "play_media": "query",
    "web_answer": "query",    
}


def _words(text: str) -> list:
    return re.findall(r"[a-z0-9]+", text.lower())


def _is_grounded(tool: str, args: dict, user_text: str) -> bool:
    """Check that the name chosen by the model really comes from the user's
    message. If it does not, the model guessed (for example it copied a prompt
    example), so the message should be treated as normal chat."""
    key = NAME_ARGUMENT.get(tool)
    if key is None:
        return True
    tokens = [t for t in _words(str(args.get(key, ""))) if t not in IGNORED_TOKENS]
    if not tokens:
        return False
    user_words = _words(user_text)
    for t in tokens:
        for w in user_words:
            if t == w:
                return True
            if len(w) >= 3 and (t in w or w in t):
                return True
            if SequenceMatcher(None, t, w).ratio() >= 0.75:
                return True
    return False

# Safety guard (not a capability list): a tool that changes the system only runs
# if the user's sentence contains at least one of its trigger words.
# This stops the small model from forcing the "nearest" tool onto a request
# that has no tool (for example "turn off energy saver" -> brightness 0).
TOOL_TRIGGERS = {
    "get_volume": ("volume", "sound", "loud", "audio", "music", "song"),
    "set_volume": ("volume", "sound", "loud", "audio", "music", "song"),
    "change_volume": ("volume", "sound", "loud", "quiet", "audio", "music", "song"),
    "set_mute": ("mute", "silent", "sound", "audio", "volume"),
    "get_brightness": ("bright", "dim"),
    "set_brightness": ("bright", "dim", "screen", "display"),
    "change_brightness": ("bright", "dim", "screen", "display"),
    "set_wifi": ("wifi", "wi-fi", "wi fi", "wireless", "internet"),
    "set_bluetooth": ("bluetooth", "blue tooth"),
    "set_airplane_mode": ("airplane", "aeroplane", "flight"),
    "media_control": ("play", "pause", "music", "song", "track", "next",
                      "skip", "previous", "resume", "video", "back"),
    "lock_screen": ("lock",),
    "sleep_computer": ("sleep", "suspend"),
    "get_battery_info": ("battery", "charge", "charging", "power"),
    "take_screenshot": ("screenshot", "screen shot", "capture", "snap"),
    "set_dark_mode": ("dark", "light mode", "theme", "night mode"),
    "whatsapp_open_chat": ("whatsapp", "whatapp", "whats app", "chat", "group"),
}


def _is_relevant(tool: str, user_text: str) -> bool:
    triggers = TOOL_TRIGGERS.get(tool) or registry.triggers_for(tool)
    if triggers is None:        # tools without triggers are always allowed
        return True
    text = user_text.lower()
    return any(word in text for word in triggers)


def _clean_args(tool: str, args: dict):
    """Keeps only the arguments the tool really accepts.
    Returns None if a required argument is missing (the model got it wrong)."""
    signature = inspect.signature(TOOLS[tool])
    cleaned = {k: v for k, v in args.items() if k in signature.parameters}
    try:
        signature.bind(**cleaned)
    except TypeError:
        return None
    return cleaned


def _cannot_do(user_text: str) -> str:
    """Honest answer when no tool really fits. If a Settings page matches the
    request, open it so the user can finish the job there."""
    page = file_tools.find_settings_page(user_text)
    if page:
        file_tools.open_settings(page)
        return (f"I can't change that myself yet, so I opened the {page} "
                f"settings page for you.")
    return "I can't do that yet."

# Window commands ("close chrome", "minimize this app"). Python parses them directly,
# because closing the wrong app could lose someone's unsaved work.
WINDOW_COMMAND = re.compile(
    r"^(close|exit|quit|minimi[sz]e|maximi[sz]e|restore|hide)\s+(.+)$",
    re.IGNORECASE,
)
WINDOW_VERBS = {
    "close": "close", "exit": "close", "quit": "close",
    "minimize": "minimize", "minimise": "minimize", "hide": "minimize",
    "maximize": "maximize", "maximise": "maximize",
    "restore": "restore",
}
WINDOW_ANNOUNCE = {
    "close": "Closing", "minimize": "Minimizing",
    "maximize": "Maximizing", "restore": "Restoring",
}


def _parse_window_command(user_text: str):
    """'close chrome' -> ('close', 'chrome', False). 'close youtube tab' -> ('close', 'youtube', True).
    Returns None if the sentence is not a window command."""
    text = user_text.strip().rstrip(".!?").lower()
    text = re.sub(r"^(?:hey\s+)?(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?", "", text)
    text = re.sub(r"\s+(?:please|for me|now)$", "", text)
    match = WINDOW_COMMAND.match(text)
    if not match:
        return None
    action = WINDOW_VERBS[match.group(1).lower()]
    target = match.group(2).strip()
    target = re.sub(r"^(?:the|this|that|my)\s+(?=\S)", "", target)
    target = re.sub(r"\s+(?:app|application|window|program)$", "", target)
    # "youtube on chrome" -> "youtube";  "youtube tab" / "this tab" -> only the tab
    target = re.sub(r"\s+(?:on|in|from)\s+(?:the\s+)?(?:google\s+)?(?:chrome|edge|firefox|brave|opera|browser)$", "", target)
    tab_only = bool(re.search(r"(?:^|\s)tabs?$", target))
    target = re.sub(r"(?:^|\s+)tabs?$", "", target).strip()
    return action, target, tab_only

ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}

# ---- follow-ups: "again", "more", "less" ----
LAST_ACTION = {}          # the last repeatable tool and its arguments
REPEATABLE = {"change_volume", "change_brightness", "media_control"}
AGAIN = re.compile(r"^(?:please\s+)?(?:do it again|again|once more|one more time|repeat that|repeat|more|a bit more|a little more|even more|more please)$")
REVERSE = re.compile(r"^(?:please\s+)?(?:less|a bit less|a little less|too much|the opposite|other way|undo|undo that)$")
DIRECTIONAL = re.compile(
    r"^(?:please\s+)?(?:a\s+(?:little\s+)?(?:bit\s+)?)?(?:(?:turn|make|put|bring)\s+it\s+)?"
    r"(increase|raise|up|higher|louder|brighter|decrease|reduce|lower|down|quieter|softer|dimmer)"
    r"(?:\s+(?:it|more|again|a bit|a little|a little bit|some more))*(?:\s+please)?$")
DIRECTION_OF = {"increase": "up", "raise": "up", "up": "up", "higher": "up", "louder": "up",
                "brighter": "up", "decrease": "down", "reduce": "down", "lower": "down",
                "down": "down", "quieter": "down", "softer": "down", "dimmer": "down"}
FLIP = {"up": "down", "down": "up", "increase": "decrease", "decrease": "increase",
        "raise": "lower", "lower": "raise", "next": "previous", "previous": "next"}


def _follow_up(user_text: str):
    """Returns (tool, args) for 'again', 'less', 'increase it', or None."""
    if not LAST_ACTION:
        return None
    text = re.sub(r"[^a-z ]", "", user_text.lower()).strip()
    tool, args = LAST_ACTION["tool"], dict(LAST_ACTION["args"])
    if AGAIN.match(text):
        return tool, args
    if REVERSE.match(text):
        key = "action" if tool == "media_control" else "direction"
        flipped = FLIP.get(str(args.get(key, "")).lower())
        if flipped:
            args[key] = flipped
            return tool, args
    if tool in ("change_volume", "change_brightness"):
        m = DIRECTIONAL.match(text)
        if m:
            args["direction"] = DIRECTION_OF[m.group(1)]
            return tool, args
    return None

# ---- a question we just asked, e.g. "close just the tab, or the whole window?" ----
PENDING = {}
TAB_ANSWER = re.compile(r"^(?:please\s+)?(?:(?:close\s+)?(?:only|just)\s+(?:this|that|it|the tab|(?:the\s+)?\w+\s+tab)|(?:close\s+)?(?:the\s+|this\s+|that\s+)?(?:\w+\s+)?tab|(?:close\s+)?(?:this|that|it)(?:\s+one)?|the\s+one|one)$")
WHOLE_ANSWER = re.compile(r"^(?:please\s+)?(?:(?:close\s+)?(?:the\s+)?(?:whole|entire|full|all)(?:\s+(?:of\s+it|thing|browser|window|\w+))?|everything|both|(?:the\s+)?(?:browser|window))$")
NO_ANSWER = re.compile(r"^(?:no|nope|cancel|never\s?mind|neither|don'?t|do not|leave it|forget it)$")
WHOLE_WORDS = re.compile(r"\b(?:whole|entire|everything|full)\b")


def _answer_pending(user_text: str):
    """Handles the answer to our question. Returns a reply, or None if the
    sentence is about something else (then it is processed normally)."""
    if not PENDING:
        return None
    pending = dict(PENDING)
    PENDING.clear()
    text = re.sub(r"[^a-z' ]", "", user_text.lower()).strip()
    text = re.sub(r"\s+(?:please|thanks|thank you)$", "", text)
    browser, target = pending["browser"], pending["target"]
    words = len(text.split())
    if NO_ANSWER.match(text):
        return "Left it open."
    says_tab = (re.search(r"\btabs?\b", text)
                and (words <= 4 or re.search(r"\b(?:close|only|just)\b", text))
                and not re.search(r"\b(?:open|new|switch|go|all)\b", text))
    if says_tab and not WHOLE_WORDS.search(text):
        choice = "tab"
    elif WHOLE_WORDS.search(text) and words <= 7:
        choice = "whole"
    elif WHOLE_ANSWER.match(text) or text in (browser, f"the {browser}", f"close {browser}", f"whole {browser}"):
        choice = "whole"
    elif TAB_ANSWER.match(text) or text in (target, f"just {target}", f"only {target}", f"the {target}", f"close {target}"):
        choice = "tab"
    else:
        choice = None
    if choice is None:
        return None
    file_tools.LAST_OPENED = ""
    if choice == "tab":
        return window_control.close_tab(pending["hwnd"], target)
    return execute("control_window", {"action": "close", "app_name": browser})

def pick_from_list(user_text: str):
    if not file_tools.LAST_RESULTS:
        return None
    text = user_text.strip().lower().rstrip(".!")

    m = re.fullmatch(r"(?:open\s+)?(?:number\s+|no\.?\s*|#\s*)?(\d{1,3})", text)
    if m:
        return int(m.group(1))

    if len(text.split()) <= 6:
        for word, number in ORDINALS.items():
            if re.search(rf"\b{word}\b", text):
                return number
    return None


def chat_reply(user_text: str) -> str:
    """Normal baat cheet (hello, jokes, general sawal)."""
    messages = [{"role": "system", "content": CHAT_PROMPT}]
    messages += HISTORY[-6:]
    messages.append({"role": "user", "content": user_text})
    try:
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            options={"temperature": 0.7, "num_ctx": config.LLM_CONTEXT},
            keep_alive=config.LLM_KEEP_ALIVE,
        )
        return response["message"]["content"].strip()
    except Exception as e:
        return f"Could not reach Ollama. Is it running? ({e})"


def make_announcement(tool: str, args: dict):
    if tool == "open_app":
        return f"Opening {args.get('app_name', 'the app')}."
    if tool == "open_website":
        return f"Opening {args.get('url', 'the website')}."
    if tool == "open_settings":
        return f"Opening {args.get('page', '')} settings."
    if tool in ("open_file", "open_folder"):
        kind = "folder" if tool == "open_folder" else "file"
        return f"Looking for the {args.get('query', '')} {kind}."
    if tool in ("search_files", "search_folders"):
        return f"Searching for {args.get('query', '')}."
    if tool == "open_result":
        return f"Opening number {args.get('number', '')}."
    if tool == "get_ram_info":
        return "Checking your RAM."
    if tool == "get_disk_info":
        return f"Checking drive {args.get('drive', 'C')}."
    if tool == "list_running_apps":
        return "Checking running apps."
    if tool == "get_weather":
        return "Checking the weather."
    spoken = {
        "get_volume": "Checking the volume.",
        "set_volume": "Setting the volume.",
        "change_volume": "Changing the volume.",
        "set_mute": "Changing the sound.",
        "get_brightness": "Checking the brightness.",
        "set_brightness": "Setting the brightness.",
        "change_brightness": "Changing the brightness.",
        "set_wifi": "Changing Wi-Fi.",
        "set_bluetooth": "Changing Bluetooth.",
        "set_airplane_mode": "Changing airplane mode.",
        "media_control": "Done.",
        "lock_screen": "Locking the screen.",
        "sleep_computer": "Going to sleep.",
        "get_battery_info": "Checking the battery.",
        "take_screenshot": "Taking a screenshot.",
        "set_dark_mode": "Changing the theme.",
    }
    if tool in spoken:
        return spoken[tool]
    if tool == "whatsapp_open_chat":
        return f"Opening {args.get('contact', '')}'s chat on WhatsApp."    
    return None


def _note_opened(tool: str, reply: str):
    """Remembers what was just opened, so 'close this app' knows what 'this' means.
    Done in one place, so no individual tool needs to care about it."""
    if tool == "whatsapp_open_chat":
        name = "whatsapp"
    elif tool == "open_settings":
        name = "settings"
    elif reply.startswith("Opened: "):                       # a file or a folder
        name = Path(reply[len("Opened: "):].strip()).stem
    elif tool in ("open_app", "open_website") and reply.startswith("Opened"):
        name = reply[len("Opened"):].strip(" .")
    else:
        return
    file_tools._remember_opened(name)


def execute(tool: str, args: dict) -> str:
    if not isinstance(args, dict):
        args = {}
    try:
        reply = TOOLS[tool](**args)
    except TypeError as e:
        return f"Tool '{tool}' got wrong arguments: {args} ({e})"
    except Exception as e:
        return f"Tool '{tool}' failed: {e}"
    _note_opened(tool, reply)
    LAST_ACTION.clear()
    if tool in REPEATABLE:
        LAST_ACTION.update(tool=tool, args=args)
    return reply

def warm_up():
    """Loads the model into memory so the first command is not slow."""
    try:
        ollama.chat(model=MODEL, messages=[{"role": "user", "content": "hi"}],
                    options={"num_predict": 1, "num_ctx": config.LLM_CONTEXT},
                    keep_alive=config.LLM_KEEP_ALIVE)
    except Exception:
        pass


def _failed(reply: str) -> bool:
    return reply.startswith(("I can't", "I couldn't", "Could not", "I'm not sure", "I don't know", "Tool '"))


def _run_steps(steps: list, on_announce=None) -> str:
    """Runs 'open chrome and search for dsa notes' one step after the other."""
    replies = []
    for i, step in enumerate(steps):
        step = multistep.contextualize(step, file_tools.LAST_OPENED, bool(file_tools.LAST_RESULTS))
        reply = run_command(step, on_announce=on_announce)
        replies.append(reply)
        if i == len(steps) - 1:
            break
        if reply.rstrip().endswith("?") or _failed(reply):      # a question or a failure: stop here
            replies.append("I stopped there, so I skipped the rest.")
            break
        time.sleep(1.5 if reply.startswith(("Opened", "Playing", "Searching", "Showing")) else 0.3)
    return " ".join(replies)

def run_command(user_text: str, on_announce=None) -> str:
    answer = _answer_pending(user_text)
    if answer is not None:
        _remember(user_text, answer)
        return answer
    steps = multistep.split_steps(user_text)       # "open chrome and ..." -> separate commands
    if steps:
        return _run_steps(steps, on_announce)
    number = pick_from_list(user_text)
    if number is not None:
        if on_announce:
            on_announce(f"Opening number {number}.")
        reply = execute("open_result", {"number": number})
        _remember(user_text, reply)
        return reply
    follow_up = _follow_up(user_text)
    if follow_up:
        tool, args = follow_up
        reply = execute(tool, args)
        _remember(user_text, reply)
        return reply

    # Close / minimize / maximize / restore an app window (handled without the model)
    window_command = _parse_window_command(user_text)
    if window_command:
        action, target, tab_only = window_command
        if action == "close":
            tab = window_control.browser_tab_target(target, tab_only)
            if tab:
                window, query = tab
                browser = window_control._label(window)
                if tab_only or not query:            # "close youtube tab": clear, no question
                    reply = window_control.close_tab(window["hwnd"], query)
                    if reply.startswith("Closed"):
                        file_tools.LAST_OPENED = ""
                else:                                # "close youtube": ask first
                    site = {"youtube": "YouTube"}.get(query, query.title())
                    PENDING.update(hwnd=window["hwnd"], target=query, browser=browser)
                    reply = (f"{site} is open in {browser.title()}. "
                             f"Close just that tab, or the whole {browser.title()} window?")
                _remember(user_text, reply)
                return reply
            if tab_only:
                reply = "I couldn't find that tab. Please make sure the browser is open."
                _remember(user_text, reply)
                return reply
        if on_announce:
            on_announce(f"{WINDOW_ANNOUNCE[action]} {target or 'it'}.")
        reply = execute("control_window", {"action": action, "app_name": target})
        _remember(user_text, reply)
        return reply

    # Chat or group on WhatsApp (handled without the model)
    match = WHATSAPP_CHAT.match(user_text.replace("’", "'").strip().rstrip(".!"))
    if match:
        contact = match.group(1).strip()
        if on_announce:
            on_announce(f"Opening {contact}'s chat on WhatsApp.")
        reply = execute("whatsapp_open_chat", {"contact": contact})
        _remember(user_text, reply)
        return reply

    # Website on a named browser (handled without the model)
    match = WEBSITE_ON_BROWSER.match(user_text.strip().rstrip(".!"))
    if match:
        site, browser = match.group(1), match.group(2).lower()
        if on_announce:
            on_announce(f"Opening {site} in {browser}.")
        reply = execute("open_website", {"url": site, "browser": browser})
        _remember(user_text, reply)
        return reply    

    # Rule-based commands from plugins (no model needed)
    hit = registry.match_pattern(user_text)
    if hit:
        tool, args = hit
        reply = execute(tool, args)
        _remember(user_text, reply)
        return reply
    
    decision = decide(user_text)
    if "error" in decision:
        return decision["error"]

    tool = decision.get("tool")
    args = decision.get("args", {})
    if not isinstance(args, dict):
        args = {}

    if tool == "open_result":
        tool = "chat"

    # If the name is not found in what the user said, the model guessed
    if tool in TOOLS and not _is_grounded(tool, args, user_text):
        tool = "chat" 

    # Safety checks before touching the system
    if tool in TOOLS:
        cleaned = _clean_args(tool, args)
        if cleaned is None or not _is_relevant(tool, user_text):
            reply = _cannot_do(user_text)
            _remember(user_text, reply)
            return reply
        args = cleaned               

    if tool in (None, "chat", "none") or tool not in TOOLS:
        LAST_ACTION.clear()
        reply = chat_reply(user_text)
    else:
        message = make_announcement(tool, args)
        if message and on_announce:
            on_announce(message)
        reply = execute(tool, args)

    _remember(user_text, reply)
    return reply