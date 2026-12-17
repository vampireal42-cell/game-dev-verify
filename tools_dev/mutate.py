"""Planted-bug rates: applies each mutation in tools_dev/mutations.json to this repository's examples, one
at a time, runs the check, and says whether it caught it (more findings of the expected kind than the
unchanged example). Every file is restored after each run, even on errors or Ctrl+C.

    python tools_dev/mutate.py [--only TEXT]
Writes reports/gv/mutations.md. Exit 0 when every planted bug was caught.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = {"level": "level_audit", "pieces": "piece_check", "coop": "coop_smoke"}


def count(command, expect):
    name = REPORTS.get(command, command)
    path = os.path.join(ROOT, "reports", "gv", name + ".json")
    if not os.path.exists(path):
        return -1
    data = json.load(open(path, encoding="utf-8"))
    n = 0
    def walk(v):
        nonlocal n
        if isinstance(v, dict):
            if v.get("check") == expect and v.get("level") in ("fail", "warn"):
                n += 1
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    return n


def run(spec):
    args = spec.split()
    res = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bin", "gv.py"), "--project", ROOT] + args,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return res.returncode, res.stdout.decode("utf-8", "replace")


def main(argv):
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""
    muts = [m for m in json.load(open(os.path.join(ROOT, "tools_dev", "mutations.json"), encoding="utf-8"))["mutations"]
            if only.lower() in m["name"].lower() or only in m["run"]]
    baseline = {}
    rows, caught = [], 0
    for m in muts:
        command = m["run"].split()[0]
        key = (m["run"], m["expect"])
        if key not in baseline:
            run(m["run"])
            baseline[key] = count(command, m["expect"])
        path = os.path.join(ROOT, m["file"])
        original = open(path, "rb").read()
        text = original.decode("utf-8")
        if text.count(m["find"]) != 1:
            rows.append((m["name"], "BROKEN", "find text occurs %d times in %s" % (text.count(m["find"]), m["file"])))
            continue
        try:
            with open(path, "wb") as fh:
                fh.write(text.replace(m["find"], m["replace"]).encode("utf-8"))
            if m["file"].endswith((".gd", ".tscn", ".godot")):
                subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bin", "gv.py"), "--project", ROOT, "import"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            rc, out = run(m["run"])
            after = count(command, m["expect"])
        finally:
            with open(path, "wb") as fh:
                fh.write(original)
        ok = after > baseline[key]
        caught += ok
        rows.append((m["name"], "caught" if ok else "MISSED", "%s: %d -> %d (exit %d)" % (m["expect"], baseline[key], after, rc)))
        print("%-42s %-7s %s" % rows[-1], flush=True)
    subprocess.run([sys.executable, "-I", os.path.join(ROOT, "bin", "gv.py"), "--project", ROOT, "import"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    lines = ["# Planted bugs", "", "Caught %d of %d." % (caught, len(rows)), "", "| Bug | Result | Detail |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % r for r in rows]
    os.makedirs(os.path.join(ROOT, "reports", "gv"), exist_ok=True)
    with open(os.path.join(ROOT, "reports", "gv", "mutations.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("caught %d of %d planted bugs" % (caught, len(rows)))
    return 0 if caught == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
