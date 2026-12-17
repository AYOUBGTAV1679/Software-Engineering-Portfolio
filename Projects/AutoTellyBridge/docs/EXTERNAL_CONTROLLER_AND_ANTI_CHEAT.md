# External Controller and Anti-Cheat Boundaries

AutoTellyBridge is a Windows desktop controller. It does not inject code into
Minecraft, read or write game memory, modify game files, or attempt to conceal
its process or input activity.

## What being external changes

Keeping the controller outside the Minecraft process avoids the need for an
in-process mod or client patch. It does **not** make automated play undetectable
or guarantee that a server will permit it.

Anti-cheat systems can use different signals:

- **Client-side inspection:** depending on the product and permissions, an
  anti-cheat component may inspect running processes, loaded modules, or input
  behavior on the device.
- **Server-side behavior analysis:** a server can evaluate movement, rotations,
  jump timing, placement cadence, reach, and other gameplay events received by
  the server. It does not need to inspect the Windows controller to flag
  suspicious gameplay patterns.
- **Server rules and moderation:** automation may be prohibited even when it
  uses ordinary keyboard and mouse events.

Therefore, no claim of "undetectable", "anti-cheat safe", or ban-proof behavior
is made. The project will not add process hiding, input spoofing, anti-cheat
evasion, memory access, or injection.

## Supported use

Use the external input controller only in single-player, private test worlds,
or servers whose rules explicitly allow this kind of automation. The user is
responsible for checking those rules before enabling automation.

## Current technical boundary

The Windows application currently sends ordinary desktop input and performs
approximate screen/OCR analysis. The Speed Telly-derived Python component and
the loopback snapshot protocol are development components; there is no
version-specific Minecraft adapter in this repository that supplies
authoritative live snapshots. Consequently, the project cannot currently
claim original Speed Telly parity, reliable block-placement confirmation, or
safe automated recovery in a live game.

A loopback adapter transport is not itself a game adapter. It only validates
and forwards snapshots supplied by a separately implemented, compatible
adapter. It must not be treated as evidence that the controller can read the
game's internal state.
