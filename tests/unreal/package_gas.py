"""Cook the isolated Development network sample for test_example.py (Win64)."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def build(engine, out):
    example = ROOT / "unreal/Example"
    out.mkdir(parents=True, exist_ok=True)
    project = out / "GVNet.uproject"
    marker = out / ".gv-net-sample"
    if not marker.exists() and any(out.iterdir()):
        raise ValueError("use an empty directory for the sample package")
    marker.touch()
    project.write_text(json.dumps({"FileVersion": 3, "EngineAssociation": "5.9",
                                   "Modules": [{"Name": "GVNet", "Type": "Runtime"}],
                                   "Plugins": [{"Name": "GameDevVerifyGAS", "Enabled": True}]}), encoding="utf-8")
    source = out / "Source"
    game = source / "GVNet"
    game.mkdir(parents=True, exist_ok=True)
    for kind, name in (("Game", "GVNet"), ("Editor", "GVNetEditor")):
        (source / (name + ".Target.cs")).write_text(f"""using UnrealBuildTool;
public class {name}Target : TargetRules {{
    public {name}Target(TargetInfo Target) : base(Target) {{
        Type = TargetType.{kind};
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("GVNet");
    }}
}}
""", encoding="utf-8")
    (game / "GVNet.Build.cs").write_text("""using UnrealBuildTool;
public class GVNet : ModuleRules {
    public GVNet(ReadOnlyTargetRules Target) : base(Target) {
        PCHUsage = PCHUsageMode.NoPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine" });
    }
}
""", encoding="utf-8")
    (game / "GVNet.cpp").write_text('#include "Modules/ModuleManager.h"\n'
                                    'IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, GVNet, "GVNet");\n',
                                    encoding="utf-8")
    shutil.copytree(example / "Content", out / "Content", dirs_exist_ok=True)
    shutil.copytree(ROOT / "unreal/GAS/GameDevVerifyGAS", out / "Plugins/GameDevVerifyGAS",
                    dirs_exist_ok=True, ignore=shutil.ignore_patterns("Binaries", "Intermediate"))
    config = out / "Config"
    config.mkdir(exist_ok=True)
    shutil.copy2(example / "Config/DefaultGameplayTags.ini", config)
    shutil.copy2(example / "Config/DefaultInput.ini", config)
    (config / "DefaultEngine.ini").write_text(
        "[/Script/EngineSettings.GameMapsSettings]\nGameDefaultMap=/Game/Maps/L_Coop\n", encoding="utf-8")
    uat = engine / "Build/BatchFiles/RunUAT.bat"
    for target in ("GVNetEditor", "GVNet"):
        subprocess.check_call([str(uat.with_name("Build.bat")), target, "Win64", "Development",
                               "-Project=" + str(project.resolve()), "-NoSharedPCH", "-WaitMutex", "-NoHotReload"])
    return subprocess.call([str(uat), "BuildCookRun", "-project=" + str(project.resolve()), "-noP4",
                            "-platform=Win64", "-clientconfig=Development", "-skipbuild", "-cook",
                            "-map=/Game/Maps/L_Coop", "-stage", "-pak", "-nodebuginfo", "-unattended", "-utf8output"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path, help="Unreal Engine directory containing Build/BatchFiles")
    parser.add_argument("out", type=Path, help="isolated sample project and staging directory")
    args = parser.parse_args()
    sys.exit(build(args.engine, args.out))
