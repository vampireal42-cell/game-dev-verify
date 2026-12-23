"""Whether a built player still is the game: a fingerprint of everything it was built from and of what the build made.

Contents are compared, never times: a deleted, renamed or reverted file, another branch, or a copy that kept its date
all change the game without making anything newer. Reading every file takes seconds where a build takes minutes, and a
player that isn't the game would pass or fail for the wrong reasons.
"""
import concurrent.futures
import hashlib
import json
import os

SCHEMA = 1  # raise it when a build made the old way must not be used any more
NOISE = {".DS_Store", "Thumbs.db", "desktop.ini"}


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ignored(folder, name):
    """Folders Unity never imports: Samples~ and the like, and version control's own. StreamingAssets ship as they are."""
    return name in (".git", ".svn", "__pycache__") or (name.endswith("~") and "StreamingAssets" not in folder.replace("\\", "/").split("/"))


def files_in(root):
    """{path relative to ROOT, with /: full path}. ROOT may be one file."""
    if os.path.isfile(root):
        return {os.path.basename(root): root}
    found, been = {}, set()
    for folder, dirs, names in os.walk(root, followlinks=True):
        real = os.path.realpath(folder)
        if real in been:  # a link back up
            dirs[:] = []
            continue
        been.add(real)
        dirs[:] = [d for d in dirs if not ignored(folder, d)]
        for n in names:
            if n not in NOISE:
                full = os.path.join(folder, n)
                found[os.path.relpath(full, root).replace(os.sep, "/")] = full
    return found


def hashes(root):
    """{relative path: content hash}, or None when something can't be read: then nothing is known about it."""
    found = files_in(root)
    try:
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            return dict(zip(found, pool.map(file_hash, found.values())))
    except OSError:
        return None


def digest(root):
    """One hash for the names and contents of everything in ROOT. None when it can't be read."""
    found = hashes(root)
    return None if found is None else hashlib.sha256(json.dumps(sorted(found.items())).encode("utf-8")).hexdigest()


def local_packages(project):
    """{name: path} of the packages Unity's manifest takes from this PC ("file:../../thing"), outside the project."""
    folder = os.path.join(project, "Packages")
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8-sig") as fh:
            wanted = json.load(fh).get("dependencies", {})
        return {name: os.path.normpath(os.path.join(folder, at[5:])) for name, at in sorted(wanted.items()) if isinstance(at, str) and at.startswith("file:")}
    except (OSError, ValueError, AttributeError):
        return {}  # Packages is compared whole anyway, and Unity says what's wrong with a broken manifest


def unity_sources(project):
    """({what: path} the build only reads, {what: path} it also writes itself)."""
    reads = {"Assets": os.path.join(project, "Assets"), "Packages": os.path.join(project, "Packages")}
    reads.update({"package " + name: path for name, path in local_packages(project).items()})
    return reads, {"ProjectSettings": os.path.join(project, "ProjectSettings"),
                   "the build target": os.path.join(project, "Library", "EditorUserBuildSettings.asset")}


def load(path):
    """What the last build wrote down, or {} when there's nothing usable."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    ok = isinstance(data, dict) and all(isinstance(data.get(k), dict) for k in ("facts", "sources", "output")) and data["output"]
    return data if ok else {}


def save(path, data):
    """In one move: a stop halfway leaves no half-written file."""
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1)
    os.replace(path + ".tmp", path)


def output_of(folder, record):
    """{relative path: hash} of what a build put in FOLDER, without its own record and debug leftovers."""
    found = hashes(folder) or {}
    return {n: h for n, h in found.items() if n not in (os.path.basename(record), os.path.basename(record) + ".tmp")
            and not n.split("/")[0].endswith(("_DoNotShip", "_ButDontShipItWithYourGame"))}


def why_stale(record, facts, sources, folder):
    """Why the build in FOLDER can't be used again, or ""."""
    last = load(record)
    if not last:
        return "there's no finished build yet"
    changed = [k for k in sorted(set(facts) | set(last["facts"])) if facts.get(k) != last["facts"].get(k)]
    if changed:
        return "%s changed" % ", ".join(changed)
    changed = [k for k in sorted(set(sources) | set(last["sources"])) if sources.get(k) is None or sources.get(k) != last["sources"].get(k)]
    if changed:
        return "%s changed" % ", ".join(changed)
    now = output_of(folder, record)
    broken = [n for n, h in last["output"].items() if now.get(n) != h]
    return "the build is incomplete: %s" % broken[0] if broken else ""


def ensure(project, folder, exe, facts, build, fresh=False, say=print, sources=unity_sources):
    """Makes sure EXE in FOLDER is the game as it is now. BUILD() makes it and returns whether it worked. FOLDER is the
    build's own: it's emptied first, so nothing of an older build can be taken for the new one. Returns True, or False
    when there is no current player."""
    import shutil
    record = os.path.join(folder, "built.json")
    facts = json.loads(json.dumps(dict(facts, schema=SCHEMA)))
    reads, writes = sources(project)
    now = {name: digest(path) for name, path in dict(reads, **writes).items()}
    why = "asked to" if fresh else why_stale(record, facts, now, folder)
    if not why:
        return True
    say("building %s (%s)..." % (os.path.relpath(exe, project).replace(os.sep, "/"), why))
    try:
        if os.path.isdir(folder):
            shutil.rmtree(folder)
        os.makedirs(folder)
    except OSError as exc:
        say("can't replace the old build (is one of its players still running?): %s" % exc)
        return False
    if not build() or not os.path.exists(exe):
        return False
    output = output_of(folder, record)
    if len(output) < 2:
        say("the build has no game data beside %s" % os.path.basename(exe))
        return False
    # Building rewrites the project's settings itself: those are taken as it left them. Anything else that changed
    # meanwhile may not be in the build, so it keeps its earlier hash, and the next run builds again.
    now.update({name: digest(path) for name, path in writes.items()})
    save(record, {"facts": facts, "sources": now, "output": output})
    return True
