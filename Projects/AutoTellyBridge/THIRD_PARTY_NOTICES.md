# Third-party notices

## Speed Telly Mod 1.7.13

- Original developer: DanielAtias
- Playtester: GriGlow
- Security guardian: aliaggah
- License: GNU General Public License, version 3 only (GPL-3.0-only)
- Upstream source archive supplied for this integration: `Speed-Telly-1.7.13-source.zip`
- Upstream repository: https://github.com/DanielAtiasYT/speed-telly
- Upstream release: https://github.com/DanielAtiasYT/speed-telly/releases/tag/v1.7.13

The upstream README lists Fabric 1.21.11 and Forge 1.8.9 builds. The `core/bridge_cycle.py` module is a Python translation of the upstream BridgeCycle state machine. The `core/upstream_motion.py` module ports the deterministic mathematical algorithms from upstream `TurnPath.java`, `SpeedPitch.java`, and `FlatLine.java` (yaw/pitch trajectory curves, rebound interpolation, reference-stroke Bézier controls, pitch settling, arc geometry, and scheduled contact interpolation). These files are modified Java-to-Python ports, not independent reimplementations. The ports do not include randomized timing, anti-cheat evasion, or game-input execution. The separate `core/click_cadence.py` is a new deterministic, user-configurable fixed-CPS scheduler restricted to 29–32 CPS, defaulting to 30 CPS, inspired by the upstream cadence interface; it is not a line-for-line port of upstream `ClickCadence.java`, whose default intervals randomly select 36, 38, or 39 CPS. The Python scheduler intentionally avoids that randomization and only computes contact timestamps. Changes include Python API/type adaptation and integration as pure trajectory planners. Preserve all upstream notices and comply with GPL-3.0-only, including corresponding-source obligations for distributed derivatives.

The upstream archive also contains separate third-party licenses; consult its bundled `LICENSES` and resource metadata before redistributing bundled assets or libraries.
