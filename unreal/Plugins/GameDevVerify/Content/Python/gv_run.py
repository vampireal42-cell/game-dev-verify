"""Entry point gv-unreal runs inside the editor: UnrealEditor-Cmd PROJECT -run=pythonscript -script="gv_run.py CHECK ..."
(or -ExecCmds "py gv_run.py CHECK ..." for the checks that need the editor ticking). Unreal puts this plugin's
Content/Python on sys.path. The toolset (gv_unreal.toolset) runs the same checks inside an open editor."""
import sys

from gv_unreal import dispatch

argv = sys.argv[1:]
if argv and argv[0] == "serve":  # gv-unreal warm: stay open and run checks as they're asked for
    from gv_unreal import serve
    serve.start(argv[1] if len(argv) > 1 else "300")
else:
    dispatch.run(argv[0] if argv else "", argv[1:])
