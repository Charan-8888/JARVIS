"""
JARVIS – Wake Word Detection
Listens continuously for "Hey Jarvis" using openwakeword (free/offline).
Falls back to pvporcupine if a Picovoice API key is configured.
"""

import threading
import queue
import time
import numpy as np
from utils.helpers import logger, status, success

from config.settings import PICOVOICE_KEY, WAKE_WORD

# Audio constants
SAMPLE_RATE = 16000
CHUNK_SIZE  = 1280   # ~80 ms at 16 kHz (openwakeword preferred chunk)


class WakeWordDetector:
    """
    Continuously monitors the microphone and puts a signal in the
    `triggered` queue when the wake word is detected.

    Usage::

        detector = WakeWordDetector()
        detector.start()
        detector.wait()   # blocks until triggered
        detector.arm()    # re-arm for next cycle
    """

    def __init__(self) -> None:
        self.triggered: queue.Queue = queue.Queue(maxsize=1)
        self._armed   = threading.Event()
        self._stop    = threading.Event()
        self._thread  = None
        self._backend = "none"

        self._model = self._load_model()

    # ── Model loading ──────────────────────────────────────
    def _load_model(self):
        # Prefer pvporcupine when a key is configured
        if PICOVOICE_KEY:
            return self._load_porcupine()
        return self._load_openwakeword()

    def _load_porcupine(self):
        try:
            import pvporcupine
            handle = pvporcupine.create(
                access_key=PICOVOICE_KEY,
                keywords=["jarvis"],
            )
            self._backend = "porcupine"
            success("Wake word backend: Porcupine")
            return handle
        except Exception as exc:
            logger.warning(f"Porcupine failed ({exc}), falling back to openwakeword.")
            return self._load_openwakeword()

    def _load_openwakeword(self):
        try:
            from openwakeword.model import Model
            # 'hey_jarvis' is a built-in openwakeword model
            oww = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
            self._backend = "openwakeword"
            success("Wake word backend: openwakeword (hey_jarvis)")
            return oww
        except Exception as exc:
            logger.error(f"openwakeword failed to load: {exc}")
            logger.warning("Wake word disabled – JARVIS will use keyboard trigger instead.")
            self._backend = "keyboard"
            return None

    # ── Public API ─────────────────────────────────────────
    def start(self) -> None:
        """Start the background listening thread."""
        self._armed.set()
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()
        status(f"Wake word listener active [{self._backend}]")

    def stop(self) -> None:
        """Stop the listening thread."""
        self._stop.set()

    def arm(self) -> None:
        """Re-arm the detector after it has triggered."""
        # Drain the queue
        while not self.triggered.empty():
            self.triggered.get_nowait()
        self._armed.set()

    def wait(self, timeout: float = None) -> bool:
        """
        Block until the wake word is detected (or timeout).
        Returns True if triggered, False on timeout.
        """
        try:
            self.triggered.get(timeout=timeout)
            return True
        except queue.Empty:
            return False

    # ── Listening loop ─────────────────────────────────────
    def _listen_loop(self) -> None:
        if self._backend == "keyboard":
            self._keyboard_loop()
            return

        import sounddevice as sd

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=CHUNK_SIZE,
        ) as stream:
            while not self._stop.is_set():
                if not self._armed.is_set():
                    time.sleep(0.05)
                    continue

                audio_chunk, _ = stream.read(CHUNK_SIZE)
                audio_np = audio_chunk.flatten().astype(np.int16)

                detected = self._process_chunk(audio_np)
                if detected:
                    logger.info("Wake word detected!")
                    self._armed.clear()
                    self.triggered.put(True)

    def _process_chunk(self, audio: np.ndarray) -> bool:
        if self._backend == "porcupine":
            result = self._model.process(audio)
            return result >= 0

        if self._backend == "openwakeword":
            # openwakeword expects float32 normalised [-1, 1]
            audio_f32 = audio.astype(np.float32) / 32768.0
            self._model.predict(audio_f32)
            scores = self._model.prediction_buffer.get("hey_jarvis", [0])
            return float(scores[-1]) > 0.5

        return False

    def _keyboard_loop(self) -> None:
        """Fallback: press Enter to trigger JARVIS."""
        logger.warning("Keyboard mode: press [Enter] to activate JARVIS.")
        while not self._stop.is_set():
            if self._armed.is_set():
                input()   # blocks until Enter
                self._armed.clear()
                self.triggered.put(True)
            else:
                time.sleep(0.1)
