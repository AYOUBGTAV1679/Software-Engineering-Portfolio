# Temporal edge tracking

The desktop vision tracker now associates successive strongest edge candidates in
screen coordinates. A candidate that jumps farther than the configured
`max_track_jump_px` (default: 140 pixels) causes the old persistence history
to be discarded. The new candidate starts a fresh track and cannot immediately
inherit the old candidate's stable status.

A track is marked stable only after three consecutive detected frames with
pairwise center displacement within the configured limit. The result reports:

- `stable`: three-frame continuity heuristic.
- `edge_track_jump_pixels`: distance from the previous candidate, when present.
- `edge_tracking_reacquired`: the prior track was discarded due to a large jump.
- `edge_track_max_jump_pixels`: active association threshold.

This reduces false persistence when a different line becomes the strongest
Hough candidate. It does not identify a Minecraft block edge in world space,
infer collision geometry, or confirm that a player is near a real platform
boundary. Camera movement, FOV, UI scaling, and textures can still produce
false positives. Treat the result as a visual hint only; keep guided placement
and manual verification in place.
