#!/usr/bin/env python3
"""The scene's colour fades on the gimmicks' palettes, kept by owner (main.c _gimmickPalettes): the colours each fade ends on are the
ones its rule gives, and each gimmick's image holds its colours.

    python3 pc/tests/palette_fades_smoke.py [--card pc/build/test-saves] [--room 13/10]

In the crates room (room_goto, no scripts), the scene colour transform is started by the dev RPC `scene_colours`
(vs_render_transformSceneColors, as a spell's colour track starts it) and the gimmicks' 16 colours each are read every vsync.
`base` is the colours before any fade (the palettes the gimmicks loaded); for each colour that is not 0 (0 is never faded):

- mode 4 (a timed fade by the offsets): ends on base + offsets, each channel held to 0..31 (and blue 1 where all three are 0);
  on the way each channel stays between where it started and where it ends;
- mode 8 (the restore): ends on base;
- mode 9 (the pulsing pair): reaches base + offsets, then base + offsets / 2 (mode 10), and again, until a restore;
- mode 14: fades by the offsets and ends restored (15): base;
- every step: each gimmick's palette image ("palette.gimmick.<g>") holds its 16 colours as the frame committed them (those of 2
  vsyncs before: a game frame is 2 vsyncs, and its commit comes before its fades step), and no draw read a colour given up.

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

OFFSETS = (-12, -6, 8)


def channels(word):
    return word & 31, (word >> 5) & 31, (word >> 10) & 31


def shifted(word, offsets):
    """The fade's rule (main.c _transformClutSlot, modes 4 and 9): each channel moved by its offset, held to 0..31, blue 1 where
    all three end 0; the top bit kept."""
    r, g, b = (min(31, max(0, c + o)) for c, o in zip(channels(word), offsets))
    if r == g == b == 0:
        b = 1
    return r | g << 5 | b << 10 | (word & 0x8000)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    ap.add_argument("--room", default="13/10")
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(tempfile.mkdtemp(prefix="palette-fades-"))
    save_copy(args.card, out / "card1.mcd")
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    game = launch_at("save_room", card=out / "card1.mcd", fast=True, log=out / "game.log", extra_env={"ROOD_AUDIO": "none", "ROOD_GI": "0"})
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
        entries = [g * 16 + k for g in gimmicks for k in range(16)]
        image_misses = []

        def colours():
            return struct.unpack("<256H", game.data("_gimmickPalettes.colours", 512))

        history = []

        def step():
            # A game frame runs every 2 vsyncs here; it commits the gimmicks' colours (vs_main_commitClut) before its fades step them
            # (vs_render_updateClutTransitions), as slot 13's were: the image holds the colours read 2 vsyncs before.
            game.run(1)
            now = colours()
            for g in gimmicks:
                words = game.call("images", read={"name": f"palette.gimmick.{g}", "w": 16, "h": 1})["words"]
                if len(history) >= 2 and list(words) != list(history[-2][g * 16:g * 16 + 16]):
                    image_misses.append((g, list(words)[:4], list(history[-2][g * 16:g * 16 + 4])))
            history[:] = history[-1:] + [now]
            return now

        base = colours()
        faded = [j for j in entries if base[j]]
        check(len(faded) > 0, f"the gimmicks' palettes have colours to fade ({len(faded)} of {len(entries)})")

        def ends(name, seen, want):
            wrong = [j for j in faded if seen[-1][j] != want[j]]
            check(not wrong, f"{name}: ends on the colours its rule gives ({len(wrong)} of {len(faded)} differ)")

        def between(name, seen, start, end):
            strays = 0
            for now in seen:
                for j in faded:
                    for c, a, b in zip(channels(now[j]), channels(start[j]), channels(end[j])):
                        strays += not (min(a, b) <= c <= max(a, b))
            check(strays == 0, f"{name}: each channel stays between its start and end ({strays} steps out)")

        def fade(mode, duration, offsets, vsyncs):
            game.call("scene_colours", mode=mode, duration=duration, r=offsets[0], g=offsets[1], b=offsets[2])
            return [step() for _ in range(vsyncs)]

        target = [shifted(w, OFFSETS) for w in base]
        seen = fade(4, 8, OFFSETS, 64)
        ends("mode 4", seen, target)
        between("mode 4", seen, base, target)
        seen = fade(8, 8, (0, 0, 0), 64)
        ends("mode 8 (the restore)", seen, base)
        between("mode 8", seen, target, base)

        half = [shifted(w, tuple(int(o / 2) for o in OFFSETS)) for w in base]
        seen = fade(9, 4, OFFSETS, 96)
        tops = sum(all(now[j] == target[j] for j in faded) for now in seen)
        lows = sum(all(now[j] == half[j] for j in faded) for now in seen)
        turns = sum(1 for a, b in zip(seen, seen[1:]) if all(a[j] == target[j] for j in faded) and not all(b[j] == target[j] for j in faded))
        check(tops > 0 and lows > 0 and turns >= 2, f"mode 9: pulses between base + offsets and base + offsets / 2 ({tops} steps at the top, "
              f"{lows} at the low end, {turns} turns)")
        seen = fade(8, 4, (0, 0, 0), 48)
        ends("mode 8 after the pulse", seen, base)

        seen = fade(14, 4, OFFSETS, 96)
        moved = any(any(now[j] != base[j] for j in faded) for now in seen)
        check(moved, "mode 14: the colours move by the offsets")
        ends("mode 14, then 15 (restored)", seen, base)

        check(not image_misses, f"every step: each gimmick's image holds the colours committed ({len(image_misses)} misses{", first: " + repr(image_misses[:2]) if image_misses else ""})")
        check(game.call("render_stats")["palette_reads_released"] == 0, "no draw read a colour given up")
    finally:
        game.close()
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
