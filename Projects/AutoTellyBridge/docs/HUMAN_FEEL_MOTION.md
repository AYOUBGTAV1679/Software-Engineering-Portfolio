# Smooth Camera Motion

AutoTellyBridge now uses a deterministic ease-in/ease-out profile for its
automated camera turns and pitch adjustments. Instead of issuing one abrupt
mouse displacement, it divides the requested displacement into bounded steps
and reaches the exact requested total.

## Configuration

- `camera_smooth_steps`: interpolation steps (4–40; default 16).
- `camera_move_duration_ms`: total movement duration (80–1200 ms; default 240).

The interpolation uses a smoothstep curve. It is deterministic: there is no
random jitter, randomized delay, reaction-time simulation, or attempt to disguise
automation. This feature is intended to make camera transitions less abrupt and
easier to calibrate, not to evade anti-cheat or server rules.

The desktop application still lacks authoritative game-side movement,
collision, and placement state. Smooth camera movement does not make placement,
landing, or bridging reliable by itself. Use only where external automation is
permitted, and validate settings in a private world.
