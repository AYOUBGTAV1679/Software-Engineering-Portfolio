import unittest
import math

from core.speed_telly_component import GameTick, SpeedTellyComponent
from core.upstream_speed_telly import BridgeStage


class SpeedTellyComponentTests(unittest.TestCase):
    def test_requires_explicit_start(self):
        engine = SpeedTellyComponent()
        with self.assertRaises(RuntimeError):
            engine.on_game_tick(GameTick(1, True, 0.0), 0)

    def test_composes_upstream_cycle_and_emits_frame(self):
        engine = SpeedTellyComponent(placement_contacts_per_tick=4)
        engine.start(first_sample=0)
        frame = engine.on_game_tick(GameTick(1, True, 0.0), 0)
        self.assertEqual(frame.stage, BridgeStage.RUN_UP)
        self.assertTrue(frame.moving)
        self.assertEqual(frame.placement_contacts_due, 1)

    def test_rejects_skipped_game_ticks_to_prevent_drift(self):
        engine = SpeedTellyComponent()
        engine.start()
        engine.on_game_tick(GameTick(10, True, 0.0), 0)
        with self.assertRaises(ValueError):
            engine.on_game_tick(GameTick(12, True, 0.0), 400)


    def test_rejects_invalid_game_tick_values(self):
        for kwargs in (
            {"tick": True, "grounded": True, "vertical_velocity": 0.0},
            {"tick": 1, "grounded": 1, "vertical_velocity": 0.0},
            {"tick": 1, "grounded": True, "vertical_velocity": math.inf},
            {"tick": 1, "grounded": True, "vertical_velocity": 0.0, "camera_yaw": math.nan},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    GameTick(**kwargs)

    def test_rejects_non_boolean_observation_flags(self):
        with self.assertRaises(ValueError):
            GameTick(1, True, 0.0, placed_below=1)

    def test_rejects_sample_cadence_drift_and_stops_component(self):
        engine = SpeedTellyComponent()
        engine.start(first_sample=1000)
        engine.on_game_tick(GameTick(1, True, 0.0), 1000)
        with self.assertRaises(ValueError):
            engine.on_game_tick(GameTick(2, True, 0.0), 1399)
        self.assertFalse(engine.active)

    def test_rejects_invalid_contact_rate(self):
        for rate in (-1, True, 1.5):
            with self.subTest(rate=rate):
                with self.assertRaises(ValueError):
                    SpeedTellyComponent(placement_contacts_per_tick=rate)

    def test_rejects_tick_gap_and_stops_component(self):
        engine = SpeedTellyComponent()
        engine.start()
        engine.on_game_tick(GameTick(10, True, 0.0), 0)
        with self.assertRaises(ValueError):
            engine.on_game_tick(GameTick(12, True, 0.0), 400)
        self.assertFalse(engine.active)

    def test_stop_disables_component(self):
        engine = SpeedTellyComponent()
        engine.start()
        engine.stop()
        self.assertFalse(engine.active)
        with self.assertRaises(RuntimeError):
            engine.on_game_tick(GameTick(1, True, 0.0), 0)


if __name__ == "__main__":
    unittest.main()
