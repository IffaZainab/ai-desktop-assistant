"""Answers questions from the internet: search, then a short spoken answer.

pip install ddgs   (free, no key). If it fails, Wikipedia is used, then the local model."""
import re
import urllib.parse
import webbrowser

from core.plugins.netutil import fetch_json, search_client
from core.registry import tool

# Questions about the computer or about the assistant are NOT web questions
_NOT_WEB = re.compile(
    r"\b(?:you|your|my|me|it|this|that|there|here|battery|volume|brightness|ram|disk|storage|"
    r"weather|temperature|wifi|bluetooth|time|date|screen)\b", re.IGNORECASE)


def _question(match):
    text = re.sub(r"^please\s+", "", match.group(0), flags=re.IGNORECASE)
    return None if _NOT_WEB.search(text) else {"query": text}


def _short(text: str, sentences: int = 2, limit: int = 350) -> str:
    parts = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text).strip())
    out = " ".join(parts[:sentences])
    return out if len(out) <= limit else out[:limit].rsplit(" ", 1)[0] + "..."


def _wikipedia(query: str) -> str:
    q = urllib.parse.quote(query)
    found = fetch_json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search=" + q)
    if not found[1]:
        return ""
    page = fetch_json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(found[1][0]))
    return page.get("extract", "")


def _summarize(query: str, snippets: list) -> str:
    """The local model turns the search results into 1-2 spoken sentences."""
    try:
        import ollama
        from core.agent import MODEL
        results = "\n".join(f"- {s[:400]}" for s in snippets[:4])
        response = ollama.chat(
            model=MODEL,
            messages=[
                {"role": "system", "content": (
                    "Answer the question using ONLY the search results. Reply in 1 or 2 short "
                    "sentences, because the answer is read aloud. If the results do not contain "
                    "the answer, say you could not find it.")},
                {"role": "user", "content": f"Question: {query}\n\nSearch results:\n{results}"},
            ],
            options={"temperature": 0.2},
            keep_alive="10m",
        )
        answer = response["message"]["content"].strip()
        if answer:
            return _short(answer, 3, 400)
    except Exception:
        pass
    return _short(snippets[0])


@tool(
    description="Answers factual questions and anything about people, events, facts or the latest information by searching the internet.",
    args='{"query": "who is the prime minister of Pakistan"}',
    examples=[("Who is the current prime minister of Pakistan?",
               {"query": "who is the current prime minister of Pakistan"})],
    patterns=[
        (r"^(?:please\s+)?(?:who|what|when|where)(?:'s|\s+(?:is|was|are|were))\s+.+", _question),
        (r"^(?:please\s+)?(?:who\s+(?:invented|discovered|wrote|founded|created|won|painted|directed|played)"
         r"|how\s+(?:old|tall|far|big|long|many people)\s+(?:is|was|are|were)"
         r"|when\s+(?:did|was|is)|where\s+(?:is|was|are|did))\b.+", _question),
        (r"^(?:please\s+)?(?:tell me about|look up|define|wikipedia)\s+(.+)$",
         lambda m: None if _NOT_WEB.search(m.group(1)) else {"query": m.group(1)}),
    ],
)
def web_answer(query: str) -> str:
    query = re.sub(r"\s+", " ", str(query or "")).strip()
    if not query:
        return "What should I look up?"
    snippets = []
    try:
        for r in search_client().text(query, max_results=4):
            snippets.append(f"{r.get('title', '')}: {r.get('body', '')}")
    except ImportError:
        return "Web search isn't installed. Run: pip install ddgs"
    except Exception:
        snippets = []
    if not snippets:
        try:
            extract = _wikipedia(query)
            snippets = [extract] if extract else []
        except Exception:
            snippets = []
    if snippets:
        return _summarize(query, snippets)
    try:                                      # no internet at all: fall back to the local model
        from core.agent import chat_reply
        return "I couldn't reach the internet. From memory: " + chat_reply(query)
    except Exception:
        return "I couldn't reach the internet."


@tool(
    description="Opens a Google search in the browser. Use only when the user says google / search the web.",
    args='{"query": "python tutorials"}',
    examples=[("Search Google for python tutorials.", {"query": "python tutorials"})],
    triggers=("google", "web", "internet", "online"),
    patterns=[
        (r"^(?:please\s+)?(?:google|search (?:on )?google for|search (?:the )?(?:web|internet|online) for|search online for)\s+(.+)$",
         lambda m: {"query": m.group(1)}),
    ],
)
def search_web(query: str) -> str:
    query = str(query or "").strip()
    if not query:
        return "What should I search for?"
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))
    return f"Searching Google for {query}."