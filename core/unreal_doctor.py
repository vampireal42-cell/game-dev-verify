"""gv-unreal doctor: what this machine and project need before any Unreal check can run, each problem with its fix.

Starts no editor and changes nothing, so it takes a second. Looks at the engine, the plugins, the C++ tools (Visual
Studio, MSVC, the Windows SDK), the project's own build settings, and the space left on the disk.
Exit 0: ready (warnings allowed). Exit 1: something here will stop the checks.
"""
import glob
import json
import os
import re
import shutil
import subprocess

GB = 1024 ** 3
VS_MAJOR = {"2022": 17, "2026": 18}


def number(version):
    return tuple(int(x) for x in re.findall(r"\d+", version))


def within(version, ranges):
    """Whether a version is inside one of Epic's "low-high" ranges, or not below a lone "low"."""
    for span in ranges:
        low, _, high = span.partition("-")
        if number(low) <= number(version) and (not high or number(version) <= number(high)):
            return True
    return False


def read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def sdk_rules(root):
    """Epic's own list of compiler and Windows SDK versions for this engine. Its keys starting with // are comments."""
    try:
        return json.loads(read(os.path.join(root, "Engine", "Config", "Windows", "Windows_SDK.json")))
    except ValueError:
        return {}


def visual_studios():
    """[{"name", "major", "toolsets": [MSVC versions]}] from Visual Studio's own locator."""
    where = os.path.join(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    try:
        out = subprocess.run([where, "-all", "-products", "*", "-format", "json", "-utf8"], capture_output=True, timeout=30).stdout
        listed = json.loads(out.decode("utf-8", "replace") or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    return [{"name": v.get("displayName", "Visual Studio"), "major": number(v.get("installationVersion", "0"))[0],
             "toolsets": sorted((os.path.basename(d) for d in glob.glob(os.path.join(v.get("installationPath", ""), "VC", "Tools", "MSVC", "*"))), key=number)}
            for v in listed]


def windows_sdks():
    root = os.path.join(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"), "Windows Kits", "10", "Include")
    return sorted((os.path.basename(d) for d in glob.glob(os.path.join(root, "10.*")) if os.path.isdir(os.path.join(d, "um"))), key=number)


def facts(project, uproject, editor, note, plugin, target):
    """Everything judge() decides on, read from this machine."""
    try:
        described = json.loads(read(uproject) or "{}")
    except ValueError:
        described = None
    root = os.path.normpath(editor).split(os.sep + "Engine" + os.sep)[0] if editor else ""
    out = {"project": bool(uproject), "described": described, "editor": editor, "note": note, "plugin": bool(plugin),
           "windows": os.name == "nt", "target": target, "free": shutil.disk_usage(project).free}
    if target:
        built = glob.glob(os.path.join(project, "Binaries", "Win64", "UnrealEditor-*.dll"))
        out.update(vs=visual_studios(), sdks=windows_sdks(), rules=sdk_rules(root), built=bool(built),
                   ini=read(os.path.join(project, "Config", "DefaultEngine.ini")),
                   targets={os.path.basename(f): read(f) for f in sorted(glob.glob(os.path.join(project, "Source", "*.Target.cs")))})
    return out


def judge(f):
    """[(level, what, fix)]: level is ok, warn or fail."""
    rows = []

    def row(level, what, fix=""):
        rows.append((level, what, fix))

    if not f["project"]:
        row("fail", "no .uproject here or above", "run it in an Unreal project, or pass --project DIR")
        return rows
    if f["described"] is None:
        row("fail", "the .uproject isn't valid JSON", "fix it, or restore it from git")
    if not f["editor"]:
        row("fail", "no Unreal editor found", "install one with the Epic Games Launcher, or set UNREAL to UnrealEditor-Cmd.exe")
    elif not os.path.exists(f["editor"]):
        row("fail", "UNREAL points to %s, which doesn't exist" % f["editor"], "set it to UnrealEditor-Cmd.exe, or clear it")
    elif f["note"]:
        row("warn", f["note"], "commit or copy the project first: a newer engine can save assets an older one can't open")
    else:
        row("ok", "Unreal: %s" % f["editor"])
    on = {p.get("Name"): p.get("Enabled") for p in (f["described"] or {}).get("Plugins", [])}
    if not f["plugin"]:
        row("fail", "the GameDevVerify plugin isn't in the project", "gv-unreal install PROJECT")
    elif not on.get("PythonScriptPlugin"):
        row("fail", "the Python Editor Script Plugin isn't enabled", "gv-unreal install PROJECT turns it on")
    else:
        row("ok", "the GameDevVerify and Python plugins are in the project")
    free = f["free"] / GB
    if free < 2:
        row("fail", "%.1f GB free on the project's disk" % free, "free some space: Unreal stops, or saves broken files, when a disk is full")
    elif free < 15:
        row("warn", "%.1f GB free on the project's disk" % free, "a first C++ build or packaged build can need more: free some space first")
    else:
        row("ok", "%.0f GB free on the project's disk" % free)
    if not f["target"]:
        row("ok", "no C++ in the project, so no compiler is needed")
        return rows
    if not f["windows"]:
        row("warn", "the C++ tools weren't looked at", "this part only knows Windows")
        return rows
    _cpp(f, row)
    return rows


def _cpp(f, row):
    rules = f["rules"]
    found = [(v, t) for v in f["vs"] for t in v["toolsets"]]
    workload = "in the Visual Studio Installer, add the \"Game development with C++\" workload"
    if not f["vs"]:
        row("fail", "Visual Studio isn't installed, and the project has C++", "install Visual Studio Community (free); " + workload)
    elif not found:
        row("fail", "%s has no C++ compiler" % f["vs"][0]["name"], workload)
    else:
        lowest = rules.get("MinimumVisualCppVersion", "0")
        usable = [(v, t) for v, t in found if number(t) >= number(lowest) and not within(t, rules.get("BannedVisualCppVersions", []))]
        if not usable:
            row("fail", "this engine refuses the installed compiler (MSVC %s)" % ", ".join(t for _, t in found),
                "in the Visual Studio Installer, add one in %s" % " or ".join(rules.get("PreferredVisualCppVersions", ["the range Epic lists"])))
        else:
            best = [x for x in usable if within(x[1], rules.get("PreferredVisualCppVersions", []))]
            v, t = (best or usable)[-1]
            row("ok", "%s, MSVC %s%s" % (v["name"], t, "" if best else " (not the version Epic tests with, but allowed)"))
    pin = re.findall(r"^\s*Compiler\s*=\s*VisualStudio(\d+)", f["ini"], re.M)
    if pin and f["vs"] and pin[-1] in VS_MAJOR and VS_MAJOR[pin[-1]] not in [v["major"] for v in f["vs"]]:
        have = {n: y for y, n in VS_MAJOR.items()}.get(f["vs"][-1]["major"])
        row("fail", "the project asks for Visual Studio %s, which isn't installed (%s is)" % (pin[-1], f["vs"][-1]["name"]),
            "install it, or set Compiler=%s in Config/DefaultEngine.ini" % ("VisualStudio" + have if have else "Default"))
    lowest = rules.get("MinVersion", "0")
    good = [s for s in f["sdks"] if number(lowest) <= number(s) <= number(rules.get("MaxVersion", "99"))]
    if good:
        row("ok", "Windows SDK %s" % good[-1])
    else:
        row("fail", "no Windows SDK this engine accepts%s" % (" (found %s)" % ", ".join(f["sdks"]) if f["sdks"] else ""),
            workload + ", which includes SDK %s" % rules.get("MainVersion", ""))
    # Only a problem once the engine has moved on, and only the build itself can say for certain.
    old = sorted(name for name, text in f["targets"].items() if re.search(r"BuildSettingsVersion\.V\d|EngineIncludeOrderVersion\.Unreal\d", text))
    if old and f["note"]:
        row("warn", "%s: build settings fixed to an older engine" % ", ".join(old),
            "if the build says it \"modifies the values of properties\", use BuildSettingsVersion.Latest and EngineIncludeOrderVersion.Latest")
    row("ok" if f["built"] else "warn", "the project's C++ is built" if f["built"] else "the project's C++ isn't built yet",
        "" if f["built"] else "the first check builds it, which takes several minutes")


def main(project, uproject, editor, note, plugin, target):
    rows = judge(facts(project, uproject, editor, note, plugin, target))
    for level, what, fix in rows:
        print("  [%s] %s" % (level, what))
        if fix:
            print("         %s" % fix)
    bad = sum(r[0] == "fail" for r in rows)
    print("DOCTOR %s" % ("FAILED: %d thing(s) to fix first" % bad if bad else "PASSED: the checks can run here"))
    return 1 if bad else 0
