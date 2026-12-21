"""Runs one check by name: the same for gv-unreal (headless, gv_run.py) and the toolset (an open editor)."""
import traceback

import unreal

from gv_unreal import common

CHECKS = ("blueprint", "input", "assets", "level", "audio", "shots", "physics", "anim", "ui", "save", "measure", "startup", "data", "pieces", "sheet", "fit", "coop", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch")
# Checks that need the editor running (ticks, physics, navigation): they call common.done() themselves.
EDITOR = ("level", "shots", "sheet", "coop", "physics", "ui", "save", "monkey", "determinism", "replay", "bot", "perf", "soak", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch")
PLAY = ("monkey", "determinism", "replay", "bot")
# Played on fixed 1/60 s frames: the play checks, and physics (a probe ball passes a thick wall on one slow frame).
FIXED_STEP = PLAY + ("physics", "perf", "soak", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch")
MEASURED = ("perf", "soak")  # played like PLAY, measured as they go
ALL = ("load",) + CHECKS + PLAY + MEASURED


def run(check, argv):
    """Starts the check. Ones in EDITOR finish over later ticks; the rest are over when this returns."""
    try:
        if check == "load":
            from gv_unreal import load
            load.run(argv)
            common.done()
        elif check in MEASURED:
            from gv_unreal import perf
            perf.run(argv, check)
        elif check in PLAY:
            from gv_unreal import play
            play.run(argv, check)
        elif check in CHECKS:
            module = __import__("gv_unreal." + check, fromlist=["run"])
            module.run(argv)
            if check not in EDITOR:
                common.done()
        else:
            unreal.log_error("GV| unknown check: %s" % check)
            common.done()
    except Exception:  # noqa: BLE001 - reported, not swallowed: gv-unreal sees "GV| failed"
        for line in traceback.format_exc().splitlines():
            unreal.log_error("GV| " + line)
        unreal.log_error("GV| failed")
        common.done()
