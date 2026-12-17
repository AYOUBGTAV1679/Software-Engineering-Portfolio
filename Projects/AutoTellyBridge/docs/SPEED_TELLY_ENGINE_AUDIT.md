# Speed Telly 1.7.13 — source audit and integration boundary

Audit date: 2026-12-17  
Upstream: https://github.com/DanielAtiasYT/speed-telly  
Audited release: v1.7.13

## What the original implementation actually depends on

The upstream project is not a timed macro. Its Minecraft-side controller samples live game state and coordinates movement, camera motion, block contacts, and landing/rebound decisions.

Relevant Fabric source areas:

- `src/main/java/dev/sprintbridge/client/SprintBridge.java`: client-tick/render orchestration, live player state, key handling, camera updates, block-use scheduling, and placement lifecycle.
- `FlatStrokePlanner.java`: predicts movement and candidate block-face contact windows using player velocity, eye position, world raycasts, collision/support checks, and per-tick timing.
- `FlatBridge.java`: projects landing and overshoot using live velocity and player/world geometry.
- `OpeningLedge.java`: detects the upcoming ledge and predicts launch/landing using world collision shapes and player movement.
- `BridgeAim.java`: computes actual block-face raycasts and valid placement faces.
- `SpeedFinish.java` and `FinishStroke.java`: plan finish/recovery camera and placement strokes using the observed player state.
- `src/core/java/dev/sprintbridge/core/`: platform-independent timing/state/math helpers, including `BridgeCycle`, `ClickCadence`, `FlatLine`, `SpeedPitch`, `TurnKeys`, and `TurnPath`.

The pure core is reusable, but it is not the whole algorithm. A Python source port of BridgeCycle, ClickCadence, SpeedPitch, TurnKeys, TurnPath, and FlatLine now exists under `core/`, with unit tests. These modules are source-only, excluded from the Windows EXE, and not yet connected to a controller. The Minecraft adapter supplies the authoritative inputs and applies outputs at game-tick/render precision.

## Required data that a faithful external-only port would still need

The original controller reads or computes, inside Minecraft:

1. Player XYZ and full velocity vector, not just a noisy screen-space motion estimate.
2. Grounded state, sprint state, jump impulse, and exact tick transitions.
3. Player bounding box and collision-adjusted movement.
4. World block states, collision shapes, supporting block, and overhead obstruction.
5. The actual crosshair raycast result: target block, face, and reach.
6. Placement outcome and the exact tick at which support becomes available.
7. Camera yaw/pitch at render-sample resolution (the core uses 400 samples per game tick).

A desktop-only controller using screenshots, OCR, and ordinary keyboard/mouse input cannot obtain all of these authoritatively. F3 OCR can estimate coordinates, but it does not expose the complete velocity vector, collision result, block shape, or confirmed placement state. Screen-flow is not a substitute for those values.

## Integration decision

The requested architecture remains:

- One shared Speed Telly movement/jump/camera/recovery engine.
- Normal Telly and Speed Telly retain separate block-placement and speed/contact policies.
- No third experimental timed movement engine.
- Windows application remains the primary user interface.
- No Minecraft-side mod is assumed available in the user's cracked Lunar Client setup.

The first three requirements can be implemented faithfully only if the shared controller receives the live game state and can apply tick-accurate camera/input actions. The current Lunar Client constraint prevents installing the upstream mod-side adapter. Therefore the current external-only implementation must not be described as equivalent to Speed Telly 1.7.13.

## Supported upstream targets and license

The upstream v1.7.13 README lists:
- Fabric: Minecraft 1.21.11, Fabric Loader 0.18.6, Fabric API 0.141.3+1.21.11, Java 21.
- Forge: Minecraft 1.8.9, Forge 11.15.1.2318, Java 8.

The upstream code is GPL-3.0-only. Any redistributed derivative or port must preserve the original copyright/author notices, include the GPL license, identify modifications, and comply with GPL source-distribution requirements. Do not remove DanielAtias's attribution.

## Current project status after this audit

The desktop vision tracker has temporal edge association, but it remains a screen-space observer. The selected pure-core classes have been ported, but the current Windows application does not call them. The timed Python engine is not the upstream Speed Telly engine. The key-forwarding bridge only controls an installed original mod; it does not reproduce the mod internally.

No live Lunar Client gameplay test has been performed. No claim of original-mod parity, verified block placement, or safe recovery is made.
