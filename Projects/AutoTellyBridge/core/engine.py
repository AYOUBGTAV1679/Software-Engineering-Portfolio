"""Timed desktop-input prototype; not a vision-guided Telly algorithm."""
from dataclasses import dataclass
import math, threading, time
from . import win_input as inp

@dataclass
class EngineConfig:
    block_count:int=20
    sweep_pixels:int=26
    sweep_seconds:float=.72
    place_interval:float=.22
    sprint:bool=True
    camera_sweep:bool=True

class BridgeEngine:
    def __init__(self,callback):
        self.callback=callback; self._thread=None; self._stop=threading.Event()
        self._pause=threading.Event(); self._lock=threading.Lock()
        self.placements=0; self.total=0; self.running=False
    def _status(self,msg): self.callback(msg,self.placements,self.total)
    def start(self,cfg):
        with self._lock:
            if self.running: self._pause.clear(); self._status("resumed"); return
            self._stop.clear(); self._pause.clear(); self.placements=0
            self.total=cfg.block_count; self.running=True
            self._thread=threading.Thread(target=self._run,args=(cfg,),daemon=True); self._thread.start()
    def pause(self):
        if self.running: self._pause.set(); inp.release_all(); self._status("paused")
    def stop(self):
        self._stop.set(); self._pause.clear(); inp.release_all()
        if self.running: self._status("stopping")
    def _run(self,cfg):
        t0=time.perf_counter(); next_click=t0; previous=0.0
        try:
            inp.key_down(inp.VK_W)
            if cfg.sprint: inp.key_down(inp.VK_CTRL)
            while not self._stop.is_set() and self.placements<cfg.block_count:
                if not inp.minecraft_is_foreground(): self._status("focus lost — stopped"); break
                if self._pause.is_set(): time.sleep(.03); continue
                now=time.perf_counter()
                if cfg.camera_sweep and cfg.sweep_pixels:
                    target=cfg.sweep_pixels*math.sin(2*math.pi*(now-t0)/cfg.sweep_seconds)
                    dx=round(target-previous); previous+=dx
                    if dx: inp.mouse_move_relative(int(dx),0)
                if now>=next_click:
                    inp.right_click(); self.placements+=1; next_click=now+cfg.place_interval; self._status("running")
                time.sleep(.008)
            if self.placements>=cfg.block_count and not self._stop.is_set(): self._status("count complete")
        except Exception as exc: self._status(f"error: {exc}")
        finally:
            inp.release_all(); self.running=False; self._pause.clear()
            if self._stop.is_set(): self._status("stopped")
