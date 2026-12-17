import unittest
from core.game_adapter import AdapterProtocolError, AdapterSession, MinecraftSnapshot

def payload(tick=1, sample=400):
    return {
        "protocol_version": 1, "game_version": "1.8.9", "tick": tick, "sample": sample,
        "player": {"position": [0.5,64,0.5], "velocity": [0.1,0,0], "grounded": True,
                   "sprinting": True, "bounding_box": [0.2,64,0.2,0.8,65.8,0.8],
                   "camera_yaw": 90, "camera_pitch": 20},
        "world": {"support_block": [0,63,0], "below_bridge": False,\n                  "collision_shapes": [{"block": [0,63,0], "bounds": [0,63,0,1,64,1]}]},
        "target": {"block": [1,63,0], "face": "UP", "hit": [1.5,64,0.5]},
        "placement": {"attempted": False, "accepted": False, "support_below": False},
    }

class AdapterContractTests(unittest.TestCase):
    def test_valid_snapshot(self):
        snap = MinecraftSnapshot.from_payload(payload())
        self.assertEqual(snap.position, (0.5,64.0,0.5))
        self.assertEqual(snap.target_face, "UP")
    def test_unsupported_game_version(self):
        p=payload(); p["game_version"]="1.20.1"
        with self.assertRaises(AdapterProtocolError): MinecraftSnapshot.from_payload(p)
    def test_requires_bounding_box(self):
        p=payload(); del p["player"]["bounding_box"]
        with self.assertRaises(AdapterProtocolError): MinecraftSnapshot.from_payload(p)
    def test_requires_world_collision_shapes(self):\n        p=payload(); del p["world"]["collision_shapes"]\n        with self.assertRaises(AdapterProtocolError): MinecraftSnapshot.from_payload(p)\n    def test_rejects_unconfirmed_placement_claim(self):
        p=payload(); p["placement"]["accepted"]=True
        with self.assertRaises(AdapterProtocolError): MinecraftSnapshot.from_payload(p)
    def test_tick_gap_stops_session(self):
        s=AdapterSession("1.8.9"); s.accept(payload())
        with self.assertRaises(AdapterProtocolError): s.accept(payload(3,800))
        self.assertFalse(s.active)
    def test_sample_regression_stops_session(self):
        s=AdapterSession("1.8.9"); s.accept(payload())
        with self.assertRaises(AdapterProtocolError): s.accept(payload(2,400))
        self.assertFalse(s.active)
    def test_version_change_stops_session(self):
        s=AdapterSession("1.8.9"); p=payload(); p["game_version"]="1.21.11"
        with self.assertRaises(AdapterProtocolError): s.accept(p)
        self.assertFalse(s.active)

if __name__ == "__main__": unittest.main()
