"""Experimental screen observer for Minecraft platform-edge hints.

This module only reads screenshots. It never controls the player or places blocks.
The heuristic is a diagnostic aid, not a validated platform detector.
"""
from __future__ import annotations

import math
import time


class VisionUnavailable(RuntimeError):
    pass


def analyze_game_view():
    """Capture the primary display and look for long near-horizontal edges.

    Minecraft must be the foreground window. Returns a human-readable result
    plus a confidence-like heuristic score; the score is not a probability.
    """
    try:
        import cv2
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

    height, width = frame.shape[:2]
    # Inspect the lower-middle gameplay area, excluding most HUD corners.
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
        for item in lines[:, 0, :]:
            xa, ya, xb, yb = map(int, item)
            dx, dy = xb - xa, yb - ya
            length = math.hypot(dx, dy)
            angle = abs(math.degrees(math.atan2(dy, dx)))
            # Keep near-horizontal candidates in the lower gameplay region.
            if angle <= 18 and length > best_length:
                best_length = length
                best_line = (xa, ya, xb, yb)

    score = min(1.0, best_length / max(1, roi.shape[1] * 0.55))
    stamp = time.strftime("%H:%M:%S")
    if best_line is None or score < 0.20:
        return {
            "detected": False, "score": score,
            "message": f"{stamp} — no clear platform-edge candidate",
        }

    xa, ya, xb, yb = best_line
    # Coordinates are relative to the full display, useful for diagnostics.
    center_x = x0 + (xa + xb) // 2
    center_y = y0 + (ya + yb) // 2
    return {
        "detected": True,
        "score": score,
        "line": (x0 + xa, y0 + ya, x0 + xb, y0 + yb),
        "center": (center_x, center_y),
        "message": (
            f"{stamp} — possible edge at ({center_x}, {center_y}); "
            f"heuristic strength {score:.0%}. Verify visually."
        ),
    }
