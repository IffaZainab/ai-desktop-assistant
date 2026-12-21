"""Play songs, and search YouTube / Google / Amazon / ... by voice."""
import os
import re
import urllib.parse
import webbrowser

from core import tools as core_tools
from core.plugins.netutil import fetch
from core.registry import tool

# ====================== play ======================

_PURE = {"music", "the music", "song", "the song", "songs", "the songs",
         "video", "the video", "it", "this", "that"}
_RANDOM = re.compile(r"(?:(?:any|some|a random|random|a|an)\s+)?(?:songs?|music|videos?)|something|anything")


def _play_args(query: str, service: str = "youtube", explicit: bool = False):
    """Builds the arguments, or None when 'play ...' is really a media-key command
    ('play music', 'play the next song') that media_control should handle."""
    low = re.sub(r"\s+", " ", query.strip().lower())
    if re.search(r"\b(?:next|previous|last|pause|resume)\b", low):
        return None
    pure = low in _PURE
    random_pick = bool(_RANDOM.fullmatch(low))
    if pure or random_pick:
        if not (explicit or (random_pick and not pure)):
            return None                          # "play music" -> media key
        return {"query": "trending videos" if "video" in low else "popular songs",
                "service": service}
    if not explicit and re.search(r"\s(?:on|from|using|in)\s+(?:youtube|spotify)$", low):
        return None
    return {"query": query.strip(), "service": service}


def _youtube_first_video(query: str):
    html = fetch("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    match = re.search(r'"videoId":"([\w-]{11})"', html)
    return f"https://www.youtube.com/watch?v={match.group(1)}" if match else None


@tool(
    description="Plays a song or video on YouTube (default) or Spotify. Use for 'play <song or artist>'.",
    args='{"query": "Shape of You", "service": "youtube"}',
    examples=[("Play Shape of You on Spotify.", {"query": "Shape of You", "service": "spotify"})],
    triggers=("play",),
    patterns=[
        (r"^(?:please\s+)?play\s+(.+?)\s+(?:on|from|using|in)\s+(youtube|spotify)$",
         lambda m: _play_args(m.group(1), m.group(2).lower(), explicit=True)),
        (r"^(?:please\s+)?play\s+(.+)$", lambda m: _play_args(m.group(1))),
    ],
)
def play_media(query: str, service: str = "youtube") -> str:
    query = re.sub(r"\s+", " ", str(query or "")).strip(" .")
    if not query:
        return "What should I play?"
    if "spotify" in str(service).lower():
        try:
            os.startfile("spotify:search:" + urllib.parse.quote(query))
        except Exception:
            webbrowser.open("https://open.spotify.com/search/" + urllib.parse.quote(query))
        core_tools._remember_opened("spotify")
        return f"Searching {query} on Spotify. Press play on the first result."
    try:
        url = _youtube_first_video(query)
    except Exception:
        url = None
    webbrowser.open(url or "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    core_tools._remember_opened("youtube")           # so "close it" knows what "it" is
    return f"Playing {query} on YouTube." if url else f"Showing {query} on YouTube."


# ====================== search a website ======================

SITES = {
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query={q}"),
    "google": ("Google", "https://www.google.com/search?q={q}"),
    "amazon": ("Amazon", "https://www.amazon.com/s?k={q}"),
    "daraz": ("Daraz", "https://www.daraz.pk/catalog/?q={q}"),
    "wikipedia": ("Wikipedia", "https://en.wikipedia.org/w/index.php?search={q}"),
    "github": ("GitHub", "https://github.com/search?q={q}"),
    "stackoverflow": ("Stack Overflow", "https://stackoverflow.com/search?q={q}"),
    "googlemaps": ("Google Maps", "https://www.google.com/maps/search/?api=1&query={q}"),
}
_SITE_WORDS = r"youtube|google maps|google|amazon|daraz|wikipedia|github|stack ?overflow|maps"


def _site_key(site: str) -> str:
    key = re.sub(r"\s+", "", str(site).lower())
    return {"maps": "googlemaps", "ytube": "youtube", "utube": "youtube"}.get(key, key)


def _site_args(query: str, site: str):
    return {"query": query.strip(), "site": _site_key(site)}


@tool(
    description="Searches a website (YouTube, Google, Amazon, Daraz, Wikipedia, GitHub, Stack Overflow, Google Maps) and shows the results in the browser. Use for 'search X on <site>' or 'open X on <site>'.",
    args='{"query": "DBMS", "site": "youtube"}',
    examples=[("Search DBMS on YouTube.", {"query": "DBMS", "site": "youtube"})],
    triggers=("search", "find", "show", "open", "look"),
    patterns=[
        (r"^(?:please\s+)?(?:search|look\s+up|find|show(?:\s+me)?|open)\s+(?:for\s+)?(.+?)\s+(?:on|in|at)\s+("
         + _SITE_WORDS + r")$",
         lambda m: _site_args(m.group(1), m.group(2))),
        (r"^(?:please\s+)?search\s+(" + _SITE_WORDS + r")\s+for\s+(.+)$",
         lambda m: _site_args(m.group(2), m.group(1))),
    ],
)
def search_site(query: str, site: str = "youtube") -> str:
    key = _site_key(site)
    if key not in SITES:
        return f"I don't know how to search {site}."
    name, url = SITES[key]
    query = re.sub(r"\s+", " ", str(query or "")).strip(" .")
    if not query:
        return f"What should I search for on {name}?"
    webbrowser.open(url.format(q=urllib.parse.quote_plus(query)))
    core_tools._remember_opened(name.lower())
    return f"Searching {name} for {query}."