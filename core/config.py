"""Settings that are easy to change in one place."""

ASSISTANT_NAME = "Mycroft"
WAKE_MODEL = "hey_mycroft"
USER_NAME = "Iffa"            # used in the greeting
WAKE_ALIASES = ["microsoft", "my croft"]   # Whisper aksar Mycroft ko aisa likhta hai
GREETING = f"Hi {USER_NAME}, how can I help you?"
SESSION_TIMEOUT = 0    # seconds of silence before Nova goes back to "Hey Nova" mode. 0 = stay active until you say "exit"



WHISPER_MODEL = "small.en"    # use "base.en" if the laptop becomes too slow

LLM_MODEL = "qwen2.5:3b-instruct"   # "qwen2.5:1.5b-instruct" if laptop becomes slow
LLM_CONTEXT = 4096
LLM_KEEP_ALIVE = "30m"

HOTKEY = "ctrl+alt+space"   # kisi bhi app mein dabayein to sunna shuru/band
AUTO_BRIEFING = False        # briefing everyday on first start
BATTERY_LOW = 20
BATTERY_CRITICAL = 10