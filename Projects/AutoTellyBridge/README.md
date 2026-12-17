# Auto Telly Bridge

Windows external-input controller prototype for Minecraft Java. It sends ordinary keyboard and mouse events; it does not inject into the game process, read game memory, or bypass anti-cheat systems.

## Current status

This is a **timed input prototype with an experimental, read-only screenshot observer**, not an autonomous Telly Bridge solver. It can hold forward/sprint, sweep the camera, and send right-clicks at configured intervals. The counter reports clicks sent, not confirmed block placements.

The controller does **not** yet reliably identify block faces, determine player orientation, track a user-selected destination, verify successful block placement, or adapt movement to game state. Therefore it cannot safely complete a bridge autonomously or guarantee success. It must not start moving based on the current edge heuristic.

## Experimental vision observer

Press **Analyze Minecraft screen** while Minecraft is the foreground window. The app captures the primary display and reports a possible near-horizontal edge candidate. The heuristic strength is not a probability and does not establish that the line is a platform edge. No screenshot is uploaded or stored by this feature.

The image-analysis function is separated from capture and has automated tests using synthetic frames. These tests validate basic image-processing behavior only; they do not validate real Minecraft gameplay.

## Build and test

- Windows 10/11
- Python 3.10+
- Run `build_exe.bat` to build locally.
- Run `python -m pip install -r requirements.txt pytest` then `python -m pytest -q` to run tests.

GitHub Actions runs unit tests, Python compile checks, and creates a Windows x64 executable artifact.

## Controls

- F7: Start/resume
- F8: Pause
- F9: Emergency stop

Settings are stored in the user's AppData directory. Use only in offline worlds or private environments where automation is explicitly permitted.
