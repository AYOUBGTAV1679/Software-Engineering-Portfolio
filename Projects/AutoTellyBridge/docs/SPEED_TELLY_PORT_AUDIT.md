# Speed Telly 1.7.13 — external-controller port audit

This audit is based on the uploaded source archive. The source is a Minecraft client mod, not a standalone Windows controller.

## Deterministic camera work added

The external controller now has distinct deterministic camera curve profiles in `core/camera_motion.py`:
- **Turn curve:** bounded time-warped quintic progression for yaw turns.
- **Pitch curve:** separate bounded approach progression for vertical camera movement.
- Both preserve exact requested total mouse displacement, monotonic progress, and fixed endpoints.
- The autopilot selects the turn curve for yaw-only moves and the pitch curve for pitch-only moves.
- No random aim offsets, randomized click cadence, or anti-cheat concealment are included.

These are independently implemented comfort trajectories inspired by the broad trajectory-shaping concepts in upstream `TurnPath`, `SpeedPitch`, and `FlatLine`; they are not a line-for-line port and do not reproduce the source's adaptive state-coupled solver.

## Source-to-project boundary

| Upstream area | External project status |
| --- | --- |
| Placement patterns and support faces | Limited geometry/state-machine adaptation in `core/speed_telly.py`. |
| TurnPath / SpeedPitch / FlatLine | Deterministic yaw and pitch comfort curves added; no game-tick sampling or adaptive velocity carry-over. |
| BridgeCycle / SprintBridge movement | Not faithfully portable without authoritative player velocity, grounded state, and client tick timing. |
| ClickCadence / AimRandom | Excluded; no randomized input concealment. |
| Finish / Clutch / LandingPreview | Existing F3 OCR landing estimate remains heuristic, not equivalent to collision-aware game logic. |
| Raycast / block state / collision boxes | Not available to this Windows-only process. |

## Recovery and cycle gating\n\nA dedicated `RecoveryMonitor` now requires a downward trend followed by multiple stable F3 Y samples over a minimum duration before the next cycle can unlock. Invalid OCR values and stale sampling gaps reset the evidence. This is still a coordinate trend, not proof of grounded state or collision resolution. If the landing trend is not confirmed, the pilot stops instead of beginning another cycle.\n\n## Important limitations

The external process cannot observe the original mod's authoritative player velocity, collision boxes, raycast hit results, interaction context, or resulting world block state. F3 OCR and screenshots cannot replace those APIs. The curves improve movement continuity only; they do not make placement, bridging, landing, or recovery reliable across Minecraft versions.

Normal Telly remains separate. Speed Telly remains a guided workflow with explicit placement confirmation. No memory reading, code injection, hidden companion mod, or anti-cheat bypass is introduced.

## Validation

Unit tests cover curve endpoints, monotonicity, determinism, bounded bias, exact accumulated mouse displacement, and existing interpolation behavior. A passing CI build does not constitute in-game validation.
