"""Every engine's suite in one go, for a nightly run on this machine (Windows Task Scheduler, cron, or the engines
GitHub workflow on a self-hosted runner):

    python bin/nightly.py [--skip-godot] [--skip-unity] [--skip-unreal]

Runs the repo's own tests, then each engine's planted-bug demo (every check must find exactly what
tests/planted/<engine>.json lists) and its example tests, each under a time limit (GV_TIMEOUT per check, and
NIGHTLY_TIMEOUT for each step, default 3 hours). Writes reports/nightly/<date>.md with what passed and the tail of
what failed. An engine whose editor isn't installed is skipped, and the report says so. Exit 0 when everything
that ran passed, 1 otherwise.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def find_bash():
    """Git's bash. On Windows a plain "bash" starts WSL's when that's installed: another system, without this Godot."""
    if sys.platform != "win32":
        return "bash"
    git = shutil.which("git")
    folder = os.path.dirname(os.path.realpath(git)) if git else ""
    for up in ("..", os.path.join("..", "..")):  # Git/cmd/git.exe, or Git/mingw64/bin/git.exe
        found = os.path.normpath(os.path.join(folder, up, "bin", "bash.exe"))
        if git and os.path.isfile(found):
            return found
    return "Git's bash.exe (not found)"


def steps(args):
    out, bash = [], find_bash()
    if "--skip-godot" not in args:
        out += [("godot: self-check", [bash, "bin/gv.sh", "check"]), ("godot: planted bugs", [bash, "bin/gv.sh", "demo"])]
    if "--skip-unity" not in args:
        out += [("unity: planted bugs", [PY, "bin/gv-unity.py", "demo"]), ("unity: example tests", [PY, "tests/unity/test_example.py"])]
    if "--skip-unreal" not in args:
        out += [("unreal: planted bugs", [PY, "bin/gv-unreal.py", "demo"]), ("unreal: example tests", [PY, "tests/unreal/test_example.py"])]
    out.insert(0, ("core tests", [PY, "-c", "import glob, subprocess, sys; sys.exit(max([subprocess.call([sys.executable, f]) for f in sorted(glob.glob('tests/core/test_*.py'))] or [0]))"]))
    return out


def last_results(folder, today):
    """(date, {step: verdict}) from the newest report before today's."""
    days = sorted(f[:-3] for f in os.listdir(folder) if re.fullmatch(r"\d{4}-\d\d-\d\d\.md", f) and f[:-3] < today)
    if not days:
        return "", {}
    with open(os.path.join(folder, days[-1] + ".md"), encoding="utf-8") as fh:
        return days[-1], dict(re.findall(r"^\| ([^|]+?) \| (passed|FAILED|skipped) \|", fh.read(), re.M))


def changes(before, now):
    """One line per step whose result isn't last time's."""
    return ["- %s: %s, was %s" % (name, verdict, before[name]) for name, verdict in now.items() if name in before and before[name] != verdict]


def main(args):
    limit = float(os.environ.get("NIGHTLY_TIMEOUT", 3 * 3600))
    os.environ.setdefault("GV_TIMEOUT", "1500")
    day = datetime.datetime.now().strftime("%Y-%m-%d")
    folder = os.path.join(HERE, "reports", "nightly")
    os.makedirs(folder, exist_ok=True)
    rows, tails, failed, now = [], [], False, {}
    for name, cmd in steps(args):
        started = time.time()
        try:
            res = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit)
            code, text = res.returncode, res.stdout + res.stderr
        except subprocess.TimeoutExpired as e:
            code, text = 124, "%s\nSTOPPED after %.0f s (NIGHTLY_TIMEOUT)" % ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), limit)
        except FileNotFoundError as e:
            code, text = 2, str(e)
        skipped = code == 2 and ("not found" in text.lower() or "no unity" in text.lower() or "no unreal" in text.lower())
        verdict = "skipped" if skipped else "passed" if code == 0 else "FAILED"
        failed = failed or verdict == "FAILED"
        now[name] = verdict
        rows.append("| %s | %s | %.0f s |" % (name, verdict, time.time() - started))
        print("%-24s %s" % (name, verdict), flush=True)
        if verdict != "passed":
            tails.append("## %s (exit %d)\n\n```\n%s\n```\n" % (name, code, "\n".join(text.strip().splitlines()[-40:])))
    since, before = last_results(folder, day)
    changed = changes(before, now)
    news = "Changed since %s:\n\n%s\n\n" % (since, "\n".join(changed)) if changed else "Nothing changed since %s.\n\n" % since if since else ""
    report = "# Nightly %s\n\n%s| Step | Result | Time |\n|---|---|---|\n%s\n\n%s" % (day, news, "\n".join(rows), "\n".join(tails))
    path = os.path.join(folder, "%s.md" % day)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(report)
    print("report: %s" % path)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
