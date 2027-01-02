#!/usr/bin/env python3
"""A door's fade-out keeps the room's own lighting until the picture is black (dev_state.c pc_room_here).

    python3 pc/tests/door_lighting_smoke.py [--card pc/build/test-saves]

The pending door names the next room from the moment Ashley steps into the door. What follows the room by its number (its settings, baked light,
lights, haze) took the next room's while the old one was still fading out: from a room under a roof to one open to the sky its baked light jumped
from 0.6 to 1.0 on the first vsync, and the other way it dropped. With path-traced GI (the defaults differ by room class there), between A Storm of
Arrows (29/3, roofed) and Snowfly Forest (40/6, open to the sky), both ways, every vsync from the door to the black:

- the lighting's room, every room setting and the room's lights are the old room's until the fade is whole (1.0);
- the picture never brightens, and the vsync the door is taken on (the fade still 0) does not change it;
- from the first vsync the black lifts to the end of the fade-in, all of them are the new room's: what switches over does so in the black.

Without a path tracer the settings are the same in both rooms: the room's number and lights are checked all the same."""
import argparse
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from rood_rpc import OUT, save_copy, wait_for_file  # noqa: E402
from checkpoints import launch_at  # noqa: E402
from test_saves import default_save  # noqa: E402

ROOFED, OUTDOOR = (29, 3), (40, 6)
failures = []


def check(ok, message):
    print(("ok:   " if ok else "FAIL: ") + message, flush=True)
    if not ok:
        failures.append(message)


def lighting(g):
    lights = g.call("lights")
    settings = g.call("room_settings")
    return (lights["zone"], lights["room"]), lights["baked"], len(lights["lights"]), repr(settings)


def mean(g, out):
    path = out / "frame.ppm"
    path.unlink(missing_ok=True)
    g.wait_presents(2), g.call("redraw"), g.wait_presents(2)
    g.call("present_dump", path=str(path))
    wait_for_file(path, 20)
    return float(np.asarray(Image.open(path).convert("RGB")).astype("float32").mean())


def settle(g):
    for _ in range(80):
        if g.call("room_goto", action="status")["phase"] in (0, 4):
            break
        g.run(20)
    g.run(60)


def door(g, out, here, there):
    name = f"{here[0]}/{here[1]} to {there[0]}/{there[1]}"
    g.call("room_goto", zone=here[0], room=here[1])
    settle(g)
    own = lighting(g)
    check(own[0] == here, f"{name}: in the old room (baked light {own[1]})")
    means, early, black = [mean(g, out)], [], False
    g.call("room_goto", hold=True, zone=there[0], room=there[1])  # (held: every vsync from the request on is looked at)
    for vsync in range(300):
        g.run(1)
        fade = g.call("post")["fade"]
        if fade >= 1:
            black = True
            break
        now = lighting(g)
        if now != own:
            early.append((vsync, round(fade, 2), now[0], now[1]))
        if vsync < 24 and means[-1] > 1:
            means.append(mean(g, out))
    check(black, f"{name}: the fade reaches black")
    check(not early, f"{name}: the old room's lighting until the black ({len(early)} vsyncs with another, the first {early[:1]})")
    rises = [b - a for a, b in zip(means, means[1:])]
    check(len(means) > 5 and max(rises) <= 0.5, f"{name}: fading out never brightens (the largest step {max(rises, default=0):+.2f})")
    first = rises[0] if rises else 99
    check(abs(first) <= 1, f"{name}: taking the door changes nothing in the picture by itself ({first:+.2f} before the fade's first step)")
    lifting = []
    for vsync in range(900):
        g.run(1)
        fade = g.call("post")["fade"]
        if fade < 1:
            lifting.append((round(fade, 2), lighting(g)))
        if lifting and fade <= 0:
            break
    settle(g)
    now = lighting(g)
    late = [(f, l[0], l[1]) for f, l in lifting if l != now]
    check(len(lifting) > 5 and not late, f"{name}: the new room's lighting from the first image of its fade-in ({len(lifting)} vsyncs, {len(late)} with another, {late[:1]})")
    check(now[0] == there, f"{name}: the new room's lighting in the new room (baked light {now[1]})")
    return own[1], now[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--card", default=str(default_save()))
    args = parser.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = OUT / "door_lighting_smoke"
    (out / "lights").mkdir(parents=True, exist_ok=True)
    save_copy(args.card, out / "card1.mcd")
    os.environ.pop("ROOD_SETTINGS", None)
    env = {"ROOD_WINDOW": "640x480", "ROOD_LIGHTS": str(out / "lights"), "ROOD_LIGHTING": str(ROOT / "lighting"), "ROOD_GI": "1",
           "ROOD_LIGHTING_PRESET": "ultra"}
    g = launch_at("save_room", card=str(out / "card1.mcd"), fast=True, log=out / "game.log", extra_env=env)
    try:
        g.pause()
        g.run(1)
        a = door(g, out, ROOFED, OUTDOOR)
        b = door(g, out, OUTDOOR, ROOFED)
        print(f"baked light: {a[0]} to {a[1]}, {b[0]} to {b[1]}" + ("" if a[0] != a[1] else " (no path tracer: the same in both)"), flush=True)
    finally:
        g.close()
    print("FAIL" if failures else "PASS", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
