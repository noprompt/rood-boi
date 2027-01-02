#!/usr/bin/env python3
"""A save state after an equipment change in the original equip menu: saved, resumed, and played.

    python3 pc/tests/save_after_swap_smoke.py [--card pc/build/test-saves]

From the save room (ui_menus off, MENU3: Triangle, Items, Equip, the row, the list row, then the menu closed, as ui_equip_smoke.py drives
it): the weapon changed to another one-handed one, then to a two-handed one (the shield comes off), then the shield put on again (the
two-handed weapon comes off), then the first weapon from bare hands. After each change a state is saved (a model given up leaves its
record in Ashley's block with its pointers: snapshot_actor.h snapshot_actor_weapon_records), resumed in another process, the same
equipment models found there, a few seconds played (walking), and a state saved again from the resumed game.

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
os.environ.pop("ROOD_SETTINGS", None)
import ui_equip_smoke as equip  # noqa: E402
from rood_rpc import Game, save_copy  # noqa: E402
from test_saves import default_save  # noqa: E402


def models(game):
    """Each weapon roster slot: its model id, or None (empty)."""
    return [game.value(f"vs_battle_wepModels[{i}]->modelId") if game.value(f"vs_battle_wepModels[{i}]") else None for i in range(2)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card", default=str(default_save()))
    ap.add_argument("--out")
    args = ap.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no memory card", args.card)
        return 77
    out = pathlib.Path(args.out).resolve() if args.out else pathlib.Path(tempfile.mkdtemp(prefix="save-after-swap-"))
    out.mkdir(parents=True, exist_ok=True)
    card = out / "card1.mcd"
    save_copy(args.card, card)
    lights = pathlib.Path(tempfile.mkdtemp(prefix="lights-", dir=out))
    env = {"ROOD_WINDOW": "960x720", "ROOD_LIGHTS": str(lights), "ROOD_GI": "0", "ROOD_AUDIO": "none", "ROOD_TEST": "1"}
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)
        return ok

    def resume(state, name, want):
        game = Game.launch(snapshot=str(state), log=out / f"{name}.log", extra_env=env, socket_path=str(out / f"{name}.sock"))  # (the first game still runs)
        try:
            game.pause()
            check(models(game) == want, f"{name}: resumed with the same weapon and shield models ({models(game)}, saved {want})")
            for button in ("up", "left", "down", "right"):  # a few seconds walked
                game.call("input", buttons=[button], vsyncs=45)
                game.run(45)
            check(game.state()["room"] is not None, f"{name}: played {4 * 90} vsyncs after the resume")
            again = out / f"{name}-again.snap"
            game.call("snapshot", action="save", path=str(again))
            check(again.exists() and again.stat().st_size > 0, f"{name}: a state saved again from the resumed game")
        finally:
            game.close()

    a = equip.Session("original", out, card, env, False)
    try:
        cases = equip.plan(a.inv(), a.idx())
        if cases is None:
            print("SKIP: the card needs two one-handed weapons (one equipped), a two-handed one and a shield equipped")
            return 77
        for name, part, item in cases[:4]:
            err = a.original_open_equip()
            row = None if err else equip.list_row(a.inv(), a.idx(), part, item)
            if not err and row is None:
                err = f"inventory {item} has no list row"
            err = err or a.original_equip(part, row) or a.original_close()
            if not check(err is None, f"{name}: the equip menu (row {row}) {err or ''}"):
                break
            a.settle()
            a.game.pause()
            want = models(a.game)
            state = out / f"case-{len(list(out.glob('case-?.snap')))}.snap"
            try:
                a.game.call("snapshot", action="save", path=str(state))
                saved = True
            except Exception as e:  # (the refusal's words)
                saved = False
                print(f"       {e}")
            if check(saved, f"{name}: a state saved after the change (models {want})"):
                resume(state, state.stem, want)
            a.game.run(2)
    finally:
        a.close()
    if not args.out:
        shutil.rmtree(out, ignore_errors=True)
    print("PASS" if not failures else f"FAIL: {len(failures)} check(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
