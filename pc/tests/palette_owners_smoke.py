#!/usr/bin/env python3
"""The palettes kept by owner (pc/docs/plans/2026-12-25-t5-image-allocator.md "The palette rows by owner"): each gimmick's base and
pulse palettes are images of its own, made with it and given up with it, and no draw reads a colour its owner gave up.

    python3 pc/tests/palette_owners_smoke.py [--card pc/build/test-saves] [--rooms 13/10,22/8]

From the save room (the card's newest save), warps (room_goto, no scripts) through rooms with gimmicks and back:

- in each room: every gimmick the game holds has its two images ("palette.gimmick.<g>", ".pulse", 16 x 1, palettes), and no other
  gimmick palette is held;
- back in the save room (no gimmicks), once the retirement frames have run: no gimmick palette is held;
- a state saved in a gimmick room and resumed: the same images held, and the frame 30 vsyncs on the same as the game's own;
- `render_stats palette_reads_released` 0 all along (palette_release_smoke shows it fires when a colour given up is read).

Frame-based waits only (RPC step counts).
"""
import argparse
import os
import pathlib
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
os.environ.pop("ROOD_TEST_SNAPSHOT_DIR", None)
from checkpoints import launch_at  # noqa: E402
from test_saves import default_save  # noqa: E402
from rood_rpc import Game, save_copy  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    ap.add_argument("--rooms", default="13/10,22/8")
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(tempfile.mkdtemp(prefix="palette-owners-"))
    save_copy(args.card, out / "card1.mcd")
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    env = {"ROOD_AUDIO": "none", "ROOD_GI": "0"}
    game = launch_at("save_room", card=out / "card1.mcd", fast=True, log=out / "game.log", extra_env=env)
    rooms_with = 0
    try:
        def held():
            return {e["name"]: e for e in game.call("images", allocations=True)["live"] if e["name"].startswith("palette.gimmick.")}

        def goto(z, r):
            game.call("room_goto", zone=z, room=r, enemies=False, scripts=False)
            for _ in range(100):
                game.run(20)
                if game.call("room_goto", action="status")["phase"] in (0, 4):
                    break
            game.run(60)

        def reads():
            return game.call("render_stats")["palette_reads_released"]

        game.call("graphics", interpolate=False)
        game.run(30)
        check(not held(), f"the save room: no gimmick palette held ({sorted(held())})")
        for room in args.rooms.split(","):
            z, r = (int(n) for n in room.split("/"))
            goto(z, r)
            images = held()
            names = sorted(n for n in images if not n.endswith(".pulse"))
            pulses = sorted(n for n in images if n.endswith(".pulse"))
            shapes = {(e["w"], e["h"], e["kind"]) for e in images.values()}
            print(f"[{z}/{r}] {len(names)} gimmicks' palettes: {names}", flush=True)
            if names:
                rooms_with += 1
            check([n + ".pulse" for n in names] == pulses, f"{z}/{r}: each gimmick has its base and pulse palettes")
            check(shapes <= {(16, 1, 2)}, f"{z}/{r}: the images are 16 x 1 palettes ({shapes})")
            game.run(120)
            check(reads() == 0, f"{z}/{r}: no draw read a colour given up ({reads()})")
        check(rooms_with > 0, f"at least one room with gimmicks ({rooms_with})")

        # A state saved in the last gimmick room and resumed.
        z, r = (int(n) for n in args.rooms.split(",")[0].split("/"))
        goto(z, r)
        game.pause()
        before_held = sorted(held())
        state = out / "room.snap"
        game.call("snapshot", action="save", path=str(state))
        game.run(30)
        game.present_screenshot(str(out / "before.png"))

        goto(9, 17)
        game.run(10)
        check(not held(), f"back in the save room, after the retirement frames: no gimmick palette held ({sorted(held())})")
        check(reads() == 0, f"after the gimmicks were given up: no draw read their colours ({reads()})")
    finally:
        game.close()

    resumed = Game.launch(snapshot=str(state), log=out / "resumed.log", extra_env=env)
    try:
        resumed.pause()
        resumed.call("graphics", interpolate=False)  # (as the game that saved it)
        resumed.run(30)
        check(sorted(n for n in (e["name"] for e in resumed.call("images", allocations=True)["live"]) if n.startswith("palette.gimmick.")) == before_held,
              "the resumed state holds the same gimmick palettes")
        resumed.present_screenshot(str(out / "after.png"))  # (30 vsyncs after the save, as before.png)
        a = np.asarray(Image.open(out / "before.png").convert("RGB")).astype(int)
        b = np.asarray(Image.open(out / "after.png").convert("RGB")).astype(int)
        differ = int((np.abs(a - b).max(axis=2) > 0).sum()) if a.shape == b.shape else -1
        check(differ == 0, f"the resumed frame is the frame saved ({differ} pixels differ)")
        resumed.run(30)
        check(resumed.call("render_stats")["palette_reads_released"] == 0, "the resumed room: no draw read a colour given up")
    finally:
        resumed.close()
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
