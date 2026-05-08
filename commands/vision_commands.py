"""
JARVIS – Vision System (Screen Analysis)
Uses PyAutoGUI + PIL to capture the screen, and optionally
feeds screenshots to the AI for visual reasoning.

Features:
    - Capture full screen or a region
    - Find UI elements by image template matching (OpenCV)
    - Describe screen contents via AI vision prompt
    - Click on found elements
"""

import time
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pyautogui

from utils.helpers import logger

# Optional OpenCV import
try:
    import cv2
    _CV2_AVAILABLE = True
except ImportError:
    _CV2_AVAILABLE = False
    logger.warning("[Vision] OpenCV not installed. Template matching disabled. "
                   "Install with: pip install opencv-python")


class VisionSystem:
    """
    Screen capture and visual analysis system.
    """

    def __init__(self) -> None:
        pyautogui.FAILSAFE = True   # move mouse to corner to abort
        logger.info(f"[Vision] Initialised. OpenCV: {_CV2_AVAILABLE}")

    # ── Screen capture ─────────────────────────────────────
    def capture_screen(
        self,
        region: Optional[Tuple[int, int, int, int]] = None,
        save_path: Optional[str] = None,
    ) -> np.ndarray:
        """
        Capture the screen (or a region) and return as numpy array (BGR).

        Args:
            region: (left, top, width, height) or None for full screen.
            save_path: Optional path to save the PNG.

        Returns:
            numpy uint8 BGR array.
        """
        img = pyautogui.screenshot(region=region)
        arr = np.array(img)          # RGB
        bgr = arr[:, :, ::-1].copy() # → BGR for OpenCV

        if save_path:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            if _CV2_AVAILABLE:
                cv2.imwrite(save_path, bgr)
            else:
                img.save(save_path)
            logger.info(f"[Vision] Screenshot saved: {save_path}")

        return bgr

    # ── Template matching ──────────────────────────────────
    def find_on_screen(
        self,
        template_path: str,
        confidence: float = 0.85,
        region: Optional[Tuple[int, int, int, int]] = None,
    ) -> Optional[Tuple[int, int]]:
        """
        Search for a template image on screen using OpenCV.

        Args:
            template_path: Path to the template PNG.
            confidence: Match threshold (0-1). Higher = stricter.
            region: Optional screen region to search in.

        Returns:
            (x, y) centre of the best match, or None if not found.
        """
        if not _CV2_AVAILABLE:
            logger.warning("[Vision] OpenCV required for template matching.")
            return None

        screen   = self.capture_screen(region=region)
        template = cv2.imread(template_path, cv2.IMREAD_COLOR)
        if template is None:
            logger.error(f"[Vision] Template not found: {template_path}")
            return None

        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        if max_val < confidence:
            logger.debug(f"[Vision] Template not found (best match: {max_val:.2f})")
            return None

        th, tw = template.shape[:2]
        cx = max_loc[0] + tw // 2
        cy = max_loc[1] + th // 2

        # Adjust for region offset
        if region:
            cx += region[0]
            cy += region[1]

        logger.info(f"[Vision] Template found at ({cx}, {cy}), confidence={max_val:.2f}")
        return (cx, cy)

    # ── Click helpers ──────────────────────────────────────
    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        """Move to (x, y) and click."""
        pyautogui.click(x, y, button=button, clicks=clicks)
        logger.info(f"[Vision] Clicked ({x}, {y}) [{button}×{clicks}]")

    def click_template(
        self,
        template_path: str,
        confidence: float = 0.85,
    ) -> bool:
        """Find a template on screen and click its centre. Returns True if found."""
        pos = self.find_on_screen(template_path, confidence)
        if pos:
            self.click(*pos)
            return True
        return False

    def type_text(self, text: str, interval: float = 0.05) -> None:
        """Type text with human-like delay."""
        pyautogui.typewrite(text, interval=interval)

    def hotkey(self, *keys: str) -> None:
        """Press a keyboard shortcut (e.g. 'ctrl', 'c')."""
        pyautogui.hotkey(*keys)
        logger.info(f"[Vision] Hotkey: {'+'.join(keys)}")

    # ── AI vision prompt ───────────────────────────────────
    def describe_screen(self, ai_engine) -> str:
        """
        Capture the screen, encode to base64, and ask the AI to describe it.
        Requires a multimodal model (e.g. llava) in Ollama.

        Args:
            ai_engine: An AIEngine instance.

        Returns:
            AI description of the current screen.
        """
        import base64
        from io import BytesIO
        from PIL import Image

        img      = pyautogui.screenshot()
        # Downscale to reduce token usage
        img      = img.resize((1280, 720), Image.LANCZOS)
        buf      = BytesIO()
        img.save(buf, format="PNG")
        b64      = base64.b64encode(buf.getvalue()).decode()

        prompt = (
            "This is a screenshot of my computer screen. "
            "Briefly describe what you see in 2-3 sentences."
        )

        # Ollama multimodal chat (requires llava or similar)
        try:
            response = ai_engine._client.chat(
                model="llava",
                messages=[{
                    "role": "user",
                    "content": prompt,
                    "images": [b64],
                }]
            )
            return response.message.content.strip()
        except Exception as exc:
            logger.error(f"[Vision] AI describe failed: {exc}")
            return "I couldn't analyse the screen. Make sure a vision model like 'llava' is available in Ollama."
