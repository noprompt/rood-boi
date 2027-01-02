#!/usr/bin/env python3
"""The weapons' palettes kept by owner (main.c _weaponPalettes): each weapon model's palette an image of its own, as wide as its colours
(48 or 96), made with the model and given up with it; drawn by its word, with the colours of its actor's bank slot (4 + w / 2 at
160 + 48 x (w & 1)), where the game keeps and fades them.

    python3 pc/tests/palette_weapons_smoke.py [--card pc/build/test-saves]

After each step: every weapon model the game holds has its image ("palette.weapon.<w>", kind palette, as wide as the model's colours) and
no other weapon palette is held; each image holds its colours from its actor's slot; no draw read a colour given up; and nobody but the
image wrote into it (boot_sdk.c pc_image_guard_write, fatal in a test run). Steps, from the save room:

- Ashley's weapon changed again and again from the equip menu's sequence (the QoL weapon slots, RPC weapon_slots): a one-handed one,
  a two-handed one (its shield given up: no shield beside a two-handed weapon) and back;
- a fight with enemies holding a weapon and a shield (28/6);
- a state saved in the fight (after the swaps) and resumed: the same images with the same colours (the frame is not compared: a fight
  resumed here differs from the one that saved it by an enemy's pose, on main too);
- Mark Trap cast there with them in view (its palettes into rows 241 to 244), then a rewind to before it: the same images as at the mark;
- an enemy taken away the game's way (RPC spawn_enemy remove: its models and weapons given up).

Frame-based waits only (RPC step counts).
"""
import argparse
import os
import pathlib
import sys
import tempfile

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
os.environ.pop("ROOD_TEST_SNAPSHOT_DIR", None)
from checkpoints import launch_at  # noqa: E402
from test_saves import default_save  # noqa: E402
from rood_rpc import Game, save_copy  # noqa: E402

WEAPON, BLADE, BLADES = 32, 44, 0x280  # vs_main_inventory: a weapon's record, a blade's, the blades' offset (model_images_smoke.py)
MARK_TRAP = 241
FIGHT = (28, 6)


def two_handed(category):
    return (0x1D4 >> (category - 1)) & 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(tempfile.mkdtemp(prefix="palette-weapons-"))
    save_copy(args.card, out / "card1.mcd")
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    def weapons(game, step):
        """The invariant; returns the images held (name -> width)."""
        held = {e["name"]: e for e in game.call("images", allocations=True)["live"]
                if e["name"].startswith("palette.weapon.") and not e.get("retiring")}
        models = {}
        for w in range(20):
            if game.data(f"vs_battle_wepModels[{w}]", 8) != bytes(8):
                models[w] = game.field(f"vs_battle_wepModels[{w}]->nClutColors").value
        want = {f"palette.weapon.{w}": n for w, n in models.items()}
        got = {name: e["w"] for name, e in held.items()}
        check(got == want, f"{step}: each weapon model has its palette image, as wide as its colours ({got}, models {models})")
        check(all(e["h"] == 1 and e["kind"] == 2 for e in held.values()), f"{step}: the images are palettes of one row")
        wrong, held_words = [], {}
        for w, n in models.items():
            row = np.frombuffer(game.data("_clutBuffer", 512, (4 + w // 2) * 512), "<u2")
            first = 160 + 48 * (w & 1)
            words = game.call("images", read={"name": f"palette.weapon.{w}", "w": n, "h": 1})["words"]
            held_words[f"palette.weapon.{w}"] = list(words)
            if list(words) != [int(x) for x in row[first:first + n]]:
                wrong.append(w)
        check(not wrong, f"{step}: each image holds its colours from its actor's slot (wrong: {wrong})")
        check(game.call("render_stats")["palette_reads_released"] == 0, f"{step}: no draw read a colour given up")
        return held_words

    env = {"ROOD_AUDIO": "none", "ROOD_GI": "0", "ROOD_TEST": "1"}
    game = launch_at("save_room", card=out / "card1.mcd", fast=True, log=out / "game.log", extra_env=env)
    try:
        game.call("graphics", interpolate=False)
        game.run(30)
        weapons(game, "save room")

        inventory = game.data("vs_main_inventory", 0x540)
        owned = [i for i in range(8) if inventory[i * WEAPON + 1]]
        category = {i: inventory[BLADES + (inventory[i * WEAPON + 1] - 1) * BLADE + 3] for i in owned}
        equipped = game.call("weapon_slots")["equipped"]
        one = [i for i in owned if i != equipped and not two_handed(category[i])]
        two = [i for i in owned if two_handed(category[i])]
        if check(one and two, f"equipment: the card has another one-handed weapon and a two-handed one (weapons {owned})"):
            game.call("weapon_slots", enabled=True)
            for weapon, slot in ((equipped, 1), (one[0], 2), (two[0], 3)):
                game.store(f"vs_main_inventory.weapons[{weapon}].gems[3]", slot)  # (the weapon's quick-swap slot, as the mod writes it)
            for turn in range(2):
                for button, weapon in (("triangle", one[0]), ("square", two[0]), ("circle", equipped)):
                    game.call("input", buttons=["l2", "r2"], vsyncs=90)
                    game.run(25)
                    game.call("input", buttons=[button], vsyncs=3)
                    for _ in range(80):
                        game.run(6)
                        w = game.call("weapon_slots")
                        if not w["loading"] and w["field_mode"] == 1:
                            break
                    check(w["equipped"] == weapon, f"equipment {turn + 1}: weapon {weapon} equipped ({w['equipped']})")
                    game.run(10)
                    held = weapons(game, f"equipment {turn + 1}, weapon {weapon}")
                    if weapon == two[0]:
                        check("palette.weapon.1" not in held, f"equipment {turn + 1}: the two-handed weapon's shield given up ({sorted(held)})")
            game.call("weapon_slots", enabled=False)

        game.call("room_goto", zone=FIGHT[0], room=FIGHT[1], enemies=True, scripts=False)
        for _ in range(100):
            game.run(20)
            if game.call("room_goto", action="status")["phase"] in (0, 4):
                break
        game.run(120)
        held = weapons(game, f"fight {FIGHT}")
        enemies = sorted({int(n.rsplit(".", 1)[1]) // 2 for n in held} - {0})
        check(any(f"palette.weapon.{a * 2}" in held and f"palette.weapon.{a * 2 + 1}" in held for a in enemies),
              f"fight {FIGHT}: an enemy holds a weapon and a shield ({sorted(held)})")

        game.pause()
        state = out / "fight.snap"
        game.call("snapshot", action="save", path=str(state))
        before = weapons(game, "the state saved")

        game.mark()
        check(game.call("action", id=MARK_TRAP, actor=0)["accepted"], "Mark Trap starts")
        for v in range(0, 480, 40):
            game.run(40)
            weapons(game, f"Mark Trap, {v + 40} vsyncs")
        game.rewind()
        game.run(2)
        check(weapons(game, "rewound to the mark") == before, "the rewind holds the images it held at the mark")

        if enemies:
            game.call("spawn_enemy", action="remove", slot=enemies[0])
            game.run(120)
            held = weapons(game, f"enemy {enemies[0]} taken away")
            check(not any(n in held for n in (f"palette.weapon.{enemies[0] * 2}", f"palette.weapon.{enemies[0] * 2 + 1}")),
                  f"enemy {enemies[0]} taken away: its weapons' palettes given up ({sorted(held)})")
    finally:
        game.close()

    resumed = Game.launch(snapshot=str(state), log=out / "resumed.log", extra_env=env)
    try:
        resumed.pause()
        resumed.call("graphics", interpolate=False)
        check(weapons(resumed, "resumed") == before, "the resumed state holds the same weapon palettes, with the same colours")
        resumed.run(30)
        weapons(resumed, "resumed, 30 vsyncs on")
    finally:
        resumed.close()
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
