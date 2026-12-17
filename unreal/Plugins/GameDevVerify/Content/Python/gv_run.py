"""Entry point gv-unreal runs inside the editor: UnrealEditor-Cmd PROJECT -run=pythonscript -script="gv_run.py CHECK ...".
Unreal puts this plugin's Content/Python on sys.path. Writes its results as JSON (--out); gv-unreal reads them
with the log and writes the report."""
import sys
import traceback

import unreal


CHECKS = ("input", "assets", "level", "audio", "shots", "physics", "anim", "ui", "save")
# Checks that need the editor running (ticks, physics, navigation): they say GV|done themselves.
EDITOR = ("level", "shots", "physics", "ui", "save", "monkey", "determinism", "replay", "bot")
PLAY = ("monkey", "determinism", "replay", "bot")


def main(argv):
    check = argv[0] if argv else ""
    try:
        if check == "load":
            from gv_unreal import load
            load.run(argv[1:])
        elif check in PLAY:
            from gv_unreal import play
            play.run(argv[1:], check)
        elif check in CHECKS:
            module = __import__("gv_unreal." + check, fromlist=["run"])
            module.run(argv[1:])
            if check not in EDITOR:
                unreal.log("GV|done")
        else:
            unreal.log_error("GV| unknown check: %s" % check)
    except Exception:  # noqa: BLE001 - reported, not swallowed: gv-unreal sees "GV| failed"
        for line in traceback.format_exc().splitlines():
            unreal.log_error("GV| " + line)
        unreal.log_error("GV| failed")
        unreal.log("GV|done")
        try:
            unreal.SystemLibrary.quit_editor()
        except Exception:  # noqa: BLE001
            pass


main(sys.argv[1:])
