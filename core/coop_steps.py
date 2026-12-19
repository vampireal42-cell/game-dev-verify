"""The co-op smoke's step judge, shared by Unity and Unreal (Godot's is coop_peer.gd's judge, with the same config):
each step's expectations checked against what every peer reports, and every client's copy of the "same" keys
compared with the host's.
  {"name": "spawn", "do": {"host": "spawn"}, "wait": 0.5,
   "expect": [{"on": "all"|"host"|"clients"|"client2", "key": "a.b", "op": "==", "value": 3}],
   "same": ["boxes", {"key": "players", "tolerance": 0.1}], "max_kbps": 256}
op: == != > >= < <= has missing.
"""


def dig(data, key):
    cur = data
    for part in [p for p in key.split(".") if p]:
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def compare(actual, op, wanted):
    if actual is None:
        return op == "missing"
    nums = number(actual) and number(wanted)
    if op == "==":
        return float(actual) == float(wanted) if nums else actual == wanted
    if op == "!=":
        return float(actual) != float(wanted) if nums else actual != wanted
    if op in (">", ">=", "<", "<="):
        if not nums:
            return False
        a, w = float(actual), float(wanted)
        return {">": a > w, ">=": a >= w, "<": a < w, "<=": a <= w}[op]
    if op == "has":
        return wanted in actual if isinstance(actual, (list, dict, str)) else False
    return False


def differs(a, b, tol, path):
    """'' if A and B match (numbers within TOL, through nested dicts and lists), else where they first differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                return "%s.%s is missing (host: %s)" % (path, k, a[k])
            d = differs(a[k], b[k], tol, "%s.%s" % (path, k))
            if d:
                return d
        for k in b:
            if k not in a:
                return "%s.%s exists only here (%s)" % (path, k, b[k])
        return ""
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return "%s has %d item(s), the host %d" % (path, len(b), len(a))
        for i, (x, y) in enumerate(zip(a, b)):
            d = differs(x, y, tol, "%s[%d]" % (path, i))
            if d:
                return d
        return ""
    if number(a) and number(b):
        return "" if abs(float(a) - float(b)) <= tol else "%s is %s, the host %s" % (path, b, a)
    return "" if a == b else "%s is %s, the host %s" % (path, b, a)


def judge(step, states, labels):
    """Problems for one step: STATES maps a peer label (host, client1..) to what it reported."""
    problems, net = [], {}
    for label in labels:
        if label not in states:
            problems.append("%s never finished the step" % label)
            continue
        s = states[label]
        if int(s.get("engine_errors", 0)) > 0:
            problems.append("%s had %d engine error(s)" % (label, int(s["engine_errors"])))
        if isinstance(s.get("net"), dict):
            kbps = float(s["net"].get("sent_kbps", 0)) + float(s["net"].get("recv_kbps", 0))
            net[label] = round(kbps, 1)
            if "max_kbps" in step and kbps > float(step["max_kbps"]):
                problems.append("%s used %.1f kbps in the step (budget %s)" % (label, kbps, step["max_kbps"]))
    for want in step.get("expect", []):
        on = str(want.get("on", "all"))
        for label in labels:
            if label not in states or not (on == "all" or on == label or (on == "clients" and label != "host")):
                continue
            actual = dig(states[label], str(want.get("key", "")))
            if not compare(actual, str(want.get("op", "==")), want.get("value")):
                problems.append("%s: %s is %s, wanted %s %s" % (label, want.get("key", ""), actual, want.get("op", "=="), want.get("value")))
    for item in step.get("same", []):
        same = item if isinstance(item, dict) else {"key": str(item)}
        key = str(same.get("key", ""))
        if "host" not in states:
            continue
        truth = dig(states["host"], key)
        if truth is None:
            problems.append("host doesn't report '%s', so sync can't be compared (add it to the adapter's state)" % key)
            continue
        for label in labels:
            if label == "host" or label not in states:
                continue
            where = differs(truth, dig(states[label], key), float(same.get("tolerance", 0.01)), key)
            if where:
                problems.append("%s is out of sync with the host: %s" % (label, where))
    return {"problems": problems, "net": net}


def actions(step, labels):
    """Which action each peer runs in this step: the most specific "do" key wins."""
    do = step.get("do", {})
    out = {}
    for label in labels:
        a = do.get(label) or (do.get("host") if label == "host" else do.get("clients")) or do.get("all")
        if a:
            out[label] = a
    return out


def finding(problem):
    """A step problem as a finding code: coop_desync, coop_expect, coop_peer, coop_bandwidth."""
    if "out of sync" in problem or "sync can't be compared" in problem:
        return "coop_desync"
    if "kbps" in problem:
        return "coop_bandwidth"
    if "never finished" in problem or "engine error" in problem:
        return "coop_peer"
    return "coop_expect"
