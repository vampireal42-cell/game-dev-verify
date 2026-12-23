"""gameplay CONFIG: ordered actions with measured outcomes in fresh Play In Editor sessions.
See docs/unreal.md and unreal/Example/verify/gameplay.json. Times are fixed 60 Hz game frames.
"""
import json

import unreal

from gv_unreal import common, play, save

# The rules are core/play_rules.py's, the same for Godot and Unity.
def number(value):
    return common.core("play_rules").number(value)


def matches(actual, want, before=None):
    return common.core("play_rules").matches(actual, want, before)


def validate(step, adapter):
    common.core("play_rules").validate_step(step, adapter)


def validate_expectations(step, adapter):
    common.core("play_rules").validate_expectations(step, adapter)


class Scenario:
    check = "gameplay"
    validate = staticmethod(validate)

    def category(self, step, key):
        return step["kind"]

    def __init__(self, cfg):
        if not isinstance(cfg.get("scene"), str) or not cfg["scene"]:
            raise ValueError("each run needs a scene")
        self.name = cfg.get("name") or play.scene_name(cfg["scene"])
        self.steps = common.core("play_rules").objects(cfg.get("steps"), "steps")
        self.path = cfg.get("adapter")
        self.adapter = None
        self.index, self.due = 0, None
        self.records, self.found = [], []
        self.before = {}
        seconds = cfg.get("timeout_seconds", 60)
        if not number(seconds) or seconds <= 0:
            raise ValueError("timeout_seconds must be a positive number")
        for step in self.steps:
            try:
                self.validate(step, self.path)
            except ValueError as exc:
                raise ValueError("%s / %s: %s" % (self.name, step.get("name", "?"), exc)) from exc
        self.play = play.Run(cfg["scene"], int(seconds * play.FPS) + 1, [], track=[], on_frame=self.frame)

    def sample(self, world, keys):
        values = {}
        state = None
        for key in keys:
            if ":" in key:
                actor, prop = key.split(":", 1)
                values[key] = play.watch(world, {"actor": actor, "property": prop})
            else:
                if state is None:
                    # Freeze mutable inventory lists before the next action can modify them.
                    state = json.loads(json.dumps(self.adapter.state(world), allow_nan=False))
                values[key] = common.core("coop_steps").dig(state, key)
        return values

    def begin(self, run, world, sub, step):
        if self.path and self.adapter is None:
            self.adapter = common.load_adapter(self.path, "gv_gameplay_adapter")
        self.before = self.sample(world, [e["key"] for e in step["expect"] if e.get("op") == "delta"])
        self.due = run.frame + step.get("wait_frames", 1)
        if "input" in step:
            action = step["input"]
            if sub is None or not isinstance(unreal.load_asset(action), unreal.InputAction):
                raise ValueError("no Enhanced Input subsystem or action %s" % action)
            # Run.inject has already processed this frame. Release before observing the result.
            start = run.frame + 1
            release = start + step.get("hold_frames", 1)
            run.events.extend([{"frame": start, "action": action, "value": step.get("value", 1)},
                               {"frame": release, "action": action, "value": 0}])
            self.due += step.get("hold_frames", 1)
        elif "call" in step:
            save.call(world, step["call"])
        else:
            self.adapter.step(world, step["do"], step.get("args", {}))

    def frame(self, run, world, sub):
        step = self.steps[self.index]
        if self.due is None:
            self.begin(run, world, sub, step)
        if run.frame < self.due:
            return True
        now = self.sample(world, [e["key"] for e in step["expect"]])
        for want in step["expect"]:
            key, op = want["key"], want.get("op", "==")
            actual, before = now[key], self.before.get(key)
            ok = matches(actual, want, before)
            record = dict(want, run=self.name, step=step["name"], kind=self.category(step, key), frame=run.frame,
                          actual=actual, passed=ok)
            observed = repr(actual)
            if op == "delta":
                record["before"] = before
                observed = "%r -> %r" % (before, actual)
            self.records.append(record)
            if not ok:
                text = "%s / %s at frame %d: %s was %s, expected %s %r" % (
                    self.name, step["name"], run.frame, key, observed, op, want["value"])
                self.found.append(common.finding(self.check + "_" + record["kind"], "fail", "gameplay", text, key))
        self.index += 1
        self.due = None
        return self.index < len(self.steps)

    def finish(self):
        run = self.play
        self.found.extend(play.errors_to_findings(self.check + "_error", run, self.name))
        error = getattr(run, "failed", None)
        if self.index < len(self.steps):
            text = "%s stopped at frame %d before completing %s (%d/%d steps done): %s" % (
                self.name, run.frame, self.steps[self.index]["name"], self.index, len(self.steps), error or "timeout")
            self.found.append(common.finding(self.check + "_error" if error else self.check + "_timeout", "fail", "gameplay", text, self.name))
        elif error:
            self.found.append(common.finding(self.check + "_error", "fail", "gameplay", "%s frame %d: %s" % (
                self.name, run.frame, error), self.name))


def report(cfg, scenarios, found, check="gameplay"):
    records, lines = [], []
    for scenario in scenarios:
        scenario.finish()
        found.extend(scenario.found)
        records.extend(scenario.records)
        lines.append("%s: %d/%d steps, %d assertions, %d failures" % (
            scenario.name, scenario.index, len(scenario.steps), len(scenario.records), len(scenario.found)))
    looked = "Looked at %d assertion(s) across %d %s run(s)." % (len(records), len(scenarios), check)
    common.finish(check, {"count": len(records), "findings": found, "lines": lines, "looked_at": looked,
                               "data": {"assertions": records, "lines": lines, "looked_at": looked}}, cfg)
    common.done()


def run(argv, scenario=Scenario):
    check = scenario.check
    try:
        cfg = common.config(argv)
        common.core("play_rules").check_shape(cfg)
        runs = common.core("play_rules").objects(cfg.get("runs", [cfg]), "runs")
        scenarios = [scenario({**cfg, **spec}) for spec in runs]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        return report({}, [], [common.finding(check + "_config", "fail", "code", "0 runs: %s" % e)], check)
    play.Player([s.play for s in scenarios], lambda finished: report(cfg, scenarios, [], check)).start()
