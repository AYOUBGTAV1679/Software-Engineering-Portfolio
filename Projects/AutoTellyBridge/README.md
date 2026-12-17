# Telly Bridge — Windows Controller

A Windows desktop application with two selectable control modes. The application remains external to Minecraft; it does not inject code or read game memory.

## Modes

### 1. Normal Telly Bridge
Uses the project's built-in timed Telly practice controller and the existing bridge-length planner. Its movement timing and screen/OCR observations are experimental; they are not the original Speed Telly algorithm and do not guarantee placement or landing.

### 2. Speed Telly (original in-game mod)
Forwards the documented controls to the original Speed Telly 1.7.13 mod installed in Minecraft:
- Desktop actions (Start, Pause, Stop, Toggle Flats, Queue Speed) have editable shortcuts in **MISC → Configure key bindings**.
- The forwarded in-game mod keys (main **B**, chained flats **N**, queued speed **V**) can also be changed there to match the Minecraft Controls screen.
- Queue Speed sends its configured key once; the upstream mod documents it for use after a qualifying landing.

In this mode, the upstream Minecraft mod—not this Windows app—performs the actual camera movement, jumping, block placement, landing offsets, and recovery. The app is a desktop key-control bridge, not a Python reimplementation of the original algorithm. The desktop shortcut settings are saved locally in `%APPDATA%\\AutoTellyBridge\\settings.json` on Windows.

## Required Minecraft compatibility for Speed Telly 1.7.13

The supplied upstream source README lists only:
- Minecraft **1.21.11**, Fabric Loader 0.18.6, Fabric API 0.141.3+1.21.11, Java 21.
- Minecraft **1.8.9**, Forge 11.15.1.2318, Java 8.

The Speed Telly mode will not make the mod work on arbitrary Minecraft versions. The normal desktop mode can send standard Windows input, but its OCR/vision limitations still apply.

## Versioned Minecraft adapter contract

A strict protocol validator now lives in `core/game_adapter.py`, with its
requirements documented in `docs/GAME_ADAPTER_PROTOCOL.md`. It requires
authoritative player velocity/bounds, world collision shapes, raycast target,
placement outcome, and consecutive tick/sub-tick samples. Invalid or drifting
snapshots fail closed. This defines the integration boundary; it is **not**
a live Minecraft adapter, transport, or gameplay implementation. No adapter
currently feeds these snapshots to the controller.

## Local adapter transport

`core/adapter_transport.py` adds a bounded JSON-lines TCP transport bound
exclusively to `127.0.0.1`. Each session uses a fresh random token and allows
one authenticated producer. It validates every incoming snapshot through
`AdapterSession` and rejects malformed/stale data. An authenticated producer
disconnect or protocol failure stops the runtime and clears its last engine
frame, preventing stale movement output. The new `core/speed_telly_runtime.py`
connects validated snapshots to the upstream-derived Speed Telly component
and emits engine frames through a callback. This is a source-level runtime
path only: it still does not connect to Minecraft, produce snapshots, or
dispatch game inputs; the callback runs on the transport worker thread. It is
not exposed as a ready-to-use gameplay feature in the GUI.

## Added upstream Speed Telly component

The project now contains an additive integration component at
`core/speed_telly_component.py`. It composes the existing upstream-derived
`BridgeCycle`, `ClickCadence`, `SpeedPitch`, and `TurnKeys` primitives into
a tick-driven component and exposes an engine-frame contract. It is designed
to sit alongside the existing Normal Telly controller; placement policy and
contact rate remain configurable separately rather than replacing Normal
Telly's controller.

This is a source-level integration step, not yet a live gameplay integration.
The component validates observation types/finite numeric values and independently enforces consecutive ticks plus the exact 400-sample cadence; cadence drift or a tick gap stops it fail-closed. It requires authoritative game-tick observations.
No adapter currently supplies those observations from Lunar Client, and the
component is not wired to the GUI or Windows input dispatcher. It must not be
described as fully functional in-game or as placing blocks reliably until a
real supported game adapter and runtime tests exist.

## Upstream engine audit

The original Speed Telly 1.7.13 source has been inspected. Its movement and placement behavior depends on live Minecraft player velocity, grounded state, collision shapes, world raycasts, block state, and tick/render timing. Ports of selected platform-neutral primitives now exist in `core/upstream_speed_telly.py`, `core/turn_path.py`, and `core/flat_line.py`: BridgeCycle, ClickCadence, SpeedPitch, TurnKeys, TurnPath, and FlatLine. Unit tests cover core timing, path endpoints, angular progress, scheduled contact interpolation, and queued tick alignment. The Minecraft-side observations, collision/raycast data, and tick/render input dispatch are still not ported or connected. These modules remain excluded from the Windows executable.

The Windows-only controller does not currently reproduce that engine. The new Python classes are source-derived primitives only; they are not yet called by the controller and cannot operate without a game-state adapter. The timed Normal Telly sequence is not a substitute and must not be presented as equivalent. The source audit and exact integration requirements are documented in [docs/SPEED_TELLY_ENGINE_AUDIT.md](docs/SPEED_TELLY_ENGINE_AUDIT.md). The class-by-class review of the Forge 1.8.9 game adapter and the remaining authoritative-data requirements is in [docs/MINECRAFT_ADAPTER_GAP_ANALYSIS.md](docs/MINECRAFT_ADAPTER_GAP_ANALYSIS.md).

The target design remains one shared upstream-derived movement/jump/camera/recovery core with separate Normal Telly and Speed Telly placement policies. No third movement system is intended. A faithful implementation still needs a reliable way to obtain live game state and apply tick-accurate actions; screenshot/OCR estimates alone do not establish parity.

## Connection and safety

Use **CONNECT TO MINECRAFT** to select the game window. Inputs are sent only while Minecraft is foreground. The app requires the safety confirmations before starting. Use only in a private/offline world or another environment where automation is explicitly permitted. Keep Stop available.

The external application cannot authoritatively read Minecraft's world state. F3 OCR and screen analysis are approximate observations, not proof of successful placement, exact edge geometry, or safe landing. The temporal edge tracker now marks large discontinuity reacquisitions as untrusted and withholds its edge-action-safe/near-edge signal until a stable multi-frame track is re-established.

## Build and tests

- Windows 10/11, Python 3.10+
- Build: `build_exe.bat`
- Tests: `python -m pip install -r requirements.txt pytest` then `python -m pytest -q`
- Optional F3 OCR requires the Tesseract executable installed and available on PATH.
- GitHub Actions runs tests, compile checks, and builds a Windows x64 executable.

## Upstream source and license

See `THIRD_PARTY_NOTICES.md`. The upstream Speed Telly source is GPL-3.0-only and its original author notices must be preserved for redistributed derivatives.


## External-controller and anti-cheat boundaries

Being outside the Minecraft process does not guarantee invisibility or
anti-cheat safety. Some systems can inspect client processes, while servers
can independently analyze movement, camera rotation, jump timing, and block
placement patterns. The project does not hide itself or bypass anti-cheat.
Use automation only where the server rules explicitly permit it. See
[docs/EXTERNAL_CONTROLLER_AND_ANTI_CHEAT.md](docs/EXTERNAL_CONTROLLER_AND_ANTI_CHEAT.md).


## Offline adapter snapshot replay

`tools/snapshot_replay.py` replays newline-delimited JSON snapshots through the same strict `AdapterSession` validator and upstream-derived `SpeedTellyComponent` used by the runtime. It is intended for reviewing recordings from a future, permitted version-specific adapter before attempting a private-world integration test.

Run from this project directory:

```powershell
python -m tools.snapshot_replay path\to\recording.jsonl --game-version 1.8.9
```

Use `-` as the recording path to read JSONL from standard input. The tool stops at the first malformed snapshot, tick gap, or sample-cadence error and reports the source line. Its output contains calculated engine frames only: `actions_dispatched` is always false, and it never sends keyboard/mouse input or connects to Minecraft. Tests cover valid sequential replay, empty recordings, malformed JSON, tick gaps, and cadence drift.
