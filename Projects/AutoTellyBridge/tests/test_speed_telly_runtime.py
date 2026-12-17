import json
import socket
import unittest

from core.speed_telly_runtime import SpeedTellyRuntime
from core.upstream_speed_telly import BridgeStage


def payload(tick, sample):
    return {
        "protocol_version": 1, "game_version": "1.8.9", "tick": tick, "sample": sample,
        "player": {"position": [0.5,64,0.5], "velocity": [0.1,0,0], "grounded": True,
                   "sprinting": True, "bounding_box": [0.2,64,0.2,0.8,65.8,0.8],
                   "camera_yaw": 90, "camera_pitch": 20},
        "world": {"support_block": [0,63,0], "below_bridge": False,
                  "collision_shapes": [{"block": [0,63,0], "bounds": [0,63,0,1,64,1]}]},
        "target": {"block": [1,63,0], "face": "UP", "hit": [1.5,64,0.5]},
        "placement": {"attempted": False, "accepted": False, "support_below": False},
    }


class SpeedTellyRuntimeTests(unittest.TestCase):
    def test_validated_snapshot_reaches_upstream_engine(self):
        frames = []
        runtime = SpeedTellyRuntime("1.8.9", frames.append, placement_contacts_per_tick=4)
        host, port = runtime.start()
        try:
            with socket.create_connection((host, port), timeout=2) as sock:
                stream = sock.makefile("rwb")
                stream.write((json.dumps({"token": runtime.transport.auth_token}) + "\n").encode())
                stream.flush()
                self.assertTrue(json.loads(stream.readline())["authenticated"])
                for tick in (1, 2):
                    stream.write((json.dumps(payload(tick, tick * 400)) + "\n").encode())
                    stream.flush()
                    reply = json.loads(stream.readline())
                    self.assertTrue(reply["ok"])
            self.assertEqual(len(frames), 2)
            self.assertEqual(frames[0].stage, BridgeStage.RUN_UP)
            self.assertEqual(runtime.last_frame, frames[-1])
        finally:
            runtime.stop()

    def test_adapter_disconnect_stops_runtime_and_engine(self):
        runtime = SpeedTellyRuntime("1.8.9")
        host, port = runtime.start()
        with socket.create_connection((host, port), timeout=2) as sock:
            stream = sock.makefile("rwb")
            stream.write((json.dumps({"token": runtime.transport.auth_token}) + "\n").encode())
            stream.flush()
            self.assertTrue(json.loads(stream.readline())["authenticated"])
            stream.close()
            sock.shutdown(socket.SHUT_RDWR)
        # The authenticated producer closing its socket invalidates the live
        # game state; the runtime must not keep stale movement frames alive.
        import time
        deadline = time.time() + 1.0
        while runtime.running and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(runtime.running)
        self.assertFalse(runtime.engine.active)
        runtime.stop()

    def test_stop_disables_runtime_and_engine(self):
        runtime = SpeedTellyRuntime("1.8.9")
        runtime.start()
        runtime.stop()
        self.assertFalse(runtime.running)
        self.assertFalse(runtime.engine.active)


if __name__ == "__main__":
    unittest.main()
