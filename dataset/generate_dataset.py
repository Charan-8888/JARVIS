"""
JARVIS – LoRA Dataset Generator
================================
Generates an Alpaca-format instruction dataset covering:
  • Application launching / closing
  • File / folder management
  • Web search & URL opening
  • System control (volume, shutdown, screenshot, time)
  • Programming / code generation
  • General assistant chat
  • Memory commands
  • Automation / scheduling

Output:
  dataset/jarvis_train.json   ← HuggingFace datasets-compatible Alpaca format
  dataset/jarvis_train.jsonl  ← one JSON object per line (faster streaming)

Usage:
  python dataset/generate_dataset.py
  python dataset/generate_dataset.py --samples 5000 --out dataset/custom.json
"""

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Optional

# ── Reproducibility ───────────────────────────────────────
random.seed(42)

# ── Output paths ──────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT / "dataset"
DATASET_DIR.mkdir(exist_ok=True)

DEFAULT_JSON  = DATASET_DIR / "jarvis_train.json"
DEFAULT_JSONL = DATASET_DIR / "jarvis_train.jsonl"

# ═══════════════════════════════════════════════════════════
# 1. Raw template banks
#    Each entry: (instruction_variants, output_template)
#    Variants contain {app}, {name}, {query}, etc. placeholders.
# ═══════════════════════════════════════════════════════════

APPS = [
    "Telegram", "WhatsApp", "Discord", "Slack", "Zoom", "Skype",
    "Chrome", "Firefox", "Edge", "Brave",
    "VS Code", "PyCharm", "Notepad++", "Sublime Text",
    "Spotify", "VLC", "Netflix", "YouTube",
    "Steam", "Epic Games", "Origin",
    "File Explorer", "Task Manager", "Calculator", "Notepad",
    "PowerShell", "Command Prompt", "Terminal",
    "Word", "Excel", "PowerPoint", "Outlook", "Teams",
    "OBS", "Audacity", "GIMP", "Photoshop",
    "7-Zip", "WinRAR", "CCleaner",
    "Settings", "Control Panel",
]

FILE_NAMES = [
    "report", "notes", "main", "index", "config", "data", "summary",
    "project", "todo", "budget", "ideas", "plan", "readme", "log",
    "analysis", "results", "draft", "final", "backup", "archive",
    "test", "script", "module", "utils", "helpers", "constants",
]

EXTENSIONS = [".txt", ".py", ".md", ".json", ".csv", ".js", ".html", ".yaml", ".xml"]

FOLDER_NAMES = [
    "Projects", "AI Projects", "Work", "Personal", "Downloads backup",
    "Code", "Documents backup", "Music", "Photos", "Videos",
    "Research", "Notes", "Archive", "Temp", "Backup",
    "JARVIS", "Scripts", "Data", "Models", "Configs",
]

SEARCH_QUERIES = [
    "machine learning tutorials", "Python best practices",
    "how to use PyTorch", "RTX 3050 benchmark",
    "latest AI news", "best VS Code extensions",
    "Windows 11 tips", "how to train LoRA",
    "GPT-4 alternatives", "Ollama models list",
    "deep learning course", "transformer architecture explained",
    "how to use ChromaDB", "voice recognition Python",
    "how to automate Windows", "best local LLMs 2024",
    "pandas tutorial", "git commands cheat sheet",
    "regex patterns", "asyncio Python tutorial",
    "reinforcement learning basics", "computer vision projects",
]

WEBSITES = [
    "github.com", "stackoverflow.com", "reddit.com/r/MachineLearning",
    "huggingface.co", "youtube.com", "kaggle.com",
    "arxiv.org", "pytorch.org", "tensorflow.org",
    "openai.com", "anthropic.com", "ollama.com",
    "realpython.com", "docs.python.org", "fastapi.tiangolo.com",
]

CHAT_PAIRS = [
    ("Hello", "Hello! I'm JARVIS, your AI assistant. How can I help you today?"),
    ("What is your name?", "I'm JARVIS — Just A Rather Very Intelligent System. Your local AI voice assistant."),
    ("What can you do?", "I can open applications, manage files, search the web, control your system, answer questions, and help with programming tasks."),
    ("How are you?", "Running at full capacity! All systems are operational. How can I assist you?"),
    ("Thank you", "You're welcome. Is there anything else you need?"),
    ("Goodbye", "Goodbye! Shutting down voice mode. Have a great day."),
    ("Who made you?", "I was built locally on your machine using Python, Ollama, and various AI libraries. I am fully private and run offline."),
    ("What time is it?", "I'll check the current time for you right away."),
    ("Tell me a joke", "Why do programmers prefer dark mode? Because light attracts bugs!"),
    ("What is Python?", "Python is a high-level, interpreted programming language known for its clear syntax and versatility. It's widely used in data science, web development, and AI."),
    ("Explain machine learning", "Machine learning is a subset of AI where systems learn patterns from data to make predictions or decisions without being explicitly programmed for each task."),
    ("What is a neural network?", "A neural network is a computational model inspired by the human brain. It consists of layers of interconnected nodes that process information and learn from examples."),
    ("What is LoRA?", "LoRA stands for Low-Rank Adaptation. It's a technique for fine-tuning large language models efficiently by training only a small set of adapter parameters instead of the full model weights."),
    ("What is Ollama?", "Ollama is a tool that lets you run large language models locally on your computer, giving you full privacy and offline access to powerful AI models."),
    ("Stop", "Understood. Shutting down. Goodbye."),
    ("Clear memory", "Conversation history cleared. Starting fresh."),
]

VOLUME_LEVELS = [10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90, 100]

CODE_TASKS = [
    ("write a Python function to sort a list", "python", "sort_list"),
    ("create a script that reads a CSV file", "python", "read_csv"),
    ("write a function to reverse a string", "python", "reverse_string"),
    ("generate a hello world program in Python", "python", "hello_world"),
    ("create a class for a bank account in Python", "python", "bank_account"),
    ("write a recursive fibonacci function", "python", "fibonacci"),
    ("create a REST API with FastAPI", "python", "fastapi_app"),
    ("write a web scraper using BeautifulSoup", "python", "web_scraper"),
    ("generate a binary search algorithm", "python", "binary_search"),
    ("write a Python decorator for timing functions", "python", "timer_decorator"),
]


# ═══════════════════════════════════════════════════════════
# 2. Sample generator functions
#    Each returns one {"instruction": ..., "input": "", "output": ...} dict.
# ═══════════════════════════════════════════════════════════

def _alpaca(instruction: str, output: str, inp: str = "") -> dict:
    return {"instruction": instruction, "input": inp, "output": output}


# ── App launch ────────────────────────────────────────────
_OPEN_PHRASES = [
    "Open {app}", "Launch {app}", "Start {app}", "Run {app}",
    "Please open {app}", "Can you open {app}?",
    "Open up {app}", "Start up {app}",
    "Hey Jarvis, open {app}", "I need {app} open",
    "Open {app} for me", "Launch {app} please",
]

def gen_open_app() -> dict:
    app = random.choice(APPS)
    phrase = random.choice(_OPEN_PHRASES).format(app=app)
    return _alpaca(phrase, f"ACTION: open_application\nAPP_NAME: {app.lower()}")


# ── App close ─────────────────────────────────────────────
_CLOSE_PHRASES = [
    "Close {app}", "Quit {app}", "Kill {app}", "Exit {app}",
    "Close {app} please", "Shut down {app}",
    "Please close {app}", "Can you close {app}?",
    "Kill the {app} process",
]

def gen_close_app() -> dict:
    app = random.choice(APPS)
    phrase = random.choice(_CLOSE_PHRASES).format(app=app)
    return _alpaca(phrase, f"ACTION: close_application\nAPP_NAME: {app.lower()}")


# ── Create file ───────────────────────────────────────────
_CREATE_FILE_PHRASES = [
    "Create a file named {name}",
    "Make a new file called {name}",
    "Create {name} file",
    "New file {name}",
    "Create a {ext} file named {base}",
    "Make {name}",
    "Please create a file named {name}",
    "Create a text file called {name}",
    "I need a new file named {name}",
    "Generate file {name}",
]

def gen_create_file() -> dict:
    base = random.choice(FILE_NAMES)
    ext  = random.choice(EXTENSIONS)
    name = base + ext
    phrase = random.choice(_CREATE_FILE_PHRASES).format(name=name, base=base, ext=ext.lstrip("."))
    return _alpaca(phrase, f"ACTION: create_file\nNAME: {name}")


# ── Create folder ─────────────────────────────────────────
_CREATE_FOLDER_PHRASES = [
    "Create a folder named {name}",
    "Make a new folder called {name}",
    "Create directory {name}",
    "New folder {name}",
    "Please create folder {name}",
    "Make a directory named {name}",
    "Create a folder called {name}",
    "I need a folder named {name}",
    "Create {name} directory",
    "Make the {name} folder",
]

def gen_create_folder() -> dict:
    name = random.choice(FOLDER_NAMES)
    phrase = random.choice(_CREATE_FOLDER_PHRASES).format(name=name)
    return _alpaca(phrase, f"ACTION: create_folder\nNAME: {name}")


# ── Delete file ───────────────────────────────────────────
_DELETE_FILE_PHRASES = [
    "Delete the file {name}",
    "Remove {name}",
    "Delete {name}",
    "Please delete {name}",
    "Trash the file {name}",
    "Remove the file {name}",
    "Delete file {name} please",
    "Get rid of {name}",
]

def gen_delete_file() -> dict:
    base = random.choice(FILE_NAMES)
    ext  = random.choice(EXTENSIONS)
    name = base + ext
    phrase = random.choice(_DELETE_FILE_PHRASES).format(name=name)
    return _alpaca(phrase, f"ACTION: delete_file\nNAME: {name}")


# ── Web search ────────────────────────────────────────────
_SEARCH_PHRASES = [
    "Search for {query}",
    "Google {query}",
    "Search {query} on the web",
    "Look up {query}",
    "Search the internet for {query}",
    "Find information about {query}",
    "Can you search for {query}?",
    "Search online for {query}",
    "Look up information on {query}",
    "Browse for {query}",
]

def gen_web_search() -> dict:
    query  = random.choice(SEARCH_QUERIES)
    phrase = random.choice(_SEARCH_PHRASES).format(query=query)
    return _alpaca(phrase, f"ACTION: web_search\nQUERY: {query}")


# ── Open URL ──────────────────────────────────────────────
_URL_PHRASES = [
    "Open {url}",
    "Go to {url}",
    "Navigate to {url}",
    "Visit {url}",
    "Open the website {url}",
    "Take me to {url}",
    "Browse to {url}",
    "Open {url} in the browser",
]

def gen_open_url() -> dict:
    url    = random.choice(WEBSITES)
    phrase = random.choice(_URL_PHRASES).format(url=url)
    return _alpaca(phrase, f"ACTION: open_url\nURL: https://{url}")


# ── Volume control ────────────────────────────────────────
_VOLUME_PHRASES = [
    "Set volume to {level}",
    "Volume {level} percent",
    "Set the volume to {level} percent",
    "Turn the volume up to {level}",
    "Change volume to {level}",
    "Set audio to {level} percent",
    "Volume level {level}",
    "Put volume at {level}",
]

def gen_set_volume() -> dict:
    level  = random.choice(VOLUME_LEVELS)
    phrase = random.choice(_VOLUME_PHRASES).format(level=level)
    return _alpaca(phrase, f"ACTION: set_volume\nLEVEL: {level}")


def gen_mute_volume() -> dict:
    phrases = [
        "Mute the volume", "Mute audio", "Silence the sound",
        "Please mute", "Turn off sound", "Mute please",
    ]
    return _alpaca(random.choice(phrases), "ACTION: set_volume\nMUTE: true")


def gen_unmute_volume() -> dict:
    phrases = [
        "Unmute the volume", "Unmute audio", "Turn sound back on",
        "Restore audio", "Unmute please", "Turn the sound on",
    ]
    return _alpaca(random.choice(phrases), "ACTION: set_volume\nUNMUTE: true")


# ── System control ────────────────────────────────────────
def gen_screenshot() -> dict:
    phrases = [
        "Take a screenshot", "Capture my screen", "Screenshot please",
        "Take a screen capture", "Grab a screenshot",
        "Can you take a screenshot?", "Capture the screen",
    ]
    return _alpaca(random.choice(phrases), "ACTION: screenshot")


def gen_get_time() -> dict:
    phrases = [
        "What time is it?", "What's the current time?",
        "Tell me the time", "What is today's date?",
        "What day is it?", "What's the date today?",
        "Current time please", "What time is it right now?",
    ]
    return _alpaca(random.choice(phrases), "ACTION: get_time")


def gen_shutdown() -> dict:
    phrases = [
        "Shutdown the computer", "Turn off the PC",
        "Shut down the system", "Power off",
        "Please shut down the computer", "Turn off my PC",
    ]
    return _alpaca(random.choice(phrases), "ACTION: shutdown_pc")


def gen_restart() -> dict:
    phrases = [
        "Restart the computer", "Reboot the system",
        "Restart my PC", "Reboot the PC",
        "Please restart", "Restart Windows",
    ]
    return _alpaca(random.choice(phrases), "ACTION: restart_pc")


def gen_sleep() -> dict:
    phrases = [
        "Put the PC to sleep", "Sleep mode",
        "Put the computer to sleep", "Hibernate the PC",
        "Go to sleep mode", "Sleep the system",
    ]
    return _alpaca(random.choice(phrases), "ACTION: sleep_pc")


# ── Memory commands ───────────────────────────────────────
MEMORY_ITEMS = [
    ("name", "Alex"), ("favorite language", "Python"),
    ("work project", "JARVIS"), ("birthday", "March 15"),
    ("email", "user@example.com"), ("phone", "555-0100"),
    ("favorite color", "blue"), ("home city", "Istanbul"),
    ("wake word", "Hey Jarvis"), ("model", "qwen2.5"),
]

def gen_remember() -> dict:
    key, value = random.choice(MEMORY_ITEMS)
    phrases = [
        f"Remember that my {key} is {value}",
        f"Note that my {key} is {value}",
        f"Save that my {key} is {value}",
        f"Remember {key} is {value}",
        f"Store this: my {key} is {value}",
    ]
    return _alpaca(
        random.choice(phrases),
        f"ACTION: remember\nKEY: {key}\nVALUE: {value}"
    )


def gen_forget() -> dict:
    key, _ = random.choice(MEMORY_ITEMS)
    phrases = [
        f"Forget my {key}", f"Delete my {key} from memory",
        f"Remove {key} from memory", f"Clear my {key}",
    ]
    return _alpaca(random.choice(phrases), f"ACTION: forget\nKEY: {key}")


def gen_recall() -> dict:
    key, value = random.choice(MEMORY_ITEMS)
    phrases = [
        f"What is my {key}?", f"Do you remember my {key}?",
        f"Recall my {key}", f"What's my {key}?",
    ]
    return _alpaca(
        random.choice(phrases),
        f"ACTION: recall\nQUERY: {key}\nRESULT: {value}"
    )


# ── Code generation ───────────────────────────────────────
def gen_code_request() -> dict:
    task, lang, fname = random.choice(CODE_TASKS)
    phrases = [
        f"Can you {task}?",
        f"Please {task}",
        f"Write code to {task}",
        f"Help me {task}",
        f"Generate a {lang} script that will {task}",
        f"I need you to {task}",
    ]
    return _alpaca(
        random.choice(phrases),
        f"ACTION: generate_code\nLANGUAGE: {lang}\nDESCRIPTION: {task}\nFILENAME: {fname}.{lang[:2]}"
    )


# ── General chat ──────────────────────────────────────────
def gen_chat() -> dict:
    instruction, output = random.choice(CHAT_PAIRS)
    return _alpaca(instruction, output)


# ── List files ────────────────────────────────────────────
def gen_list_files() -> dict:
    paths = ["Desktop", "Downloads", "Documents", "C:/Projects", "D:/Work"]
    phrases = [
        "List files on my {path}",
        "Show files in {path}",
        "What files are on my {path}?",
        "List the contents of {path}",
        "Show me what's in {path}",
    ]
    path   = random.choice(paths)
    phrase = random.choice(phrases).format(path=path)
    return _alpaca(phrase, f"ACTION: list_files\nPATH: {path}")


# ── YouTube search ────────────────────────────────────────
def gen_youtube_search() -> dict:
    queries = [
        "lofi music", "Python tutorial", "AI news",
        "gaming highlights", "how to use Ollama",
        "LoRA training tutorial", "machine learning basics",
    ]
    phrases = [
        "Search YouTube for {q}",
        "Find {q} on YouTube",
        "Play {q} on YouTube",
        "YouTube search {q}",
        "Look up {q} on YouTube",
    ]
    q      = random.choice(queries)
    phrase = random.choice(phrases).format(q=q)
    return _alpaca(phrase, f"ACTION: web_search\nQUERY: {q}\nENGINE: youtube")


# ── Clear memory ──────────────────────────────────────────
def gen_clear_memory() -> dict:
    phrases = [
        "Clear the conversation history",
        "Reset our conversation",
        "Clear memory",
        "Wipe the conversation",
        "Start fresh",
        "Clear all chat history",
        "Reset conversation memory",
    ]
    return _alpaca(random.choice(phrases), "ACTION: clear_memory")


# ── Describe screen ───────────────────────────────────────
def gen_describe_screen() -> dict:
    phrases = [
        "What's on my screen?",
        "Describe my screen",
        "What do you see on the display?",
        "Analyse my screen",
        "What is on the monitor?",
        "Look at my screen and describe it",
    ]
    return _alpaca(random.choice(phrases), "ACTION: describe_screen")


# ═══════════════════════════════════════════════════════════
# 3. Weighted sample distribution
# ═══════════════════════════════════════════════════════════

# (generator_function, relative_weight)
GENERATORS = [
    (gen_open_app,       20),
    (gen_close_app,       8),
    (gen_create_file,    12),
    (gen_create_folder,   8),
    (gen_delete_file,     5),
    (gen_web_search,     12),
    (gen_open_url,        8),
    (gen_set_volume,      5),
    (gen_mute_volume,     3),
    (gen_unmute_volume,   3),
    (gen_screenshot,      4),
    (gen_get_time,        4),
    (gen_shutdown,        2),
    (gen_restart,         2),
    (gen_sleep,           2),
    (gen_remember,        5),
    (gen_forget,          2),
    (gen_recall,          3),
    (gen_code_request,    6),
    (gen_chat,           15),
    (gen_list_files,      4),
    (gen_youtube_search,  6),
    (gen_clear_memory,    3),
    (gen_describe_screen, 2),
]

_fns, _weights = zip(*GENERATORS)


def generate_dataset(n: int = 4000) -> list[dict]:
    """Generate n training samples with weighted category distribution."""
    samples = []

    # First pass: ensure at least 10 samples from EVERY category
    for fn in _fns:
        for _ in range(10):
            samples.append(fn())

    # Second pass: weighted random fill to target n
    remaining = n - len(samples)
    for _ in range(remaining):
        fn = random.choices(_fns, weights=_weights, k=1)[0]
        samples.append(fn())

    # Shuffle
    random.shuffle(samples)
    return samples


# ═══════════════════════════════════════════════════════════
# 4. Main
# ═══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="JARVIS LoRA Dataset Generator")
    parser.add_argument("--samples", type=int, default=4000,
                        help="Number of training samples to generate (default: 4000)")
    parser.add_argument("--out", type=str, default=str(DEFAULT_JSON),
                        help="Output JSON file path")
    args = parser.parse_args()

    out_json  = Path(args.out)
    out_jsonl = out_json.with_suffix(".jsonl")

    print(f"[JARVIS Dataset] Generating {args.samples} training samples…")
    samples = generate_dataset(args.samples)

    # ── Write JSON (HuggingFace datasets compatible) ───────
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(samples, f, indent=2, ensure_ascii=False)
    print(f"  ✓ Saved {len(samples)} samples → {out_json}")

    # ── Write JSONL ────────────────────────────────────────
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for sample in samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")
    print(f"  ✓ Saved JSONL              → {out_jsonl}")

    # ── Print category summary ─────────────────────────────
    print("\n[Category Distribution]")
    from collections import Counter
    actions = Counter()
    for s in samples:
        first_line = s["output"].split("\n")[0]
        actions[first_line] += 1
    for action, count in actions.most_common():
        print(f"  {action:<30} {count:>5}  ({count/len(samples)*100:.1f}%)")

    print(f"\n[Done] Dataset ready for training.")
    print(f"  Next step: python training/train_lora.py")


if __name__ == "__main__":
    main()
