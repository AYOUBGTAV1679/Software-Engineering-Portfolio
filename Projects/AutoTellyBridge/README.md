# Telly Bridge — Windows Controller

A Windows desktop application with two selectable control modes. The application remains external to Minecraft; it does not inject code or read game memory.

## Modes

### 1. Normal Telly Bridge
Uses the project's built-in timed Telly practice controller and the existing bridge-length planner. Its movement timing and screen/OCR observations are experimental; they are not the original Speed Telly algorithm and do not guarantee placement or landing.

### 2. Speed Telly (original in-game mod)
Forwards the documented controls to the original Speed Telly 1.7.13 mod installed in Minecraft:
- **Start (F7):** holds the mod's main **B** key while the selected mode is active.
- **Toggle chained flats (N):** holds/releases **N**.
- **Queue speed (V):** taps **V** once. The upstream mod documents this for use after a qualifying landing.
- **Pause (F8) / Stop (F9):** releases held keys. Stop also stops the normal controller.

In this mode, the upstream Minecraft mod—not this Windows app—performs the actual camera movement, jumping, block placement, landing offsets, and recovery. The app is a desktop key-control bridge, not a Python reimplementation of the original algorithm. Configure the mod's key bindings to B/N/V if you changed them.

## Required Minecraft compatibility for Speed Telly 1.7.13

The supplied upstream source README lists only:
- Minecraft **1.21.11**, Fabric Loader 0.18.6, Fabric API 0.141.3+1.21.11, Java 21.
- Minecraft **1.8.9**, Forge 11.15.1.2318, Java 8.

The Speed Telly mode will not make the mod work on arbitrary Minecraft versions. The normal desktop mode can send standard Windows input, but its OCR/vision limitations still apply.

## Connection and safety

Use **CONNECT TO MINECRAFT** to select the game window. Inputs are sent only while Minecraft is foreground. The app requires the safety confirmations before starting. Use only in a private/offline world or another environment where automation is explicitly permitted. Keep Stop available.

The external application cannot authoritatively read Minecraft's world state. F3 OCR and screen analysis are approximate observations, not proof of successful placement, exact edge geometry, or safe landing.

## Build and tests

- Windows 10/11, Python 3.10+
- Build: `build_exe.bat`
- Tests: `python -m pip install -r requirements.txt pytest` then `python -m pytest -q`
- Optional F3 OCR requires the Tesseract executable installed and available on PATH.
- GitHub Actions runs tests, compile checks, and builds a Windows x64 executable.

## Upstream source and license

See `THIRD_PARTY_NOTICES.md`. The upstream Speed Telly source is GPL-3.0-only and its original author notices must be preserved for redistributed derivatives.
