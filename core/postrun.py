"""After a check: known findings (--accept-known, --new) and the trend line, then the exit code.

    python postrun.py PROJECT EXIT_CODE [check arguments...]

Reads reports/gv/.last (the report path the check wrote), so any engine's check gets this by writing
that file. A report with "known_handled": true did --new itself (its grades depend on it); only the
trend is added. Prints what changed and exits with the final code: 0 passed, 1 failed, 2 not run.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import findings as F  # noqa: E402


def main(argv):
    project, rc, args = argv[0], int(argv[1]), argv[2:]
    folder = os.path.join(project, "reports", "gv")
    marker = os.path.join(folder, ".last")
    if not os.path.exists(marker):
        return rc
    with open(marker, encoding="utf-8") as fh:
        path = fh.read().strip()
    os.remove(marker)
    with open(os.path.join(folder, ".last-done"), "w", encoding="utf-8") as fh:  # for the planted-bug suites
        fh.write(path)
    if not os.path.exists(path):
        return rc
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    name = os.path.splitext(os.path.basename(path))[0]
    found = F.flat(data)
    if not data.get("known_handled"):
        if "--accept-known" in args:
            print("%d finding(s) saved as known in %s" % (F.save_known(project, name, found), F.known_path(project, name)))
        if "--new" in args:
            n = F.apply_known(project, name, found)
            data["known"] = n
            print("%d known finding(s) shown as notes; only new ones count (%s)" % (n, F.known_path(project, name)))
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(data, fh, indent=1)
            _mark_md(os.path.splitext(path)[0] + ".md", n, name)
            if rc == 1:
                levels = ("fail", "warn") if data.get("fail_on") == "warn" else ("fail",)
                if not any(f.get("level") in levels for f in found):
                    print("%s PASSED (every failing finding is known)" % name.upper())
                    rc = 0
    F.record_trend(folder, name, data)
    return rc


def _mark_md(md, n, name):
    if n and os.path.exists(md):
        with open(md, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n%d known finding(s) count as notes this run (verify/known/%s.json).\n" % (n, name))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
