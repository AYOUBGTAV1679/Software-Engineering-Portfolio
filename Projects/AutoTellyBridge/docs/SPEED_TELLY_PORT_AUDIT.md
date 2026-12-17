# Speed Telly 1.7.13 — external-controller port audit

This audit is based on the uploaded `Speed-Telly-1.7.13-source.zip`, not on assumptions about the mod.

## What the source actually is

The archive contains two Minecraft client implementations:
- Fabric source for Minecraft 1.21.11, using Java 21.
- Forge source for Minecraft 1.8.9, using Java 8.

The upstream README describes a client mod that performs jump, camera turns and block placement while its gameplay key is held. The source relies on live Minecraft client objects, player/world state, raycasts, collision geometry and the client tick/render loop. It is not a standalone Windows application.

## Port status

| Upstream area | Source evidence | External project status |
| --- | --- | --- |
| Placement-face geometry and patterns | `BridgeAim`, `FlatBridge`, `FlatStrokePlanner`, `OpeningLedge` | A limited pattern/face geometry adaptation exists in `core/speed_telly.py`. It is not a full planner port. |
| Camera trajectory | `TurnPath`, `SpeedPitch`, `FlatLine` | The Windows controller now has deterministic quintic smooth interpolation in `core/camera_motion.py`. This is a comfort-oriented camera movement primitive, **not** a port of the adaptive, state-coupled upstream trajectory engine. |
| Player movement and jump phases | `SprintBridge`, `MovementKeys`, `BridgeCycle` | Not faithfully portable to an external process without authoritative player velocity, tick timing and movement state. Existing timed input is only a separate experimental sequencer. |
| Placement cadence | `ClickCadence`, `UseClick` | Not ported. The upstream cadence includes randomized intervals; this project does not reproduce randomized input intended to disguise automation. |
| Aim variation | Forge `AimRandom` and aim/planner call sites | Not ported. Randomized aim/input intended to imitate a human or avoid anti-cheat detection is deliberately excluded. |
| Landing and recovery | `SpeedFinish`, `FinishStroke`, `ClutchFinish`, `LandingPreview` | Only a conservative F3 OCR descent/landing estimate and one bounded emergency attempt exist. They are not equivalent to the source's collision-aware recovery solver. |
| Live world interaction | Minecraft raycast, `BlockHitResult`, block states, player bounding boxes and interaction context in `SprintBridge` | Not available to the Windows-only process. F3 OCR is not a substitute for these APIs. |

## Camera motion added in this update

`core/camera_motion.py` provides a deterministic quintic smoothstep curve:
- Starts and ends with zero velocity and acceleration.
- Produces monotonic interpolation between the requested camera offsets.
- Splits the total movement into integer mouse deltas whose sum exactly matches the requested offset.
- Has bounded step counts and finite-value validation.
- Uses no random offsets, randomized pauses, or randomized click timing.

The external autopilot uses this primitive for camera comfort. It is not described as human-input simulation and must not be used or marketed as anti-cheat concealment.

## Why the full mod cannot be claimed as integrated

The upstream mod makes decisions from in-process Minecraft state: actual player velocity, tick/render timing, raycast hit results, collision boxes, placement context and resulting block states. The Windows controller sees rendered pixels and optional F3 OCR and sends ordinary desktop input. Those sources do not expose the same information, so copying upstream timings into the desktop app would not recreate its algorithm or make it reliable across Minecraft versions.

A faithful full port would require a permitted, version-matched source of authoritative game state. Without that, the app must remain explicit about unavailable state and stop rather than guess.

## Preserved constraints

- Normal Telly remains separate and is not removed.
- Speed Telly geometry/guided workflow remains separate from the legacy timed sequencer.
- No memory reading, code injection, hidden helper mod, or anti-cheat bypass is introduced.
- Preserve upstream attribution and GPL-3.0-only notices for any derivative redistribution.

## Validation still required

Run the repository's full pytest suite and Windows x64 build in GitHub Actions. Camera interpolation unit tests cover endpoint behavior, monotonicity, finite values, bounded steps and exact accumulated mouse displacement. This does not validate in-game placement, jump physics, landing or compatibility with every Minecraft client.
