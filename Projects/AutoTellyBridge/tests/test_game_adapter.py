import unittest

from core.game_adapter import AdapterProtocolError, AdapterSession, MinecraftSnapshot


def payload(tick=1, sample=400):
    return {
        "protocol_version": 1,
        "game_version": "1.8.9",
        "tick": tick,
        "sample": sample,
        "player": {
            "position": [0.5, 64, 0.5],
            "velocity": [0.1, 0, 0],
            "grounded": True,
            "sprinting": True,
            "bounding_box": [0.2, 64, 0.2, 0.8, 65.8, 0.8],
            "camera_yaw": 90,
            "camera_pitch": 20,
        },
        "world": {
            "support_block": [0, 63, 0],
            "below_bridge": False,
            "collision_shapes": [
                {"block": [0, 63, 0], "bounds": [0, 63, 0, 1, 64, 1]}
            ],
        },
        "target": {
            "block": [1, 63, 0],
            "face": "UP",
            "hit": [1.5, 64, 0.5],
        },
        "placement": {
            "attempted": False,
            "accepted": False,
            "support_below": False,
        },
    }


class AdapterContractTests(unittest.TestCase):
    def test_valid_snapshot(self):
        snap = MinecraftSnapshot.from_payload(payload())
        self.assertEqual(snap.position, (0.5, 64.0, 0.5))
        self.assertEqual(snap.target_face, "UP")

    def test_unsupported_game_version(self):
        data = payload()
        data["game_version"] = "1.20.1"
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_requires_bounding_box(self):
        data = payload()
        del data["player"]["bounding_box"]
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_requires_world_collision_shapes(self):
        data = payload()
        del data["world"]["collision_shapes"]
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_rejects_unconfirmed_placement_claim(self):
        data = payload()
        data["placement"]["accepted"] = True
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_tick_gap_stops_session(self):
        session = AdapterSession("1.8.9")
        session.accept(payload())
        with self.assertRaises(AdapterProtocolError):
            session.accept(payload(3, 800))
        self.assertFalse(session.active)

    def test_sample_regression_stops_session(self):
        session = AdapterSession("1.8.9")
        session.accept(payload())
        with self.assertRaises(AdapterProtocolError):
            session.accept(payload(2, 400))
        self.assertFalse(session.active)

    def test_rejects_boolean_protocol_version(self):
        data = payload()
        data["protocol_version"] = True
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_rejects_sample_cadence_drift(self):
        session = AdapterSession("1.8.9")
        session.accept(payload(1, 400))
        with self.assertRaises(AdapterProtocolError):
            session.accept(payload(2, 401))
        self.assertFalse(session.active)

    def test_rejects_excessive_collision_shapes(self):
        data = payload()
        data["world"]["collision_shapes"] *= 257
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_rejects_camera_pitch_out_of_range(self):
        data = payload()
        data["player"]["camera_pitch"] = 91
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)


    def test_rejects_non_string_target_face(self):
        data = payload()
        data["target"]["face"] = ["UP"]
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_malformed_snapshot_stops_adapter_session(self):
        session = AdapterSession("1.8.9")
        data = payload()
        data["target"]["face"] = []
        with self.assertRaises(AdapterProtocolError):
            session.accept(data)
        self.assertFalse(session.active)

    def test_non_finite_player_values_stop_adapter_session(self):
        session = AdapterSession("1.8.9")
        data = payload()
        data["player"]["velocity"][1] = float("inf")
        with self.assertRaises(AdapterProtocolError):
            session.accept(data)
        self.assertFalse(session.active)


    def test_rejects_numeric_overflow_as_protocol_error(self):
        data = payload()
        data["player"]["velocity"][0] = 10 ** 1000
        with self.assertRaises(AdapterProtocolError):
            MinecraftSnapshot.from_payload(data)

    def test_version_change_stops_session(self):
        session = AdapterSession("1.8.9")
        data = payload()
        data["game_version"] = "1.21.11"
        with self.assertRaises(AdapterProtocolError):
            session.accept(data)
        self.assertFalse(session.active)


if __name__ == "__main__":
    unittest.main()
