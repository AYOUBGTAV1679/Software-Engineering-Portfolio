# Speed Telly 1.7.13 shortcut map

These default bindings are copied from the upstream Fabric client registration in
`SprintBridge.onInitializeClient()`. They are preserved as the target key map
for the Windows application's shortcut integration.

| Key | Upstream action |
|---|---|
| **B** | Hold / activate bridge cycle |
| **V** | Unbraked / queued speed bridge |
| **N** | Flat bridge sequence |
| **]** | Toggle turn direction |
| **[** | Toggle classic style |
| **J** | Queue miss |
| **Right Shift** | Open settings |

The key map is recorded in `core/speed_telly_keymap.py` and validated by
`tests/test_speed_telly_keymap.py`. It is a binding definition, not a claim
that all upstream actions have already been ported or connected to the Windows
UI. Each action must be connected only after its matching state-machine
behavior has been ported and tested. The existing Start/Pause/Emergency Stop
controls remain available.

Source: DanielAtiasYT/speed-telly, GPL-3.0-only. This project must retain the
upstream copyright and license notices when distributing derived code.
