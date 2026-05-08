<div align="center">

# 🤖 JARVIS
### Just A Rather Very Intelligent System

**A fully local, offline AI voice assistant for Windows — built by me, running on your hardware, never phoning home.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?style=for-the-badge&logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![Ollama](https://img.shields.io/badge/AI-Ollama-FF6C37?style=for-the-badge)](https://ollama.com/)
[![Whisper](https://img.shields.io/badge/STT-Whisper-412991?style=for-the-badge)](https://github.com/openai/whisper)
[![License](https://img.shields.io/badge/License-MIT-22C55E?style=for-the-badge)](LICENSE)
[![Status](https://img.shields.io/badge/Status-Active-22C55E?style=for-the-badge)]()

---

*"Sometimes you gotta run before you can walk." — Tony Stark*

</div>

---

## 🧠 What is JARVIS?

JARVIS is a **fully offline, locally-run AI voice assistant** I built for Windows. It runs entirely on your own PC — no cloud, no API keys, no subscriptions, no data leaving your machine.

It listens for a wake word ("**Hey Jarvis**"), understands your voice commands using OpenAI Whisper, thinks using a local LLM via Ollama (like Qwen2.5 or LLaMA 3), and speaks back using a local TTS engine.

Beyond chatting, JARVIS can **control your PC** — open apps, manage files, search the web, take screenshots, control the mouse and keyboard, remember things you tell it, write and save code, and more.

---

## ✨ Feature Overview

| Category | What JARVIS Can Do |
|---|---|
| 🎙️ **Wake Word** | Listens passively for "Hey Jarvis" using `openwakeword` (fully offline) or Porcupine |
| 🗣️ **Speech Recognition** | Transcribes your voice using OpenAI Whisper running locally |
| 🧠 **AI Reasoning** | Powered by Ollama — use `qwen2.5`, `llama3`, or any local model |
| 🔊 **Text-to-Speech** | `pyttsx3` (offline, instant) or `edge-tts` (higher quality) |
| 💾 **Short-Term Memory** | Remembers your conversation context for the session |
| 🗄️ **Long-Term Memory** | Stores facts and preferences in ChromaDB — persistent across restarts |
| 💻 **System Control** | Open/close apps, shutdown, restart, sleep, volume, screenshots |
| 🖱️ **Desktop Automation** | Full PyAutoGUI integration — mouse, keyboard, window focus, app workflows |
| 🌐 **Web Commands** | Google/YouTube search, open URLs in browser |
| 📁 **File Management** | Create, delete, list files and folders |
| 💬 **Code Assistant** | Ask JARVIS to write code — it saves it to a file automatically |
| 🔍 **Vision System** | Describe the screen using OpenCV + Ollama vision |
| 🧩 **Plugin System** | Drop-in Python plugins with regex-based trigger patterns |
| 🤖 **Agent Mode** | Give JARVIS a high-level goal and it plans and executes it step by step |
| 🖥️ **GUI Dashboard** | PyQt5 real-time dashboard with waveform, log view, and command panel |
| 🧪 **Test Suite** | Full pytest suite covering intent, memory, commands, plugins, and agents |

---

## 🏗️ Architecture

```
Microphone Input
      │
      ▼
┌─────────────────────┐
│  Wake Word Detector │  openwakeword / Porcupine
│  "Hey Jarvis"       │
└──────────┬──────────┘
           │ activated
           ▼
┌─────────────────────┐
│  Speech Recognition │  OpenAI Whisper (local)
│  → plain text       │
└──────────┬──────────┘
           │ raw text
           ▼
┌─────────────────────────────────────────────────┐
│               Plugin Dispatcher                  │
│  (regex patterns — checked first, highest prio) │
└──────────┬──────────────────────────────────────┘
           │ no match → fall through
           ▼
┌─────────────────────────────────────────────────┐
│              Reasoning Engine                    │
│  Classifies intent: command / chat / agent       │
│  → action + args struct                          │
└──────┬──────────────────────────┬────────────────┘
       │ command                  │ chat / unknown
       ▼                          ▼
┌─────────────┐          ┌────────────────────┐
│  Command    │          │  AI Brain (Ollama) │
│  Router     │          │  + Memory context  │
│  sys/file/  │          │  Short + Long term │
│  browser/   │          └────────┬───────────┘
│  automation │                   │
└──────┬──────┘                   │
       └────────────┬─────────────┘
                    │ response text
                    ▼
           ┌────────────────┐
           │  TTS → Speaker │  pyttsx3 / edge-tts
           └────────────────┘
```

---

## 📁 Project Structure

```
JARVIS/
│
├── main.py                    # Entry point — voice / text / GUI / agent modes
├── requirements.txt           # All Python dependencies
├── install.bat                # One-click setup script
├── run.bat                    # Launch script with mode flags
├── .env.example               # Config template (copy to .env)
├── .gitignore
│
├── brain/
│   ├── ai_engine.py           # Ollama LLM interface + multi-model routing
│   ├── reasoning.py           # Intent classifier (command vs. chat)
│   ├── agent.py               # Autonomous agent — plan + execute goals
│   └── lora_engine.py         # LoRA fine-tuned model integration (optional)
│
├── speech/
│   ├── wake_word.py           # Wake word detection (openwakeword / Porcupine)
│   └── speech_recognition.py  # Whisper STT
│
├── tts/
│   └── speak.py               # TTS engine wrapper (pyttsx3 / edge-tts)
│
├── memory/
│   ├── short_term.py          # In-session conversation history (deque)
│   ├── long_term.py           # Persistent memory API (remember/recall/forget)
│   └── memory_db.py           # ChromaDB client + sentence-transformers embeddings
│
├── commands/
│   ├── system_commands.py     # App control, shutdown, volume, screenshots
│   ├── browser_commands.py    # Open URLs, web search
│   ├── file_commands.py       # File & folder management
│   ├── code_commands.py       # Code generation + file saving
│   ├── search_commands.py     # Live web search via requests
│   ├── automation_commands.py # Full PyAutoGUI desktop automation
│   └── vision_commands.py     # Screen description via OpenCV + Ollama
│
├── plugins/
│   ├── __init__.py            # Plugin registry, loader, and dispatcher
│   ├── automation.py          # PyAutoGUI plugin patterns
│   ├── calculator.py          # Calculator automation plugin
│   ├── clipboard.py           # Clipboard read/write plugin
│   ├── jokes.py               # Joke plugin
│   ├── system_info.py         # CPU/RAM/disk info plugin
│   ├── timer.py               # Timer and alarm plugin
│   └── watcher.py             # Hot-reload watcher (dev mode)
│
├── gui/
│   ├── dashboard.py           # PyQt5 main dashboard window
│   └── widgets.py             # Custom Qt widgets (waveform, log panel)
│
├── config/
│   └── settings.py            # Central config — loads from .env
│
├── utils/
│   └── helpers.py             # Logger, banner, confirmation prompts
│
├── training/
│   ├── train_lora.py          # LoRA fine-tuning script (QLoRA, RTX 4060)
│   ├── test_model.py          # Model inference testing
│   └── requirements_lora.txt  # Extra deps for LoRA training
│
├── dataset/
│   └── generate_dataset.py    # Dataset generator for JARVIS fine-tuning
│
├── tests/
│   ├── test_agent.py
│   ├── test_commands.py
│   ├── test_intent.py
│   ├── test_memory.py
│   ├── test_plugins.py
│   └── test_code_search.py
│
├── data/
│   └── chroma_db/             # ChromaDB persistent vector store
│
└── logs/                      # Auto-created runtime logs
```

---

## 🚀 Getting Started

### Prerequisites

Make sure the following are installed **before** running the setup script:

| Tool | Why | Download |
|---|---|---|
| **Python 3.10 or 3.11** | Core runtime | [python.org](https://www.python.org/downloads/) |
| **Ollama** | Runs the local LLM | [ollama.com](https://ollama.com/download) |
| **FFmpeg** | Required by Whisper for audio decoding | `winget install Gyan.FFmpeg` |

After installing Ollama, pull your preferred AI model (only needed once):

```bat
ollama pull qwen2.5
```

> You can also use `llama3`, `mistral`, `phi3`, or any other model supported by Ollama.

---

### 1. Clone / Download

```bat
git clone https://github.com/yourusername/JARVIS.git
cd JARVIS
```

Or just download and extract the ZIP — then open a terminal in the `JARVIS` folder.

---

### 2. Install

Run the one-click setup script:

```bat
install.bat
```

This will:
- Check Python, Ollama, and FFmpeg
- Create a Python virtual environment (`venv/`)
- Install all required packages from `requirements.txt`
- Copy `.env.example` → `.env` (if `.env` doesn't exist yet)
- Create the required folders (`logs/`, `data/chroma_db/`, `models/`)

---

### 3. Configure

Open `.env` and adjust settings to your preference:

```env
# AI Model
JARVIS_MODEL=qwen2.5            # Any Ollama model you've pulled
JARVIS_FALLBACK_MODEL=llama3    # Fallback if primary model is unavailable
OLLAMA_HOST=http://localhost:11434

# Speech Recognition
WHISPER_MODEL=base              # tiny | base | small | medium | large

# Wake Word
WAKE_WORD=hey jarvis
PICOVOICE_ACCESS_KEY=           # Leave blank to use openwakeword (free)

# Text-to-Speech
TTS_ENGINE=pyttsx3              # pyttsx3 | edge-tts
TTS_VOICE_RATE=175
EDGE_TTS_VOICE=en-US-GuyNeural

# Memory
SHORT_TERM_LIMIT=10
CHROMA_DB_PATH=./data/chroma_db
EMBEDDING_MODEL=all-MiniLM-L6-v2

# Logging
LOG_LEVEL=INFO
LOG_DIR=./logs

# Safety
CONFIRM_DANGEROUS=true          # Ask before shutdown, delete, restart
```

---

### 4. Run

```bat
# Default — voice mode (say "Hey Jarvis" to activate)
run.bat

# Text-only mode (no microphone needed — great for testing)
run.bat --text

# PyQt5 GUI dashboard
run.bat --gui

# Autonomous agent mode (give JARVIS a goal)
run.bat --agent
```

---

## 🗣️ Voice Command Reference

Say **"Hey Jarvis"** to wake JARVIS, then speak your command.

### 💻 System Control
```
"Open Chrome"
"Open Notepad"
"Close Spotify"
"Take a screenshot"
"Set volume to 60"
"Mute the volume"
"Shutdown the computer"
"Restart the PC"
"Sleep"
"What time is it"
"Lock the screen"
```

### 🌐 Web & Browser
```
"Search for Python tutorials"
"Open YouTube"
"Search YouTube for lo-fi music"
"Open google.com"
```

### 📁 File Management
```
"Create a file called notes.txt"
"Create a folder called Projects"
"Delete the file temp.txt"
"List files on the Desktop"
```

### 🖱️ Desktop Automation
```
"Move mouse to 500 300"
"Click at 800 400"
"Right-click at 200 500"
"Double-click at 960 540"
"Type hello world"
"Press enter"
"Press Ctrl+S"
"Save"
"Undo"
"Copy"
"Paste"
"Open Calculator and compute 25 times 4"
"Open VS Code and write a Python script"
"Focus Chrome"
"List open windows"
"Scroll down"
"Scroll up 5"
```

### 🧠 Memory
```
"Remember my name is Alex"
"Remember my email is alex@example.com"
"What is my name"
"What do you know about me"
"Forget my email"
"Clear memory"
```

### 💬 Code Assistant
```
"Write a Python function to reverse a string"
"Write a JavaScript function to fetch JSON from an API"
"Write a sorting algorithm in Python"
```

### 🔍 Vision
```
"Describe the screen"
"What's on my screen"
```

### 🤖 Agent Mode
```
"Research the top 5 Python web frameworks and summarise them"
"Create a folder called Project X and put a README file in it"
```

### ⚙️ Plugin Commands
```
"What time is it"
"Tell me a joke"
"What's the CPU usage"
"Set a timer for 5 minutes"
"Copy to clipboard: Hello World"
"Read clipboard"
```

### 🛑 Stop
```
"Stop"
"Exit"
"Quit"
"Goodbye"
```

---

## 🧩 Plugin System

JARVIS has a drop-in plugin system. You can add new commands without touching `main.py`.

**Create a plugin** — drop a `.py` file into `plugins/`:

```python
# plugins/weather.py

from plugins import plugin

@plugin(
    name="weather",
    patterns=[
        r"weather (?:in|for) (.+)",
        r"what.+weather.+in (.+)",
    ],
    description="Get weather for a city",
    priority=30,  # lower = checked first
)
def handle_weather(text: str, match) -> str:
    city = match.group(1).strip()
    # Integrate a weather API here
    return f"Checking weather in {city}... (connect your API)"
```

JARVIS auto-discovers and loads it at startup. No restart needed if you're using `--watch` mode.

**List active plugins:**
```
"Hey Jarvis, what plugins do you have"
```

---

## ⚙️ Running Modes

| Mode | Command | Best For |
|---|---|---|
| **Voice** | `run.bat` | Normal hands-free use |
| **Text** | `run.bat --text` | Testing without a mic, SSH sessions |
| **GUI** | `run.bat --gui` | Monitoring JARVIS with a visual dashboard |
| **Agent** | `run.bat --agent` | Giving JARVIS a multi-step autonomous goal |

You can also pass modes directly to Python:

```bat
venv\Scripts\activate
python main.py --text
python main.py --gui
python main.py --agent
```

---

## 🧪 Running Tests

```bat
venv\Scripts\activate
python -m pytest tests/ -v
```

The test suite covers:
- Intent classification accuracy
- Short-term and long-term memory
- Command execution (mocked OS calls)
- Plugin loading and dispatch
- Agent step planning
- Code search and extraction

---

## 🔒 Security & Safety

- **All AI runs locally** — no data is ever sent to OpenAI, Google, or any external server
- **No API keys required** (except optional Porcupine wake word — `openwakeword` is the free default)
- **Dangerous commands are guarded** — shutdown, restart, delete, and file operations that are destructive require a confirmation prompt when `CONFIRM_DANGEROUS=true` (default)
- **PyAutoGUI fail-safe** — move your mouse to the top-left corner `(0, 0)` at any time to abort automation

---

## 🛣️ Roadmap

- [x] Wake word detection (openwakeword + Porcupine)
- [x] Local speech-to-text (Whisper)
- [x] Local LLM reasoning (Ollama)
- [x] Text-to-speech (pyttsx3 + edge-tts)
- [x] Short-term conversation memory
- [x] Long-term persistent memory (ChromaDB)
- [x] System control commands
- [x] Browser & web search commands
- [x] File & folder management
- [x] Code generation assistant
- [x] Desktop automation (PyAutoGUI)
- [x] Vision system (OpenCV + Ollama)
- [x] Plugin system with hot-reload
- [x] Autonomous agent mode
- [x] PyQt5 GUI dashboard
- [x] LoRA fine-tuning pipeline (QLoRA, RTX 4060)
- [ ] Wake word custom training (personal "Hey Jarvis" voice model)
- [ ] Multi-monitor support
- [ ] Home automation integrations (Home Assistant, smart lights)
- [ ] Scheduled tasks / reminders
- [ ] Email & calendar integration (local only)

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.10+ |
| Local LLM | [Ollama](https://ollama.com/) (`qwen2.5`, `llama3`, etc.) |
| Speech-to-Text | [OpenAI Whisper](https://github.com/openai/whisper) |
| Wake Word | [openwakeword](https://github.com/dscripka/openWakeWord) / [Porcupine](https://picovoice.ai/) |
| Text-to-Speech | [pyttsx3](https://pyttsx3.readthedocs.io/) / [edge-tts](https://github.com/rany2/edge-tts) |
| Memory / Vector DB | [ChromaDB](https://www.trychroma.com/) + [sentence-transformers](https://www.sbert.net/) |
| Desktop Automation | [PyAutoGUI](https://pyautogui.readthedocs.io/) + Win32 ctypes |
| GUI | [PyQt5](https://www.riverbankcomputing.com/software/pyqt/) |
| Vision | [OpenCV](https://opencv.org/) + Pillow |
| Terminal UI | [Rich](https://github.com/Textualize/rich) |
| Testing | [pytest](https://pytest.org/) |
| LoRA Fine-tuning | [Transformers](https://huggingface.co/docs/transformers) + [PEFT](https://github.com/huggingface/peft) + [TRL](https://github.com/huggingface/trl) |

---

## ❓ Troubleshooting

**JARVIS says "I can't connect to my AI model"**
→ Make sure Ollama is running: `ollama serve`
→ Pull a model if you haven't: `ollama pull qwen2.5`

**Wake word isn't triggering**
→ Check your microphone is set as default in Windows Sound settings
→ Try lowering wake word sensitivity in `speech/wake_word.py`
→ Use `--text` mode to verify the rest works fine

**Whisper is very slow**
→ Change `WHISPER_MODEL=tiny` in `.env` for a much faster (slightly less accurate) model

**PyAutoGUI automation doesn't work / wrong window**
→ Move your mouse to `(0, 0)` top-left corner to trigger the fail-safe and abort
→ Make sure the target app is visible and not minimised

**ChromaDB or sentence-transformers errors on first run**
→ These download embedding models on first use — needs internet once. After that, fully offline.

**`install.bat` fails with package errors**
→ Try installing manually: `pip install -r requirements.txt`
→ Some packages (like `pyaudio`) need Visual C++ build tools on Windows

---

## 📄 License

MIT License — use it, modify it, share it, build on it. Just keep it local. 🔒

---

<div align="center">

Built with ❤️ and a lot of coffee.

*JARVIS isn't a product. It's a project. It's mine, and now it can be yours too.*

</div>
