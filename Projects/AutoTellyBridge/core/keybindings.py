"""Persistent, validated keyboard shortcuts for the Windows controller."""
from __future__ import annotations

DEFAULT_BINDINGS = {
    "start": "F7",
    "pause": "F8",
    "stop": "F9",
    "toggle_flats": "F10",
    "queue_speed": "F11",
    "speed_main": "B",
    "speed_flats_key": "N",
    "speed_queue_key": "V",
}

KEY_NAMES = tuple(
    [f"F{i}" for i in range(1, 13)]
    + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    + ["SPACE", "TAB", "HOME", "END", "INSERT", "DELETE", "UP", "DOWN", "LEFT", "RIGHT"]
)

def _make_vk_table():
    table = {f"F{i}": 0x70 + i - 1 for i in range(1, 13)}
    table.update({letter: ord(letter) for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})
    table.update({"SPACE": 0x20, "TAB": 0x09, "HOME": 0x24, "END": 0x23,
                  "INSERT": 0x2D, "DELETE": 0x2E, "UP": 0x26, "DOWN": 0x28,
                  "LEFT": 0x25, "RIGHT": 0x27})
    return table

VK_BY_NAME = _make_vk_table()

def binding_conflicts(bindings):
    values = [str(bindings.get(k, DEFAULT_BINDINGS[k])).upper() for k in DEFAULT_BINDINGS]
    duplicates = {v for v in values if values.count(v) > 1}
    return sorted(duplicates)

class Keybindings:
    def __init__(self, values=None):
        candidate = dict(DEFAULT_BINDINGS)
        if isinstance(values, dict):
            for action in candidate:
                value = str(values.get(action, candidate[action])).upper()
                if value in VK_BY_NAME:
                    candidate[action] = value
        if binding_conflicts(candidate):
            candidate = dict(DEFAULT_BINDINGS)
        self._values = candidate

    def name(self, action):
        return self._values[action]

    def vk(self, action):
        return VK_BY_NAME[self._values[action]]

    def to_dict(self):
        return dict(self._values)
