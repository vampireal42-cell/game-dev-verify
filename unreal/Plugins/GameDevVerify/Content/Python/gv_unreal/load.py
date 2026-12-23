"""load: loads every asset under /Game (and the skip list's complement), compiles every Blueprint, opens every
map. Before each one it logs a marker ("GV|asset /Game/X Class"), so gv-unreal can tell which asset each
error and warning the engine logs belongs to. Writes what it looked at to --out as JSON."""
import json
import re
import time

import unreal

# A placed actor's own file (One File Per Actor, World Partition): it belongs to a map and isn't an asset to load alone.
EXTERNAL = re.compile(r"(/[^/]+)/__External(?:Actors|Objects)__(/.+)/[^/]+/[^/]+/[^/]+$")


BATCH = 500


def _arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv[:-1] else default


def level_actors(files):
    """The open map's actors, in lists. A World Partition map opens with only some of them, so the others are
    brought in BATCH at a time and let go again: a big world needn't fit in memory at once."""
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    first = actors.get_all_level_actors()
    yield first
    if len(first) >= files:
        return
    world = unreal.WorldPartitionBlueprintLibrary
    try:
        listed = world.get_actor_descs()  # None on a map with no World Partition
    except Exception as e:  # noqa: BLE001 - load_partial_map then says what wasn't checked
        unreal.log("GV| the map's saved actors couldn't be listed: %s" % e)
        return
    guids = [d.get_editor_property("guid") for d in listed or []]
    for i in range(0, len(guids), BATCH):
        world.load_actors(guids[i:i + BATCH])
        yield actors.get_all_level_actors()
        world.unload_actors(guids[i:i + BATCH])


def run(argv):
    out = _arg(argv, "--out")
    root = _arg(argv, "--root", "/Game")
    skip = [s for s in (_arg(argv, "--skip", "") or "").split(",") if s]
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    registry.search_all_assets(True)
    assets = registry.get_assets_by_path(root, recursive=True)
    seen = []
    actor_files = {}
    for a in assets:
        placed = EXTERNAL.match(str(a.package_name))
        if placed and "/__ExternalActors__/" in str(a.package_name):
            owner = placed.group(1) + placed.group(2)
            actor_files[owner] = actor_files.get(owner, 0) + 1
    only = _arg(argv, "--only-file")
    if only:  # gv-unreal changed: the changed packages and everything that refers to them, however far up
        with open(only, encoding="utf-8") as fh:
            wanted = {l.strip() for l in fh if l.strip()}
        ref_options = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
        wanted |= {m.group(1) + m.group(2) for m in map(EXTERNAL.match, wanted) if m}  # a changed actor: its map
        todo = list(wanted)
        while todo:
            for ref in registry.get_referencers(todo.pop(), ref_options) or []:
                ref = str(ref)
                if ref.startswith("/Game/") and ref not in wanted:
                    wanted.add(ref)
                    todo.append(ref)
        assets = [a for a in assets if str(a.package_name) in wanted]
        unreal.log("GV| %d changed package(s) and what refers to them: %d asset(s)" % (len(wanted), len(assets)))
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    options = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True,
                                                    include_searchable_names=False, include_soft_management_references=False,
                                                    include_hard_management_references=False)

    def missing(package):
        """Packages under /Game this one depends on that no longer exist. The log doesn't always say: a material
        instance whose parent was deleted loads quietly with no parent."""
        gone = []
        for dep in registry.get_dependencies(package, options) or []:
            dep = str(dep)
            # A map's _BuiltData is its baked lighting: made by Build > Build Lighting, often kept out of git.
            if dep.startswith("/Game/") and not dep.endswith("_BuiltData") and not registry.get_assets_by_package_name(dep):
                gone.append(dep)
        return sorted(set(gone))

    for data in sorted(assets, key=lambda a: str(a.package_name)):
        package = str(data.package_name)
        if any(package.startswith(s) for s in skip):
            continue
        kind = str(data.asset_class_path.asset_name)
        started = time.time()
        unreal.log("GV|asset %s %s" % (package, kind))
        item = {"package": package, "class": kind, "loaded": False, "missing": missing(package)}
        if EXTERNAL.match(package):
            item["external"] = True
            seen.append(item)
            continue
        asset = unreal.EditorAssetLibrary.load_asset(package)
        item["loaded"] = asset is not None
        if isinstance(asset, unreal.Blueprint):
            unreal.BlueprintEditorLibrary.compile_blueprint(asset)
            item["compiled"] = True
            parent = None
            try:
                parent = asset.get_editor_property("parent_class")
            except Exception:  # noqa: BLE001 - older engines don't expose it
                pass
            item["parent"] = parent.get_name() if parent else None
        if kind == "World":
            item["opened"] = bool(level_editor.load_level(package))
            if item["opened"]:
                item.update(actors=0, actor_files=actor_files.get(package, 0), labels={}, empty_meshes=[])
                met = set()
                for actors in level_actors(item["actor_files"]):
                    for actor in actors:
                        path = actor.get_path_name()
                        if path in met:
                            continue
                        met.add(path)
                        own = actor.get_package().get_name() if item["actor_files"] else package
                        if own != package:
                            item["labels"][own] = actor.get_actor_label()
                        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
                            if comp.get_editor_property("static_mesh") is None:
                                item["empty_meshes"].append("%s.%s" % (actor.get_actor_label(), comp.get_name()))
                item["actors"] = len(met)
        item["seconds"] = round(time.time() - started, 2)
        seen.append(item)
    unreal.log("GV|end")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump({"assets": seen}, fh, indent=1)
    unreal.log("GV| loaded %d asset(s)" % len(seen))
