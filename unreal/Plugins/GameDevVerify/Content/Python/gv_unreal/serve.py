"""A warm editor: gv-unreal warm starts a headless editor with -ExecCmds "py gv_run.py serve IDLE", and it stays
open, running one check at a time as gv-unreal asks for them (Saved/gv_serve/request.json), so a gate's checks
share one editor start. Each check runs as it does in an editor someone has open (live.run: same checks, configs
and reports); its answer goes to reply.json, its GV| lines to the log, where gv-unreal reads them. It quits on a
"stop" request, or by itself after IDLE seconds with none."""
import asyncio
import json
import os
import time

import unreal

from gv_unreal import common, live

state = {"loop": None, "task": None, "id": "", "last": 0.0, "idle": 300.0, "handle": None}


def folder():
    return os.path.join(common.project(), "Saved", "gv_serve")


def write_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(path + ".tmp", path)


def start(idle="300"):
    os.makedirs(folder(), exist_ok=True)
    state["idle"] = float(idle)
    state["last"] = time.time()
    state["loop"] = asyncio.new_event_loop()
    state["handle"] = unreal.register_slate_post_tick_callback(tick)
    with open(os.path.join(folder(), "ready"), "w", encoding="utf-8") as fh:
        fh.write(str(os.getpid()))
    unreal.log("GV| warm editor ready")
    unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")


def quit_editor():
    unreal.unregister_slate_post_tick_callback(state["handle"])
    for name in ("ready", "request.json"):
        path = os.path.join(folder(), name)
        if os.path.exists(path):
            os.remove(path)
    unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
    unreal.SystemLibrary.quit_editor()


def tick(_delta):
    loop = state["loop"]
    if state["task"] is not None:
        loop.call_soon(loop.stop)  # one turn of the check's event loop per editor tick
        loop.run_forever()
        if state["task"].done():
            try:
                result = state["task"].result()
            except Exception as e:  # noqa: BLE001 - the answer says so; gv-unreal reports it as not run
                result = {"exit": 2, "error": "%s: %s" % (type(e).__name__, e)}
            if result.get("error"):
                unreal.log_error("GV| " + result["error"])
            unreal.log("GV| GV-DONE " + state["id"])
            unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
            write_json(os.path.join(folder(), "reply.json"), {"id": state["id"], "code": result.get("exit", 2),
                                                               "error": result.get("error", "")})
            state["task"], state["last"] = None, time.time()
        return
    request = os.path.join(folder(), "request.json")
    if not os.path.exists(request):
        time.sleep(0.05)  # waiting: the fixed time step would otherwise run the editor flat out
        if time.time() - state["last"] > state["idle"]:
            unreal.log("GV| warm editor: idle, quitting")
            quit_editor()
        return
    try:
        with open(request, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return  # still being written
    os.remove(request)
    args = [str(a) for a in data.get("args", [])]
    state["id"] = str(data.get("id", ""))
    if not args or args[0] == "stop":
        unreal.log("GV| warm editor: stopping")
        quit_editor()
        return
    check, rest = args[0], args[1:]
    config = ""
    if "--config" in rest:
        i = rest.index("--config")
        config = rest[i + 1] if i + 1 < len(rest) else ""
        rest = rest[:i] + rest[i + 2:]
    unreal.log("GV| GV-START " + state["id"])
    state["task"] = state["loop"].create_task(live.run(check, config, " ".join(rest), warm=True))
