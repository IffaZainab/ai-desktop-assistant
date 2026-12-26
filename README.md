# Mycroft: AI Desktop Voice Assistant for Windows

A free, privacy-friendly voice assistant for Windows laptops: a Siri-style alternative that runs its AI **on your own computer**. Say **"Hey Mycroft"**, then talk or type. A small local AI model (Ollama + Qwen 2.5) picks the right tool, and the app performs the real action.



## Download (no coding needed)

1. Go to the **[Releases](../../releases)** page and download `Mycroft-v1.0-windows.zip`.
2. Extract the **whole zip** (for example to Desktop or Documents) and run `Mycroft.exe`.
3. Install **[Ollama](https://ollama.com)** and run `ollama pull qwen2.5:3b-instruct` once.
4. The first start needs internet (speech models are downloaded once).
5. Windows may show "Windows protected your PC" because the app is not code-signed: click **More info**, then **Run anyway**.

## Features

| Area | Examples |
|---|---|
| **Voice** | Wake word "Hey Mycroft", continuous conversation, interrupt by saying "stop" or pressing **Ctrl+Alt+Space**, spoken replies |
| **System control** | Volume, brightness, mute, Wi-Fi, Bluetooth, airplane mode, dark mode, screenshot, lock, sleep, battery info |
| **Apps and files** | Open apps (auto-detected), websites and any Windows Settings page; search files and folders on all drives; open by number |
| **Windows** | Close, minimize, maximize, restore. "Close YouTube" asks whether to close just the tab or the whole browser window |
| **Daily helper** | Timers, alarms, reminders, notes, shopping lists, daily briefing, battery warnings |
| **Knowledge** | Web answers, weather, news headlines (Dawn, BBC), calculator, unit and currency conversion |
| **Media and search** | Play on YouTube or Spotify, search YouTube, Google, Amazon, Daraz, Wikipedia, GitHub, Google Maps |
| **WhatsApp** | Open a person's or group's chat in WhatsApp Desktop |
| **Smart** | Multi-step commands ("open Chrome and search for DSA notes"), follow-ups ("more", "less"), polite phrasing ("can you ...") |
| **App** | Floating orb, full dashboard, tray icon, auto start with Windows, global hotkey |

### Example commands

```
Hey Mycroft
Turn the volume up                    More
Set brightness to 60 percent          Turn off Bluetooth
Open Chrome and search for DSA notes  Close YouTube
Set a timer for 10 minutes            Remind me to call Ammi at 5 pm
Add milk and eggs to my shopping list What's on my shopping list
Who is Elon Musk?                     What's the latest news?
50 dollars in rupees                  What is 15 percent of 240?
Play Kun Faya Kun                     Search DBMS on YouTube
Open Alishba's chat on WhatsApp       Give me my briefing
Turn on startup                       Goodbye
```

## Run from source

Requirements: Windows 10/11, **Python 3.11**, [Ollama](https://ollama.com), a microphone.

```powershell
git clone https://github.com/IffaZainab/ai-desktop-assistant.git
cd ai-desktop-assistant
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
ollama pull qwen2.5:3b-instruct
python -c "import openwakeword; openwakeword.utils.download_models()"
python main.py --full
```

`python main.py` starts only the floating orb; `--full` also opens the dashboard. Right-click the orb for "Open full window" and "Quit".

## How it works

```
Hey Mycroft -> record -> Whisper (speech to text) -> clean-up
   -> rule-based shortcuts (instant)  -> otherwise the local AI picks ONE tool (JSON)
   -> safety checks -> run the tool in a background thread -> speak and show the reply
```

- **Hybrid routing:** regex shortcuts handle common commands instantly and reliably. Only the rest goes to the small local model.
- **Safety guards:** a name chosen by the model must really appear in what the user said, arguments are validated, and risky tools need trigger words.
- **Plugin system:** every feature is a function with a `@tool` decorator. The router prompt, safety words and shortcuts are built from what is registered.

## Project structure

```
main.py                 entry point
build_exe.bat           builds dist\Mycroft\Mycroft.exe (PyInstaller)
Mycroft.bat             starts the app from source without a console window
core/
  agent.py              routing, safety checks, follow-ups, multi-step
  registry.py           the @tool decorator and shortcut matching
  voice.py, speech.py   wake word, recording, Whisper, text to speech
  tools.py, system_controls.py, window_control.py, whatsapp.py
  multistep.py, proactive.py, database.py, config.py
  plugins/              reminders, notes, converter, media, news, websearch, autostart, briefing
gui/                    PySide6 interface: orb, overlay, dashboard, tray, hotkey
```

## Configuration

Edit `core/config.py`:

| Setting | Meaning |
|---|---|
| `USER_NAME`, `ASSISTANT_NAME` | Name used in the greeting and for the wake word |
| `LLM_MODEL` | Ollama model, for example `qwen2.5:3b-instruct` or the faster `qwen2.5:1.5b-instruct` |
| `WHISPER_MODEL` | `small.en` (default) or `base.en` for slower laptops |
| `HOTKEY` | Global hotkey, for example `ctrl+alt+space` |
| `AUTO_BRIEFING` | `True` to hear a daily briefing at the first start of each day |
| `BATTERY_LOW`, `BATTERY_CRITICAL` | Battery warning levels |

## Add your own feature

Create `core/plugins/jokes.py`:

```python
from core.registry import tool

@tool(
    description="Tells a fun fact.",
    triggers=("fact",),
    patterns=[(r"^tell me a fun fact$", lambda m: {})],
)
def fun_fact() -> str:
    return "Honey never spoils."
```

Then add one line to `core/plugins/__init__.py`: `from core.plugins import jokes`. Restart and say "Tell me a fun fact".

## Build the .exe

```powershell
.\build_exe.bat debug    # with a console window, to see errors
.\build_exe.bat          # final version without a console
```

The result is the folder `dist\Mycroft` (run `Mycroft.exe`; copy the whole folder, not just the exe). Crashes are written to `C:\Users\<you>\.ai_assistant\error.log`.

## Troubleshooting

- **"Wake word is off":** check the internet and restart once, so the models can finish downloading.
- **"The microphone is not available":** Windows Settings, Privacy & security, Microphone: allow desktop apps. Set your microphone as the default input device.
- **"Could not reach Ollama":** start Ollama and check that `ollama list` shows your model.
- **She answers herself:** laptop speakers feed her voice back into the microphone. Use headphones.

## Known limitations

- English only for now. Urdu and Roman Urdu are planned.
- The default Windows voice is used for replies.
- Brightness control works only on laptop screens that support it.
- WhatsApp control needs WhatsApp Desktop.

## Roadmap

Urdu and Roman Urdu commands, a natural offline voice, sending WhatsApp messages, email and calendar, memory about the user, screen understanding, a settings page and an installer.

## Authors

**Iffa Zainab** (2024-CE-90) and **Alishba Imran** (2024-CE-94). AI Lab project, 5th semester. We built it together: every module was designed, debugged, tested and reviewed by both of us.

## License

MIT License, see [LICENSE](LICENSE).