"""Entry point gv-unreal runs inside the editor: UnrealEditor-Cmd PROJECT -run=pythonscript -script="gv_run.py CHECK ...".
Unreal puts this plugin's Content/Python on sys.path. Writes its results as JSON (--out); gv-unreal reads them
with the log and writes the report."""
import sys
import traceback

import unreal


def main(argv):
    check = argv[0] if argv else ""
    try:
        if check == "load":
            from gv_unreal import load
            load.run(argv[1:])
        else:
            unreal.log_error("GV| unknown check: %s" % check)
    except Exception:  # noqa: BLE001 - reported, not swallowed: gv-unreal sees "GV| failed"
        for line in traceback.format_exc().splitlines():
            unreal.log_error("GV| " + line)
        unreal.log_error("GV| failed")


main(sys.argv[1:])
