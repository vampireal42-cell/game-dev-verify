"""Entry point gv-unreal runs inside the editor: UnrealEditor-Cmd PROJECT -run=pythonscript -script="gv_run.py CHECK ..."
(or -ExecCmds "py gv_run.py CHECK ..." for the checks that need the editor ticking). Unreal puts this plugin's
Content/Python on sys.path. The toolset (gv_unreal.toolset) runs the same checks inside an open editor."""
import sys

from gv_unreal import dispatch

argv = sys.argv[1:]
dispatch.run(argv[0] if argv else "", argv[1:])
