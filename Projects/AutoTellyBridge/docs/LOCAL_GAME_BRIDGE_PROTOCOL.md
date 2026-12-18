# Local Minecraft telemetry bridge protocol (v1)

## Purpose

This is the first integration layer for moving Speed Telly's game-state
requirements into the Windows application. The Windows app remains the main
interface and continues to send ordinary desktop inputs. A version-matched,
user-installed Minecraft companion adapter publishes read-only game state to
the app over loopback TCP.

This interface is not an anti-cheat bypass. Use only in a private world or
environment where automation and companion mods are explicitly permitted.

## Transport

- Bind only to `127.0.0.1:38741` (never expose this port to a LAN/WAN).
- UTF-8 JSON Lines, one request and one response per TCP connection.
- Maximum response size: 64 KiB.
- Request: `{"protocol":1,"op":"snapshot"}\n`
- Response must end with a newline.

## Response shape

```json
{
  "protocol": 1,
  "game_version": "1.21.11",
  "player": {
    "x": 10.25, "y": 64.0, "z": -3.5,
    "yaw": 90.0, "pitch": 72.0,
    "grounded": true,
    "sprinting": true,
    "velocity": [0.0, 0.0, 0.0]
  },
  "target": {
    "x": 11, "y": 63, "z": -4,
    "face": "west",
    "hit": [11.0, 63.4, -3.7],
    "block_id": "minecraft:stone",
    "replaceable": false
  },
  "world": {
    "dimension": "minecraft:overworld",
    "player_on_ground": true,
    "tick": 123456
  }
}
```

When the crosshair hits air or no block, `target` is `null`. Coordinates
must be numeric world coordinates; `grounded` must be a real boolean.
Velocity is in blocks per game tick and uses [x,y,z] order.

## Required companion-side APIs

A version-specific Fabric/Forge adapter must obtain data from the live client:
player position/velocity/yaw/pitch/on-ground/sprinting, current crosshair
block hit result (block position, face and hit vector), world dimension/tick,
and the hit block's identifier/replaceability. It must publish snapshots only;
it must not perform placements or synthesize input.

## Safety and compatibility

- The Windows client rejects non-loopback hosts and malformed/stale data.
- No commands for movement, clicking, placement, or anti-cheat manipulation
  are part of protocol v1.
- The companion adapter must be built separately for each supported Minecraft
  loader/version. A protocol connection alone does not prove placement success.
- Until a matching companion is installed and tested in-game, the app must
  keep its existing guided/manual workflow and must not claim automatic target
  detection or authoritative landing verification.
