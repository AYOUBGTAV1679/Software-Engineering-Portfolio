# Guided placement verification

AutoTellyBridge's guided Speed Telly workflow is deliberately one block at a time.

## Confirmation sequence

1. The user aims at the intended support block with Minecraft's F3 overlay visible.
2. The app reads the targeted block coordinate, hit face, and block identifier using external screenshot OCR.
3. The planner requires consecutive matching support observations before enabling a single placement click.
4. After the click, the user aims at the newly placed block.
5. The app requires consecutive F3 observations of the expected adjacent coordinate and a non-air block identifier. If a material was selected as the expected block, the identifier must match it.
6. Any unreadable, air, mismatched-coordinate, or mismatched-material observation resets the consecutive confirmation count. Only after the configured count does the next guided step unlock.

## Important limitations

- This is best-effort OCR of the F3 targeted-block display, not a Minecraft world-state API.
- The user must aim at the placed block after clicking; the app cannot independently inspect the block behind the reticle.
- OCR can misread coordinates or identifiers, and game versions/resource packs/UI scales may affect recognition.
- Non-full-cube shapes, replaceable blocks, fluids, interactions, and server-side placement rules can make the predicted adjacent coordinate incorrect.
- A successful confirmation means repeated external observations matched the expected coordinate and non-air block ID. It is not a guarantee that the game server accepted the placement or that the block has the intended collision shape.
- If the F3 target cannot be read reliably, the workflow must stop; do not bypass the confirmation gate.

This feature does not hide automation, bypass anti-cheat, or guarantee compatibility with any server's rules. Test only where automation is permitted, preferably in a private creative world.
