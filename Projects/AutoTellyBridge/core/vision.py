"""Experimental screen observer for Minecraft platform-edge hints.

Read-only diagnostic module. The detector returns geometric candidates, not
semantic proof that a line is a block edge. It must not drive player movement.
"""
from __future__ import annotations

import math
import time


class VisionUnavailable(RuntimeError):
    """Raised when screen capture or vision dependencies are unavailable."""


def analyze_frame(frame):
    """Analyze a BGR/RGB screenshot array and return the strongest edge hint.

    The heuristic is deliberately exposed separately from screen capture so
    it can be unit-tested with synthetic frames. Coordinates refer to frame.
    """
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise VisionUnavailable("Install the vision dependencies from requirements.txt.") from exc

    if frame is None or not isinstance(frame, np.ndarray) or frame.ndim != 3:
        raise ValueError("frame must be a non-empty 3-channel image")
    height, width = frame.shape[:2]
    if height < 80 or width < 80:
        raise ValueError("frame is too small for edge analysis")

    x0, x1 = int(width * 0.15), int(width * 0.85)
    y0, y1 = int(height * 0.38), int(height * 0.92)
    roi = frame[y0:y1, x0:x1]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 55, 145)
    lines = cv2.HoughLinesP(
        edges, 1, math.pi / 180, threshold=45,
        minLineLength=max(35, int(roi.shape[1] * 0.12)),
        maxLineGap=18,
    )

    best_length = 0.0
    best_line = None
    if lines is not None:
        for item in lines.reshape(-1, 4):
            xa, ya, xb, yb = map(int, item)
            dx, dy = xb - xa, yb - ya
            length = math.hypot(dx, dy)
            angle = abs(math.degrees(math.atan2(dy, dx)))
            if angle <= 18 and length > best_length:
                best_length = length
                best_line = (x0 + xa, y0 + ya, x0 + xb, y0 + yb)

    score = min(1.0, best_length / max(1, (x1 - x0) * 0.55))
    if best_line is None or score < 0.20:
        return {"detected": False, "score": score, "line": None, "center": None}

    xa, ya, xb, yb = best_line
    return {
        "detected": True,
        "score": score,
        "line": best_line,
        "center": ((xa + xb) // 2, (ya + yb) // 2),
    }


def analyze_game_view():
    """Capture the primary display and analyze it while Minecraft is foreground."""
    try:
        import mss
        import numpy as np
    except ImportError as exc:
        raise VisionUnavailable(
            "Vision dependencies are missing. Rebuild/install requirements.txt."
        ) from exc

    from .win_input import minecraft_is_foreground

    if not minecraft_is_foreground():
        raise VisionUnavailable("Minecraft must be the active foreground window.")

    with mss.mss() as capture:
        monitor = capture.monitors[1]
        frame = np.asarray(capture.grab(monitor))[:, :, :3]

    result = analyze_frame(frame)
    stamp = time.strftime("%H:%M:%S")
    if not result["detected"]:
        result["message"] = f"{stamp} — no clear platform-edge candidate"
    else:
        x, y = result["center"]
        result["message"] = (
            f"{stamp} — possible edge at ({x}, {y}); "
            f"heuristic strength {result['score']:.0%}. Verify visually."
        )
    return result
