"""All plugins are loaded here, by name.

To add a feature: write a new file in this folder (see reminders.py as the
example), then add ONE import line below. Plugins are imported explicitly
(not scanned from the folder), so this keeps working if you package the app later.

The ORDER matters: the first plugin whose shortcut fits the sentence wins.
websearch is last because its "who is / what is" shortcuts are the broadest."""
from core.plugins import reminders  # noqa: F401
from core.plugins import notes  # noqa: F401
from core.plugins import converter  # noqa: F401
from core.plugins import media  # noqa: F401
from core.plugins import news  # noqa: F401
from core.plugins import autostart  # noqa: F401
from core.plugins import briefing  # noqa: F401
from core.plugins import websearch  # noqa: F401