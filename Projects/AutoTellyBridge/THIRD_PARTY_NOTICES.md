# Third-party notices

## Speed Telly Mod 1.7.13 — selected core logic ported

- Original developer: DanielAtias
- Playtester: GriGlow
- Security guardian: aliaggah
- License: GNU General Public License, version 3 only (GPL-3.0-only)
- Upstream repository: https://github.com/DanielAtiasYT/speed-telly
- Upstream release: https://github.com/DanielAtiasYT/speed-telly/releases/tag/v1.7.13
- Upstream source files consulted/ported: `BridgeCycle.java`, `ClickCadence.java`, `SpeedPitch.java`, `TurnKeys.java`; sample-rate constant from `TurnPath.java`.

The file `core/upstream_speed_telly.py` is a Python adaptation of selected platform-neutral logic from the upstream classes listed above. It is a modified derivative, not an independent reimplementation. The port was added on 2026-12-17. The original upstream author attribution and GPL-3.0-only terms are retained. The full upstream license text is included in `licenses/GPL-3.0-only.txt`.

This port does **not** include the complete `TurnPath`, `FlatLine`, Minecraft world adapter, raycast/collision implementation, or game input/render hooks. It is not a complete Speed Telly engine and is not connected to live Minecraft state yet. Do not describe it as gameplay parity.

The Windows adapter still only forwards the upstream documented B, N, and V key bindings when the original mod is installed. The upstream README lists Fabric 1.21.11 and Forge 1.8.9 builds. The upstream mod's Minecraft-side implementation remains responsible for authoritative movement and placement.

The upstream archive contains separate third-party licenses; consult its bundled LICENSES and resource metadata before redistributing bundled assets or libraries.
