"""The export check for Unity and Unreal (Godot's is export/ in the addon): what a build would drop or break,
read from the project's files and code, with no editor start.

Unity
  export_no_scenes        no enabled scene in the build list: the build has nothing to open             FAIL
  export_scene_missing    a scene in the build list doesn't exist                                      FAIL
  export_scene_not_in_build  code loads a scene by name that isn't in the build (Unity throws then)     FAIL
  export_resource_missing    Resources.Load of a path no Resources folder has (null at run time)       FAIL
  export_data_missing     code reads a StreamingAssets file that isn't there                           FAIL
  export_editor_code      a game script uses UnityEditor outside #if UNITY_EDITOR: it compiles in the
                          editor and breaks the build                                                  FAIL
Unreal
  export_no_default_map   GameDefaultMap isn't set, or names a map that doesn't exist                  FAIL
  export_map_missing      a map in the cook list (MapsToCook) doesn't exist                            FAIL
  export_map_not_cooked   the default or transition map is left out of a cook list that names maps     FAIL
  export_data_left        a data file in Content/ (json, csv, txt...) isn't staged: it won't ship      FAIL
  export_editor_module    a game module depends on an editor module: the build fails                   FAIL
Config (verify/export.json, all optional): {"skip": ["Assets/ThirdParty"], "fail_on": "fail"}.
"""
import glob
import os
import re

import report as core_report

F = core_report.finding
DATA_EXT = (".json", ".txt", ".csv", ".cfg", ".ini", ".xml", ".yaml", ".yml", ".db", ".dat", ".bin")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def rel(project, path):
    return os.path.relpath(path, project).replace(os.sep, "/")


def strip_comments(code):
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    return re.sub(r"//[^\n]*", "", code)


def unity(project, config):
    skip = [s.rstrip("/") for s in config.get("skip", [])]
    found, lines = [], []
    build = read(os.path.join(project, "ProjectSettings", "EditorBuildSettings.asset"))
    listed = re.findall(r"enabled: (\d)\s*\n\s*path: ([^\n]+)", build)
    enabled = [p.strip() for e, p in listed if e == "1"]
    lines.append("build list: %d scene(s), %d enabled" % (len(listed), len(enabled)))
    if not enabled:
        found.append(F("export_no_scenes", "fail", "settings", "no enabled scene in the build list: a build opens nothing of "
                       "the game's (File > Build Profiles > Scene List: add the first scene first)"))
    for e, p in listed:
        if not os.path.isfile(os.path.join(project, p.strip())):
            found.append(F("export_scene_missing", "fail", "settings", "the build list names %s, which doesn't exist" % p.strip(), p.strip()))
    names = {os.path.splitext(os.path.basename(p))[0] for p in enabled} | set(enabled) | {p[:-6] for p in enabled}
    resources = set()
    for folder in glob.glob(os.path.join(project, "Assets", "**", "Resources"), recursive=True):
        for f in glob.glob(os.path.join(folder, "**", "*"), recursive=True):
            if os.path.isfile(f) and not f.endswith(".meta"):
                resources.add(os.path.splitext(os.path.relpath(f, folder).replace(os.sep, "/"))[0])
    streaming = os.path.join(project, "Assets", "StreamingAssets")
    scripts = [f for f in glob.glob(os.path.join(project, "Assets", "**", "*.cs"), recursive=True)
               if not any(rel(project, f).startswith(s) for s in skip)]
    looked = 0
    for f in scripts:
        r = rel(project, f)
        code = strip_comments(read(f))
        looked += 1
        for m in re.finditer(r"SceneManager\.LoadScene(?:Async)?\(\s*\"([^\"]+)\"", code):
            if m.group(1) not in names:
                line = code[:m.start()].count("\n") + 1
                found.append(F("export_scene_not_in_build", "fail", "settings", "%s:%d loads the scene '%s', which isn't in the "
                               "build list: Unity throws there in a build (add it in Build Profiles > Scene List)" % (r, line, m.group(1)), r))
        for m in re.finditer(r"Resources\.Load(?:Async|All)?(?:<[^>]+>)?\(\s*\"([^\"]+)\"", code):
            path = m.group(1)
            if path not in resources and not any(x.startswith(path.rstrip("/") + "/") for x in resources):
                line = code[:m.start()].count("\n") + 1
                found.append(F("export_resource_missing", "fail", "code", "%s:%d loads Resources '%s', which no Resources folder "
                               "has: null at run time" % (r, line, path), r))
        for m in re.finditer(r"streamingAssetsPath\s*,\s*\"([^\"]+)\"|streamingAssetsPath\s*\+\s*\"/?([^\"]+)\"", code):
            name = m.group(1) or m.group(2)
            if name and not os.path.exists(os.path.join(streaming, name)):
                line = code[:m.start()].count("\n") + 1
                found.append(F("export_data_missing", "fail", "code", "%s:%d reads StreamingAssets/%s, which isn't there" % (r, line, name), r))
        editor_only = "/Editor/" in "/" + r or r.split("/")[-2:-1] == ["Editor"]
        asmdef = nearest_asmdef(project, f)
        if asmdef and '"Editor"' in read(asmdef) and "includePlatforms" in read(asmdef):
            editor_only = True
        if not editor_only and re.search(r"^\s*using\s+UnityEditor\b|UnityEditor\.\w", code, re.M):
            guarded = guarded_by_editor_define(read(f))
            if not guarded:
                found.append(F("export_editor_code", "fail", "code", "%s uses UnityEditor outside an Editor folder or #if "
                               "UNITY_EDITOR: it compiles in the editor and breaks the build" % r, r))
    return {"count": looked + len(listed) + 1, "findings": found, "lines": lines,
            "looked_at": "Looked at the build list (%d scene(s)) and %d script(s)." % (len(listed), looked)}


def nearest_asmdef(project, path):
    d = os.path.dirname(path)
    while len(d) >= len(project):
        found = glob.glob(os.path.join(d, "*.asmdef"))
        if found:
            return found[0]
        d = os.path.dirname(d)
    return None


def guarded_by_editor_define(code):
    """True when every use of UnityEditor sits inside #if UNITY_EDITOR ... #endif."""
    depth, guarded_depth = 0, []
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("#if"):
            depth += 1
            if "UNITY_EDITOR" in s and "!UNITY_EDITOR" not in s:
                guarded_depth.append(depth)
        elif s.startswith("#endif"):
            if guarded_depth and guarded_depth[-1] == depth:
                guarded_depth.pop()
            depth -= 1
        elif ("UnityEditor" in s) and not s.startswith("//") and not guarded_depth:
            return False
    return True


def ini_values(text, section, key):
    """Every value of KEY (also +KEY=) in [SECTION] of an Unreal .ini."""
    out, inside = [], False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            inside = s == "[%s]" % section
            continue
        if inside:
            m = re.match(r"^[+]?%s=(.*)$" % re.escape(key), s)
            if m:
                out.append(m.group(1).strip())
    return out


def map_file(project, ref):
    """/Game/Maps/L_A.L_A or (FilePath="/Game/Maps/L_A") -> the .umap path."""
    m = re.search(r"(/Game/[^\".)]+)", ref)
    if not m:
        return None
    return os.path.join(project, "Content", m.group(1)[len("/Game/"):].replace("/", os.sep) + ".umap")


def unreal(project, config):
    found, lines = [], []
    engine = read(os.path.join(project, "Config", "DefaultEngine.ini"))
    game = read(os.path.join(project, "Config", "DefaultGame.ini"))
    default = ini_values(engine, "/Script/EngineSettings.GameMapsSettings", "GameDefaultMap")
    transition = ini_values(engine, "/Script/EngineSettings.GameMapsSettings", "TransitionMap")
    if not default or not default[0]:
        found.append(F("export_no_default_map", "fail", "settings", "no Game Default Map (Project Settings > Maps & Modes): the "
                       "packaged game opens an empty world"))
    elif not os.path.isfile(map_file(project, default[0]) or ""):
        found.append(F("export_no_default_map", "fail", "settings", "the Game Default Map %s doesn't exist" % default[0]))
    cook = ini_values(game, "/Script/UnrealEd.ProjectPackagingSettings", "MapsToCook")
    lines.append("maps to cook: %s" % (", ".join(cook) if cook else "every map (no list)"))
    cooked = set()
    for entry in cook:
        path = map_file(project, entry)
        if path:
            cooked.add(os.path.normcase(path))
            if not os.path.isfile(path):
                found.append(F("export_map_missing", "fail", "settings", "the cook list names %s, which doesn't exist" % entry))
    if cooked:
        for label, refs in (("Game Default Map", default), ("Transition Map", transition)):
            for ref in refs:
                path = map_file(project, ref)
                if path and os.path.normcase(path) not in cooked:
                    found.append(F("export_map_not_cooked", "fail", "settings", "the %s %s isn't in the cook list (Project Settings > "
                                   "Packaging > List of maps to include): the packaged game can't open it" % (label, ref)))
    staged = [v for key in ("DirectoriesToAlwaysStageAsUFS", "DirectoriesToAlwaysStageAsNonUFS")
              for v in ini_values(game, "/Script/UnrealEd.ProjectPackagingSettings", key)]
    staged_dirs = [re.search(r'Path="([^"]+)"', s).group(1).strip("/") for s in staged if re.search(r'Path="([^"]+)"', s)]
    content = os.path.join(project, "Content")
    data = [f for f in glob.glob(os.path.join(content, "**", "*"), recursive=True)
            if os.path.isfile(f) and f.lower().endswith(DATA_EXT) and "Collections" not in f.split(os.sep) and "Developers" not in f.split(os.sep)]
    for f in data:
        r = rel(content, f)
        if not any(r == d or r.startswith(d + "/") for d in staged_dirs):
            found.append(F("export_data_left", "fail", "settings", "Content/%s isn't an asset and isn't staged: it won't be in the "
                           "packaged game (Project Settings > Packaging > Additional Non-Asset Directories to Package)" % r, "Content/" + r))
    modules = 0
    for f in glob.glob(os.path.join(project, "Source", "**", "*.Build.cs"), recursive=True):
        modules += 1
        text = strip_comments(read(f))
        name = os.path.basename(f)[:-len(".Build.cs")]
        if name.endswith("Editor"):
            continue
        for dep in re.findall(r"\"(UnrealEd|EditorStyle|EditorFramework|LevelEditor|Kismet|BlueprintGraph|PropertyEditor|ToolMenus)\"", text):
            if not re.search(r"bBuildEditor|Target\.Type\s*==\s*TargetType\.Editor", text):
                found.append(F("export_editor_module", "fail", "code", "the game module %s depends on the editor module %s: the "
                               "packaged build fails (move that code to an Editor module, or add it only when Target.bBuildEditor)"
                               % (name, dep), rel(project, f)))
    lines.append("%d data file(s) in Content, %d staged folder(s), %d C++ module(s)" % (len(data), len(staged_dirs), modules))
    return {"count": 1 + len(cook) + len(data) + modules, "findings": found, "lines": lines,
            "looked_at": "Looked at the maps settings, the cook list, %d data file(s) in Content and %d module(s)." % (len(data), modules)}


def main(project, engine, config_path=None):
    import json
    config = json.load(open(os.path.join(project, config_path), encoding="utf-8")) if config_path else {}
    res = unity(project, config) if engine == "unity" else unreal(project, config)
    return core_report.finish("export", res, config, os.path.join(project, "reports", "gv", "export.md"))
