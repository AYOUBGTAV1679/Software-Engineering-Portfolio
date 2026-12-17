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
from core.planner import estimate_telly_plan
from core.distance import EdgeDistanceCalibrator
from core.world_state import WorldStateTracker
from core.targeting import TargetPlacementVerifier
from core.keybindings import Keybindings, DEFAULT_BINDINGS, KEY_NAMES, binding_conflicts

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
        self.edge_tracker = EdgeMotionTracker()
        self.world_state_tracker = WorldStateTracker(fall_speed_threshold=3.0, required_samples=2)
        self.placement_verifier = TargetPlacementVerifier(required_samples=2)
        self.distance_calibrator = EdgeDistanceCalibrator.from_dict(self.values.get('edge_distance_calibration'))
        self.keybindings = Keybindings(self.values.get('keybindings'))
        self.speed_mod.bindings = self.keybindings
        self.distance_point_a = tk.DoubleVar(value=2.0)
        self.distance_point_b = tk.DoubleVar(value=6.0)
        self.distance_status = tk.StringVar(value=self.distance_calibrator.status())
        self.edge_monitor_running = False
        self.track_f3_position = tk.BooleanVar(value=False)
        self.manual_face_confirm = tk.BooleanVar(value=False)
        self.connection_status = tk.StringVar(value="Minecraft: not connected")
        self.mode = tk.StringVar(value="Telly Bridge")
        self.speed_mod_status = tk.StringVar(value="Speed Telly Mod: stopped · requires compatible upstream mod.")
        self.expected_block_id = tk.StringVar(value=self.values.get("expected_block_id", ""))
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
        self.mode_combo = ttk.Combobox(mode_box, textvariable=self.mode, state="readonly", values=("Telly Bridge", "Speed Telly"))
        self.mode_combo.pack(fill="x")
        self.mode_combo.bind("<<ComboboxSelected>>", self.on_mode_changed)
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
        ttk.Label(auto, text="Auto clicker [bind: configurable]").pack(anchor="w", pady=(2, 5))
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
        ttk.Button(actions, text="START", command=self.start).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(actions, text="PAUSE", command=self.pause).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(actions, text="STOP", command=self.stop).pack(side="left", fill="x", expand=True, padx=(4, 0))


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
        ttk.Button(misc, text="Configure key bindings", command=self.configure_keybindings).pack(fill="x", pady=(12, 4))
        ttk.Button(misc, text="Save settings", command=self.save).pack(anchor="e", pady=(4, 0))

        note = ("Timed Telly practice: jump → turn back → place burst → turn forward. "
                "Requires mouse calibration; it cannot detect the void or verify blocks. Use a private creative world.")
        tk.Label(box, text=note, bg="#090a10", fg="#e6bd78", justify="left", wraplength=550, font=("Segoe UI", 9)).pack(fill="x", pady=(10, 0))
        ttk.Label(box, text="Start / Pause / Emergency Stop and mod controls are rebindable in MISC → Configure key bindings.", style="Sub.TLabel", wraplength=540).pack(anchor="w", pady=(7, 0))
        self.update_plan()

    def _cps_changed(self, _value=None):
        try:
            self.interval.set(1.0 / max(1.0, float(self.cps.get())))
        except (ValueError, tk.TclError, ZeroDivisionError):
            pass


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
                    "edge_distance_calibration": self.distance_calibrator.to_dict(),
                    "expected_block_id": self.expected_block_id.get().strip(),
                    "keybindings": self.keybindings.to_dict()}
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
        if self.mode.get() == "Speed Telly":
            if not self.speed_mod.start_main():
                messagebox.showwarning("Speed Telly", "Could not send the configured main key. Check Minecraft focus and the mod key binding.")
                return
            self.speed_mod_status.set("Speed Telly Mod: running · holding " + self.keybindings.name("speed_main") + ".")
            self.status.set("Status: SPEED TELLY MOD RUNNING")
            self.progress.set("Original in-game mod handles movement, camera, placement and recovery.")
            return
        try:
            cfg = self.config()
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Invalid setting", str(exc))
            return
        self.engine.start(cfg)

    def on_mode_changed(self, _event=None):
        self.engine.stop()
        self.speed_mod.stop()
        self.speed_mod_status.set("Mode changed; previous controller stopped and held keys released.")
        self.status.set("Status: STOPPED")
        self.progress.set("Choose a mode and press START.")

    def toggle_speed_flats(self):
        if self.mode.get() != "Speed Telly":
            messagebox.showinfo("Speed Telly", "Select Speed Telly mode first.")
            return
        if not self.connected_hwnd or not connect_minecraft_window(self.connected_hwnd):
            messagebox.showwarning("Minecraft", "Connect to and focus Minecraft first.")
            return
        if not self.speed_mod.main_held:
            messagebox.showinfo("Speed Telly", "Start Speed Telly first; N is held during an active bridge.")
            return
        active = self.speed_mod.toggle_flats()
        self.speed_mod_status.set("Chained flats " + self.keybindings.name("speed_flats_key") + (" held." if active else " released."))

    def queue_speed(self):
        if self.mode.get() != "Speed Telly":
            messagebox.showinfo("Speed Telly", "Select Speed Telly mode first.")
            return
        if not self.connected_hwnd or not connect_minecraft_window(self.connected_hwnd):
            messagebox.showwarning("Minecraft", "Connect to and focus Minecraft first.")
            return
        self.speed_mod.queue_speed()
        self.speed_mod_status.set(self.keybindings.name("speed_queue_key") + " sent once; use after a qualifying landing.")

    def pause(self):
        if self.mode.get() == "Speed Telly":
            self.speed_mod.pause()
            self.speed_mod_status.set("Speed Telly Mod paused; B and N released.")
        else:
            self.engine.pause()

    def stop(self):
        self.engine.stop()
        self.speed_mod.stop()
        self.speed_mod_status.set("Speed Telly Mod stopped; keys released.")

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
            callbacks = {"start": self.start, "pause": self.pause, "stop": self.stop,
                         "toggle_flats": self.toggle_speed_flats, "queue_speed": self.queue_speed}
            for action, callback in callbacks.items():
                vk = self.keybindings.vk(action)
                down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                previous = getattr(self, f"_k{vk}", False)
                if down and not previous:
                    callback()
                setattr(self, f"_k{vk}", down)
        except Exception:
            pass
        self.root.after(50, self._poll_hotkeys)


    def configure_keybindings(self):
        win = tk.Toplevel(self.root)
        win.title("Key bindings")
        win.configure(bg="#10151d")
        win.transient(self.root)
        win.grab_set()
        ttk.Label(win, text="Choose a unique key for each action. Changes are saved with settings.").pack(anchor="w", padx=12, pady=(12, 8))
        labels = {"start":"Desktop: Start / Resume", "pause":"Desktop: Pause", "stop":"Desktop: Emergency Stop",
                  "toggle_flats":"Desktop: Toggle chained flats", "queue_speed":"Desktop: Queue speed",
                  "speed_main":"Minecraft mod: Main key (B)", "speed_flats_key":"Minecraft mod: Flats key (N)",
                  "speed_queue_key":"Minecraft mod: Queue speed key (V)"}
        variables = {}
        grid = ttk.Frame(win, padding=12)
        grid.pack(fill="both", expand=True)
        for row, (action, label) in enumerate(labels.items()):
            ttk.Label(grid, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            value = tk.StringVar(value=self.keybindings.name(action))
            variables[action] = value
            ttk.Combobox(grid, textvariable=value, state="readonly", values=KEY_NAMES, width=12).grid(row=row, column=1, sticky="ew", pady=5)
        grid.columnconfigure(1, weight=1)
        def apply():
            candidate = {action: value.get() for action, value in variables.items()}
            conflicts = binding_conflicts(candidate)
            if conflicts:
                messagebox.showerror("Key conflict", "Choose a different key for each action: " + ", ".join(conflicts), parent=win)
                return
            self.keybindings = Keybindings(candidate)
            self.speed_mod.bindings = self.keybindings
            self.save()
            win.destroy()
        buttons = ttk.Frame(win, padding=12)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Save bindings", command=apply).pack(side="right")
        ttk.Button(buttons, text="Defaults", command=lambda: [variables[a].set(DEFAULT_BINDINGS[a]) for a in variables]).pack(side="left")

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
