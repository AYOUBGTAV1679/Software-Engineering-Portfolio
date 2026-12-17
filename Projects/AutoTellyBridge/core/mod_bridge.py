"""Keyboard adapter for the original Speed Telly Minecraft mod.

The Minecraft mod performs its own movement, camera, placement and recovery.
This desktop adapter only forwards the mod's configurable gameplay keys.
"""
from . import win_input as inp
from .keybindings import Keybindings


class SpeedTellyModBridge:
    def __init__(self, keybindings=None):
        self.bindings = keybindings or Keybindings()
        self.main_held = False
        self.flats_held = False

    def start_main(self):
        if not inp.minecraft_is_foreground():
            return False
        if not self.main_held:
            inp.key_down(self.bindings.vk("speed_main"))
            self.main_held = True
        return True

    def toggle_flats(self):
        if not inp.minecraft_is_foreground():
            return self.flats_held
        vk = self.bindings.vk("speed_flats_key")
        if self.flats_held:
            inp.key_up(vk)
            self.flats_held = False
        else:
            inp.key_down(vk)
            self.flats_held = True
        return self.flats_held

    def queue_speed(self):
        if not inp.minecraft_is_foreground():
            return False
        vk = self.bindings.vk("speed_queue_key")
        inp.key_down(vk)
        inp.key_up(vk)
        return True

    def pause(self):
        self._release_keys()

    def stop(self):
        self._release_keys()

    def _release_keys(self):
        if self.main_held:
            inp.key_up(self.bindings.vk("speed_main"))
            self.main_held = False
        if self.flats_held:
            inp.key_up(self.bindings.vk("speed_flats_key"))
            self.flats_held = False
