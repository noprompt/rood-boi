#!/usr/bin/env python3
"""The game's clears of the whole texture space with owners' palettes placed: from a room with gimmicks (13/10), a Game Over and Load,
a soft reset and the credits. Each clear (the loading screen, the title's load, the credits' start) comes with the gimmicks' and weapons'
palette images given up first (main.c vs_main_givePalettesUp), so it writes into no placed palette: the guard (boot_sdk.c
pc_image_guard_write) is fatal in a test run, and the game must go on.

    python3 pc/tests/palette_clears_smoke.py [--card pc/build/test-saves]

Frame-based waits only (RPC step counts).
"""
import argparse
import os
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
os.environ.pop("ROOD_TEST_SNAPSHOT_DIR", None)
from checkpoints import launch_at  # noqa: E402
from rood_rpc import RpcError, save_copy  # noqa: E402
from test_saves import default_save  # noqa: E402

ROOM = (13, 10)  # a room with gimmicks
RESET = ["l1", "l2", "r1", "r2", "start", "select"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    ap.add_argument("--out")
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(args.out).resolve() if args.out else pathlib.Path(tempfile.mkdtemp(prefix="palette-clears-"))
    out.mkdir(parents=True, exist_ok=True)
    save_copy(args.card, out / "card1.mcd")
    log = out / "game.log"
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    def faults():
        return [line for line in log.read_text(errors="replace").splitlines() if line.startswith("image:")]

    def gimmicks(game):
        return sorted(e["name"] for e in game.call("images", allocations=True)["live"]
                      if e["name"].startswith("palette.gimmick.") and not e.get("retiring"))

    def goto(game):
        game.call("room_goto", zone=ROOM[0], room=ROOM[1], enemies=False, scripts=False)
        for _ in range(100):
            game.run(20)
            if game.call("room_goto", action="status")["phase"] in (0, 4):
                break
        game.run(120)
        held = gimmicks(game)
        check(bool(held), f"{ROOM[0]}/{ROOM[1]}: the gimmicks' palettes are placed ({held})")

    def titles():
        return log.read_text(errors="replace").count("TITLE MENU READY")

    def in_field(game, room=None, limit=2400):
        for _ in range(limit // 20):
            game.run(20)
            state = game.state()
            if game.data("vs_battle_execMode", 1)[0] == 1 and (room is None or (state["zone"], state["room"]) == room):
                return True
        return False

    def continue_game(game):
        game.press("start", vsyncs=4, settle=90)
        for _ in range(2):  # Continue, the newest save
            game.press("circle", vsyncs=3, settle=90)
        return in_field(game)

    env = {"ROOD_AUDIO": "none", "ROOD_GI": "0", "ROOD_TEST": "1"}
    game = launch_at("save_room", card=out / "card1.mcd", fast=True, log=log, extra_env=env)
    try:
        game.run(30)
        room = (game.state()["zone"], game.state()["room"])

        # Game Over, then Load from its menu: the loading screen clears the whole space
        goto(game)
        game.store("vs_battle_actors[0]->stats->currentHP", 0)
        over = False
        for _ in range(600):
            game.run(10)
            if game.value("vs_battle_submenuStates[7]") == 2:
                over = True
                break
        check(over, "game over: the Game Over screen's LOAD menu opened")
        for _ in range(40):  # the LOAD menu: the card, then the newest save
            game.press("circle", vsyncs=3, settle=60)
            state = game.state()
            if game.data("vs_battle_execMode", 1)[0] == 1 and (state["zone"], state["room"]) == room:
                break
        check(in_field(game, room), f"game over: Load brought back the save's room {room}")
        check(not faults(), f"game over: no image fault ({faults()[:2]})")

        # a soft reset: the title's load clears the whole space
        goto(game)
        since = titles()
        game.call("input", buttons=RESET, vsyncs=6)
        for _ in range(200):
            game.run(30)
            if titles() > since:
                break
        check(titles() > since, "soft reset: the title")
        check(not faults(), f"soft reset: no image fault ({faults()[:2]})")
        check(continue_game(game), "soft reset: Continue")

        # the credits: their start clears the whole space
        goto(game)
        check(game.call("ending")["requested"], "the ending requested from the field")
        game.run(900)
        frames = game.value("vs_ending_creditsElapsedFrames")
        check(frames > 600, f"the credits run ({frames} frames)")
        check(not faults(), f"the credits: no image fault ({faults()[:2]})")
    except RpcError as e:
        check(False, f"the game went on ({e}; {faults()[:2]})")
    finally:
        game.close()
    if not args.out:
        shutil.rmtree(out, ignore_errors=True)
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
