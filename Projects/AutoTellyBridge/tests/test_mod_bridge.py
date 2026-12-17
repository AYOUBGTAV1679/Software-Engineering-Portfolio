from core.mod_bridge import SpeedTellyModBridge


class FakeInput:
    VK_B = 0x42
    VK_N = 0x4E
    VK_V = 0x56

    def __init__(self):
        self.events = []

    def minecraft_is_foreground(self):
        return True

    def key_down(self, key):
        self.events.append(("down", key))

    def key_up(self, key):
        self.events.append(("up", key))


def test_main_key_is_held_until_stop(monkeypatch):
    fake = FakeInput()
    monkeypatch.setattr("core.mod_bridge.inp", fake)
    bridge = SpeedTellyModBridge()

    assert bridge.start_main() is True
    assert bridge.main_held is True
    bridge.stop()

    assert fake.events == [("down", fake.VK_B), ("up", fake.VK_B)]
    assert bridge.main_held is False


def test_flats_key_toggles_and_stop_releases(monkeypatch):
    fake = FakeInput()
    monkeypatch.setattr("core.mod_bridge.inp", fake)
    bridge = SpeedTellyModBridge()

    assert bridge.toggle_flats() is True
    assert bridge.toggle_flats() is False
    assert fake.events == [("down", fake.VK_N), ("up", fake.VK_N)]


def test_queue_speed_taps_v(monkeypatch):
    fake = FakeInput()
    monkeypatch.setattr("core.mod_bridge.inp", fake)
    bridge = SpeedTellyModBridge()

    assert bridge.queue_speed() is True
    assert fake.events == [("down", fake.VK_V), ("up", fake.VK_V)]


def test_no_keys_sent_without_minecraft_focus(monkeypatch):
    fake = FakeInput()
    fake.minecraft_is_foreground = lambda: False
    monkeypatch.setattr("core.mod_bridge.inp", fake)
    bridge = SpeedTellyModBridge()

    assert bridge.start_main() is False
    assert bridge.toggle_flats() is False
    assert bridge.queue_speed() is False
    assert fake.events == []
