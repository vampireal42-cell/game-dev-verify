using UnrealBuildTool;

public class GameDevVerifyNetwork : ModuleRules
{
    public GameDevVerifyNetwork(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.NoPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine" });
        PrivateDependencyModuleNames.AddRange(new[] { "UnrealEd", "Sockets" });
    }
}
