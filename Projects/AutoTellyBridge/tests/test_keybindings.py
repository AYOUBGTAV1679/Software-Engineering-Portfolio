from core.keybindings import Keybindings, DEFAULT_BINDINGS, binding_conflicts


def test_default_bindings_are_unique_and_valid():
    bindings = Keybindings()
    assert bindings.to_dict() == DEFAULT_BINDINGS
    assert len({bindings.vk(name) for name in DEFAULT_BINDINGS}) == len(DEFAULT_BINDINGS)


def test_custom_bindings_round_trip():
    values = dict(DEFAULT_BINDINGS)
    values["start"] = "F2"
    values["pause"] = "F3"
    bindings = Keybindings(values)
    assert bindings.name("start") == "F2"
    assert bindings.vk("start") == 0x71
    assert bindings.to_dict()["pause"] == "F3"


def test_invalid_or_conflicting_config_falls_back_to_safe_defaults():
    assert Keybindings({"start": "NOT_A_KEY"}).name("start") == "F7"
    assert Keybindings({"start": "F8"}).name("start") == "F7"
    assert binding_conflicts({"start": "F1", "pause": "F1"}) == ["F1"]
