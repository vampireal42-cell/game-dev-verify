"""gv-unity: Game-Dev-Verify for Unity. Python 3.8+, standard library only.

usage: gv-unity [--project DIR] COMMAND [args]
  load [CONFIG]          open every scene and prefab and load every asset: compile errors, missing scripts,
                         deleted references, missing shaders, errors logged while loading (--skip Assets/A,..)
  level CONFIG           a NavMesh baked in memory: goals the player can't reach, doors a body doesn't fit
                         through, markers inside walls, budgets
  anim [CONFIG]          Animator Controllers, clips and the code driving them: unreachable states, missing and
                         unknown parameters, curves pointing at renamed bones, events with no receiver, loops that snap
  save CONFIG            the game's own save and load, round trip: every changed value compared after loading
  shots CONFIG [--accept NAME|all]
                         renders each shot (needs a GPU) and compares it with its baseline, tolerant of GPU
                         noise; --accept makes the new picture the baseline
  assets CONFIG          models (size, centimetres, lying down, pivot, triangles, materials, collision), textures
                         (size, power of two, mipmaps, pixel art imported blurred) and a credits row for each
  audio CONFIG           loudness and peaks per category (measured by the core), 3D sounds heard everywhere or
                         too near or far, sources on the wrong mixer group, sounds nothing uses
  monkey CONFIG          play mode: random presses of the bound controls per seed; errors, NaN, falling out of
                         the world; each failing run saved as a replay
  determinism CONFIG     play mode: the same seeded inputs twice; the first frame where the runs split
  replay CONFIG|FILE     play mode: recorded inputs again; errors, and whether things end where they did
                         (record one in the editor: Tools > Game-Dev-Verify > Record a replay)
  bot CONFIG             play mode: walks to each goal with the real controls along a NavMesh baked in memory;
                         stuck, timed out, errors; the route saved as a replay
  gameplay CONFIG        play mode: combat, damage, inventory, interaction and objectives: act, then measure
  travel CONFIG          play mode: scene changes: the right scene and player, and progress that must survive
  ai CONFIG              play mode: an enemy's state, detection, path, chase and attacks, frame by frame
  multiplayer CONFIG [--build]
                         a host and clients, each a built player (Netcode for GameObjects): replication, RPCs, server
                         authority, player sync, desync; rebuilt when the game changed
  dedicated CONFIG [--build]
                         the same with a dedicated server: what late joiners and returning players see
  physics CONFIG         step each scene's physics: bodies falling out, exploding apart, never resting; thin walls
                         a fast ball goes through
  ui CONFIG              uGUI screens at several sizes: off-screen, cut text, overlaps, font size, contrast,
                         gamepad navigation, touch targets, and every string 40% longer (needs com.unity.ugui)
  input [CONFIG]         Input System actions and Input Manager axes against the code: missing, unbound, shared,
                         no gamepad, old input switched off, no rebinding
  startup [CONFIG]       each scene opened after unloading the last: load time, memory, ~texture memory, the
                         biggest files it pulls in (default: the build's first scene)
  perf CONFIG            play mode: main-thread time per frame (no rendering in batch mode), garbage per frame,
                         hitches, with the monkey's random inputs
  soak CONFIG [--seconds N]
                         play mode for a long time: GameObjects that keep climbing (fail), memory and frame
                         time growing late (warn); shorter than min_seconds is never a pass
  a11y CONFIG            colours colour-blind players can't tell apart, subtitle timing, colour-blind views of
                         screenshots (the shared core's check, as on Godot)
  l10n [CONFIG]          translations: missing, unknown keys, placeholders, text too long to fit (default: Assets/**/*.po)
  build [CONFIG] [--seconds N] [--scene NAME]
                         the built player (builds/**/*.exe) run and measured: startup, frame time with rendering,
                         memory and its growth, crashes, errors in its log (needs a build made after this package
                         was in the project: its probe ships in the build and wakes only for this)
  import                 open the project once (batch mode): imports what changed after a pull, compiles, quits
  scenarios [--repeat N] [--playmode]
                         the tests N times, each failure retried once; every outcome to a history flaky reads
  flaky [--only NAME]    from that history: proven flaky (passed only on the retry, or both on one commit),
                         fixed or flaky, failing, stable; fewer than 3 runs is only suspected
  all [--skip a,b] [--only a,b]
                         load, then every check with a config in verify/, in one warm editor; a table at the end
  again [COMMAND]        run the last check (or COMMAND's last run) again, as it ran: fix, then again
  data CONFIG            ScriptableObject assets against rules (range, required, one of, unique, exists),
                         every value side by side
  health [CONFIG] [--changed REF --owner NAME]
                         UnityEvents calling methods that are gone, Find("...") of objects no scene has, unused files; files changed outside an owner's folders
  export [CONFIG]        what a build would drop or break: build list, scenes loaded by name, Resources, StreamingAssets, editor code in the game
  rpc [CONFIG]           network trust: [Rpc]/[ServerRpc]/Mirror [Command] any client can call with no sender check, object parameters, BinaryFormatter
  pieces CONFIG          kit prefabs before you build with them: collision vs mesh, z-fighting, who fits through, walls that stop, walkable tops, climbs
  sheet CONFIG           front, side and top views of prefabs and models with bounds, size, bones and named points (needs a GPU)
  level2d CONFIG         a 2D level: platformer jump chains or top-down paths to every goal, doors, spawns in walls
  tiles [CONFIG]         Tile assets: collision against the drawn pixels (invisible walls, empty space, no collision)
  anim2d CONFIG          2D character clips: feet sinking or floating, pops, loops, held items, sprite frames that jump
  fit CONFIG [--write]         where each held item should sit in the hand (the anim config's characters); --write puts it in the prefab
  coop CONFIG [--build]        a host and N clients, each a built player (Netcode for GameObjects): steps, expectations, desync, lag
  brief FILE.md [--seconds S]  each line of a design brief graded built, broken, missing or unchecked from the check its tag names
  handheld [CONFIG]      a PC handheld (Steam Deck): every ui check at 1280x800, actions with no gamepad
                         button, UI that doesn't scale, text fields that need the on-screen keyboard
  changed [REF]          load only what changed since REF (default HEAD: uncommitted work) and what depends on it
  map                    PROJECT_MAP.md for agents: classes, fields, events, input actions, scenes or maps, assets
  warm [--idle S]        start an editor that stays open for the checks that follow (one editor start instead of
                         one per check); it quits after S seconds with none (default 300), or on: stop
  stop                   quit the warm editor
  measure                find what setup needs: player bodies (size, speeds), markers, rigs, UI screens, input
                         actions, sound folders and mixers, settings (reports/gv/measure.json)
  init PRESET            write starting configs to verify/ for a kind of game (never overwrites one)
  test [--playmode]      the project's Unity Test Framework tests (EditMode; --playmode for PlayMode)
  install PROJECT        the package into Packages/, gv-unity into tools/, the gvu-* skills into .claude/skills
  demo                   every check on unity/Example (each hides bugs on purpose), one line each
  dashboard              reports/gv/index.html from every report, Godot and Unity alike
Every check exits 0 (passed), 1 (failed) or 2 (not run: never a pass) and writes reports/gv/NAME.md and .json.
Also: --accept-known, --new (known findings), as gv.
UNITY sets the editor executable (default: the version in ProjectSettings/ProjectVersion.txt, from Unity Hub);
GV_TIMEOUT the time limit per run in seconds (default 900). Close the Unity editor on the project first:
batch mode can't open a project the editor has open.
"""
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gv  # noqa: E402  (bin/gv.py: history, post-run, dashboard, stopping a process tree; it adds core/ to the path)

COMMANDS = {"load", "physics", "ui", "input", "level", "anim", "save", "shots", "assets", "audio", "monkey", "determinism", "replay", "bot", "measure", "perf", "soak", "startup", "pieces", "sheet", "level2d", "tiles", "anim2d", "fit", "coopbuild"}  # run inside Unity by GameDevVerify.Gv.Run
SHOW = re.compile(r"error CS\d+|Aborting batchmode|another Unity instance is running|No valid Unity Editor license|executeMethod class")


def find_project(argv):
    if "--project" in argv:
        i = argv.index("--project")
        return os.path.abspath(argv[i + 1]), argv[:i] + argv[i + 2:]
    d = os.getcwd()
    while True:
        if os.path.isfile(os.path.join(d, "ProjectSettings", "ProjectVersion.txt")):
            return d, argv
        parent = os.path.dirname(d)
        if parent == d:
            return os.getcwd(), argv
        d = parent


def editor_version(project):
    try:
        text = open(os.path.join(project, "ProjectSettings", "ProjectVersion.txt"), encoding="utf-8").read()
    except OSError:
        return ""
    m = re.search(r"m_EditorVersion:\s*(\S+)", text)
    return m.group(1) if m else ""


def hub_editors():
    """{version: executable} of the editors Unity Hub installed."""
    roots = {"nt": [os.path.join(os.environ.get("ProgramFiles", "C:/Program Files"), "Unity", "Hub", "Editor", "*", "Editor", "Unity.exe")],
             "posix": ["/Applications/Unity/Hub/Editor/*/Unity.app/Contents/MacOS/Unity", os.path.expanduser("~/Unity/Hub/Editor/*/Editor/Unity")]}
    found = {}
    for pattern in roots.get(os.name, []):
        for exe in glob.glob(pattern):
            parts = exe.replace("\\", "/").split("/")
            version = parts[parts.index("Editor") + 1] if "Editor" in parts else exe
            found[version] = exe
    return found


def find_unity(project):
    if os.environ.get("UNITY"):
        return os.environ["UNITY"], ""
    editors = hub_editors()
    want = editor_version(project)
    if want in editors:
        return editors[want], ""
    if editors:
        newest = sorted(editors, key=lambda v: [int(x) if x.isdigit() else 0 for x in re.split(r"[.a-z]", v)])[-1]
        return editors[newest], "the project wants Unity %s; using %s (set UNITY to choose)" % (want or "?", newest)
    return "", "no Unity editor found: install one with Unity Hub, or set UNITY to Unity.exe"


def serve_dir(project):
    return os.path.join(project, "Library", "gv_serve")


def warm_pid(project):
    """The warm editor's process id when one is open on the project and ready, else None."""
    try:
        pid = int(open(os.path.join(serve_dir(project), "ready"), encoding="utf-8").read().strip())
    except (OSError, ValueError):
        return None
    return pid if gv.pid_alive(pid) else None


def cmd_warm(unity, project, args, timeout):
    if warm_pid(project):
        print("a warm editor is already open on this project")
        return 0
    d = serve_dir(project)
    os.makedirs(d, exist_ok=True)
    for name in ("ready", "request.json", "current.json", "reply.json"):
        if os.path.exists(os.path.join(d, name)):
            os.remove(os.path.join(d, name))
    idle = args[args.index("--idle") + 1] if "--idle" in args else "300"
    with open(os.path.join(d, "idle"), "w", encoding="utf-8") as fh:
        fh.write(idle)
    log = os.path.join(project, "Logs", "gv-unity-warm.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    if os.path.exists(log):
        os.remove(log)
    cmd = [unity, "-batchmode", "-nographics", "-projectPath", project, "-logFile", log,
           "-executeMethod", "GameDevVerify.Server.Start", "-gvserve", "-gvidle", idle]
    kw = {"creationflags": 0x00000200 | 0x00000008} if os.name == "nt" else {"start_new_session": True}  # detached
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    started = time.time()
    while time.time() - started < timeout:
        if warm_pid(project):
            print("warm editor open (pid %d); it quits after %s s with no check, or on: gv-unity stop" % (proc.pid, idle))
            return 0
        if proc.poll() is not None:
            text = open(log, encoding="utf-8", errors="replace").read() if os.path.exists(log) else ""
            print("WARM NOT RUN: %s (Unity exit %d; log: %s)" % (explain(proc.returncode, text) or "Unity stopped", proc.returncode, log))
            return 2
        time.sleep(0.5)
    gv.stop_tree(proc)
    print("WARM NOT RUN: the editor wasn't ready in %d s" % timeout)
    return 2


def cmd_stop(project, quiet=False):
    pid = warm_pid(project)
    if not pid:
        if not quiet:
            print("no warm editor is open on this project")
        return 0
    send(project, ["stop"])
    started = time.time()
    while gv.pid_alive(pid) and time.time() - started < 60:
        time.sleep(0.5)
    if gv.pid_alive(pid):  # it didn't quit: it's ours, started by warm
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)] if os.name == "nt" else ["kill", "-9", str(pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(os.path.join(serve_dir(project), "ready")):
        os.remove(os.path.join(serve_dir(project), "ready"))
    if not quiet:
        print("warm editor stopped")
    return 0


def send(project, args):
    import uuid
    rid = uuid.uuid4().hex
    d = serve_dir(project)
    for name in ("reply.json",):
        if os.path.exists(os.path.join(d, name)):
            os.remove(os.path.join(d, name))
    tmp = os.path.join(d, "request.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"id": rid, "args": list(args)}, fh)
    os.replace(tmp, os.path.join(d, "request.json"))
    return rid


def run_warm(project, args, timeout):
    """Runs a check in the warm editor, printing its lines as they come. Returns (exit code, its part of the log)."""
    log = os.path.join(project, "Logs", "gv-unity-warm.log")
    pos = os.path.getsize(log) if os.path.exists(log) else 0
    pid = warm_pid(project)
    rid = send(project, args)
    reply = os.path.join(serve_dir(project), "reply.json")
    text, started = "", time.time()

    def drain():
        nonlocal pos, text
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                fh.seek(pos)
                chunk = fh.read()
                pos = fh.tell()
        except OSError:
            return
        text += chunk
        for line in chunk.splitlines():
            if line.startswith("GV| ") and not line.startswith(("GV| GV-START", "GV| GV-DONE", "GV| warm editor")):
                print(line[4:], flush=True)
            elif SHOW.search(line):
                print("  " + line.strip(), flush=True)

    while True:
        drain()
        if os.path.exists(reply):
            try:
                data = json.load(open(reply, encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            if data.get("id") == rid:
                time.sleep(0.2)
                drain()
                return int(data.get("code", 2)), text
        if not gv.pid_alive(pid):
            drain()
            return 2, text + "\nthe warm editor stopped"
        if time.time() - started > timeout:
            cmd_stop(project, quiet=True)
            print("STOPPED: Unity ran past %d s (GV_TIMEOUT); the warm editor was stopped" % timeout, file=sys.stderr)
            return 124, text
        time.sleep(0.3)


def run_unity(unity, project, extra, timeout, log, graphics=False):
    """Runs Unity in batch mode, printing the check's own lines (and compile errors) as they come.
    Returns (exit code, the log's text). A check (-gv ...) goes to the warm editor when one is open, unless it
    needs graphics; anything else stops the warm editor first, since two editors can't share a project."""
    if "-gv" in extra and not graphics and warm_pid(project):
        return run_warm(project, extra[extra.index("-gv") + 1:], timeout)
    if warm_pid(project):
        print("  (the warm editor steps aside: this needs an editor of its own)")
        cmd_stop(project, quiet=True)
        try:
            return run_unity(unity, project, extra, timeout, log, graphics)
        finally:
            idle = open(os.path.join(serve_dir(project), "idle"), encoding="utf-8").read().strip() \
                if os.path.exists(os.path.join(serve_dir(project), "idle")) else "300"
            with open(os.devnull, "w") as quiet:
                saved, sys.stdout = sys.stdout, quiet
                try:
                    cmd_warm(unity, project, ["--idle", idle], timeout)
                finally:
                    sys.stdout = saved
    if os.path.exists(log):
        os.remove(log)
    cmd = [unity, "-batchmode"] + ([] if graphics else ["-nographics"]) + ["-projectPath", project, "-logFile", log] + extra
    kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    state = {"pos": 0, "text": "", "shown": set()}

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
            if line.startswith("GV| "):
                print(line[4:], flush=True)
            elif SHOW.search(line) and line.strip() not in state["shown"]:
                state["shown"].add(line.strip())  # Unity logs each compile error several times
                print("  " + line.strip(), flush=True)

    started = time.time()
    while proc.poll() is None:
        drain()
        if time.time() - started > timeout:
            gv.stop_tree(proc)
            drain()
            print("STOPPED: Unity ran past %d s (GV_TIMEOUT)" % timeout, file=sys.stderr)
            return 124, state["text"]
        time.sleep(0.3)
    drain()
    return proc.returncode, state["text"]


def explain(rc, text):
    """A plain reason when Unity stopped before the check ran (exit 2), or None."""
    if "another Unity instance is running" in text or "It looks like another Unity instance" in text:
        return "the Unity editor has this project open: close it, then run again (batch mode can't share a project)"
    if "No valid Unity Editor license" in text or "License is not active" in text:
        return "Unity has no active licence: open Unity Hub, sign in and activate a (free Personal) licence"
    if compile_errors(text):
        return "the project's scripts don't compile (the errors are above): fix them first"
    if "executeMethod class 'GameDevVerify.Gv' could not be found" in text:
        return "the Game-Dev-Verify package isn't in the project: gv-unity install PROJECT"
    said = [l.split("GV|", 1)[1].strip() for l in text.splitlines() if "GV|" in l]
    said = [l for l in said if l and not re.match(r"^[A-Z0-9 _-]+(PASSED|FAILED|NOT RUN)$", l)
            and not l.startswith(("GV-START", "GV-DONE", "warm editor"))]
    if said:  # the check itself said why it stopped (a config it can't read, a scene it can't open)
        return said[-1]
    return None


def compile_errors(text):
    seen, out = set(), []
    for line in text.splitlines():
        m = re.search(r"(\S+\(\d+,\d+\)): error (CS\d+): (.*)", line)
        if m and line not in seen:
            seen.add(line)
            out.append((m.group(1), m.group(2), m.group(3).strip()))
    return out


def report(project, name, res, config=None):
    import report as core_report  # core/report.py
    return core_report.finish(name, res, config or {}, os.path.join(project, "reports", "gv", name + ".md"))


def cmd_check(unity, project, command, args, timeout):
    log = os.path.join(project, "Logs", "gv-unity-%s.log" % command)
    os.makedirs(os.path.dirname(log), exist_ok=True)
    rest = list(args)
    if rest and not rest[0].startswith("-"):
        rest = ["--config", rest[0]] + rest[1:]
    started = time.time() - 1
    rc, text = run_unity(unity, project, ["-executeMethod", "GameDevVerify.Gv.Run", "-gv", command] + rest, timeout, log,
                         graphics=command in ("shots", "sheet"))
    if command in ("tiles", "anim2d") and rc == 0:  # Unity listed the tiles or frames; reading pixels is the core's
        core = __import__(command)
        return core.main(project, args[0] if args and not args[0].startswith("-") else None)
    if command == "anim" and rc == 0 and os.path.exists(os.path.join(project, "reports", "gv", "anim_raw.json")) \
            and os.path.getmtime(os.path.join(project, "reports", "gv", "anim_raw.json")) >= started:
        import anim_frames  # Unity sampled the characters' clips; the frame rules are the core's
        return anim_frames.main(project, args[0] if args and not args[0].startswith("-") else None)
    if command == "fit" and rc == 0:  # Unity sampled the frames; the search is the core's, then --write puts it in the prefab
        import grip_fit
        cfg = args[0] if args and not args[0].startswith("-") else None
        rc = grip_fit.main(project, cfg)
        if rc in (0, 1) and "--write" in args:
            wrote, text = run_unity(unity, project, ["-executeMethod", "GameDevVerify.Gv.Run", "-gv", "fitapply"] + (["--config", cfg] if cfg else []),
                                    timeout, os.path.join(project, "Logs", "gv-unity-fitapply.log"))
            if wrote != 0:
                print("FIT WRITE FAILED (Unity exit %d; log: Logs/gv-unity-fitapply.log)" % wrote)
                return 2
        return rc
    if command == "sheet" and rc == 0:
        import sheet as core_sheet  # Unity rendered the views; the marks and the report are the core's
        return core_sheet.main(project, args[0] if args and not args[0].startswith("-") else None)
    if command == "pieces" and rc == 0 and args and not args[0].startswith("-"):
        import pieces as core_pieces  # Unity probed the pieces; the z-fighting search and the report are the core's
        return core_pieces.main(project, args[0])
    if command in ("shots", "audio") and rc in (0, 1) and args and not args[0].startswith("-"):
        # Unity rendered the pictures or handed over the samples; comparing and measuring are the core's,
        # shared by every engine.
        core = __import__(command)
        return core.main([project] + list(args))
    if rc in (0, 1, 2) and os.path.exists(os.path.join(project, "reports", "gv", ".last")):  # the check wrote its report
        return rc
    why = explain(rc, text)
    if command == "load" and why and "compile" in why:
        import report as core_report
        errors = compile_errors(text)
        found = [core_report.finding("load_compile", "fail", "code", "%s %s: %s" % e, e[0].split("(")[0]) for e in errors]
        return report(project, "load", {"count": max(1, len(errors)), "findings": found, "lines": ["%d compile error(s)" % len(errors)],
                                        "looked_at": "Looked at the scripts: they don't compile, so nothing else could load."})
    print("%s NOT RUN: %s (Unity exit %d; log: %s)" % (command.upper(), why or "Unity stopped before the check finished", rc, log))
    return 2


def cmd_test(unity, project, args, timeout):
    platform = "PlayMode" if "--playmode" in args else "EditMode"
    try:
        manifest = open(os.path.join(project, "Packages", "manifest.json"), encoding="utf-8").read()
    except OSError:
        manifest = ""
    if "com.unity.test-framework" not in manifest:
        # Without it Unity ignores -runTests and waits until the time limit.
        print("TEST NOT RUN: the project doesn't have the Unity Test Framework package (com.unity.test-framework):"
              " add it in the Package Manager, then write tests")
        return 2
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    xml = os.path.join(folder, "unity_tests.xml")
    if os.path.exists(xml):
        os.remove(xml)
    log = os.path.join(project, "Logs", "gv-unity-test.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    rc, text = run_unity(unity, project, ["-runTests", "-testPlatform", platform, "-testResults", xml], timeout, log)
    if not os.path.exists(xml):
        print("TEST NOT RUN: %s (Unity exit %d; log: %s)" % (explain(rc, text) or "no test results were written", rc, log))
        return 2
    return report(project, "test", read_nunit(xml, platform))


def test_outcomes(path):
    """[(test, "pass"|"fail", detail)] from Unity's NUnit 3 results (skipped tests left out)."""
    root = ET.parse(path).getroot()
    out = []
    for case in root.iter("test-case"):
        result = case.get("result", "")
        if result == "Passed":
            out.append((case.get("fullname", ""), "pass", ""))
        elif result == "Failed":
            msg = (case.findtext("failure/message") or "").strip().splitlines()
            out.append((case.get("fullname", ""), "fail", msg[0] if msg else "failed"))
    return out


def cmd_scenarios(unity, project, args, timeout):
    """The project's tests run --repeat N times (default 1), each failure run once more: a pass then is
    pass-on-retry. Every test's outcome goes to Library/gv_history/results.tsv, which `flaky` reads."""
    import flaky
    repeat = int(args[args.index("--repeat") + 1]) if "--repeat" in args else 1
    platform = "PlayMode" if "--playmode" in args else "EditMode"
    history = os.path.join(project, "Library", "gv_history", "results.tsv")
    xml = os.path.join(project, "reports", "gv", "unity_tests.xml")
    log = os.path.join(project, "Logs", "gv-unity-test.log")
    os.makedirs(os.path.dirname(xml), exist_ok=True)
    worst = 0
    for i in range(repeat):
        if os.path.exists(xml):
            os.remove(xml)
        rc, text = run_unity(unity, project, ["-runTests", "-testPlatform", platform, "-testResults", xml], timeout, log)
        if not os.path.exists(xml):
            print("SCENARIOS NOT RUN: %s (Unity exit %d; log: %s)" % (explain(rc, text) or "no test results were written", rc, log))
            return 2
        results = test_outcomes(xml)
        failed = [t for t, o, _ in results if o == "fail"]
        retried = {}
        if failed:
            os.remove(xml)
            run_unity(unity, project, ["-runTests", "-testPlatform", platform, "-testResults", xml,
                                       "-testFilter", ";".join(failed)], timeout, log)
            if os.path.exists(xml):
                retried = {t: o for t, o, _ in test_outcomes(xml)}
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
    print("history: %s (gv-unity flaky reads it)" % history)
    print("SCENARIOS %s" % ("FAILED" if worst else "PASSED"))
    return worst


def read_nunit(path, platform):
    """Unity's NUnit 3 results as a report: one finding per failed test."""
    root = ET.parse(path).getroot()
    found, lines, total = [], [], 0
    for case in root.iter("test-case"):
        total += 1
        result = case.get("result", "")
        if result == "Failed":
            msg = (case.findtext("failure/message") or "").strip().splitlines()
            found.append({"check": "test_failed", "level": "fail", "fixer": "code", "node": case.get("fullname", ""),
                          "text": "%s: %s" % (case.get("fullname", ""), msg[0] if msg else "failed")})
        elif result in ("Skipped", "Inconclusive"):
            found.append({"check": "test_skipped", "level": "note", "fixer": "code", "node": case.get("fullname", ""),
                          "text": "%s: %s" % (case.get("fullname", ""), result.lower())})
    passed = int(root.get("passed", 0) or 0)
    failed = int(root.get("failed", 0) or 0)
    lines.append("%s: %d test(s), %d passed, %d failed" % (platform, total, passed, failed))
    return {"count": total, "findings": found, "lines": lines, "looked_at": "Looked at %d %s test(s)." % (total, platform)}


def cmd_install(target):
    import shutil
    if not target or not os.path.isfile(os.path.join(target, "ProjectSettings", "ProjectVersion.txt")):
        print("usage: gv-unity install PROJECT_DIR   (a Unity project: it has ProjectSettings/ProjectVersion.txt)", file=sys.stderr)
        return 2
    target = os.path.abspath(target)
    repo = os.path.dirname(HERE) if os.path.isdir(os.path.join(os.path.dirname(HERE), "unity")) else None
    if repo is None:
        print("run install from a game-dev-verify checkout (bin/gv-unity.py)", file=sys.stderr)
        return 2
    package = os.path.join(target, "Packages", "com.gamedevverify.unity")
    if os.path.isdir(package):
        shutil.rmtree(package)
    shutil.copytree(os.path.join(repo, "unity", "Packages", "com.gamedevverify.unity"), package)
    print("copied Packages/com.gamedevverify.unity (an embedded package: Unity picks it up by itself)")
    tools = os.path.join(target, "tools")
    os.makedirs(tools, exist_ok=True)
    for name in ("gv-unity.py", "gv-unity.sh", "gv-unity.cmd", "gv.py"):
        shutil.copy(os.path.join(HERE, name), os.path.join(tools, name))
    core = os.path.join(tools, "core")
    if os.path.isdir(core):
        shutil.rmtree(core)
    shutil.copytree(os.path.join(repo, "core"), core, ignore=shutil.ignore_patterns("__pycache__"))
    presets = os.path.join(tools, "unity-presets")
    if os.path.isdir(presets):
        shutil.rmtree(presets)
    shutil.copytree(os.path.join(repo, "unity", "presets"), presets)
    print("copied tools/gv-unity.py (with .sh, .cmd), tools/core and tools/unity-presets")
    skills = os.path.join(repo, "skills")
    for skill in sorted(os.listdir(skills)):
        if skill.startswith("gvu-"):
            dst = os.path.join(target, ".claude", "skills", skill)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(skills, skill), dst)
            print("copied .claude/skills/%s" % skill)
    print("next: close the Unity editor on the project, then tools/gv-unity.sh load (PowerShell: tools\\gv-unity.cmd load)")
    print("keep reports/ out of version control (add it to .gitignore)")
    return 0


DEMO = ["load", "export", "health", "rpc", "data verify/data.json", "pieces verify/pieces.json", "sheet verify/sheet.json", "level2d verify/level2d.json", "level2d verify/topdown2d.json", "tiles verify/tiles.json", "anim2d verify/anim2d.json", "brief verify/brief.md", "handheld", "level verify/level.json", "physics verify/physics.json", "physics verify/physics2d.json", "ui verify/ui.json", "input", "anim verify/anim.json", "fit verify/anim.json", "coop verify/coop.json", "coop verify/coop_net.json", "save verify/save.json", "shots verify/shots.json", "assets verify/assets.json",
        "audio verify/audio.json", "monkey verify/monkey.json", "determinism verify/determinism.json",
        "replay verify/replay.json", "bot verify/bot.json", "bot verify/bot2d.json",
        "gameplay verify/gameplay.json", "travel verify/travel.json", "ai verify/ai.json",
        "multiplayer verify/multiplayer.json", "dedicated verify/dedicated.json", "test"]


def presets_dir():
    """unity/presets in a checkout; tools/unity-presets in a project it was installed into."""
    for d in (os.path.join(os.path.dirname(HERE), "unity", "presets"), os.path.join(HERE, "unity-presets")):
        if os.path.isdir(d):
            return d
    return None


def cmd_init(project, preset):
    import json
    folder = presets_dir()
    names = sorted(f[:-5] for f in os.listdir(folder) if f.endswith(".json")) if folder else []
    if preset not in names:
        print("usage: gv-unity init PRESET   (presets: %s)" % " ".join(names), file=sys.stderr)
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
    print("next: tools/gv-unity.sh measure, then fill in each file's _todo and REPLACE (the gvu-setup skill does this)")
    return 0


def cmd_coop(project, args):
    """The co-op smoke test: a host and N clients, each a built player (core/coop_run.py; the peer is
    Runtime/Netcode/CoopPeer.cs). Builds the player from the config's "scenes" first when the game changed since, or
    with --build. With an "exe" of the project's own, only when that file isn't there."""
    files = [a for a in args if not a.startswith("-")]
    if not files:
        print("usage: gv-unity coop verify/coop.json [--build]", file=sys.stderr)
        return 2
    cfg = gv.read_object(project, files[0])
    if cfg is None:
        return 2
    import coop_run
    if not cfg.get("exe"):
        exe = built_player(project, os.path.join(project, "builds", "gv-coop"), "Coop", cfg.get("scenes", []), "--build" in args)
        if not exe:
            print("COOP NOT RUN: the player didn't build (see above)")
            return 2
        return coop_run.run(project, cfg, exe)
    exe = os.path.join(project, cfg["exe"])  # a build of the project's own: used as it is
    if "--build" in args or not os.path.exists(exe):
        print("building the player for the co-op smoke (%s)..." % os.path.relpath(exe, project), flush=True)
        rc = main(["--project", project, "coopbuild", files[0], "--exe", exe])
        if rc != 0 or not os.path.exists(exe):
            print("COOP NOT RUN: the player didn't build (see above)")
            return 2
    if sys.platform == "darwin":
        exe = os.path.join(exe, "Contents", "MacOS", os.path.splitext(os.path.basename(exe))[0])
    return coop_run.run(project, cfg, exe)


PLAYED = {"gameplay", "travel", "ai"}  # Unity plays them (Editor/Play/ObserveCheck.cs), core/play_rules.py judges them
NETWORKED = {"multiplayer", "dedicated"}  # every peer a built player (Runtime/Netcode/NetObserve.cs), core/net_run.py


def cmd_played(project, command, args):
    """gameplay, travel, ai: Unity plays the config and writes down what it saw; core/play_rules.py judges it."""
    import play_rules
    if not args or args[0].startswith("-"):
        print("usage: gv-unity %s verify/%s.json" % (command, command), file=sys.stderr)
        return 2
    cfg, why = gv.read_config(project, args[0])
    if why:
        return gv.refuse(project, command, args, why)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)

    def play(todo):
        unity, note = find_unity(project)
        if note:
            print("  " + note)
        if not unity:
            return None
        plan, seen = (os.path.join(folder, "%s_%s.json" % (command, part)) for part in ("plan", "seen"))
        if os.path.exists(seen):
            os.remove(seen)
        with open(plan, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(todo, fh)
        log = os.path.join(project, "Logs", "gv-unity-%s.log" % command)
        os.makedirs(os.path.dirname(log), exist_ok=True)
        rc, text = run_unity(unity, project, ["-executeMethod", "GameDevVerify.Gv.Run", "-gv", command, "--config", plan],
                             int(os.environ.get("GV_TIMEOUT", "900")), log)
        try:
            with open(seen, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            print("%s (Unity exit %d; log: %s)" % (explain(rc, text) or "Unity stopped before it wrote what it saw", rc, log), file=sys.stderr)
            return None

    return play_rules.run(command, project, cfg, play, gv.report_out(project, command, args), missing_scene(project))


def built_player(project, folder, name, scenes, fresh):
    """A player built from SCENES into FOLDER, built again only when it's no longer the game (core/build_cache.py).
    What to start, or "" after saying why not."""
    import platform
    import build_cache
    exe = os.path.join(folder, name + {"win32": ".exe", "darwin": ".app"}.get(sys.platform, ".x86_64"))
    unity, _ = find_unity(project)
    try:
        made = os.stat(unity)
        editor = [os.path.abspath(unity), made.st_size, int(made.st_mtime)]
    except (OSError, TypeError):
        editor = [unity, 0, 0]

    def build():
        config = os.path.join(project, "reports", "gv", os.path.basename(folder) + "_build.json")
        os.makedirs(os.path.dirname(config), exist_ok=True)
        with open(config, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"scenes": scenes}, fh)
        return main(["--project", project, "coopbuild", config, "--exe", exe]) == 0

    facts = {"scenes": scenes, "the Unity editor": editor, "the platform": [sys.platform, platform.machine()]}
    if not build_cache.ensure(project, folder, exe, facts, build, fresh, lambda text: print(text, flush=True)):
        print("the player didn't build (see above)", file=sys.stderr)
        return ""
    return os.path.join(exe, "Contents", "MacOS", name) if sys.platform == "darwin" else exe


def net_player(project, scenes, fresh):
    # A security program may block or quarantine a player that was just built and talks to the network: the build then
    # says "Access is denied", or a peer stops answering. Its owner decides about that; see docs/unity.md.
    return built_player(project, os.path.join(project, "builds", "gv-net"), "Peer", scenes, fresh)


def missing_scene(project):
    def look(cfg, scenes):
        for path in scenes:
            if not path.startswith("Packages/") and not os.path.isfile(os.path.join(project, path)):
                return "scene: there is no %s in the project (write it like Assets/Scenes/Arena.unity)" % path
        return ""
    return look


def cmd_networked(project, command, args):
    """multiplayer, dedicated: a server and clients on this PC, each its own process of a built player."""
    import net_run
    files = [a for a in args if not a.startswith("-")]
    if not files:
        print("usage: gv-unity %s verify/%s.json [--build]" % (command, command), file=sys.stderr)
        return 2
    cfg, why = gv.read_config(project, files[0])
    if why:
        return gv.refuse(project, command, args, why)
    if isinstance(cfg, dict):  # net_run says so when it isn't
        cfg.setdefault("players", True)  # the NetworkManager's player objects
    built = {"exe": ""}

    def ready():
        built["exe"] = net_player(project, [cfg["scene"]] + [s for s in cfg.get("scenes", []) if s != cfg["scene"]], "--build" in args)
        return bool(built["exe"])

    def launch(peer):
        return [built["exe"], "-batchmode", "-nographics", "-logFile", peer["log"], "-gv-net", peer["dir"], "-gv-label", peer["label"], "-gv-role", peer["role"],
                "-gv-port", str(peer["connect_port"]), "-gv-first", str(peer["first"]), "-gv-adapter", cfg.get("adapter", ""),
                "-gv-player-name", cfg.get("player_name", "")] + (["-gv-dedicated"] if peer["dedicated"] else [])

    return net_run.run(command, project, cfg, launch, gv.report_out(project, command, args), missing_scene(project), ready)


def cmd_build(project, args):
    """The built player run and measured (core/build_run.py; the probe is Runtime/BuildProbe.cs)."""
    import build_run
    config = {}
    if args and not args[0].startswith("-"):
        config = gv.read_object(project, args[0])
        if config is None:
            return 2
    config.update(build_run.config_args(args))
    exe = build_run.find_exe(project, config)
    if not exe:
        print("BUILD NOT RUN: no build found (set \"exe\" in the config, or build one into builds/: File > Build Profiles)")
        return 2
    c = dict(build_run.DEFAULTS, **config)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "build_probe.json")
    player_log = out + ".player.log"
    base = [exe, "-logFile", player_log, "-gv-probe", out, "-gv-seed", str(c["seed"])] + (
        ["-gv-inputs"] if c["inputs"] else []) + (["-gv-scene", c["scene"]] if c.get("scene") else [])
    cmd = base + ["-gv-seconds", str(c["seconds"]), "-gv-warmup", str(c["warmup"])]
    limit = float(c["warmup"]) + float(c["seconds"]) + float(c["startup_s"]) + 60
    note = build_run.prime(project, exe, base + ["-gv-seconds", "0", "-gv-warmup", "0"], out, limit, cwd=os.path.dirname(exe))
    print("running %s for %.0f s (+%.0f s warmup)..." % (os.path.relpath(exe, project), float(c["seconds"]), float(c["warmup"])), flush=True)
    if os.path.exists(player_log):
        os.remove(player_log)
    ran = build_run.run(cmd, out, limit, cwd=os.path.dirname(exe))
    if os.path.exists(player_log):
        ran["text"] += open(player_log, encoding="utf-8", errors="replace").read()
        ran["log"] = player_log
    probe = {}
    if os.path.exists(out):
        try:
            data = json.load(open(out, encoding="utf-8"))
            probe = {"frames_ms": data.get("frames_ms", []), "error": data.get("error", ""), "presses": data.get("presses")}
        except ValueError:
            probe = {"error": "the probe's file is unreadable"}
    elif not ran["hung"]:
        probe = {"error": "no probe output: was the build made after the Game-Dev-Verify package (with its Runtime "
                          "probe) was in the project?"}
    res = build_run.analyze(config, ran, probe, r"^([A-Za-z0-9_.]*Exception: |Crash!!!|ERROR: |Error: )",
                            os.path.relpath(exe, project).replace(os.sep, "/"), note)
    rc = build_run.finish(project, config, res)
    import postrun as post
    return post.main([project, str(rc)])


def cmd_all(project, args):
    """Every check with a config in verify/, after load, in one warm editor; a table at the end."""
    known = (COMMANDS - {"shots"}) | {"a11y", "l10n", "shots", "build", "export", "health", "data", "rpc", "handheld", "pieces", "sheet", "level2d", "tiles", "anim2d", "brief", "coop"} | PLAYED | NETWORKED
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
        print("usage: gv-unity brief verify/brief.md [--seconds 300]", file=sys.stderr)
        return 2
    seconds = int(args[args.index("--seconds") + 1]) if "--seconds" in args[:-1] else 300
    import brief
    opened = not warm_pid(project) and main(["--project", project, "warm"]) == 0
    try:
        return brief.main(project, "unity", files[0], lambda argv: main(["--project", project] + list(argv)), seconds)
    finally:
        if opened:
            main(["--project", project, "stop"])


def cmd_demo(args=()):
    example = os.path.join(os.path.dirname(HERE), "unity", "Example")
    if not os.path.isdir(example):
        print("gv-unity demo runs on unity/Example in a game-dev-verify checkout", file=sys.stderr)
        return 2
    import json
    rows = []
    main(["--project", example, "warm"])  # one editor start for the checks, not one each
    try:
        _demo_rows(example, rows)
    finally:
        main(["--project", example, "stop"])
    print("")
    for name, rc, first, _ in rows:
        print("%-8s %-8s %s" % (name, {0: "pass", 1: "FAIL"}.get(rc, "not run"), first))
    import planted  # each run must find exactly what tests/planted/unity.json lists
    return planted.check("unity", [r for _, _, _, r in rows], record="--record" in args)


def _demo_rows(example, rows):
    import json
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


TOOL_NAME = "gv-unity"


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    project, argv = find_project(argv)
    command = argv[0] if argv else ""
    args = argv[1:]
    if command in ("", "help", "-h", "--help"):
        print(__doc__.split("\n", 2)[2].strip())
        return 2
    if command == "demo":
        return cmd_demo(args)
    if command in PLAYED or command in NETWORKED or command in ("coop", "data", "build"):
        # They can stop before writing a report: an old one must not be taken for theirs.
        old = os.path.join(project, "reports", "gv", ".last")
        if os.path.exists(old):
            os.remove(old)
    if command == "init":
        return cmd_init(project, args[0] if args else "")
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
    if command == "stop":
        return cmd_stop(project)
    if command == "flaky":
        import flaky
        only = args[args.index("--only") + 1] if "--only" in args else ""
        return flaky.report(project, os.path.join(project, "Library", "gv_history", "results.tsv"), only)
    if command == "handheld":  # ui at 1280x800 and input for a gamepad, in one warm editor, plus text fields
        import handheld
        opened = not warm_pid(project) and main(["--project", project, "warm"]) == 0
        try:
            rc = handheld.run(project, "unity", list(args), lambda spec: main(["--project", project] + spec))
        finally:
            if opened:
                main(["--project", project, "stop"])
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "changed":
        ref = args[0] if args and not args[0].startswith("-") else "HEAD"
        listed, count = gv.changed_list(project, ref, "unity")
        if listed is None:
            print("CHANGED NOT RUN: " + count)
            return 2
        if not count:
            print("changed: nothing in the project changed since %s" % ref)
            return 0
        print("changed: %d file(s) since %s; loading them and what depends on them" % (count, ref), flush=True)
        return main(["--project", project, "load", "--only-file", listed] + [a for a in args if a.startswith("-")])
    if command == "data":  # read from the project's files: no editor
        import data_check
        if not args or args[0].startswith("-"):
            print("usage: gv-unity data verify/data.json  (sets of ScriptableObject assets and their rules)", file=sys.stderr)
            return 2
        cfg = gv.read_object(project, args[0])
        if cfg is None:
            return 2
        rc = data_check.finish(project, data_check.unity(project, cfg), cfg)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "health":  # read from the project's files: no editor
        import health_check
        rc = health_check.main(project, "unity", list(args))
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "rpc":  # read from the project's code: no editor
        import rpc_audit
        rc = rpc_audit.main(project, "unity", args[0] if args and not args[0].startswith("-") else None)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "export":  # read from the project's files: no editor
        import export_check
        rc = export_check.main(project, "unity", args[0] if args and not args[0].startswith("-") else None)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "map":
        import project_map
        return project_map.write(project, project_map.unity_map(project))
    if command == "again":
        again = gv.again_args(project, args, "gv-unity")
        return main(["--project", project] + again) if again else 2
    if command == "all":
        return cmd_all(project, args)
    if command == "brief":
        rc = cmd_brief(project, args)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "coop":
        rc = cmd_coop(project, args)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command in PLAYED or command in NETWORKED:
        rc = (cmd_played if command in PLAYED else cmd_networked)(project, command, args)
        gv.record_history(project, command, args, rc)
        import postrun as post
        return post.main([project, str(rc)])
    if command == "build":
        rc = cmd_build(project, args)
        gv.record_history(project, command, args, rc)
        return rc
    if command == "warm":
        unity, note = find_unity(project)
        if not unity:
            print(note, file=sys.stderr)
            return 2
        return cmd_warm(unity, project, args, int(os.environ.get("GV_TIMEOUT", "900")))
    if command not in COMMANDS and command not in ("test", "scenarios", "import"):
        print("unknown command '%s' (gv-unity help)" % command, file=sys.stderr)
        return 2
    marker = os.path.join(project, "reports", "gv", ".last")
    if os.path.exists(marker):
        os.remove(marker)
    unity, note = find_unity(project)
    if not unity:
        print(note, file=sys.stderr)
        return 2
    if note:
        print("  " + note)
    timeout = int(os.environ.get("GV_TIMEOUT", "900"))
    try:
        if command == "import":  # open the project once: Unity imports what changed (after a pull), compiles, quits
            log = os.path.join(project, "Logs", "gv-unity-import.log")
            rc, text = run_unity(unity, project, ["-quit"], timeout, log)
            print("IMPORT %s" % ("done" if rc == 0 else "NOT RUN: %s (log: %s)" % (explain(rc, text) or "Unity exit %d" % rc, log)))
            return 0 if rc == 0 else 2
        rc = cmd_test(unity, project, args, timeout) if command == "test" else (
            cmd_scenarios(unity, project, args, timeout) if command == "scenarios" else cmd_check(unity, project, command, args, timeout))
    except KeyboardInterrupt:
        rc = 130
    known = [a for a in args if a in ("--accept-known", "--new")]
    if os.path.exists(marker):  # known findings and the trend line (core/postrun.py)
        import postrun as post
        rc = post.main([project, str(rc)] + known)
    gv.record_history(project, command, args, rc)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
