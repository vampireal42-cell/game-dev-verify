using UnrealBuildTool;

public class GameDevVerifyAI : ModuleRules
{
    public GameDevVerifyAI(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.NoPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "AIModule" });
    }
}
