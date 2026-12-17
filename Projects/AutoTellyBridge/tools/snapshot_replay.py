"""Offline JSONL replay for validating captured Minecraft adapter snapshots.

This tool validates a recording and runs the upstream-derived movement core.
It never sends keyboard/mouse input and cannot connect to a live game.
Run from Projects/AutoTellyBridge:
    python -m tools.snapshot_replay recording.jsonl --game-version 1.8.9
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, TextIO

from core.game_adapter import AdapterProtocolError, AdapterSession
from core.speed_telly_component import GameTick, SpeedTellyComponent


class ReplayError(ValueError):
    """A recording failed protocol or engine validation."""

    def __init__(self, line_number: int, message: str):
        self.line_number = line_number
        super().__init__(f"line {line_number}: {message}")


@dataclass(frozen=True)
class ReplayFrame:
    line_number: int
    tick: int
    sample: int
    stage: str
    jump: bool
    backward: bool
    moving: bool
    forward: bool
    back: bool
    right: bool
    turn_sector: int
    placement_contacts_due: int

    @classmethod
    def from_engine_frame(cls, line_number: int, tick: int, sample: int, frame):
        return cls(
            line_number=line_number,
            tick=tick,
            sample=sample,
            stage=frame.stage.name,
            jump=frame.jump,
            backward=frame.backward,
            moving=frame.moving,
            forward=frame.forward,
            back=frame.back,
            right=frame.right,
            turn_sector=frame.turn_sector,
            placement_contacts_due=frame.placement_contacts_due,
        )


def replay_jsonl(
    lines: Iterable[str],
    game_version: str,
    placement_contacts_per_tick: int = 0,
) -> list[ReplayFrame]:
    """Validate and replay snapshots; fail closed at the first bad line."""
    session = AdapterSession(game_version)
    engine = SpeedTellyComponent(placement_contacts_per_tick)
    frames: list[ReplayFrame] = []
    started = False

    for line_number, raw_line in enumerate(lines, 1):
        if not raw_line.strip():
            continue
        try:
            payload = json.loads(raw_line)
            snapshot = session.accept(payload)
            if not started:
                engine.start(first_sample=snapshot.sample)
                started = True
            observation = GameTick(
                tick=snapshot.tick,
                grounded=snapshot.grounded,
                vertical_velocity=snapshot.velocity[1],
                placed_below=snapshot.placement_accepted,
                standing_on_placement=snapshot.support_below,
                below_bridge=snapshot.below_bridge,
                camera_yaw=snapshot.camera_yaw,
            )
            frame = engine.on_game_tick(observation, snapshot.sample)
            frames.append(
                ReplayFrame.from_engine_frame(
                    line_number, snapshot.tick, snapshot.sample, frame
                )
            )
        except (json.JSONDecodeError, AdapterProtocolError, TypeError, ValueError, OverflowError) as exc:
            session.stop()
            engine.stop()
            raise ReplayError(line_number, str(exc)) from exc

    if not started:
        raise ReplayError(0, "recording contains no snapshots")
    engine.stop()
    return frames


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and replay AutoTellyBridge adapter JSONL recordings.")
    parser.add_argument("recording", type=Path, help="JSONL file; use '-' for stdin")
    parser.add_argument("--game-version", required=True, choices=("1.8.9", "1.21.11"))
    parser.add_argument("--contacts-per-tick", type=int, default=0)
    args = parser.parse_args(argv)

    try:
        if args.contacts_per_tick < 0:
            parser.error("--contacts-per-tick must be non-negative")
        if str(args.recording) == "-":
            source: TextIO = sys.stdin
            frames = replay_jsonl(source, args.game_version, args.contacts_per_tick)
        else:
            with args.recording.open("r", encoding="utf-8") as source:
                frames = replay_jsonl(source, args.game_version, args.contacts_per_tick)
    except (OSError, ReplayError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2

    for frame in frames:
        print(json.dumps({"ok": True, **frame.__dict__}, sort_keys=True))
    print(json.dumps({"summary": {"frames": len(frames), "first_tick": frames[0].tick,
                                  "last_tick": frames[-1].tick,
                                  "actions_dispatched": False}}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
