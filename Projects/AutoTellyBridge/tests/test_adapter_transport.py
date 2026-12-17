import json
import socket
import threading
import unittest

from core.adapter_transport import AdapterTransport


def snapshot_payload(tick=1, sample=400):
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


def authenticate(stream, token):
    stream.write((json.dumps({"token": token}) + "\n").encode())
    stream.flush()
    return json.loads(stream.readline())


class AdapterTransportTests(unittest.TestCase):
    def test_loopback_transport_delivers_validated_snapshot(self):
        received = []
        transport = AdapterTransport("1.8.9", received.append)
        host, port = transport.start()
        try:
            with socket.create_connection((host, port), timeout=2) as sock:
                stream = sock.makefile("rwb")
                self.assertTrue(authenticate(stream, transport.auth_token)["authenticated"])
                stream.write((json.dumps(snapshot_payload()) + "\n").encode())
                stream.flush()
                reply = json.loads(stream.readline())
            self.assertTrue(reply["ok"])
            self.assertEqual(reply["tick"], 1)
            self.assertEqual(received[0].position, (0.5,64.0,0.5))
        finally:
            transport.close()

    def test_invalid_snapshot_fails_closed(self):
        transport = AdapterTransport("1.8.9", lambda snapshot: None)
        host, port = transport.start()
        try:
            bad = snapshot_payload()
            bad["protocol_version"] = 99
            with socket.create_connection((host, port), timeout=2) as sock:
                stream = sock.makefile("rwb")
                self.assertTrue(authenticate(stream, transport.auth_token)["authenticated"])
                stream.write((json.dumps(bad) + "\n").encode())
                stream.flush()
                reply = json.loads(stream.readline())
            self.assertFalse(reply["ok"])
            self.assertFalse(transport.session.active)
        finally:
            transport.close()

    def test_unauthenticated_client_cannot_poison_session(self):
        transport = AdapterTransport("1.8.9", lambda snapshot: None)
        host, port = transport.start()
        try:
            with socket.create_connection((host, port), timeout=2) as sock:
                stream = sock.makefile("rwb")
                stream.write(b'{"token":"wrong"}\n')
                stream.flush()
                reply = json.loads(stream.readline())
            self.assertFalse(reply["ok"])
            self.assertTrue(transport.session.active)
        finally:
            transport.close()


    def test_idle_authenticated_producer_times_out_and_stops_session(self):
        stopped = threading.Event()
        transport = AdapterTransport(
            "1.8.9", lambda snapshot: None,
            on_stopped=stopped.set, producer_timeout_seconds=0.15,
        )
        host, port = transport.start()
        try:
            with socket.create_connection((host, port), timeout=2) as sock:
                stream = sock.makefile("rwb")
                self.assertTrue(authenticate(stream, transport.auth_token)["authenticated"])
                self.assertTrue(stopped.wait(2.0))
                self.assertFalse(transport.session.active)
                stream.close()
        finally:
            transport.close()

    def test_rejects_invalid_producer_timeout(self):
        with self.assertRaises(ValueError):
            AdapterTransport("1.8.9", lambda snapshot: None, producer_timeout_seconds=0)


if __name__ == "__main__":
    unittest.main()
