"""gameplay CONFIG: ordered actions with measured outcomes in fresh Play In Editor sessions.
See docs/unreal.md and unreal/Example/verify/gameplay.json. Times are fixed 60 Hz game frames.
"""
import json
import math

import unreal

from gv_unreal import common, play, save

KINDS = ("combat", "damage", "inventory", "interaction", "objective")
OPS = ("==", "!=", ">", ">=", "<", "<=", "has", "delta")


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def matches(actual, want, before=None):
    """Missing values never match, including != and a zero delta."""
    op, target = want.get("op", "=="), want["value"]
    tol = want.get("tolerance", 0)
    if actual is None:
        return False
    if op == "delta":
        return number(before) and number(actual) and abs((actual - before) - target) <= tol
    if op in ("==", "!="):
        if number(actual) and number(target):
            equal = abs(actual - target) <= tol
        else:
            equal = type(actual) is type(target) and actual == target
        return equal if op == "==" else not equal
    return common.core("coop_steps").compare(actual, op, target)


def validate(step, adapter):
    if step.get("kind") not in KINDS or not isinstance(step.get("name"), str) or not step["name"].strip():
        raise ValueError("each step needs a name and a kind from %s" % ", ".join(KINDS))
    actions = [key for key in ("input", "call", "do") if key in step]
    if len(actions) != 1 or not isinstance(step[actions[0]], str) or not step[actions[0]]:
        raise ValueError("specify exactly one input, call or do")
    if "do" in step and not adapter:
        raise ValueError("do requires an adapter")
    if "call" in step and (step["call"].count(":") != 1 or not all(step["call"].split(":"))):
        raise ValueError("call needs Actor:Function")
    if "input" not in step and ("hold_frames" in step or "value" in step):
        raise ValueError("hold_frames and step value require input")
    if "args" in step and ("do" not in step or not isinstance(step["args"], dict)):
        raise ValueError("args must be an object for an adapter action")
    for field in ("wait_frames", "hold_frames"):
        n = step.get(field, 1)
        if type(n) is not int or n < 1:
            raise ValueError("%s must be a positive integer" % field)
    if "input" in step:
        v = step.get("value", 1)
        vec = v if isinstance(v, list) else [v]
        if not 1 <= len(vec) <= 3 or not all(number(x) for x in vec) or not any(vec):
            raise ValueError("input value must be a nonzero number or vector")
    validate_expectations(step, adapter)


def validate_expectations(step, adapter):
    if not isinstance(step.get("expect"), list) or not step["expect"]:
        raise ValueError("each step needs at least one expectation")
    for want in step["expect"]:
        key, op = want.get("key"), want.get("op", "==")
        if not isinstance(key, str) or not key.strip() or (":" not in key and not adapter):
            raise ValueError("expect a key from the adapter or Actor:property")
        if ":" in key and (key.count(":") != 1 or not all(key.split(":"))):
            raise ValueError("expected Actor:property, got %r" % key)
        if op not in OPS or want.get("value") is None:
            raise ValueError("%s needs an operator from %s and a value" % (key, ", ".join(OPS)))
        if op in ("delta", ">", ">=", "<", "<=") and not number(want["value"]):
            raise ValueError("%s needs a numeric value" % op)
        if "tolerance" in want and (op not in ("delta", "==", "!=") or not number(want["value"])
                                    or not number(want["tolerance"]) or want["tolerance"] < 0):
            raise ValueError("tolerance needs a numeric equality or delta and a nonnegative limit")


class Scenario:
    check = "gameplay"
    validate = staticmethod(validate)

    def category(self, step, key):
        return step["kind"]

    def __init__(self, cfg):
        if not isinstance(cfg.get("scene"), str) or not cfg["scene"]:
            raise ValueError("each run needs a scene")
        self.name = cfg.get("name") or play.scene_name(cfg["scene"])
        self.steps = cfg["steps"]
        self.path = cfg.get("adapter")
        self.adapter = None
        self.index, self.due = 0, None
        self.records, self.found = [], []
        self.before = {}
        seconds = cfg.get("timeout_seconds", 60)
        if not number(seconds) or seconds <= 0 or not isinstance(self.steps, list) or not self.steps:
            raise ValueError("a run needs a positive timeout_seconds and nonempty steps")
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
        if not isinstance(cfg, dict):
            raise ValueError("expected a %s config object" % check)
        runs = cfg.get("runs", [cfg])
        if not isinstance(runs, list) or not runs:
            raise ValueError("expected at least one %s run" % check)
        scenarios = [scenario({**cfg, **spec}) for spec in runs]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        return report({}, [], [common.finding(check + "_config", "fail", "code", "0 runs: %s" % e)], check)
    play.Player([s.play for s in scenarios], lambda finished: report(cfg, scenarios, [], check)).start()
