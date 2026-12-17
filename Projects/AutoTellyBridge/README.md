# Auto Telly Bridge

Windows external-input controller prototype for Minecraft Java. It sends ordinary keyboard and mouse events; it does not inject into the game process, read game memory, or bypass anti-cheat systems.

## Current status

This is a **timed input prototype with an experimental, read-only screenshot observer**, not an autonomous Telly Bridge solver. It can hold forward/sprint, sweep the camera, and send right-clicks at configured intervals. The counter reports clicks sent, not confirmed block placements.

The controller does **not** detect the destination, recognize platform edges, verify block placement, or adapt movement to the game state. It cannot guarantee a successful bridge. Do not describe it as a finished autonomous bridge system.

## Experimental vision observer

Press **Analyze Minecraft screen** while Minecraft is the foreground window. The app captures the primary display and reports a possible edge candidate and its heuristic strength. This is diagnostic only; inspect the scene yourself. No screenshot is uploaded or stored by this feature.

Dependencies are installed from `requirements.txt` during the Windows build.

## Fixes in v0.2

- Resume now restores the forward/sprint key state after Pause.
- Minecraft window discovery searches visible top-level windows instead of requiring a previously cached game window.
- Losing game focus stops the input loop and releases held inputs.
- UI wording distinguishes sent clicks from successfully placed blocks.

Use only in offline worlds or private environments where automation is explicitly permitted.

## Build locally

- Windows 10/11
- Python 3.10+
- Run `build_exe.bat`

The executable is produced at `dist/AutoTellyBridge.exe`.

## Controls

- F7: Start/resume
- F8: Pause
- F9: Emergency stop

Settings are stored in the user's AppData directory.
