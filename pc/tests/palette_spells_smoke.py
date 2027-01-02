#!/usr/bin/env python3
"""Spells with gimmicks in the room: an effect's palettes (effects.palettes, rows 240 + slot to 244) never reach the gimmicks' palettes, kept
by owner (main.c _gimmickPalettes, placed in image_homes.h pc_image_palette_pool).

    python3 pc/tests/palette_spells_smoke.py [--card pc/build/test-saves] [--room 13/10]

In the crates room (room_goto, no scripts), with the gimmicks' 16 colours each read every vsync:

- Mark Trap (action 241, started as Ashley's own: an effect whose palettes go to rows 241 to 244, as every effect's but effect 0's);
- effect 0 (dev RPC actor_effect, as a room script starts an actor effect: its palettes go to rows 240 to 244).

For each: every vsync, each gimmick's image ("palette.gimmick.<g>") holds the colours the frame committed (those of 2 vsyncs before: a
game frame is 2 vsyncs, its commit before its fades step); once the effect is over, the colours and the images are the ones before it
(a scene fade the effect starts may move them on the way: they are checked against the store, not against the colours before). No
draw reads a colour given up, and no one but its owner writes a placed palette (boot_sdk.c pc_image_guard_write: a test run stops on it).

Frame-based waits only (RPC step counts).
"""
import argparse
import os
import pathlib
import struct
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
os.environ.pop("ROOD_TEST_SNAPSHOT_DIR", None)
from checkpoints import launch_at  # noqa: E402
from test_saves import default_save  # noqa: E402
from rood_rpc import save_copy  # noqa: E402

MARK_TRAP = 241
CAST_VSYNCS = 480


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    ap.add_argument("--room", default="13/10")
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(tempfile.mkdtemp(prefix="palette-spells-"))
    save_copy(args.card, out / "card1.mcd")
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    env = {"ROOD_AUDIO": "none", "ROOD_GI": "0", "ROOD_TEST": "1"}
    game = launch_at("save_room", card=out / "card1.mcd", fast=True, log=out / "game.log", extra_env=env)
    try:
        z, r = (int(n) for n in args.room.split("/"))
        game.call("graphics", interpolate=False)
        game.call("room_goto", zone=z, room=r, enemies=False, scripts=False)
        for _ in range(100):
            game.run(20)
            if game.call("room_goto", action="status")["phase"] in (0, 4):
                break
        game.run(60)
        gimmicks = [i for i in range(16) if game.data(f"vs_field_gimmickInstances[{i}]", 8) != bytes(8)]
        if not check(bool(gimmicks), f"{z}/{r} has gimmicks ({gimmicks})"):
            return 1

        def colours():
            return struct.unpack("<256H", game.data("_gimmickPalettes.colours", 512))

        def images():
            return {g: list(game.call("images", read={"name": f"palette.gimmick.{g}", "w": 16, "h": 1})["words"]) for g in gimmicks}

        def effect_rows():
            return [e["rect"] for e in game.call("images", table=True)["list"] if e["name"] == "effects.palettes" and e["fresh"]]

        def watch(name, start):
            before_colours, before_images = colours(), images()
            game.call("images", table=True, reset=True)
            start()
            history, misses, moved = [], 0, 0
            for _ in range(CAST_VSYNCS):
                game.run(1)
                now = colours()
                if len(history) >= 2:
                    misses += sum(words != list(history[-2][g * 16:g * 16 + 16]) for g, words in images().items())
                moved += now != before_colours
                history = history[-1:] + [now]
            game.run(60)
            loaded = effect_rows()
            check(bool(loaded), f"{name}: its palettes were loaded ({loaded})")
            check(misses == 0, f"{name}: every vsync each gimmick's image holds the colours committed ({misses} misses; {moved} vsyncs moved by a fade)")
            check(colours() == before_colours, f"{name}: after it the gimmicks' colours are the ones before")
            check(images() == before_images, f"{name}: after it the gimmicks' images are the ones before")
            check(game.call("render_stats")["palette_reads_released"] == 0, f"{name}: no draw read a colour given up")

        watch("Mark Trap", lambda: check(game.call("action", id=MARK_TRAP, actor=0)["accepted"], "Mark Trap starts"))
        watch("effect 0", lambda: game.call("actor_effect", effect=0, actor=0))
    finally:
        game.close()
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
