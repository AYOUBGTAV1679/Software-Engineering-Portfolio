import json
import pytest

from core.game_bridge import GameBridgeError, LocalGameBridge, PROTOCOL_VERSION


def valid_payload():
    return {
        "protocol": PROTOCOL_VERSION,
        "game_version": "1.21.11",
        "player": {"x": 1.0, "y": 64.0, "z": -2.0,
                   "grounded": True, "velocity": [0.0, 0.0, 0.0]},
        "target": {"x": 2, "y": 63, "z": -2, "face": "west",
                   "block_id": "minecraft:stone"},
        "world": {"dimension": "minecraft:overworld"}
    }


def test_snapshot_validation_and_typed_accessors():
    snap = LocalGameBridge._validate(valid_payload())
    assert snap.grounded is True
    assert snap.velocity == (0.0, 0.0, 0.0)
    assert snap.target["face"] == "west"


def test_rejects_non_loopback_host():
    with pytest.raises(ValueError):
        LocalGameBridge(host="0.0.0.0")


def test_rejects_wrong_protocol():
    payload = valid_payload()
    payload["protocol"] = 99
    with pytest.raises(GameBridgeError):
        LocalGameBridge._validate(payload)


def test_rejects_invalid_player_coordinates():
    payload = valid_payload()
    payload["player"]["y"] = "64"
    with pytest.raises(GameBridgeError):
        LocalGameBridge._validate(payload)


def test_allows_no_target_when_crosshair_hits_air():
    payload = valid_payload()
    payload["target"] = None
    snap = LocalGameBridge._validate(payload)
    assert snap.target is None
