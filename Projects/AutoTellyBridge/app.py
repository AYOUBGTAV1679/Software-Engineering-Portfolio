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
from core.game_bridge import LocalGameBridge, GameBridgeError
from core.win_input import minecraft_is_foreground, focus_last_minecraft_window, list_minecraft_windows, connect_minecraft_window, minecraft_window_info, right_click, user32
from core.vision import analyze_game_view, capture_game_frame, read_f3_coordinates, EdgeMotionTracker, VisionUnavailable
from core.planner import GuidedBridgeSession, estimate_telly_plan, estimate_edge_aware_telly_plan
from core.distance import EdgeDistanceCalibrator, EdgeDistanceTracker
from core.world_state import WorldStateTracker
from core.targeting import read_targeted_block, TargetPlacementVerifier
from core.speed_telly import build_plan, SpeedTellyPlacementSequence
from core.autopilot import ExternalTellyPilot, PilotConfig
from core.camera_motion import comfort_profile

if os.name == "nt":
    DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "AutoTellyBridge"
else:
    DATA_DIR = Path.home() / ".autotellybridge"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = DATA_DIR / "settings.json"
DEFAULTS = {"block_count": 20, "sweep_pixels": 26, "sweep_seconds": 0.72,
            "place_interval": 0.22, "sprint": True, "camera_sweep": True, "blocks_per_turn": 8}


class App:
    def __init__(self, root):
        self.root = root
        root.title("Speed Telly Bridge — Windows Controller")
        root.geometry("600x800")
        root.minsize(560, 720)
        root.configure(bg="#10151d")
        self.values = DEFAULTS.copy()
        try:
            if CONFIG_FILE.exists():
                self.values.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass
        # Older builds defaulted this setting to 9 although the UI accepts only 1–8.
        try:
            self.values["blocks_per_turn"] = max(1, min(8, int(self.values.get("blocks_per_turn", 8))))
        except (TypeError, ValueError):
            self.values["blocks_per_turn"] = 8
        self.keybinds = {"start": 0x76, "pause": 0x77, "stop": 0x78}
        stored_binds = self.values.get("keybinds", {})
        if isinstance(stored_binds, dict):
            for action in self.keybinds:
                value = stored_binds.get(action)
                if isinstance(value, int) and not isinstance(value, bool) and 0x08 <= value <= 0xFE:
                    self.keybinds[action] = value
        self.telly_mode = tk.StringVar(value=self.values.get("telly_mode", "normal"))
        if self.telly_mode.get() not in ("normal", "speed"):
            self.telly_mode.set("normal")
        self._keybind_capture = None
        self._keybind_labels = {}
        self.engine = BridgeEngine(self.on_status)
        self.guided_session = None
        self.edge_tracker = EdgeMotionTracker()
        self.world_state_tracker = WorldStateTracker(fall_speed_threshold=3.0, required_samples=2)
        self.placement_verifier = TargetPlacementVerifier(required_samples=2)
        self.speed_sequence = SpeedTellyPlacementSequence(stable_samples=2)
        self.pilot = None
        self.speed_guided_running = False
        self.speed_guided_busy = False
        self.speed_guided_generation = 0
        self.speed_guided_status = tk.StringVar(value='Guided Speed Telly: stopped')
        self.expected_block_id = tk.StringVar(value='')
        self.distance_calibrator = EdgeDistanceCalibrator.from_dict(self.values.get('edge_distance_calibration'))
        self.edge_distance_tracker = EdgeDistanceTracker(required_samples=3)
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

        connection = tk.Frame(box, bg="#171522", padx=10, pady=7)
        connection.pack(fill="x", pady=(0, 8))
        tk.Label(connection, textvariable=self.connection_status, bg="#171522", fg="#9ee7b4", font=("Segoe UI", 9, "bold")).pack(side="left", fill="x", expand=True)
        ttk.Button(connection, text="TEST GAME DATA", command=self.test_game_telemetry).pack(side="right", padx=(6, 0))
        ttk.Button(connection, text="CONNECT TO MINECRAFT", command=self.connect_to_minecraft).pack(side="right")

        status = tk.Frame(box, bg="#171522", padx=12, pady=9)
        status.pack(fill="x", pady=(0, 10))
        self.status = tk.StringVar(value="Status: STOPPED")
        self.progress = tk.StringVar(value="Clicks sent: 0 / 20")
        tk.Label(status, textvariable=self.status, bg="#171522", fg="#9ee7b4", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        tk.Label(status, textvariable=self.progress, bg="#171522", fg="#d2cce8").pack(anchor="w", pady=(3, 0))

        mode_bar = ttk.LabelFrame(box, text="BRIDGE MODE", padding=(10, 6))
        mode_bar.pack(fill="x", pady=(0, 8))
        ttk.Radiobutton(mode_bar, text="NORMAL TELLY", value="normal",
                        variable=self.telly_mode, command=self.change_telly_mode).pack(side="left", padx=(4, 18))
        ttk.Radiobutton(mode_bar, text="SPEED TELLY", value="speed",
                        variable=self.telly_mode, command=self.change_telly_mode).pack(side="left")
        self.mode_hint = tk.StringVar(value="Normal Telly selected — use the Auto Clicker tab.")
        ttk.Label(mode_bar, textvariable=self.mode_hint, style="Sub.TLabel").pack(side="right")

        tabs = ttk.Notebook(box)
        tabs.pack(fill="both", expand=True)
        self.mode_tabs = tabs
        def _make_scrollable_tab(tab_name):
            page = ttk.Frame(tabs)
            canvas = tk.Canvas(page, bg="#090a10", highlightthickness=0)
            scrollbar = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            content = ttk.Frame(canvas, padding=12)
            window_id = canvas.create_window((0, 0), window=content, anchor="nw")
            content.bind("<Configure>", lambda _e, c=canvas: c.configure(
                scrollregion=c.bbox("all")))
            canvas.bind("<Configure>", lambda e, c=canvas, w=window_id: c.itemconfigure(
                w, width=e.width))
            def _wheel(event, c=canvas):
                if event.delta:
                    c.yview_scroll(int(-1 * (event.delta / 120)), "units")
            canvas.bind("<MouseWheel>", _wheel)
            canvas.bind("<Button-4>", lambda _e, c=canvas: c.yview_scroll(-1, "units"))
            canvas.bind("<Button-5>", lambda _e, c=canvas: c.yview_scroll(1, "units"))
            return page, content

        auto_page, auto = _make_scrollable_tab("AUTO CLICKER")
        utility_page, utility = _make_scrollable_tab("UTILITY")
        misc_page, misc = _make_scrollable_tab("MISC")
        tabs.add(auto_page, text="AUTO CLICKER")
        tabs.add(utility_page, text="UTILITY")
        tabs.add(misc_page, text="MISC")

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
        self.blocks_per_turn = tk.IntVar(value=self.values.get("blocks_per_turn", 8))
        self.bridge_distance = tk.IntVar(value=self.values.get("bridge_distance", 12))
        self.segment_length = tk.IntVar(value=self.values.get("segment_length", 6))
        self.plan_status = tk.StringVar(value="Plan: set bridge length and blocks per turn.")
        self.speed_pattern = tk.StringVar(value="flat4")
        self.speed_direction = tk.StringVar(value="north")
        self.speed_plan_status = tk.StringVar(value="Speed Telly: aim at the starting ledge block with F3 enabled, then preview a pattern.")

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
        self.camera_smooth_steps = tk.IntVar(value=self.values.get("camera_smooth_steps", 16))
        self.camera_move_duration_ms = tk.IntVar(value=self.values.get("camera_move_duration_ms", 240))
        self.camera_profile = tk.StringVar(value=self.values.get("camera_profile", "balanced"))
        ttk.Label(auto, text="Camera comfort preset").pack(anchor="w", pady=(7, 0))
        ttk.Combobox(auto, textvariable=self.camera_profile, state="readonly",
                     values=("responsive", "balanced", "gentle")).pack(anchor="w", fill="x")
        ttk.Button(auto, text="Apply camera preset", command=self.apply_camera_profile).pack(anchor="w", pady=(3, 4))
        ttk.Label(auto, text="Smooth camera interpolation steps (4-40)").pack(anchor="w", pady=(7, 0))
        ttk.Spinbox(auto, textvariable=self.camera_smooth_steps,
                    from_=4, to=40, increment=1, width=10).pack(anchor="w")
        ttk.Label(auto, text="Camera movement duration (ms, 80-1200)").pack(anchor="w", pady=(5, 0))
        ttk.Spinbox(auto, textvariable=self.camera_move_duration_ms,
                    from_=80, to=1200, increment=20, width=10).pack(anchor="w")
        ttk.Label(auto, text="Smoothness changes comfort and calibration only; it does not disguise automation.",
                  style="Sub.TLabel", wraplength=500).pack(anchor="w", pady=(3, 0))

        actions = ttk.Frame(auto)
        actions.pack(fill="x", pady=(15, 4))
        ttk.Button(actions, text="START", command=self.start).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(actions, text="PAUSE", command=self.pause).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(actions, text="STOP", command=self.stop).pack(side="left", fill="x", expand=True, padx=(4, 0))

        ttk.Button(auto, text="START CALIBRATED AUTOPILOT (EXPERIMENTAL)",
                   command=self.start_autopilot).pack(fill="x", pady=(8, 3))
        ttk.Label(auto, text="Runs timed jump / camera turn / placement / return cycles. F3 OCR monitors rapid descent and can attempt one bounded clutch. Keep a solid block selected; this is not guaranteed fall protection.",
                  style="Sub.TLabel", wraplength=500).pack(anchor="w")

        ttk.Label(utility, text="TELLY BRIDGE PLAN", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(utility, text="Bridge length (horizontal blocks)").pack(anchor="w", pady=(10, 0))
        ttk.Spinbox(utility, textvariable=self.bridge_distance, from_=1, to=256, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Horizontal progress per Telly cycle (blocks)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.segment_length, from_=2, to=10, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Blocks placed per Telly cycle (starting estimate: 8)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.blocks_per_turn, from_=1, to=8, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Label(utility, text="Fall / air window (blocks; planning only)").pack(anchor="w", pady=(8, 0))
        ttk.Spinbox(utility, textvariable=self.fall_blocks, from_=.5, to=5.0, increment=.25, width=9, command=self.update_plan).pack(anchor="w")
        ttk.Button(utility, text="Calculate block plan", command=self.update_plan).pack(fill="x", pady=(10, 6))
        ttk.Label(utility, textvariable=self.plan_status, style="Sub.TLabel", wraplength=490).pack(anchor="w")
        ttk.Separator(utility).pack(fill="x", pady=10)
        ttk.Label(utility, text="SPEED TELLY 1.7.13 PATTERN", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(utility, text="Placement pattern").pack(anchor="w", pady=(5, 0))
        ttk.Combobox(utility, textvariable=self.speed_pattern, state="readonly",
                     values=("flat4", "speed5", "flat_speed5", "recovery4")).pack(fill="x")
        ttk.Label(utility, text="Bridge direction (outward)").pack(anchor="w", pady=(5, 0))
        ttk.Combobox(utility, textvariable=self.speed_direction, state="readonly",
                     values=("north", "south", "east", "west")).pack(fill="x")
        ttk.Button(utility, text="Preview Speed Telly placement sequence",
                   command=self.preview_speed_telly).pack(fill="x", pady=(7, 4))
        guided_buttons = ttk.Frame(utility)
        guided_buttons.pack(fill="x", pady=(3, 4))
        ttk.Button(guided_buttons, text="START GUIDED SEQUENCE",
                   command=self.start_guided_speed_telly).pack(side="left", fill="x", expand=True, padx=(0, 3))
        ttk.Button(guided_buttons, text="PLACE ONE BLOCK / VERIFY",
                   command=self.confirm_guided_placement).pack(side="left", fill="x", expand=True, padx=(3, 0))
        ttk.Button(utility, text="STOP GUIDED SEQUENCE",
                   command=self.stop_guided_speed_telly).pack(fill="x", pady=(2, 4))
        ttk.Label(utility, textvariable=self.speed_guided_status, style="Sub.TLabel",
                  wraplength=490).pack(anchor="w")
        ttk.Label(utility, textvariable=self.speed_plan_status, style="Sub.TLabel",
                  wraplength=490).pack(anchor="w")
        ttk.Label(utility, text="Estimate only: not live fall detection or verified placement.", style="Sub.TLabel", wraplength=490).pack(anchor="w", pady=(8, 0))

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
        ttk.Separator(misc).pack(fill="x", pady=(12, 8))
        ttk.Label(misc, text="KEYBINDS — CUSTOM SHORTCUTS", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(misc, text="Choose a button, then press the new key. Shortcuts are saved with settings.",
                  style="Sub.TLabel", wraplength=490).pack(anchor="w", pady=(2, 6))
        bind_rows = ttk.Frame(misc)
        bind_rows.pack(fill="x")
        for action, caption in (("start", "Start / Resume"), ("pause", "Pause"), ("stop", "Emergency Stop")):
            row = ttk.Frame(bind_rows)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=caption, width=20).pack(side="left")
            label = ttk.Label(row, text=self._key_name(self.keybinds[action]), width=10)
            label.pack(side="left", padx=4)
            self._keybind_labels[action] = label
            ttk.Button(row, text="Change", command=lambda name=action: self.capture_keybind(name)).pack(side="right")
        ttk.Button(misc, text="Save settings", command=self.save).pack(anchor="e", pady=(12, 0))

        note = ("Timed Telly practice: jump → turn back → place burst → turn forward. "
                "Requires mouse calibration; it cannot detect the void or verify blocks. Use a private creative world.")
        tk.Label(box, text=note, bg="#090a10", fg="#e6bd78", justify="left", wraplength=550, font=("Segoe UI", 9)).pack(fill="x", pady=(10, 0))
        ttk.Label(box, text="Keyboard shortcuts are configurable in MISC → KEYBINDS.", style="Sub.TLabel").pack(anchor="w", pady=(7, 0))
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
        self.speed_guided_generation += 1
        generation = self.speed_guided_generation
        self.speed_guided_status.set("Reading starting ledge from F3…")
        def worker():
            try:
                if not connect_minecraft_window(hwnd):
                    raise RuntimeError("Could not focus Minecraft to read the starting ledge.")
                import time
                time.sleep(.18)
                if user32.GetForegroundWindow() != hwnd:
                    raise RuntimeError("Minecraft lost focus before reading the starting ledge.")
                if generation != self.speed_guided_generation:
                    return
                frame = capture_game_frame(hwnd)
                world, _ = read_targeted_block(frame)
                if generation != self.speed_guided_generation:
                    return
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
        generation = self.speed_guided_generation
        def worker():
            try:
                if generation != self.speed_guided_generation or not self.speed_guided_running:
                    return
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
            generation = self.speed_guided_generation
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
                    if generation != self.speed_guided_generation or not self.speed_guided_running:
                        raise RuntimeError("Guided sequence was stopped or restarted; no click sent.")
                    check = self.speed_sequence.observe_support(
                        world["target"], manual_face_confirmed=manual_face_confirmed)
                    if not check.get("ready_to_place"):
                        raise RuntimeError("Support face no longer matches. Re-aim and wait for stable confirmation; no click sent.")
                    if generation != self.speed_guided_generation or not self.speed_guided_running:
                        raise RuntimeError("Guided sequence was stopped or restarted; no click sent.")
                    if user32.GetForegroundWindow() != hwnd:
                        raise RuntimeError("Minecraft lost focus at the final input check; no click sent.")
                    right_click()
                    self.speed_sequence.use_sent()
                    msg = (f"ONE right-click sent for {self.speed_sequence.current.destination}. "
                           "Now aim at the newly placed block and press PLACE ONE BLOCK / VERIFY again.")
                except Exception as exc:
                    msg = f"Placement stopped safely: {exc}"
                def finish_place():
                    if generation != self.speed_guided_generation:
                        return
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
        generation = self.speed_guided_generation
        self.speed_guided_status.set("Checking the new block's F3 coordinate and block ID…")
        def worker():
            try:
                import time
                result = None
                for sample in range(2):
                    if generation != self.speed_guided_generation or not self.speed_guided_running:
                        return
                    hwnd = self.connected_hwnd
                    if not hwnd or not user32.IsWindow(hwnd) or not connect_minecraft_window(hwnd):
                        raise RuntimeError("Minecraft window unavailable or could not be focused.")
                    time.sleep(.15)
                    if user32.GetForegroundWindow() != hwnd:
                        raise RuntimeError("Minecraft lost focus; verification paused.")
                    frame = capture_game_frame(hwnd)
                    world, _ = read_targeted_block(frame)
                    if generation != self.speed_guided_generation or not self.speed_guided_running:
                        return
                    result = self.speed_sequence.observe_placed_block(world["target"])
                    # A one-sample configuration may confirm on the first read.
                    # Do not feed a second observation after the state machine
                    # has already advanced to the next support or completed.
                    if result.get("confirmed"):
                        break
                    if sample == 0:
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
                if generation != self.speed_guided_generation:
                    return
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
        self.speed_guided_generation += 1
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

    def change_telly_mode(self):
        """Switch the visible workflow without deleting either mode's settings."""
        if self.telly_mode.get() == "speed":
            self.mode_tabs.select(1)
            self.mode_hint.set("Speed Telly selected — use the Utility tab's guided sequence.")
        else:
            self.mode_tabs.select(0)
            self.mode_hint.set("Normal Telly selected — use the Auto Clicker tab.")
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else {}
            data["telly_mode"] = self.telly_mode.get()
            CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.values.update(data)
        except (OSError, ValueError, TypeError):
            pass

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

    def apply_camera_profile(self):
        try:
            steps, duration = comfort_profile(self.camera_profile.get())
            self.camera_smooth_steps.set(steps)
            self.camera_move_duration_ms.set(duration)
            self.status.set(f"Status: CAMERA PRESET {self.camera_profile.get().upper()} APPLIED")
        except ValueError as exc:
            messagebox.showwarning("Camera preset", str(exc))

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
                    "camera_smooth_steps": int(self.camera_smooth_steps.get()),
                    "camera_move_duration_ms": int(self.camera_move_duration_ms.get()),
                    "camera_profile": self.camera_profile.get(),
                    "telly_blocks": int(self.blocks_per_turn.get()),
                    "edge_distance_calibration": self.distance_calibrator.to_dict(),
                    "keybinds": dict(self.keybinds)}
            CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.values = data
            self.on_status("settings saved", self.engine.placements, cfg.block_count)
        except Exception as exc:
            messagebox.showerror("Settings", str(exc))

    def test_game_telemetry(self):
        """Read one authoritative snapshot from the optional Fabric companion."""
        try:
            snapshot = LocalGameBridge().read_snapshot()
            target = snapshot.target
            target_text = "no block under crosshair" if target is None else (
                f'{target.get("block_id", "block")} at '
                f'{target["x"]}, {target["y"]}, {target["z"]} '
                f'({target["face"]})'
            )
            self.connection_status.set(
                f'Game data OK: MC {snapshot.game_version} — target: {target_text}'
            )
            messagebox.showinfo(
                "Minecraft game data",
                "Telemetry received successfully.\\n"
                f'Player: {snapshot.player["x"]:.2f}, '
                f'{snapshot.player["y"]:.2f}, {snapshot.player["z"]:.2f}\\n'
                f'Grounded: {snapshot.grounded}\\n'
                f'Target: {target_text}\\n\\n'
                "This tests data access only; it does not start automation."
            )
        except (GameBridgeError, KeyError, TypeError, ValueError) as exc:
            self.connection_status.set("Game data: companion not connected")
            messagebox.showwarning(
                "Game telemetry unavailable",
                "Install and start the matching Fabric companion in Minecraft "
                "1.21.11, enter a world, then try again.\\n\\n" + str(exc)
            )

    def connect_to_minecraft(self):
        """Register Minecraft, then wait for the user to activate that exact window."""
        try:
            windows = list_minecraft_windows()
            if not windows:
                self.connected_hwnd = None
                self.connection_status.set("Minecraft: no visible game window found")
                messagebox.showwarning("Minecraft not found", "Open Minecraft and retry.")
                return
            current = minecraft_window_info()
            selected = current["hwnd"] if current else windows[0]["hwnd"]
            if not connect_minecraft_window(selected, focus=False):
                self.connected_hwnd = None
                self.connection_status.set("Minecraft: could not register window")
                return
            self.connected_hwnd = selected
            title = next((item["title"] for item in windows if item["hwnd"] == selected), "Minecraft")
            self._focus_wait_deadline = time.monotonic() + 45.0
            self.connection_status.set("Window saved — click Minecraft now: " + title[:40])
            self.root.after(100, self._poll_minecraft_focus)
        except Exception as exc:
            self.connection_status.set("Minecraft: connection error")
            messagebox.showerror("Minecraft connection", str(exc))

    def _poll_minecraft_focus(self):
        """Complete the handshake only when the selected Minecraft HWND is foreground."""
        hwnd = self.connected_hwnd
        if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
            self.connected_hwnd = None
            self.connection_status.set("Minecraft window closed — reconnect")
            return
        if user32.GetForegroundWindow() == hwnd:
            info = minecraft_window_info() or {"title": "Minecraft"}
            self.connection_status.set("Connected: " + info["title"][:55])
            return
        if time.monotonic() >= getattr(self, "_focus_wait_deadline", 0):
            self.connection_status.set("Not connected — press CONNECT and click Minecraft")
            self.connected_hwnd = None
            return
        self.root.after(100, self._poll_minecraft_focus)

    def start(self):
        if not self.forward_confirm.get() or not self.safe_world_confirm.get():
            messagebox.showwarning(
                "Safety confirmation",
                "Confirm the forward direction and that this is a private/offline world "
                "where automation is explicitly permitted before starting input.")
            return
        try:
            cfg = self.config()
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return
        # Never silently switch to a different Minecraft instance: input must
        # target the exact window the user explicitly connected.
        if not self.connected_hwnd or not user32.IsWindow(self.connected_hwnd) or not user32.IsWindowVisible(self.connected_hwnd):
            self.connected_hwnd = None
            self.connection_status.set("Minecraft: disconnected — reconnect required")
            messagebox.showwarning(
                "Minecraft not connected",
                "Press CONNECT TO MINECRAFT and select a visible game window before starting.")
            return
        if user32.GetForegroundWindow() != self.connected_hwnd:
            messagebox.showwarning(
                "Minecraft focus required",
                "Click the connected Minecraft game window first. The app will not force-switch windows.")
            return
        self.engine.start(cfg)


    def start_autopilot(self):
        if not self.forward_confirm.get() or not self.safe_world_confirm.get():
            messagebox.showwarning("Safety confirmation",
                "Confirm forward direction and a private/offline test world before enabling the autopilot.")
            return
        hwnd = self.connected_hwnd
        if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
            messagebox.showwarning("Minecraft", "Connect to a visible Minecraft window first.")
            return
        if not connect_minecraft_window(hwnd):
            messagebox.showwarning("Minecraft", "Could not focus the connected Minecraft window.")
            return
        try:
            # Fail closed if F3 coordinates cannot be read; the fall monitor
            # must be operational before any autonomous movement begins.
            time.sleep(0.15)
            f3_frame = capture_game_frame(hwnd)
            read_f3_coordinates(f3_frame)
        except Exception as exc:
            messagebox.showerror("F3 fall monitor unavailable",
                f"Enable the Minecraft F3 overlay and install/configure Tesseract OCR first. No movement was started.\\n\\n{exc}")
            return
        try:
            cycles = max(1, min(20, estimate_telly_plan(
                int(self.bridge_distance.get()), int(self.segment_length.get()),
                int(self.blocks_per_turn.get()))["cycles"]))
            cfg = PilotConfig(
                hwnd=hwnd,
                cycles=cycles,
                jump_ms=max(100, min(600, int(self.jump_ms.get()))),
                turn_180_counts=max(100, min(3000, int(self.turn_pixels.get()))),
                pitch_down_counts=max(0, min(500, int(self.pitch_pixels.get()))),
                blocks_per_burst=max(1, min(12, int(self.blocks_per_turn.get()))),
                place_interval_ms=max(30, min(250, round(1000 / max(1.0, float(self.cps.get()))))),
                sprint=bool(self.sprint.get()),
                camera_smooth_steps=int(self.camera_smooth_steps.get()),
                camera_move_duration_ms=int(self.camera_move_duration_ms.get()))
        except (ValueError, tk.TclError, KeyError) as exc:
            messagebox.showerror("Autopilot settings", str(exc))
            return
        if self.pilot and self.pilot.running:
            messagebox.showinfo("Autopilot", "Autopilot is already running.")
            return
        self.pilot = ExternalTellyPilot(cfg, lambda msg: self.root.after(
            0, lambda text=msg: self.status.set("Status: " + text.upper())))
        if self.pilot.start():
            self.status.set("Status: AUTOPILOT STARTING")
            self.progress.set(f"Timed cycles: {cycles} · not yet verified in-game")

    def analyze_view(self):
        self.vision_status.set("Vision: capturing and analyzing screen…")
        def worker():
            try:
                result = analyze_game_view(self.connected_hwnd)
                message = "Vision: " + result["message"]
            except VisionUnavailable as exc:
                message = "Vision: " + str(exc)
            except Exception as exc:
                message = f"Vision error: {exc}"
            try:
                self.root.after(0, lambda: self.vision_status.set(message))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True,
                         name="MinecraftScreenObserver").start()

    def capture_distance_point(self, label):
        try:
            known = float(self.distance_point_a.get() if label == "a" else self.distance_point_b.get())
            if not 0.25 <= known <= 40:
                raise ValueError("Known distance must be between 0.25 and 40 blocks.")
            frame = capture_game_frame(self.connected_hwnd)
            from core.vision import analyze_frame
            result = analyze_frame(frame)
            if not result.get("detected") or not result.get("center"):
                raise RuntimeError("No suitable edge candidate found. Aim at one clear platform edge.")
            y = int(result["center"][1])
            self.distance_calibrator.set_point(label, y, known, frame.shape[1], frame.shape[0])
            if self.distance_calibrator.ready:
                self.distance_calibrator.fit()
            self.distance_status.set(self.distance_calibrator.status())
            self.edge_distance_tracker.reset()
            messagebox.showinfo("Distance calibration", f"Captured point {label.upper()} at screen Y={y}.\n{self.distance_calibrator.status()}")
        except Exception as exc:
            messagebox.showwarning("Distance calibration", str(exc))

    def start_edge_monitor(self):
        if self.edge_monitor_running:
            return
        if not minecraft_is_foreground() and not focus_last_minecraft_window():
            messagebox.showwarning("Minecraft not found", "Open Minecraft and focus its game window first.")
            return
        self.edge_tracker.reset()
        self.edge_distance_tracker.reset()
        self.world_state_tracker.reset()
        self.edge_monitor_running = True
        self._edge_monitor_tick()

    def stop_edge_monitor(self):
        self.edge_monitor_running = False
        self.edge_tracker.reset()
        self.edge_distance_tracker.reset()
        self.world_state_tracker.reset()
        self.vision_status.set("Vision: live tracking stopped.")


    def arm_placement_verifier(self):
        if not self.track_f3_position.get():
            messagebox.showwarning("Placement verifier", "Enable F3 tracking first, then keep the crosshair on the support block face.")
            return
        expected_id = self.expected_block_id.get().strip() or None
        self.vision_status.set("Placement verifier: reading support block…")
        def worker():
            try:
                frame = capture_game_frame(self.connected_hwnd)
                world, _ = read_targeted_block(frame)
                plan = self.placement_verifier.arm(world["target"], expected_id)
                message = (f"Placement verifier ARMED: expected adjacent block at "
                           f"{plan['expected_xyz']}. Place one block, then keep the crosshair on it "
                           f"until two matching F3 readings confirm it.")
            except Exception as exc:
                message = f"Placement verifier unavailable: {exc}"
            try:
                self.root.after(0, lambda: self.vision_status.set(message))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True, name="PlacementVerifierArm").start()

    def _edge_monitor_tick(self):
        if not self.edge_monitor_running:
            return
        use_f3 = bool(self.track_f3_position.get())
        def worker():
            try:
                frame = capture_game_frame(self.connected_hwnd)
                result = self.edge_tracker.update(frame)
                player_text = ""
                if use_f3:
                    world, _debug_text = read_targeted_block(frame)
                    fall = self.world_state_tracker.update(world['player'])
                    if fall["falling"] and self.engine.running:
                        self.engine.stop()
                    target = world['target']
                    dist = world['distance']
                    placement_text = ""
                    if self.placement_verifier.expected is not None:
                        placement = self.placement_verifier.observe(target)
                        placement_text = f" | placement check: {placement['status']} ({placement.get('matching_samples', 0)}/{placement.get('required_samples', 2)})"
                    player_text = (f" | Player XYZ {world['player']} | "
                                   f"Target {target['x']},{target['y']},{target['z']} "
                                   f"{target.get('block_id') or ''} | "
                                   f"distance {dist['distance_3d_blocks']:.2f} blocks "
                                   f"(horizontal {dist['horizontal_blocks']:.2f}) | "
                                   f"Y speed {fall['vertical_velocity_blocks_per_second']} blocks/s | "
                                   f"falling={fall['falling']}" + placement_text)
                else:
                    self.world_state_tracker.reset()
                offset = result.get("edge_offset_from_screen_center")
                if result.get("center"):
                    message = (f"EDGE: {result['state']} | {result['score']:.0%} | "
                               f"offset {offset} | stable {result['stable']} | "
                               f"flowY {result['median_vertical_flow']:.1f}")
                else:
                    message = f"EDGE: {result['state']} | no candidate | flowY {result['median_vertical_flow']:.1f}"
                if result["possible_fall_or_camera_motion"]:
                    message += " | WARNING: possible fall OR camera movement"
                if result.get("center") and self.distance_calibrator.ready:
                    try:
                        estimate = self.distance_calibrator.estimate(
                            result["center"][1], frame.shape[1], frame.shape[0])
                        filtered = self.edge_distance_tracker.update(
                            estimate, stable=bool(result.get("stable")),
                            timestamp=time.perf_counter())
                        if filtered["ready"]:
                            message += (f" | edge distance ≈ {filtered['distance_blocks']:.1f} blocks "
                                        f"(calibrated median, {filtered['samples']} stable frames)")
                            plan_check = estimate_edge_aware_telly_plan(
                                int(self.bridge_distance.get()),
                                int(self.segment_length.get()),
                                int(self.blocks_per_turn.get()),
                                filtered["distance_blocks"],
                                edge_samples=filtered["samples"],
                                fall_window_blocks=float(self.fall_blocks.get()))
                            message += (f" | Telly plan: {plan_check['recommendation']} — "
                                        f"{plan_check['note']}")
                        else:
                            message += (f" | edge distance: validating "
                                        f"{filtered['samples']}/3 stable frames")
                    except (ValueError, RuntimeError) as exc:
                        self.edge_distance_tracker.reset()
                        message += f" | edge distance unavailable: {exc}"
                elif result.get("center"):
                    self.edge_distance_tracker.reset()
                    message += " | edge distance: calibrate A+B"
                else:
                    self.edge_distance_tracker.reset()
                message += player_text
                if use_f3 and "falling=True" in player_text:
                    message += " | F3 FALL WARNING"
            except Exception as exc:
                if self.placement_verifier.expected is not None:
                    try:
                        self.placement_verifier.observe({})
                    except Exception:
                        pass
                self.world_state_tracker.reset()
                message = f"Vision: {exc}"
            try:
                self.root.after(0, lambda: self._edge_monitor_result(message))
            except tk.TclError:
                pass
        threading.Thread(target=worker, daemon=True, name="EdgeMotionMonitor").start()

    def _edge_monitor_result(self, message):
        self.vision_status.set(message)
        if self.edge_monitor_running:
            self.root.after(120, self._edge_monitor_tick)

    def guided_calibrate(self):
        try:
            self.guided_session = GuidedBridgeSession(int(self.target_blocks.get()))
            snapshot = self.guided_session.calibrate(
                forward_key_confirmed=bool(self.forward_confirm.get()),
                safe_world_confirmed=bool(self.safe_world_confirm.get()))
            self.guided_status.set(
                f"Guided session: {snapshot.phase.value} · "
                f"{snapshot.confirmed_blocks}/{snapshot.target_blocks} · {snapshot.message}")
        except Exception as exc:
            messagebox.showwarning("Guided session", str(exc))

    def guided_edge(self):
        try:
            if self.guided_session is None:
                raise RuntimeError("Calibrate the guided session first")
            snapshot = self.guided_session.begin_edge_check()
            self.guided_status.set(
                f"Guided session: {snapshot.phase.value} · {snapshot.message}")
            messagebox.showinfo(
                "Visual safety check",
                "Stop in Minecraft and inspect the platform edge yourself. "
                "The current vision detector is experimental and cannot confirm a real block edge.")
        except Exception as exc:
            messagebox.showwarning("Guided session", str(exc))

    def guided_block(self):
        try:
            if self.guided_session is None:
                raise RuntimeError("Calibrate the guided session first")
            if self.guided_session.phase.value == "edge_check":
                snapshot = self.guided_session.confirm_edge(visually_confirmed=True)
                self.guided_status.set(
                    f"Guided session: {snapshot.phase.value} · {snapshot.message}")
                messagebox.showinfo(
                    "Edge confirmation",
                    "Edge confirmation recorded. Place one block manually, then press "
                    "Confirm block again to record that placement.")
                return
            snapshot = self.guided_session.confirm_block_placed(visually_confirmed=True)
            self.guided_status.set(
                f"Guided session: {snapshot.phase.value} · "
                f"{snapshot.confirmed_blocks}/{snapshot.target_blocks} confirmed · "
                f"{snapshot.remaining_blocks} remaining · {snapshot.message}")
        except Exception as exc:
            messagebox.showwarning("Guided session", str(exc))

    def guided_abort(self):
        if self.guided_session is not None:
            snapshot = self.guided_session.abort()
            self.guided_status.set(f"Guided session: {snapshot.phase.value} · {snapshot.message}")
        self.engine.stop()

    def pause(self):
        self.engine.pause()

    def stop(self):
        self.engine.stop()
        if self.pilot and self.pilot.running:
            self.pilot.stop()
        if self.guided_session is not None:
            snapshot = self.guided_session.abort()
            self.guided_status.set(
                f"Guided session: {snapshot.phase.value} · emergency stop recorded")

    def on_status(self, message, count, total):
        try:
            self.root.after(0, lambda: self._update(message, count, total))
        except tk.TclError:
            pass

    def _update(self, message, count, total):
        self.status.set("Status: " + message.upper())
        self.progress.set(f"Placement clicks sent (not verified): {count} / {total}")

    @staticmethod
    def _key_name(vk):
        if 0x70 <= vk <= 0x87:
            return f"F{vk - 0x6F}"
        if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            return chr(vk)
        names = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter",
                 0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt",
                 0x1B: "Esc", 0x20: "Space", 0x21: "PageUp",
                 0x22: "PageDown", 0x23: "End", 0x24: "Home",
                 0x25: "Left", 0x26: "Up", 0x27: "Right",
                 0x28: "Down", 0x2D: "Insert", 0x2E: "Delete"}
        return names.get(vk, f"VK {vk:02X}")

    def capture_keybind(self, action):
        if self._keybind_capture is not None:
            self._keybind_capture.destroy()
        dialog = tk.Toplevel(self.root)
        dialog.title("Set shortcut")
        dialog.transient(self.root)
        dialog.grab_set()
        ttk.Label(dialog, text=f"Press a key for {action.upper()}\n(Esc cancels)",
                  padding=20, justify="center").pack()
        self._keybind_capture = dialog

        def on_key(event):
            if event.keysym == "Escape":
                dialog.destroy()
                self._keybind_capture = None
                return "break"
            vk = int(event.keycode)
            if not 0x08 <= vk <= 0xFE:
                return "break"
            if any(vk == value and name != action for name, value in self.keybinds.items()):
                messagebox.showwarning("Shortcut already used", "Choose a different key; each action needs a unique shortcut.", parent=dialog)
                return "break"
            self.keybinds[action] = vk
            self._keybind_labels[action].configure(text=self._key_name(vk))
            dialog.destroy()
            self._keybind_capture = None
            self.save()
            return "break"

        dialog.bind("<KeyPress>", on_key)
        dialog.focus_force()

    def _poll_hotkeys(self):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            callbacks = {"start": self.start, "pause": self.pause, "stop": self.stop}
            for action, callback in callbacks.items():
                vk = self.keybinds[action]
                down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                previous = getattr(self, f"_hotkey_{action}", False)
                if down and not previous:
                    callback()
                setattr(self, f"_hotkey_{action}", down)
        except Exception:
            pass
        self.root.after(50, self._poll_hotkeys)

    def close(self):
        self.engine.stop()
        if self.pilot and self.pilot.running:
            self.pilot.stop()
        self.root.after(150, self.root.destroy)


def main():
    if os.name != "nt":
        raise SystemExit("Windows only")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
