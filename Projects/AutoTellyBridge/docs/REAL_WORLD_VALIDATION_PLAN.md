# Real-world validation plan

This checklist is required before describing AutoTellyBridge as gameplay-ready. CI success only proves that automated tests and the Windows packaging step completed.

## Stage 1 — launch and connection
- [ ] Install the latest Windows x64 artifact on a clean Windows 10/11 account.
- [ ] Launch the EXE without a Python installation.
- [ ] Connect to the intended Minecraft Java window; verify the displayed title and client rectangle.
- [ ] Switch focus to another application during a harmless test; confirm the controller stops and releases held keys/buttons.
- [ ] Close Minecraft during a harmless test; confirm the controller stops without hanging.

## Stage 2 — observation only
- [ ] Use a private creative world and a large, flat platform.
- [ ] Verify F3 XYZ OCR repeatedly against coordinates visible in-game.
- [ ] Record false reads, missing reads, sampling interval, and vertical-velocity noise.
- [ ] Test edge detection at multiple FOVs, resolutions, lighting conditions, and block textures.
- [ ] Confirm that no edge or landing estimate is treated as authoritative world state.

## Stage 3 — guided placement
- [ ] Verify the targeted block coordinate and face manually before arming.
- [ ] Test one placement at a time, first in Creative and then in Survival.
- [ ] Confirm the resulting block coordinate in-game before allowing the next guided step.
- [ ] Test slabs, stairs, trapdoors, fences, and other non-full-cube shapes; mark unsupported cases unavailable.
- [ ] Confirm OCR uncertainty always blocks the next click.

## Stage 4 — bounded movement experiments
- [ ] Only in a private world where automation is allowed, test one cycle on a wide platform.
- [ ] Calibrate mouse turn and pitch separately for the exact sensitivity, FOV, and client settings.
- [ ] Check movement, camera restoration, and every placed block manually.
- [ ] Test Stop and focus-loss behavior at every phase.
- [ ] Do not increase cycles or reduce landing thresholds until repeated manual observations support it.

## Release gate
Do not claim autonomous bridging, exact edge detection, verified placement, reliable landing, anti-cheat invisibility, or parity with the in-game Speed Telly mod. The desktop-only architecture has no authoritative access to player velocity, collision shapes, raycast hit results, or world block states. A real game-side adapter or permitted server-side interface would be required for those guarantees.
