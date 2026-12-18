"""Multi-frame Minecraft edge and screen-motion observer; heuristic only."""
from __future__ import annotations
import math
import time
import ctypes.wintypes
from collections import deque

class VisionUnavailable(RuntimeError):
    pass

def _deps():
    try:
        import cv2, numpy as np
        return cv2,np
    except ImportError as exc:
        raise VisionUnavailable("Install opencv-python-headless, numpy and mss.") from exc

def analyze_frame(frame):
    """Find long near-horizontal edge candidates in the gameplay region."""
    cv2,np=_deps()
    if frame is None or not isinstance(frame,np.ndarray) or frame.ndim!=3 or frame.shape[2]<3:
        raise ValueError("frame must be a non-empty 3-channel image")
    h,w=frame.shape[:2]
    if h<100 or w<100: raise ValueError("frame is too small for edge analysis")
    x0,x1=int(w*.08),int(w*.92); y0,y1=int(h*.30),int(h*.96)
    roi=frame[y0:y1,x0:x1,:3]
    gray=cv2.GaussianBlur(cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY),(5,5),0)
    edges=cv2.Canny(gray,45,130)
    lines=cv2.HoughLinesP(edges,1,math.pi/180,threshold=max(25,int(w*.025)),
        minLineLength=max(30,int(w*.07)),maxLineGap=max(8,int(w*.015)))
    candidates=[]
    if lines is not None:
        for xa,ya,xb,yb in lines.reshape(-1,4):
            dx,dy=int(xb-xa),int(yb-ya); length=math.hypot(dx,dy)
            angle=abs(math.degrees(math.atan2(dy,dx)))
            if angle>28 or length<w*.07: continue
            # Hough segments can also come from HUD text or isolated texture.
            # Measure local Canny support along the segment to favor continuous edges.
            sample_count=max(12,min(80,int(length//8)))
            support=0
            for fraction in np.linspace(0.05,0.95,sample_count):
                px=int(round(xa+dx*fraction)); py=int(round(ya+dy*fraction))
                patch=edges[max(0,py-1):min(edges.shape[0],py+2),
                            max(0,px-1):min(edges.shape[1],px+2)]
                if patch.size and np.any(patch):
                    support+=1
            continuity=support/max(1,sample_count)
            cx=x0+(int(xa)+int(xb))//2; cy=y0+(int(ya)+int(yb))//2
            horizontal=max(0.,1.-angle/35.); span=min(1.,length/(w*.55))
            lower=max(0.,min(1.,(cy/h-.30)/.60))
            # Penalize segments hugging the crop boundary, a common source of
            # window/HUD borders rather than a usable platform edge.
            boundary_distance=min(xa,xb,ya,edges.shape[0]-1-ya,yb,edges.shape[0]-1-yb)
            boundary_penalty=0.12 if boundary_distance<5 else 0.0
            score=max(0.,min(1.,.42*span+.25*horizontal+.18*lower+.15*continuity-boundary_penalty))
            candidates.append({"line":(x0+int(xa),y0+int(ya),x0+int(xb),y0+int(yb)),
                "center":(cx,cy),"score":round(score,3),"length":round(length,1),
                "angle_degrees":round(angle,1),"continuity":round(continuity,3),
                "screen_offset":(cx-w//2,cy-h//2)})
    candidates.sort(key=lambda c:c["score"],reverse=True)
    best=candidates[0] if candidates else None
    return {"detected":bool(best and best["score"]>=.35),"score":best["score"] if best else 0.,
        "line":best["line"] if best else None,"center":best["center"] if best else None,
        "screen_offset":best["screen_offset"] if best else None,"candidates":candidates[:8],
        "frame_size":(w,h)}

class EdgeMotionTracker:
    """Tracks candidate persistence and optical flow in screen coordinates."""
    def __init__(self,history=6,near_pixels=95,max_track_jump_px=140):
        self.history=deque(maxlen=max(2,history)); self.near_pixels=float(near_pixels)
        self.max_track_jump_px=float(max_track_jump_px)
        self.previous_gray=None
        self.previous_player_y=None
        self.previous_player_time=None
    def reset(self):
        self.history.clear(); self.previous_gray=None
        self.previous_player_y=None; self.previous_player_time=None

    def update_player_position(self, frame, timestamp=None):
        """Read F3 XYZ and estimate vertical velocity from successive samples."""
        now=time.perf_counter() if timestamp is None else float(timestamp)
        coords=read_f3_coordinates(frame)
        velocity=None
        if self.previous_player_y is not None and self.previous_player_time is not None:
            dt=max(.001,now-self.previous_player_time)
            velocity=(coords["y"]-self.previous_player_y)/dt
        self.previous_player_y=coords["y"]
        self.previous_player_time=now
        return {"player_xyz":coords,
                "vertical_velocity_blocks_per_second":round(velocity,3) if velocity is not None else None,
                "falling_by_y_motion":bool(velocity is not None and velocity < -1.0),
                "position_source":"Minecraft F3 XYZ OCR"}
    def update(self,frame):
        cv2,np=_deps(); result=analyze_frame(frame); h,w=frame.shape[:2]
        gray=cv2.cvtColor(frame[:,:,:3],cv2.COLOR_BGR2GRAY)
        flow_y=motion=0.
        if self.previous_gray is not None and self.previous_gray.shape==gray.shape:
            flow=cv2.calcOpticalFlowFarneback(self.previous_gray,gray,None,.5,2,15,2,5,1.1,0)
            y0,y1=int(h*.28),int(h*.92); x0,x1=int(w*.12),int(w*.88)
            fy=flow[y0:y1,x0:x1,1]; fx=flow[y0:y1,x0:x1,0]
            flow_y=float(np.median(fy))
            motion=float(np.percentile(np.sqrt(fx*fx+fy*fy),75))
        self.previous_gray=gray
        center=result["center"] if result["detected"] else None
        previous_center=next((p for p in reversed(self.history) if p is not None),None)
        track_jump=None
        tracking_reacquired=False
        if center is not None and previous_center is not None:
            track_jump=math.hypot(center[0]-previous_center[0],center[1]-previous_center[1])
            if track_jump > self.max_track_jump_px:
                # A different edge has become the strongest candidate. Do not
                # combine it with the previous edge's persistence history.
                self.history.clear()
                tracking_reacquired=True
        self.history.append(center)
        history=list(self.history)
        valid=[p for p in history if p is not None]
        recent=history[-3:]
        stable=(len(recent)==3 and all(p is not None for p in recent)
                and all(math.hypot(recent[i][0]-recent[i-1][0],
                                   recent[i][1]-recent[i-1][1]) <= self.max_track_jump_px
                        for i in range(1,3)))
        offset=(center[0]-w//2,center[1]-h//2) if center else None
        near=bool(center and center[1]>=h-self.near_pixels)
        # This is intentionally only a warning: camera pitch/turn can mimic falling.
        motion_warning=bool(len(self.history)>1 and flow_y < -2.5 and motion>1.8)
        state="NO_EDGE" if not result["detected"] else ("EDGE_TRACKED" if stable else "EDGE_CANDIDATE")
        if near: state="EDGE_NEAR_SCREEN_BOTTOM"
        if motion_warning: state="POSSIBLE_FALL_OR_CAMERA_MOTION"
        result.update({"state":state,"stable":stable,"history_count":len(valid),
            "edge_offset_from_screen_center":offset,"edge_near_screen_bottom":near,
            "median_vertical_flow":round(flow_y,2),"motion_magnitude_p75":round(motion,2),
            "possible_fall_or_camera_motion":motion_warning,
            "edge_track_jump_pixels":round(track_jump,1) if track_jump is not None else None,
            "edge_tracking_reacquired":tracking_reacquired,
            "edge_track_max_jump_pixels":self.max_track_jump_px,
            "warning":"Screen-space heuristic only; not a 3-D player tracker or confirmed fall detector."})
        return result


def estimate_vertical_velocity(previous_y, current_y, elapsed_seconds,
                                max_abs_speed=100.0):
    """Estimate F3 vertical speed, rejecting stale or implausible OCR samples.

    Returns None when the interval is too short/long or the coordinate jump
    exceeds the configured physical plausibility bound. This is a screen/OCR
    safety filter, not authoritative game physics.
    """
    values = (previous_y, current_y, elapsed_seconds, max_abs_speed)
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) for v in values):
        return None
    if elapsed_seconds < 0.03 or elapsed_seconds > 0.75:
        return None
    if max_abs_speed <= 0:
        return None
    velocity = (current_y - previous_y) / elapsed_seconds
    if not math.isfinite(velocity) or abs(velocity) > max_abs_speed:
        return None
    return velocity


def parse_f3_coordinates(text):
    """Parse the XYZ line copied/OCR-read from Minecraft Java F3 debug text."""
    import re
    match=re.search(r"XYZ:\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)",text,re.I)
    if not match:
        return None
    return {"x":float(match.group(1)),"y":float(match.group(2)),"z":float(match.group(3))}

def read_f3_coordinates(frame):
    """Read player XYZ from the F3 overlay; requires optional Tesseract OCR."""
    try:
        import pytesseract
    except ImportError as exc:
        raise VisionUnavailable("F3 coordinate tracking needs optional pytesseract and the Tesseract OCR app.") from exc
    h,w=frame.shape[:2]
    # Java debug XYZ is in the upper-left text block; crop broadly for UI scale variants.
    crop=frame[:int(h*.36),:int(w*.48),:3]
    cv2,np=_deps()
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    gray=cv2.resize(gray,None,fx=1.5,fy=1.5,interpolation=cv2.INTER_CUBIC)
    text=pytesseract.image_to_string(gray,config="--psm 6")
    coords=parse_f3_coordinates(text)
    if coords is None:
        raise VisionUnavailable("Could not read XYZ. Enable Minecraft F3 debug overlay and keep it visible.")
    return coords

def capture_game_frame(hwnd=None):
    """Capture the connected Minecraft client area, even when the controller has focus.

    The HWND comes from normal window enumeration. This does not read game
    memory or inject code; the game window must remain visible.
    """
    try:
        import mss,numpy as np
    except ImportError as exc:
        raise VisionUnavailable("Install the vision dependencies from requirements.txt.") from exc
    from .win_input import minecraft_window_info, minecraft_is_foreground, user32
    import ctypes
    if hwnd is None:
        if not minecraft_is_foreground():
            raise VisionUnavailable("Connect Minecraft first; no connected window handle is available.")
        info = minecraft_window_info()
        if not info:
            raise VisionUnavailable("No active Minecraft window was detected.")
        hwnd = info["hwnd"]
    if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
        raise VisionUnavailable("The connected Minecraft window was closed or is no longer visible. Reconnect.")
    user32.GetClientRect.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
    user32.GetClientRect.restype = ctypes.wintypes.BOOL
    user32.ClientToScreen.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.POINT)]
    user32.ClientToScreen.restype = ctypes.wintypes.BOOL
    rect = ctypes.wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        raise VisionUnavailable("Could not read the Minecraft client window bounds.")
    origin = ctypes.wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        raise VisionUnavailable("Could not locate the Minecraft client area on screen.")
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 100 or height < 100:
        raise VisionUnavailable("Minecraft window is minimized or too small.")
    with mss.mss() as cap:
        region = {"left": origin.x, "top": origin.y, "width": width, "height": height}
        return np.asarray(cap.grab(region))[:,:,:3].copy()

def analyze_game_view(hwnd=None):
    frame=capture_game_frame(hwnd); result=analyze_frame(frame)
    result["message"]=(f"{time.strftime('%H:%M:%S')} — {len(result['candidates'])} candidates; "
        f"best confidence {result['score']:.0%}. Verify visually; candidates are not confirmed block edges.")
    return result
