"""Auto Telly Bridge — Windows external input controller prototype.

Sends ordinary desktop keyboard/mouse input only. No game-memory access,
process injection, or anti-cheat bypass. Use only where automation is allowed.
"""
from __future__ import annotations
import json
import os
import tkinter as tk
import threading
import time
from tkinter import ttk, messagebox
from pathlib import Path

from core.engine import BridgeEngine, EngineConfig
from core.win_input import minecraft_is_foreground, focus_last_minecraft_window, list_minecraft_windows, connect_minecraft_window, minecraft_window_info, right_click, user32
from core.vision import analyze_game_view, capture_game_frame, read_f3_coordinates, EdgeMotionTracker, VisionUnavailable
from core.planner import GuidedBridgeSession, estimate_telly_plan
from core.distance import EdgeDistanceCalibrator
from core.world_state import WorldStateTracker
from core.targeting import read_targeted_block, TargetPlacementVerifier
from core.speed_telly import build_plan, SpeedTellyPlacementSequence

if os.name == "nt":
    DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "AutoTellyBridge"
else:
    DATA_DIR = Path.home() / ".autotellybridge"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = DATA_DIR / "settings.json"
DEFAULTS = {"block_count": 20, "sweep_pixels": 26, "sweep_seconds": 0.72,
            "place_interval": 0.22, "sprint": True, "camera_sweep": True}


class App:
    def __init__(self, root):
        self.root = root
        root.title("Telly Bridge — Dual Mode Windows Controller")
        root.geometry("600x800")
        root.minsize(560, 720)
        root.configure(bg="#10151d")
        self.values = DEFAULTS.copy()
        try:
            if CONFIG_FILE.exists():
                self.values.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass
        self.engine = BridgeEngine(self.on_status)
        from core.mod_bridge import SpeedTellyModBridge
        self.speed_mod = SpeedTellyModBridge()
        self.guided_session = None
        self.edge_tracker = EdgeMotionTracker()
        self.world_state_tracker = WorldStateTracker(fall_speed_threshold=3.0, required_samples=2)
        self.placement_verifier = TargetPlacementVerifier(required_samples=2)
        self.speed_sequence = SpeedTellyPlacementSequence(stable_samples=2)
        self.speed_guided_running = False
        self.speed_guided_busy = False
        self.speed_guided_status = tk.StringVar(value='Guided Speed Telly: stopped')
        self.expected_block_id = tk.StringVar(value='')
        self.distance_calibrator = EdgeDistanceCalibrator.from_dict(self.values.get('edge_distance_calibration'))
        self.distance_point_a = tk.DoubleVar(value=2.0)
        self.distance_point_b = tk.DoubleVar(value=6.0)
        self.distance_status = tk.StringVar(value=self.distance_calibrator.status())
        self.edge_monitor_running = False
        self.track_f3_position = tk.BooleanVar(value=False)
        self.manual_face_confirm = tk.BooleanVar(value=False)
        self.connection_status = tk.StringVar(value="Minecraft: not connected")
        self.connected_hwnd = None
        self._build_ui()
        self._poll_hotkeys()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#090a10")
        style.configure("TLabel", background="#090a10", foreground="#f0efff", font=("Segoe UI", 10))
        style.configure("Sub.TLabel", foreground="#aaa8c4", background="#090a10")
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8, background="#7957e8", foreground="white")
        style.map("TButton", background=[("active", "#9678ff"), ("pressed", "#6040c8")])
        style.configure("TCheckbutton", background="#090a10", foreground="#f0efff")
        style.configure("TNotebook", background="#090a10", borderwidth=0)
        style.configure("TNotebook.Tab", background="#29223f", foreground="#eee8ff", padding=(18, 8), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "#7957e8")], foreground=[("selected", "#ffffff")])
        style.configure("TLabelframe", background="#090a10", foreground="#e8e2ff")
        style.configure("TLabelframe.Label", background="#090a10", foreground="#c6b5ff")

        box = ttk.Frame(self.root, padding=18)
        box.pack(fill="both", expand=True)
        header = tk.Frame(box, bg="#090a10")
        header.pack(fill="x", pady=(0, 12))
        tk.Label(header, text="SPEED TELLY", bg="#090a10", fg="#ffffff", font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(header, text=" BRIDGE", bg="#090a10", fg="#9d80ff", font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(header, text="Windows controller", bg="#090a10", fg="#aaa8c4", font=("Segoe UI", 9)).pack(side="right", anchor="s")

        mode_box = ttk.LabelFrame(box, text="BRIDGE MODE", padding=8)
        mode_box.pack(fill="x", pady=(0, 8))
        ttk.Combobox(mode_box, textvariable=self.mode, state="readonly", values=("normal", "speed")).pack(fill="x")
        ttk.Label(mode_box, text="normal = built-in Telly Bridge · speed = original Speed Telly mod controls (B / N / V).", style="Sub.TLabel", wraplength=510).pack(anchor="w", pady=(4, 0))
        ttk.Label(mode_box, textvariable=self.speed_mod_status, style="Sub.TLabel", wraplength=510).pack(anchor="w", pady=(3, 0))
        speed_actions = ttk.Frame(mode_box); speed_actions.pack(fill="x", pady=(5, 0))
        ttk.Button(speed_actions, text="Toggle chained flats (N)", command=self.toggle_speed_flats).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ttk.Button(speed_actions, text="Queue speed (V)", command=self.queue_speed).pack(side="left", fill="x", expand=True, padx=(3, 0))

        connection = tk.Frame(box, bg="#171522", padx=10, pady=7)
        connection.pack(fill="x", pady=(0, 8))
        tk.Label(connection, textvariable=self.connection_status, bg="#171522", fg="#9ee7b4", font=("Segoe UI", 9, "bold")).pack(side="left", fill="x", expand=True)
        ttk.Button(connection, text="CONNECT TO MINECRAFT", command=self.connect_to_minecraft).pack(side="right")

        status = tk.Frame(box, bg="#171522", padx=12, pady=9)
        status.pack(fill="x", pady=(0, 10))
        self.status = tk.StringVar(value="Status: STOPPED")
        self.progress = tk.StringVar(value="Clicks sent: 0 / 20")
        tk.Label(status, textvariable=self.status, bg="#171522", fg="#9ee7b4", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(status, textvariable=self.progress, bg="#171522", fg="#d2cce8").pack(anchor="w", pady=(3, 0))

        tabs = ttk.Notebook(box)
        tabs.pack(fill="both", expand=True)
        auto = ttk.Frame(tabs, padding=12)
        utility = ttk.Frame(tabs, padding=12)
        misc = ttk.Frame(tabs, padding=12)
        tabs.add(auto, text="AUTO CLICKER")
        tabs.add(utility, text="UTILITY")
        tabs.add(misc, text="MISC")

        self.block = tk.IntVar(value=self.values.get("block_count", 20))
        self.sweep = tk.IntVar(value=self.values.get("sweep_pixels", 26))
        self.period = tk.DoubleVar(value=self.values.get("sweep_seconds", .72))
        self.interval = tk.DoubleVar(value=self.values.get("place_interval", .22))
        self.sprint = tk.BooleanVar(value=self.values.get("sprint", True))
        self.camera = tk.BooleanVar(value=self.values.get("camera_sweep", True))
        self.cps = tk.DoubleVar(value=round(1 / max(.05, self.interval.get()), 1))
        self.turn_pixels = tk.IntVar(value=self.values.get("turn_pixels", 800))
        self.pitch_pixels = tk.IntVar(value=self.values.get("pitch_pixels", 110))
        self.jump_ms = tk.IntVar(value=self.values.get("jump_ms", 240))
        self.fall_blocks = tk.DoubleVar(value=self.values.get("fall_distance", 2.0))
        self.blocks_per_turn = tk.IntVar(value=self.values.get("blocks_per_turn", 9))
        self.bridge_distance = tk.IntVar(value=self.values.get("bridge_distance", 12))
        self.segment_length = tk.IntVar(value=self.values.get("segment_length", 6))
        self.plan_status = tk.StringVar(value="Plan: set bridge length and blocks per turn.")
        self.mode = tk.StringVar(value="normal")
        self.speed_mod_status = tk.StringVar(value="Speed Telly Mod: stopped · requires compatible upstream mod.")

        ttk.Label(auto, text="Auto clicker [bind: none]").pack(anchor="w", pady=(2, 5))
        ttk.Label(auto, text="Right clicker [bind: none]").pack(anchor="w")
        ttk.Label(auto, text="Placement rate (CPS)").pack(anchor="w", pady=(9, 0))
        cpsrow = ttk.Frame(auto)
        cpsrow.pack(fill="x")
        ttk.Scale(cpsrow, from_=1.0, to=20.0, variable=self.cps, command=self._cps_changed).pack(side="left", fill="x", expand=True)
        ttk.Label(cpsrow, textvariable=self.cps, width=5).pack(side="right")
        ttk.Label(auto, text="180° turn calibration (mouse counts)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(auto, textvariable=self.turn_pixels, from_=100, to=3000, increment=25, width=10).pack(anchor="w")
        ttk.Label(auto, text="Downward aim adjustment (mouse counts)").pack(anchor="w", pady=(6, 0))
        ttk.Spinbox(auto, textvariable=self.pitch_pixels, from_=0, to=500, increment=5, width=10).pack(anchor="w")
        ttk.Label(auto, text="Jump phase duration (milliseconds)").pack(anchor="w", pady=(6, 0))
        ttk.Spinbox(auto, textvariable=self.jump_ms, from_=100, to=600, increment=10, width=10).pack(anchor="w")
        ttk.Label(auto, text="Camera jitter / sweep").pack(anchor="w", pady=(8, 0))
        ttk.Scale(auto, from_=0, to=160, variable=self.sweep).pack(fill="x")
        ttk.Checkbutton(auto, text="Hold sprint", variable=self.sprint).pack(anchor="w", pady=3)
        ttk.Checkbutton(auto, text="Camera movement (prototype)", variable=self.camera).pack(anchor="w")

        actions = ttk.Frame(auto)
        actions.pack(fill="x", pady=(15, 4))
        ttk.Button(actions, text="START (F7)", command=self.start).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(actions, text="PAUSE (F8)", command=self.pause).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(actions, text="STOP (F9)", command=self.stop).pack(side="left", fill="x", expand=True, padx=(4, 0))


        ttk.Label(utility, text="TELLY BRIDGE PLAN", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(utility, text="Bridge length (horizontal blocks)").pack(anchor="w", pady=(10, 0))
        ttk.Spinbox(utility, textvariable=self.bridge_distance, from_=1, to=256, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Horizontal progress per Telly cycle (blocks)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.segment_length, from_=2, to=10, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Blocks placed per Telly cycle (starting estimate: 9)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.blocks_per_turn, from_=1, to=8, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Fall / air window (blocks; planning only)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.fall_blocks, from_=.5, to=5.0, increment=.25, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Button(utility, text="Calculate block plan", command=self.update_plan).pack(fill="x", pady=(10, 6))
        ttk.Label(utility, textvariable=self.plan_status, style="Sub.TLabel", wraplength=490).pack(anchor="w")
        ttk.Separator(utility).pack(fill="x", pady=10)

        self.forward_confirm = tk.BooleanVar(value=False)
        self.safe_world_confirm = tk.BooleanVar(value=False)
        ttk.Label(misc, text="SAFETY & DIAGNOSTICS", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Checkbutton(misc, text="I confirmed the forward direction", variable=self.forward_confirm).pack(anchor="w", pady=(10, 2))
        ttk.Checkbutton(misc, text="Private/offline world where automation is permitted", variable=self.safe_world_confirm).pack(anchor="w")
        ttk.Button(misc, text="Analyze Minecraft screen", command=self.analyze_view).pack(fill="x", pady=(12, 6))
        edge_buttons = ttk.Frame(misc)
        edge_buttons.pack(fill="x", pady=(0, 6))
        ttk.Button(edge_buttons, text="Start live edge tracking", command=self.start_edge_monitor).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ttk.Button(edge_buttons, text="Stop tracking", command=self.stop_edge_monitor).pack(side="left", fill="x", expand=True, padx=(3, 0))
        self.vision_status = tk.StringVar(value="Vision: not analyzed — experimental screen-space tracker")
        ttk.Label(misc, textvariable=self.vision_status, style="Sub.TLabel", wraplength=490).pack(anchor="w")
        ttk.Checkbutton(misc, text="Read player XYZ from F3 overlay (optional Tesseract OCR)", variable=self.track_f3_position).pack(anchor="w", pady=(6, 0))
        ttk.Checkbutton(misc, text="I will manually confirm the requested block face when F3 does not show hit-face data", variable=self.manual_face_confirm).pack(anchor="w", pady=(4, 0))
        ttk.Label(misc, text="Enable F3 in Minecraft. XYZ tracking estimates vertical speed from successive readings. Install Tesseract OCR and Python pytesseract for this option.", style="Sub.TLabel", wraplength=490).pack(anchor="w")
        ttk.Label(misc, text="PLACEMENT CHECK (keep the crosshair on the newly placed block)", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 2))
        ttk.Entry(misc, textvariable=self.expected_block_id).pack(fill="x")
        ttk.Label(misc, text="Optional expected block ID, e.g. minecraft:stone. Leave blank to accept any non-air block at the predicted coordinate.", style="Sub.TLabel", wraplength=490).pack(anchor="w")
        ttk.Button(misc, text="Arm verifier from current F3 target", command=self.arm_placement_verifier).pack(fill="x", pady=(4, 0))
        ttk.Label(misc, text="EDGE DISTANCE CALIBRATION (same flat platform, same FOV/camera pitch)", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 3))
        calrow = ttk.Frame(misc); calrow.pack(fill="x")
        ttk.Label(calrow, text="Point A: known blocks").pack(side="left")
        ttk.Spinbox(calrow, textvariable=self.distance_point_a, from_=0.5, to=40, increment=0.5, width=6).pack(side="left", padx=5)
        ttk.Button(calrow, text="Capture A", command=lambda: self.capture_distance_point("a")).pack(side="left", padx=4)
        calrow2 = ttk.Frame(misc); calrow2.pack(fill="x", pady=(4, 0))
        ttk.Label(calrow2, text="Point B: known blocks").pack(side="left")
        ttk.Spinbox(calrow2, textvariable=self.distance_point_b, from_=0.5, to=40, increment=0.5, width=6).pack(side="left", padx=5)
        ttk.Button(calrow2, text="Capture B", command=lambda: self.capture_distance_point("b")).pack(side="left", padx=4)
        ttk.Label(misc, textvariable=self.distance_status, style="Sub.TLabel", wraplength=490).pack(anchor="w", pady=(5, 0))
        ttk.Label(misc, text="Calibrated estimate only: requires two manually measured distances to the SAME visible edge, fixed FOV/pitch, level ground and unchanged resolution. Not a world-coordinate measurement.", style="Sub.TLabel", wraplength=490).pack(anchor="w", pady=(4, 0))
        ttk.Button(misc, text="Save settings", command=self.save).pack(anchor="e", pady=(12, 0))

        note = ("Timed Telly practice: jump → turn back → place burst → turn forward. "
                "Requires mouse calibration; it cannot detect the void or verify blocks. Use a private creative world.")
        tk.Label(box, text=note, bg="#090a10", fg="#e6bd78", justify="left", wraplength=550, font=("Segoe UI", 9)).pack(fill="x", pady=(10, 0))
        ttk.Label(box, text="F7 start/resume · F8 pause · F9 emergency stop", style="Sub.TLabel").pack(anchor="w", pady=(7, 0))
        self.update_plan()

    def _cps_changed(self, _value=None):
        try:
            self.interval.set(1.0 / max(1.0, float(self.cps.get())))
        except (ValueError, tk.TclError, ZeroDivisionError):
            pass


    def preview_speed_telly(self):
        if not self.track_f3_position.get():
            messagebox.showwarning("Speed Telly", "Enable F3 target tracking first.")
            return
        self.speed_plan_status.set("Speed Telly: reading F3 target…")
        def worker():
            try:
                frame = capture_game_frame(self.connected_hwnd)
                world, _ = read_targeted_block(frame)
                target = world["target"]
                ledge = (int(target["x"]), int(target["y"]), int(target["z"]))
                plan = build_plan(ledge, self.speed_direction.get(), self.speed_pattern.get())
                lines = [f"Start ledge: {ledge} | direction: {self.speed_direction.get()}"]
                for index, face in enumerate(plan, 1):
                    lines.append(f"{index}. aim at {face.anchor} face {face.face} -> place at {face.destination}")
                message = "\n".join(lines)
            except Exception as exc:
                message = f"Speed Telly preview unavailable: {exc}"
            try:
                self.root.after(0, lambda: self.speed_plan_status.set(message))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True, name="SpeedTellyPlanPreview").start()

    def start_guided_speed_telly(self):
        if not self.connected_hwnd or not user32.IsWindow(self.connected_hwnd):
            messagebox.showwarning("Speed Telly", "Connect to the Minecraft window first.")
            return
        if not self.track_f3_position.get():
            messagebox.showwarning("Speed Telly", "Enable F3 target tracking and keep the F3 overlay visible.")
            return
        if self.speed_guided_running:
            return
        direction = self.speed_direction.get()
        pattern = self.speed_pattern.get()
        expected_block_id = self.expected_block_id.get().strip() or None
        hwnd = self.connected_hwnd
        self.speed_guided_status.set("Reading starting ledge from F3…")
        def worker():
            try:
                if not connect_minecraft_window(hwnd):
                    raise RuntimeError("Could not focus Minecraft to read the starting ledge.")
                import time
                time.sleep(.18)
                if user32.GetForegroundWindow() != hwnd:
                    raise RuntimeError("Minecraft lost focus before reading the starting ledge.")
                frame = capture_game_frame(hwnd)
                world, _ = read_targeted_block(frame)
                t = world["target"]
                ledge = (int(t["x"]), int(t["y"]), int(t["z"]))
                snap = self.speed_sequence.arm(
                    ledge, direction, pattern, expected_block_id)
                self.speed_guided_running = True
                message = (f"Armed at {ledge}. Step 1/{snap['pattern_blocks']}: "
                           f"aim at support {snap['expected_anchor']} face {snap['expected_face']}. "
                           "No block is placed automatically.")
                self.root.after(0, lambda: self.speed_guided_status.set(message))
                self.root.after(250, self._guided_speed_telly_tick)
            except Exception as exc:
                error_message = str(exc)
                self.root.after(0, lambda message=error_message: self.speed_guided_status.set(f"Cannot start: {message}"))
        threading.Thread(target=worker, daemon=True, name="SpeedTellyGuidedStart").start()

    def _guided_speed_telly_tick_result(self, message):
        self.speed_guided_busy = False
        if self.speed_guided_running:
            self.speed_guided_status.set(message)
            self.root.after(500, self._guided_speed_telly_tick)

    def _guided_speed_telly_tick(self):
        if not self.speed_guided_running or self.speed_guided_busy:
            return
        self.speed_guided_busy = True
        manual_face_confirmed = bool(self.manual_face_confirm.get())
        hwnd = self.connected_hwnd
        def worker():
            try:
                if self.speed_sequence.state == "awaiting_placement_confirmation":
                    msg = ("One placement click was sent. Aim directly at the newly placed block, "
                           "then press PLACE ONE BLOCK / VERIFY to check its coordinate.")
                    self.root.after(0, lambda: self._guided_speed_telly_tick_result(msg))
                    return
                frame = capture_game_frame(self.connected_hwnd)
                world, _ = read_targeted_block(frame)
                state = self.speed_sequence.observe_support(
                    world["target"], manual_face_confirmed=manual_face_confirmed)
                if state.get("ready_to_place"):
                    msg = (f"READY: support face confirmed at {state['expected_anchor']} "
                           f"({state['expected_face']}). Press PLACE ONE BLOCK / VERIFY "
                           "to recheck and send one click; then aim at the new block and press again.")
                else:
                    msg = (f"Waiting for crosshair: aim at {state.get('expected_anchor')} "
                           f"face {state.get('expected_face')} · confirmed "
                           f"{state['confirmed_blocks']}/{state['pattern_blocks']}")
            except Exception as exc:
                msg = f"F3 tracking unavailable: {exc}"
            def finish():
                self.speed_guided_busy = False
                if self.speed_guided_running:
                    self.speed_guided_status.set(msg)
                    self.root.after(350, self._guided_speed_telly_tick)
            try:
                self.root.after(0, finish)
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True, name="SpeedTellyGuidedAim").start()

    def confirm_guided_placement(self):
        if not self.speed_guided_running:
            messagebox.showwarning("Speed Telly", "Start a guided sequence first.")
            return
        if self.speed_sequence.state == "ready_to_place":
            if self.speed_guided_busy:
                return
            self.speed_guided_busy = True
            self.speed_guided_status.set("Rechecking support face before one placement click…")
            hwnd = self.connected_hwnd
            manual_face_confirmed = bool(self.manual_face_confirm.get())
            def place_worker():
                try:
                    import time
                    if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
                        raise RuntimeError("Minecraft window disconnected; no click sent.")
                    if not connect_minecraft_window(hwnd):
                        raise RuntimeError("Could not focus the connected Minecraft window; no click sent.")
                    time.sleep(.18)
                    if user32.GetForegroundWindow() != hwnd:
                        raise RuntimeError("Minecraft lost focus; no click sent.")
                    frame = capture_game_frame(hwnd)
                    world, _ = read_targeted_block(frame)
                    check = self.speed_sequence.observe_support(
                        world["target"], manual_face_confirmed=manual_face_confirmed)
                    if not check.get("ready_to_place"):
                        raise RuntimeError("Support face no longer matches. Re-aim and wait for stable confirmation; no click sent.")
                    right_click()
                    self.speed_sequence.use_sent()
                    msg = (f"ONE right-click sent for {self.speed_sequence.current.destination}. "
                           "Now aim at the newly placed block and press PLACE ONE BLOCK / VERIFY again.")
                except Exception as exc:
                    msg = f"Placement stopped safely: {exc}"
                def finish_place():
                    self.speed_guided_busy = False
                    if self.speed_guided_running:
                        self.speed_guided_status.set(msg)
                try:
                    self.root.after(0, finish_place)
                except tk.TclError:
                    pass
            threading.Thread(target=place_worker, daemon=True, name="SpeedTellySinglePlacement").start()
            return
        if self.speed_sequence.state != "awaiting_placement_confirmation":
            messagebox.showwarning("Speed Telly", "Wait until the expected support face is confirmed.")
            return
        if self.speed_guided_busy:
            return
        self.speed_guided_busy = True
        self.speed_guided_status.set("Checking the new block's F3 coordinate and block ID…")
        def worker():
            try:
                import time
                result = None
                for sample in range(2):
                    if not self.speed_guided_running:
                        return
                    hwnd = self.connected_hwnd
                    if not hwnd or not user32.IsWindow(hwnd) or not connect_minecraft_window(hwnd):
                        raise RuntimeError("Minecraft window unavailable or could not be focused.")
                    time.sleep(.15)
                    if user32.GetForegroundWindow() != hwnd:
                        raise RuntimeError("Minecraft lost focus; verification paused.")
                    frame = capture_game_frame(hwnd)
                    world, _ = read_targeted_block(frame)
                    result = self.speed_sequence.observe_placed_block(world["target"])
                    if sample == 0 and not result.get("confirmed"):
                        time.sleep(.35)
                if result and result.get("confirmed"):
                    snap = self.speed_sequence.snapshot()
                    if snap["state"] == "complete":
                        msg = (f"PATTERN COMPLETE: {snap['confirmed_blocks']} blocks confirmed "
                               "by stable F3 target readings.")
                    else:
                        msg = (f"Block confirmed at {result['observed_xyz']}. Next: aim at "
                               f"{snap['expected_anchor']} face {snap['expected_face']} "
                               f"({snap['confirmed_blocks']}/{snap['pattern_blocks']}).")
                else:
                    msg = ("Not confirmed. Keep the crosshair directly on the new block at "
                           f"{self.speed_sequence.current.destination} and press CONFIRM again.")
            except Exception as exc:
                msg = f"Placement verification unavailable: {exc}"
            def finish():
                self.speed_guided_busy = False
                if self.speed_guided_running:
                    self.speed_guided_status.set(msg)
                    if self.speed_sequence.state == "complete":
                        self.stop_guided_speed_telly()
                    elif self.speed_sequence.state == "awaiting_support_aim":
                        self.root.after(350, self._guided_speed_telly_tick)
            try:
                self.root.after(0, finish)
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True, name="SpeedTellyPlacementCheck").start()

    def stop_guided_speed_telly(self):
        self.speed_guided_running = False
        self.speed_guided_busy = False
        self.speed_sequence.reset()
        self.speed_guided_status.set("Guided Speed Telly: stopped — no further inputs will be sent.")

    def update_plan(self):
        try:
            distance = max(1, min(256, int(self.bridge_distance.get())))
            per_turn = max(1, min(8, int(self.blocks_per_turn.get())))
            fall = max(.5, min(5.0, float(self.fall_blocks.get())))
            segment = max(2, min(10, int(self.segment_length.get())))
            estimate = estimate_telly_plan(distance, segment, per_turn)
            cycles = estimate["cycles"]
            total = estimate["blocks"]
            self.plan_status.set(
                f"Estimate: {cycles} Telly cycles · {total} placed blocks "
                f"({per_turn} per turn; {segment} horizontal blocks/cycle) · fall window {fall:g} blocks. "
                "Tune in a safe practice world.")
        except (ValueError, tk.TclError):
            self.plan_status.set("Enter valid distances and block counts.")

    def config(self):
        self._cps_changed()
        return EngineConfig(
            max(1, min(256, int(self.block.get()))),
            max(0, min(160, int(self.sweep.get()))),
            max(.25, min(4, float(self.period.get()))),
            max(.05, min(1.0, float(self.interval.get()))),
            bool(self.sprint.get()), False, True,
            max(1, min(64, estimate_telly_plan(int(self.bridge_distance.get()),
                int(self.segment_length.get()), int(self.blocks_per_turn.get()))["cycles"])),
            max(1, min(16, int(self.blocks_per_turn.get()))),
            max(100, min(600, int(self.jump_ms.get()))),
            max(100, min(3000, int(self.turn_pixels.get()))),
            max(0, min(500, int(self.pitch_pixels.get()))),
            max(30, min(250, round(1000 / max(1.0, float(self.cps.get()))))), 120)

    def save(self):
        try:
            cfg = self.config()
            data = {"block_count": cfg.block_count, "sweep_pixels": cfg.sweep_pixels,
                    "sweep_seconds": cfg.sweep_seconds, "place_interval": cfg.place_interval,
                    "sprint": cfg.sprint, "camera_sweep": cfg.camera_sweep,
                    "fall_distance": float(self.fall_blocks.get()),
                    "blocks_per_turn": int(self.blocks_per_turn.get()),
                    "bridge_distance": int(self.bridge_distance.get()),
                    "segment_length": int(self.segment_length.get()),
                    "turn_pixels": int(self.turn_pixels.get()),
                    "pitch_pixels": int(self.pitch_pixels.get()),
                    "jump_ms": int(self.jump_ms.get()),
                    "telly_blocks": int(self.blocks_per_turn.get()),
                    "edge_distance_calibration": self.distance_calibrator.to_dict()}
            CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.values = data
            self.on_status("settings saved", self.engine.placements, cfg.block_count)
        except Exception as exc:
            messagebox.showerror("Settings", str(exc))

    def connect_to_minecraft(self):
        """Attach the external controller to a visible Minecraft window."""
        try:
            windows = list_minecraft_windows()
            if not windows:
                self.connection_status.set("Minecraft: no visible game window found")
                messagebox.showwarning("Minecraft not found", "Open Minecraft Java, leave it at the main game window, then connect again.")
                return
            # Prefer an already foreground game window; otherwise use the first discovered game window.
            current = minecraft_window_info()
            selected = current["hwnd"] if current else windows[0]["hwnd"]
            if not connect_minecraft_window(selected):
                self.connection_status.set("Minecraft: found, but Windows did not grant focus")
                messagebox.showwarning("Connection failed", "Windows did not focus the Minecraft window. Click the game window and retry.")
                return
            info = minecraft_window_info() or {"title": "Minecraft"}
            self.connected_hwnd = selected
            self.connection_status.set("Connected: " + info["title"][:55])
        except Exception as exc:
            self.connection_status.set("Minecraft: connection error")
            messagebox.showerror("Minecraft connection", str(exc))

    def start(self):
        if not self.forward_confirm.get() or not self.safe_world_confirm.get():
            messagebox.showwarning("Safety confirmation", "Confirm forward direction and a private/offline world before starting.")
            return
        if not self.connected_hwnd or not user32.IsWindow(self.connected_hwnd) or not user32.IsWindowVisible(self.connected_hwnd):
            self.connected_hwnd = None
            self.connection_status.set("Minecraft: disconnected — reconnect required")
            messagebox.showwarning("Minecraft not connected", "Connect to Minecraft first.")
            return
        if not minecraft_is_foreground() and not connect_minecraft_window(self.connected_hwnd):
            messagebox.showwarning("Minecraft focus required", "Focus the connected Minecraft window and retry.")
            return
        if self.mode.get() == "speed":
            if not self.speed_mod.start_main():
                messagebox.showwarning("Speed Telly", "Could not send the B key. Check Minecraft focus and key bindings.")
                return
            self.speed_mod_status.set("Speed Telly Mod: running · holding B.")
            self.status.set("Status: SPEED TELLY MOD RUNNING")
            self.progress.set("Original in-game mod handles movement, camera, placement and recovery.")
            return
        try:
            cfg = self.config()
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return
        self.engine.start(cfg)

    def toggle_speed_flats(self):
        if self.mode.get() != "speed":
            messagebox.showinfo("Speed Telly", "Select Speed Telly mode first.")
            return
        if not self.connected_hwnd or not connect_minecraft_window(self.connected_hwnd):
            messagebox.showwarning("Minecraft", "Connect to and focus Minecraft first.")
            return
        active = self.speed_mod.toggle_flats()
        self.speed_mod_status.set("Chained flats N held." if active else "Chained flats N released.")

    def queue_speed(self):
        if self.mode.get() != "speed":
            messagebox.showinfo("Speed Telly", "Select Speed Telly mode first.")
            return
        if not self.connected_hwnd or not connect_minecraft_window(self.connected_hwnd):
            messagebox.showwarning("Minecraft", "Connect to and focus Minecraft first.")
            return
        self.speed_mod.queue_speed()
        self.speed_mod_status.set("V sent once; use after a qualifying landing.")

    def pause(self):
        if self.mode.get() == "speed":
            self.speed_mod.pause()
            self.speed_mod_status.set("Speed Telly Mod paused; B and N released.")
        else:
            self.engine.pause()

    def stop(self):
        self.engine.stop()
        self.speed_mod.stop()
        self.speed_mod_status.set("Speed Telly Mod stopped; keys released.")
        if self.guided_session is not None:
            snapshot = self.guided_session.abort()
            self.guided_status.set(f"Guided session: {snapshot.phase.value} · emergency stop recorded")

    def on_status(self, message, count, total):
        try:
            self.root.after(0, lambda: self._update(message, count, total))
        except tk.TclError:
            pass

    def _update(self, message, count, total):
        self.status.set("Status: " + message.upper())
        self.progress.set(f"Placement clicks sent (not verified): {count} / {total}")

    def _poll_hotkeys(self):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            for vk, callback in ((0x76, self.start), (0x77, self.pause), (0x78, self.stop)):
                down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                previous = getattr(self, f"_k{vk}", False)
                if down and not previous:
                    callback()
                setattr(self, f"_k{vk}", down)
        except Exception:
            pass
        self.root.after(50, self._poll_hotkeys)

    def close(self):
        self.engine.stop()
        self.speed_mod.stop()
        self.root.after(150, self.root.destroy)


def main():
    if os.name != "nt":
        raise SystemExit("Windows only")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
