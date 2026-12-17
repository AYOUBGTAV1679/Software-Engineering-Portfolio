"""Auto Telly Bridge — Windows external input controller prototype.

Sends ordinary desktop keyboard/mouse input only. No game-memory access,
process injection, or anti-cheat bypass. Use only where automation is allowed.
"""
from __future__ import annotations
import json
import os
import tkinter as tk
import threading
from tkinter import ttk, messagebox
from pathlib import Path

from core.engine import BridgeEngine, EngineConfig
from core.win_input import minecraft_is_foreground, focus_last_minecraft_window
from core.vision import analyze_game_view, VisionUnavailable
from core.planner import GuidedBridgeSession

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
        root.title("Auto Telly Bridge — External Controller")
        root.geometry("660x800")
        root.minsize(620, 740)
        root.configure(bg="#10151d")
        self.values = DEFAULTS.copy()
        try:
            if CONFIG_FILE.exists():
                self.values.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            pass
        self.engine = BridgeEngine(self.on_status)
        self.guided_session = None
        self._build_ui()
        self._poll_hotkeys()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#10151d")
        style.configure("TLabel", background="#10151d", foreground="#e8edf5",
                        font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#fff")
        style.configure("Sub.TLabel", foreground="#9eacbf")
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("TCheckbutton", background="#10151d", foreground="#e8edf5")
        style.configure("TLabelframe", background="#10151d", foreground="#e8edf5")
        style.configure("TLabelframe.Label", background="#10151d", foreground="#8ec5ff")

        box = ttk.Frame(self.root, padding=20)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text="AUTO TELLY BRIDGE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(box, text="Windows external input controller · Prototype v0.2",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 15))

        status = tk.Frame(box, bg="#192332", padx=12, pady=10)
        status.pack(fill="x", pady=(0, 12))
        self.status = tk.StringVar(value="Status: STOPPED")
        self.progress = tk.StringVar(value="Right-clicks sent: 0 / 20")
        tk.Label(status, textvariable=self.status, bg="#192332",
                 fg="#8ee6b0").pack(anchor="w")
        tk.Label(status, textvariable=self.progress, bg="#192332",
                 fg="#c3cedd").pack(anchor="w", pady=(4, 0))

        group = ttk.LabelFrame(box, text="Movement settings", padding=12)
        group.pack(fill="x")
        self.block = tk.IntVar(value=self.values["block_count"])
        self.sweep = tk.IntVar(value=self.values["sweep_pixels"])
        self.period = tk.DoubleVar(value=self.values["sweep_seconds"])
        self.interval = tk.DoubleVar(value=self.values["place_interval"])
        self.sprint = tk.BooleanVar(value=self.values["sprint"])
        self.camera = tk.BooleanVar(value=self.values["camera_sweep"])

        settings = [
            (0, "Right-click count (not confirmed blocks)", self.block, 1, 256, 1),
            (1, "Camera sweep (mouse pixels)", self.sweep, 0, 160, 1),
            (2, "Sweep cycle (seconds)", self.period, .25, 4, .05),
            (3, "Right-click interval (seconds)", self.interval, .12, .8, .01),
        ]
        for row, label, variable, low, high, step in settings:
            ttk.Label(group, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Spinbox(group, textvariable=variable, from_=low, to=high,
                        increment=step, width=10).grid(row=row, column=1, sticky="e", pady=4)

        ttk.Checkbutton(group, text="Hold sprint (Ctrl + W)", variable=self.sprint).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(8, 2))
        ttk.Checkbutton(group, text="Smooth camera sweep", variable=self.camera).grid(
            row=5, column=0, columnspan=2, sticky="w")

        controls = ttk.Frame(box)
        controls.pack(fill="x", pady=14)
        ttk.Button(controls, text="START (F7)", command=self.start).pack(
            side="left", expand=True, fill="x", padx=(0, 5))
        ttk.Button(controls, text="PAUSE (F8)", command=self.pause).pack(
            side="left", expand=True, fill="x", padx=5)
        ttk.Button(controls, text="STOP (F9)", command=self.stop).pack(
            side="left", expand=True, fill="x", padx=(5, 0))
        ttk.Button(box, text="Analyze Minecraft screen", command=self.analyze_view).pack(fill="x", pady=(0, 6))
        self.vision_status = tk.StringVar(
            value="Vision: not analyzed — analysis is experimental and read-only")
        ttk.Label(box, textvariable=self.vision_status, style="Sub.TLabel",
                  wraplength=560).pack(anchor="w", pady=(2, 6))
        guided = ttk.LabelFrame(box, text="Guided destination tracker (manual confirmation)", padding=10)
        guided.pack(fill="x", pady=(8, 0))
        self.target_blocks = tk.IntVar(value=20)
        self.forward_confirm = tk.BooleanVar(value=False)
        self.safe_world_confirm = tk.BooleanVar(value=False)
        self.guided_status = tk.StringVar(value="Guided session: not started")
        row = ttk.Frame(guided)
        row.pack(fill="x")
        ttk.Label(row, text="Destination length (blocks)").pack(side="left")
        ttk.Spinbox(row, textvariable=self.target_blocks, from_=1, to=256,
                    width=7).pack(side="right")
        ttk.Checkbutton(guided, text="I confirmed the forward direction",
                        variable=self.forward_confirm).pack(anchor="w")
        ttk.Checkbutton(guided, text="I am in a world where automation is permitted",
                        variable=self.safe_world_confirm).pack(anchor="w")
        buttons = ttk.Frame(guided)
        buttons.pack(fill="x", pady=(6, 4))
        ttk.Button(buttons, text="Calibrate", command=self.guided_calibrate).pack(
            side="left", expand=True, fill="x", padx=(0, 3))
        ttk.Button(buttons, text="Check edge", command=self.guided_edge).pack(
            side="left", expand=True, fill="x", padx=3)
        ttk.Button(buttons, text="Confirm edge / block", command=self.guided_block).pack(
            side="left", expand=True, fill="x", padx=3)
        ttk.Button(buttons, text="Abort", command=self.guided_abort).pack(
            side="left", expand=True, fill="x", padx=(3, 0))
        ttk.Label(guided, textvariable=self.guided_status, style="Sub.TLabel",
                  wraplength=550).pack(anchor="w")
        ttk.Button(box, text="Save settings", command=self.save).pack(anchor="e")

        note = ("Prototype only: timed input, not a vision-guided Telly solver. "
                "It cannot detect the destination, recognize platform edges, or verify "
                "block placement. Use only where automation is explicitly permitted.")
        tk.Label(box, text=note, bg="#10151d", fg="#e6bd78", justify="left",
                 wraplength=545, font=("Segoe UI", 9)).pack(fill="x", pady=(14, 0))
        ttk.Label(box, text="F7 start/resume · F8 pause · F9 emergency stop",
                  style="Sub.TLabel").pack(anchor="w", pady=(12, 0))

    def config(self):
        return EngineConfig(
            max(1, min(256, int(self.block.get()))),
            max(0, min(160, int(self.sweep.get()))),
            max(.25, min(4, float(self.period.get()))),
            max(.12, min(.8, float(self.interval.get()))),
            bool(self.sprint.get()), bool(self.camera.get()))

    def save(self):
        try:
            cfg = self.config()
            data = {"block_count": cfg.block_count, "sweep_pixels": cfg.sweep_pixels,
                    "sweep_seconds": cfg.sweep_seconds, "place_interval": cfg.place_interval,
                    "sprint": cfg.sprint, "camera_sweep": cfg.camera_sweep}
            CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
            self.values = data
            self.on_status("settings saved", self.engine.placements, cfg.block_count)
        except Exception as exc:
            messagebox.showerror("Settings", str(exc))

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
        if not minecraft_is_foreground() and not focus_last_minecraft_window():
            messagebox.showwarning(
                "Minecraft not found",
                "Open Minecraft Java and make its game window visible, then press Start.")
            return
        self.engine.start(cfg)

    def analyze_view(self):
        self.vision_status.set("Vision: capturing and analyzing screen…")
        def worker():
            try:
                result = analyze_game_view()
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
        self.progress.set(f"Right-clicks sent: {count} / {total}")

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
        self.root.after(150, self.root.destroy)


def main():
    if os.name != "nt":
        raise SystemExit("Windows only")
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
