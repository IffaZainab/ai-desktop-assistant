"""Play a song or a video on YouTube or Spotify."""
import os
import re
import urllib.parse
import webbrowser

from core.plugins.netutil import fetch
from core.registry import tool

# "play music" / "play the next song" are media-key commands (media_control), not searches
_GENERIC = {"music", "the music", "song", "the song", "songs", "video", "the video",
            "it", "something", "some music", "a song", "some songs"}


def _play_args(query: str, service: str = "youtube"):
    q = query.strip()
    low = q.lower()
    if low in _GENERIC or re.search(r"\b(?:next|previous|last|pause|resume)\b", low):
        return None
    if service == "youtube" and re.search(r"\s(?:on|from|using|in)\s+(?:youtube|spotify)$", low):
        return None
    return {"query": q, "service": service}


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
         lambda m: _play_args(m.group(1), m.group(2).lower())),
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
        return f"Searching {query} on Spotify. Press play on the first result."
    try:
        url = _youtube_first_video(query)
    except Exception:
        url = None
    webbrowser.open(url or "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    return f"Playing {query} on YouTube." if url else f"Showing {query} on YouTube."