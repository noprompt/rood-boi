#!/usr/bin/env python3
"""A paused game is drawn again at times of the host's own (dev_rpc.c poll_requests: a paused, unfocused or photo mode game), and nothing the
next real image depends on moves by it. On a simulated 144 Hz display (ROOD_PRESENT_SIM_HZ) with interpolation on, from one mark:

  - a walk of 24 images is played in one go, and again and again with a pause of another length after its 12th image (20 pauses, also with
    the window's focus lost): the same 24 images, none left out, repeated or moved, however many redraws came between;
  - the picture on screen during the pause stays the same and lies between the image before it and the one after: no step back;
  - a room change asked for with {hold} (the game stays paused, its steps carry the warp) and a burst armed after as varied a wait:
    the same images. Without {hold} the game runs from the request on, so how much of it a later burst misses is the host's timing.

    python3 pc/tests/paused_redraw_smoke.py --card CARD
"""
import argparse
import hashlib
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
os.environ["ROOD_PRESENT_SIM_HZ"] = "144"
from analog_common import field_game, prepare  # noqa: E402
from present_steps import lead, load  # noqa: E402

import numpy as np  # noqa: E402

IMAGES, FIELDS = 12, 5  # (144 Hz: 2.4 images a field)
PAUSES = [0, 0.3, 0.05, 0.15, 0.02, 0.5, 0.1, 0.01, 0.25, 0.07] * 2
WARP_WAITS = [0, 0.2, 0.05, 0.4, 0.01, 0.12]
failures = []


def check(ok, message):
    print(("ok:   " if ok else "FAIL: ") + message, flush=True)
    if not ok:
        failures.append(message)


def names(images):
    return [hashlib.md5(i.tobytes()).hexdigest() for i in images]


def files(paths):
    """The images once all are written: the paused game's redraws finish the frames, so no step is run for them."""
    end = time.monotonic() + 30
    while not all(p.exists() for p in paths):
        assert time.monotonic() < end, f"images not written: {[p.name for p in paths if not p.exists()]}"
        time.sleep(0.005)
    images = [load(p) for p in paths]
    for p in paths:
        p.unlink()
    return images


def burst(g, count, fields):
    base = pathlib.Path(g.out_dir) / "burst"
    g.call("present_dump", path=str(base), count=count)
    g.run(fields)
    return files([pathlib.Path(f"{base}.{i:04d}.ppm") for i in range(count)])


def still(g):
    path = pathlib.Path(g.out_dir) / "still.ppm"
    g.call("present_dump", path=str(path))
    return files([path])[0]


def start(g):
    g.rewind()
    lead(g)


def walk(g):
    start(g)
    g.call("input", left_stick=[0.0, 1.0], vsyncs=120)
    g.run(40)


def apart(a, b):
    return float(np.abs(a.astype(int) - b).mean())


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--card", required=True)
    args.add_argument("--out", default=None)
    args = args.parse_args()
    from rood_rpc import OUT
    out, card = prepare(args.card, args.out or str(OUT / "paused-redraw"), "paused_redraw")
    g = field_game(out, card)
    g.out_dir = str(out)
    try:
        g.call("graphics", interpolate=True)
        g.run(120)
        g.mark()
        walk(g)
        one = burst(g, 2 * IMAGES, 2 * FIELDS)
        check(len(set(names(one))) == len(one), f"the walk moves on every image ({len(set(names(one)))} of {len(one)})")
        redraws, wrong, moved, back = set(), [], [], []
        for n, pause in enumerate(PAUSES):
            walk(g)
            images = burst(g, IMAGES, FIELDS)
            before, focus = g.status(), n % 4 == 3
            if focus:
                g.call("focus", focused=False)
            first = still(g)
            assert bool(g.status()["focus_hold"]) == focus, "the window without the focus holds the game"
            time.sleep(pause)
            second = still(g)
            if focus:
                g.call("focus", focused=None)
            after = g.status()
            assert after["vsync"] == before["vsync"], "the paused game ran"
            redraws.add(after["presents"] - before["presents"])
            images += burst(g, IMAGES, FIELDS)
            if names(images) != names(one):
                wrong.append((pause, sum(a == b for a, b in zip(names(images), names(one)))))
            if names([first]) != names([second]):
                moved.append(pause)
            step = apart(one[IMAGES - 1], one[IMAGES])
            if apart(first, one[IMAGES - 1]) > step or apart(first, one[IMAGES]) > step:
                back.append(pause)
        check(len(redraws) > 3, f"the pauses redrew the game a varied number of times ({sorted(redraws)})")
        check(not wrong, f"{len(PAUSES)} pauses: the {len(one)} images of the walk without one (pause, images the same: {wrong})")
        check(not moved, f"the paused picture stands still ({moved})")
        check(not back, f"the paused picture lies between the images before and after it ({back})")

        runs = []
        for wait in WARP_WAITS:
            start(g)
            g.call("room_goto", zone=9, room=1, enemies=False, scripts=False, hold=True)
            vsync = g.status()["vsync"]
            time.sleep(wait)
            check(g.status()["vsync"] == vsync, f"a held warp waits for its steps ({wait} s)")
            runs.append(names(burst(g, 4 * IMAGES, 4 * FIELDS)))
        check(all(r == runs[0] for r in runs), f"a warp's images after {len(runs)} waits: {[sum(a == b for a, b in zip(r, runs[0])) for r in runs]} of {4 * IMAGES}")
    finally:
        g.close()
    print("FAIL" if failures else "PASS: redraws of a paused game move nothing the next images depend on")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
