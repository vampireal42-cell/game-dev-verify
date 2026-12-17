"""Known findings and trend lines, for any engine's reports (docs/report-format.md).

A known finding is accepted for now: with --new it becomes a note, so only new problems fail. Its key
is the check, the node and the text with numbers taken out, so "0.2 m" becoming "0.3 m" is still the
same problem, while a new place or a new kind of problem is new. Keys live in verify/known/NAME.json.
"""
import json
import os
import re
import time

DIGITS = re.compile(r"-?[0-9]+([.,][0-9]+)?")


def known_key(f):
    return "%s|%s|%s" % (f.get("check", ""), f.get("node", ""), DIGITS.sub("#", f.get("text", "")))


def known_path(project, name):
    return os.path.join(project, "verify", "known", name + ".json")


def flat(data):
    """Every finding dict in a report, however deep (level audits nest them per area)."""
    out = []
    def walk(v):
        if isinstance(v, dict):
            if "level" in v and "check" in v and "text" in v:
                out.append(v)
            else:
                for x in v.values():
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(data)
    return out


def save_known(project, name, findings):
    keys = sorted({known_key(f) for f in findings if f.get("level") != "note"})
    path = known_path(project, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"tool": name, "known": keys}, fh, indent=1)
    return len(keys)


def apply_known(project, name, findings):
    """Turns known findings into notes ("known (fail): ..."), in place. Returns how many."""
    path = known_path(project, name)
    if not os.path.exists(path):
        return 0
    with open(path, encoding="utf-8") as fh:
        known = set(json.load(fh).get("known", []))
    n = 0
    for f in findings:
        if f.get("level") != "note" and known_key(f) in known:
            f["text"] = "known (%s): %s" % (f["level"], f["text"])
            f["level"] = "note"
            n += 1
    return n


def record_trend(folder, name, data):
    found = flat(data)
    line = {"time": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()), "report": name, "count": data.get("count", 0),
            "fails": sum(1 for f in found if f.get("level") == "fail"),
            "warns": sum(1 for f in found if f.get("level") == "warn")}
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "trend.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(line, sort_keys=True) + "\n")
    return line
