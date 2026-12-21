"""News headlines from free RSS feeds (Dawn, BBC). Unknown topics use a web news search."""
import re
import xml.etree.ElementTree as ET

from core.plugins.netutil import fetch, search_client
from core.registry import tool

FEEDS = {
    "pakistan": ("Dawn", "https://www.dawn.com/feeds/home"),
    "world": ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    "tech": ("BBC", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    "sports": ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
    "business": ("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
}
TOPICS = {
    "pakistan": "pakistan", "pakistani": "pakistan", "local": "pakistan", "national": "pakistan",
    "world": "world", "international": "world", "global": "world",
    "tech": "tech", "technology": "tech", "ai": "tech",
    "sport": "sports", "sports": "sports", "cricket": "sports", "football": "sports",
    "business": "business", "economy": "business", "finance": "business",
}


def _headlines(url: str, limit: int = 3) -> list:
    root = ET.fromstring(fetch(url))
    titles = []
    for item in root.iter("item"):
        title = re.sub(r"\s+", " ", item.findtext("title") or "").strip().rstrip(".")
        if title:
            titles.append(title[:110])
        if len(titles) == limit:
            break
    return titles


def _say(label: str, titles: list) -> str:
    return f"{label}: " + " ".join(f"{i}. {t}." for i, t in enumerate(titles, start=1))


def _search_news(topic: str) -> str:
    try:
        results = search_client().news(topic, max_results=3)
    except ImportError:
        return "Web search isn't installed. Run: pip install ddgs"
    except Exception:
        return "I couldn't get the news. Please check your internet connection."
    titles = [re.sub(r"\s+", " ", r.get("title", "")).strip().rstrip(".")[:110] for r in results]
    titles = [t for t in titles if t]
    return _say(f"News about {topic}", titles) if titles else f"I couldn't find news about {topic}."


@tool(
    description="Reads the latest news headlines. Optional topic: sports, tech, world, business, or any subject.",
    args='{"topic": "sports"}',
    examples=[("What's the latest news?", {"topic": ""}),
              ("Tell me the tech news.", {"topic": "tech"})],
    triggers=("news", "headline"),
    patterns=[
        (r"^(?:please\s+)?(?:what(?:'s| is| are)|tell me|give me|read|show me|any)\s+(?:the\s+|me\s+the\s+|me\s+)?"
         r"(?:latest\s+|top\s+|today's\s+|today\s+)?(?:(\w+)\s+)?(?:news|headlines)"
         r"(?:\s+(?:about|on|for|in)\s+(.+?))?(?:\s+today)?$",
         lambda m: {"topic": m.group(2) or m.group(1) or ""}),
        (r"^(?:please\s+)?(?:latest\s+|top\s+)?(?:news|headlines)(?:\s+(?:about|on|for)\s+(.+?))?$",
         lambda m: {"topic": m.group(1) or ""}),
    ],
)
def get_news(topic: str = "") -> str:
    topic = str(topic or "").strip().lower()
    key = TOPICS.get(topic)
    if topic and key is None:
        return _search_news(topic)
    key = key or "pakistan"
    source, url = FEEDS[key]
    try:
        titles = _headlines(url)
    except Exception:
        titles = []
    if not titles and key == "pakistan":         # Dawn did not answer: try the BBC
        source, url = FEEDS["world"]
        try:
            titles = _headlines(url)
        except Exception:
            titles = []
    if not titles:
        return "I couldn't get the news. Please check your internet connection."
    label = f"Top {'headlines' if key == 'pakistan' else key + ' headlines'} from {source}"
    return _say(label, titles)