"""Settings that are easy to change in one place."""

ASSISTANT_NAME = "Nova"       # the name you say after "Hey"
USER_NAME = "Iffa"            # used in the greeting
GREETING = f"Hi {USER_NAME}, how can I help you?"
SESSION_TIMEOUT = 0    # seconds of silence before Nova goes back to "Hey Nova" mode. 0 = stay active until you say "exit"

# Extra spellings the wake word recogniser may produce for the name, e.g. ["noah"].
# Leave it empty until the test below shows that you need it.
WAKE_ALIASES = []

WHISPER_MODEL = "small.en"    # use "base.en" if the laptop becomes too slow