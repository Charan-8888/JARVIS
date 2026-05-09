"""
JARVIS – Main Entry Point

Usage:
    python main.py            # voice mode (default)
    python main.py --gui      # PyQt5 GUI dashboard
    python main.py --text     # text-only / REPL mode (no mic needed)
"""

import sys
import signal
import argparse

from rich.console import Console
from utils.helpers import logger, print_banner, status, success, warn, error

console = Console()


# ── Argument parsing ──────────────────────────────────────
def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="JARVIS – Fully Local AI Voice Assistant")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--gui",   action="store_true", help="Launch PyQt5 GUI dashboard")
    group.add_argument("--text",  action="store_true", help="Text-only REPL mode (no microphone)")
    group.add_argument("--agent", action="store_true", help="One-shot autonomous agent mode")
    return parser.parse_args()


# ── Shared process function ────────────────────────────────
def process_input(
    text: str,
    reasoner, ai, stm, ltm,
    is_code_request, build_code_prompt, extract_code_blocks,
    web_search, is_search_request,
) -> str:
    """
    Classify and execute user input. Returns a response string.
    Returns "__STOP__" when the user wants to quit.
    """
    from commands import system_commands as sys_cmd
    from commands import browser_commands as browser_cmd
    from commands import file_commands as file_cmd
    from plugins import dispatch as plugin_dispatch
    from config.settings import LORA_MODE, LORA_PATH, LORA_BASE_MODEL, LORA_4BIT
    from core.permissions import list_always_allow, clear_always_allow, get_audit_log
    from brain.goal_engine import process_goal
    from core.contact_manager import parse_contact_command

    # ── LoRA routing (when enabled in .env) ─────────────────
    if LORA_MODE in ("hybrid", "standalone") and LORA_PATH:
        from brain.lora_engine import LoRAEngine, dispatch_action

        # Use a module-level cached engine so the model loads only once
        if not hasattr(process_input, "_lora_engine"):
            from pathlib import Path as _P
            if _P(LORA_PATH).exists():
                process_input._lora_engine = LoRAEngine(
                    lora_path=LORA_PATH,
                    base_model=LORA_BASE_MODEL,
                    load_in_4bit=LORA_4BIT,
                )
                logger.info(f"[LoRA] Engine initialised ({LORA_MODE} mode).")
            else:
                process_input._lora_engine = None
                logger.warning(f"[LoRA] LORA_PATH not found: {LORA_PATH}. Falling back to Ollama.")

        lora_engine = getattr(process_input, "_lora_engine", None)

        if lora_engine is not None:
            result = lora_engine.infer(text)

            if result.is_command:
                # LoRA classified this as a structured command → execute it
                response = dispatch_action(result)
                if response == "__STOP__":
                    return "__STOP__"
                return response

            elif LORA_MODE == "standalone":
                # No command detected AND standalone → use LoRA chat response
                return result.text

            # HYBRID + no command → fall through to Ollama chat below

    # ── ⚡ Goal Intelligence Engine (GIE) — FIRST priority ──
    # Understands high-level natural language goals:
    # "message John I'll be late" → opens WhatsApp, finds John, sends message
    # "play Blinding Lights" → opens Spotify, searches and plays
    # "navigate to airport" → opens Google Maps with directions
    # Runs BEFORE LoRA / plugins so natural language wins.
    goal_response = process_goal(text, ai=ai)
    if goal_response is not None:
        return goal_response

    # ── Contact management (quick path) ───────────────────
    contact_response = parse_contact_command(text)
    if contact_response is not None:
        return contact_response

    # ── Plugin system (highest priority) ────────────────────
    plugin_response = plugin_dispatch(text)
    if plugin_response is not None:
        return plugin_response

    # ── Code request ───────────────────────────────────────
    if is_code_request(text):
        prompt   = build_code_prompt(text)
        response = ai.chat(prompt)
        blocks   = extract_code_blocks(response)
        if blocks:
            from commands.code_commands import save_code_to_file
            path = save_code_to_file(blocks[0]["code"], blocks[0]["language"])
            return response + f"\n\n[Saved to: {path}]"
        return response

    # ── Live web search ────────────────────────────────────
    if is_search_request(text):
        return web_search(text)

    # ── Intent classification ──────────────────────────────
    intent = reasoner.classify(text)
    act    = intent.action
    arg    = intent.args
    t      = intent.type

    if act == "stop":           return "__STOP__"
    if act == "clear_memory":   stm.clear(); return "Conversation memory cleared."
    if act == "get_time":       return sys_cmd.get_time_and_date()
    if act == "screenshot":     return sys_cmd.take_screenshot()
    if act == "shutdown":       return sys_cmd.shutdown_pc()
    if act == "restart":        return sys_cmd.restart_pc()
    if act == "sleep":          return sys_cmd.sleep_pc()
    if act == "volume":
        return sys_cmd.set_volume(
            level=arg.get("level"),
            mute=arg.get("mute", False),
            unmute=arg.get("unmute", False),
        )
    if act == "open_app":       return sys_cmd.open_application(arg.get("app", ""))
    if act == "close_app":      return sys_cmd.close_application(arg.get("app", ""))
    if act == "open_url":       return browser_cmd.open_url(arg.get("url", ""))
    if act == "search_web":     return browser_cmd.search_web(arg.get("query", ""), arg.get("engine", "google"))
    if act == "create_file":    return file_cmd.create_file(arg.get("name", ""))
    if act == "create_folder":  return file_cmd.create_folder(arg.get("name", ""))
    if act == "delete_file":    return file_cmd.delete_file(arg.get("name", ""))
    if act == "list_files":     return file_cmd.list_directory(arg.get("path", "Desktop"))
    if act == "switch_model":
        ok = ai.switch_model(arg.get("model", ""))
        return f"Switched to {arg['model']}." if ok else f"Model '{arg['model']}' not available."
    if act == "describe_screen":
        from commands.vision_commands import VisionSystem
        return VisionSystem().describe_screen(ai)
    if act == "list_plugins":
        from plugins import list_plugins
        entries = list_plugins()
        return ("Active plugins: " + ", ".join(e["name"] for e in entries) + ".") if entries else "No plugins loaded."

    # ── Permission management ──────────────────────────────
    import re as _re
    _perm_text = text.lower().strip()
    if _re.search(r"\b(list|show|what).{0,20}\b(always.allow|permission rules?)\b", _perm_text):
        return list_always_allow()
    if _re.search(r"\b(clear|reset|remove all).{0,20}\b(always.allow|permission rules?)\b", _perm_text):
        return clear_always_allow()
    if _re.search(r"\b(show|view|display|what).{0,20}\b(audit|permission).{0,20}\b(log|history)\b", _perm_text):
        return get_audit_log(last_n=15)

    # ── Agent / autonomous mode ────────────────────────────
    if intent.type == "agent" or act == "run_agent":
        from brain.agent import Agent

        def _dispatcher(cmd_text: str) -> str:
            return process_input(
                cmd_text, reasoner, ai, stm, ltm,
                is_code_request, build_code_prompt, extract_code_blocks,
                web_search, is_search_request,
            )

        goal = intent.args.get("goal", text)
        agent = Agent(ai, reasoner, _dispatcher)
        console.print(f"[bold magenta]⚙ Agent mode — goal:[/bold magenta] {goal}")
        return agent.run(goal)

    if t == "memory":
        if act == "remember":
            ltm.remember(arg.get("key", "note"), arg.get("value", ""))
            return f"Got it. I'll remember that {arg.get('key')} is {arg.get('value')}."
        if act == "forget":
            ltm.forget(arg.get("key", ""))
            return f"I've forgotten '{arg.get('key')}'."
        if act == "recall":
            results = ltm.recall(arg.get("query", ""))
            return ("Here's what I remember: " + "; ".join(results)) if results else "I don't have anything stored about that."

    # ── Automation intents (PyAutoGUI) ────────────────────
    # These are dispatched through the plugin layer so the plugin
    # regexes handle the detailed parsing (expression, coordinates, etc.)
    if intent.type == "automation":
        plugin_response = plugin_dispatch(text)
        if plugin_response is not None:
            return plugin_response
        # Fallback messages if no plugin matched (shouldn't normally happen)
        _auto_fallbacks = {
            "calculator":   "Please say 'open calculator and compute <expression>'.",
            "vscode_write": "Please say 'open VS Code and write a <language> program'.",
            "keyboard":     "Please say 'press <key>' or a specific action like 'save'.",
            "type_text":    "Please say 'type <your text here>'.",
            "mouse":        "Please say 'move mouse to <x> <y>' or 'click at <x> <y>'.",
        }
        return _auto_fallbacks.get(act, "Automation command not recognised.")

    # Default: AI chat
    return ai.chat(text)



# ── Voice mode ────────────────────────────────────────────
def run_voice() -> None:
    from speech.wake_word import WakeWordDetector
    from speech.speech_recognition import SpeechRecognizer
    from tts.speak import speak
    from brain.ai_engine import AIEngine
    from brain.reasoning import ReasoningEngine
    from memory.short_term import ShortTermMemory
    from memory.long_term import LongTermMemory
    from commands.code_commands import is_code_request, build_code_prompt, extract_code_blocks
    from commands.search_commands import web_search, is_search_request
    from plugins import load_plugins

    load_plugins()

    stm      = ShortTermMemory()
    ltm      = LongTermMemory()
    reasoner = ReasoningEngine()
    ai       = AIEngine(stm, ltm)
    stt      = SpeechRecognizer()
    detector = WakeWordDetector()

    running  = [True]

    def _exit(*_):
        console.print("\n[bold yellow]Interrupt received. Shutting down…[/bold yellow]")
        running[0] = False
        detector.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _exit)

    speak("JARVIS online. Say 'Hey Jarvis' to begin.")
    detector.start()

    while running[0]:
        status("[dim]Waiting for wake word…[/dim]")
        detector.wait(timeout=None)

        console.print("\n[bold cyan]⚡ JARVIS activated[/bold cyan]")
        speak("Yes?")

        text = stt.listen()
        if not text or not text.strip():
            speak("I didn't catch that.")
            detector.arm()
            continue

        console.print(f"[bold white]You:[/bold white] {text}")
        response = process_input(
            text, reasoner, ai, stm, ltm,
            is_code_request, build_code_prompt, extract_code_blocks,
            web_search, is_search_request,
        )

        if response == "__STOP__":
            speak("Goodbye.")
            break

        stm.add_user(text)
        stm.add_assistant(response)
        console.print(f"[bold cyan]JARVIS:[/bold cyan] {response}\n")
        speak(response)
        detector.arm()


# ── Text / REPL mode ──────────────────────────────────────
def run_text() -> None:
    from tts.speak import speak, speak_stream
    from brain.ai_engine import AIEngine
    from brain.reasoning import ReasoningEngine
    from memory.short_term import ShortTermMemory
    from memory.long_term import LongTermMemory
    from commands.code_commands import is_code_request, build_code_prompt, extract_code_blocks
    from commands.search_commands import web_search, is_search_request
    from plugins import load_plugins

    load_plugins()

    stm      = ShortTermMemory()
    ltm      = LongTermMemory()
    reasoner = ReasoningEngine()
    ai       = AIEngine(stm, ltm)

    console.print("[bold green]JARVIS Text Mode[/bold green] — type your message, or 'stop' to quit.\n")
    speak("JARVIS online in text mode.")

    while True:
        try:
            text = console.input("[bold white]You: [/bold white]").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not text:
            continue

        # Pure chat → stream tokens and speak sentence-by-sentence
        intent  = reasoner.classify(text)
        is_chat = (
            intent.type in ("chat", "unknown")
            and not is_code_request(text)
            and not is_search_request(text)
        )

        if is_chat:
            console.print("[bold cyan]JARVIS:[/bold cyan] ", end="", highlight=False)
            gen      = ai.stream_chat(text)
            response = speak_stream(gen)
            console.print(response + "\n")
        else:
            response = process_input(
                text, reasoner, ai, stm, ltm,
                is_code_request, build_code_prompt, extract_code_blocks,
                web_search, is_search_request,
            )
            if response == "__STOP__":
                speak("Goodbye.")
                break
            console.print(f"[bold cyan]JARVIS:[/bold cyan] {response}\n")
            speak(response)

        stm.add_user(text)
        stm.add_assistant(response)

    console.print("[bold yellow]JARVIS offline.[/bold yellow]")



# ── GUI mode ──────────────────────────────────────────────
def run_gui() -> None:
    try:
        from gui.dashboard import launch_gui
        sys.exit(launch_gui(mode="voice"))
    except ImportError as exc:
        error(f"PyQt5 not installed: {exc}")
        warn("Install it with: pip install PyQt5")
        warn("Falling back to text mode.")
        run_text()


# ── Agent mode (one-shot) ─────────────────────────────────
def run_agent_mode() -> None:
    from tts.speak import speak
    from brain.ai_engine import AIEngine
    from brain.reasoning import ReasoningEngine
    from brain.agent import Agent
    from memory.short_term import ShortTermMemory
    from memory.long_term import LongTermMemory
    from commands.code_commands import is_code_request, build_code_prompt, extract_code_blocks
    from commands.search_commands import web_search, is_search_request
    from plugins import load_plugins

    load_plugins()
    stm      = ShortTermMemory()
    ltm      = LongTermMemory()
    reasoner = ReasoningEngine()
    ai       = AIEngine(stm, ltm)

    console.print("[bold magenta]⚙ JARVIS Agent Mode[/bold magenta] — enter a high-level goal.")
    console.print("[dim]JARVIS will plan and execute it autonomously. Type 'stop' to quit.[/dim]\n")
    speak("JARVIS agent mode online. What would you like me to accomplish?")

    while True:
        try:
            goal = console.input("[bold magenta]Goal: [/bold magenta]").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not goal or goal.lower() in ("stop", "exit", "quit"):
            break

        def _dispatcher(cmd_text: str) -> str:
            return process_input(
                cmd_text, reasoner, ai, stm, ltm,
                is_code_request, build_code_prompt, extract_code_blocks,
                web_search, is_search_request,
            )

        agent = Agent(ai, reasoner, _dispatcher,
                      on_step=lambda i, desc, res: console.print(
                          f"  [cyan]Step {i}[/cyan] {desc} → [green]{str(res)[:80]}[/green]"
                      ))
        console.print(f"\n[bold]Planning…[/bold]")
        result = agent.run(goal)
        console.print(f"\n[bold cyan]JARVIS:[/bold cyan] {result}\n")
        speak(result)

    console.print("[bold yellow]Agent mode offline.[/bold yellow]")


# ── Entry point ───────────────────────────────────────────
if __name__ == "__main__":
    print_banner()
    args = _parse_args()

    if args.gui:
        status("Launching GUI dashboard…")
        run_gui()
    elif args.text:
        status("Starting in text mode…")
        run_text()
    elif args.agent:
        status("Starting in agent mode…")
        run_agent_mode()
    else:
        status("Starting in voice mode…")
        run_voice()
