"""
JARVIS – PyQt5 GUI Dashboard
A full dark-themed control panel with:
  - Animated orb status indicator
  - Real-time conversation feed
  - Waveform listener visualiser
  - System stats sidebar
  - Text input for keyboard mode
  - Control buttons (mic, stop, clear)
"""

import sys
import time
import threading
from datetime import datetime
from typing import Optional

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QScrollArea, QLineEdit, QFrame,
    QSplitter, QSizePolicy, QTextEdit, QGridLayout,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread, pyqtSlot
from PyQt5.QtGui import QFont, QColor, QPalette, QIcon, QFontDatabase

from gui.widgets import (
    OrbWidget, WaveformWidget, StatusBadge, MessageBubble, StatCard,
    C_BG, C_PANEL, C_BORDER, C_ACCENT, C_ACCENT2, C_GREEN,
    C_RED, C_TEXT, C_MUTED,
)

# ── Signals bridge (thread-safe UI updates) ───────────────
class JarvisSignals(QObject):
    state_changed   = pyqtSignal(str)          # idle|listening|thinking|speaking|error
    message_added   = pyqtSignal(str, str)     # role, text
    stat_updated    = pyqtSignal(str, str)     # key, value
    log_line        = pyqtSignal(str)          # log message


# ── Worker thread ──────────────────────────────────────────
class JarvisWorker(QThread):
    """
    Runs the JARVIS backend in a separate thread so the GUI
    stays responsive. Emits signals for every state change.
    """

    def __init__(self, signals: JarvisSignals, mode: str = "voice"):
        super().__init__()
        self.signals = signals
        self.mode    = mode
        self._jarvis = None

    def run(self):
        try:
            # Late import to avoid circular deps at startup
            from config.settings import MODEL
            from memory.short_term import ShortTermMemory
            from memory.long_term import LongTermMemory
            from brain.ai_engine import AIEngine
            from brain.reasoning import ReasoningEngine
            from tts.speak import speak
            from commands import system_commands as sys_cmd
            from commands import browser_commands as browser_cmd
            from commands import file_commands as file_cmd
            from commands.code_commands import is_code_request, build_code_prompt, extract_code_blocks
            from commands.search_commands import web_search, is_search_request

            stm      = ShortTermMemory()
            ltm      = LongTermMemory()
            reasoner = ReasoningEngine()
            ai       = AIEngine(stm, ltm)

            self.signals.stat_updated.emit("model",   MODEL)
            self.signals.stat_updated.emit("memory",  "0 facts")
            self.signals.stat_updated.emit("session", "0 turns")
            self.signals.log_line.emit("All subsystems initialised.")

            turn_count = 0

            if self.mode == "voice":
                from speech.wake_word import WakeWordDetector
                from speech.speech_recognition import SpeechRecognizer

                stt      = SpeechRecognizer()
                detector = WakeWordDetector()
                detector.start()

                self.signals.state_changed.emit("idle")
                self.signals.log_line.emit("Waiting for wake word…")

                while True:
                    self.signals.state_changed.emit("idle")
                    triggered = detector.wait(timeout=None)
                    if not triggered:
                        continue

                    self.signals.state_changed.emit("listening")
                    self.signals.log_line.emit("Wake word detected — listening…")
                    speak("Yes?")

                    text = stt.listen()
                    if not text or not text.strip():
                        self.signals.state_changed.emit("idle")
                        detector.arm()
                        continue

                    self.signals.message_added.emit("user", text)
                    self.signals.state_changed.emit("thinking")

                    response = _process(text, reasoner, ai, stm, ltm, stt,
                                        is_code_request, build_code_prompt,
                                        extract_code_blocks, web_search,
                                        is_search_request)

                    self.signals.message_added.emit("assistant", response)
                    self.signals.state_changed.emit("speaking")

                    stm.add_user(text)
                    stm.add_assistant(response)
                    turn_count += 1
                    self.signals.stat_updated.emit("session", f"{turn_count} turns")
                    self.signals.stat_updated.emit("memory", f"{ltm.list_all().__len__()} facts")

                    speak(response)
                    detector.arm()

        except Exception as exc:
            self.signals.state_changed.emit("error")
            self.signals.log_line.emit(f"Worker error: {exc}")


def _process(text, reasoner, ai, stm, ltm, stt,
             is_code_request, build_code_prompt, extract_code_blocks,
             web_search, is_search_request):
    """Shared intent→response logic used by both GUI and CLI."""
    from commands import system_commands as sys_cmd
    from commands import browser_commands as browser_cmd
    from commands import file_commands as file_cmd

    # Code request?
    if is_code_request(text):
        prompt   = build_code_prompt(text)
        response = ai.chat(prompt)
        blocks   = extract_code_blocks(response)
        if blocks:
            from commands.code_commands import save_code_to_file
            path = save_code_to_file(blocks[0]["code"], blocks[0]["language"])
            return f"Here's the code. I've also saved it to your Desktop at {path}. " + response
        return response

    # Live search?
    if is_search_request(text):
        return web_search(text)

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
    if act == "volume":         return sys_cmd.set_volume(arg.get("level"), arg.get("mute", False), arg.get("unmute", False))
    if act == "open_app":       return sys_cmd.open_application(arg.get("app", ""))
    if act == "close_app":      return sys_cmd.close_application(arg.get("app", ""))
    if act == "open_url":       return browser_cmd.open_url(arg.get("url", ""))
    if act == "search_web":     return browser_cmd.search_web(arg.get("query", ""), arg.get("engine", "google"))
    if act == "create_file":    return file_cmd.create_file(arg.get("name", ""))
    if act == "create_folder":  return file_cmd.create_folder(arg.get("name", ""))
    if act == "delete_file":    return file_cmd.delete_file(arg.get("name", ""))
    if act == "list_files":     return file_cmd.list_directory(arg.get("path", "Desktop"))

    if t == "memory":
        if act == "remember":
            ltm.remember(arg.get("key", "note"), arg.get("value", ""))
            return f"Got it. I'll remember that {arg.get('key')} is {arg.get('value')}."
        if act == "forget":
            ltm.forget(arg.get("key", "")); return f"Forgotten."
        if act == "recall":
            results = ltm.recall(arg.get("query", ""))
            return "Here's what I remember: " + "; ".join(results) if results else "I don't have anything stored about that."

    return ai.chat(text)


# ── Main Window ───────────────────────────────────────────
class JarvisDashboard(QMainWindow):

    def __init__(self, mode: str = "voice"):
        super().__init__()
        self.mode    = mode
        self.signals = JarvisSignals()
        self._bubbles: list[MessageBubble] = []
        self._setup_ui()
        self._connect_signals()
        self._start_worker()
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start(1000)

    # ── UI Setup ───────────────────────────────────────────
    def _setup_ui(self):
        self.setWindowTitle("JARVIS – AI Voice Assistant")
        self.setMinimumSize(1100, 700)
        self.resize(1280, 800)
        self._apply_stylesheet()

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Left sidebar ───────────────────────────────────
        sidebar = self._build_sidebar()
        root.addWidget(sidebar)

        # ── Main panel ────────────────────────────────────
        main_panel = self._build_main_panel()
        root.addWidget(main_panel, stretch=1)

    def _build_sidebar(self) -> QWidget:
        sb = QFrame()
        sb.setFixedWidth(230)
        sb.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border-right: 1px solid {C_BORDER};
            }}
        """)
        layout = QVBoxLayout(sb)
        layout.setContentsMargins(16, 24, 16, 16)
        layout.setSpacing(16)

        # Logo
        logo = QLabel("J.A.R.V.I.S")
        logo.setStyleSheet(f"""
            color: {C_ACCENT};
            font-family: 'Consolas', monospace;
            font-size: 18px;
            font-weight: bold;
            letter-spacing: 4px;
        """)
        logo.setAlignment(Qt.AlignCenter)

        subtitle = QLabel("Local AI Assistant")
        subtitle.setStyleSheet(f"color: {C_MUTED}; font-size: 10px; letter-spacing: 1px;")
        subtitle.setAlignment(Qt.AlignCenter)

        # Orb
        self._orb = OrbWidget()
        orb_container = QWidget()
        orb_layout = QHBoxLayout(orb_container)
        orb_layout.addStretch()
        orb_layout.addWidget(self._orb)
        orb_layout.addStretch()

        # Status badge
        self._status_badge = StatusBadge()

        # Stats
        sep1 = self._separator()

        self._stat_model   = StatCard("AI Model",  "loading…")
        self._stat_mem     = StatCard("Memory",    "0 facts")
        self._stat_session = StatCard("Session",   "0 turns")
        self._stat_clock   = StatCard("Time",      datetime.now().strftime("%H:%M"))

        # Buttons
        sep2 = self._separator()
        self._btn_clear = self._sidebar_btn("🗑  Clear Chat",  C_MUTED)
        self._btn_stop  = self._sidebar_btn("⏹  Stop JARVIS", C_RED)

        layout.addWidget(logo)
        layout.addWidget(subtitle)
        layout.addWidget(orb_container)
        layout.addWidget(self._status_badge, alignment=Qt.AlignCenter)
        layout.addWidget(sep1)
        layout.addWidget(self._stat_model)
        layout.addWidget(self._stat_mem)
        layout.addWidget(self._stat_session)
        layout.addWidget(self._stat_clock)
        layout.addWidget(sep2)
        layout.addWidget(self._btn_clear)
        layout.addWidget(self._btn_stop)
        layout.addStretch()

        # Version
        ver = QLabel("v1.0.0 · Fully Local")
        ver.setStyleSheet(f"color: {C_MUTED}; font-size: 9px;")
        ver.setAlignment(Qt.AlignCenter)
        layout.addWidget(ver)

        return sb

    def _build_main_panel(self) -> QWidget:
        panel = QWidget()
        panel.setStyleSheet(f"background: {C_BG};")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Top bar ────────────────────────────────────────
        topbar = QFrame()
        topbar.setFixedHeight(52)
        topbar.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border-bottom: 1px solid {C_BORDER};
            }}
        """)
        tb_layout = QHBoxLayout(topbar)
        tb_layout.setContentsMargins(20, 0, 20, 0)

        title_lbl = QLabel("Conversation")
        title_lbl.setStyleSheet(f"color: {C_TEXT}; font-size: 14px; font-weight: bold;")

        mode_lbl = QLabel(f"Mode: {'Voice' if self.mode == 'voice' else 'Text'}")
        mode_lbl.setStyleSheet(f"color: {C_MUTED}; font-size: 11px;")

        tb_layout.addWidget(title_lbl)
        tb_layout.addStretch()
        tb_layout.addWidget(mode_lbl)

        layout.addWidget(topbar)

        # ── Waveform ───────────────────────────────────────
        self._wave = WaveformWidget(bars=28)
        self._wave.setStyleSheet(f"background: {C_BG}; border-bottom: 1px solid {C_BORDER};")
        layout.addWidget(self._wave)

        # ── Conversation scroll area ───────────────────────
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"""
            QScrollArea {{ border: none; background: {C_BG}; }}
            QScrollBar:vertical {{
                background: {C_PANEL}; width: 6px; border-radius: 3px;
            }}
            QScrollBar::handle:vertical {{
                background: {C_BORDER}; border-radius: 3px;
            }}
        """)

        self._chat_container = QWidget()
        self._chat_container.setStyleSheet(f"background: {C_BG};")
        self._chat_layout = QVBoxLayout(self._chat_container)
        self._chat_layout.setContentsMargins(20, 16, 20, 16)
        self._chat_layout.setSpacing(8)
        self._chat_layout.addStretch()

        scroll.setWidget(self._chat_container)
        self._scroll = scroll
        layout.addWidget(scroll, stretch=1)

        # ── Log strip ─────────────────────────────────────
        self._log_lbl = QLabel("Initialising…")
        self._log_lbl.setStyleSheet(f"""
            color: {C_MUTED};
            font-family: 'Consolas', monospace;
            font-size: 10px;
            padding: 4px 20px;
            background: {C_PANEL};
            border-top: 1px solid {C_BORDER};
        """)
        layout.addWidget(self._log_lbl)

        # ── Input bar ─────────────────────────────────────
        input_bar = self._build_input_bar()
        layout.addWidget(input_bar)

        return panel

    def _build_input_bar(self) -> QFrame:
        bar = QFrame()
        bar.setFixedHeight(68)
        bar.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border-top: 1px solid {C_BORDER};
            }}
        """)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(10)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a message… (or say 'Hey Jarvis')")
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: {C_BG};
                color: {C_TEXT};
                border: 1px solid {C_BORDER};
                border-radius: 20px;
                padding: 8px 18px;
                font-size: 13px;
            }}
            QLineEdit:focus {{
                border: 1px solid {C_ACCENT};
            }}
        """)
        self._input.returnPressed.connect(self._on_send)

        send_btn = QPushButton("Send")
        send_btn.setFixedSize(80, 40)
        send_btn.setCursor(Qt.PointingHandCursor)
        send_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 {C_ACCENT2}, stop:1 {C_ACCENT});
                color: white;
                border: none;
                border-radius: 20px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover  {{ opacity: 0.9; }}
            QPushButton:pressed {{ opacity: 0.7; }}
        """)
        send_btn.clicked.connect(self._on_send)

        layout.addWidget(self._input)
        layout.addWidget(send_btn)
        return bar

    # ── Helpers ────────────────────────────────────────────
    def _separator(self) -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet(f"background: {C_BORDER}; max-height: 1px;")
        return sep

    def _sidebar_btn(self, label: str, color: str) -> QPushButton:
        btn = QPushButton(label)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(36)
        btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                color: {color};
                border: 1px solid {color};
                border-radius: 8px;
                font-size: 12px;
            }}
            QPushButton:hover {{ background: {color}22; }}
        """)
        return btn

    def _apply_stylesheet(self):
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background: {C_BG}; color: {C_TEXT}; }}
            QLabel {{ color: {C_TEXT}; font-family: 'Segoe UI', sans-serif; }}
            QToolTip {{ background: {C_PANEL}; color: {C_TEXT}; border: 1px solid {C_BORDER}; }}
        """)

    # ── Signal connections ─────────────────────────────────
    def _connect_signals(self):
        self.signals.state_changed.connect(self._on_state_changed)
        self.signals.message_added.connect(self._on_message_added)
        self.signals.stat_updated.connect(self._on_stat_updated)
        self.signals.log_line.connect(self._on_log_line)
        self._btn_clear.clicked.connect(self._clear_chat)
        self._btn_stop.clicked.connect(self.close)

    def _start_worker(self):
        self._worker = JarvisWorker(self.signals, self.mode)
        self._worker.start()

    # ── Slots ──────────────────────────────────────────────
    @pyqtSlot(str)
    def _on_state_changed(self, state: str):
        self._orb.set_state(state)
        self._status_badge.set_state(state)
        self._wave.set_active(state == "listening")

    @pyqtSlot(str, str)
    def _on_message_added(self, role: str, text: str):
        bubble = MessageBubble(role, text)
        # Insert before the stretch at the end
        idx = self._chat_layout.count() - 1
        self._chat_layout.insertWidget(idx, bubble)
        self._bubbles.append(bubble)
        # Auto-scroll
        QTimer.singleShot(50, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    @pyqtSlot(str, str)
    def _on_stat_updated(self, key: str, value: str):
        mapping = {
            "model":   self._stat_model,
            "memory":  self._stat_mem,
            "session": self._stat_session,
        }
        if key in mapping:
            mapping[key].set_value(value)

    @pyqtSlot(str)
    def _on_log_line(self, msg: str):
        self._log_lbl.setText(f"› {msg}")

    def _on_send(self):
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self.signals.message_added.emit("user", text)

        def _bg():
            from memory.short_term import ShortTermMemory
            from memory.long_term import LongTermMemory
            from brain.ai_engine import AIEngine
            from brain.reasoning import ReasoningEngine
            from commands.code_commands import is_code_request, build_code_prompt, extract_code_blocks
            from commands.search_commands import web_search, is_search_request
            from tts.speak import speak

            if not hasattr(self, "_text_stm"):
                self._text_stm = ShortTermMemory()
                self._text_ltm = LongTermMemory()
                self._text_ai  = AIEngine(self._text_stm, self._text_ltm)
                self._text_reasoner = ReasoningEngine()

            self.signals.state_changed.emit("thinking")
            response = _process(
                text, self._text_reasoner, self._text_ai,
                self._text_stm, self._text_ltm, None,
                is_code_request, build_code_prompt, extract_code_blocks,
                web_search, is_search_request,
            )
            self._text_stm.add_user(text)
            self._text_stm.add_assistant(response)
            self.signals.message_added.emit("assistant", response)
            self.signals.state_changed.emit("speaking")
            speak(response)
            self.signals.state_changed.emit("idle")

        threading.Thread(target=_bg, daemon=True).start()

    def _clear_chat(self):
        for bubble in self._bubbles:
            self._chat_layout.removeWidget(bubble)
            bubble.deleteLater()
        self._bubbles.clear()

    def _update_clock(self):
        self._stat_clock.set_value(datetime.now().strftime("%H:%M:%S"))


# ── Entry helper ─────────────────────────────────────────
def launch_gui(mode: str = "voice") -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("JARVIS")

    # Try to load a system font
    QFontDatabase.addApplicationFont(":/fonts/Inter.ttf")
    app.setFont(QFont("Segoe UI", 10))

    window = JarvisDashboard(mode=mode)
    window.show()
    return app.exec_()
