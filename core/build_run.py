"""The build check, shared by every engine: starts a built game (the exported .exe, not the editor), lets the
engine's probe inside it record frame times, and measures from outside what only the real build shows:
- startup: from starting the process to the game's first frames (the probe touches OUT.first then)
- frames: time per frame with rendering, as players get it (p50, p95, p99, worst, hitches)
- memory: the process's private memory, sampled twice a second: the peak, and growth late in the run (a soak
  is this check with --seconds 600)
- crashes, hangs, and error lines the build prints
Each engine's adapter (gv.py, gv-unity.py, gv-unreal.py) gives the command line and turns its probe's output
into {"first_frame": seconds or None, "frames_ms": [...], "error": "..."}.

Config (verify/build.json): exe (default: the newest .exe under builds/), scene, seconds (20), warmup (3),
inputs (true: random presses of the game's controls), seed, startup_s (10), frame_budget_ms (16.7),
hitch_ms (50), max_hitches (3), memory_mb (2048), growth_mb (50), ignore_errors (substrings), fail_on.
"""
import glob
import os
import re
import subprocess
import sys
import time

import report as core_report

DEFAULTS = {"seconds": 20, "warmup": 3, "inputs": True, "seed": 1, "startup_s": 10.0, "frame_budget_ms": 16.7,
            "hitch_ms": 50.0, "max_hitches": 3, "memory_mb": 2048, "growth_mb": 50}

# Lines about this machine, not the game: no sound device, a driver's notice, the console's own warnings.
MACHINE_LINES = ["WASAPI", "audio driver", "dummy driver", "XAudio", "No audio device", "Vulkan validation",
                 "init_output_device"]


def find_exe(project, config):
    if config.get("exe"):
        path = config["exe"] if os.path.isabs(config["exe"]) else os.path.join(project, config["exe"])
        return path if os.path.isfile(path) else None
    found = [f for f in glob.glob(os.path.join(project, "builds", "**", "*.exe"), recursive=True)
             if "crashreport" not in os.path.basename(f).lower() and "unitycrashhandler" not in os.path.basename(f).lower()]
    return max(found, key=os.path.getmtime) if found else None


def private_mb(pid):
    """The process's private memory in MB (what it allocated for itself), or None."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
        if not h:
            return None
        c = Counters()
        c.cb = ctypes.sizeof(c)
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb)
        k.CloseHandle(h)
        return c.PrivateUsage / 1048576.0 if ok else None
    try:
        with open("/proc/%d/status" % pid) as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        return None
    return None


def children(pid):
    """The processes PID started, and theirs (a launcher's real game), without crash handlers. Windows only."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]
    k = ctypes.windll.kernel32
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    parents = {}
    e = Entry()
    e.dwSize = ctypes.sizeof(e)
    ok = k.Process32First(snap, ctypes.byref(e))
    while ok:
        parents[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile.decode("mbcs", "replace").lower())
        ok = k.Process32Next(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    found, todo = [], [pid]
    while todo:
        p = todo.pop()
        for child, (parent, name) in parents.items():
            if parent == p and child not in found and "crash" not in name:
                found.append(child)
                todo.append(child)
    return found


def run(cmd, out, limit, cwd=None, env=None, extra_pids=None, first_seen=None):
    """Starts CMD and watches it until it quits or LIMIT seconds pass. Returns {"exit", "seconds", "first_frame"
    (seconds after start when OUT.first appeared, or FIRST_SEEN() first said so; None if never), "memory":
    [(seconds, MB)], "text", "hung"}."""
    for p in (out, out + ".first"):
        if os.path.exists(p):
            os.remove(p)
    log = out + ".log"
    kw = {"creationflags": 0x00000200} if os.name == "nt" else {"start_new_session": True}
    started = time.time()
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, cwd=cwd, env=env, **kw)
        first, memory, hung = None, [], False
        while proc.poll() is None:
            t = time.time() - started
            if first is None and (os.path.exists(out + ".first") or (first_seen is not None and first_seen())):
                first = t
            mb = private_mb(proc.pid)
            for pid in children(proc.pid):  # a launcher's real game process
                more = private_mb(pid)
                mb = (mb or 0) + (more or 0)
            if mb:
                memory.append((round(t, 2), round(mb, 1)))
            if t > limit:
                hung = True
                stop(proc)
                break
            time.sleep(0.5 if first is not None else 0.05)
        proc.wait()
    if first is None and os.path.exists(out + ".first"):
        first = os.path.getmtime(out + ".first") - started
    with open(log, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return {"exit": proc.returncode, "seconds": round(time.time() - started, 1), "first_frame": first, "memory": memory,
            "text": text, "hung": hung, "log": log}


def prime(project, exe, cmd, out, limit, cwd=None, env=None):
    """A build's first launch after it was made is slow for reasons that aren't the game's: Windows scans a new
    program, caches are cold (26 s against 4 on a small Godot game here). When EXE is new to game-dev-verify, CMD
    (the probe with no measuring time) starts it once first. Returns a line for the report, or ""."""
    import json
    seen_path = os.path.join(project, "reports", "gv", "build_seen.json")
    try:
        seen = json.load(open(seen_path, encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    key, stamp = os.path.abspath(exe), os.path.getmtime(exe)
    if seen.get(key) == stamp:
        return ""
    ran = run(cmd, out, limit, cwd=cwd, env=env)
    seen[key] = stamp
    with open(seen_path, "w", encoding="utf-8") as fh:
        json.dump(seen, fh)
    if ran["first_frame"] is None:
        return ""
    return "first launch of this build: %.1f s to its first frames (not counted: Windows checks a new program once)" % ran["first_frame"]


def stop(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(proc.pid, 9)
    except OSError:
        pass


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100.0 * (len(s) - 1))))]


def analyze(config, ran, probe, error_pattern, exe_rel, note=""):
    """The findings and report for one run. PROBE: {"frames_ms", "error", "first_frame"} from the engine's
    adapter; ERROR_PATTERN: a regex for the error lines the engine prints."""
    c = dict(DEFAULTS, **config)
    findings, lines = [], ([note] if note else [])
    F = core_report.finding
    frames = probe.get("frames_ms") or []
    expected = float(c["warmup"]) + float(c["seconds"])
    if ran["hung"]:
        findings.append(F("build_hung", "fail", "code", "%s didn't finish its %.0f s run: it hung, or the probe never "
                          "started (stopped after %.0f s)" % (exe_rel, expected, ran["seconds"])))
    elif not frames:
        why = probe.get("error") or ("it quit with exit %s after %.1f s" % (ran["exit"], ran["seconds"]))
        findings.append(F("build_crash", "fail", "code", "%s didn't get through its run: %s (output: %s)" % (exe_rel, why, ran["log"])))
    first = ran.get("first_frame") if ran.get("first_frame") is not None else probe.get("first_frame")
    if first is not None:
        lines.append("startup: %.2f s from starting the process to the game's first frames" % first)
        if first > float(c["startup_s"]):
            findings.append(F("build_slow_start", "fail", "code", "%s takes %.1f s to show its first frames, budget %.1f s"
                              % (exe_rel, first, float(c["startup_s"]))))
    if frames:
        p50, p95, p99, worst = (percentile(frames, p) for p in (50, 95, 99, 100))
        hitches = [f for f in frames if f > float(c["hitch_ms"])]
        lines.append("frames (vsync and frame caps off, so this is what a frame costs): %d in %.0f s, %.1f ms median (%.0f a second), p95 %.1f, p99 %.1f, worst %.1f ms, %d over %.0f ms"
                     % (len(frames), sum(frames) / 1000.0, p50, 1000.0 / p50 if p50 else 0, p95, p99, worst, len(hitches), float(c["hitch_ms"])))
        if p95 > float(c["frame_budget_ms"]):
            findings.append(F("build_frame_time", "fail", "code", "%s: 95%% of frames take up to %.1f ms, budget %.1f ms "
                              "(median %.1f)" % (exe_rel, p95, float(c["frame_budget_ms"]), p50)))
        if len(hitches) > int(c["max_hitches"]):
            findings.append(F("build_hitch", "warn", "code", "%s: %d frame(s) over %.0f ms (worst %.0f ms); allowed %d"
                              % (exe_rel, len(hitches), float(c["hitch_ms"]), worst, int(c["max_hitches"]))))
    memory = ran["memory"]
    if memory:
        peak = max(m for _, m in memory)
        lines.append("memory: %.0f MB at most (private), %d sample(s)" % (peak, len(memory)))
        if peak > float(c["memory_mb"]):
            findings.append(F("build_memory", "fail", "code", "%s uses up to %.0f MB, budget %.0f MB" % (exe_rel, peak, float(c["memory_mb"]))))
        start = (first or 0) + float(c["warmup"])
        late = [m for t, m in memory if t >= start]
        if len(late) >= 6:
            third = max(2, len(late) // 3)
            early_mb, late_mb = sum(late[:third]) / third, sum(late[-third:]) / third
            lines.append("memory growth: %.0f MB early in the run, %.0f MB late" % (early_mb, late_mb))
            if late_mb - early_mb > float(c["growth_mb"]):
                findings.append(F("build_memory_growth", "warn", "code", "%s grows %.0f MB while it runs (%.0f to %.0f MB): "
                                  "something allocates and never frees" % (exe_rel, late_mb - early_mb, early_mb, late_mb)))
    if c["inputs"] and probe.get("presses") is not None:
        lines.append("%d random press(es) of the game's controls while measuring" % probe["presses"]
                     if probe["presses"] else "no random presses: the probe found no control bound to an action")
    ignore = MACHINE_LINES + list(c.get("ignore_errors", []))
    errors = [l.strip() for l in ran["text"].splitlines()
              if re.search(error_pattern, l) and not any(s.lower() in l.lower() for s in ignore)]
    for e in errors[:5]:
        findings.append(F("build_error", "fail", "code", "%s printed: %s" % (exe_rel, e[:300])))
    if len(errors) > 5:
        lines.append("... %d more error line(s) in %s" % (len(errors) - 5, ran["log"]))
    looked = "Looked at 1 build: %s, run %.0f s (%d frame(s) measured)." % (exe_rel, ran["seconds"], len(frames))
    data = {"exe": exe_rel, "startup_s": first, "frames": len(frames), "memory": memory[-400:],
            "frame_ms": {"p50": percentile(frames, 50), "p95": percentile(frames, 95), "p99": percentile(frames, 99),
                         "worst": percentile(frames, 100)} if frames else None}
    return {"count": 1, "findings": findings, "lines": lines, "looked_at": looked, "data": data}


def finish(project, config, res):
    return core_report.finish("build", res, config, os.path.join(project, "reports", "gv", "build.md"))


def config_args(argv):
    """--seconds N / --scene S on the command line, over the config's."""
    over = {}
    if "--seconds" in argv:
        over["seconds"] = float(argv[argv.index("--seconds") + 1])
    if "--scene" in argv:
        over["scene"] = argv[argv.index("--scene") + 1]
    return over


if __name__ == "__main__":
    print("build_run.py is used by gv build, gv-unity build and gv-unreal build", file=sys.stderr)
    sys.exit(2)
