"""gv-unreal: Game-Dev-Verify for Unreal Engine 5. Python 3.8+, standard library only.

usage: gv-unreal [--project DIR] COMMAND [args]
  load [--skip /Game/A,..]  load every asset under /Game, compile every Blueprint, open every map: missing
                         references, deleted parent classes, Blueprint compile errors, errors logged while loading
  input [CONFIG]         Enhanced Input: actions no context maps, deleted actions, shared keys, no gamepad, the
                         player input class, no rebinding
  assets CONFIG          static meshes (size, made in metres, lying down, pivot, triangles, materials, collision),
                         textures (size, power of two, mipmaps, pixel art loaded blurred) and a credits row for each
  level CONFIG           navigation built for the config's agent: goals it can't reach, doors a body doesn't fit
                         through, markers inside geometry, budgets (runs the editor, not a commandlet)
  audio CONFIG           loudness and peaks of each sound's source WAV (the shared core/audio.py), sound classes,
                         unused sounds; placed sounds with no attenuation or heard too near or too far
  physics CONFIG         plays each map: bodies that fall out of the world, start overlapping or never rest; fast
                         balls fired at thin walls and floors to find the ones they pass through
  shots CONFIG [--accept NAME|all]
                         renders each camera shot offscreen (needs a GPU) and compares it with its baseline
  anim [CONFIG]          animation sequences: on another skeleton than the mesh that plays them, no skeleton,
                         loops that jump (the last frame isn't the first), one-frame sequences, unused ones
  ui CONFIG              UMG widgets laid out at several screen sizes: off screen, text cut off, overlapping
                         buttons, small fonts, low contrast, controls a gamepad can't reach, nothing focused
  save CONFIG            the game's own save and load functions, round trip in two play sessions: values lost
  monkey CONFIG          plays the map pressing the project's Enhanced Input actions at random, one run per seed:
                         Blueprint runtime errors, NaN positions, falling out of the world; each run saved as a replay
  determinism CONFIG     the same seeded inputs twice: the first frame and actor where the runs differ
  replay CONFIG|FILE     recorded inputs played again: errors, and actors that end somewhere else
  bot CONFIG             walks to each goal along the navigation mesh with the move action: reached, stuck
  test [--filter NAME]   the project's automation tests (default filter: Project.)
  startup [CONFIG]       each map opened after an empty one: load time, memory, ~texture memory, the biggest
                         files it pulls in (default: the game's default map)
  perf CONFIG            play in the editor: time per frame (offscreen rendering included) with random inputs,
                         the slowest 5% against a budget, hitches
  soak CONFIG [--seconds N]
                         a long play: actors that keep climbing (fail), memory and frame time growing late
                         (warn); shorter than min_seconds is never a pass
  a11y CONFIG            colours colour-blind players can't tell apart, subtitle timing, colour-blind views of
                         screenshots (the shared core's check, as on Godot)
  l10n [CONFIG]          translations: missing, unknown keys, placeholders, text too long to fit (default: Content/Localization/**/*.po)
  measure                find what setup needs: maps, characters (capsule size, speeds), markers and cameras per
                         map, rigs, widgets, input actions, save games and save/load events, sound and art folders
  warm [--idle S]        start an editor that stays open for the checks that follow (one editor start instead of
                         one per check); it quits after S seconds with none (default 300), or on: stop. Use it for a
                         run of checks with no edits in between, e.g. a gate
  stop                   quit the warm editor
  init PRESET            write verify/*.json from a preset (action-3d, topdown-3d); never overwrites one
  install PROJECT_DIR    copy the GameDevVerify plugin, tools/gv-unreal.* and the gvx-* skills into a project
  demo                   every check on unreal/Example (it hides bugs on purpose), one line each
  dashboard              reports/gv/index.html
Runs UnrealEditor-Cmd headless (-NullRHI); the editor must not have the project open. UNREAL picks the
editor (UnrealEditor-Cmd.exe); otherwise the engine the .uproject names, from the Epic launcher's list.
GV_TIMEOUT (seconds, default 1800) stops a run. Exit 0 pass, 1 fail, 2 not run."""
import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gv  # noqa: E402  (bin/gv.py: history, post-run, dashboard, stopping a process tree; it adds core/ to the path)

COMMANDS = {"load", "test", "input", "assets", "level", "audio", "shots", "physics", "anim", "ui", "save", "measure", "monkey", "determinism", "replay", "bot", "perf", "soak", "startup"}
# Checks that need the editor running (navigation builds over ticks, physics): started with -ExecCmds "py ..."
# instead of as a commandlet, and stopped when they log GV|done.
EDITOR_CHECKS = {"level", "shots", "physics", "ui", "save", "monkey", "determinism", "replay", "bot", "perf", "soak"}
GRAPHICS_CHECKS = {"shots"}
# Played one fixed 1/60 s frame at a time, as fast as the machine goes, so runs repeat exactly.
PLAY_CHECKS = {"monkey", "determinism", "replay", "bot", "perf", "soak"}  # these render: a GPU, offscreen
# Also on fixed 1/60 s frames: physics, whose probe balls would pass a thick wall on one slow frame.
FIXED_STEP_CHECKS = PLAY_CHECKS | {"physics"}


def core_dir():
    """core/ in a checkout, tools/core in a project it was installed into."""
    for d in (os.path.join(os.path.dirname(HERE), "core"), os.path.join(HERE, "core")):
        if os.path.isfile(os.path.join(d, "report.py")):
            return d
    return ""


def core_module(name):
    d = core_dir()
    if d not in sys.path:
        sys.path.insert(0, d)
    return __import__(name)


STAMP = re.compile(r"^\[[^\]]*\]\[[^\]]*\]")
LAUNCHER = os.path.join(os.environ.get("PROGRAMDATA", "C:/ProgramData"), "Epic", "UnrealEngineLauncher", "LauncherInstalled.dat")


def find_project(argv):
    if "--project" in argv[:-1]:
        i = argv.index("--project")
        project = argv[i + 1]
        del argv[i:i + 2]
    else:
        project = os.getcwd()
        while not glob.glob(os.path.join(project, "*.uproject")) and os.path.dirname(project) != project:
            project = os.path.dirname(project)
    return os.path.abspath(project)


def uproject(project):
    found = sorted(glob.glob(os.path.join(project, "*.uproject")))
    return found[0] if found else ""


def engines():
    """Installed engines: {"5.9": ROOT}, from the Epic launcher's list and the usual folder."""
    found = {}
    try:
        for item in json.load(open(LAUNCHER, encoding="utf-8")).get("InstallationList", []):
            m = re.match(r"UE_(\d+\.\d+)$", item.get("AppName", ""))
            if m:
                found[m.group(1)] = item["InstallLocation"]
    except (OSError, ValueError):
        pass
    for root in glob.glob(os.path.join(os.environ.get("PROGRAMFILES", "C:/Program Files"), "Epic Games", "UE_*")):
        found.setdefault(os.path.basename(root)[3:], root)
    return found


def editor_in(root):
    for rel in (("Win64", "UnrealEditor-Cmd.exe"), ("Linux", "UnrealEditor"), ("Mac", "UnrealEditor.app/Contents/MacOS/UnrealEditor")):
        path = os.path.join(root, "Engine", "Binaries", *rel)
        if os.path.exists(path):
            return path
    return ""


def find_unreal(project):
    if os.environ.get("UNREAL"):
        return os.environ["UNREAL"], ""
    want = ""
    try:
        want = json.load(open(uproject(project), encoding="utf-8")).get("EngineAssociation", "")
    except (OSError, ValueError):
        pass
    found = engines()
    if want in found and editor_in(found[want]):
        return editor_in(found[want]), ""
    usable = {v: editor_in(r) for v, r in found.items() if editor_in(r)}
    if usable:
        newest = sorted(usable, key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])[-1]
        return usable[newest], "the project wants Unreal %s; using %s (set UNREAL to choose)" % (want or "?", newest)
    return "", "no Unreal editor found: install one with the Epic Games Launcher, or set UNREAL to UnrealEditor-Cmd.exe"


def plugin_dir(project):
    """The GameDevVerify plugin: in the project's Plugins/, or a folder its .uproject adds."""
    dirs = [os.path.join(project, "Plugins")]
    try:
        dirs += [os.path.normpath(os.path.join(project, d)) for d in json.load(open(uproject(project), encoding="utf-8")).get("AdditionalPluginDirectories", [])]
    except (OSError, ValueError):
        pass
    for d in dirs:
        if os.path.isfile(os.path.join(d, "GameDevVerify", "GameDevVerify.uplugin")):
            return os.path.join(d, "GameDevVerify")
    return ""


def run_unreal(unreal, project, extra, timeout, log, graphics=False):
    """Runs the editor headless, printing the check's own lines (GV| ...) as they come. Returns (exit code, log text)."""
    if os.path.exists(log):
        os.remove(log)
    cmd = [unreal, uproject(project)] + extra + ["-unattended", "-nop4", "-nosplash", "-RenderOffscreen" if graphics else "-NullRHI",
                                                 "-nosound", "-NoLiveCoding", "-abslog=" + log]
    kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}
    env = dict(os.environ, GV_CORE=core_dir(), GV_PROJECT=project, GV_LOG=log)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, **kw)
    state = {"pos": 0, "text": ""}

    def drain():
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                fh.seek(state["pos"])
                chunk = fh.read()
                state["pos"] = fh.tell()
        except OSError:
            return
        state["text"] += chunk
        for line in chunk.splitlines():
            m = re.search(r"GV\| (.*)", line)
            if m and "LogInit: Display:" not in line:  # the exit summary repeats every error
                print(m.group(1), flush=True)

    started = time.time()
    while proc.poll() is None:
        drain()
        if time.time() - started > timeout:
            gv.stop_tree(proc)
            drain()
            print("STOPPED: Unreal ran past %d s (GV_TIMEOUT)" % timeout, file=sys.stderr)
            return 124, state["text"]
        time.sleep(0.5)
    time.sleep(0.3)
    drain()
    return proc.returncode, state["text"]


def serve_dir(project):
    return os.path.join(project, "Saved", "gv_serve")


def warm_pid(project):
    """The warm editor's process id when one is open on the project and ready, else None."""
    try:
        pid = int(open(os.path.join(serve_dir(project), "ready"), encoding="utf-8").read().strip())
    except (OSError, ValueError):
        return None
    return pid if gv.pid_alive(pid) else None


def cmd_warm(unreal, project, args, timeout):
    if warm_pid(project):
        print("a warm editor is already open on this project")
        return 0
    plugin = plugin_dir(project)
    if not plugin:
        print("WARM NOT RUN: the GameDevVerify plugin isn't in the project: gv-unreal install PROJECT")
        return 2
    d = serve_dir(project)
    os.makedirs(d, exist_ok=True)
    for name in ("ready", "request.json", "reply.json"):
        if os.path.exists(os.path.join(d, name)):
            os.remove(os.path.join(d, name))
    idle = args[args.index("--idle") + 1] if "--idle" in args else "300"
    with open(os.path.join(d, "idle"), "w", encoding="utf-8") as fh:
        fh.write(idle)
    script = os.path.join(plugin, "Content", "Python", "gv_run.py").replace("\\", "/")
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-warm.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    if os.path.exists(log):
        os.remove(log)
    cmd = [unreal, uproject(project), "-ExecCmds=py %s serve %s" % (script, idle), "-UseFixedTimeStep", "-FPS=60", "-unattended", "-nop4", "-nosplash",
           "-NullRHI", "-nosound", "-NoLiveCoding", "-abslog=" + log]
    kw = {"creationflags": 0x00000200 | 0x00000008} if os.name == "nt" else {"start_new_session": True}  # detached
    env = dict(os.environ, GV_CORE=core_dir(), GV_PROJECT=project, GV_LOG=log)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, **kw)
    started = time.time()
    while time.time() - started < timeout:
        if warm_pid(project):
            print("warm editor open (pid %d); it quits after %s s with no check, or on: gv-unreal stop" % (proc.pid, idle))
            return 0
        if proc.poll() is not None:
            text = open(log, encoding="utf-8", errors="replace").read() if os.path.exists(log) else ""
            print("WARM NOT RUN: %s (Unreal exit %d; log: %s)" % (explain(proc.returncode, text) or "Unreal stopped", proc.returncode, log))
            return 2
        time.sleep(0.5)
    gv.stop_tree(proc)
    print("WARM NOT RUN: the editor wasn't ready in %d s" % timeout)
    return 2


def send(project, args):
    import uuid
    rid = uuid.uuid4().hex
    d = serve_dir(project)
    if os.path.exists(os.path.join(d, "reply.json")):
        os.remove(os.path.join(d, "reply.json"))
    with open(os.path.join(d, "request.tmp"), "w", encoding="utf-8") as fh:
        json.dump({"id": rid, "args": list(args)}, fh)
    os.replace(os.path.join(d, "request.tmp"), os.path.join(d, "request.json"))
    return rid


def cmd_stop(project, quiet=False):
    pid = warm_pid(project)
    if not pid:
        if not quiet:
            print("no warm editor is open on this project")
        return 0
    send(project, ["stop"])
    started = time.time()
    while gv.pid_alive(pid) and time.time() - started < 90:
        time.sleep(0.5)
    if gv.pid_alive(pid):  # it didn't quit: it's ours, started by warm
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)] if os.name == "nt" else ["kill", "-9", str(pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(os.path.join(serve_dir(project), "ready")):
        os.remove(os.path.join(serve_dir(project), "ready"))
    if not quiet:
        print("warm editor stopped")
    return 0


def run_warm(project, command, args, timeout):
    """Runs a check in the warm editor, printing its lines as they come. Returns the exit code as cmd_check gives it."""
    rest = list(args)
    if rest and not rest[0].startswith("-"):
        rest = ["--config", rest[0]] + rest[1:]
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-warm.log")
    pos = os.path.getsize(log) if os.path.exists(log) else 0
    pid = warm_pid(project)
    rid = send(project, [command] + [a.replace("\\", "/") for a in rest])
    reply = os.path.join(serve_dir(project), "reply.json")
    started = time.time()

    def drain():
        nonlocal pos
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                fh.seek(pos)
                chunk = fh.read()
                pos = fh.tell()
        except OSError:
            return
        for line in chunk.splitlines():
            m = re.search(r"GV\| (.*)", line)
            if m and "LogInit: Display:" not in line and not m.group(1).startswith(("GV-START", "GV-DONE", "warm editor")):
                print(m.group(1), flush=True)

    while True:
        drain()
        data = {}
        if os.path.exists(reply):
            try:
                data = json.load(open(reply, encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        if data.get("id") == rid:
            time.sleep(0.2)
            drain()
            break
        if not gv.pid_alive(pid):
            drain()
            print("%s NOT RUN: the warm editor stopped (log: %s)" % (command.upper(), log))
            return 2
        if time.time() - started > timeout:
            cmd_stop(project, quiet=True)
            print("STOPPED: Unreal ran past %d s (GV_TIMEOUT); the warm editor was stopped" % timeout, file=sys.stderr)
            return 124
        time.sleep(0.3)
    if command == "shots" and args and not args[0].startswith("-"):
        return core_module("shots").main([project] + list(args))
    marker = os.path.join(project, "reports", "gv", ".last")
    if not os.path.exists(marker):
        print("%s NOT RUN: %s" % (command.upper(), data.get("error") or "the check wrote no report (log: %s)" % log))
        return 2
    report = json.load(open(open(marker, encoding="utf-8").read().strip(), encoding="utf-8"))
    if report.get("count", 0) == 0:
        return 2
    levels = ("fail", "warn") if report.get("fail_on") == "warn" else ("fail",)
    return 1 if any(f["level"] in levels for f in report.get("findings", [])) else 0


def editor_target(project):
    """The project's editor build target (Source/NAMEEditor.Target.cs), or None for a Blueprint-only project."""
    found = glob.glob(os.path.join(project, "Source", "*Editor.Target.cs"))
    return os.path.basename(found[0])[:-len(".Target.cs")] if found else None


def build_modules(unreal, project, timeout):
    """A C++ project's editor modules, built when they're missing or older than the code (the editor can't
    open the project without them). Returns (ok, message)."""
    target = editor_target(project)
    if not target or os.name != "nt":
        return True, ""
    built = glob.glob(os.path.join(project, "Binaries", "Win64", "UnrealEditor-*.dll"))
    sources = [f for f in glob.glob(os.path.join(project, "Source", "**", "*"), recursive=True) if os.path.isfile(f)]
    newest = max((os.path.getmtime(f) for f in sources), default=0)
    if built and min(os.path.getmtime(f) for f in built) >= newest:
        return True, ""
    root = unreal.split(os.sep + "Engine" + os.sep)[0] if (os.sep + "Engine" + os.sep) in unreal else ""
    bat = os.path.join(root, "Engine", "Build", "BatchFiles", "Build.bat")
    if not os.path.exists(bat):
        return False, "the project's C++ isn't built, and the engine's Build.bat isn't at %s" % bat
    print("  building the project's C++ (%s, Development): the first time takes several minutes" % target, flush=True)
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-build.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        try:
            rc = subprocess.run([bat, target, "Win64", "Development", "-Project=" + uproject(project), "-WaitMutex"],
                                stdout=fh, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            return False, "building the project's C++ ran past %d s (log: %s)" % (timeout, log)
    if rc != 0:
        with open(log, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        sdk = re.search(r"Sdk: not found\. Required version (\d+(?:\.\d+)*)", text)
        if sdk or "SDK validation failed" in text:
            return False, ("building the project's C++ needs Visual Studio's C++ tools and the Windows SDK%s, which aren't "
                           "installed: in the Visual Studio Installer, add the \"Game development with C++\" workload "
                           "(it includes the SDK); log: %s" % (" " + sdk.group(1) if sdk else "", log))
        errors = [l.strip() for l in text.splitlines() if re.search(r"error [A-Z]+\d+:|: error:", l)]
        return False, "building the project's C++ failed (%s)%s; log: %s" % (
            target, (": " + errors[0][:300]) if errors else "", log)
    return True, "built %s" % target


def explain(rc, text):
    """A plain reason when Unreal stopped before the check ran (exit 2), or None."""
    dialog = re.search(r"Message dialog closed, result: \w+, title: [^,]*, text: (.*)", text)
    if re.search(r"modules are missing or built with a different engine version|Could not find a valid 'Game' module|Unable to load module|"
                 r"The game module '[^']+' could not be found", text):
        return "the project's C++ modules aren't built for this engine: build the editor target (Development Editor) first"
    if re.search(r"Plugin 'GameDevVerify' failed to load|Unable to find plugin 'GameDevVerify'|GameDevVerify.*could not be found", text):
        return "the GameDevVerify plugin isn't in the project: gv-unreal install PROJECT"
    if "PythonScriptPlugin" in text and re.search(r"Unable to find plugin 'PythonScriptPlugin'|Python.*not available", text):
        return "the Python Editor Script Plugin isn't enabled: enable it (Edit > Plugins), or let gv-unreal install add it"
    if re.search(r"is (already )?(open|locked)|Another instance|LockFile", text, re.I):
        return "the Unreal editor may have this project open: close it, then run again"
    if dialog:  # the editor stopped on a message box it would have shown: its words are the reason
        return "Unreal stopped: " + dialog.group(1).strip()[:300]
    return None


def report(project, name, res):
    import report as core_report  # core/report.py
    return core_report.finish(name, res, {}, os.path.join(project, "reports", "gv", name + ".md"))


# Log lines worth a finding, by what they say. Unreal logs a lot of harmless warnings: only these count.
KINDS = [
    ("load_missing_reference", "fail", "code", re.compile(r"Failed to load|Can't find file|Couldn't find file|Missing import|Failed import|could not be found|Could not find", re.I)),
    ("load_missing_class", "fail", "code", re.compile(r"Can't find class|Unable to find class|invalid parent|parent class|ParentClass", re.I)),
    ("load_blueprint_error", "fail", "code", re.compile(r"\[Compiler\]|LogBlueprint: Error|Blueprint .*(failed|error)", re.I)),
]


def read_load(text, results):
    """The load run's findings: the log's errors and warnings, by the asset being loaded when they came."""
    found, keys = [], set()
    current = ""
    for raw in text.splitlines():
        line = STAMP.sub("", raw).strip()
        m = re.search(r"GV\|asset (\S+) (\S+)", line)
        if m:
            current = m.group(1)
            continue
        if "GV|end" in line:
            current = ""
            continue
        if not current or "GV|" in line:
            continue
        error = ": Error:" in line
        warning = ": Warning:" in line
        if not (error or warning):
            continue
        message = re.sub(r"^\w+: (Error|Warning): ", "", line)
        message = re.sub(r"\s+", " ", re.sub(r"\[AssetLog\] .*?\.u(?:asset|map): ", "", message))  # the file's path: the asset says it
        check = None
        for name, level, fixer, pattern in KINDS:
            if pattern.search(message):
                check = (name, level, fixer)
                break
        if check is None:
            if not error:
                continue
            check = ("load_error", "fail", "code")
        refs = [p for p in re.findall(r"/Game/[\w/.-]+", message) if not p.startswith(current)]
        text_out = "%s: %s" % (current, message[:300])
        if check[0] == "load_missing_reference" and refs:
            text_out = "%s refers to %s, which doesn't exist (deleted or moved without a redirector)" % (current, refs[0].split(".")[0])
        key = (check[0], current, refs[0].split(".")[0] if refs else message[:120])
        if key in keys:
            continue
        keys.add(key)
        found.append({"check": check[0], "level": check[1], "fixer": check[2], "text": text_out, "node": current})
    for item in results.get("assets", []):
        for ref in item.get("missing", []):
            if not any(f["node"] == item["package"] and ref in f["text"] and f["check"] == "load_missing_reference" for f in found):
                found.append({"check": "load_missing_reference", "level": "fail", "fixer": "code",
                              "text": "%s refers to %s, which doesn't exist (deleted or moved without a redirector)" % (item["package"], ref),
                              "node": item["package"]})
        if not item.get("loaded"):
            key = ("load_broken_asset", item["package"])
            if not any(f["node"] == item["package"] for f in found):
                found.append({"check": "load_broken_asset", "level": "fail", "fixer": "code",
                              "text": "%s (%s) doesn't load" % (item["package"], item["class"]), "node": item["package"]})
        for comp in item.get("empty_meshes", []):
            found.append({"check": "load_empty_mesh", "level": "warn", "fixer": "art",
                          "text": "%s: %s has no mesh (its mesh was deleted, or it was never set)" % (item["package"], comp), "node": item["package"]})
    return found


def cmd_load(unreal, project, args, timeout):
    plugin = plugin_dir(project)
    if not plugin:
        print("LOAD NOT RUN: the GameDevVerify plugin isn't in the project: gv-unreal install PROJECT")
        return 2
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "load_unreal.json")
    if os.path.exists(out):
        os.remove(out)
    skip = args[args.index("--skip") + 1] if "--skip" in args[:-1] else ""
    script = os.path.join(plugin, "Content", "Python", "gv_run.py").replace("\\", "/")
    command = "%s load --out %s%s" % (script, out.replace("\\", "/"), (" --skip " + skip) if skip else "")
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-load.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    rc, text = run_unreal(unreal, project, ["-run=pythonscript", "-script=" + command], timeout, log)
    if not os.path.exists(out):
        print("LOAD NOT RUN: %s (Unreal exit %d; log: %s)" % (explain(rc, text) or "the check didn't finish", rc, log))
        return 2
    results = json.load(open(out, encoding="utf-8"))
    assets = results.get("assets", [])
    kinds = {}
    for a in assets:
        kinds[a["class"]] = kinds.get(a["class"], 0) + 1
    lines = ["%d asset(s): %s" % (len(assets), ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])))]
    return report(project, "load", {"count": len(assets), "findings": read_load(text, results), "lines": lines,
                                    "looked_at": "Looked at %d asset(s), %d map(s) and %d Blueprint(s)." % (
                                        len(assets), kinds.get("World", 0), sum(1 for a in assets if a.get("compiled")))})


def cmd_check(unreal, project, command, args, timeout):
    """A check that runs inside Unreal and writes its own report (with the core): the exit code comes from it."""
    plugin = plugin_dir(project)
    if not plugin:
        print("%s NOT RUN: the GameDevVerify plugin isn't in the project: gv-unreal install PROJECT" % command.upper())
        return 2
    rest = list(args)
    if rest and not rest[0].startswith("-"):
        rest = ["--config", rest[0]] + rest[1:]
    script = os.path.join(plugin, "Content", "Python", "gv_run.py").replace("\\", "/")
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-%s.log" % command)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    line = " ".join([script, command] + [a.replace("\\", "/") for a in rest])
    if command in EDITOR_CHECKS:
        extra = ["-ExecCmds=py " + line, "-TestExit=GV|done"] + (["-UseFixedTimeStep", "-FPS=60"] if command in FIXED_STEP_CHECKS else [])
    else:
        extra = ["-run=pythonscript", "-script=" + line]
    marker = os.path.join(project, "reports", "gv", ".last")
    if command in GRAPHICS_CHECKS and os.path.exists(marker):
        os.remove(marker)  # shots writes no report inside Unreal: an old marker would hide a failed render
    rc, text = run_unreal(unreal, project, extra, timeout, log, graphics=command in GRAPHICS_CHECKS)
    if command == "shots" and args and not args[0].startswith("-"):
        # Unreal rendered the pictures; comparing them is the core's, shared by every engine.
        if not os.path.isdir(os.path.join(project, "reports", "gv", "shots", "new")):
            print("SHOTS NOT RUN: %s (Unreal exit %d; log: %s)" % (explain(rc, text) or "Unreal rendered nothing", rc, log))
            return 2
        return core_module("shots").main([project] + list(args))
    if not os.path.exists(marker):
        print("%s NOT RUN: %s (Unreal exit %d; log: %s)" % (command.upper(), explain(rc, text) or "the check didn't finish", rc, log))
        return 2
    data = json.load(open(open(marker, encoding="utf-8").read().strip(), encoding="utf-8"))
    if data.get("count", 0) == 0:
        return 2
    levels = ("fail", "warn") if data.get("fail_on") == "warn" else ("fail",)
    return 1 if any(f["level"] in levels for f in data.get("findings", [])) else 0


def cmd_test(unreal, project, args, timeout):
    flt = args[args.index("--filter") + 1] if "--filter" in args[:-1] else "Project."
    folder = os.path.join(project, "reports", "gv", "unreal_tests")
    if os.path.isdir(folder):
        import shutil
        shutil.rmtree(folder)
    os.makedirs(folder)
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-test.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    rc, text = run_unreal(unreal, project, ["-ExecCmds=Automation RunTests %s;Quit" % flt, "-TestExit=Automation Test Queue Empty",
                                            "-ReportExportPath=" + folder.replace("\\", "/")], timeout, log)
    index = os.path.join(folder, "index.json")
    if not os.path.exists(index):
        why = explain(rc, text)
        if not why and re.search(r"No automation tests matched|Found 0 automation tests", text):
            why = "no automation test matches '%s' (--filter NAME)" % flt
        print("TEST NOT RUN: %s (Unreal exit %d; log: %s)" % (why or "no test report was written", rc, log))
        return 2
    return report(project, "test", read_tests(index, flt))


def read_tests(index, flt):
    data = json.load(open(index, encoding="utf-8-sig"))
    found, lines = [], []
    tests = data.get("tests", [])
    for t in tests:
        name = t.get("fullTestPath") or t.get("testDisplayName", "?")
        state = t.get("state", "")
        if state == "Fail":
            errors = [e.get("event", {}).get("message", "") for e in t.get("entries", []) if e.get("event", {}).get("type") == "Error"]
            found.append({"check": "test_failed", "level": "fail", "fixer": "code",
                          "text": "%s: %s" % (name, (errors[0] if errors else "failed")[:300]), "node": name})
        elif state in ("NotRun", "Skipped"):
            found.append({"check": "test_skipped", "level": "note", "fixer": "", "text": "%s didn't run" % name, "node": name})
    passed = sum(1 for t in tests if t.get("state") == "Success")
    lines.append("%d test(s) matching '%s': %d passed, %d failed" % (len(tests), flt, passed, sum(1 for t in tests if t.get("state") == "Fail")))
    return {"count": len(tests), "findings": found, "lines": lines, "looked_at": "Looked at %d automation test(s)." % len(tests)}


def cmd_install(target):
    import shutil
    if not target or not uproject(target):
        print("usage: gv-unreal install PROJECT_DIR   (an Unreal project: it has a .uproject)", file=sys.stderr)
        return 2
    target = os.path.abspath(target)
    repo = os.path.dirname(HERE)
    src = os.path.join(repo, "unreal", "Plugins", "GameDevVerify")
    if not os.path.isdir(src):
        print("run install from a game-dev-verify checkout (bin/gv-unreal.py)", file=sys.stderr)
        return 2
    dst = os.path.join(target, "Plugins", "GameDevVerify")
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    print("copied Plugins/GameDevVerify (editor Python only: nothing to compile)")
    path = uproject(target)
    project = json.load(open(path, encoding="utf-8"))
    plugins = project.setdefault("Plugins", [])
    for name in ("PythonScriptPlugin", "EditorScriptingUtilities", "GameDevVerify"):
        entry = next((p for p in plugins if p.get("Name") == name), None)
        if entry is None:
            plugins.append({"Name": name, "Enabled": True})
            print("enabled %s in %s" % (name, os.path.basename(path)))
        elif not entry.get("Enabled"):
            entry["Enabled"] = True
            print("enabled %s in %s" % (name, os.path.basename(path)))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(project, fh, indent="\t")
        fh.write("\n")
    tools = os.path.join(target, "tools")
    os.makedirs(tools, exist_ok=True)
    for name in ("gv-unreal.py", "gv-unreal.sh", "gv-unreal.cmd", "gv.py"):
        shutil.copy(os.path.join(HERE, name), os.path.join(tools, name))
    core = os.path.join(tools, "core")
    if os.path.isdir(core):
        shutil.rmtree(core)
    shutil.copytree(os.path.join(repo, "core"), core, ignore=shutil.ignore_patterns("__pycache__"))
    presets = os.path.join(tools, "unreal-presets")
    if os.path.isdir(presets):
        shutil.rmtree(presets)
    shutil.copytree(os.path.join(repo, "unreal", "presets"), presets)
    print("copied tools/gv-unreal.py (with .sh, .cmd), tools/core and tools/unreal-presets")
    for skill in sorted(os.listdir(os.path.join(repo, "skills"))):
        if skill.startswith("gvx-"):
            d = os.path.join(target, ".claude", "skills", skill)
            if os.path.isdir(d):
                shutil.rmtree(d)
            shutil.copytree(os.path.join(repo, "skills", skill), d)
            print("copied .claude/skills/%s" % skill)
    print("next: close the Unreal editor on the project, then tools/gv-unreal.sh load (PowerShell: tools\\gv-unreal.cmd load),")
    print("      then tools/gv-unreal.sh init PRESET and measure (the gvx-setup skill walks through it)")
    print("keep reports/ out of version control (add it to .gitignore)")
    return 0


DEMO = ["load", "input", "assets verify/assets.json", "level verify/level.json", "audio verify/audio.json", "physics verify/physics.json", "shots verify/shots.json", "anim verify/anim.json", "ui verify/ui.json", "save verify/save.json", "monkey verify/monkey.json", "determinism verify/determinism.json", "replay verify/replay.json", "bot verify/bot.json", "test"]


def presets_dir():
    """unreal/presets in a checkout; tools/unreal-presets in a project it was installed into."""
    for d in (os.path.join(os.path.dirname(HERE), "unreal", "presets"), os.path.join(HERE, "unreal-presets")):
        if os.path.isdir(d):
            return d
    return None


def cmd_init(project, preset):
    folder = presets_dir()
    names = sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".json")) if folder else []
    if preset not in names:
        print("usage: gv-unreal init PRESET   (presets: %s)" % " ".join(names), file=sys.stderr)
        for n in names:
            print("  %-12s %s" % (n, json.load(open(os.path.join(folder, n + ".json"), encoding="utf-8"))["description"]), file=sys.stderr)
        return 2
    out_dir = os.path.join(project, "verify")
    os.makedirs(out_dir, exist_ok=True)
    for name, config in json.load(open(os.path.join(folder, preset + ".json"), encoding="utf-8"))["configs"].items():
        out = os.path.join(out_dir, name + ".json")
        if os.path.exists(out):
            print("kept verify/%s.json (exists)" % name)
            continue
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(config, fh, indent=2)
            fh.write("\n")
        print("wrote verify/%s.json" % name)
    print("next: tools/gv-unreal.sh measure, then fill in each file's _todo and REPLACE (the gvx-setup skill does this)")
    return 0


def cmd_demo(args=()):
    example = os.path.join(os.path.dirname(HERE), "unreal", "Example")
    if not os.path.isdir(example):
        print("gv-unreal demo runs on unreal/Example in a game-dev-verify checkout", file=sys.stderr)
        return 2
    rows = []
    main(["--project", example, "warm"])  # one editor start for the checks, not one each
    try:
        _demo_rows(example, rows)
    finally:
        main(["--project", example, "stop"])
    print("")
    for name, rc, first, _ in rows:
        print("%-8s %-8s %s" % (name, {0: "pass", 1: "FAIL"}.get(rc, "not run"), first))
    import planted  # each run must find exactly what tests/planted/unreal.json lists
    return planted.check("unreal", [r for _, _, _, r in rows], record="--record" in args)


def _demo_rows(example, rows):
    for spec in DEMO:
        parts = spec.split()
        print("== %s ==" % spec, flush=True)
        import planted
        planted.clear_last(example)
        rc = main(["--project", example] + parts)
        found = planted.result(spec, rc, planted.last_report(example))
        first = ""
        try:
            data = json.load(open(os.path.join(example, "reports", "gv", parts[0] + ".json"), encoding="utf-8"))
            fails = [f for f in data.get("findings", []) if f.get("level") == "fail"]
            if fails:
                first = "%s: %s" % (fails[0]["check"], fails[0]["text"])
        except (OSError, ValueError):
            pass
        rows.append((parts[0], rc, first[:100], found))


TOOL_NAME = "gv-unreal"


def main(argv):
    argv = list(argv)
    project = find_project(argv)
    command, args = (argv[0], argv[1:]) if argv else ("", [])
    if command in ("", "help", "-h", "--help"):
        print(__doc__.split("\n", 2)[2].strip())
        return 2
    if command == "demo":
        return cmd_demo(args)
    if command == "install":
        return cmd_install(args[0] if args else "")
    if command in ("a11y", "l10n"):  # the shared core's, the same on every engine
        if command == "a11y" and not args:
            print("usage: %s a11y CONFIG" % TOOL_NAME, file=sys.stderr)
            return 2
        module = __import__(command)
        rc = module.main([project] + list(args))
        gv.record_history(project, command, args, rc)
        return rc
    if command == "dashboard":
        return gv.cmd_dashboard(project)
    if command == "init":
        return cmd_init(project, args[0] if args else "")
    if command == "stop":
        return cmd_stop(project)
    if command not in COMMANDS and command != "warm":
        print("unknown command '%s' (gv-unreal help)" % command, file=sys.stderr)
        return 2
    if not uproject(project):
        print("no .uproject here or above: run it in an Unreal project, or pass --project DIR", file=sys.stderr)
        return 2
    marker = os.path.join(project, "reports", "gv", ".last")
    if os.path.exists(marker):
        os.remove(marker)
    unreal, note = find_unreal(project)
    if not unreal:
        print(note, file=sys.stderr)
        return 2
    if note:
        print("  " + note)
    timeout = int(os.environ.get("GV_TIMEOUT", "1800"))
    if command == "warm" and warm_pid(project):
        print("a warm editor is already open on this project")
        return 0
    warm = warm_pid(project)
    own = command in GRAPHICS_CHECKS or command == "test"  # needs an editor of its own (rendering, the test runner)
    if warm and not own:
        rc = run_warm(project, command, args, timeout)
        return finish(project, command, args, rc)
    if warm:
        print("  (the warm editor steps aside: this needs an editor of its own)")
        cmd_stop(project, quiet=True)
    try:
        return main_cold(unreal, project, command, args, timeout)
    finally:
        if warm:
            idle = open(os.path.join(serve_dir(project), "idle"), encoding="utf-8").read().strip() \
                if os.path.exists(os.path.join(serve_dir(project), "idle")) else "300"
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_warm(unreal, project, ["--idle", idle], timeout)


def finish(project, command, args, rc):
    marker = os.path.join(project, "reports", "gv", ".last")
    known = [a for a in args if a in ("--accept-known", "--new")]
    if os.path.exists(marker):  # known findings and the trend line (core/postrun.py)
        import postrun as post
        rc = post.main([project, str(rc)] + known)
    gv.record_history(project, command, args, rc)
    return rc


def main_cold(unreal, project, command, args, timeout):
    """Runs the command in an editor of its own (the C++ built first)."""
    ok, built = build_modules(unreal, project, max(timeout, 3600))
    if not ok:
        print(built, file=sys.stderr)
        print("%s NOT RUN: the project's C++ isn't built" % command.upper())
        return 2
    if built:
        print("  " + built)
    if command == "warm":
        return cmd_warm(unreal, project, args, timeout)
    try:
        if command == "load":
            rc = cmd_load(unreal, project, args, timeout)
        elif command == "test":
            rc = cmd_test(unreal, project, args, timeout)
        else:
            rc = cmd_check(unreal, project, command, args, timeout)
    except KeyboardInterrupt:
        rc = 130
    return finish(project, command, args, rc)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
