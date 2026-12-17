# Auto Telly Bridge

Windows external-input prototype for Minecraft Java. It sends ordinary keyboard and mouse events; it does not inject into the game process, read game memory, or bypass anti-cheat systems.

## Current status

This is a **timed input prototype**, not a complete Telly Bridge solver. It can hold forward/sprint, sweep the camera, and right-click at configured intervals. It does not detect the destination, recognize platform edges, validate block placement, or adapt its motion to game state. Do not describe it as a finished autonomous bridge system.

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
