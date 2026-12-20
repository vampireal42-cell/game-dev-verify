"""Runs a check inside the Unreal editor someone has open (for the GameDevVerify toolset on Unreal's MCP server),
instead of in a headless editor started by gv-unreal: no restart, and the project can stay open.
Same checks, configs and reports (reports/gv/NAME.md, .json). The differences:
- it refuses while play in editor runs, and, for the checks that open maps, while a map has unsaved changes
  (opening another map would lose them); the map that was open is opened again afterwards
- the play checks and physics switch on the engine's fixed frame rate (60) for their run, and back
- shots renders through the editor's own renderer"""
import asyncio
import contextlib
import importlib.util
import io
import json
import os

import unreal

from gv_unreal import common, dispatch

# Checks that only read assets: everything else opens maps (and so needs the open one saved).
NO_MAPS = ("blueprint", "input", "assets", "anim")


def editor_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def playing():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world() is not None


def dirty_maps():
    try:
        return [p.get_name() for p in unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages()]
    except Exception:  # noqa: BLE001
        return []


def engine():
    """The running engine object (Python has no unreal.Engine class to look it up by)."""
    for path in ("/Engine/Transient.UnrealEdEngine_0", "/Engine/Transient.GameEngine_0"):
        e = unreal.find_object(None, path)
        if e is not None:
            return e
    return None


def configured_frame_rate(project):
    """Fixed frame rate (on, rate) as the project's Config/DefaultEngine.ini sets it; the engine's default is off, 30."""
    use, rate = False, 30.0
    path = os.path.join(project, "Config", "DefaultEngine.ini")
    if os.path.exists(path):
        section = ""
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("["):
                    section = line
                elif section == "[/Script/Engine.Engine]" and "=" in line:
                    key, value = line.split("=", 1)
                    if key.strip() == "bUseFixedFrameRate":
                        use = value.strip().lower() == "true"
                    elif key.strip() == "FixedFrameRate":
                        rate = float(value)
    return use, rate


def log_path():
    """The editor's log file: -abslog=PATH when it was started with one, else Saved/Logs/PROJECT.log."""
    import re
    m = re.search(r'-abslog=("([^"]+)"|(\S+))', unreal.SystemLibrary.get_command_line(), re.I)
    if m:
        return m.group(2) or m.group(3)
    folder = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_log_dir())
    name = os.path.splitext(os.path.basename(unreal.Paths.get_project_file_path()))[0]
    return os.path.join(folder, name + ".log")


def wrapper():
    """gv-unreal.py, for the parts of a check that run outside the editor (reading load's log)."""
    path = os.path.join(common.tools_dir(), "gv-unreal.py")
    spec = importlib.util.spec_from_file_location("gv_unreal_wrapper", path)
    module = importlib.util.module_from_spec(spec)
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(module)
    return module


def crashed(log, start):
    """A Python error from game-dev-verify's code in the log since START (the traceback), or "". A check that
    fails inside a tick never says it's done, so the tool would wait out its timeout without this."""
    unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
    try:
        with open(log, encoding="utf-8", errors="replace") as fh:
            fh.seek(start)
            text = fh.read()
    except OSError:
        return ""
    lines = [l.split("LogPython: Error: ", 1)[1] for l in text.splitlines() if "LogPython: Error: " in l]
    if not any("gv_unreal" in l for l in lines):
        return ""
    if not any("Error" in l or "failed" in l for l in lines[-3:]) and len(lines) < 4:
        return ""
    return "\n".join(l.replace("GV| ", "") for l in lines[-25:])


def verdict(project, check):
    """The report the check wrote: (exit code as gv-unreal gives it, report data)."""
    marker = os.path.join(project, "reports", "gv", ".last")
    if not os.path.exists(marker):
        return 2, None
    with open(marker, encoding="utf-8") as fh:
        path = fh.read().strip()
    if os.path.basename(path) != check + ".json" or not os.path.exists(path):
        return 2, None
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("count", 0) == 0:
        return 2, data
    levels = ("fail", "warn") if data.get("fail_on") == "warn" else ("fail",)
    return (1 if any(f["level"] in levels for f in data.get("findings", [])) else 0), data


async def run(check, config="", options="", timeout=900.0, warm=False):
    """Runs CHECK with CONFIG (a path in the project, as for gv-unreal) and OPTIONS (e.g. "--accept yard"). Returns
    {"check", "exit": 0 passed | 1 failed | 2 not run, "verdict", "findings", "lines", "looked_at", "report"} or
    {"check", "exit": 2, "error"}. WARM: in gv-unreal's warm editor, where nobody edits: maps changed by an
    earlier check don't stop this one, and the frame step is already fixed (-UseFixedTimeStep)."""
    project = common.project()
    if check not in dispatch.ALL:
        return {"check": check, "exit": 2, "error": "unknown check %r: one of %s" % (check, ", ".join(dispatch.ALL))}
    if playing():
        return {"check": check, "exit": 2, "error": "play in editor is running: stop it first (the checks start their own)"}
    if check not in NO_MAPS and not warm and dirty_maps():
        return {"check": check, "exit": 2, "error": "these maps have unsaved changes: %s. %s opens other maps, so save them first (or run it headless: tools/gv-unreal.sh %s)" % (
            ", ".join(dirty_maps()), check, check)}
    argv = ([] if not config else ["--config", config]) + [a for a in options.split() if a]
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    marker = os.path.join(folder, ".last")
    if os.path.exists(marker):
        os.remove(marker)
    if check == "load":
        out = os.path.join(folder, "load_unreal.json")
        if os.path.exists(out):
            os.remove(out)
        argv = ["--out", out.replace("\\", "/")] + [a for a in options.split() if a]
    if check == "shots":
        new = os.path.join(folder, "shots", "new")
        if os.path.isdir(new):
            for f in os.listdir(new):
                os.remove(os.path.join(new, f))
    opened = editor_world().get_outermost().get_name()
    loop = asyncio.get_running_loop()
    finished = loop.create_future()

    def done():
        loop.call_soon_threadsafe(lambda: finished.done() or finished.set_result(True))

    log = log_path()
    unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
    log_from = os.path.getsize(log) if os.path.exists(log) else 0
    os.environ["GV_LOG"] = log
    eng = engine() if check in dispatch.FIXED_STEP and not warm else None
    if eng is not None:  # every frame exactly 1/60 s, as -UseFixedTimeStep -FPS=60 does headless
        common.set_by_name(eng, "bUseFixedFrameRate", True)
        common.set_by_name(eng, "FixedFrameRate", 60.0)
    common.LIVE_DONE = done
    try:
        dispatch.run(check, argv)
        waited = 0.0
        while not finished.done():
            await asyncio.wait([finished], timeout=1.0)
            waited += 1.0
            crash = crashed(log, log_from)
            if crash:
                common.LIVE_DONE = None  # the check's own handler may still call done(): not into a finished call
                return {"check": check, "exit": 2, "error": "the check failed with a Python error:\n" + crash}
            if waited > timeout:
                return {"check": check, "exit": 2, "error": "the check ran past %d s" % timeout}
    finally:
        common.LIVE_DONE = None
        if eng is not None:  # back to the project's setting (Python can't read the value it had)
            use, rate = configured_frame_rate(project)
            common.set_by_name(eng, "bUseFixedFrameRate", use)
            common.set_by_name(eng, "FixedFrameRate", rate)
        if playing():
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
            for _ in range(60):
                await asyncio.sleep(0.05)
                if not playing():
                    break
        if editor_world().get_outermost().get_name() != opened and opened.startswith("/Game/"):
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(opened)
    if check == "load":
        unreal.SystemLibrary.execute_console_command(None, "FLUSHLOG")
        with open(log, encoding="utf-8", errors="replace") as fh:
            fh.seek(log_from)
            text = fh.read()
        w = wrapper()
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            results = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {"assets": []}
            assets = results.get("assets", [])
            kinds = {}
            for a in assets:
                kinds[a["class"]] = kinds.get(a["class"], 0) + 1
            w.report(project, "load", {"count": len(assets), "findings": w.read_load(text, results),
                                       "lines": ["%d asset(s): %s" % (len(assets), ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])))],
                                       "looked_at": "Looked at %d asset(s)." % len(assets)})
        for line in said.getvalue().splitlines():  # the verdict, in the Output Log (and to gv-unreal's warm editor)
            unreal.log("GV| " + line)
    if check == "shots" and config:
        with contextlib.redirect_stdout(io.StringIO()):
            common.core("shots").main([project, config] + [a for a in options.split() if a])
    if check == "pieces" and config:  # the editor probed; the z-fighting search and the report are the core's
        with contextlib.redirect_stdout(io.StringIO()):
            common.core("pieces").main(project, config)
    if check == "fit":  # the editor sampled the frames; the search and the report are the core's
        with contextlib.redirect_stdout(io.StringIO()):
            common.core("grip_fit").main(project, config or None, "unreal")
    if check == "sheet":  # the editor rendered the views; the marks and the report are the core's
        with contextlib.redirect_stdout(io.StringIO()):
            common.core("sheet").main(project, config or None)
    code, data = verdict(project, check)
    if data is None:
        return {"check": check, "exit": 2, "error": "the check wrote no report: see the Output Log (GV| lines)"}
    return {"check": check, "exit": code, "verdict": ("PASSED", "FAILED", "NOT RUN")[code], "looked_at": data.get("looked_at", ""),
            "findings": data.get("findings", []), "lines": data.get("lines", []), "report": os.path.join(folder, check + ".md")}
