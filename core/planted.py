"""The planted-bug suites: each engine's demo runs every check on an example project that hides bugs on purpose,
and tests/planted/ENGINE.json says what each run must find. A run passes when it exits as expected and its
failures and warnings, by finding code, are exactly the listed ones: a planted bug it misses is a lost check, and
a finding nobody planted is a false alarm. Notes don't count.

Recording (demo --record) writes the file from a run; read the diff before committing it: a code that appears or
disappears there is a change in what game-dev-verify finds.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def manifest_path(engine):
    return os.path.join(ROOT, "tests", "planted", engine + ".json")


def findings_of(report):
    """Every fail and warn in a report (nested ones too: some reports group them by scene or run), as codes."""
    found = {"fail": {}, "warn": {}}
    try:
        with open(report, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return found

    def walk(v):
        if isinstance(v, dict):
            level = v.get("level")
            if level in found and isinstance(v.get("check"), str) and "text" in v:
                found[level][v["check"]] = found[level].get(v["check"], 0) + 1
                return
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(data)
    return found


def last_report(project):
    """The report the last run named in reports/gv/.last (or .last-done, once the post-run step read it), or None."""
    for name in (".last", ".last-done"):
        try:
            with open(os.path.join(project, "reports", "gv", name), encoding="utf-8") as fh:
                path = fh.read().strip()
        except OSError:
            continue
        if path and os.path.isfile(path):
            return path
    return None


def clear_last(project):
    for name in (".last", ".last-done"):
        marker = os.path.join(project, "reports", "gv", name)
        if os.path.exists(marker):
            os.remove(marker)


def result(run, rc, report):
    """One demo row as the manifest keeps it."""
    found = findings_of(report) if report else {"fail": {}, "warn": {}}
    return {"run": run, "exit": rc, "fails": dict(sorted(found["fail"].items())), "warns": dict(sorted(found["warn"].items()))}


def compare(expected, got):
    """What's wrong with GOT against EXPECTED (one row each), as sentences; [] when it matches. A row whose
    "warns" is null doesn't compare warnings (ones that depend on the machine, such as timings)."""
    problems = []
    if got["exit"] != expected["exit"]:
        problems.append("exit %s, expected %s" % (got["exit"], expected["exit"]))
    keys = ["fails"] + (["warns"] if expected.get("warns") is not None else [])
    for key in keys:
        want, have = expected.get(key) or {}, got.get(key) or {}
        level = key[:-1]
        for code in sorted(set(want) | set(have)):
            w, h = want.get(code, 0), have.get(code, 0)
            if h < w:
                problems.append("missed %d %s %s (found %d of %d): a planted bug went unseen" % (w - h, level, code, h, w))
            elif h > w:
                problems.append("%d unexpected %s %s: nothing planted it (a false alarm, or a new planted bug to record)" % (h - w, level, code))
    return problems


def check(engine, rows, record=False, out=print):
    """Compares the demo's ROWS with tests/planted/ENGINE.json (or writes it, with RECORD). Returns 0 when they
    match, 1 when not, 2 when there's nothing to compare with."""
    path = manifest_path(engine)
    if record:
        old = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                old = {r["run"]: r for r in json.load(fh)}
        for r in rows:  # keep a row's "warns": null (machine-dependent warnings stay uncompared)
            if r["run"] in old and old[r["run"]].get("warns", {}) is None:
                r["warns"] = None
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("[\n" + ",\n".join(" " + json.dumps(r, sort_keys=True) for r in rows) + "\n]\n")
        out("planted bugs recorded: %s (read the diff before committing it)" % os.path.relpath(path, ROOT))
        return 0
    if not os.path.exists(path):
        out("PLANTED NOT RUN: no %s yet (demo --record writes it)" % os.path.relpath(path, ROOT))
        return 2
    with open(path, encoding="utf-8") as fh:
        expected = json.load(fh)
    got = {r["run"]: r for r in rows}
    bad, planted = 0, 0
    for e in expected:
        planted += sum((e.get("fails") or {}).values())
        g = got.get(e["run"])
        problems = ["didn't run"] if g is None else compare(e, g)
        for p in problems:
            out("  %s: %s" % (e["run"], p))
        bad += bool(problems)
    for run in got:
        if run not in {e["run"] for e in expected}:
            out("  %s: not in %s (record it)" % (run, os.path.relpath(path, ROOT)))
            bad += 1
    if bad:
        out("PLANTED FAILED: %d of %d run(s) differ from %s" % (bad, len(expected), os.path.relpath(path, ROOT)))
        return 1
    out("PLANTED PASSED: %d run(s), %d planted failure(s) found, nothing else" % (len(expected), planted))
    return 0
