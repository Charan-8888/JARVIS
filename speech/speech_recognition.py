"""
JARVIS – Speech Recognition
Captures audio from the microphone and transcribes it using
OpenAI Whisper (runs fully offline, locally).
"""

import io
import time
import wave
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np
import sounddevice as sd

from config.settings import WHISPER_MODEL
from utils.helpers import logger, status, success

# Audio constants
SAMPLE_RATE   = 16_000
CHANNELS      = 1
DTYPE         = "float32"
SILENCE_LIMIT = 1.5      # seconds of silence before stopping recording
SILENCE_THRESH = 0.015   # RMS threshold below which audio is considered silence
MAX_RECORD_S  = 30       # hard cap to prevent endless recording
PRE_SILENCE_S = 0.3      # small buffer before cutting


class SpeechRecognizer:
    """
    Wraps Whisper for offline speech-to-text transcription.
    Call `listen()` to capture microphone input and return a transcript.
    """

    def __init__(self) -> None:
        self._model = None
        status(f"Loading Whisper ({WHISPER_MODEL}) …")
        self._load_model()

    def _load_model(self) -> None:
        try:
            import whisper
            self._model = whisper.load_model(WHISPER_MODEL)
            success(f"Whisper '{WHISPER_MODEL}' loaded.")
            self._backend = "openai-whisper"
        except ImportError:
            logger.warning("openai-whisper not found, trying faster-whisper...")
            self._load_faster_whisper()
        except Exception as exc:
            logger.error(f"Whisper load failed: {exc}")
            self._model = None
            self._backend = "none"

    def _load_faster_whisper(self) -> None:
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
            success(f"faster-whisper '{WHISPER_MODEL}' loaded.")
            self._backend = "faster-whisper"
        except Exception as exc:
            logger.error(f"faster-whisper also failed: {exc}")
            self._model = None
            self._backend = "none"

    # ── Public API ─────────────────────────────────────────
    def listen(self) -> Optional[str]:
        """
        Record until silence is detected, then transcribe.
        Returns the transcript string, or None on failure.
        """
        if self._model is None:
            logger.error("No STT model available.")
            return None

        logger.info("Listening …")
        audio = self._record_until_silence()

        if audio is None or len(audio) < SAMPLE_RATE * 0.3:
            logger.debug("Audio too short, ignoring.")
            return None

        return self._transcribe(audio)

    # ── Recording ──────────────────────────────────────────
    def _record_until_silence(self) -> Optional[np.ndarray]:
        """
        Record from the default microphone.
        Stops when SILENCE_LIMIT seconds of continuous silence is detected,
        or after MAX_RECORD_S seconds.
        """
        frames = []
        silent_chunks = 0
        chunk_size  = int(SAMPLE_RATE * 0.05)   # 50 ms per chunk
        silence_chunks_needed = int(SILENCE_LIMIT / 0.05)
        max_chunks = int(MAX_RECORD_S / 0.05)

        try:
            with sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=DTYPE,
                blocksize=chunk_size,
            ) as stream:
                for _ in range(max_chunks):
                    chunk, _ = stream.read(chunk_size)
                    frames.append(chunk.copy())

                    rms = float(np.sqrt(np.mean(chunk**2)))
                    if rms < SILENCE_THRESH:
                        silent_chunks += 1
                    else:
                        silent_chunks = 0

                    if silent_chunks >= silence_chunks_needed and len(frames) > silence_chunks_needed:
                        break

        except Exception as exc:
            logger.error(f"Recording failed: {exc}")
            return None

        if not frames:
            return None

        audio = np.concatenate(frames, axis=0).flatten()
        return audio

    # ── Transcription ──────────────────────────────────────
    def _transcribe(self, audio: np.ndarray) -> Optional[str]:
        try:
            if self._backend == "openai-whisper":
                return self._transcribe_openai(audio)
            elif self._backend == "faster-whisper":
                return self._transcribe_faster(audio)
        except Exception as exc:
            logger.error(f"Transcription error: {exc}")
        return None

    def _transcribe_openai(self, audio: np.ndarray) -> str:
        # openai-whisper accepts a float32 numpy array
        result = self._model.transcribe(audio, language="en", fp16=False)
        text = result.get("text", "").strip()
        logger.info(f"Transcript: {text!r}")
        return text

    def _transcribe_faster(self, audio: np.ndarray) -> str:
        segments, _ = self._model.transcribe(audio, language="en")
        text = " ".join(seg.text for seg in segments).strip()
        logger.info(f"Transcript: {text!r}")
        return text
