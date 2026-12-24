#!/usr/bin/env python3
"""Game-Dev-Verify for Godot: one entry point for every check. Python 3.8+, standard library only, so it
runs the same in PowerShell, cmd, bash and zsh. Each Godot run is headless and time-boxed.

Usage: gv [--project DIR] <command> [args...]
  import                 import assets (refreshes the class cache); run once after pulling
  load                   load every script, scene and resource          (+ load_all options)
  changed [REF]          only files changed since REF (default HEAD) and what uses them
  test                   run test_*.gd under res://tests                (+ --dir, --only)
  pieces CONFIG          kit piece check                                (+ --only, --out)
  level CONFIG           level audit                                    (+ --scene, --out)
  coop CONFIG            co-op smoke: real host + clients on this PC    (+ --clients, --out)
  perf CONFIG            frame cost, toggles, per-script cost, hitches (+ --scene, --out)
  scenarios              run scenario scenes with retry, record history (+ --dir, --repeat, --jobs)
  flaky                  flakiness report from the scenario history     (+ --history, --only)
  soak CONFIG            long run: leaks, orphans, late hitches         (+ --seconds, --out)
  anim CONFIG            animation check: held items, feet, loops, pops, tree, rig (+ --only)
                         (GV_WINDOWED=1 and --sheets: render sheets of each bad clip's worst frame)
  sheet CONFIG           render sheets: front/side/top with bounds and points (opens a window)
  map                    project map for agents -> PROJECT_MAP.md        (+ --root, --skip, --out)
  health [CONFIG]        broken connections and node paths, unused files (+ --changed REF --owner NAME)
  data CONFIG            data resources: ranges, required, unique, balance table
  assets CONFIG          models and textures: size, pivot, axis, budgets, collision, credits + AI use
  ui CONFIG              UI at several sizes: off-screen, cut text, overlap, font px, contrast, focus
  audio CONFIG           loudness, peaks, missing/unused sounds, buses, 3D range, sounds on cue
  rpc [CONFIG]           RPC trust audit: any_peer RPCs that never check the sender, object decoding
  level2d CONFIG         2D level: reach (navmesh or jumps), doors, stuck spawns, budget (+ --scene)
  tiles CONFIG           TileSets: collision vs what's drawn, invisible walls, bounds, grid
  anim2d CONFIG          2D animation: sprite frames (sizes, jitter), Skeleton2D clips
  fit CONFIG             where each held item should sit in the hand (anim config); --write, --sheets
  physics CONFIG         bodies falling out of the world, exploding, jittering; thin walls fast things pass
  save CONFIG            save, reload, compare: values and nodes the game's save loses
  input [CONFIG]         actions the code asks for but don't exist, unbound, shared keys, no gamepad, no rebinding
  export [CONFIG]        presets, templates, files the export drops; --build PRESET does a real export
  l10n [CONFIG]          translations: untranslated keys, unknown keys, placeholders, long text, hard-coded text
  a11y CONFIG            colours colour-blind players can't tell apart, subtitle timing, colour-blind views
  measure                find player bodies, rigs, levels, screens and settings, for setup
  shots CONFIG           screenshot regression against baselines (windowed; --accept NAME|all)
  replay CONFIG          replay recorded input; fail if the route changed (--record NAME, --update)
  handheld [CONFIG]      a 1280x800 handheld: UI scaling, black bars, every action on a gamepad, screens at that size
  build [CONFIG]         the exported game (builds/**/*.exe) run and measured: startup, frame time with
                         rendering, memory and its growth, crashes, error lines (+ --seconds, --scene)
  startup [CONFIG]       load time, memory and texture memory per scene, loaded cold; the biggest files
  monkey CONFIG          random presses of the game's own actions from a seed: errors, NaN, leaving the world
  determinism CONFIG     the same seed and input twice: where the runs split
  bot CONFIG             a bot plays with the real controls toward each goal: reached, stuck, timed out
  gameplay CONFIG        combat, damage, inventory, interaction and objectives: act, then measure what changed
  travel CONFIG          scene changes: the right scene and player, and progress that must survive
  ai CONFIG              an enemy's state, detection, path, chase and attacks, frame by frame
  multiplayer CONFIG     a host and clients: replication, RPCs, server authority, player sync, desync
  dedicated CONFIG       a dedicated server: what late joiners and returning players see
  brief FILE             grade a design brief's tagged lines: built / broken / missing / unchecked
  all [--skip a,b]       every check with a config in verify/ (verify/ui.json runs ui, ...): the GVTool checks
                         in one Godot launch, the rest one by one; a table at the end (+ --new, --only a,b)
  again [COMMAND]        run the last check (or COMMAND's last run) again, as it ran: fix, then again
  dashboard              build reports/gv/index.html from every check's last report and the run history
  demo                   (this repository) run every example check, one line each, then the dashboard
  check                  import + load + test: the full self-check
  init PRESET            write starting configs into verify/ from presets/PRESET.json (never overwrites)
  install-hook           add a git pre-commit hook that runs the changed-only check
  install PROJECT_DIR    copy the addon, this command (tools/gv.py, gv.sh, gv.cmd), core, presets and
                         skills (.claude/skills/gv-*) into a Godot project

Every check also takes --accept-known (today's findings are known) and --new (only new ones fail).

Environment:
  GODOT       Godot console executable (default: Godot on the PATH, else C:/Tools/Godot/...4.7.2 console)
  GV_TIMEOUT  seconds before a run is stopped (default 600; a soak gets its own length plus 2 minutes)
  GV_WINDOWED set to 1 to run with a window (needed for images: sheets, screenshots)
Exit codes: 0 passed, 1 failed, 2 not run (never a pass).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

ADDON = "res://addons/game_dev_verify"
HERE = os.path.dirname(os.path.abspath(__file__))
# This repository (bin/gv.py) or an installed project (tools/gv.py, with core/ and presets/ beside it).
REPO = os.path.dirname(HERE)
CORE = os.path.join(REPO, "core") if os.path.isdir(os.path.join(REPO, "core")) else os.path.join(HERE, "core")
PRESETS = os.path.join(REPO, "presets") if os.path.isdir(os.path.join(REPO, "presets")) else os.path.join(HERE, "presets")
sys.path.insert(0, CORE)

# command: (scene, config: "required" | "optional" | None, windowed)
TOOLS = {
    "load": ("load_check/load_all.tscn", None, False),
    "test": ("load_check/run_tests.tscn", None, False),
    "pieces": ("piece_check/piece_check.tscn", "required", False),
    "level": ("level_audit/level_audit.tscn", "required", False),
    "coop": ("coop_smoke/coop_smoke.tscn", "required", False),
    "perf": ("perf/perf_probe.tscn", "required", False),
    "scenarios": ("scenarios/scenarios.tscn", None, False),
    "flaky": ("scenarios/flaky.tscn", None, False),
    "soak": ("soak/soak_probe.tscn", "required", False),
    "anim": ("anim/anim_check.tscn", "required", False),
    "sheet": ("sheet/sheet.tscn", "required", True),
    "map": ("health/map.tscn", None, False),
    "health": ("health/health.tscn", "optional", False),
    "data": ("health/data_check.tscn", "required", False),
    "assets": ("assets/asset_audit.tscn", "required", False),
    "ui": ("ui/ui_check.tscn", "required", False),
    "audio": ("audio/audio_audit.tscn", "required", False),
    "rpc": ("net/rpc_audit.tscn", "optional", False),
    "level2d": ("level2d/level_audit_2d.tscn", "required", False),
    "tiles": ("tileset/tileset_check.tscn", "required", False),
    "anim2d": ("anim2d/anim_check_2d.tscn", "required", False),
    "fit": ("anim/grip_fit.tscn", "required", False),
    "physics": ("physics/physics_check.tscn", "required", False),
    "save": ("saveload/save_check.tscn", "required", False),
    "input": ("input/input_check.tscn", "optional", False),
    "export": ("export/export_check.tscn", "optional", False),
    "measure": ("measure/measure.tscn", None, False),
    "shots": ("shots/shots.tscn", "required", True),
    "replay": ("replay/replay.tscn", "required", False),
    "handheld": ("handheld/handheld_check.tscn", "optional", False),
    "startup": ("startup/startup_check.tscn", "optional", False),
    "monkey": ("play/monkey.tscn", "required", False),
    "determinism": ("play/determinism.tscn", "required", False),
    "bot": ("play/bot.tscn", "required", False),
}
# Checks the engine plays (play/observe.tscn) and core/play_rules.py judges.
PLAYED = {"gameplay", "travel", "ai"}
# Checks with every peer its own Godot (net/net_observe.tscn), run and judged by core/net_run.py.
NETWORKED = {"multiplayer", "dedicated"}
# Checks in the engine-neutral core (core/NAME.py), and whether they need a config.
CORE_TOOLS = {"a11y": "required", "l10n": "optional"}
# Play checks step physics as fast as the machine can: a minute of play in seconds.
FIXED_FPS = {"perf", "monkey", "determinism", "bot"}
# Checks built on GVTool: "gv all" runs them in one Godot process.
BATCHABLE = {"anim", "fit", "anim2d", "assets", "audio", "data", "health", "level2d", "rpc", "replay", "tiles", "ui",
             "physics", "save", "input", "export", "startup", "handheld"}
REPORT_NAMES = {"level": "level_audit", "pieces": "piece_check", "coop": "coop_smoke"}
# Commands that aren't checks: no known findings or trend line after them.
NOT_CHECKS = {"", "import", "load", "changed", "test", "check", "scenarios", "flaky", "dashboard", "again", "demo", "all",
              "help", "-h", "--help", "init", "install", "install-hook"}
DEMO = ["load --skip res://addons", "level res://examples/level/level.json", "anim res://examples/anim/anim.json",
        "fit res://examples/fit/fit.json", "ui res://examples/ui/ui.json", "assets res://examples/assets/assets.json",
        "audio res://examples/audio/audio.json", "level2d res://examples/level2d/platformer.json",
        "tiles res://examples/tileset/tiles.json", "physics res://examples/physics/physics.json",
        "save res://examples/save/save.json", "input res://examples/input/input.json",
        "export res://examples/export/export.json", "a11y res://examples/a11y/a11y.json",
        "l10n res://examples/l10n/l10n.json", "startup res://examples/startup/startup.json",
        "handheld res://examples/handheld/handheld.json", "ui res://examples/ui/touch.json",
        "replay res://examples/replay/replay.json", "monkey res://examples/play/monkey.json",
        "determinism res://examples/play/determinism.json", "bot res://examples/play/bot.json",
        "gameplay res://examples/gameplay/gameplay.json", "travel res://examples/travel/travel.json",
        "ai res://examples/ai/ai.json", "multiplayer res://examples/multiplayer/multiplayer.json",
        "dedicated res://examples/multiplayer/dedicated.json", "brief res://examples/brief/brief.md"]
# A tool scene whose own script can't load never quits: stop as soon as Godot says so.
ERROR_LINE = re.compile(r"SCRIPT ERROR: (Parse|Compile) Error|Failed to load script \"res://addons/game_dev_verify/")


def godot_exe():
    exe = os.environ.get("GODOT")
    if exe:
        return exe
    for name in ("godot", "godot4", "Godot"):
        found = shutil.which(name)
        if found:
            return found
    return "C:/Tools/Godot/Godot_v4.7.2-stable_win64_console.exe"


def pid_alive(pid):
    """True while process PID runs."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop_tree(proc):
    """Stops a run and everything it started (the Windows console build starts the real Godot as a child)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        proc.kill()
    except OSError:
        pass


class Runner:
    def __init__(self, project):
        self.project = project
        self.exe = godot_exe()
        self.timeout = float(os.environ.get("GV_TIMEOUT", "600"))

    def check_exe(self):
        if not (os.path.isfile(self.exe) or shutil.which(self.exe)):
            print("Godot not found: %s (set GODOT to the console executable)" % self.exe, file=sys.stderr)
            sys.exit(2)

    def godot(self, args, windowed=False, quiet=False):
        """Runs Godot with a timeout, streaming its output (without the banner). Returns the exit code;
        124 when stopped by the timeout, 2 when the tool's own script failed to load."""
        self.check_exe()
        mode = [] if windowed or os.environ.get("GV_WINDOWED") else ["--headless"]
        cmd = [self.exe] + mode + ["--path", self.project] + args
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=(os.name != "nt"))
        state = {"broken": None, "lines": []}

        def pump():
            # Keep draining whatever happens: a full pipe would block Godot forever.
            recent = []
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("Godot Engine v"):
                    continue
                state["lines"].append(line)
                if not quiet:
                    try:
                        print(line, flush=True)
                    except (OSError, ValueError):
                        pass
                recent = (recent + [line])[-3:]
                # A parse error in the addon itself (the error line, then "at: ... res://addons/game_dev_verify/...").
                if state["broken"] is None and "res://addons/game_dev_verify/" in line and any(ERROR_LINE.search(r) or "Parse Error" in r for r in recent):
                    state["broken"] = time.time()

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        start = time.time()
        while proc.poll() is None:
            time.sleep(0.1)
            if state["broken"] is not None and time.time() - state["broken"] > 2.0:
                stop_tree(proc)
                reader.join(2)
                print("STOPPED: a Game-Dev-Verify script failed to load (see the error above); nothing was checked", file=sys.stderr)
                return 2
            if time.time() - start > self.timeout:
                stop_tree(proc)
                reader.join(2)
                print("STOPPED: no result after %.0fs (GV_TIMEOUT)" % self.timeout, file=sys.stderr)
                return 124
        reader.join(5)
        self.last_output = state["lines"]
        return proc.returncode

    def do_import(self):
        print("== Import ==", flush=True)
        self.check_exe()
        try:
            res = subprocess.run([self.exe, "--headless", "--path", self.project, "--import"], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            print("STOPPED: import ran past %.0fs (GV_TIMEOUT)" % self.timeout, file=sys.stderr)
            return 1
        log = res.stdout.decode("utf-8", "replace")
        if res.returncode != 0 or re.search(r"(^|[^_])ERROR:|SCRIPT ERROR|Parse Error", log):
            print(log)
            print("IMPORT FAILED (exit %d)" % res.returncode, file=sys.stderr)
            return 1
        print("ok")
        return 0


def find_project(argv):
    if argv[:1] == ["--project"]:
        return os.path.abspath(argv[1]), argv[2:]
    if os.path.isfile(os.path.join(os.getcwd(), "project.godot")):
        return os.getcwd(), argv
    up = os.path.dirname(HERE)
    return up, argv


def python_cmd():
    return [sys.executable, "-I"]


def last_run(project, want=""):
    """The last run in reports/gv/history.jsonl (of WANT, when given), or None: what `again` repeats."""
    found = None
    try:
        with open(os.path.join(project, "reports", "gv", "history.jsonl"), encoding="utf-8") as fh:
            for line in fh:
                try:
                    run = json.loads(line)
                except ValueError:
                    continue
                if not want or run.get("command") == want:
                    found = run
    except OSError:
        pass
    return found


def again_args(project, args, tool):
    """The command line `again` runs ([command, args...]), or None after saying why."""
    want = args[0] if args else ""
    found = last_run(project, want)
    if not found:
        print("nothing to run again%s (no run in reports/gv/history.jsonl)" % (" for " + want if want else ""), file=sys.stderr)
        return None
    again = [found["command"]] + found.get("args", "").split() + list(args[1:])
    print("again: %s %s" % (tool, " ".join(again)), flush=True)
    return again


def changed_files(project, ref):
    """Project-relative paths, including new files, before applying engine-specific filters."""
    files = []
    for cmd in (["diff", "--name-only", "--relative", "-z", ref, "--"], ["ls-files", "--others", "--exclude-standard", "-z"]):
        try:
            r = subprocess.run(["git", "-C", project] + cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            return None, "git failed: %s" % e
        if r.returncode != 0:
            return None, "git %s failed: %s" % (" ".join(cmd), r.stderr.strip())
        files.extend(f for f in r.stdout.split("\0") if f)
    return files, ""


def changed_list(project, ref, engine, files=None):
    """Write the loadable assets to reports/gv/changed.txt. Returns (path, count), or (None, why)."""
    if files is None:
        files, why = changed_files(project, ref)
        if files is None:
            return None, why
    names = set()
    for f in files:
        if engine == "unity" and f.startswith("Assets/"):
            names.add(f[:-5] if f.endswith(".meta") else f)
        elif engine == "unreal" and f.startswith("Content/") and f.endswith((".uasset", ".umap")):
            names.add("/Game/" + f[len("Content/"):].rsplit(".", 1)[0])
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "changed.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(sorted(names)) + "\n")
    return path, len(names)


def run_all(project, known, args, run_one, first=("load",)):
    """`all` for an engine: FIRST, then every check with a config in verify/ (verify/ui.json runs ui ...), each
    through RUN_ONE([command, args...]) -> exit code; a table at the end. --skip a,b / --only a,b."""
    skip = set(args[args.index("--skip") + 1].split(",")) if "--skip" in args else set()
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else set()
    extra = [a for a in ("--new", "--accept-known") if a in args]
    verify = os.path.join(project, "verify")
    configs = sorted(f[:-5] for f in os.listdir(verify) if f.endswith(".json")) if os.path.isdir(verify) else []
    specs = [[c] for c in first if c not in configs]
    specs += [[c, "verify/%s.json" % c] for c in configs if c in known]
    specs = [s for s in specs if s[0] not in skip and (not only or s[0] in only)]
    if not specs:
        print("no configs in verify/ for any check (init PRESET writes them)", file=sys.stderr)
        return 2
    rows = []
    for spec in specs:
        print("== %s ==" % " ".join(spec), flush=True)
        rows.append((spec[0], run_one(spec + extra)))
    print("")
    for name, rc in rows:
        print("%-12s %s" % (name, {0: "passed", 1: "FAILED"}.get(rc, "NOT RUN")))
    codes = [rc for _, rc in rows]
    return 1 if 1 in codes else (2 if any(c not in (0, 1) for c in codes) else 0)


_clock = [time.monotonic()]  # when the run being timed began: the process start, then each logged run's end


def record_history(project, command, args, rc, seconds=None):
    """One line per run in reports/gv/history.jsonl, with how long it took (wall clock, editor start included):
    the dashboard and Game-Dev-Forge's progress page show what got slower. The time is also printed."""
    now = time.monotonic()
    if seconds is None:
        seconds = now - _clock[0]
    _clock[0] = now
    if command in ("", "dashboard", "import", "again", "demo", "help", "-h", "--help", "init", "install", "install-hook"):
        return
    print("%s took %.1f s" % (command, seconds), file=sys.stderr, flush=True)
    folder = os.path.join(project, "reports", "gv")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "history.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "command": command,
                                 "args": " ".join(args), "exit": rc, "seconds": round(seconds, 1)}) + "\n")
    except OSError:
        pass


def postrun(project, command, rc, args):
    marker = os.path.join(project, "reports", "gv", ".last")
    if command in NOT_CHECKS:
        if os.path.exists(marker):
            os.remove(marker)
        return rc
    if not os.path.exists(marker):
        return rc
    import postrun as post  # core/postrun.py
    return post.main([project, str(rc)] + list(args))


def usage():
    print(__doc__.split("\n", 2)[2].strip())
    return 2


PROBE_LINE = 'GVBuildProbe="*res://addons/game_dev_verify/build/gv_build_probe.gd"'


def add_build_probe(settings):
    """The build probe's autoload in project.godot, so exported builds carry it. Returns True when added."""
    text = open(settings, encoding="utf-8").read()
    if "GVBuildProbe=" in text:
        return False
    if re.search(r"^\[autoload\]\s*$", text, re.M):
        text = re.sub(r"^\[autoload\]\s*\n", lambda m: m.group(0) + "\n" + PROBE_LINE + "\n", text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n\n[autoload]\n\n" + PROBE_LINE + "\n"
    open(settings, "w", encoding="utf-8", newline="\n").write(text)
    return True


def cmd_build(project, args):
    """gv build [CONFIG] [--seconds N] [--scene res://...]: the exported game run and measured (core/build_run.py)."""
    import build_run
    config = {}
    if args and not args[0].startswith("-"):
        path = args[0][len("res://"):] if args[0].startswith("res://") else args[0]
        config = read_object(project, path)
        if config is None:
            return 2
    config.update(build_run.config_args(args))
    exe = build_run.find_exe(project, config)
    if not exe:
        print("BUILD NOT RUN: no build found (set \"exe\" in the config, or export one into builds/: Project > Export)")
        return 2
    if "GVBuildProbe=" not in open(os.path.join(project, "project.godot"), encoding="utf-8").read():
        print("BUILD NOT RUN: the build probe isn't in project.godot: run gv install on the project, then export again")
        return 2
    c = dict(build_run.DEFAULTS, **config)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "build_probe.json")
    cmd = [exe, "--", "--gv-probe", out, "--gv-seconds", str(c["seconds"]), "--gv-warmup", str(c["warmup"]),
           "--gv-seed", str(c["seed"])] + (["--gv-inputs"] if c["inputs"] else []) + (["--gv-scene", c["scene"]] if c.get("scene") else [])
    limit = float(c["warmup"]) + float(c["seconds"]) + float(c["startup_s"]) + 60
    print("running %s for %.0f s (+%.0f s warmup)..." % (os.path.relpath(exe, project), float(c["seconds"]), float(c["warmup"])), flush=True)
    short = cmd[:cmd.index("--gv-seconds")] + ["--gv-seconds", "0", "--gv-warmup", "0"]
    note = build_run.prime(project, exe, short, out, limit, cwd=os.path.dirname(exe))
    ran = build_run.run(cmd, out, limit, cwd=os.path.dirname(exe))
    probe = {}
    if os.path.exists(out):
        try:
            data = json.load(open(out, encoding="utf-8"))
            probe = {"frames_ms": data.get("frames_ms", []), "error": data.get("error", ""), "presses": data.get("presses")}
        except ValueError:
            probe = {"error": "the probe's file is unreadable"}
    elif "GVBuildProbe" not in ran["text"] and not ran["hung"]:
        probe = {"error": "no probe output: was the build exported after gv install added GVBuildProbe?"}
    res = build_run.analyze(config, ran, probe, r"^\s*(SCRIPT ERROR|ERROR|USER ERROR):", os.path.relpath(exe, project).replace(os.sep, "/"), note)
    return build_run.finish(project, config, res)


def cmd_install(target):
    if not target or not os.path.isfile(os.path.join(target, "project.godot")):
        print("usage: gv install PROJECT_DIR   (a folder with a project.godot)", file=sys.stderr)
        return 2
    target = os.path.abspath(target)
    addon = os.path.join(target, "addons", "game_dev_verify")
    old = os.path.join(target, "addons", "godot_verify")
    if os.path.isdir(old):  # the addon's folder before 0.7: Game-Dev-Verify was godot-verify
        print("removing addons/godot_verify (renamed addons/game_dev_verify)")
        shutil.rmtree(old)
        settings = os.path.join(target, "project.godot")
        text = open(settings, encoding="utf-8").read()
        if "res://addons/godot_verify/" in text:
            open(settings, "w", encoding="utf-8", newline="\n").write(text.replace("res://addons/godot_verify/", "res://addons/game_dev_verify/"))
            print("project.godot: the plugin now points at addons/game_dev_verify")
    if os.path.isdir(addon):
        print("replacing addons/game_dev_verify (was there)")
        shutil.rmtree(addon)
    os.makedirs(os.path.join(target, "tools"), exist_ok=True)
    shutil.copytree(os.path.join(REPO, "addons", "game_dev_verify"), addon)
    print("copied addons/game_dev_verify")
    if add_build_probe(os.path.join(target, "project.godot")):
        print("project.godot: autoload GVBuildProbe (does nothing unless gv build starts the exported game)")
    for name in ("gv.py", "gv.sh", "gv.cmd"):
        src, dst = os.path.join(HERE, name), os.path.join(target, "tools", name)
        if not os.path.exists(src):
            continue
        if os.path.exists(dst) and open(src, "rb").read() != open(dst, "rb").read() and name != "gv.py":
            shutil.copy(src, dst + ".new")
            print("tools/%s exists and differs: wrote tools/%s.new instead (compare and replace by hand)" % (name, name))
        else:
            shutil.copy(src, dst)
            print("copied tools/%s" % name)
    for name, what in (("core", "dashboard, known findings, accessibility"), ("presets", "for gv init")):
        dst = os.path.join(target, "tools", name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(os.path.join(REPO, name), dst, ignore=shutil.ignore_patterns("__pycache__"))
        print("copied tools/%s (%s)" % (name, what))
    skills = os.path.join(REPO, "skills")
    for skill in sorted(os.listdir(skills)):
        if skill.startswith("gv-"):
            dst = os.path.join(target, ".claude", "skills", skill)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(skills, skill), dst)
            print("copied .claude/skills/%s" % skill)
    print("next: tools/gv.sh import (PowerShell: tools\\gv.cmd import), then the same with load --skip res://addons (see the gv-setup skill)")
    return 0


def cmd_init(project, preset):
    path = os.path.join(PRESETS, "%s.json" % preset)
    if not preset or not os.path.isfile(path):
        names = " ".join(sorted(f[:-5] for f in os.listdir(PRESETS) if f.endswith(".json"))) if os.path.isdir(PRESETS) else ""
        print("usage: gv init PRESET   (presets: %s)" % names, file=sys.stderr)
        return 2
    out_dir = os.path.join(project, "verify")
    os.makedirs(out_dir, exist_ok=True)
    for name, config in json.load(open(path, encoding="utf-8"))["configs"].items():
        out = os.path.join(out_dir, name + ".json")
        if os.path.exists(out):
            print("kept verify/%s.json (exists)" % name)
            continue
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(config, fh, indent=2)
        print("wrote verify/%s.json" % name)
    print("next: fill in each file's _todo (the gv-setup skill asks and measures), then run the checks")
    return 0


def cmd_install_hook(project):
    try:
        root = subprocess.run(["git", "-C", project, "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True).stdout.decode().strip()
    except (subprocess.CalledProcessError, OSError):
        print("not a git repository: %s" % project, file=sys.stderr)
        return 2
    hook = os.path.join(root, ".git", "hooks", "pre-commit")
    src = os.path.join(REPO, "hooks", "pre-commit")
    if os.path.exists(hook) and open(hook, "rb").read() != open(src, "rb").read():
        shutil.copy(src, hook + ".game-dev-verify")
        print("a pre-commit hook exists: wrote %s.game-dev-verify instead (merge by hand)" % hook)
    else:
        shutil.copy(src, hook)
        os.chmod(hook, 0o755)
        print("installed %s (GV_SKIP=1 git commit ... skips it once)" % hook)
    return 0


def cmd_again(project, args):
    again = again_args(project, args, "gv")
    return main(["--project", project] + again) if again else 2


def cmd_demo(project, args=()):
    """Every check on examples/ (bugs planted on purpose), one line each, then the planted-bug suite: each run
    must find exactly what tests/planted/godot.json lists (--record writes that file instead)."""
    import planted
    if not os.path.isdir(os.path.join(project, "examples")):
        print("demo runs in the game-dev-verify repository (it uses examples/)", file=sys.stderr)
        return 2
    rows = []
    for spec in DEMO:
        parts = spec.split()
        planted.clear_last(project)
        res = subprocess.run(python_cmd() + [os.path.abspath(__file__), "--project", project] + parts,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = res.stdout.decode("utf-8", "replace")
        first = next((re.sub(r"^ +", "", l)[:110] for l in out.splitlines() if re.match(r"^ *(\[fail\]|fail |BROKEN)", l)), "")
        verdict = {0: "pass", 1: "FAIL"}.get(res.returncode, "not run")
        print("%-11s %-8s %s" % (parts[0], verdict, first), flush=True)
        rows.append(planted.result(spec, res.returncode, planted.last_report(project)))
    cmd_dashboard(project)
    return planted.check("godot", rows, record="--record" in args)


def first_finding(report):
    try:
        data = json.load(open(report, encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    found = []
    def walk(v):
        if isinstance(v, dict):
            if v.get("level") in ("fail", "warn") and "check" in v and "text" in v:
                found.append(v)
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    found.sort(key=lambda f: f["level"] != "fail")
    return ("%s %s: %s" % (found[0]["level"], found[0]["check"], found[0]["text"]))[:100] if found else ""


def cmd_all(runner, project, args):
    """Every check with a config in verify/: GVTool checks in one Godot launch, the rest one by one."""
    skip = set(args[args.index("--skip") + 1].split(",")) if "--skip" in args else set()
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else set()
    extra = [a for a in ("--new", "--accept-known") if a in args]
    verify = os.path.join(project, "verify")
    configs = sorted(f[:-5] for f in os.listdir(verify) if f.endswith(".json")) if os.path.isdir(verify) else []
    wanted = [c for c in configs if (c in TOOLS or c in CORE_TOOLS or c in PLAYED or c in NETWORKED) and c not in skip and (not only or c in only)]
    if not wanted:
        print("no configs in verify/ for any check (gv init PRESET writes them)", file=sys.stderr)
        return 2
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    batch = [c for c in wanted if c in BATCHABLE]
    rows = []
    if batch:
        plan = [{"command": c, "scene": ADDON + "/" + TOOLS[c][0], "args": ["--config", "res://verify/%s.json" % c]} for c in batch]
        plan_path = os.path.join(folder, "batch_plan.json")
        with open(plan_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(plan, fh, indent=1)
        print("== %d check(s) in one Godot launch: %s ==" % (len(batch), ", ".join(batch)), flush=True)
        runner.godot([ADDON + "/core/batch.tscn", "--", "--plan", plan_path, "--seconds", str(int(runner.timeout))])
        try:
            results = json.load(open(os.path.join(folder, "batch.json"), encoding="utf-8"))["results"]
        except (OSError, ValueError, KeyError):
            results = [{"command": c, "code": 2, "report": ""} for c in batch]
        for r in results:
            rc = r["code"]
            if r["report"]:
                with open(os.path.join(folder, ".last"), "w", encoding="utf-8") as fh:
                    fh.write(r["report"])
                import postrun as post
                rc = post.main([project, str(rc)] + extra)
            record_history(project, r["command"], ["res://verify/%s.json" % r["command"]] + extra, rc, r.get("seconds"))
            rows.append((r["command"], rc, first_finding(r["report"]) if r["report"] else ""))
    for c in wanted:
        if c in BATCHABLE:
            continue
        print("== %s ==" % c, flush=True)
        rc = main(["--project", project, c, "res://verify/%s.json" % c] + extra)
        rows.append((c, rc, first_finding(os.path.join(folder, REPORT_NAMES.get(c, c) + ".json"))))
    print("")
    for c, rc, first in rows:
        print("%-11s %-8s %s" % (c, {0: "pass", 1: "FAIL"}.get(rc, "not run"), first))
    failed = [c for c, rc, _ in rows if rc == 1]
    not_run = [c for c, rc, _ in rows if rc not in (0, 1)]
    print("%d check(s): %d failed, %d not run" % (len(rows), len(failed), len(not_run)))
    return 1 if failed else (2 if not_run and len(not_run) == len(rows) else 0)


def cmd_dashboard(project):
    import dashboard  # core/dashboard.py
    folder = os.path.join(project, "reports", "gv")
    if not os.path.isdir(folder):
        print("no reports at %s: run a check first" % folder, file=sys.stderr)
        return 2
    out, reports = dashboard.build(folder)
    print("dashboard: %d report(s) -> %s" % (len(reports), os.path.abspath(out)))
    return 0


def annotate(title, text):
    """On GitHub Actions, puts a failure on the run's own page: its log can only be read signed in."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        plain = text[-3000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print("::error title=%s::%s" % (title, plain), flush=True)


def cmd_check(runner, project, args):
    if runner.do_import():
        annotate("Import", "Godot's import failed: see the log")
        return 1
    print("== Load everything ==", flush=True)
    if runner.godot([ADDON + "/load_check/load_all.tscn", "--"] + args):
        annotate("Load everything", "something doesn't load: see the log")
        return 1
    print("== Tests ==", flush=True)
    if runner.godot([ADDON + "/load_check/run_tests.tscn"]):
        annotate("Godot tests", "a GDScript test failed: see the log")
        return 1
    suites = []
    core_tests = os.path.join(project, "tests", "core")
    if os.path.isdir(core_tests):
        suites += [("Core: " + f[:-3], os.path.join(core_tests, f)) for f in sorted(os.listdir(core_tests)) if f.startswith("test_") and f.endswith(".py")]
    for name, rel in (("Skills", ("tests", "skills", "test_skills.py")), ("MCP server", ("tests", "mcp", "test_mcp.py")),
                      ("Unity example (skipped without Unity)", ("tests", "unity", "test_example.py")),
                      ("Unreal example (skipped without Unreal)", ("tests", "unreal", "test_example.py"))):
        if os.path.isfile(os.path.join(project, *rel)):
            suites.append((name, os.path.join(project, *rel)))
    for name, path in suites:
        print("== %s ==" % name, flush=True)
        env = dict(os.environ, GV_PROJECT=project, GODOT=runner.exe)
        res = subprocess.run(python_cmd() + [path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        lines = res.stdout.decode("utf-8", "replace").rstrip().splitlines()
        print("\n".join(lines[-3:]), flush=True)
        if res.returncode:
            # unittest's failures, which the checks' own output can bury above the last lines
            start = next((i for i, l in enumerate(lines) if re.match(r"(FAIL|ERROR): ", l)), None)
            if start is not None:
                print("\n".join(l for l in lines[start:] if l not in lines[-3:])[:6000], flush=True)
            annotate(name, "\n".join(lines[start or 0:]))
            return 1
    return 0


def dispatch(project, command, args):
    runner = Runner(project)
    if command in ("", "help", "-h", "--help"):
        return usage()
    if command == "install":
        return cmd_install(args[0] if args else "")
    if command == "init":
        return cmd_init(project, args[0] if args else "")
    if command == "install-hook":
        return cmd_install_hook(project)
    if command == "import":
        return runner.do_import()
    if command == "again":
        return cmd_again(project, args)
    if command == "demo":
        return cmd_demo(project, args)
    if command == "dashboard":
        return cmd_dashboard(project)
    if command == "check":
        return cmd_check(runner, project, args)
    if command == "all":
        return cmd_all(runner, project, args)
    if command == "build":
        return cmd_build(project, args)
    if command in CORE_TOOLS:
        if CORE_TOOLS[command] == "required" and not args:
            print("usage: gv %s CONFIG" % command, file=sys.stderr)
            return 2
        module = __import__(command)  # core/a11y.py, core/l10n.py
        return module.main([project] + args)
    if command in NETWORKED:
        return cmd_networked(runner, project, command, args)
    if command in PLAYED:
        return cmd_played(runner, project, command, args)
    if command == "changed":
        ref = args[0] if args else "HEAD"
        return runner.godot([ADDON + "/load_check/load_all.tscn", "--", "--changed", ref] + args[1:])
    if command == "brief":
        if not args:
            print("usage: gv brief res://docs/brief.md", file=sys.stderr)
            return 2
        return runner.godot([ADDON + "/brief/brief.tscn", "--", "--brief", args[0]] + args[1:])
    if command not in TOOLS:
        usage()
        return 2
    scene, config, windowed = TOOLS[command]
    rest = list(args)
    if config == "required":
        if not rest or rest[0].startswith("-"):
            print("usage: gv %s CONFIG [options]" % command, file=sys.stderr)
            return 2
        rest = ["--config", rest[0]] + rest[1:]
    elif config == "optional" and rest and not rest[0].startswith("-"):
        rest = ["--config", rest[0]] + rest[1:]
    if command == "soak":
        runner.timeout = max(runner.timeout, soak_seconds(project, rest) + 120)
    # Every frame steps physics once (a recording is played by a person: real time).
    pre = ["--fixed-fps", "60"] if command in FIXED_FPS or (command == "replay" and "--record" not in rest) else []
    windowed = windowed or (command == "replay" and "--record" in rest)  # recording needs a person
    return runner.godot(pre + [ADDON + "/" + scene, "--"] + rest, windowed=windowed)


def read_config(project, path):
    """(a check's JSON config, ""), or (None, why it can't be read). PATH: res:// or a path in the project."""
    full = os.path.join(project, path[len("res://"):] if path.startswith("res://") else path)
    try:
        with open(full, encoding="utf-8") as fh:
            return json.load(fh), ""
    except (OSError, ValueError) as e:
        return None, "%s can't be read: %s" % (path, e)


def read_object(project, path):
    """A check's settings, or None after saying why not: they must be a JSON object."""
    cfg, why = read_config(project, path)
    if not why and not isinstance(cfg, dict):
        why = "%s: the config must be a JSON object ({...}), not %s" % (path, type(cfg).__name__)
    if why:
        print(why, file=sys.stderr)
    return None if why else cfg


def refuse(project, command, args, why):
    """The report of a check that can't play its config. Exit code 2: not run."""
    import play_rules
    import report as core_report
    return core_report.finish(command, play_rules.config_error(command, why), {}, report_out(project, command, args))


def missing_file(project):
    """For the checks that play the game: which scene or adapter script of a config isn't in the project, or ""."""
    def look(cfg, scenes):
        adapters = [r["adapter"] for r in [cfg] + cfg.get("runs", []) if r.get("adapter")]
        for what, path in [("scene", s) for s in scenes] + [("adapter", a) for a in adapters]:
            inside = path[len("res://"):] if path.startswith("res://") else path
            if "://" not in inside and not os.path.isfile(os.path.join(project, inside)):
                return "%s: there is no %s in the project" % (what, path)
        return ""
    return look


def report_out(project, command, args):
    if "--out" in args[:-1]:
        return os.path.abspath(args[args.index("--out") + 1])
    return os.path.join(project, "reports", "gv", command + ".md")


def cmd_played(runner, project, command, args):
    """gameplay, travel, ai: Godot plays the config and writes down what it saw; core/play_rules.py judges it."""
    import play_rules
    if not args or args[0].startswith("-"):
        print("usage: gv %s CONFIG" % command, file=sys.stderr)
        return 2
    cfg, why = read_config(project, args[0])
    if why:
        return refuse(project, command, args, why)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)

    def play(todo):
        paths = [os.path.join(folder, "%s_%s.json" % (command, part)) for part in ("plan", "seen")]
        if os.path.exists(paths[1]):
            os.remove(paths[1])
        with open(paths[0], "w", encoding="utf-8", newline="\n") as fh:
            json.dump(todo, fh)
        rc = runner.godot(["--fixed-fps", "60", ADDON + "/play/observe.tscn", "--", "--check", command, "--plan", paths[0], "--obs", paths[1]])
        try:
            with open(paths[1], encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            print("Godot stopped before writing what it saw (exit %s)" % rc, file=sys.stderr)
            return None

    return play_rules.run(command, project, cfg, play, report_out(project, command, args), missing_file(project))


def cmd_networked(runner, project, command, args):
    """multiplayer, dedicated: a server and clients on this PC, each its own headless Godot."""
    import net_run
    if not args or args[0].startswith("-"):
        print("usage: gv %s CONFIG" % command, file=sys.stderr)
        return 2
    cfg, why = read_config(project, args[0])
    if why:
        return refuse(project, command, args, why)
    config = args[0] if args[0].startswith("res://") else "res://" + args[0].replace("\\", "/")

    def launch(peer):
        exe = runner.exe if os.path.isfile(runner.exe) else shutil.which(runner.exe)
        return [exe, "--headless", "--path", project, "--log-file", peer["log"], ADDON + "/net/net_observe.tscn", "--", "--config", config,
                "--label", peer["label"], "--role", peer["role"], "--index", str(peer["index"]), "--first", str(peer["first"]),
                "--port", str(peer["connect_port"]), "--dir", peer["dir"], "--room", str(peer["room"])]

    def ready():
        runner.check_exe()
        return True

    return net_run.run(command, project, cfg, launch, report_out(project, command, args), missing_file(project), ready)


def soak_seconds(project, rest):
    """How long a soak runs, in real time: its --seconds or config's "seconds" (600) plus its warmup (30).
    A soak is meant to run long, so GV_TIMEOUT never stops it before it can finish."""
    config = {}
    if "--config" in rest:
        path = rest[rest.index("--config") + 1]
        path = os.path.join(project, path[len("res://"):]) if path.startswith("res://") else path
        try:
            with open(path, encoding="utf-8") as fh:
                config = json.load(fh)
        except (OSError, ValueError):
            config = {}
    seconds = float(config.get("seconds", 600)) if isinstance(config, dict) else 600.0
    if "--seconds" in rest:
        try:
            seconds = float(rest[rest.index("--seconds") + 1])
        except (IndexError, ValueError):
            pass
    warmup = float(config.get("warmup", 30)) if isinstance(config, dict) else 30.0
    return seconds + warmup


def main(argv):
    # Godot prints any Unicode (pseudo-localised UI text); a cp1252 console must not stop on it.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    project, argv = find_project(argv)
    command = argv[0] if argv else ""
    args = argv[1:]
    marker = os.path.join(project, "reports", "gv", ".last")
    if command not in NOT_CHECKS and os.path.exists(marker):
        os.remove(marker)
    try:
        rc = dispatch(project, command, args)
    except KeyboardInterrupt:
        rc = 130
    rc = postrun(project, command, rc, args)
    record_history(project, command, args, rc)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
