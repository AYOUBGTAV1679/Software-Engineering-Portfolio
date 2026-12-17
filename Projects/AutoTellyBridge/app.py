"""Auto Telly Bridge — Windows external input controller prototype.

Sends ordinary desktop keyboard/mouse input only. No game-memory access,
process injection, or anti-cheat bypass. Use only where automation is allowed.
"""
from __future__ import annotations
import json, os, tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
from core.engine import BridgeEngine, EngineConfig
from core.win_input import minecraft_is_foreground, focus_last_minecraft_window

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
        root.geometry("600x550"); root.minsize(560, 510); root.configure(bg="#10151d")
        self.values = DEFAULTS.copy()
        try:
            if CONFIG_FILE.exists(): self.values.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except Exception: pass
        self.engine = BridgeEngine(self.on_status)
        self._build_ui(); self._poll_hotkeys()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_ui(self):
        s = ttk.Style(); s.theme_use("clam")
        s.configure("TFrame", background="#10151d")
        s.configure("TLabel", background="#10151d", foreground="#e8edf5", font=("Segoe UI", 10))
        s.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#fff")
        s.configure("Sub.TLabel", foreground="#9eacbf")
        s.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        s.configure("TCheckbutton", background="#10151d", foreground="#e8edf5")
        s.configure("TLabelframe", background="#10151d", foreground="#e8edf5")
        s.configure("TLabelframe.Label", background="#10151d", foreground="#8ec5ff")
        box = ttk.Frame(self.root, padding=20); box.pack(fill="both", expand=True)
        ttk.Label(box, text="AUTO TELLY BRIDGE", style="Title.TLabel").pack(anchor="w")
        ttk.Label(box, text="Windows external input controller · Prototype v0.1", style="Sub.TLabel").pack(anchor="w", pady=(2,15))
        status = tk.Frame(box, bg="#192332", padx=12, pady=10); status.pack(fill="x", pady=(0,12))
        self.status = tk.StringVar(value="Status: STOPPED"); self.progress = tk.StringVar(value="Clicks: 0 / 20")
        tk.Label(status, textvariable=self.status, bg="#192332", fg="#8ee6b0").pack(anchor="w")
        tk.Label(status, textvariable=self.progress, bg="#192332", fg="#c3cedd").pack(anchor="w", pady=(4,0))
        group = ttk.LabelFrame(box, text="Movement settings", padding=12); group.pack(fill="x")
        self.block = tk.IntVar(value=self.values["block_count"]); self.sweep = tk.IntVar(value=self.values["sweep_pixels"])
        self.period = tk.DoubleVar(value=self.values["sweep_seconds"]); self.interval = tk.DoubleVar(value=self.values["place_interval"])
        self.sprint = tk.BooleanVar(value=self.values["sprint"]); self.camera = tk.BooleanVar(value=self.values["camera_sweep"])
        for row, label, var, lo, hi, inc in [
            (0,"Placement count (approximate)",self.block,1,256,1),
            (1,"Camera sweep (mouse pixels)",self.sweep,0,160,1),
            (2,"Sweep cycle (seconds)",self.period,.25,4,.05),
            (3,"Right-click interval (seconds)",self.interval,.12,.8,.01)]:
            ttk.Label(group,text=label).grid(row=row,column=0,sticky="w",pady=4)
            ttk.Spinbox(group,textvariable=var,from_=lo,to=hi,increment=inc,width=10).grid(row=row,column=1,sticky="e",pady=4)
        ttk.Checkbutton(group,text="Hold sprint (Ctrl + W)",variable=self.sprint).grid(row=4,column=0,columnspan=2,sticky="w",pady=(8,2))
        ttk.Checkbutton(group,text="Smooth camera sweep",variable=self.camera).grid(row=5,column=0,columnspan=2,sticky="w")
        controls=ttk.Frame(box); controls.pack(fill="x",pady=14)
        ttk.Button(controls,text="START (F7)",command=self.start).pack(side="left",expand=True,fill="x",padx=(0,5))
        ttk.Button(controls,text="PAUSE (F8)",command=self.pause).pack(side="left",expand=True,fill="x",padx=5)
        ttk.Button(controls,text="STOP (F9)",command=self.stop).pack(side="left",expand=True,fill="x",padx=(5,0))
        ttk.Button(box,text="Save settings",command=self.save).pack(anchor="e")
        note=("Prototype only: timed input, not a vision-guided Telly solver. It cannot detect the destination, "
              "recognize platform edges, or verify block placement. Use only in offline/private environments "
              "where automation is permitted. No anti-cheat bypass.")
        tk.Label(box,text=note,bg="#10151d",fg="#e6bd78",justify="left",wraplength=545,font=("Segoe UI",9)).pack(fill="x",pady=(14,0))
        ttk.Label(box,text="F7 start/resume · F8 pause · F9 emergency stop",style="Sub.TLabel").pack(anchor="w",pady=(12,0))

    def config(self):
        return EngineConfig(max(1,min(256,int(self.block.get()))),max(0,min(160,int(self.sweep.get()))),
            max(.25,min(4,float(self.period.get()))),max(.12,min(.8,float(self.interval.get()))),
            bool(self.sprint.get()),bool(self.camera.get()))
    def save(self):
        try:
            c=self.config()
            data={"block_count":c.block_count,"sweep_pixels":c.sweep_pixels,"sweep_seconds":c.sweep_seconds,
                  "place_interval":c.place_interval,"sprint":c.sprint,"camera_sweep":c.camera_sweep}
            CONFIG_FILE.write_text(json.dumps(data,indent=2),encoding="utf-8")
            self.values=data; self.on_status("Settings saved",self.engine.placements,c.block_count)
        except Exception as e: messagebox.showerror("Settings",str(e))
    def start(self):
        try: cfg=self.config()
        except Exception as e: messagebox.showerror("Invalid setting",str(e)); return
        if not minecraft_is_foreground() and not focus_last_minecraft_window():
            messagebox.showwarning("Minecraft not found","Open Minecraft Java, click its game window once, then press Start."); return
        self.engine.start(cfg)
    def pause(self): self.engine.pause()
    def stop(self): self.engine.stop()
    def on_status(self,msg,count,total): self.root.after(0,lambda:self._update(msg,count,total))
    def _update(self,msg,count,total):
        self.status.set("Status: "+msg.upper()); self.progress.set(f"Clicks: {count} / {total}")
    def _poll_hotkeys(self):
        try:
            import ctypes
            u=ctypes.windll.user32
            for vk,fn in ((0x76,self.start),(0x77,self.pause),(0x78,self.stop)):
                down=bool(u.GetAsyncKeyState(vk)&0x8000); old=getattr(self,f"_k{vk}",False)
                if down and not old: fn()
                setattr(self,f"_k{vk}",down)
        except Exception: pass
        self.root.after(50,self._poll_hotkeys)
    def close(self): self.engine.stop(); self.root.after(150,self.root.destroy)

def main():
    if os.name!="nt": raise SystemExit("Windows only")
    root=tk.Tk(); App(root); root.mainloop()
if __name__=="__main__": main()
