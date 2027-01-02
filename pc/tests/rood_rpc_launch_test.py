#!/usr/bin/env python3
"""Games launched by rood_rpc: one launched from a short-lived thread survives that thread, and one whose script ends on an exception without
closing it does not outlive the script.

    python3 pc/tests/rood_rpc_launch_test.py

PR_SET_PDEATHSIG (rood_rpc._die_with_parent) follows the thread that forked the child: set for a launch from a worker thread it would signal
the game the moment that thread ended, mid-run (the shape of an earlier exit bug, and snapshot_equivalence launches from a thread pool). So:
  - a game launched in a thread that then ends is still answering afterwards (and closes cleanly);
  - a script (a child process) that launches a game from its main thread and raises leaves no game running (PDEATHSIG, SIGTERM);
  - the same from a thread of that script: the game is reaped when the script ends (the atexit reaper);
  - a process started by rood_rpc.spawn (player_start_smoke starts the executable its own way) goes with its script too, when that raises and when it is
    killed (SIGKILL: nothing of the script runs any more).
And a game a test launches by itself, outside run.py (which names a folder for each), has its own folders for what the player owns: nothing under the
checkout's pc/user is written, made or changed (its plugins' settings above all)."""
import os
import pathlib
import subprocess
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pc/tools"))
from rood_rpc import Game  # noqa: E402

failures = []


def check(ok, what):
    print(("ok:   " if ok else "FAIL: ") + what, flush=True)
    if not ok:
        failures.append(what)
    return ok


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # (a zombie of ours is gone for this purpose)
        return pathlib.Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except OSError:
        return False


def gone_within(pid, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not alive(pid):
            return True
        time.sleep(0.2)
    return not alive(pid)


SCRIPT = """
import os, sys, threading
sys.path.insert(0, %r)
from rood_rpc import Game, spawn
if sys.argv[1] in ("spawn", "killed"):
    print(spawn(["sleep", "300"], stdout=2).pid, flush=True)
    if sys.argv[1] == "killed":
        os.kill(os.getpid(), 9)
    raise RuntimeError("the script ends without ending what it started")
if sys.argv[1] == "thread":
    box = []
    t = threading.Thread(target=lambda: box.append(Game.launch(fast=True)))
    t.start(); t.join()
    g = box[0]
else:
    g = Game.launch(fast=True)
print(g.processes[0].pid, flush=True)
raise RuntimeError("the script ends without closing its game")
""" % str(ROOT / "pc/tools")


OWN = ("ROOD_PLUGIN_DATA", "ROOD_IMGUI_INI", "ROOD_LIGHTS", "ROOD_PREFABS", "ROOD_PLUGINS", "ROOD_USER_DATA", "ROOD_PHOTOS", "ROOD_MATERIALS_BAKED")


def player_files():
    return {str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in (ROOT / "pc/user").rglob("*") if p.is_file()}


def own_folders():
    """A launch as by a test run by itself: run.py's folders taken out of the environment."""
    kept = {name: os.environ.pop(name) for name in OWN if name in os.environ}
    before = player_files()
    try:
        g = Game.launch(fast=True)
        env = dict(e.split("=", 1) for e in pathlib.Path(f"/proc/{g.processes[0].pid}/environ").read_text().split("\0") if "=" in e)
        try:
            g.run(1200)
        finally:
            g.close()
    finally:
        os.environ.update(kept)
    user = str(ROOT / "pc/user")
    inside = [name for name in OWN if not env.get(name) or os.path.abspath(env[name]).startswith(user)]
    check(not inside, f"run by itself, a test's game has folders of its own ({len(OWN)}; in the player's: {inside})")
    after = player_files()
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    check(not changed, f"and the player's files (pc/user, {len(before)}) are as they were ({changed[:3]})")


def main():
    # 1. a game launched from a thread that ends is still there
    box = []
    t = threading.Thread(target=lambda: box.append(Game.launch(fast=True)))
    t.start()
    t.join()
    g = box[0]
    pid = g.processes[0].pid
    time.sleep(1.5)
    check(alive(pid), "a game launched from a short-lived thread is running after the thread ended")
    try:
        state = g.call("status")
        check("vsync" in state, f"and answers (vsync {state.get('vsync')})")
        g.run(5)
    finally:
        g.close()
    check(gone_within(pid, 10), "and closes cleanly")
    # 2. a script that ends on an exception takes its game with it
    for mode in ("main", "thread", "spawn", "killed"):
        done = subprocess.run([sys.executable, "-c", SCRIPT, mode], capture_output=True, text=True, timeout=300)
        lines = done.stdout.split()
        if not lines:
            check(False, f"{mode}: the script printed no pid ({done.stderr[-200:]})")
            continue
        gpid = int(lines[0])
        check(done.returncode != 0, f"{mode}: the script ended {'by SIGKILL' if mode == 'killed' else 'on its exception'}")
        check(gone_within(gpid, 10), f"{mode}: its game is gone within 10 s of the script's end")
        if alive(gpid):
            os.kill(gpid, 9)
    own_folders()
    print("FAIL" if failures else "PASS")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
