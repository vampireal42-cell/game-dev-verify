"""Test history and flakiness, shared by Unity's and Unreal's `scenarios` and `flaky` (Godot's are GVHistory and
GVFlaky in the addon: the same file format and the same rules).

History: one tab-separated row per test per run: run_id, commit, test, outcome, detail. outcome is pass, fail,
pass-on-retry or timeout; commit ends in "+dirty" when the working tree had uncommitted changes.

Each test is sorted into:
  proven flaky    passed only on the retry, or both passed and failed on the same clean commit
  fixed or flaky  failed, then passed after the commit changed: read that commit before deciding
  failing         failing in its latest run (and not proven flaky)
  stable          passed every time
With fewer than MIN_RUNS runs, a flaky or fixed call is only "suspected". Verdict: NOT ASSESSED, FLAKY,
FAILING or STABLE.
"""
import os
import random
import subprocess
import time

MIN_RUNS = 3
PROVEN, FIXED, FAILING, STABLE = "proven flaky", "fixed or flaky", "failing", "stable"


def new_run_id():
    return "%s-%04d" % (time.strftime("%Y-%m-%dT%H%M%S"), random.randint(0, 9999))


def commit(project):
    try:
        head = subprocess.run(["git", "-C", project, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=30)
        if head.returncode != 0 or not head.stdout.strip():
            return "unknown"
        status = subprocess.run(["git", "-C", project, "status", "--porcelain"], capture_output=True, text=True, timeout=60)
        return head.stdout.strip() + ("+dirty" if status.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def append(path, run_id, commit_id, rows):
    """ROWS: [{"test", "outcome", "detail"}]."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            detail = str(r.get("detail", "")).replace("\t", " ").replace("\n", " ")[:300]
            fh.write("\t".join([run_id, commit_id, r["test"], r["outcome"], detail]) + "\n")


def read(path):
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if len(parts) >= 4:
                    rows.append({"run": parts[0], "commit": parts[1], "test": parts[2], "outcome": parts[3],
                                 "detail": parts[4] if len(parts) > 4 else ""})
    except OSError:
        pass
    return rows


def simple(outcome):
    return "pass" if outcome in ("pass", "pass-on-retry") else "fail"


def one(test, history):
    passes = sum(1 for r in history if simple(r["outcome"]) == "pass")
    retries = sum(1 for r in history if r["outcome"] == "pass-on-retry")
    by_commit = {}
    for r in history:
        if not r["commit"].endswith("+dirty") and r["commit"] != "unknown":
            by_commit.setdefault(r["commit"], set()).add(simple(r["outcome"]))
    mixed = next((c for c, seen in by_commit.items() if seen == {"pass", "fail"}), "")
    last = history[-1]
    kind, why = STABLE, "passed all %d runs" % len(history)
    if retries:
        kind, why = PROVEN, "passed only on the retry %d time(s)" % retries
    elif mixed:
        kind, why = PROVEN, "both passed and failed on commit %s" % mixed
    elif simple(last["outcome"]) == "fail":
        kind, why = FAILING, "failed in the latest run (%s)" % last["commit"]
    elif passes < len(history):
        fixed_at = next((history[i]["commit"] for i in range(len(history) - 1, 0, -1) if simple(history[i - 1]["outcome"]) == "fail"), "")
        kind, why = FIXED, "failed, then passed from commit %s on: read it before calling it fixed" % fixed_at
    detail = next((r["detail"] for r in reversed(history) if r["detail"]), "")
    return {"test": test, "kind": kind, "suspected": kind in (PROVEN, FIXED) and len(history) < MIN_RUNS, "runs": len(history),
            "passes": passes, "rate": round(passes / float(len(history)), 2), "why": why, "last_detail": detail}


def classify(rows, only=""):
    by_test, runs = {}, []
    for r in rows:
        if only and only not in r["test"]:
            continue
        if r["run"] not in runs:
            runs.append(r["run"])
        by_test.setdefault(r["test"], []).append(r)
    order = [PROVEN, FAILING, FIXED, STABLE]
    tests = sorted((one(t, h) for t, h in by_test.items()), key=lambda i: (order.index(i["kind"]), i["test"]))
    if not by_test:
        verdict = "NOT ASSESSED"
    elif any(t["kind"] == PROVEN for t in tests):
        verdict = "FLAKY"
    elif any(t["kind"] == FAILING for t in tests):
        verdict = "FAILING"
    elif len(runs) < MIN_RUNS:
        verdict = "NOT ASSESSED"
    else:
        verdict = "STABLE"
    looked = "Looked at %d runs of %d tests (%s to %s)%s." % (
        len(runs), len(by_test), runs[0] if runs else "-", runs[-1] if runs else "-",
        "" if len(runs) >= MIN_RUNS else "; fewer than %d runs, so any flaky call is only suspected" % MIN_RUNS)
    return {"verdict": verdict, "runs": len(runs), "tests": tests, "looked": looked}


def lines(report):
    out = [report["looked"]]
    for t in report["tests"]:
        label = t["kind"]
        if t["suspected"]:
            label = "suspected flaky" if t["kind"] == PROVEN else label + " (suspected)"
        tail = "" if not t["last_detail"] or t["kind"] == STABLE else "  last failure: %s" % t["last_detail"]
        out.append("  %-16s %-26s %d/%d passed: %s%s" % (label, t["test"], t["passes"], t["runs"], t["why"], tail))
    out.append("Verdict: %s" % report["verdict"])
    return out


def report(project, history_path, only=""):
    """`flaky`: prints the report, writes reports/gv/flaky.md and .json; exit 0 STABLE, 1 FLAKY or FAILING, 2 NOT
    ASSESSED."""
    import json
    rep = classify(read(history_path), only)
    out = lines(rep)
    print("History: %s" % history_path)
    for line in out:
        print(line)
    folder = os.path.join(project, "reports", "gv")
    os.makedirs(folder, exist_ok=True)
    md = ["# Flakiness", "", "History: `%s`" % history_path, ""] + [("- " + l.strip()) if l.startswith("  ") else l for l in out]
    with open(os.path.join(folder, "flaky.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(md) + "\n")
    with open(os.path.join(folder, "flaky.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, indent=1)
    return {"STABLE": 0, "NOT ASSESSED": 2}.get(rep["verdict"], 1)
