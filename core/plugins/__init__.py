"""All plugins are loaded here, by name.

To add a feature: write a new file in this folder (see reminders.py as the
example), then add ONE import line below. Plugins are imported explicitly
(not scanned from the folder), so this keeps working if you package the app later."""
from core.plugins import reminders  # noqa: F401