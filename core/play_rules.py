"""The rules of the gameplay, travel and ai checks, the same for every engine. An engine plays the config and writes
down what it saw (its "observations"); these functions check the config before the run and judge the observations after.
Unreal judges while it plays and shares the parts it can (matches, the config rules).
"""
import math

import coop_steps
import report as core_report

F = core_report.finding
KINDS = ("combat", "damage", "inventory", "interaction", "objective")
OPS = ("==", "!=", ">", ">=", "<", "<=", "has", "delta")


def number(value):
    try:
        return type(value) in (float, int) and math.isfinite(value)
    except OverflowError:  # an integer too large to compare with anything measured
        return False


def finite(value):
    """No NaN or infinity anywhere inside: such a value was never really read, so it proves nothing."""
    if isinstance(value, dict):
        return all(finite(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return all(finite(v) for v in value)
    return number(value) if type(value) in (float, int) else True


def check_shape(cfg):
    """What every config needs before anything reads its settings. Python's JSON reader lets NaN and Infinity through."""
    if not isinstance(cfg, dict):
        raise ValueError("the config must be a JSON object ({...}), not %s" % type(cfg).__name__)

    def walk(value, where):
        for key, v in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
            at = "%s[%d]" % (where, key) if isinstance(value, list) else "%s.%s" % (where, key) if where else str(key)
            if type(v) in (float, int) and not number(v):
                raise ValueError("%s must be a finite number, not %s" % (at, v if type(v) is float else "one this large"))
            walk(v, at)
    walk(cfg, "")


def text_setting(cfg, key, needed=False):
    v = cfg.get(key)
    if (v is None and key not in cfg and not needed) or (isinstance(v, str) and v.strip()):
        return
    raise ValueError("%s must be a nonempty string%s" % (key, "" if key in cfg else ", and it is missing"))


def whole_setting(cfg, key, least):
    if key in cfg and (type(cfg[key]) is not int or cfg[key] < least):
        raise ValueError("%s must be a whole number of at least %d, not %r" % (key, least, cfg[key]))


def objects(items, what):
    """A nonempty list of objects."""
    if not isinstance(items, list) or not items:
        raise ValueError("%s must be a nonempty list" % what)
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError("%s[%d] must be an object ({...}), not %r" % (what, i, item))
    return items


def member(key):
    """"Thing:property"."""
    return isinstance(key, str) and key.count(":") == 1 and all(key.split(":"))


def names(items):
    return isinstance(items, list) and all(isinstance(s, str) and s.strip() for s in items)


def matches(actual, want, before=None):
    """One gameplay expectation. Missing values never match, including != and a zero delta."""
    op, target = want.get("op", "=="), want["value"]
    tol = want.get("tolerance", 0)
    if actual is None or not finite(actual):
        return False
    if op == "delta":
        return number(before) and number(actual) and abs((actual - before) - target) <= tol
    if op in ("==", "!="):
        if number(actual) and number(target):
            equal = abs(actual - target) <= tol
        else:
            equal = type(actual) is type(target) and actual == target
        return equal if op == "==" else not equal
    return coop_steps.compare(actual, op, target)


def same(actual, expected, tolerance=0):
    """Equal through nested lists and dicts, numbers within TOLERANCE. A missing value never equals anything."""
    if actual is None or expected is None or not finite(actual):
        return False
    if number(actual) and number(expected):
        return abs(actual - expected) <= tolerance
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(same(actual[k], v, tolerance) for k, v in expected.items())
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(same(a, b, tolerance) for a, b in zip(actual, expected))
    return actual == expected


def result(check, count, found, lines, looked, data):
    return {"count": count, "findings": found, "lines": lines, "looked_at": looked, "data": dict(data, lines=lines, looked_at=looked)}


def config_error(check, why):
    return result(check, 0, [F(check + "_config", "fail", "code", str(why))], [], "Nothing was played.", {})


def game_errors(check, run, name):
    """The errors the engine logged while the game ran, each once."""
    seen = {}
    for text in run.get("engine_errors", []):
        seen[text] = seen.get(text, 0) + 1
    return [F(check + "_error", "fail", "code", "%s: %s%s" % (name, text, " (%d times)" % n if n > 1 else ""), name) for text, n in seen.items()]


# ---- gameplay

def validate_expectations(step, adapter):
    if not isinstance(step.get("expect"), list) or not step["expect"]:
        raise ValueError("each step needs at least one expectation")
    for want in objects(step["expect"], "expect"):
        key, op = want.get("key"), want.get("op", "==")
        if not isinstance(key, str) or not key.strip() or (":" not in key and not adapter):
            raise ValueError("expect a key from the adapter or Actor:property")
        if ":" in key and not member(key):
            raise ValueError("expected Actor:property, got %r" % key)
        if op not in OPS or want.get("value") is None:
            raise ValueError("%s needs an operator from %s and a value" % (key, ", ".join(OPS)))
        if op in ("delta", ">", ">=", "<", "<=") and not number(want["value"]):
            raise ValueError("%s needs a numeric value" % op)
        if "tolerance" in want and (op not in ("delta", "==", "!=") or not number(want["value"])
                                    or not number(want["tolerance"]) or want["tolerance"] < 0):
            raise ValueError("tolerance needs a numeric equality or delta and a nonnegative limit")


def validate_step(step, adapter):
    if step.get("kind") not in KINDS or not isinstance(step.get("name"), str) or not step["name"].strip():
        raise ValueError("each step needs a name and a kind from %s" % ", ".join(KINDS))
    actions = [key for key in ("input", "call", "do") if key in step]
    if len(actions) != 1 or not isinstance(step[actions[0]], str) or not step[actions[0]]:
        raise ValueError("specify exactly one input, call or do")
    if "do" in step and not adapter:
        raise ValueError("do requires an adapter")
    if "call" in step and not member(step["call"]):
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


def expand(cfg):
    """A config's runs, each with the shared settings filled in."""
    check_shape(cfg)
    runs = objects(cfg.get("runs", [cfg]), "runs")
    shared = {k: v for k, v in cfg.items() if k != "runs"}
    out = [dict(shared, **r) for r in runs]
    for i, r in enumerate(out):
        if not isinstance(r.get("scene"), str) or not r["scene"]:
            raise ValueError("each run needs a scene")
        text_setting(r, "adapter")
        text_setting(r, "name")
        whole_setting(r, "seed", 0)
        whole_setting(r, "warmup_frames", 0)
        r.setdefault("name", "run %d" % (i + 1) if len(out) > 1 else r["scene"].rsplit("/", 1)[-1].split(".")[0])
    return out


def plan_gameplay(cfg):
    runs = expand(cfg)
    for r in runs:
        seconds = r.get("timeout_seconds", 60)
        if not number(seconds) or seconds <= 0:
            raise ValueError("%s: timeout_seconds must be a positive number" % r["name"])
        for step in objects(r.get("steps"), "steps"):
            try:
                validate_step(step, r.get("adapter"))
            except ValueError as exc:
                raise ValueError("%s / %s: %s" % (r["name"], step.get("name", "?"), exc)) from exc
    return {"runs": runs}


def judge_gameplay(plan, seen):
    """SEEN: {"runs": [{"steps": [{"frame", "before": {key: value}, "after": {key: value}}], "error", "frame",
    "engine_errors"}]}, one entry per run and per finished step, in order."""
    records, found, lines = [], [], []
    for i, run in enumerate(plan["runs"]):
        got = seen["runs"][i] if i < len(seen.get("runs", [])) else {"error": "it never started"}
        done, failed = got.get("steps", []), 0
        for step, obs in zip(run["steps"], done):
            for want in step["expect"]:
                key, op = want["key"], want.get("op", "==")
                actual, before = obs["after"].get(key), obs["before"].get(key)
                ok = matches(actual, want, before)
                record = dict(want, run=run["name"], step=step["name"], kind=step["kind"], frame=obs["frame"], actual=actual, passed=ok)
                shown = repr(actual)
                if op == "delta":
                    record["before"] = before
                    shown = "%r -> %r" % (before, actual)
                records.append(record)
                if not ok:
                    failed += 1
                    found.append(F("gameplay_" + step["kind"], "fail", "gameplay", "%s / %s at frame %d: %s was %s, expected %s %r" % (
                        run["name"], step["name"], obs["frame"], key, shown, op, want["value"]), key))
        found += game_errors("gameplay", got, run["name"])
        if len(done) < len(run["steps"]):
            why = got.get("error")
            found.append(F("gameplay_error" if why else "gameplay_timeout", "fail", "gameplay", "%s stopped at frame %d before completing %s (%d/%d steps done): %s" % (
                run["name"], got.get("frame", 0), run["steps"][len(done)]["name"], len(done), len(run["steps"]), why or "timeout"), run["name"]))
        lines.append("%s: %d/%d steps, %d failed assertion(s)" % (run["name"], len(done), len(run["steps"]), failed))
    return result("gameplay", len(records), found, lines, "Looked at %d assertion(s) across %d gameplay run(s)." % (len(records), len(plan["runs"])),
                  {"assertions": records})


# ---- travel

TRAVEL_STEP = {"name", "to", "call", "expect", "preserve", "tolerance", "stable_frames", "frames"}


def validate_travel(cfg, extra=("player_type",), scene_ok=lambda s: isinstance(s, str) and s.strip()):
    """EXTRA: this engine's own step settings. SCENE_OK: what names a scene in it."""
    check_shape(cfg)
    scene, steps, change = cfg.get("scene"), objects(cfg.get("steps"), "steps"), cfg.get("change", {})
    if not scene_ok(scene):
        raise ValueError("scene must name the starting scene, not %r" % (scene,))
    if not isinstance(change, dict) or any(not member(k) or v is None for k, v in change.items()):
        raise ValueError("change must map Actor:property keys to values")
    seen, used = set(), set()
    for step in steps:
        if set(step) - TRAVEL_STEP - set(extra):
            raise ValueError("unknown travel step setting %s" % sorted(set(step) - TRAVEL_STEP - set(extra)))
        name, dest = step.get("name"), step.get("to")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("each transition needs a unique name")
        seen.add(name)
        if not scene_ok(dest) or dest == scene:
            raise ValueError("to must name a different scene")
        scene = dest
        if "call" in step and not member(step["call"]):
            raise ValueError("call requires Actor:Function")
        expect, keep = step.get("expect", {}), step.get("preserve", [])
        if not isinstance(expect, dict) or any(not member(k) or v is None for k, v in expect.items()):
            raise ValueError("expect must map Actor:property keys to values")
        if not isinstance(keep, list) or any(not isinstance(k, str) or k not in change or k in expect for k in keep):
            raise ValueError("preserve needs keys from change, separate from expect")
        used.update(keep)
        frames, stable = step.get("frames", 300), step.get("stable_frames", 5)
        if type(frames) is not int or type(stable) is not int or not 1 <= stable <= frames:
            raise ValueError("require integer frames >= stable_frames >= 1")
        if not number(step.get("tolerance", 0)) or step.get("tolerance", 0) < 0:
            raise ValueError("tolerance must be nonnegative")
    if used != set(change):
        raise ValueError("each change needs a preserve assertion on arrival")


def plan_travel(cfg):
    validate_travel(cfg)
    text_setting(cfg, "adapter")
    whole_setting(cfg, "seed", 0)
    whole_setting(cfg, "warmup_frames", 0)
    if "player" in cfg and not names([cfg["player"]]):
        raise ValueError("player must name the player")
    if "player" not in cfg and any("player_type" in s for s in cfg["steps"]):
        raise ValueError("player_type needs player, which says how to find the player in each scene")
    return cfg


def arrival(cfg, step, changed, at):
    """What's wrong at one moment after a transition: {what: why}. AT: {"scene", "player": {"type"}|None, "values"}."""
    if at.get("scene") != step["to"]:
        return {"destination": "expected %s, still in %s" % (step["to"], at.get("scene") or "no scene")}
    errors = {}
    if "player" in cfg:
        player = at.get("player")
        if not player:
            return {"possession": "no player (%s) in the new scene" % cfg["player"]}
        if step.get("player_type", player["type"]) != player["type"]:
            errors["pawn"] = "expected the player to be %s, got %s" % (step["player_type"], player["type"])
    wanted = dict(step.get("expect", {}))
    wanted.update({k: changed.get(k) for k in step.get("preserve", [])})
    for key, value in wanted.items():
        actual = at.get("values", {}).get(key)
        if not same(actual, value, step.get("tolerance", 0)):
            errors[key] = "%s was %r, expected %r" % (key, actual, value)
    return errors


def judge_travel(cfg, seen):
    """SEEN: {"initial", "changed", "steps": [{"from", "trace": [{"frame", "scene", "player", "values"}]}], "error",
    "engine_errors"}. A trace holds each moment something changed, and the last frame."""
    records, found, lines = [], [], []
    changed = seen.get("changed", {})
    for key, value in cfg.get("change", {}).items():
        if key in changed and (same(seen["initial"].get(key), changed[key], 1e-4) or not same(changed[key], value, 1e-4)):
            found.append(F("travel_config", "fail", "code", "could not establish a changed baseline for %s (was %r, set to %r, reads %r)" % (
                key, seen["initial"].get(key), value, changed[key]), key))
    for step, got in zip(cfg["steps"], seen.get("steps", [])):
        trace, stable = got["trace"], step.get("stable_frames", 5)
        errors, frame, since = {}, 0, None
        for i, at in enumerate(trace):
            errors, frame = arrival(cfg, step, changed, at), at["frame"]
            until = trace[i + 1]["frame"] if i + 1 < len(trace) else at["frame"] + 1
            since = None if errors else at["frame"] if since is None else since
            if since is not None and until - since >= stable:
                frame = since + stable - 1
                break
        else:
            if not errors:
                errors = {"stability": "arrival did not stay right for %d frames" % stable}
        last = at if trace else {}
        records.append({"name": step["name"], "from": got.get("from"), "to": step["to"], "actual": last.get("scene"), "frames": frame,
                        "player": last.get("player"), "observed": last.get("values", {}), "errors": errors, "passed": not errors})
        lines.append("%s: %s -> %s in %d frames, %s" % (step["name"], got.get("from"), last.get("scene"), frame, "passed" if not errors else "%d problem(s)" % len(errors)))
        for key, reason in errors.items():
            kind = "persistence" if key in step.get("preserve", []) else "state" if member(key) else key
            found.append(F("travel_" + kind, "fail", "gameplay", "%s after %d frames: %s" % (step["name"], frame, reason), key))
    found += game_errors("travel", seen, "travel")
    if len(records) < len(cfg["steps"]) and (seen.get("error") or not found):
        found.append(F("travel_error", "fail", "gameplay", "stopped before %s: %s" % (cfg["steps"][len(records)]["name"], seen.get("error") or "the route did not complete")))
    return result("travel", len(records), found, lines, "Checked %d of %d scene transition(s)." % (len(records), len(cfg["steps"])),
                  {"steps": records, "initial": seen.get("initial", {}), "changed": changed})


# ---- ai

AI = {"state": {"key", "value", "from_frame"}, "detection": {"key", "value", "expected"}, "chase": {"min_progress_m", "within_m"},
      "attack": {"health", "min_damage", "max_range_m", "expected"}}


def validate_ai(checks, frames, adapter):
    if not isinstance(checks, dict) or not checks:
        raise ValueError("each run needs checks")
    for kind, spec in checks.items():
        if kind == "pathfinding":
            if type(spec) is not bool:
                raise ValueError("pathfinding is true (a complete path) or false (no way through)")
            continue
        if kind not in AI or not isinstance(spec, dict) or not spec or set(spec) - AI[kind]:
            raise ValueError("unknown or empty AI check or setting for %s" % kind)
        for field in ("key", "health"):
            if field in AI[kind]:
                key = spec.get(field)
                if not names([key]) or (":" in key and not member(key)) or (":" not in key and not adapter):
                    raise ValueError("%s needs %s: Thing:property, or a key from the adapter" % (kind, field))
        if type(spec.get("expected", True)) is not bool:
            raise ValueError("%s: expected must be true or false" % kind)
        if kind == "state":
            start = spec.get("from_frame", frames)
            if spec.get("value") is None or type(start) is not int or not 0 <= start <= frames:
                raise ValueError("state needs a value, and from_frame between 0 and frames")
        for limit in ("min_progress_m", "within_m", "min_damage", "max_range_m"):
            if limit in spec and (not number(spec[limit]) or spec[limit] <= 0):
                raise ValueError("%s limits must be positive finite numbers" % kind)


def plan_ai(cfg):
    runs = expand(cfg)
    for r in runs:
        r.setdefault("target", "Player")
        r.setdefault("frames", 180)
        if not names([r["name"], r.get("enemy"), r["target"]]):
            raise ValueError("each run needs an enemy and a target")
        whole_setting(r, "frames", 1)
        if not isinstance(r.get("args", {}), dict):
            raise ValueError("%s: args must be an object for the adapter's setup" % r["name"])
        if not number(r.get("pixels_per_metre", 1)) or r.get("pixels_per_metre", 1) <= 0:
            raise ValueError("%s: pixels_per_metre must be a positive number" % r["name"])
        try:
            validate_ai(r.get("checks"), r["frames"], r.get("adapter"))
        except ValueError as exc:
            raise ValueError("%s: %s" % (r["name"], exc)) from exc
        r["keys"] = sorted({r["checks"][k][f] for k, f in (("state", "key"), ("detection", "key"), ("attack", "health")) if k in r["checks"]})
    return {"runs": runs}


def unread(row, key, numeric=False):
    """Why this moment has no usable value for KEY, or "". An empty reference (null) is an answer; no answer isn't."""
    if key not in row["values"]:
        return "%s was missing at frame %d" % (key, row["frame"])
    v = row["values"][key]
    if numeric and not number(v) or not finite(v):
        return "%s was %s at frame %d, not a finite number" % (key, "null" if v is None else repr(v), row["frame"])
    return ""


def gap_m(row):
    """Metres from the enemy to its target, or None when a position is missing or isn't one."""
    a, b = row.get("enemy"), row.get("target")
    ok = all(isinstance(p, (list, tuple)) and len(p) in (2, 3) and all(number(x) for x in p) for p in (a, b)) and len(a) == len(b)
    return math.dist(a, b) if ok else None


def trace_problem(run, trace):
    """Whether every frame from 0 (before the game ran) to "frames" was written down."""
    for i, row in enumerate(trace):
        if not isinstance(row, dict) or row.get("frame") != i or not isinstance(row.get("values"), dict):
            return "nothing usable was recorded for frame %d of %d" % (i, run["frames"])
    if len(trace) != run["frames"] + 1:
        return "the recording %s frame %d of %d" % ("stops at" if len(trace) <= run["frames"] else "runs on to", len(trace) - 1, run["frames"])
    return ""


def judge_state(spec, trace):
    key = spec["key"]
    start = max(1, spec.get("from_frame", trace[-1]["frame"]))
    for row in trace[start:]:
        why = unread(row, key)
        if why or not same(row["values"][key], spec["value"]):
            return False, why or "%s was %r at frame %d" % (key, row["values"][key], row["frame"]), {}
    return True, "%s was %r at frame %d" % (key, trace[-1]["values"][key], trace[-1]["frame"]), {}


def judge_detection(spec, trace):
    key, hit, why = spec["key"], None, ""
    for row in trace[1:]:
        bad = unread(row, key)
        why = why or bad
        value = row["values"].get(key)
        if hit is None and not bad and (same(value, spec["value"]) if "value" in spec else bool(value)):
            hit = row["frame"]
    # One sighting is proof. "Never" needs every frame.
    ok = hit is not None if spec.get("expected", True) else hit is None and not why
    detail = "target never detected" if hit is None else "first detected at frame %d" % hit
    return ok, detail + ("; can't rule out a detection: " + why if hit is None and why else ""), {"first_seen_frame": hit}


def judge_chase(spec, trace):
    origin, initial = trace[0].get("enemy"), gap_m(trace[0])
    if initial is None:
        return False, "no usable enemy and target position at frame 0", {}
    best, closest, reached, lost = 0.0, initial, False, None
    for row in trace:
        gap = gap_m(row)
        if gap is None or len(row["enemy"]) != len(origin):
            lost = row["frame"] if lost is None else lost
            continue
        # Only the enemy's own progress counts: walking the player up to a guard that stands still can't pass.
        progress = min(initial, math.dist(origin, row["target"])) - gap
        best, closest = max(best, progress), min(closest, gap)
        reached = reached or (progress >= spec.get("min_progress_m", 0.1) and gap <= spec.get("within_m", math.inf))
    detail = "best progress %.2f m, closest %.2f m" % (best, closest)
    if not reached and lost is not None:
        detail += "; no usable enemy or target position at frame %d" % lost
    return reached, detail, {"start_m": initial, "closest_m": closest, "best_progress_m": best}


def judge_attack(spec, trace):
    """Damage is health that drops from one frame to the next. Across a frame without a reading it can't be dated or
    placed, so it's never counted as a hit, and it's never "no damage" either."""
    key, hits, why, last, unseen = spec["health"], [], "", None, 0
    for row in trace:
        bad = unread(row, key, numeric=True)
        why = why or bad
        if bad:
            continue
        now = row["values"][key]
        if last and now < last[1]:
            if last[0] == row["frame"] - 1:
                hits.append({"frame": row["frame"], "damage": last[1] - now, "range_m": gap_m(row)})
            else:
                unseen += last[1] - now
        last = (row["frame"], now)
    total, placed = sum(h["damage"] for h in hits), [h["range_m"] for h in hits if h["range_m"] is not None]
    lost = next((h["frame"] for h in hits if h["range_m"] is None), None)
    far = max(placed, default=0)
    detail = "%d hit(s), %.2f damage, maximum range %.2f m" % (len(hits), total, far)
    if unseen:
        detail += "; %.2f more was lost while it couldn't be read" % unseen
    if not spec.get("expected", True):
        ok = not hits and not why
        detail += "; can't rule out damage: " + why if why else ""
    else:
        ok = total > 0 and total >= spec.get("min_damage", 0)
        if not ok and why:
            detail += "; " + why
        if ok and "max_range_m" in spec:  # "never from farther away" needs every hit, and where each one happened
            ok = far <= spec["max_range_m"] and not why and lost is None
            if why or lost is not None:
                detail += "; can't rule out a hit from farther away: " + (why or "no usable enemy or target position at frame %d" % lost)
    return ok, detail, {"hits": hits}


def judge_encounter(run, got):
    """{kind: (ok, detail, extra)}. GOT: {"path": {"complete", "gap_m", "points"}, "trace": [{"frame", "enemy", "target",
    "values"}]}, positions in metres. Frame 0 is the moment before the game ran: where damage and distance are counted
    from. What the enemy knows and does is judged from frame 1."""
    checks, trace, out = run["checks"], got["trace"], {}
    if "pathfinding" in checks:
        p = got.get("path") or {}
        gap = p.get("gap_m")
        if p.get("points") and not number(gap):
            out["pathfinding"] = (False, "a path was found, but not where it ends", {})
        else:
            whole = bool(p.get("points")) and p.get("complete", True) and gap <= 0.5
            detail = "complete path with %d points" % p["points"] if whole else "partial path ends %.2f m from the target" % gap if p.get("points") else "no navigation path"
            out["pathfinding"] = (whole == checks["pathfinding"], detail, {})
    for kind, judge in (("state", judge_state), ("detection", judge_detection), ("chase", judge_chase), ("attack", judge_attack)):
        if kind in checks:
            out[kind] = judge(checks[kind], trace)
    return out


def judge_ai(plan, seen):
    records, found, lines = [], [], []
    for i, run in enumerate(plan["runs"]):
        got = seen["runs"][i] if i < len(seen.get("runs", [])) else {"error": "it never started"}
        found += game_errors("ai", got, run["name"])
        trace = got.get("trace")
        why = got.get("error") or (trace_problem(run, trace) if trace and isinstance(trace, list) else "nothing was recorded")
        if why:
            found.append(F("ai_error", "fail", "code", "%s: %s" % (run["name"], why), run["name"]))
            continue
        for kind, (ok, detail, extra) in judge_encounter(run, got).items():
            spec = run["checks"][kind]
            records.append(dict(extra, run=run["name"], kind=kind, passed=ok, detail=detail, expected=spec))
            lines.append("%s / %s: %s" % (run["name"], kind, detail))
            if not ok:
                found.append(F("ai_" + kind, "fail", "gameplay", "%s (expected %s)" % (lines[-1], spec), run["name"]))
    return result("ai", len(records), found, lines, "Checked %d AI assertion(s) across %d play session(s)." % (len(records), len(plan["runs"])), {"assertions": records})


CHECKS = {"gameplay": (plan_gameplay, judge_gameplay), "travel": (plan_travel, judge_travel), "ai": (plan_ai, judge_ai)}


def scenes(cfg):
    """Every scene a valid config opens."""
    return list(dict.fromkeys([r["scene"] for r in cfg.get("runs", [cfg]) if "scene" in r] + [s["to"] for s in cfg.get("steps", []) if "to" in s]
                              + ([cfg["scene"]] if "scene" in cfg else []) + cfg.get("scenes", [])))


def run(check, project, cfg, play, out, missing=None):
    """Checks the config, has the engine play it (PLAY(plan) -> its observations, or None after saying why not), judges
    what it saw and writes the report. MISSING(cfg, scenes) says which file of the config's isn't there, or "". Returns
    the exit code. Only a ValueError is the config's fault: anything else is a bug here, and should look like one."""
    plan, judge = CHECKS[check]
    try:
        todo = plan(cfg)
        why = missing(cfg, scenes(cfg)) if missing else ""
        if why:
            raise ValueError(why)
    except ValueError as exc:
        return core_report.finish(check, config_error(check, exc), {}, out)
    seen = play(todo)
    if seen is None:
        print("%s NOT RUN" % check.upper())
        return 2
    return core_report.finish(check, judge(todo, seen), cfg, out)
