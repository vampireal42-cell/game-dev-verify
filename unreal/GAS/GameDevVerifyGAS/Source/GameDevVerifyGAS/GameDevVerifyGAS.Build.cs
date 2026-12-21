using UnrealBuildTool;

public class GameDevVerifyGAS : ModuleRules
{
    public GameDevVerifyGAS(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.NoPCHs;
        PublicDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "GameplayAbilities", "GameplayTasks", "GameplayTags", "Json"
        });
    }
}
