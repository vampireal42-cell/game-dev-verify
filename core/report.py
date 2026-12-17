"""Writes a core check's report the way every check does (docs/report-format.md): NAME.md, NAME.json and
reports/gv/.last, prints the findings and the verdict, and returns the exit code (0, 1, or 2 when
nothing was checked)."""
import json
import os


def finding(check, level, fixer, text, node=""):
    return {"check": check, "level": level, "fixer": fixer, "text": text, "node": node}


def finish(name, res, config, out):
    """res: {"count", "findings", "lines", "looked_at", "data" (optional)}."""
    for line in res["lines"]:
        print(line)
    for f in res["findings"]:
        print("  [%s] %s (%s): %s" % (f["level"], f["check"], f["fixer"], f["text"]))
    print(res["looked_at"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    md = ["# " + name, "", res["looked_at"], ""] + ["    " + l for l in res["lines"]] + [""]
    md += ["- **%s** `%s` (%s): %s" % (f["level"], f["check"], f["fixer"], f["text"]) for f in res["findings"]]
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(md) + "\n")
    report = os.path.splitext(out)[0] + ".json"
    data = dict(res.get("data", {}))
    data.update({"count": res["count"], "findings": res["findings"], "fail_on": config.get("fail_on", "fail")})
    with open(report, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1)
    with open(os.path.join(os.path.dirname(out), ".last"), "w", encoding="utf-8") as fh:
        fh.write(os.path.abspath(report))
    print("%s: -> %s" % (name, out))
    if res["count"] == 0:
        print("%s NOT RUN: nothing checked" % name.upper())
        return 2
    levels = ("fail", "warn") if config.get("fail_on") == "warn" else ("fail",)
    failed = any(f["level"] in levels for f in res["findings"])
    print("%s %s" % (name.upper(), "FAILED" if failed else "PASSED"))
    return 1 if failed else 0
