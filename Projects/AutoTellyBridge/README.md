# Auto Telly Bridge

Windows desktop practice assistant with a dark/purple tabbed interface. It sends ordinary keyboard/mouse input only and does not access Minecraft memory or bypass anti-cheat.

## Direct Minecraft window connection

The Windows app now has a **CONNECT TO MINECRAFT** control. It enumerates visible Minecraft/LWJGL top-level windows, focuses the selected game window, and captures the actual client-area rectangle rather than blindly analyzing the whole primary monitor. Keyboard and mouse actions remain ordinary Windows desktop input and are sent only while Minecraft is the foreground window. The app does not inject code, read process memory, install a Minecraft mod, or require Fabric/Forge.

This is an external desktop connection, not a game-protocol or authoritative world-state connection. Screen analysis and F3 OCR remain best-effort observations; they cannot guarantee correct block placement or cross-version gameplay behavior. Start automation only in a private/offline world where it is permitted, and keep the Stop control available.

## Current capabilities

- Timed Telly practice sequence with configurable jump phase, mouse turn counts, downward aim adjustment, sprint, and placement burst.
- Bridge-length planner and configurable estimated progress/blocks per cycle.
- Screen-space edge candidate detection using Canny + Hough line geometry.
- Live multi-frame candidate persistence tracking and optical-flow motion warnings.
- Optional Minecraft Java F3 XYZ OCR tracking to estimate player vertical velocity.

## Calibrated edge-distance estimate

The MISC tab includes a two-point empirical calibration for a visible edge. In a private practice world, stand on the same level platform and keep the same resolution, FOV, camera pitch, and player view height. Measure the distance to the same clear edge in blocks, capture Point A, move to a second known distance, and capture Point B. Live tracking then interpolates an approximate distance while the edge remains inside the calibrated range. Calibration is saved in settings.

This is **not** geometric 3-D reconstruction and must not be treated as an exact safety measurement. It becomes invalid after changing FOV, pitch, resolution, platform elevation/shape, or viewing geometry. It does not automatically control movement or decide when to place a block.

## Edge/player tracking limitations

The edge detector ranks long, near-horizontal screen lines and tracks their persistence. It reports screen-space coordinates/offset, not world-space block coordinates. Textures, GUI overlays, shadows, slabs, stairs, camera angle, resource packs, and FOV can create false positives or hide edges.

The optional player tracker reads the XYZ line from Minecraft Java's F3 debug overlay. Enable F3 and install both the Python `pytesseract` package and the external Tesseract OCR application. The OCR is approximate and can fail at small GUI scales or unusual fonts. Vertical velocity is estimated from successive OCR samples; it is not a game-physics signal and may be noisy.

Optical flow can flag motion consistent with falling, but camera turns/pitch changes can look similar. A screen-space edge candidate plus F3 position does **not** provide a full 3-D map or exact distance from the player to the platform edge. The application does not yet autonomously calculate the edge's world coordinates, predict landing reliably, or verify successful block placement. No cross-version or in-game accuracy claim is made.

## Safe testing

Use a private creative/offline world where automation is explicitly permitted. Start on a wide platform, enable F3 if using XYZ tracking, keep Stop available, and validate edge detection manually before trusting any warning. The screen-space edge tracker remains diagnostic only. When F3 tracking is enabled, a sustained OCR-derived downward velocity triggers an emergency stop; this is a conservative failsafe, not a guaranteed fall detector.

## Build and tests

- Windows 10/11, Python 3.10+
- Build: `build_exe.bat`
- Tests: `python -m pip install -r requirements.txt pytest` then `python -m pytest -q`
- Optional F3 OCR also requires the Tesseract executable installed on Windows and available on PATH.
- GitHub Actions runs tests, compile-checks Python, and builds a Windows x64 EXE.

## World-coordinate distance and fall-state foundation

The `core/world_state.py` module parses Minecraft Java F3 XYZ/Facing text and calculates Euclidean or horizontal distance in actual world blocks between two coordinates. It also estimates sustained downward velocity from consecutive F3 samples; this is substantially more meaningful than screen optical flow, but it is still an OCR-derived estimate rather than a direct game-physics event. Keep F3 visible and use a stable sampling interval. Jumping, stairs, knockback, OCR mistakes, and lag can affect the result.

To measure distance to a specific destination/edge in true block coordinates, its world XYZ must also be known. The player XYZ alone cannot reveal the world coordinates of an arbitrary screen edge. The current desktop-only build does not yet read a block's world coordinate from a raycast.


## F3 target-based placement check (experimental)

The MISC tab now has an optional target placement verifier. With F3 enabled, aim at the support block face, enter an optional expected block ID (for example `minecraft:stone`), and press **Arm verifier from current F3 target**. The verifier predicts the adjacent coordinate from the F3 target face. After placing a block, keep the crosshair on the newly placed block; two consecutive OCR observations of a non-air targeted block at that exact coordinate are required before it reports `target_block_confirmed`.

This is stronger evidence than a click counter or inventory decrease, but it is still not equivalent to reading the game's authoritative world state. OCR errors, a moved crosshair, slabs/stairs, placement rules, and version-specific F3 layouts can prevent confirmation or cause a false reading. The verifier never triggers a placement click and never claims success when the target coordinate or block ID does not match. If the F3 layout does not expose a targeted block face/coordinate, the feature remains unavailable.

## Automatic placement verification status

Automatic placement is **not fully implemented**. The new optional verifier can confirm a target-block raycast after a manually initiated placement under the conditions above, but the automated Telly sequence still does not use this signal to decide when to place the next block. A right-click counter is not proof that a block was placed. A reliable cross-version verifier needs a trustworthy game-state signal (for example, selected-stack count change in Survival plus a stable target-block change check). Screen pixels alone can be ambiguous, and Creative mode does not decrement the stack. Do not treat click counts as placed blocks.

## Targeted block coordinates and placement evidence

The optional `core/targeting.py` adapter OCR-reads the F3 debug overlay to obtain the player's XYZ and, on layouts that expose it, the targeted block XYZ. It calculates player-to-block-center distance in world blocks. This is a true coordinate-space distance when both coordinates are read correctly, not a screen-space estimate. Minecraft versions/localizations differ; if OCR cannot identify the target line, the feature must report unavailable rather than guess.

The module also includes a conservative selected-stack evidence tracker. A one-item decrease after an action proves only that an item was consumed; it does **not** prove a block was placed at the intended coordinate. Therefore the software intentionally does not label this as verified placement. Reliable automatic confirmation requires reading the resulting world block state (for example, through a version-matched in-game companion integration or an allowed server/plugin API). Creative mode has no stack decrement signal.


## Speed Telly 1.7.13 mechanics reference

The uploaded `Speed-Telly-1.7.13-source.zip` was inspected. It is a Minecraft client mod, not a standalone Windows controller. Its upstream README identifies these supported builds:

- Fabric 1.21.11 (Fabric Loader 0.18.6, Fabric API 0.141.3+1.21.11, Java 21).
- Forge 1.8.9 (Forge 11.15.1.2318, Java 8).

Its gameplay controls include B for the main speed-telly sequence, N for chained flats, V for a queued speed after a qualifying landing, and Right Shift for settings. It includes 4-block flat and speed patterns, a conditional 5-block flat opener, configurable landing offsets, and recovery/clutch behavior. See the source archive's README and WARNING before use.

### Ported into this Windows project

`core/speed_telly.py` ports the upstream attachment-face geometry for `flat4`, `speed5`, `flat_speed5`, and `recovery4`. It also adds a fail-closed placement state machine:
1. Two consecutive F3 observations must match the next planned support block coordinate and identify a non-air support block. If the F3 layout exposes the hit face, it must match the planned face. If it does not expose hit-face data, the user must explicitly enable the manual face-confirmation checkbox and visually verify the face; the app does not infer it.
2. The app re-reads the support target immediately before sending one right-click and refuses the click if the coordinate/available face no longer matches.
3. The next block is not unlocked until two observations match the predicted destination coordinate and a non-air block ID.

This is the geometry and sequencing foundation, not a full port of the original mod's movement controller. The upstream implementation uses Minecraft's in-process raycast, player velocity, collision shapes, actual interaction context, and post-use world block state. The Windows OCR controller does not have those authoritative game APIs. It therefore must not treat OCR as equivalent to the source mod's world-state confirmation, and it does not yet reproduce the source mod's adaptive camera/movement strokes or automatic segment chaining. The Utility tab includes a live guided Speed Telly workflow: connect the selected Minecraft window, enable F3 target tracking, select a pattern/direction, and press **START GUIDED SEQUENCE** while aiming at the starting ledge block. Keep the Minecraft client area unobstructed by the controller window (placing both windows side-by-side is recommended). The app polls the F3 targeted-block coordinate/face and reports when the planned support block is aimed at; two matching observations are required. Some vanilla F3 layouts do not expose the raycast hit face, so the MISC tab includes an explicit manual face-confirmation checkbox for those layouts. Press **PLACE ONE BLOCK / VERIFY** once: the app refocuses the connected Minecraft window, re-reads the target, and sends exactly one right-click only if the support face still matches. Then aim at the new block and press the same button again; two spaced F3 observations must match the predicted destination and a non-air block ID before the next support face is unlocked. **STOP GUIDED SEQUENCE** cancels the workflow. This is guided, one-click-at-a-time automation—not unattended bridging: camera turns, player movement, jumps, landing prediction, and recovery remain manual. OCR can fail or misread and is not authoritative world-state access. The separate timed engine remains a legacy practice sequencer and is not the Speed Telly algorithm. The existing timed engine remains separate and must not be described as the full Speed Telly algorithm.

### Upstream attribution and license

The uploaded source identifies DanielAtias as original developer, GriGlow as playtester, and aliaggah as security guardian. The original project is GPL-3.0-only. Its copyright, attribution, and license notices must be retained for any redistribution of upstream source or derivative code. The Python geometry/state-machine port is identified as an adaptation; it is not presented as the original Speed Telly source. See `THIRD_PARTY_NOTICES.md`.



## Smooth camera comfort motion

The external autopilot now uses `core/camera_motion.py` for deterministic quintic camera interpolation. The curve eases in and out with zero endpoint velocity and acceleration, and the generated integer mouse deltas add up exactly to the requested camera movement. This is intended to reduce abrupt camera motion and improve control comfort. It does not simulate a human operator, randomize inputs, or conceal automation from anti-cheat.

Yaw turns and pitch adjustments now use separate deterministic, bounded camera curves. Landing progression uses a dedicated recovery monitor that requires descent followed by sustained stable F3 coordinates. Invalid OCR, duplicate/out-of-order samples, and stale sampling gaps now clear the previous descent evidence as well as the stability window, so old fall data cannot be reused to infer a later landing; this remains heuristic and stops on missing evidence. They preserve exact total mouse displacement and are intended for smoother control only; they do not imitate a human or conceal automation. The exact upstream-to-project feature boundary is documented in `docs/SPEED_TELLY_PORT_AUDIT.md`. In particular, the upstream adaptive movement/recovery solver and its live Minecraft raycast/world-state dependencies are not fully integrated into this external Windows controller.

## Experimental calibrated external autopilot (landing-gated)

The AUTO CLICKER tab includes **START CALIBRATED AUTOPILOT (EXPERIMENTAL)**. The external controller now runs explicit phases using ordinary Windows input: sprint/jump, calibrated 180-degree camera turn, downward camera aim, a limited placement burst while moving backward, camera pitch/yaw restoration, then a landing gate. The turn and pitch are calibrated mouse counts, not visual 3-D camera tracking.

Before movement, the app requires the selected Minecraft window, both private-world/direction confirmations, a visible F3 overlay, and a successful F3 XYZ OCR preflight. During movement it samples F3 coordinates. Repeated rapid descent triggers one bounded emergency clutch attempt (up to 12 right-clicks), then stops. After each burst, the next cycle remains locked until downward motion has been observed and multiple near-stationary F3 Y samples suggest a landing. A quiet jump apex is not accepted as a landing. If descent continues without a stable landing, the pilot makes at most one bounded clutch attempt and stops. OCR failure or loss of Minecraft focus releases all held input and stops the controller. Keep a solid block selected for the clutch attempt.

**Important limitations:** this remains an external calibrated controller, not a faithful autonomous port of Speed Telly 1.7.13. It does not read authoritative game physics, know the exact block under the crosshair, verify each placed block, or infer the platform edge's full 3-D position. OCR can miss or misread motion; the landing gate is a conservative estimate, not proof of ground contact. The clutch can fail due to timing, pitch calibration, reach, inventory, server latency, or Minecraft version. Calibrate in a creative test world on a large platform first. The guided Speed Telly workflow remains the safer one-block-at-a-time path for coordinate/face checks.


## Edge-aware supervised Telly planning

The live edge monitor can now feed a calibrated screen-space distance estimate into the Telly plan assessment. The distance is accepted only after at least three stable edge-tracking frames; loss of stability, a large estimate jump, a stale sample gap, or an invalid value resets the sample window. The planner combines the configured bridge length, segment length, blocks per turn, and fall-window setting with that estimate and reports one of four advisory states: `MANUAL_CHECK` (no validated estimate), `STOP_AND_CHECK` (estimated edge is inside the configured fall window), `CAUTION` (approaching that window), or `PLAN_ONLY` (outside the window). This output never authorizes movement or placement and does not control the input engine. It is a conservative practice aid only: screen-space calibration can drift with FOV, camera pitch, resolution, terrain, and edge selection, and is not authoritative 3-D Minecraft geometry.

## Authoritative local game-state integration (first stage)

A read-only loopback telemetry client is now available in `core/game_bridge.py`.
It accepts versioned snapshots from a future Minecraft companion adapter:
player coordinates, velocity, grounded state, crosshair block/face, and world
tick/dimension. The client rejects non-loopback hosts, malformed payloads, and
unsupported protocol versions. It does not send gameplay commands.

Protocol contract and companion requirements:
`docs/LOCAL_GAME_BRIDGE_PROTOCOL.md`.

**Status:** the Windows-side protocol client and validation tests are added.
The matching Fabric/Forge companion adapter has not yet been implemented, so
this does not yet provide automatic target detection in a live game. Until
that adapter is installed and validated, the existing F3-guided workflow
remains the active path.
