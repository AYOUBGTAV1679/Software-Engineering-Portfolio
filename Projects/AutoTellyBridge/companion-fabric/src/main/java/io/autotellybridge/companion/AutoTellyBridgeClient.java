package io.autotellybridge.companion;

import com.google.gson.Gson;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.block.BlockState;
import net.minecraft.client.MinecraftClient;
import net.minecraft.registry.Registries;
import net.minecraft.util.hit.BlockHitResult;
import net.minecraft.util.hit.HitResult;
import net.minecraft.util.math.BlockPos;
import net.minecraft.util.math.Vec3d;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Read-only client telemetry companion. It exposes a snapshot endpoint only;
 * it never clicks, moves the player, places blocks, or communicates with servers.
 */
public final class AutoTellyBridgeClient implements ClientModInitializer {
    private static final String HOST = "127.0.0.1";
    private static final int PORT = 38741;
    private static final Gson GSON = new Gson();
    private static final AtomicReference<Map<String, Object>> SNAPSHOT = new AtomicReference<>();
    private static volatile boolean running = true;

    @Override
    public void onInitializeClient() {
        ClientTickEvents.END_CLIENT_TICK.register(AutoTellyBridgeClient::captureSnapshot);
        Thread server = new Thread(AutoTellyBridgeClient::serve, "AutoTellyBridge-LocalTelemetry");
        server.setDaemon(true);
        server.start();
    }

    private static void captureSnapshot(MinecraftClient client) {
        if (client.player == null || client.world == null) {
            SNAPSHOT.set(null);
            return;
        }

        var player = client.player;
        Vec3d velocity = player.getVelocity();
        Map<String, Object> playerData = new LinkedHashMap<>();
        playerData.put("x", player.getX());
        playerData.put("y", player.getY());
        playerData.put("z", player.getZ());
        playerData.put("yaw", player.getYaw());
        playerData.put("pitch", player.getPitch());
        playerData.put("grounded", player.isOnGround());
        playerData.put("sprinting", player.isSprinting());
        playerData.put("velocity", new double[]{velocity.x, velocity.y, velocity.z});

        Map<String, Object> worldData = new LinkedHashMap<>();
        worldData.put("dimension", client.world.getRegistryKey().getValue().toString());
        worldData.put("tick", client.world.getTime());
        worldData.put("player_on_ground", player.isOnGround());

        Map<String, Object> targetData = null;
        HitResult hitResult = client.crosshairTarget;
        if (hitResult instanceof BlockHitResult blockHit
                && hitResult.getType() == HitResult.Type.BLOCK) {
            BlockPos pos = blockHit.getBlockPos();
            BlockState state = client.world.getBlockState(pos);
            Vec3d hit = blockHit.getPos();
            targetData = new LinkedHashMap<>();
            targetData.put("x", pos.getX());
            targetData.put("y", pos.getY());
            targetData.put("z", pos.getZ());
            targetData.put("face", blockHit.getSide().asString());
            targetData.put("hit", new double[]{hit.x, hit.y, hit.z});
            targetData.put("block_id", Registries.BLOCK.getId(state.getBlock()).toString());
            targetData.put("replaceable", state.isReplaceable());
        }

        Map<String, Object> root = new LinkedHashMap<>();
        root.put("protocol", 1);
        root.put("game_version", "1.21.11");
        root.put("player", playerData);
        root.put("target", targetData);
        root.put("world", worldData);
        SNAPSHOT.set(root);
    }

    private static void serve() {
        try (ServerSocket server = new ServerSocket(
                PORT, 8, InetAddress.getByName(HOST))) {
            server.setSoTimeout(1000);
            while (running) {
                try (Socket socket = server.accept()) {
                    socket.setSoTimeout(1000);
                    BufferedReader reader = new BufferedReader(new InputStreamReader(
                            socket.getInputStream(), StandardCharsets.UTF_8));
                    String request = reader.readLine();
                    if (request == null || request.length() > 1024
                            || !request.contains("\"protocol\":1")
                            || !request.contains("\"op\":\"snapshot\"")) {
                        continue;
                    }
                    Map<String, Object> snapshot = SNAPSHOT.get();
                    String response = snapshot == null
                            ? "{\"error\":\"world_not_ready\",\"protocol\":1}"
                            : GSON.toJson(snapshot);
                    OutputStreamWriter writer = new OutputStreamWriter(
                            socket.getOutputStream(), StandardCharsets.UTF_8);
                    writer.write(response);
                    writer.write("\n");
                    writer.flush();
                } catch (java.net.SocketTimeoutException ignored) {
                    // Keep the accept loop responsive to client shutdown.
                } catch (Exception ignored) {
                    // A malformed/disconnected local client must not crash Minecraft.
                }
            }
        } catch (Exception ignored) {
            // Port conflicts are surfaced by the Windows app as a connection failure.
        }
    }
}
