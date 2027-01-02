#!/usr/bin/env python3
"""An event's picture (a GIM image set: game/battle/gim_images.zig) is given up once no event is left to release it.

    python3 pc/tests/event_picture_smoke.py [--card pc/build/test-saves] [--frames DIR]

The Wine Cellar's scene in 19/0 shows gim.28 (page 0x1B) and leaves for 9/12 with it still held: 9/12's own event goes on showing it and
releases it, unless the story has passed it (story step 8 on), when it ends at once. The game never plays 19/0 then (9/11's door leads
straight to 9/12), but a warp with the scripts on does (the Room Browser, RPC room_goto), and the picture stayed: its page held, its
image over the page the next effect takes (9/1's effect.232.3), which the image table refuses.

  story    at step 7, as the game plays it, watched and skipped (Start): the picture goes over to 9/12 held, its event releases it
  late     at step 10: 9/12's event ends at once, and the picture is given up as the field begins; then 9/1 with its scripts has
           effect.232.3 at its page, with no image fault

--frames writes the scenes' pictures (one every 60 vsyncs) for a comparison between two builds."""
import argparse
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
sys.path.insert(0, str(ROOT / "pc/tests"))
from analog_common import field_game  # noqa: E402
from rood_rpc import RpcError, save_copy  # noqa: E402
from test_saves import default_save  # noqa: E402

STEP = 130  # the story step's flag
PICTURE, PAGE = "gim.28", 27
CELL = [16, 0, 16, 0]
LIMIT = 9000  # vsyncs a scene may take (19/0's is about 1,900)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--card", default=str(default_save()))
    parser.add_argument("--frames")
    args = parser.parse_args()
    if not pathlib.Path(args.card).exists():
        print("SKIP: no saves", args.card)
        return 77
    out = pathlib.Path(tempfile.mkdtemp(prefix="event-picture-"))
    frames = pathlib.Path(args.frames) if args.frames else None
    failures = []

    def check(ok, message):
        print(("ok:   " if ok else "FAIL: ") + message, flush=True)
        if not ok:
            failures.append(message)

    def scene(tag, step, skip):
        card = out / f"{tag}.mcd"
        save_copy(args.card, card)
        (out / tag).mkdir()
        game = field_game(out / tag, card)
        log = out / tag / "game.log"

        def live():
            return {e["name"]: e for e in game.call("images", allocations=True)["live"]}

        def held():
            e = live().get(PICTURE)
            return e is not None and not e.get("retiring")

        def faults():
            return [line for line in log.read_text(errors="replace").splitlines() if line.startswith("image:")]

        try:
            game.store_data("vs_main_stateFlags", bytes([step]), offset=STEP)
            game.call("room_goto", zone=19, room=0, enemies=False, scripts=True, cell=CELL)
            shown = carried = ended = False
            pressed = 0
            for n in range(LIMIT // 4):
                game.run(4)
                state = game.state()
                room = (state["zone"], state["room"])
                event = game.value("vs_event_playbackPhase")
                if frames and room in ((19, 0), (9, 12)) and n % 15 == 0:
                    frames.mkdir(parents=True, exist_ok=True)
                    game.screenshot(frames / f"{tag}-{n * 4:05d}.png")
                shown |= room == (19, 0) and held()
                carried |= room == (9, 12) and event != 0 and held()
                if skip and room == (19, 0) and shown and pressed < 1:
                    pressed += 1
                    game.press("start", vsyncs=4, settle=0)
                if room == (9, 12) and event == 0 and game.value("vs_battle_execMode") == 1:
                    ended = True
                    break
                if event and n % 8 == 0 and room == (9, 12):
                    game.press("circle", vsyncs=2, settle=0)  # (its dialogue)
            check(shown and ended, f"{tag}: 19/0's event loaded its picture, and the scene ended in the field of 9/12 (shown {shown}, ended {ended})")
            check(carried, f"{tag}: the picture went over to 9/12 held, its event running")
            for _ in range(8):  # (the retirement's frames; the warp's arrival puts the pause back, which ends the step it falls in)
                game.run(4)
            left = sorted(name for name in live() if name.startswith("gim."))
            page = game.value(f"vs_render_legacyTexturePageReservations[{PAGE}]")
            check(not left and game.value("vs_render_gimLayers") in (0, None) and page == 0,
                  f"{tag}: the field holds no picture and no page of it ({left}, page {PAGE} reservation {page})")
            if step == 10:
                game.call("room_goto", action="clear")
                game.call("room_goto", zone=9, room=1, enemies=False, scripts=True)
                effect = None
                try:
                    for _ in range(400):
                        game.run(4)
                        effect = live().get("effect.232.3")
                        if effect:
                            break
                except RpcError:
                    pass
                check(effect is not None and (effect["x"], effect["y"]) == (704, 256) and not faults(),
                      f"{tag}: then 9/1's effect has its page ({effect}), no image fault ({faults()[:1]})")
            else:
                check(not faults(), f"{tag}: no image fault ({faults()[:1]})")
        finally:
            game.close()

    scene("story", 7, False)
    scene("story-skipped", 7, True)
    scene("late", 10, False)
    if failures:
        print(f"FAIL event picture: {len(failures)} check(s)")
        return 1
    print("event_picture_smoke: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
