import unittest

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

    def test_stop_disables_component(self):
        engine = SpeedTellyComponent()
        engine.start()
        engine.stop()
        self.assertFalse(engine.active)
        with self.assertRaises(RuntimeError):
            engine.on_game_tick(GameTick(1, True, 0.0), 0)


if __name__ == "__main__":
    unittest.main()
