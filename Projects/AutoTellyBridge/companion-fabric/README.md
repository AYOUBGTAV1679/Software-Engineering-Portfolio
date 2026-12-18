# AutoTellyBridge Fabric Companion

Client-side Fabric companion for Minecraft Java 1.21.11 / Java 21.

## What it does

- Reads player position, yaw/pitch, velocity, grounded and sprinting state.
- Reads the current crosshair block hit, block face, hit vector, block ID and replaceability.
- Publishes a read-only JSON snapshot to the Windows app over TCP loopback at
  `127.0.0.1:38741`.
- Does not move the player, click, place blocks, inject code, read process
  memory, or communicate with remote servers.

## Build

Use JDK 21 and Gradle 9.2.1:

```sh
gradle --no-daemon clean build
```

The distributable JAR is produced under `build/libs/`.

## Install

1. Install Fabric Loader 0.18.6 for Minecraft Java 1.21.11.
2. Install the matching Fabric API release declared in `gradle.properties`.
3. Copy the built companion JAR into the instance's `mods` folder.
4. Start a private test world and leave the client running.
5. Start AutoTellyBridge on the same computer and test its local telemetry connection.

## Safety and current limitation

The socket binds only to IPv4 loopback. The companion is telemetry-only.
It is not a cheat/anti-cheat bypass and must only be used where automation is
allowed. A working snapshot connection is only the data foundation: placement
timing, face selection, movement decisions and successful block placement
still require separate in-game validation before any automated sequence can
be considered reliable.
