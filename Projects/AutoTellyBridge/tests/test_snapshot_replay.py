import json
import unittest

from tools.snapshot_replay import ReplayError, replay_jsonl


def payload(tick, sample):
    return {
        "protocol_version": 1,
        "game_version": "1.8.9",
        "tick": tick,
        "sample": sample,
        "player": {
            "position": [0.5, 64, 0.5],
            "velocity": [0.1, 0.0, 0.0],
            "grounded": True,
            "sprinting": True,
            "bounding_box": [0.2, 64, 0.2, 0.8, 65.8, 0.8],
            "camera_yaw": 90.0,
            "camera_pitch": 20.0,
        },
        "world": {
            "support_block": [0, 63, 0],
            "below_bridge": False,
            "collision_shapes": [
                {"block": [0, 63, 0], "bounds": [0, 63, 0, 1, 64, 1]}
            ],
        },
        "target": {"block": [1, 63, 0], "face": "UP", "hit": [1.5, 64, 0.5]},
        "placement": {"attempted": False, "accepted": False, "support_below": False},
    }


class SnapshotReplayTests(unittest.TestCase):
    def test_replays_consecutive_valid_snapshots_into_engine_frames(self):
        lines = [
            json.dumps(payload(10, 4000)),
            json.dumps(payload(11, 4400)),
        ]
        frames = replay_jsonl(lines, "1.8.9")
        self.assertEqual([frame.tick for frame in frames], [10, 11])
        self.assertEqual([frame.sample for frame in frames], [4000, 4400])
        self.assertTrue(all(isinstance(frame.placement_contacts_due, int) and frame.placement_contacts_due >= 0 for frame in frames))

    def test_stops_on_tick_gap(self):
        lines = [
            json.dumps(payload(10, 4000)),
            json.dumps(payload(12, 4800)),
        ]
        with self.assertRaisesRegex(ReplayError, "line 2: tick gap"):
            replay_jsonl(lines, "1.8.9")

    def test_stops_on_malformed_json(self):
        with self.assertRaisesRegex(ReplayError, "line 2:"):
            replay_jsonl([json.dumps(payload(10, 4000)), "{broken"], "1.8.9")

    def test_rejects_empty_recording(self):
        with self.assertRaisesRegex(ReplayError, "no snapshots"):
            replay_jsonl(["", "  "], "1.8.9")

    def test_rejects_sample_cadence_drift(self):
        lines = [
            json.dumps(payload(10, 4000)),
            json.dumps(payload(11, 4401)),
        ]
        with self.assertRaisesRegex(ReplayError, "line 2: sample cadence mismatch"):
            replay_jsonl(lines, "1.8.9")


if __name__ == "__main__":
    unittest.main()
