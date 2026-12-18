"""Localisation check: translation tables against each other and against what the game uses.
Standard library only; reads Godot's CSV and gettext PO files, scenes (.tscn) and scripts (.gd).

    python l10n.py PROJECT [CONFIG.json] [--out reports/gv/l10n.md]

Config (all optional):
  {"translations": ["res://i18n/strings.csv", "res://i18n/de.po"]   globs allowed; default: project.godot's
                                   list (Godot), Content/Localization/**/*.po (Unreal), Assets/**/*.po (Unity)
   "source": "en",                 the locale the others are compared with (default: the first one)
   "scan": ["res://"], "skip": ["res://addons"],      scenes and scripts to read
   "key_pattern": "^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$",   what a translation key looks like
   "max_growth": 1.6, "min_extra_chars": 10,   a translation this many times longer than the source,
                                   and this many characters longer, may not fit
   "ignore_text": ["OK", "Game Title"]}               text that stays the same in every language
Findings: l10n_missing, l10n_unknown_key, l10n_placeholders (fail); l10n_hardcoded, l10n_long (warn);
l10n_unused, l10n_none (note). Exit 0 passed, 1 failed, 2 nothing checked.
"""
import csv
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from report import finding, finish  # noqa: E402

TEXT_PROPS = ("text", "placeholder_text", "tooltip_text", "dialog_text", "title")
TEXT_NODES = re.compile(r"Label|Button|LineEdit|TextEdit|Dialog|Window|TabBar|OptionButton|CheckBox|LinkButton")
PLACEHOLDER = re.compile(r"%(?:\d+\$)?[-+ 0#]*\d*(?:\.\d+)?[sdifvcxXo%]|\{[A-Za-z0-9_]*\}|\[/?[a-z_]+[^\]]*\]")
TR_CALL = re.compile(r"""\b(?:tr|tr_n|atr|atr_n)\(\s*["']([^"']+)["']""")
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')
NODE_HEADER = re.compile(r'^\[node name="([^"]+)"(?: type="([^"]+)")?', re.M)


def resolve(project, path):
    if path.startswith("res://"):
        return os.path.join(project, path[6:])
    return path if os.path.isabs(path) else os.path.join(project, path)


def project_translations(project):
    """The translation files project.godot lists (internationalization/locale/translations)."""
    try:
        text = open(os.path.join(project, "project.godot"), encoding="utf-8").read()
    except OSError:
        return []
    m = re.search(r"^locale/translations\s*=\s*PackedStringArray\((.*?)\)", text, re.M | re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def read_csv(path):
    """Godot CSV: a "keys" column, then one column per locale. Returns {locale: {key: text}}."""
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return out
    header = rows[0]
    cols = [(i, c.strip()) for i, c in enumerate(header) if i > 0 and c.strip() and not c.startswith(("_", "?"))]
    for _, loc in cols:
        out.setdefault(loc, {})
    for row in rows[1:]:
        if not row or not row[0].strip():
            continue
        for i, loc in cols:
            out[loc][row[0].strip()] = row[i] if i < len(row) else ""
    return out


def _po_string(lines):
    return "".join(json.loads(l) if l.startswith('"') else "" for l in lines)


def read_po(path):
    """gettext PO: msgid is the source text (and the key). Returns (locale, {msgid: msgstr})."""
    entries, cur, field = {}, {}, None
    locale = os.path.splitext(os.path.basename(path))[0]
    for raw in open(path, encoding="utf-8").read().splitlines() + [""]:
        line = raw.strip()
        if line.startswith("msgid "):
            if "msgid" in cur:
                entries[_po_string(cur["msgid"])] = _po_string(cur.get("msgstr", []))
            cur, field = {"msgid": [line[6:]]}, "msgid"
        elif line.startswith("msgstr "):
            cur["msgstr"], field = [line[7:]], "msgstr"
        elif line.startswith('"') and field:
            cur[field].append(line)
        elif not line and "msgid" in cur:
            entries[_po_string(cur["msgid"])] = _po_string(cur.get("msgstr", []))
            cur, field = {}, None
    header = entries.pop("", "")
    m = re.search(r"Language:\s*([A-Za-z_@-]+)", header)
    return (m.group(1) if m else locale), entries


def default_translations(project):
    """Where an engine keeps its translations when the config doesn't say: Godot's project.godot list,
    Unreal's localisation dashboard export (Content/Localization/TARGET/LOCALE/TARGET.po), PO files under
    a Unity project's Assets."""
    if os.path.exists(os.path.join(project, "project.godot")):
        return project_translations(project)
    if any(f.endswith(".uproject") for f in os.listdir(project)):
        return ["Content/Localization/**/*.po"]
    if os.path.isdir(os.path.join(project, "Assets")):
        return ["Assets/**/*.po"]
    return []


def load_tables(project, paths):
    tables, read = {}, []
    expanded = []
    for p in paths:  # a path may be a glob (** for any folders)
        full = resolve(project, p)
        expanded += sorted(glob.glob(full, recursive=True)) if any(c in p for c in "*?[") else [full]
    for path in expanded:
        if not os.path.exists(path):
            continue
        if path.endswith(".csv"):
            for loc, keys in read_csv(path).items():
                tables.setdefault(loc, {}).update(keys)
        elif path.endswith(".po"):
            loc, keys = read_po(path)
            tables.setdefault(loc, {}).update(keys)
        else:
            continue
        read.append(os.path.relpath(path, project).replace("\\", "/"))
    return tables, read


def source_files(project, scan, skip):
    out = []
    skip_abs = [os.path.normpath(resolve(project, s)) for s in skip]
    for root in scan:
        for d, dirs, files in os.walk(resolve(project, root)):
            dirs[:] = sorted(x for x in dirs if not x.startswith(".") and os.path.normpath(os.path.join(d, x)) not in skip_abs)
            out += [os.path.join(d, f) for f in sorted(files) if f.endswith((".tscn", ".gd"))]
    return out


def unescape(s):
    return s.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")


def scene_texts(text):
    """(node, type, prop, value) for every text property in a .tscn."""
    headers = [(m.start(), m.group(1), m.group(2) or "") for m in NODE_HEADER.finditer(text)]
    out = []
    for m in re.finditer(r'^(%s) = "((?:[^"\\]|\\.)*)"' % "|".join(TEXT_PROPS), text, re.M | re.S):
        node, typ = "", ""
        for start, n, t in headers:
            if start > m.start():
                break
            node, typ = n, t
        out.append((node, typ, m.group(1), unescape(m.group(2))))
    return out


def placeholders(s):
    return sorted(PLACEHOLDER.findall(s))


def run(project, config):
    found, lines = [], []
    key_re = re.compile(config.get("key_pattern", r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$"))
    ignore = set(config.get("ignore_text", []))
    paths = config.get("translations") or default_translations(project)
    tables, read = load_tables(project, paths)
    used, hardcoded, files = {}, [], source_files(project, config.get("scan", ["res://"]), config.get("skip", ["res://addons"]))
    for path in files:
        rel = "res://" + os.path.relpath(path, project).replace("\\", "/")
        text = open(path, encoding="utf-8", errors="replace").read()
        if path.endswith(".tscn"):
            for node, typ, prop, value in scene_texts(text):
                if key_re.match(value):
                    used.setdefault(value, rel)
                elif re.search(r"[A-Za-z]{2}", value) and value not in ignore and (not typ or TEXT_NODES.search(typ)):
                    hardcoded.append((rel, node, value))
        else:
            for k in TR_CALL.findall(text):
                used.setdefault(k, rel)
            for code in text.splitlines():
                if code.lstrip().startswith("#"):
                    continue
                for s in STRING.findall(code):
                    if key_re.match(s):
                        used.setdefault(s, rel)
    count = len(files)
    if not tables:
        found.append(finding("l10n_none", "note", "", "no translation files%s: the game has one language; %d text(s) in scenes would need keys to translate" % (
            " (%s not found)" % ", ".join(paths) if paths else "", len(hardcoded))))
        lines.append("no translations; looked at %d scene(s) and script(s)" % count)
        return {"count": count, "findings": found, "lines": lines, "looked_at": "Looked at %d file(s), no translations." % count}
    locales = list(tables)
    source = config.get("source") or ("en" if "en" in tables else locales[0])
    src = tables.get(source, {})
    all_keys = sorted(set().union(*[set(t) for t in tables.values()]))
    growth = float(config.get("max_growth", 1.6))
    for loc in locales:
        if loc == source:
            continue
        t = tables[loc]
        missing = [k for k in all_keys if not t.get(k, "").strip()]
        if missing:
            found.append(finding("l10n_missing", "fail", "writing", "%s: %d key(s) untranslated: %s" % (loc, len(missing), ", ".join(missing[:8]) + (" ..." if len(missing) > 8 else ""))))
        for k in all_keys:
            a, b = src.get(k, ""), t.get(k, "")
            if not a or not b:
                continue
            if placeholders(a) != placeholders(b):
                found.append(finding("l10n_placeholders", "fail", "writing", "%s %s: placeholders %s, the %s text has %s" % (loc, k, placeholders(b), source, placeholders(a)), k))
            # Short words grow a lot in proportion ("Play", "Spielen"): it takes 10 more characters too.
            if len(b) > len(a) * growth and len(b) - len(a) >= int(config.get("min_extra_chars", 10)):
                found.append(finding("l10n_long", "warn", "writing", "%s %s is %.1fx the %s text (%d vs %d characters): check it fits (gv.sh ui with pseudo-localisation)" % (loc, k, len(b) / len(a), source, len(b), len(a)), k))
        lines.append("%-6s %d of %d key(s) translated" % (loc, len(all_keys) - len(missing), len(all_keys)))
    for k, where in sorted(used.items()):
        if k not in all_keys and (k in [m for m in TR_CALL.findall(open(resolve(project, where), encoding="utf-8", errors="replace").read())] or where.endswith(".tscn")):
            found.append(finding("l10n_unknown_key", "fail", "writing", "%s uses %s, which no translation has: players see the key" % (where, k), k))
    unused = [k for k in all_keys if k not in used]
    if unused:
        found.append(finding("l10n_unused", "note", "writing", "%d key(s) not found in scenes or scripts (built in code?): %s" % (len(unused), ", ".join(unused[:8]) + (" ..." if len(unused) > 8 else ""))))
    for rel, node, value in hardcoded[:20]:
        found.append(finding("l10n_hardcoded", "warn", "code", "%s %s shows \"%s\", not a translation key: it stays in one language" % (rel, node, value[:60]), node))
    if len(hardcoded) > 20:
        found.append(finding("l10n_hardcoded", "warn", "code", "%d more text(s) that aren't keys, in the report" % (len(hardcoded) - 20)))
    lines.insert(0, "source %s, %d key(s), locales %s, from %s" % (source, len(all_keys), ", ".join(locales), ", ".join(read)))
    count += len(all_keys)
    return {"count": count, "findings": found, "lines": lines, "data": {"locales": locales, "keys": len(all_keys), "hardcoded": hardcoded},
            "looked_at": "Looked at %d key(s) in %d locale(s) and %d scene(s) and script(s)." % (len(all_keys), len(locales), len(files))}


def main(argv):
    if not argv:
        print("usage: l10n.py PROJECT [CONFIG.json] [--out FILE.md]", file=sys.stderr)
        return 2
    project = argv[0]
    rest = [a for i, a in enumerate(argv[1:]) if not a.startswith("--") and (i == 0 or argv[i] != "--out")]
    out = resolve(project, argv[argv.index("--out") + 1]) if "--out" in argv else os.path.join(project, "reports", "gv", "l10n.md")
    config = {}
    if rest:
        try:
            config = json.load(open(resolve(project, rest[0]), encoding="utf-8"))
        except (OSError, ValueError) as e:
            print("  can't read %s: %s" % (rest[0], e), file=sys.stderr)
            print("L10N NOT RUN")
            return 2
    return finish("l10n", run(project, config), config, out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
