import pytest

from core.speed_telly_keymap import UPSTREAM_KEYMAP, SHORTCUTS, validate_keymap


def test_upstream_default_shortcuts_match_speed_telly():
    assert UPSTREAM_KEYMAP == {
        "hold_bridge": 0x42,
        "queue_unbraked_speed": 0x56,
        "flat_bridge": 0x4E,
        "turn_direction": 0xDD,
        "classic_style": 0xDB,
        "queue_miss": 0x4A,
        "open_settings": 0xA1,
    }
    assert [item.label for item in SHORTCUTS] == ["B", "V", "N", "]", "[", "J", "Right Shift"]


def test_valid_custom_keymap():
    custom = dict(UPSTREAM_KEYMAP)
    custom["hold_bridge"] = 0x71
    validate_keymap(custom)


def test_rejects_duplicate_keys():
    custom = dict(UPSTREAM_KEYMAP)
    custom["flat_bridge"] = custom["hold_bridge"]
    with pytest.raises(ValueError):
        validate_keymap(custom)


def test_rejects_missing_or_unknown_actions():
    with pytest.raises(ValueError):
        validate_keymap({"hold_bridge": 0x42})


def test_rejects_invalid_virtual_key():
    custom = dict(UPSTREAM_KEYMAP)
    custom["hold_bridge"] = True
    with pytest.raises(ValueError):
        validate_keymap(custom)
