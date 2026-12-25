"""Plugin registry.

A tool registers itself with @tool(...). The router prompt, the trigger-word
safety check and the rule-based shortcuts are all built from what is registered,
so adding a feature never means editing the big prompt in agent.py again."""
import json
import re

from core.tools import TOOLS

META = {}        # tool name -> description, args text, trigger words
EXAMPLES = []    # (what the user says, tool name, args)
PATTERNS = []    # (compiled regex, tool name, function that builds the args)


def tool(description, args="", examples=(), triggers=(), patterns=()):
    """Registers a function as an assistant tool.

    description : one line for the router model
    args        : example arguments for the prompt, e.g. '{"duration": "10 minutes"}'
    examples    : [("what the user says", {args})] shown to the model
    triggers    : the safety check only lets the model pick this tool if the
                  sentence contains one of these words (empty = always allowed)
    patterns    : [(regex, lambda match: {args})] rule-based shortcuts that run
                  BEFORE the model (fast and 100% reliable). If the lambda
                  returns None, the shortcut is skipped.
    """
    def register(func):
        name = func.__name__
        TOOLS[name] = func
        META[name] = {"description": description, "args": args, "triggers": tuple(triggers)}
        for user_text, example_args in examples:
            EXAMPLES.append((user_text, name, example_args))
        for regex, make_args in patterns:
            PATTERNS.append((re.compile(regex, re.IGNORECASE), name, make_args))
        return func
    return register


def prompt_tools() -> str:
    """Tool lines for the router prompt."""
    lines = []
    for name, meta in META.items():
        head = f"args {meta['args']}." if meta["args"] else "no args."
        lines.append(f"- {name}: {head} {meta['description']}\n")
    return "".join(lines)


def prompt_examples() -> str:
    """Example lines for the router prompt."""
    return "".join(
        f"User: {user}\n{json.dumps({'tool': tool_name, 'args': args})}\n"
        for user, tool_name, args in EXAMPLES
    )


def triggers_for(tool_name: str):
    return META.get(tool_name, {}).get("triggers") or None


_POLITE = re.compile(r"^(?:hey[\s,]+)?(?:(?:can|could|will|would)\s+you\s+)?(?:please\s+)?", re.IGNORECASE)


def match_pattern(user_text: str):
    """Returns (tool, args) if a rule-based shortcut fits the sentence, else None."""
    text = user_text.replace("\u2019", "'").strip().rstrip(".!?, ")
    text = _POLITE.sub("", text)                 # "can you set a timer..." -> "set a timer..."
    for regex, name, make_args in PATTERNS:
        match = regex.match(text)
        if match:
            args = make_args(match)
            if args is not None:
                return name, args
    return None