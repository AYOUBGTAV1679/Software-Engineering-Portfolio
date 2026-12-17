# Minecraft Adapter Gap Analysis

This document records a source-level review of the upstream Forge 1.8.9 implementation. It is an engineering boundary document, not a claim that these client classes have been ported.

## Reviewed upstream classes

Source repository: https://github.com/DanielAtiasYT/speed-telly
License: GPL-3.0-only. Preserve the upstream copyright notices and license when distributing derivative work.

| Upstream class | Responsibility observed in source | Required Minecraft-side inputs | Current desktop app status |
|---|---|---|---|
| `SprintBridge` | Owns the bridge cycle, client tick/render sampling, key state, placement lifecycle, and orchestration of the planner and recovery strokes. | Client player/world objects, tick and render callbacks, key bindings, live camera state, inventory/use state, confirmed block changes. | Not ported. The Windows controller has no equivalent authoritative event source. |
| `OpeningLedge` | Finds the launch footing and exposed ledge, samples support surfaces, handles partial blocks/carpets/slabs, predicts takeoff and landing geometry. | World block states, support queries, collision shapes, player bounding box, velocity, movement attributes, jump effects. | Screen edge tracking is only approximate and cannot replace it. |
| `BridgeAim` | Enumerates intended faces for normal/speed/recovery patterns and selects a pitch by raycasting candidate hit points; verifies the actual vanilla crosshair hit. | Block positions, facing, eye position, interaction range, world raycast and actual crosshair result. | Not ported; OCR cannot prove the hit face or target block. |
| `FlatStrokePlanner` | Simulates a multi-tick placement stroke, predicts player movement/collisions, support availability, target-face contact windows, and click timing. | Exact player velocity and bounding box, movement physics, collision/support state, target block geometry, raycast/contact windows. | Not ported. A timed CPS sequence is not equivalent. |
| `FlatBridge` | Predicts travel distance, time-to-floor, overshoot, landing cost, and sprint-strafe corrections for chained rows. | Live position/velocity, grounded state, world support and collision geometry. | Not ported. |
| `FinishStroke` | Samples a smooth camera return/finish path at render frequency while preserving endpoint and tangent continuity. | High-frequency render callback and direct camera yaw/pitch control. | The pure interpolation concept exists in the source-derived math layer, but there is no render-frequency game callback or verified camera application. |
| `Box` | Wraps axis-aligned collision boxes and ray-intersection helpers. | Minecraft collision boxes and ray-hit primitives. | Not ported; a generic screen rectangle is not a collision box. |
| `SpeedFinish` / `ClutchFinish` | Coordinates landing/recovery planning and finish-view transitions. | Player/world state, confirmed support, camera state, and tick/render synchronization. | Not ported. |

## Why the desktop-only constraint blocks parity

The source is not merely a sequence of key presses. Its planner repeatedly reads live Minecraft state and uses the game's own collision and raycast results. In particular, the source's placement flow distinguishes the intended face from the actual crosshair hit and tracks whether a placement really became support.

A Windows process limited to screenshots, OCR, and ordinary keyboard/mouse events cannot reliably reconstruct:
- the full three-dimensional player velocity and collision-resolved bounding box;
- exact block collision shapes and support surfaces;
- the game's authoritative raycast target and face;
- the tick in which a placement becomes a real support block;
- the render-sampled camera path and tick-aligned input timing.

F3 text and visual edge detection may provide estimates, but they cannot be treated as authoritative replacements. Implementing a fake adapter around those estimates would create false confidence and is explicitly not considered a completed port.

## Version implications

The upstream repository has separate Minecraft implementations (including Forge 1.8.9 and a newer Fabric implementation). Their client APIs and lifecycle hooks are version-specific. A single adapter cannot be assumed to work across arbitrary Minecraft Java versions. The portable math core can be shared, while each supported game version needs its own verified adapter and compatibility tests.

## Architecture decision

Keep the target architecture:
1. One shared upstream-derived movement, jump, camera, and recovery core.
2. Separate Normal Telly and Speed Telly placement policies.
3. Version-specific game adapters only where a permitted integration surface exists.
4. Explicit capability reporting: a version without authoritative observations must be marked unsupported for parity, not silently downgraded to OCR guesses.

The six existing pure-core ports remain source-only and excluded from the current Windows executable until integration and GPL distribution review are complete. This document does not claim that the Minecraft adapter exists.
