"""Default Speed Telly 1.7.13 key map.

The key assignments mirror the upstream Fabric client defaults. This module
only describes bindings; it does not synthesize inputs or bypass game rules.
GPL-3.0-only upstream attribution: DanielAtiasYT, speed-telly.
"""
from dataclasses import dataclass

# Windows virtual-key codes, matching the upstream GLFW defaults.
UPSTREAM_KEYMAP = {
    "hold_bridge": 0x42,          # B
    "queue_unbraked_speed": 0x56, # V
    "flat_bridge": 0x4E,          # N
    "turn_direction": 0xDD,       # ]
    "classic_style": 0xDB,        # [
    "queue_miss": 0x4A,           # J
    "open_settings": 0xA1,       # Right Shift
}


@dataclass(frozen=True)
class Shortcut:
    action: str
    virtual_key: int
    label: str


SHORTCUTS = tuple(
    Shortcut(action, key, {
        "hold_bridge": "B",
        "queue_unbraked_speed": "V",
        "flat_bridge": "N",
        "turn_direction": "]",
        "classic_style": "[",
        "queue_miss": "J",
        "open_settings": "Right Shift",
    }[action])
    for action, key in UPSTREAM_KEYMAP.items()
)


def validate_keymap(keymap: dict[str, int]) -> None:
    """Reject unknown actions, invalid Windows keys, and duplicate bindings."""
    if set(keymap) != set(UPSTREAM_KEYMAP):
        missing = set(UPSTREAM_KEYMAP) - set(keymap)
        extra = set(keymap) - set(UPSTREAM_KEYMAP)
        raise ValueError(f"Invalid actions; missing={sorted(missing)}, extra={sorted(extra)}")
    values = list(keymap.values())
    if any(not isinstance(v, int) or isinstance(v, bool) or not 0x08 <= v <= 0xFE for v in values):
        raise ValueError("Virtual keys must be integer Windows VK codes in range 0x08..0xFE")
    if len(set(values)) != len(values):
        raise ValueError("Each action must have a unique shortcut")
