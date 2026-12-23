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
  blueprint [CONFIG]     check execution links, custom event reachability and Blueprint Interfaces
  ai CONFIG              verify behavior trees, detection, navigation, pursuit and attacks in play
  gameplay CONFIG        play scenarios and verify combat, damage, inventory, interactions and objectives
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
  build [CONFIG] [--seconds N] [--make]
                         a packaged Development build (builds/gv-measure/, made when missing or older than the
                         content; --make always remakes it) run and
                         measured: startup (to the first map loaded), frame, game, render and GPU time from Unreal's
                         own CSV profiler, memory and its growth, crashes, errors in its log. Shipping builds have no
                         profiler or log, so the measuring build is Development, from the same cooked content
  scenarios [--repeat N] [--filter NAME]
                         the automation tests N times, each failure retried once; every outcome to a history
  flaky [--only NAME]    from that history: proven flaky, fixed or flaky, failing, stable (3 runs to be sure)
  all [--skip a,b] [--only a,b]
                         load, then every check with a config in verify/, in one warm editor; a table at the end
  again [COMMAND]        run the last check (or COMMAND's last run) again, as it ran: fix, then again
  data CONFIG            data table rows, data assets and Blueprint defaults against rules (range, required,
                         one of, unique, exists), every value side by side
  health [CONFIG] [--changed REF --owner NAME]
                         redirectors left by renames, assets nothing refers to; files changed outside an owner's folders
  export [CONFIG]        what a build would drop or break: default map, cook list, data files not staged, game modules that need the editor
  rpc [CONFIG]           network trust: Server RPCs without WithValidation, Server RPCs taking object pointers (C++; Blueprint events aren't read)
  pieces CONFIG          kit meshes and Blueprints before you build with them: collision vs mesh, z-fighting, who fits through, walls that stop, walkable tops, climbs
  sheet CONFIG           front, side and top views of meshes with bounds, size, bones and named points (needs a GPU)
  fit CONFIG                    where each held item should sit in the hand (the anim config's characters), as a socket transform
  multiplayer CONFIG            verify replication, authority, RPCs, player sync and desync across PIE worlds
  dedicated CONFIG              verify late join and reconnect state on a dedicated PIE server
  gas CONFIG                    verify ability activation, costs, cooldowns, effects and gameplay tags
  travel CONFIG                 check map transitions, player possession and persistent state
  gas_prediction CONFIG         verify client prediction, server confirmation, correction and rollback
  gas_batch CONFIG [--exe EXE]  check overlapping casts and chains in PIE or a packaged Development game
  coop CONFIG                   a listen server and N clients played in the editor: steps, expectations, desync (verify/coop_adapter.py)
  brief FILE.md [--seconds S]  each line of a design brief graded built, broken, missing or unchecked from the check its tag names
  handheld [CONFIG]      a PC handheld (Steam Deck): every ui check at 1280x800, actions with no gamepad
                         button, UI that doesn't scale, text fields that need the on-screen keyboard
  changed [REF]          load changed assets and their dependents since REF (default HEAD). C++ changes
                         require a fresh editor build and full load (Windows)
  map                    PROJECT_MAP.md for agents: classes, fields, events, input actions, scenes or maps, assets
  warm [--idle S]        start an editor that stays open for the checks that follow (one editor start instead of
                         one per check); it quits after S seconds with none (default 300), or on: stop. Use it for a
                         run of checks with no edits in between, e.g. a gate
  stop                   quit the warm editor
  doctor                 what this machine and project need before a check can run, each problem with its fix: engine,
                         plugins, Visual Studio, Windows SDK, build settings, disk space. No editor, about a second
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

COMMANDS = {"blueprint", "load", "test", "input", "assets", "level", "audio", "shots", "physics", "anim", "ui", "save", "measure", "monkey", "determinism", "replay", "bot", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch", "perf", "soak", "startup", "data", "pieces", "sheet", "fit", "coop"}
# Checks that need the editor running (navigation builds over ticks, physics): started with -ExecCmds "py ..."
# instead of as a commandlet, and stopped when they log GV|done.
EDITOR_CHECKS = {"pieces", "sheet", "coop", "level", "shots", "physics", "ui", "save", "monkey", "determinism", "replay", "bot", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch", "perf", "soak"}
GRAPHICS_CHECKS = {"shots", "sheet"}
# Played one fixed 1/60 s frame at a time, as fast as the machine goes, so runs repeat exactly.
PLAY_CHECKS = {"monkey", "determinism", "replay", "bot", "gameplay", "ai", "multiplayer", "dedicated", "gas", "travel", "gas_prediction", "gas_batch", "perf", "soak", "coop"}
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


def sound_flag(unreal):
    """-nosound makes Spawn Sound return nothing, so a game that keeps its music component gets script errors a player
    never sees. Unreal 5.9 can render sound offline, with no speakers and the same result each run."""
    root = os.path.normpath(unreal).split(os.sep + "Engine" + os.sep)[0]
    try:
        with open(os.path.join(root, "Engine", "Build", "Build.version"), encoding="utf-8") as fh:
            v = json.load(fh)
        if (v["MajorVersion"], v["MinorVersion"]) >= (5, 9):
            return "-DeterministicAudio"
    except (OSError, ValueError, KeyError):
        pass
    return "-nosound"


def run_unreal(unreal, project, extra, timeout, log, graphics=False):
    """Runs the editor headless, printing the check's own lines (GV| ...) as they come. Returns (exit code, log text)."""
    if os.path.exists(log):
        os.remove(log)
    cmd = [unreal, uproject(project)] + extra + ["-unattended", "-nop4", "-nosplash", "-RenderOffscreen" if graphics else "-NullRHI",
                                                 sound_flag(unreal), "-NoLiveCoding", "-abslog=" + log]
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
           "-NullRHI", sound_flag(unreal), "-NoLiveCoding", "-abslog=" + log]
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
    if command == "pieces" and args and not args[0].startswith("-"):
        return core_module("pieces").main(project, args[0])
    if command == "fit":  # Unreal sampled the frames; the search and the report are the core's
        return core_module("grip_fit").main(project, args[0] if args and not args[0].startswith("-") else None, "unreal")
    if command == "sheet":  # Unreal rendered the views; the marks and the report are the core's
        return core_module("sheet").main(project, args[0] if args and not args[0].startswith("-") else None)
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


def build_failure(text):
    """Why UnrealBuildTool failed, in its own words: the first compile error, else what it says just before "Result: Failed"."""
    errors = [l.strip() for l in text.splitlines() if re.search(r"error [A-Z]+\d+:|: error:", l)]
    if errors:
        return errors[0][:300]
    said = []
    for l in reversed(text.split("Result: Failed")[0].rstrip().splitlines() if "Result: Failed" in text else []):
        if not l.strip() or re.search(r"\bwarning\b|^Wrote |^Log file:", l, re.I):
            break
        said.insert(0, l.strip())
    reason = " ".join(said)[:400]
    if re.search(r"Visual Studio \d+.* must be installed", reason):
        reason += (" Install it, or if a newer one is installed, change Compiler= under [/Script/WindowsTargetPlatform."
                   "WindowsTargetSettings] in Config/DefaultEngine.ini, if the project sets it")
    return reason


def build_modules(unreal, project, timeout, force=False):
    """A C++ project's editor modules, built when they're missing or older than the code (the editor can't
    open the project without them). Returns (ok, message)."""
    target = editor_target(project)
    if not target or os.name != "nt":
        if force:
            return False, "changed C++ requires a Source/*Editor.Target.cs target and a Windows editor build"
        return True, ""
    built = glob.glob(os.path.join(project, "Binaries", "Win64", "UnrealEditor-*.dll"))
    sources = [f for f in glob.glob(os.path.join(project, "Source", "**", "*"), recursive=True) if os.path.isfile(f)]
    newest = max((os.path.getmtime(f) for f in sources), default=0)
    if not force and built and min(os.path.getmtime(f) for f in built) >= newest:
        return True, ""
    root = os.path.normpath(unreal).split(os.sep + "Engine" + os.sep)[0]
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
        reason = build_failure(text)
        return False, "building the project's C++ failed (%s)%s; log: %s" % (target, ": " + reason if reason else "", log)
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


def owner_map(package):
    """The map a placed actor's own file belongs to (One File Per Actor, World Partition), or None for other assets."""
    m = re.match(r"(/[^/]+)/__External(?:Actors|Objects)__(/.+)/[^/]+/[^/]+/[^/]+$", package)
    return m.group(1) + m.group(2) if m else None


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
    labels, broken = {}, {}  # a placed actor's file -> its name in the map; (map, name) -> how many of its references are gone
    for item in results.get("assets", []):
        labels.update(item.get("labels", {}))
    for item in results.get("assets", []):
        if item["package"] in labels and item.get("missing"):
            broken[owner_map(item["package"]), labels[item["package"]]] = len(item["missing"])
    for item in results.get("assets", []):
        owner = owner_map(item["package"])
        if owner:  # a placed actor: opening its map loads it, so here only what it refers to is checked
            for ref in item.get("missing", []):
                found.append({"check": "load_missing_reference", "level": "fail", "fixer": "code",
                              "text": "%s: the placed actor %s refers to %s, which doesn't exist (deleted or moved without a redirector)" % (
                                  owner, labels.get(item["package"]) or "in the file " + item["package"].rsplit("/", 1)[-1], ref), "node": owner})
            continue
        if item.get("opened") and item.get("actors", 0) < item.get("actor_files", 0):
            found.append({"check": "load_partial_map", "level": "warn", "fixer": "code",
                          "text": "%s: only %d of its %d saved actors loaded (World Partition), so the rest weren't checked for missing meshes"
                                  % (item["package"], item["actors"], item["actor_files"]), "node": item["package"]})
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
        empty = item.get("empty_meshes", [])
        for comp in empty:
            actor = comp.rsplit(".", 1)[0]
            if broken.get((item["package"], actor), 0) >= sum(c.rsplit(".", 1)[0] == actor for c in empty):
                continue  # its mesh is the missing reference reported above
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
    only = args[args.index("--only-file") + 1].replace("\\", "/") if "--only-file" in args[:-1] else ""
    command = "%s load --out %s%s%s" % (script, out.replace("\\", "/"), (" --skip " + skip) if skip else "", (" --only-file " + only) if only else "")
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-load.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    rc, text = run_unreal(unreal, project, ["-run=pythonscript", "-script=" + command], timeout, log)
    if not os.path.exists(out):
        print("LOAD NOT RUN: %s (Unreal exit %d; log: %s)" % (explain(rc, text) or "the check didn't finish", rc, log))
        return 2
    results = json.load(open(out, encoding="utf-8"))
    assets = [a for a in results.get("assets", []) if not owner_map(a["package"])]
    placed = len(results.get("assets", [])) - len(assets)
    kinds = {}
    for a in assets:
        kinds[a["class"]] = kinds.get(a["class"], 0) + 1
    lines = ["%d asset(s): %s" % (len(assets), ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items(), key=lambda kv: -kv[1])))]
    if placed:
        lines.append("%d placed actor(s) saved in files of their own, checked with their maps" % placed)
    slow = sorted((a for a in results.get("assets", []) if a.get("seconds", 0) >= 5), key=lambda a: -a["seconds"])[:5]
    if slow:
        lines.append("slowest: " + ", ".join("%s %.0f s" % (a["package"], a["seconds"]) for a in slow))
    return report(project, "load", {"count": len(assets) + placed, "findings": read_load(text, results), "lines": lines,
                                    "looked_at": "Looked at %d asset(s), %d map(s) and %d Blueprint(s)." % (
                                        len(assets), kinds.get("World", 0), sum(1 for a in assets if a.get("compiled")))})


def needs_tree_plugin(project, args):
    """Only exact AI checks need native access to the live Behavior Tree stack."""
    path = args[0] if args and not args[0].startswith("-") else None
    if "--config" in args[:-1]:
        path = args[args.index("--config") + 1]
    if not path:
        return False
    try:
        with open(os.path.join(project, path), encoding="utf-8") as fh:
            cfg = json.load(fh)
        return any(isinstance(run.get("checks", cfg.get("checks", {})).get("behavior_tree"), dict)
                   for run in cfg.get("runs", [cfg]))
    except (OSError, ValueError, TypeError, AttributeError):
        return False  # The editor reports invalid configs.


def config_problem(project, command, args):
    """Checks the config of a check that plays the game before any editor starts (core/unreal_config.py). None when it
    can be played, else the exit code after writing the report."""
    unreal_config = core_module("unreal_config")
    plugin = plugin_dir(project)
    if command not in unreal_config.CHECKS or not plugin:
        return None
    path = args[args.index("--config") + 1] if "--config" in args[:-1] else args[0] if args and not args[0].startswith("-") else ""
    if not path:
        print("usage: gv-unreal %s verify/%s.json" % (command, command), file=sys.stderr)
        return 2
    cfg, why = gv.read_config(project, path)
    why = why or unreal_config.problem(os.path.join(plugin, "Content", "Python"), command, cfg)
    return gv.refuse(project, command, args, why) if why else None


def build_tree_plugin(unreal, project, timeout):
    return build_editor_plugin(unreal, project, timeout, "AI", "GVTree")


def build_editor_plugin(unreal, project, timeout, module, host_name):
    """Build the optional editor module in its own content-only host, leaving the game's targets alone."""
    import shutil
    from pathlib import Path

    name = "GameDevVerify" + module
    source = Path(HERE) / ("unreal-" + module.lower()) / name
    if not source.is_dir():
        source = Path(HERE).parent / "unreal" / module / name
    host = Path(project) / "Saved" / host_name
    plugin = host / "Plugins" / name
    descriptor = plugin / (name + ".uplugin")
    game = host / (host_name + ".uproject")
    engine = next((p for p in Path(unreal).resolve().parents if p.name.lower() == "engine"), None)
    platform = {"win32": "Win64", "darwin": "Mac", "linux": "Linux"}.get(sys.platform)
    if not engine or not platform:
        raise OSError("cannot locate the Unreal build tools for %s on %s" % (unreal, sys.platform))
    batch = engine / "Build" / "BatchFiles"
    build = batch / "Build.bat" if platform == "Win64" else batch / platform / "Build.sh"
    if not build.is_file():
        raise OSError("Unreal build script missing at %s" % build)
    plugin.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / descriptor.name, descriptor)
    shutil.copytree(source / "Source", plugin / "Source", dirs_exist_ok=True)
    if not game.exists():
        game.write_text(json.dumps({"FileVersion": 3, "Plugins": [{"Name": name, "Enabled": True}]}), encoding="utf-8")
    log = host / "build.log"
    print(f"  checking the {name} editor module with UnrealBuildTool (log: %s)" % log, flush=True)
    with open(log, "w", encoding="utf-8") as output:
        result = subprocess.run([str(build), "UnrealEditor", platform, "Development", "-Project=" + str(game),
                                 "-Plugin=" + str(descriptor), "-WaitMutex", "-NoHotReload", "-NoSharedPCH"],
                                stdout=output, stderr=subprocess.STDOUT, timeout=timeout)
    if result.returncode:
        raise OSError(f"{name} build failed. Check the Unreal C++ toolchain and %s" % log)
    return ["-plugin=" + str(descriptor), "-EnablePlugins=" + name]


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
    if command in ("dedicated", "gas", "gas_prediction", "gas_batch"):
        module, host = ("Network", "GVNetwork") if command == "dedicated" else ("GAS", "GVAbilities")
        try:
            extra.extend(build_editor_plugin(unreal, project, timeout, module, host))
        except (OSError, subprocess.TimeoutExpired) as exc:
            print("%s NOT RUN: %s" % (command.upper(), exc))
            return 2
    if command == "ai" and needs_tree_plugin(project, args):
        try:
            extra.extend(build_tree_plugin(unreal, project, timeout))
        except (OSError, subprocess.TimeoutExpired) as exc:
            print("AI NOT RUN: runtime tree identity unavailable: %s" % exc)
            return 2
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
    if command == "pieces" and args and not args[0].startswith("-"):
        # Unreal probed the pieces; the z-fighting search and the report are the core's.
        return core_module("pieces").main(project, args[0])
    if command == "fit":  # Unreal sampled the frames; the search and the report are the core's
        return core_module("grip_fit").main(project, args[0] if args and not args[0].startswith("-") else None, "unreal")
    if command == "sheet":  # Unreal rendered the views; the marks and the report are the core's
        return core_module("sheet").main(project, args[0] if args and not args[0].startswith("-") else None)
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


def run_tests(unreal, project, flt, timeout):
    """[(test, "pass"|"fail", detail)] of one automation run matching FLT, or (None, why)."""
    import shutil
    folder = os.path.join(project, "reports", "gv", "unreal_tests")
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-test.log")
    rc, text = run_unreal(unreal, project, ["-ExecCmds=Automation RunTests %s;Quit" % flt, "-TestExit=Automation Test Queue Empty",
                                            "-ReportExportPath=" + folder.replace("\\", "/")], timeout, log)
    index = os.path.join(folder, "index.json")
    if not os.path.exists(index):
        return None, explain(rc, text) or "no test report was written (log: %s)" % log
    out = []
    for name, outcome, detail in automation_results(index):
        if outcome == "skip":
            print("  skipped %s (%s)" % (name, detail))
        else:
            out.append((name, outcome, detail))
    return out, ""


def cmd_scenarios(unreal, project, args, timeout):
    """The automation tests (--filter, default Project.) run --repeat N times, each failure run once more: a pass
    then is pass-on-retry. Every outcome goes to Saved/gv_history/results.tsv, which `flaky` reads."""
    import flaky
    repeat = int(args[args.index("--repeat") + 1]) if "--repeat" in args else 1
    if repeat < 1:
        print("SCENARIOS NOT RUN: --repeat must be positive")
        return 2
    flt = args[args.index("--filter") + 1] if "--filter" in args[:-1] else "Project."
    history = os.path.join(project, "Saved", "gv_history", "results.tsv")
    worst = 0
    for i in range(repeat):
        results, why = run_tests(unreal, project, flt, timeout)
        if not results:
            print("SCENARIOS NOT RUN: " + (why or "no automation tests completed for '%s'" % flt))
            return 2
        failed = [t for t, o, _ in results if o == "fail"]
        retried = {}
        if failed:
            again, _ = run_tests(unreal, project, "+".join(failed), timeout)
            retried = {t: o for t, o, _ in (again or [])}
        rows = [{"test": t, "outcome": ("pass-on-retry" if o == "fail" and retried.get(t) == "pass" else o), "detail": d}
                for t, o, d in results]
        flaky.append(history, flaky.new_run_id(), flaky.commit(project), rows)
        bad = [r for r in rows if r["outcome"] != "pass"]
        print("run %d of %d: %d test(s), %d passed first time, %d only on the retry, %d failed" % (
            i + 1, repeat, len(rows), len(rows) - len(bad), sum(1 for r in bad if r["outcome"] == "pass-on-retry"),
            sum(1 for r in bad if r["outcome"] == "fail")))
        for r in bad:
            print("  %s %s%s" % (r["outcome"], r["test"], (": " + r["detail"]) if r["detail"] else ""))
        worst = max(worst, 1 if bad else 0)
    print("history: %s (gv-unreal flaky reads it)" % history)
    print("SCENARIOS %s" % ("FAILED" if worst else "PASSED"))
    return worst


def automation_results(index):
    """Only final outcomes are evidence that an automation test ran."""
    with open(index, encoding="utf-8-sig") as fh:
        tests = json.load(fh).get("tests", [])
    for t in tests:
        name = t.get("fullTestPath") or t.get("testDisplayName", "?")
        state = t.get("state", "")
        if state == "Success":
            yield name, "pass", ""
        elif state == "Fail":
            errors = [e.get("event", {}).get("message", "") for e in t.get("entries", []) if e.get("event", {}).get("type") == "Error"]
            yield name, "fail", (errors[0] if errors else "failed")[:300]
        else:
            yield name, "skip", state or "unknown state"


def read_tests(index, flt):
    found = []
    passed = failed = skipped = 0
    for name, outcome, detail in automation_results(index):
        if outcome == "pass":
            passed += 1
        elif outcome == "fail":
            failed += 1
            found.append({"check": "test_failed", "level": "fail", "fixer": "code",
                          "text": "%s: %s" % (name, detail), "node": name})
        else:
            skipped += 1
            found.append({"check": "test_skipped", "level": "note", "fixer": "",
                          "text": "%s didn't finish (%s)" % (name, detail), "node": name})
    count = passed + failed
    lines = ["%d test(s) matching '%s': %d passed, %d failed, %d skipped or incomplete" % (count + skipped, flt, passed, failed, skipped)]
    return {"count": count, "findings": found, "lines": lines, "looked_at": "Looked at %d completed automation test(s)." % count}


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
    print("copied Plugins/GameDevVerify (editor Python)")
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
    for module in ("AI", "Network", "GAS"):
        name = "GameDevVerify" + module
        shutil.copytree(os.path.join(repo, "unreal", module, name),
                        os.path.join(tools, "unreal-" + module.lower(), name), dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("Binaries", "Intermediate"))
    print("copied tools/gv-unreal.py (with .sh, .cmd), tools/core, Unreal presets and editor helpers")
    print("exact runtime Behavior Tree, GAS and dedicated checks build editor modules with UnrealBuildTool")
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


DEMO = ["load", "export", "health", "rpc", "data verify/data.json", "pieces verify/pieces.json", "sheet verify/sheet.json", "brief verify/brief.md", "handheld", "input", "assets verify/assets.json", "level verify/level.json", "audio verify/audio.json", "physics verify/physics.json", "shots verify/shots.json", "anim verify/anim.json", "fit verify/anim.json", "coop verify/coop.json", "coop verify/coop_net.json", "multiplayer verify/multiplayer.json", "dedicated verify/dedicated.json", "gas verify/gas.json", "travel verify/travel.json", "gas_prediction verify/gas_prediction.json", "gas_batch verify/gas_batch.json", "ui verify/ui.json", "save verify/save.json", "monkey verify/monkey.json", "determinism verify/determinism.json", "replay verify/replay.json", "bot verify/bot.json", "bot verify/bot_effects.json", "bot verify/bot_side.json", "gameplay verify/gameplay.json", "blueprint verify/blueprint.json", "ai verify/ai.json", "test"]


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


def make_measure_build(project, timeout):
    """A Development build of the project, cooked and packaged into builds/gv-measure/. Returns (ok, message)."""
    unreal, note = find_unreal(project)
    if not unreal:
        return False, note
    root = os.path.abspath(os.path.join(os.path.dirname(unreal), "..", "..", ".."))
    uat = os.path.join(root, "Engine", "Build", "BatchFiles", "RunUAT.bat" if os.name == "nt" else "RunUAT.sh")
    log = os.path.join(project, "Saved", "Logs", "gv-unreal-measure-build.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    print("  cooking and packaging a Development build into builds/gv-measure (minutes)...", flush=True)
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        try:
            rc = subprocess.run([uat, "BuildCookRun", "-project=" + uproject(project), "-noP4", "-platform=Win64",
                                 "-clientconfig=Development", "-cook", "-stage", "-pak", "-archive",
                                 "-archivedirectory=" + os.path.join(project, "builds", "gv-measure"), "-unattended", "-utf8output"],
                                stdout=fh, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            return False, "the Development build ran past %d s (log: %s)" % (timeout, log)
    return (rc == 0), ("" if rc == 0 else "the Development build failed (exit %d; log: %s)" % (rc, log))


def measure_stale(project):
    """True when builds/gv-measure has no build, or one older than the project's content, config or code."""
    exe = measure_exe(project, {})
    if not exe:
        return True
    newest = 0.0
    for folder in ("Content", "Config", "Source"):
        for f in glob.glob(os.path.join(project, folder, "**", "*"), recursive=True):
            if os.path.isfile(f):
                newest = max(newest, os.path.getmtime(f))
    return newest > os.path.getmtime(exe)


def measure_exe(project, config):
    """The game to measure: the config's exe, else the Development build's launcher in builds/gv-measure."""
    if config.get("exe"):
        path = config["exe"] if os.path.isabs(config["exe"]) else os.path.join(project, config["exe"])
        return path if os.path.isfile(path) else None
    name = os.path.splitext(os.path.basename(uproject(project) or ""))[0]
    # The launcher named after the game (its real process, counted by the check, is a child of it).
    found = glob.glob(os.path.join(project, "builds", "gv-measure", "*", name + ".exe")) + \
        glob.glob(os.path.join(project, "builds", "gv-measure", name + ".exe"))
    return max(found, key=os.path.getmtime) if found else None


def read_csv_frames(path):
    """Frame times (ms) from an Unreal CSV profile: (frames, {column: [values]}) for FrameTime, GameThreadTime,
    RenderThreadTime, GPUTime."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().split("\n")
    head = lines[0].split(",") if lines else []
    want = [c for c in ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime") if c in head]
    cols = {c: [] for c in want}
    for line in lines[1:]:
        row = line.split(",")
        if len(row) != len(head):  # the metadata row at the end, or a partial one
            continue
        try:
            values = {c: float(row[head.index(c)]) for c in want}
        except ValueError:
            continue
        for c in want:
            cols[c].append(values[c])
    return cols.get("FrameTime", []), cols


def cmd_build(project, args):
    """The packaged game run and measured (core/build_run.py), with Unreal's CSV profiler as its probe."""
    import build_run
    config = {}
    if args and not args[0].startswith("-"):
        config = gv.read_object(project, args[0])
        if config is None:
            return 2
    config.update(build_run.config_args(args))
    if not config.get("exe") and ("--make" in args or measure_stale(project)):
        ok, why = make_measure_build(project, 7200)
        if not ok:
            print("BUILD NOT RUN: " + why)
            return 2
    exe = measure_exe(project, config)
    if not exe:
        print("BUILD NOT RUN: the Development build has no game binary under builds/gv-measure")
        return 2
    c = dict(build_run.DEFAULTS, **config)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "build_probe.json")
    game_log = out + ".game.log"
    build_root = os.path.join(project, "builds", "gv-measure")
    map_arg = [c["scene"]] if c.get("scene") else []

    def command(frames):
        return [exe] + map_arg + ["-windowed", "-resx=1280", "-resy=720", "-unattended", "-abslog=" + game_log,
                                  "-csvCaptureFrames=%d" % frames, "-ExitAfterCsvProfiling",
                                  "-ExecCmds=r.VSync 0, t.MaxFPS 0, t.IdleWhenNotForeground 0"]

    def fresh(cmd):  # each run starts with no log, so "loaded" is this run's
        if os.path.exists(game_log):
            os.remove(game_log)
        return cmd

    def loaded():
        try:
            with open(game_log, encoding="utf-8", errors="replace") as fh:
                return "LogLoad: Took" in fh.read()
        except OSError:
            return False

    def newest_csv(since):
        found = [f for f in glob.glob(os.path.join(build_root, "**", "Profiling", "CSV", "*.csv"), recursive=True)
                 if os.path.getmtime(f) >= since]
        return max(found, key=os.path.getmtime) if found else None

    limit = float(c["warmup"]) + float(c["seconds"]) + float(c["startup_s"]) + 120
    # A first, short run: past Windows checking a new program, and the frame rate, to know how many frames
    # the asked seconds take (the profiler counts frames, not seconds).
    note = build_run.prime(project, exe, fresh(command(120)), out, limit, cwd=os.path.dirname(exe))
    since = time.time()
    build_run.run(fresh(command(300)), out, limit, cwd=os.path.dirname(exe), first_seen=loaded)
    calib = newest_csv(since)
    fps = 60.0
    if calib:
        frames, _ = read_csv_frames(calib)
        if frames:
            mid = sorted(frames[len(frames) // 3:])
            fps = max(10.0, 1000.0 / mid[len(mid) // 2]) if mid and mid[len(mid) // 2] > 0 else 60.0
    want = int(fps * (float(c["warmup"]) + float(c["seconds"]))) + 30
    print("running %s for about %.0f s (+%.0f s warmup; %d frames at the %.0f a second it ran)..." % (
        os.path.relpath(exe, project), float(c["seconds"]), float(c["warmup"]), want, fps), flush=True)
    since = time.time()
    ran = build_run.run(fresh(command(want)), out, limit, cwd=os.path.dirname(exe), first_seen=loaded)
    if os.path.exists(game_log):
        ran["text"] += open(game_log, encoding="utf-8", errors="replace").read()
        ran["log"] = game_log
    probe = {}
    csv_path = newest_csv(since)
    if csv_path:
        frames, cols = read_csv_frames(csv_path)
        t, kept, start = 0.0, [], None
        for i, f in enumerate(frames):  # leave out the warmup (the first row is the engine's whole start: not a frame)
            if i == 0:
                continue
            t += f / 1000.0
            if t >= float(c["warmup"]):
                start = i if start is None else start
                kept.append(f)
        probe = {"frames_ms": kept}
        parts = []
        for col, label in (("GameThreadTime", "game thread"), ("RenderThreadTime", "render thread"), ("GPUTime", "GPU")):
            v = cols.get(col, [])[start or 0:]
            if v:
                parts.append("%s %.1f ms" % (label, build_run.percentile(v, 50)))
        if parts:
            probe["split"] = "median " + ", ".join(parts)
    elif not ran["hung"]:
        probe = {"error": "Unreal wrote no CSV profile (is it a Development build? Shipping has no profiler)"}
    res = build_run.analyze(config, ran, probe, r"Log\w+: Error: |Fatal error|Unhandled Exception",
                            os.path.relpath(exe, project).replace(os.sep, "/"), note)
    if probe.get("split"):
        res["lines"].append(probe["split"])
    if c["inputs"]:
        res["lines"].append("no random presses: a packaged Unreal game has no probe of game-dev-verify's in it, so it "
                            "runs on its own (idle, or its own attract mode)")
    return build_run.finish(project, config, res)


def cmd_all(project, args):
    """Every check with a config in verify/, after load, in one warm editor; a table at the end."""
    known = (COMMANDS - {"shots"}) | {"a11y", "l10n", "shots", "build", "export", "health", "data", "rpc", "handheld", "pieces", "sheet", "brief"}
    opened = not warm_pid(project) and main(["--project", project, "warm"]) == 0
    try:
        return gv.run_all(project, known, args, lambda spec: main(["--project", project] + spec))
    finally:
        if opened:
            main(["--project", project, "stop"])


def cmd_brief(project, args):
    """Grades a design brief from the checks its lines name, each run once, in one warm editor (core/brief.py)."""
    files = [a for a in args if not a.startswith("-")]
    if not files:
        print("usage: gv-unreal brief verify/brief.md [--seconds 300]", file=sys.stderr)
        return 2
    seconds = int(args[args.index("--seconds") + 1]) if "--seconds" in args[:-1] else 300
    import brief
    opened = not warm_pid(project) and main(["--project", project, "warm"]) == 0
    try:
        return brief.main(project, "unreal", files[0], lambda argv: main(["--project", project] + list(argv)), seconds)
    finally:
        if opened:
            main(["--project", project, "stop"])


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
    force_build = False
    if command in ("", "help", "-h", "--help"):
        print(__doc__.split("\n", 2)[2].strip())
        return 2
    if command == "demo":
        return cmd_demo(args)
    if command == "install":
        return cmd_install(args[0] if args else "")
    # Shared checks can return early without writing a report. Never apply their flags to an old one.
    marker = os.path.join(project, "reports", "gv", ".last")
    if command in ("a11y", "l10n", "handheld", "health", "rpc", "export", "brief", "build") and os.path.exists(marker):
        os.remove(marker)
    if command in ("a11y", "l10n"):  # the shared core's, the same on every engine
        if command == "a11y" and not args:
            print("usage: %s a11y CONFIG" % TOOL_NAME, file=sys.stderr)
            return 2
        module = __import__(command)
        rc = module.main([project] + list(args))
        return finish(project, command, args, rc)
    if command == "dashboard":
        return gv.cmd_dashboard(project)
    if command == "doctor":
        import unreal_doctor
        unreal, note = find_unreal(project)
        return unreal_doctor.main(project, uproject(project), unreal, note, plugin_dir(project), editor_target(project))
    if command == "init":
        return cmd_init(project, args[0] if args else "")
    if command == "stop":
        return cmd_stop(project)
    if command == "handheld":  # ui at 1280x800 and input for a gamepad, in one warm editor, plus text fields
        import handheld
        opened = not warm_pid(project) and main(["--project", project, "warm"]) == 0
        try:
            rc = handheld.run(project, "unreal", list(args), lambda spec: main(["--project", project] + spec))
        finally:
            if opened:
                main(["--project", project, "stop"])
        return finish(project, command, args, rc)
    if command == "changed":
        ref = args.pop(0) if args and not args[0].startswith("-") else "HEAD"
        files, why = gv.changed_files(project, ref)
        if files is None:
            print("CHANGED NOT RUN: " + why)
            return 2
        sources = [f for f in files if not f.startswith(("tools/unreal-ai/", "tools/unreal-network/", "tools/unreal-gas/")) and "source" in f.lower().split("/") and
                   f.lower().endswith((".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".inl", ".build.cs", ".target.cs"))]
        if sources:
            # A header or deleted file can invalidate any Blueprint. Let UnrealBuildTool decide what to recompile.
            print("changed: %d C++ file(s) including %s; building the editor target and loading all assets" % (
                len(sources), sources[0]), flush=True)
            force_build = True
        else:
            listed, count = gv.changed_list(project, ref, "unreal", files)
            if not count:
                print("changed: no Unreal assets or C++ sources changed since %s" % ref)
                return 0
            print("changed: %d file(s) since %s; loading them and what depends on them" % (count, ref), flush=True)
            args = ["--only-file", listed] + args
        command = "load"
    if command == "import":
        print("IMPORT: nothing to do on Unreal: assets are imported in the editor and saved as .uasset files, which "
              "git carries; after a pull, gv-unreal load opens every one (a C++ project's code is built first)")
        return 0
    if command == "flaky":
        import flaky
        only = args[args.index("--only") + 1] if "--only" in args else ""
        return flaky.report(project, os.path.join(project, "Saved", "gv_history", "results.tsv"), only)
    if command == "health":  # read from the project's files: no editor
        import health_check
        rc = health_check.main(project, "unreal", list(args))
        return finish(project, command, args, rc)
    if command == "rpc":  # read from the project's code: no editor
        import rpc_audit
        rc = rpc_audit.main(project, "unreal", args[0] if args and not args[0].startswith("-") else None)
        return finish(project, command, args, rc)
    if command == "export":  # read from the project's files: no editor
        import export_check
        rc = export_check.main(project, "unreal", args[0] if args and not args[0].startswith("-") else None)
        return finish(project, command, args, rc)
    if command == "map":
        import project_map
        return project_map.write(project, project_map.unreal_map(project))
    if command == "again":
        again = gv.again_args(project, args, "gv-unreal")
        return main(["--project", project] + again) if again else 2
    if command == "all":
        return cmd_all(project, args)
    if command == "brief":
        rc = cmd_brief(project, args)
        return finish(project, command, args, rc)
    if command == "gas_batch" and "--exe" in args:
        import gas_batch
        rc = gas_batch.packaged(project, args)
        return finish(project, command, args, rc)
    if command == "build":
        rc = cmd_build(project, args)
        return finish(project, command, args, rc)
    if command not in COMMANDS and command not in ("warm", "scenarios"):
        print("unknown command '%s' (gv-unreal help)" % command, file=sys.stderr)
        return 2
    if not uproject(project):
        print("no .uproject here or above: run it in an Unreal project, or pass --project DIR", file=sys.stderr)
        return 2
    if os.path.exists(marker):
        os.remove(marker)
    refused = config_problem(project, command, args)
    if refused is not None:
        return finish(project, command, args, refused)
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
    own = (force_build or command in GRAPHICS_CHECKS or command in ("test", "scenarios")
           or command in ("dedicated", "gas", "gas_prediction", "gas_batch") or (command == "ai" and needs_tree_plugin(project, args)))
    if warm and not own:
        rc = run_warm(project, command, args, timeout)
        return finish(project, command, args, rc)
    if warm:
        print("  (the warm editor steps aside: this needs an editor of its own)")
        cmd_stop(project, quiet=True)
    try:
        return main_cold(unreal, project, command, args, timeout, force_build)
    finally:
        if warm:
            idle = open(os.path.join(serve_dir(project), "idle"), encoding="utf-8").read().strip() \
                if os.path.exists(os.path.join(serve_dir(project), "idle")) else "300"
            with contextlib.redirect_stdout(io.StringIO()):
                cmd_warm(unreal, project, ["--idle", idle], timeout)


def finish(project, command, args, rc):
    marker = os.path.join(project, "reports", "gv", ".last")
    known = [a for a in args if a in ("--accept-known", "--new")] if rc in (0, 1) else []
    if os.path.exists(marker):  # known findings and the trend line (core/postrun.py)
        import postrun as post
        rc = post.main([project, str(rc)] + known)
    gv.record_history(project, command, args, rc)
    return rc


def main_cold(unreal, project, command, args, timeout, force_build=False):
    """Runs the command in an editor of its own (the C++ built first)."""
    ok, built = build_modules(unreal, project, max(timeout, 3600), force=force_build)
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
        elif command == "scenarios":
            rc = cmd_scenarios(unreal, project, args, timeout)
        else:
            rc = cmd_check(unreal, project, command, args, timeout)
    except KeyboardInterrupt:
        rc = 130
    return finish(project, command, args, rc)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
