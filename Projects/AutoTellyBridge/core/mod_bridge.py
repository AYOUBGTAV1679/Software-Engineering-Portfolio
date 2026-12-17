"""Keyboard adapter for the original Speed Telly 1.7.13 Minecraft mod.

The upstream mod performs its own movement, camera, placement and recovery
logic inside Minecraft. This desktop adapter only forwards documented keys.
"""
from . import win_input as inp


class SpeedTellyModBridge:
    def __init__(self):
        self.main_held = False
        self.flats_held = False

    def start_main(self):
        if not inp.minecraft_is_foreground():
            return False
        if not self.main_held:
            inp.key_down(inp.VK_B)
            self.main_held = True
        return True

    def toggle_flats(self):
        if not inp.minecraft_is_foreground():
            return self.flats_held
        if self.flats_held:
            inp.key_up(inp.VK_N)
            self.flats_held = False
        else:
            inp.key_down(inp.VK_N)
            self.flats_held = True
        return self.flats_held

    def queue_speed(self):
        if not inp.minecraft_is_foreground():
            return False
        inp.key_down(inp.VK_V)
        inp.key_up(inp.VK_V)
        return True

    def pause(self):
        self._release_keys()

    def stop(self):
        self._release_keys()

    def _release_keys(self):
        if self.main_held:
            inp.key_up(inp.VK_B)
            self.main_held = False
        if self.flats_held:
            inp.key_up(inp.VK_N)
            self.flats_held = False
