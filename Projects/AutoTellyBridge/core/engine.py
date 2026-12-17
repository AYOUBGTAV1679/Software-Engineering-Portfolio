"""Calibrated timed Telly practice sequencer; not vision-guided."""
from dataclasses import dataclass
import threading, time
from . import win_input as inp

@dataclass
class EngineConfig:
    block_count:int=20; sweep_pixels:int=26; sweep_seconds:float=.72
    place_interval:float=.05; sprint:bool=True; camera_sweep:bool=False
    telly_mode:bool=True; cycles:int=2; blocks_per_cycle:int=9
    jump_ms:int=240; turn_pixels:int=800; pitch_pixels:int=110
    place_interval_ms:int=50; cycle_pause_ms:int=120

class BridgeEngine:
    def __init__(self,callback):
        self.callback=callback; self._thread=None
        self._stop=threading.Event(); self._pause=threading.Event()
        self._lock=threading.Lock(); self.placements=0; self.total=0; self.running=False
    def _status(self,msg): self.callback(msg,self.placements,self.total)
    def _wait(self,ms):
        end=time.perf_counter()+max(0,ms)/1000
        while time.perf_counter()<end:
            if self._stop.is_set(): return False
            if not inp.minecraft_is_foreground():
                self._stop.set()
                self._status("focus lost — emergency stop")
                return False
            time.sleep(min(.005,max(0,end-time.perf_counter())))
        return not self._stop.is_set()
    def _forward(self,cfg):
        inp.key_down(inp.VK_W)
        if cfg.sprint: inp.key_down(inp.VK_CTRL)
    def start(self,cfg):
        with self._lock:
            if self.running:
                if self._pause.is_set(): self._pause.clear(); self._status("resuming")
                return
            self._stop.clear(); self._pause.clear(); self.placements=0
            self.total=max(1,cfg.cycles)*max(1,cfg.blocks_per_cycle) if cfg.telly_mode else cfg.block_count
            self.running=True
            self._thread=threading.Thread(target=self._run,args=(cfg,),daemon=True,name="AutoTellyBridgeEngine")
            self._thread.start()
    def pause(self):
        if self.running and not self._pause.is_set():
            self._pause.set(); self._status("pause requested — finishing current cycle safely")
    def stop(self):
        self._stop.set(); self._pause.clear(); inp.release_all()
        if self.running: self._status("stopping")
    def _resume_gate(self):
        if not self._pause.is_set(): return not self._stop.is_set()
        inp.release_all()
        while self._pause.is_set() and not self._stop.is_set(): time.sleep(.025)
        return not self._stop.is_set()
    def _cycle(self,cfg,index):
        self._status(f"cycle {index+1}/{cfg.cycles}: sprint-jump")
        self._forward(cfg); inp.key_down(inp.VK_SPACE)
        if not self._wait(cfg.jump_ms): inp.release_all(); return False
        inp.key_up(inp.VK_SPACE); inp.key_up(inp.VK_W); inp.key_up(inp.VK_CTRL)
        self._status("180-degree turn")
        inp.mouse_move_relative(cfg.turn_pixels,0)
        if not self._wait(45): inp.release_all(); return False
        self._status("backward placement burst")
        inp.key_down(inp.VK_S)
        if cfg.pitch_pixels: inp.mouse_move_relative(0,cfg.pitch_pixels)
        for _ in range(cfg.blocks_per_cycle):
            if self._stop.is_set(): inp.release_all(); return False
            inp.right_click(); self.placements+=1; self._status(f"placing {self.placements}/{self.total}")
            if not self._wait(cfg.place_interval_ms): inp.release_all(); return False
        inp.key_up(inp.VK_S)
        self._status("turning forward")
        inp.mouse_move_relative(-cfg.turn_pixels,0)
        return self._wait(cfg.cycle_pause_ms)
    def _run(self,cfg):
        try:
            if cfg.telly_mode:
                for i in range(max(1,cfg.cycles)):
                    if not self._resume_gate(): break
                    if not inp.minecraft_is_foreground():
                        self._stop.set(); self._status("focus lost — stopped"); break
                    if not self._cycle(cfg,i): break
                if not self._stop.is_set() and not self._pause.is_set():
                    self._status("timed sequence complete — verify manually")
            else: self._run_clicker(cfg)
        except Exception as exc:
            self._stop.set(); self._status(f"error: {exc}")
        finally:
            inp.release_all()
            with self._lock: self.running=False; self._pause.clear()
            if self._stop.is_set(): self._status("stopped")
    def _run_clicker(self,cfg):
        self._forward(cfg); next_click=time.perf_counter()
        while not self._stop.is_set() and self.placements<cfg.block_count:
            if not self._resume_gate(): break
            if not inp.minecraft_is_foreground():
                self._stop.set(); self._status("focus lost — stopped"); break
            if time.perf_counter()>=next_click:
                inp.right_click(); self.placements+=1
                next_click=time.perf_counter()+cfg.place_interval; self._status("running")
            time.sleep(.008)
        if self.placements>=cfg.block_count and not self._stop.is_set(): self._status("click sequence complete")
