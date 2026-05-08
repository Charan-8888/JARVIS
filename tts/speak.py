"""
JARVIS – Text-to-Speech  (Fixed – Error 1)
===========================================
Root cause of "speaks only once":
    pyttsx3's runAndWait() pumps a COM event-loop internally.
    On Windows, calling it repeatedly from an arbitrary thread (or from
    a thread that already ran it once) silently fails or deadlocks after
    the first call because the underlying SAPI engine's message-pump
    stalls.

Fix:
    Run pyttsx3 permanently in ONE dedicated daemon thread that owns the
    engine for its entire lifetime.  All other threads post text to a
    queue; the dedicated thread drains the queue and calls say() /
    runAndWait() in a tight loop — this is the only architecture that
    works reliably on Windows across multiple calls.
"""

import asyncio
import queue
import re
import tempfile
import threading
from pathlib import Path
from typing import Generator, Optional

from config.settings import TTS_ENGINE, TTS_VOICE_RATE, TTS_VOICE_INDEX, EDGE_TTS_VOICE
from utils.helpers import logger, format_response


# ══════════════════════════════════════════════════════════════════════
# Error 1 Fix – pyttsx3 dedicated worker thread
# ══════════════════════════════════════════════════════════════════════

# Each item on the queue is a tuple: (text: str, done_event: threading.Event)
# The worker sets done_event when speech is complete, so each speak() call
# waits only for its own item — no deadlock across multiple calls.
_tts_queue: queue.Queue = queue.Queue()
_tts_thread: Optional[threading.Thread] = None
_tts_thread_lock = threading.Lock()

# Sentinel that tells the worker to stop cleanly
_STOP_SENTINEL = object()


def _pyttsx3_worker() -> None:
    """
    Runs forever inside a dedicated daemon thread.
    Owns the pyttsx3 engine for its entire lifetime.
    Each queue item is (text, done_event); the worker speaks the text and
    then sets done_event so the calling thread unblocks.
    """
    import pyttsx3

    engine = pyttsx3.init()
    engine.setProperty("rate", TTS_VOICE_RATE)
    voices = engine.getProperty("voices")
    if voices and TTS_VOICE_INDEX < len(voices):
        engine.setProperty("voice", voices[TTS_VOICE_INDEX].id)

    logger.debug("[TTS] pyttsx3 worker thread started.")

    while True:
        try:
            item = _tts_queue.get(timeout=0.5)
        except queue.Empty:
            continue

        if item is _STOP_SENTINEL:
            logger.debug("[TTS] pyttsx3 worker stopping.")
            _tts_queue.task_done()
            break

        text, done_event = item
        try:
            engine.say(text)
            engine.runAndWait()
        except Exception as exc:
            logger.error(f"[TTS] pyttsx3 worker error: {exc}")
            # Re-initialise the engine so the NEXT call works
            try:
                engine.stop()
            except Exception:
                pass
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", TTS_VOICE_RATE)
                if voices and TTS_VOICE_INDEX < len(voices):
                    engine.setProperty("voice", voices[TTS_VOICE_INDEX].id)
            except Exception as reinit_exc:
                logger.error(f"[TTS] Failed to reinitialise pyttsx3: {reinit_exc}")
        finally:
            # Signal the caller that this item is done, then ack the queue
            done_event.set()
            _tts_queue.task_done()


def _ensure_worker_running() -> None:
    """Start the pyttsx3 worker thread if it isn't already alive."""
    global _tts_thread
    with _tts_thread_lock:
        if _tts_thread is None or not _tts_thread.is_alive():
            _tts_thread = threading.Thread(
                target=_pyttsx3_worker,
                daemon=True,
                name="pyttsx3-worker",
            )
            _tts_thread.start()
            logger.info("[TTS] pyttsx3 worker thread launched.")


def _speak_pyttsx3(text: str) -> None:
    """
    Post text to the dedicated worker thread and block until it is spoken.
    Safe to call from any thread, any number of times, back-to-back.

    Root-cause fix for Error 1:
        Old code put a plain string on the queue then called queue.join(),
        which waits for ALL pending tasks — so a second call would block
        waiting for the *first* task_done() even if that item was already
        finished, causing silent deadlock on Windows' COM/SAPI event loop.

        New code uses a per-item threading.Event that is set() by the worker
        the moment that specific item finishes speaking, so each caller only
        waits for its own utterance.
    """
    _ensure_worker_running()
    done_event = threading.Event()
    _tts_queue.put((text, done_event))
    done_event.wait()  # blocks only until THIS item is spoken


# ══════════════════════════════════════════════════════════════════════
# Public API
# ══════════════════════════════════════════════════════════════════════

def speak(text: str, engine: Optional[str] = None) -> None:
    """
    Convert text to speech and play it (blocking until speech completes).

    Args:
        text:   The text to speak.
        engine: Override the configured TTS engine for this call.
                Values: "pyttsx3" | "edge-tts" | "coqui"
    """
    if not text or not text.strip():
        return

    clean_text = format_response(text)
    chosen = (engine or TTS_ENGINE).lower()

    logger.debug(
        f"TTS [{chosen}]: {clean_text[:80]}…"
        if len(clean_text) > 80
        else f"TTS [{chosen}]: {clean_text}"
    )

    try:
        if chosen == "edge-tts":
            _speak_edge(clean_text)
        elif chosen == "coqui":
            _speak_coqui(clean_text)
        else:
            _speak_pyttsx3(clean_text)
    except Exception as exc:
        logger.error(f"TTS error ({chosen}): {exc}")
        if chosen != "pyttsx3":
            logger.warning("Falling back to pyttsx3.")
            _speak_pyttsx3(clean_text)


# Sentence boundary — splits on .  !  ? followed by space or end-of-string
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=[.!?])$")


def speak_stream(
    token_generator: Generator[str, None, None],
    engine: Optional[str] = None,
    min_chars: int = 40,
) -> str:
    """
    Stream-speak: collect tokens into sentences and speak each sentence
    the moment it's complete, instead of waiting for the full response.

    Returns the complete response as a single string.
    """
    buffer    = ""
    full_text = ""

    for token in token_generator:
        if not token:
            continue
        buffer    += token
        full_text += token

        if len(buffer) >= min_chars and _SENTENCE_END.search(buffer):
            parts    = _SENTENCE_END.split(buffer)
            to_speak = " ".join(parts[:-1]).strip()
            buffer   = parts[-1]
            if to_speak:
                speak(to_speak, engine=engine)

    remainder = buffer.strip()
    if remainder:
        speak(remainder, engine=engine)

    return full_text


def speak_async(text: str, engine: Optional[str] = None) -> threading.Thread:
    """
    Speak in a background thread (non-blocking).
    Returns the thread so the caller can join() if desired.
    """
    t = threading.Thread(
        target=speak, args=(text,), kwargs={"engine": engine}, daemon=True
    )
    t.start()
    return t


# ══════════════════════════════════════════════════════════════════════
# edge-tts (online, Microsoft neural voices)
# ══════════════════════════════════════════════════════════════════════

def _speak_edge(text: str) -> None:
    import edge_tts
    import sounddevice as sd
    import soundfile as sf

    async def _run():
        communicate = edge_tts.Communicate(text, EDGE_TTS_VOICE)
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            tmp_path = Path(f.name)
        await communicate.save(str(tmp_path))
        return tmp_path

    tmp_path = asyncio.run(_run())
    try:
        data, samplerate = sf.read(str(tmp_path), dtype="float32")
        sd.play(data, samplerate)
        sd.wait()
    finally:
        tmp_path.unlink(missing_ok=True)


# ══════════════════════════════════════════════════════════════════════
# coqui-tts (offline, high quality)
# ══════════════════════════════════════════════════════════════════════

def _speak_coqui(text: str) -> None:
    from TTS.api import TTS as CoquiTTS
    import sounddevice as sd
    import soundfile as sf

    if not hasattr(_speak_coqui, "_model"):
        _speak_coqui._model = CoquiTTS("tts_models/en/ljspeech/tacotron2-DDC")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp_path = Path(f.name)

    _speak_coqui._model.tts_to_file(text=text, file_path=str(tmp_path))
    try:
        data, samplerate = sf.read(str(tmp_path), dtype="float32")
        sd.play(data, samplerate)
        sd.wait()
    finally:
        tmp_path.unlink(missing_ok=True)
