"""perf and soak: play a map in the editor (PIE, rendering offscreen) with the monkey's random inputs and measure.

perf: time per frame outside gv's own work (the game's Blueprints and C++, physics, animation, and the
rendering, offscreen), the slowest 5% against budget_ms, hitches over hitch_ms.
Config: {"scene": "/Game/Maps/Main", "frames": 900, "warmup": 60, "seed": 1, "inputs": "monkey" | "none",
"budget_ms": 16.7, "hitch_ms": 50, "max_hitches": 2}.

soak: a long play in game time (fixed 1/60 s frames, as fast as the machine goes), sampled every
sample_every seconds: actors climbing steadily fails (spawned, never destroyed); the process's memory or
frame time growing late warn; shorter than min_seconds is never a pass.
Config: {"scene": ..., "seconds": 600, "min_seconds": 600, "sample_every": 10, "warmup": 30,
"warn_share": 0.2, "min_ms_growth": 1.0, "min_mb_growth": 50, "hitch_ms": 50, "max_hitches": 0, "seed": 1, "inputs": "monkey"}.
"""
import ctypes
import os
import time

import unreal

from gv_unreal import common, play


def memory_mb():
    """This process's private memory (Windows), or 0 where it can't be read."""
    if os.name != "nt":
        return 0.0

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                           "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                           "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    try:
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb)
        return c.PrivateUsage / 1048576.0 if ok else 0.0
    except Exception:  # noqa: BLE001 - no memory figure is reported as none
        return 0.0


class Timed(play.Run):
    """A run that knows how long each frame took outside its own work (inputs, snapshots, the log)."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.ms = []
        self.last_end = None

    def step(self, w, sub):
        t0 = time.perf_counter()
        if self.last_end is not None:
            self.ms.append((t0 - self.last_end) * 1000.0)
        more = super().step(w, sub)
        self.last_end = time.perf_counter()
        return more


def plan(cfg, frames, on_frame=None):
    seed = cfg.get("seed", 1)
    events = [] if cfg.get("inputs", "monkey") == "none" else play.random_plan(seed, frames, play.actions(cfg.get("actions")), cfg.get("hold", [5, 40]))
    r = Timed(cfg.get("scene", ""), frames, events, track=[], every=10 ** 9, kill_y=None, on_frame=on_frame)
    r.seed = seed
    return r


def not_run(name, why, cfg, lines=()):
    """Nothing counted: the core reports NOT RUN, with why as the last line before it."""
    play.finish(name, 0, [], list(lines), "Not run: " + why, cfg)


def percentile(xs, q):
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * (len(s) - 1) + 0.5))] if s else 0.0


def perf(argv):
    cfg = common.config(argv)
    scene = play.scene_name(cfg.get("scene", ""))
    r = plan(cfg, cfg.get("frames", 900))

    def done(finished):
        run = finished[0]
        if getattr(run, "failed", None):
            return not_run("perf", "the run stopped: %s" % run.failed, cfg)
        warm = cfg.get("warmup", 60)
        ms = run.ms[warm:]
        if len(ms) < 30:
            return not_run("perf", "only %d frame(s) measured after the warmup: raise \"frames\"" % len(ms), cfg)
        budget, hitch = cfg.get("budget_ms", 16.7), cfg.get("hitch_ms", 50)
        avg, p95, worst = sum(ms) / len(ms), percentile(ms, 0.95), max(ms)
        hitches = [i for i, x in enumerate(ms) if x > hitch]
        found = []
        if p95 > budget:
            found.append(common.finding("perf_budget", "fail", "code", "%s: the slowest 5%% of frames take %.1f ms (budget %s ms), rendering offscreen included" % (scene, p95, budget), scene))
        if len(hitches) > cfg.get("max_hitches", 2):
            found.append(common.finding("perf_hitches", "fail", "code", "%s: %d frame(s) over %s ms (the first at frame %d; worst %.0f ms): a stutter the player sees" % (
                scene, len(hitches), hitch, hitches[0] + warm, worst), scene))
        found += play.errors_to_findings("perf_error", run, scene)
        lines = ["%s: %d frame(s) after %d of warmup" % (scene, len(ms), warm),
                 "  frame (game and offscreen rendering)  average %.2f ms, slowest 5%% %.2f ms, worst %.1f ms" % (avg, p95, worst)]
        play.finish("perf", len(ms), found, lines, "Looked at %d frame(s) of %s." % (len(ms), scene), cfg)

    play.Player([r], done).start()


def soak(argv):
    cfg = common.config(argv)
    seconds = cfg.get("seconds", 600)
    if "--seconds" in argv:
        seconds = float(argv[argv.index("--seconds") + 1])
    scene = play.scene_name(cfg.get("scene", ""))
    every = max(1, int(cfg.get("sample_every", 10) * play.FPS))
    samples = []

    def on_frame(run, w, sub):
        if run.frame > 0 and run.frame % every == 0:
            window = run.ms[-every:]
            samples.append({"t": run.frame / play.FPS, "memory_mb": memory_mb(),
                            "actors": float(len(unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor))),
                            "ms": sum(window) / len(window) if window else 0.0})
        return True

    r = plan(cfg, int(seconds * play.FPS), on_frame)

    def done(finished):
        run = finished[0]
        if getattr(run, "failed", None):
            return not_run("soak", "the run stopped: %s" % run.failed, cfg)
        ran, warm, low = (run.frame + 1) / play.FPS, cfg.get("warmup", 30), cfg.get("min_seconds", 600)
        after = [s for s in samples if s["t"] >= warm]
        lines = ["%s: %.0f s of game time, %d sample(s) after %.0f s of warmup" % (scene, ran, len(after), warm)]
        keys = ("actors", "memory_mb", "ms")
        if len(after) >= 2:
            lines += ["  %-10s %.2f -> %.2f" % (k, after[0][k], after[-1][k]) for k in keys]
        found = play.errors_to_findings("soak_error", run, scene)
        if ran < low or len(after) < 3:
            why = ("only %d sample(s) after the warmup: a longer run, or a shorter sample_every" % len(after) if len(after) < 3
                   else "ran %.0f s, shorter than min_seconds %.0f: a short soak is never a pass (NOT ASSESSED)" % (ran, low))
            return not_run("soak", why, cfg, lines + [f["text"] for f in found])
        for k in keys:
            xs = [s[k] for s in after]
            if k == "memory_mb" and not any(xs):
                continue
            rises = sum(1 for i in range(1, len(xs)) if xs[i] > xs[i - 1] * 1.001)
            steady = rises >= 0.8 * (len(xs) - 1)
            growth = (xs[-1] - xs[0]) / max(xs[0], 1e-6)
            floor = cfg.get("min_ms_growth", 1.0) if k == "ms" else cfg.get("min_mb_growth", 50)  # less is noise
            if k == "actors" and steady and xs[-1] > xs[0]:
                found.append(common.finding("soak_actors", "fail", "code", "%s: actors climb steadily, %.0f to %.0f over %.0f s: something is spawned and never destroyed" % (
                    scene, xs[0], xs[-1], ran), scene))
            elif k != "actors" and xs[-1] - xs[0] >= floor and (steady or growth > cfg.get("warn_share", 0.2)) and growth > 0.05:
                found.append(common.finding("soak_slowdown" if k == "ms" else "soak_memory", "warn", "code",
                                            "%s: %s grows %.0f%% after the warmup (%.2f to %.2f)%s: a leak or a slowdown that only shows late" % (
                                                scene, k, growth * 100, xs[0], xs[-1], ", steadily" if steady else ""), scene))
        hitch = cfg.get("hitch_ms", 50)
        late = [x for i, x in enumerate(run.ms) if i >= warm * play.FPS and x > hitch]
        if len(late) > cfg.get("max_hitches", 0):
            found.append(common.finding("soak_hitches", "fail", "code", "%s: %d frame(s) over %s ms after the warmup (worst %.0f ms)" % (scene, len(late), hitch, max(late)), scene))
        play.save_json(os.path.join(common.project(), "reports", "gv", "soak_samples.json"), samples)
        play.finish("soak", len(after), found, lines, "Looked at %d sample(s) over %.0f s of %s." % (len(after), ran, scene), cfg)

    play.Player([r], done).start()


def run(argv, check):
    {"perf": perf, "soak": soak}[check](argv)
