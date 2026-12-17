# Auto Telly Bridge

Windows external-input controller with a compact dark/purple tabbed UI and a configurable Telly practice planner. It sends ordinary desktop keyboard/mouse events; it does not inject into Minecraft, read game memory, or bypass anti-cheat systems.

## UI and controls

- Three tabs inspired by the supplied reference: **Auto Clicker**, **Utility**, and **Misc**.
- Start (F7), Pause (F8), and Stop (F9).
- Configurable click rate up to 20 CPS, camera movement amount, sprint toggle, bridge length, fall/air-window planning value, horizontal progress per Telly cycle, and blocks placed per turn.
- Settings persist in AppData.
- Screen analysis remains a read-only experimental diagnostic.

## Telly mechanics research

Telly bridging is not simply continuous right-clicking while walking. Descriptions commonly define a cycle as sprint-jumping forward, turning back in mid-air, placing blocks beneath/behind the player, then turning forward again before landing and repeating. The exact number varies with the player's jump, aim, clicking rate, and whether it is normal or speed Telly.

For an initial **practice estimate**, the planner defaults to:
- 6 horizontal blocks of progress per cycle.
- 3 blocks placed during each placement turn.
- A configurable fall/air-window value, default 2 blocks.

These are adjustable starting assumptions, **not universal Telly constants**. Some community guides describe normal Telly segments around 6–7 blocks, while speed-Telly descriptions use shorter 3–4 block segments and an incline. Reports also differ on required CPS: some guides cite 20+ CPS, while community accounts report lower values depending on method and execution. The app therefore exposes the values rather than pretending one fixed number works for every player or server.

The planner estimates:
- cycles = ceiling(bridge length / horizontal progress per cycle)
- planned blocks = cycles × blocks placed per turn

This is a rough inventory/practice estimate. It does not calculate exact game physics, detect actual falling distance, confirm successful block placement, or drive the camera through the real 180-degree Telly sequence.

## Current implementation status — important

The Start button still runs the legacy timed input prototype (forward/sprint, configured click cadence, optional small camera sweep). It **does not yet perform a genuine Telly cycle**: there is no calibrated 180-degree turn, no reliable player/edge tracking, no live fall-distance measurement, and no per-block placement verification. The fall/air-window field is currently a planning value only, not an automatic fall trigger. Do not treat the app as an autonomous bridge solver or use it in competitive multiplayer.

A complete autonomous solver requires robust scene understanding, player/camera calibration, world-space destination tracking, a validated movement/turn/placement state machine, placement feedback, and repeated in-game tests across versions/resolutions.

## Build and test

- Windows 10/11, Python 3.10+
- Local build: run `build_exe.bat`.
- Tests: `python -m pip install -r requirements.txt pytest` then `python -m pytest -q`.
- GitHub Actions runs tests, compile checks, and builds a Windows x64 EXE artifact.

## References

- Minecraft Wiki, bridging methods: https://minecraft.wiki/w/Tutorial%3ABridging
- Badlion, speed-bridging guide and Telly description: https://www.badlion.net/minecraft-blog/how-speed-bridge-minecraft
- Hypixel community guide, Telly cycle and normal/speed Telly distinctions: https://hypixel.net/threads/guide-bridging-techniques.5680251/

Use only in offline/private environments where automation is explicitly permitted.
