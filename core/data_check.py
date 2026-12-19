"""The data check's rules, shared by Unity and Unreal (Godot's is GVDataCheck in the addon: the same config and
findings). Each engine reads its records (Unity: ScriptableObject .asset files; Unreal: data assets and data
table rows, in the editor) and hands them here as (name, {field: value}).

Config (verify/data.json):
  {"sets": [{"name": "items", "files": ["Assets/Data/Items/*.asset"] or ["/Game/Data/Items/*"], "class": "ItemData",
             "fields": {"weight": {"min": 0, "max": 50}, "title": {"required": true}, "icon": {"exists": true},
                        "kind": {"one_of": ["tool", "food"]}},
             "unique": ["id"], "table": ["id", "weight", "kind"]}]}
Findings: data_field (no such field), data_required (empty), data_range, data_value (not one of), data_missing
(points at an asset that doesn't exist), data_unique; and a table per set, every value side by side.
"""
import report as core_report

F = core_report.finding


def empty(value):
    return value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, (list, dict, tuple)) and not value)


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def cell(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return str(int(value)) if value == round(value) and abs(value) < 1e9 else str(round(value, 3))
    return str(value).replace("|", "/")


def check_set(spec, records, exists=None):
    """RECORDS: [(name, {field: value})] of SPEC's class. EXISTS(value) -> bool for "exists" rules (None: skip).
    Returns (findings, table lines)."""
    name = spec.get("name", "data")
    fields = spec.get("fields", {})
    columns = spec.get("table", list(fields))
    found, rows, seen = [], [], {}
    for record, values in records:
        where = "%s: %s" % (name, record)
        for field, rule in fields.items():
            if field not in values:
                found.append(F("data_field", "fail", "data", "%s has no field '%s'" % (where, field), record))
                continue
            value = values[field]
            if rule.get("required") and empty(value):
                found.append(F("data_required", "fail", "data", "%s: %s is empty" % (where, field), record))
            n = number(value)
            if ("min" in rule or "max" in rule) and n is not None:
                if ("min" in rule and n < float(rule["min"])) or ("max" in rule and n > float(rule["max"])):
                    found.append(F("data_range", "fail", "data", "%s: %s = %s, outside %s..%s" % (
                        where, field, cell(value), rule.get("min", "-"), rule.get("max", "-")), record))
            if "one_of" in rule and value not in rule["one_of"] and str(value) not in [str(v) for v in rule["one_of"]]:
                found.append(F("data_value", "fail", "data", "%s: %s = %s, not one of %s" % (where, field, value, rule["one_of"]), record))
            if rule.get("exists") and exists and not empty(value) and not exists(value):
                found.append(F("data_missing", "fail", "data", "%s: %s points at %s, which doesn't exist" % (where, field, value), record))
        for key in spec.get("unique", []):
            tag = "%s=%s" % (key, values.get(key))
            if tag in seen:
                found.append(F("data_unique", "fail", "data", "%s: %s is also used by %s" % (where, tag, seen[tag]), record))
            else:
                seen[tag] = record
        rows.append([record] + [cell(values[c]) if c in values else "-" for c in columns])
    lines = []
    if rows:
        lines.append("%s (%d)" % (name, len(rows)))
        lines.append("| " + " | ".join(["file"] + list(columns)) + " |")
        lines += ["| " + " | ".join(r) + " |" for r in rows]
    return found, lines


def finish(project, res, cfg):
    import os
    return core_report.finish("data", res, cfg, os.path.join(project, "reports", "gv", "data.md"))


# ---------------------------------------------------------------- Unity: ScriptableObject assets read as text

def unity_value(raw):
    raw = raw.strip()
    ref = re_match(r"\{fileID: (-?\d+)(?:, guid: (\w+))?", raw)
    if ref:
        return None if ref.group(1) == "0" else ("guid:" + ref.group(2) if ref.group(2) else "fileID:" + ref.group(1))
    if raw in ("[]", "{}"):
        return []
    for kind in (int, float):
        try:
            return kind(raw)
        except ValueError:
            pass
    return raw.strip("'\"")


def re_match(pattern, text):
    import re
    return re.match(pattern, text)


def unity_records(project, spec):
    """[(name, {field: value})]: the assets SPEC's files match whose script is SPEC's class. Top-level fields only;
    a list is [values]; an object reference is "guid:..." (None when empty)."""
    import fnmatch
    import glob
    import os
    import re
    out = []
    scripts = {}
    for meta in glob.glob(os.path.join(project, "Assets", "**", "*.cs.meta"), recursive=True):
        m = re.search(r"^guid:\s*(\w+)", open(meta, encoding="utf-8", errors="replace").read(), re.M)
        if m:
            scripts[m.group(1)] = os.path.basename(meta)[:-len(".cs.meta")]
    paths = sorted({p for pattern in spec.get("files", []) for p in glob.glob(os.path.join(project, pattern), recursive=True)})
    for path in paths:
        if not path.endswith(".asset"):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        script = re.search(r"m_Script: \{fileID: \d+, guid: (\w+)", text)
        cls = scripts.get(script.group(1), "") if script else ""
        if spec.get("class") and cls != spec["class"]:
            continue
        values, current = {}, None
        body = text.split("m_EditorClassIdentifier:", 1)[-1].split("\n", 1)[-1]
        for line in body.splitlines():
            if line.startswith("--- "):
                break
            top = re.match(r"^  (\w+):(.*)$", line)
            if top:
                current = top.group(1)
                values[current] = unity_value(top.group(2)) if top.group(2).strip() else ""
            elif current and re.match(r"^  - ", line):
                if not isinstance(values.get(current), list):
                    values[current] = []
                values[current].append(unity_value(line.strip()[2:]))
        out.append((os.path.splitext(os.path.basename(path))[0], values))
    return out


def unity_exists(project):
    """EXISTS for Unity: a reference's guid belongs to a file in Assets/ (or Packages/)."""
    import glob
    import os
    import re
    guids = set()
    for meta in glob.glob(os.path.join(project, "Assets", "**", "*.meta"), recursive=True):
        m = re.search(r"^guid:\s*(\w+)", open(meta, encoding="utf-8", errors="replace").read(), re.M)
        if m:
            guids.add(m.group(1))
    return lambda value: not str(value).startswith("guid:") or str(value)[5:] in guids or str(value)[5:].startswith("0000000000000000")


def unity(project, cfg):
    exists = unity_exists(project)
    found, lines, count = [], [], 0
    for spec in cfg.get("sets", []):
        recs = unity_records(project, spec)
        count += len(recs)
        more, table = check_set(spec, recs, exists)
        found += more
        lines += table
    return {"count": count, "findings": found, "lines": lines,
            "looked_at": "Looked at %d record(s) in %d set(s)." % (count, len(cfg.get("sets", [])))}
