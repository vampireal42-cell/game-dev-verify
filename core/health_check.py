"""The health check for Unity and Unreal (Godot's is health/ in the addon): what the load check can't see, read
from the project's files.

Unity
  connection   a UnityEvent saved in a scene or prefab calls a method its script no longer has, or calls on
               an object that's gone (it fails only when the event fires)                                 FAIL
  node_path    GameObject.Find / transform.Find("...") names an object no scene or prefab has            WARN
  dead_file    a script, prefab, material, sound, animation or data asset nothing refers to             NOTE
Unreal
  redirector   a redirector left by a rename or move: references go through it until they're fixed up  WARN
  dead_file    an asset nothing refers to (no map, asset, config or code names it)                       NOTE
Both
  owners       with --changed REF --owner NAME: files changed outside NAME's folders                     FAIL
Config (verify/health.json, all optional): {"skip": ["Assets/ThirdParty"], "entry": ["Assets/Tests/**"],
  "owners": {"player": ["Assets/Player/**"], "shared": ["docs/**"]}}.
"""
import fnmatch
import glob
import os
import re
import subprocess

import report as core_report

F = core_report.finding


def read(path, binary=False):
    try:
        with open(path, "rb" if binary else "r", **({} if binary else {"encoding": "utf-8", "errors": "replace"})) as fh:
            return fh.read()
    except OSError:
        return b"" if binary else ""


def rel(project, path):
    return os.path.relpath(path, project).replace(os.sep, "/")


def matches(path, patterns):
    return any(fnmatch.fnmatch(path, p) or path.startswith(p.rstrip("*").rstrip("/") + "/") for p in patterns)


def owners(project, config, ref, owner):
    found = []
    table = config.get("owners", {})
    if owner not in table:
        return [F("owners", "fail", "", "no owner '%s' in the config (have: %s)" % (owner, ", ".join(table)))], 0
    changed = []
    for cmd in (["diff", "--name-only", ref], ["ls-files", "--others", "--exclude-standard"]):
        r = subprocess.run(["git", "-C", project] + cmd, capture_output=True, text=True)
        if r.returncode != 0:
            return [F("owners", "fail", "", "git %s failed: %s" % (" ".join(cmd), r.stderr.strip()))], 0
        changed += [l.strip() for l in r.stdout.splitlines() if l.strip()]
    mine, shared = table[owner], table.get("shared", [])
    for path in changed:
        if matches(path, mine) or matches(path, shared):
            continue
        other = next((n for n, pats in table.items() if n not in (owner, "shared") and matches(path, pats)), "")
        found.append(F("owners", "fail", owner, "%s changed outside %s's folders%s" % (path, owner, (" (owned by %s)" % other) if other else ""), path))
    return found, len(changed)


# ---------------------------------------------------------------- Unity

YAML_EXT = (".unity", ".prefab", ".asset", ".mat", ".controller", ".overrideController", ".anim", ".mask", ".playable",
            ".signal", ".mixer", ".guiskin", ".fontsettings", ".lighting", ".spriteatlas", ".terrainlayer", ".physicMaterial")
DEAD_EXT = (".cs", ".prefab", ".mat", ".wav", ".ogg", ".mp3", ".controller", ".anim", ".asset")


def unity(project, config, ref=None, owner=None):
    skip = [s.rstrip("/") for s in config.get("skip", [])]
    entry = config.get("entry", [])
    assets = os.path.join(project, "Assets")
    files = [f for f in glob.glob(os.path.join(assets, "**", "*"), recursive=True)
             if os.path.isfile(f) and not f.endswith(".meta") and not any(rel(project, f).startswith(s) for s in skip)]
    guid_of = {}
    for f in files:
        m = re.search(r"^guid:\s*(\w+)", read(f + ".meta"), re.M)
        if m:
            guid_of[f] = m.group(1)
    yaml = {f: read(f) for f in files if f.endswith(YAML_EXT)}
    scripts = {f: read(f) for f in files if f.endswith(".cs")}
    found, connections, paths = [], 0, 0
    methods = {}  # class name -> set of method and property names declared in it
    for f, code in scripts.items():
        for cls in re.finditer(r"\bclass\s+(\w+)", code):
            methods.setdefault(cls.group(1), set()).update(re.findall(r"\b(\w+)\s*\(", code))
            methods[cls.group(1)].update(re.findall(r"\b(?:public|private|protected|internal)\s+[\w<>\[\],. ]+\s+(\w+)\s*\{", code))
    names = set()
    for f, text in yaml.items():
        names.update(n.strip() for n in re.findall(r"^\s*m_Name: ([^\n]*)$", text, re.M))
    for f, text in yaml.items():
        for call in re.finditer(r"- m_Target: \{fileID: (\d+)[^}]*\}\s*\n\s*m_TargetAssemblyTypeName: ([^\n]*)\n\s*m_MethodName: ([^\n]*)", text):
            target, type_name, method = call.group(1), call.group(2).strip(), call.group(3).strip()
            if not method:
                continue
            connections += 1
            cls = type_name.split(",")[0].split(".")[-1].strip()
            where = rel(project, f)
            if target == "0":
                found.append(F("connection", "fail", "code", "%s: a UnityEvent calls %s.%s on an object that's gone (no target)"
                               % (where, cls, method), where))
            elif cls in methods and method not in methods[cls]:
                found.append(F("connection", "fail", "code", "%s: a UnityEvent calls %s.%s, which %s no longer has (renamed or "
                               "deleted): nothing happens when it fires" % (where, cls, method, cls), where))
    for f, code in scripts.items():
        for m in re.finditer(r"(?:GameObject\.Find|\.Find|transform\.Find)\(\s*\"([^\"]+)\"", code):
            paths += 1
            last = m.group(1).split("/")[-1]
            if last not in names:
                line = code[:m.start()].count("\n") + 1
                found.append(F("node_path", "warn", "code", "%s:%d finds \"%s\", which no scene or prefab has (renamed or moved?)"
                               % (rel(project, f), line, m.group(1)), rel(project, f)))
    referenced = "\n".join(yaml.values()) + "\n" + read(os.path.join(project, "ProjectSettings", "EditorBuildSettings.asset"))
    all_code = "\n".join(scripts.values())
    dead = 0
    for f in files:
        r = rel(project, f)
        if not f.endswith(DEAD_EXT) or matches(r, entry) or any(x in "/" + r for x in ("/Resources/", "/StreamingAssets/", "/Editor/", "/Tests/")):
            continue
        guid = guid_of.get(f)
        if guid and guid in referenced:
            continue
        if f.endswith(".cs"):
            classes = re.findall(r"\bclass\s+(\w+)", scripts.get(f, ""))
            others = all_code.replace(scripts.get(f, ""), "")
            if any(re.search(r"\b%s\b" % c, others) or ("m_TargetAssemblyTypeName: %s," % c) in referenced for c in classes) or not classes:
                continue
        dead += 1
        found.append(F("dead_file", "note", "content", "%s: nothing refers to it (no scene, prefab, asset or script)" % r, r))
    looked = len(yaml) + len(scripts)
    changed = 0
    if ref and owner:
        more, changed = owners(project, config, ref, owner)
        found += more
    lines = ["%d scene/prefab/asset file(s), %d script(s), %d UnityEvent call(s), %d Find(...) path(s), %d unused file(s)%s"
             % (len(yaml), len(scripts), connections, paths, dead, (", %d changed file(s)" % changed) if ref else "")]
    return {"count": looked, "findings": found, "lines": lines,
            "looked_at": "Looked at %d file(s): UnityEvent calls, Find paths, unused files." % looked}


# ---------------------------------------------------------------- Unreal

GAME_PATH = re.compile(rb"/Game/[^\x00-\x20.:'\",)\]]+")


def unreal(project, config, ref=None, owner=None):
    content = os.path.join(project, "Content")
    entry = config.get("entry", [])
    skip = [s.rstrip("/") for s in config.get("skip", [])]
    files = [f for f in glob.glob(os.path.join(content, "**", "*.u*"), recursive=True)
             if f.endswith((".uasset", ".umap")) and not any(rel(project, f).startswith(s) for s in skip)
             and "Developers" not in f.split(os.sep) and "Collections" not in f.split(os.sep)]
    package = {f: "/Game/" + rel(content, f).rsplit(".", 1)[0] for f in files}
    found, dead, redirectors = [], 0, 0
    used = set()  # every /Game/ path some other file names, read once: a real project has gigabytes of content
    for f in glob.glob(os.path.join(project, "Config", "*.ini")) + glob.glob(os.path.join(project, "Source", "**", "*.*"), recursive=True):
        used.update(GAME_PATH.findall(read(f, binary=True)))
    for f in files:
        blob = read(f, binary=True)
        used.update(set(GAME_PATH.findall(blob)) - {package[f].encode("latin-1", "replace")})
        if b"\x00ObjectRedirector\x00" in blob[:65536]:
            redirectors += 1
            found.append(F("redirector", "warn", "content", "%s is a redirector left by a rename or move: right-click its folder > "
                           "Fix Up Redirectors" % package[f], package[f]))
    for f, name in package.items():
        # A placed actor's own file (One File Per Actor, World Partition) is found by its folder: nothing names it.
        if f.endswith(".umap") or name.endswith("_BuiltData") or "/__External" in name or matches(rel(project, f), entry):
            continue
        if name.encode("latin-1", "replace") in used:
            continue
        dead += 1
        found.append(F("dead_file", "note", "content", "%s: nothing refers to it (no map, asset, config or code)" % name, name))
    changed = 0
    if ref and owner:
        more, changed = owners(project, config, ref, owner)
        found += more
    lines = ["%d asset(s) and map(s), %d redirector(s), %d unused%s" % (len(files), redirectors, dead,
                                                                        (", %d changed file(s)" % changed) if ref else "")]
    return {"count": len(files), "findings": found, "lines": lines,
            "looked_at": "Looked at %d asset(s): redirectors, unused assets (Unreal has no string node paths to check)." % len(files)}


def main(project, engine, args):
    import json
    config_path = args[0] if args and not args[0].startswith("-") else None
    config = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    ref = args[args.index("--changed") + 1] if "--changed" in args else None
    owner = args[args.index("--owner") + 1] if "--owner" in args else None
    res = (unity if engine == "unity" else unreal)(project, config, ref, owner)
    return core_report.finish("health", res, config, os.path.join(project, "reports", "gv", "health.md"))
