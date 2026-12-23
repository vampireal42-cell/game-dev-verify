"""Makes unreal/Example's L_Town: a World Partition map, which saves each placed actor in a file of its own
(Content/__ExternalActors__/Maps/L_Town). Two healthy crates, and one whose mesh is then deleted from disk, as
happens when a folder isn't committed: load must fail that actor by name, and nothing else in the map.

    UnrealEditor-Cmd.exe unreal/Example/Example.uproject -run=pythonscript -script=tools_dev/gen_unreal_town.py
"""
import os

import unreal

MAP, GONE = "/Game/Maps/L_Town", "/Game/Meshes/SM_TownGone"
assets = unreal.EditorAssetLibrary
if assets.does_asset_exist(MAP):
    raise SystemExit("L_Town exists: delete it and its __ExternalActors__ folder first")
assert assets.duplicate_asset("/Engine/BasicShapes/Cube", GONE) and assets.save_asset(GONE, False)
levels = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
assert levels.new_level(MAP, True)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for label, mesh, x in (("Crate_A", "/Engine/BasicShapes/Cube", 0), ("Crate_B", "/Engine/BasicShapes/Cube", 300), ("Crate_Gone", GONE, 600)):
    actor = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, 0, 50))
    actor.set_actor_label(label)
    actor.static_mesh_component.set_static_mesh(unreal.load_asset(mesh))
assert levels.save_current_level() and unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
content = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
os.remove(os.path.join(content, "Meshes", "SM_TownGone.uasset"))
unreal.log("made %s" % MAP)
