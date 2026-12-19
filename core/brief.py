"""The design brief grader for Unity and Unreal (Godot's is brief/ in the addon, with the same tags and grades):
each line of the brief that names a check is graded from that check's findings.

  - Every door fits the player <!-- gv: level verify/level.json | check=door_clearance -->
  - There is a pause menu <!-- gv: exists Assets/Scenes/Pause.unity -->        (Unreal: /Game/Maps/L_Pause)
  - The HUD shows ammo <!-- gv: exists Assets/Prefabs/Hud.prefab::Ammo -->     (Unreal: an actor or component name)
  - Damage halves with armour <!-- gv: test --only ArmourTests -->

After "gv:" come a check and its arguments, as on the command line; after "|" the filters that pick the findings
that would break this line: check=GLOB, text=SUBSTRING, node=SUBSTRING, level=fail|warn (default fail).
Grades: built (the check ran, looked at something, nothing matches), broken (a matching finding, quoted), missing
(the check couldn't run or looked at nothing; "exists" found nothing), unchecked (no tag: a person judges it).
  brief_broken, brief_missing   FAIL        brief_unchecked   NOTE
Each distinct check runs once, through the engine's own wrapper (one warm editor for them all).
"""
import fnmatch
import json
import os
import re

import report as core_report

F = core_report.finding


def parse(text):
    """The brief's list items (and any other line with a tag): {"line", "text", "tool", "args", "filters"}."""
    out, fenced = [], False
    for i, raw in enumerate(text.split("\n")):
        raw = raw.strip()
        if raw.startswith("```"):
            fenced = not fenced
            continue
        if fenced or not raw or raw[0] in "#|>" or raw.startswith("<!--"):
            continue
        tag_at = raw.find("<!-- gv:")
        words = raw[:tag_at] if tag_at >= 0 else raw
        listed = False
        for bullet in ("- [ ] ", "- [x] ", "- ", "* ", "+ "):
            if words.startswith(bullet):
                words, listed = words[len(bullet):], True
                break
        if re.match(r"^\d+[.)]\s+", words):
            listed = True
            words = re.sub(r"^\d+[.)]\s+", "", words)
        words = words.strip()
        if (not listed and tag_at < 0) or not words:
            continue
        item = {"line": i + 1, "text": words, "tool": "", "args": [], "filters": {}}
        if tag_at >= 0:
            end = raw.find("-->", tag_at)
            parts = raw[tag_at + 8:end if end >= 0 else len(raw)].strip().split("|")
            head = parts[0].split()
            item["tool"] = head[0] if head else ""
            item["args"] = head[1:]
            for p in parts[1:]:
                if "=" in p:
                    k, v = p.split("=", 1)
                    item["filters"][k.strip()] = v.strip().strip('"')
        out.append(item)
    return out


def run_key(item):
    return " ".join([item["tool"]] + item["args"])


def collect(data, out):
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "findings" and isinstance(v, list):
                out += [f for f in v if isinstance(f, dict)]
            else:
                collect(v, out)
    elif isinstance(data, list):
        for v in data:
            collect(v, out)


def run_one(project, tool, args, run):
    """Runs a check through RUN([tool] + args) -> exit code and reads the report it wrote (reports/gv/.last)."""
    folder = os.path.join(project, "reports", "gv")
    markers = [os.path.join(folder, ".last"), os.path.join(folder, ".last-done")]  # the wrappers move .last on
    for m in markers:
        if os.path.exists(m):
            os.remove(m)
    code = run([tool] + list(args))
    data, marker = None, next((m for m in markers if os.path.exists(m)), markers[0])
    if os.path.exists(marker):
        try:
            with open(open(marker, encoding="utf-8").read().strip(), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = None
    if data is None:
        return {"code": code, "findings": [], "count": 1 if code in (0, 1) else 0, "report": "its console output",
                "error": "" if code in (0, 1) else "%s could not run or found nothing (exit %s)" % (tool, code)}
    found = []
    collect(data, found)
    return {"code": code, "findings": found, "count": int(data.get("count", 1)), "report": open(marker, encoding="utf-8").read().strip(), "error": ""}


def grade_item(item, run):
    filters = item["filters"]
    if run.get("code", 2) not in (0, 1) or run.get("count", 0) == 0 or run.get("error"):
        item["grade"] = "missing"
        item["why"] = run.get("error") or "%s looked at nothing (exit %s)" % (item["tool"], run.get("code", 2))
        return
    levels = ("fail",) if filters.get("level", "fail") == "fail" else ("fail", "warn")
    hits = []
    for f in run["findings"]:
        if f.get("level") not in levels:
            continue
        if "check" in filters and not fnmatch.fnmatchcase(str(f.get("check", "")), filters["check"]):
            continue
        if "text" in filters and filters["text"].lower() not in str(f.get("text", "")).lower():
            continue
        if "node" in filters and filters["node"].lower() not in str(f.get("node", "")).lower():
            continue
        hits.append("%s: %s" % (f.get("check", ""), f.get("text", "")))
    if not hits and run.get("code") == 1 and not filters and not run["findings"]:
        hits.append("%s failed (exit 1) without findings; see %s" % (item["tool"], run.get("report", "its output")))
    item["grade"] = "broken" if hits else "built"
    item["why"] = ("; ".join(hits[:2]) + (" (+%d more)" % (len(hits) - 2) if len(hits) > 2 else "")) if hits else \
        "%s passed for this line (%d finding(s) elsewhere)" % (item["tool"], len(run["findings"]))


def exists(project, engine, target):
    """(found, why) for an "exists" tag: a file (Unity: Assets/...; Unreal: /Game/...), with ::Name a GameObject in
    the scene or prefab (Unity) or a name the asset holds: an actor, component or variable (Unreal)."""
    path, _, name = target.partition("::")
    if engine == "unreal":
        rel = path.replace("/Game/", "Content/", 1) if path.startswith("/Game/") else path
        files = [os.path.join(project, rel + ext) for ext in (".uasset", ".umap", "")]
    else:
        files = [os.path.join(project, path)]
    file = next((f for f in files if os.path.isfile(f)), None)
    if file is None:
        return False, "no file %s" % path
    if not name:
        return True, "%s exists" % path
    leaf = name.rstrip("/").split("/")[-1]
    with open(file, "rb") as fh:
        data = fh.read()
    if engine == "unreal":
        found = leaf.encode("utf-8") + b"\x00" in data or leaf.encode("utf-16-le") + b"\x00\x00" in data
    else:
        found = re.search(rb"m_Name: " + re.escape(leaf.encode("utf-8")) + rb"\r?\n", data) is not None
    return found, ("%s has %s" if found else "%s has no %s") % (path, name)


def main(project, engine, brief_path, run, seconds=300):
    """Grades BRIEF_PATH; RUN(argv) runs one check through the engine's wrapper and returns its exit code."""
    out = os.path.join(project, "reports", "gv", "brief.md")
    full = brief_path if os.path.isabs(brief_path) else os.path.join(project, brief_path)
    if not os.path.isfile(full):
        print("  brief not found: %s" % brief_path)
        print("BRIEF NOT RUN")
        return 2
    with open(full, encoding="utf-8") as fh:
        items = parse(fh.read())
    os.environ["GV_TIMEOUT"] = str(seconds)
    runs = {}
    for item in items:
        if item["tool"] and item["tool"] != "exists" and run_key(item) not in runs:
            print("== %s ==" % run_key(item), flush=True)
            runs[run_key(item)] = run_one(project, item["tool"], item["args"], run)
    tally = {"built": 0, "broken": 0, "missing": 0, "unchecked": 0}
    res = {"count": 0, "findings": [], "lines": []}
    for item in items:
        if not item["tool"]:
            item["grade"], item["why"] = "unchecked", "no gv tag"
        elif item["tool"] == "exists":
            ok, why = exists(project, engine, " ".join(item["args"]))
            item["grade"], item["why"] = ("built" if ok else "missing"), why
        else:
            grade_item(item, runs[run_key(item)])
        g = item["grade"]
        tally[g] += 1
        res["lines"].append("%-9s L%-4d %s" % (g.upper(), item["line"], item["text"]))
        if g != "built":
            res["lines"].append("               %s" % item["why"])
        if g in ("broken", "missing"):
            res["findings"].append(F("brief_" + g, "fail", "", 'line %d "%s": %s' % (item["line"], item["text"], item["why"])))
        elif g == "unchecked":
            res["findings"].append(F("brief_unchecked", "note", "", 'line %d "%s": no gv tag; judge it by eye or tag it' % (item["line"], item["text"])))
    tagged = tally["built"] + tally["broken"] + tally["missing"]
    res["count"] = tagged
    res["lines"].append("%d built, %d broken, %d missing, %d unchecked (%d check run(s))" % (tally["built"], tally["broken"], tally["missing"], tally["unchecked"], len(runs)))
    res["looked_at"] = "Looked at %s: %d line(s), %d tagged, %d check run(s)." % (brief_path, len(items), tagged, len(runs))
    res["data"] = {"brief": brief_path, "lines": items, "tally": tally}
    return core_report.finish("brief", res, {}, out)
