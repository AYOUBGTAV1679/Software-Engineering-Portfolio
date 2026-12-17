# Auto Telly Bridge

Windows external-input controller and guided session tracker for Minecraft Java. It sends ordinary keyboard and mouse events; it does not inject into the game process, read game memory, or bypass anti-cheat systems.

## Current capabilities

- Windows desktop controls with F7 start/resume, F8 pause, and F9 emergency stop.
- Configurable timed forward/sprint input, camera sweep, and right-click interval.
- Experimental, read-only screenshot analysis for near-horizontal line candidates.
- Destination-length tracker for a manually supervised bridge session.
- Session calibration requires explicit confirmation of forward direction and a world where automation is permitted.
- Guided workflow requires a user to inspect/confirm the edge and separately confirm each placed block.
- Settings persist in the user's AppData directory.

## Important limitation

This is **not an autonomous Telly Bridge solver**. The screenshot detector does not reliably identify Minecraft block faces, determine player orientation, estimate world coordinates, track a destination in 3D, or verify block placement. The guided tracker records user confirmations; it does not independently verify the game state. The timed input controller is separate and must not be treated as vision-guided.

Do not rely on the current edge heuristic to move or place blocks. A genuine autonomous solver still needs a validated Minecraft scene-understanding model, calibrated camera/player geometry, world-space target tracking, reliable placement feedback, and extensive in-game testing across supported versions and resolutions.

## Experimental vision observer

Press **Analyze Minecraft screen** while Minecraft is the foreground window. The app captures the primary display and reports a possible near-horizontal edge candidate. The heuristic strength is not a probability and does not establish that the line is a platform edge. No screenshot is uploaded or stored by this feature.

The image-analysis function is separated from capture and has automated tests using synthetic frames. These tests validate basic image-processing behavior only; they do not validate real Minecraft gameplay.

## Guided destination workflow

1. Set the target length in blocks.
2. Confirm the forward direction and that the test world permits automation.
3. Press **Calibrate**.
4. Press **Check edge** and inspect the Minecraft scene yourself.
5. Use **Confirm edge / block** to record the edge confirmation, manually place one block, then press it again to record the placement.
6. Repeat until the target count is reached. Use **Abort** or F9 to stop.

The guided tracker does not send placement input. This avoids treating an uncertain visual line as a safe placement instruction.

## Build and test

- Windows 10/11
- Python 3.10+
- Run `build_exe.bat` to build locally.
- Run `python -m pip install -r requirements.txt pytest` then `python -m pytest -q` to run tests.

GitHub Actions runs unit tests, Python compile checks, and creates a Windows x64 executable artifact.

## Controls

- F7: Start/resume timed input controller
- F8: Pause
- F9: Emergency stop

Use only in offline worlds or private environments where automation is explicitly permitted.
