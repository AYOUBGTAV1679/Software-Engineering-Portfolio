# Auto Telly Bridge

Windows desktop application with a dark/purple tabbed interface and a **calibrated, timed Telly practice sequence**. It uses ordinary Windows keyboard/mouse input only; it does not inject into Minecraft, inspect game memory, or bypass anti-cheat.

## Controls

- **AUTO CLICKER:** Start (F7), Pause (F8), Stop (F9), click cadence (up to 20 CPS), sprint toggle, turn calibration, downward aim adjustment, jump-phase duration, and blocks per placement burst.
- **UTILITY:** horizontal bridge distance, expected horizontal progress per cycle, blocks placed per cycle, and a fall/air-window planning value.
- **MISC:** foreground-window check, experimental read-only screen edge hint, safety confirmations, and settings.
- Settings are saved under the current user's AppData folder.

## Telly sequence

The sequence follows the commonly described normal-Telly pattern: sprint-jump forward, turn approximately 180 degrees in mid-air, move backward while placing a short burst beneath/behind the player, then turn forward again before chaining the next jump. The app exposes timing and mouse-count calibration because mouse sensitivity, raw-input settings, FOV, game version, frame rate, and player timing vary.

Research references describe normal Telly cycles as roughly 6–7 horizontal blocks, with speed-Telly using shorter 3–4-block inclined segments. Guides also describe very high clicking rates (often 20+ CPS) and precise drag-click/aim timing. These are community practice ranges, not guaranteed constants. Sources:
- Minecraft Wiki bridging overview: https://minecraft.wiki/w/Tutorial%3ABridging
- Badlion Telly overview: https://www.badlion.net/minecraft-blog/how-speed-bridge-minecraft
- Hypixel community technique guide: https://hypixel.net/threads/guide-bridging-techniques.5680251/

## What the current automation does — and does not do

Start now executes a **timed Telly practice sequence**: sprint/jump phase → calibrated horizontal mouse turn → backward movement and placement burst → opposite mouse turn. It repeats for the number of cycles estimated from the requested bridge length.

It is **not yet a fully autonomous or guaranteed Telly solver**:
- The jump timing, turn distance, downward aim, and click burst must be calibrated for the user's mouse/game settings.
- Screen analysis detects geometric horizontal-line candidates only; it cannot identify a real block edge reliably.
- The app does not measure the player's true fall distance, understand the 3D world, detect the landing frame, or verify that each click placed a block.
- “Clicks sent” is not the same as confirmed blocks. A failed placement can still count in the displayed click counter.
- No in-game testing has been performed across Minecraft versions. Compatibility across all versions is not claimed.

Use a private creative/offline world where automation is explicitly permitted. Begin with a short bridge over a safe platform, keep the emergency Stop button available, and tune mouse counts in small increments. Stop immediately if the camera or player moves unexpectedly.

## Build and tests

- Windows 10/11, Python 3.10+
- Local build: run `build_exe.bat`.
- Tests: `python -m pip install -r requirements.txt pytest`, then `python -m pytest -q`.
- GitHub Actions tests, compile-checks, and builds the Windows x64 EXE artifact.
