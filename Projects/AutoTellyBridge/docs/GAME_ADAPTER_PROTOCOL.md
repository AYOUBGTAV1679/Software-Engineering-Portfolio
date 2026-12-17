# Minecraft adapter contract (protocol v1)

This is the boundary between a version-specific Minecraft integration and AutoTellyBridge. It is a contract and validator, **not an installed Minecraft mod or live data source**.

Each authoritative game-tick snapshot must provide protocol/game version, consecutive tick and sub-tick sample clock (400 samples per tick); player XYZ and full XYZ velocity; grounded/sprinting flags; actual bounding box; camera yaw/pitch; world support block, collision AABBs, and below-bridge state; actual raycast block/face/hit point; and placement attempted/accepted/support state.

Example payload:

```json
{
  "protocol_version": 1,
  "game_version": "1.8.9",
  "tick": 120,
  "sample": 48000,
  "player": {
    "position": [
      0.5,
      64,
      0.5
    ],
    "velocity": [
      0.1,
      0,
      0
    ],
    "grounded": true,
    "sprinting": true,
    "bounding_box": [
      0.2,
      64,
      0.2,
      0.8,
      65.8,
      0.8
    ],
    "camera_yaw": 90,
    "camera_pitch": 20
  },
  "world": {
    "support_block": [
      0,
      63,
      0
    ],
    "below_bridge": false,
    "collision_shapes": [{"block": [0, 63, 0], "bounds": [0, 63, 0, 1, 64, 1]}]
  },
  "target": {
    "block": [
      1,
      63,
      0
    ],
    "face": "UP",
    "hit": [
      1.5,
      64,
      0.5
    ]
  },
  "placement": {
    "attempted": false,
    "accepted": false,
    "support_below": false
  }
}
```

`core/game_adapter.py` validates types, finite values, bounding-box ordering, raycast consistency, placement truth, supported source versions, consecutive ticks and the exact 400-sample-per-tick cadence. It also bounds collision-shape payloads and validates camera pitch. Any malformed snapshot, invalid target face, non-finite value, tick gap, cadence drift or regression stops the session; callers must establish a fresh session rather than continue with untrusted state.

Reviewed upstream Speed Telly source versions: 1.8.9 (Forge) and 1.21.11 (Fabric). This is source compatibility only; it does not imply a particular Lunar Client build accepts custom mods.

Still required before live use: a version-specific in-game adapter that collects these values from supported Minecraft APIs and dispatches movement/camera/placement actions at the matching tick/sample rate. No such in-game adapter is included. A loopback transport is provided, but it has no game-side producer yet. OCR/screenshots cannot supply collision geometry, raycast truth or placement confirmation. Do not claim gameplay completion until the adapter and private/offline runtime tests exist.

The adapter must not use process-memory reads, injection or anti-cheat bypass.

## Local transport

`core/adapter_transport.py` accepts one JSON object per line over a TCP
socket bound only to `127.0.0.1`. Each start creates a fresh random session
token. The adapter must first send `{"token":"<session-token>"}` and receive
an authentication acknowledgement before sending snapshots. Only one
authenticated producer may own the ordered tick stream; unauthenticated
connections cannot invalidate the active session. Messages are capped at
64 KiB and validated before the callback receives a `MinecraftSnapshot`.
An authenticated producer idle for more than two seconds is disconnected and
its session is stopped; after timeout, the adapter must reconnect using the
fresh token from a newly started transport session. Invalid payloads or callback errors stop the logical session. The token is
local-session authentication, not a defense against malware already running
with the same user's permissions. The transport is not currently started by
the GUI and no game-side adapter is supplied.


## Snapshot-to-engine runtime

`core/speed_telly_runtime.py` consumes validated snapshots from the loopback
transport, maps the authoritative movement/placement fields into the
upstream-derived `SpeedTellyComponent`, and emits `EngineFrame` values to a
callback. The component independently validates finite numeric observations, boolean state flags, consecutive ticks and exact 400-sample cadence. A protocol/tick/sample error stops the engine path fail-closed. The callback executes
on the transport worker thread and must marshal UI work to the UI thread.
This does not yet send movement or placement actions into Minecraft.
