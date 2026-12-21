#include "GVBehaviorTreeLibrary.h"
#include "BehaviorTree/BehaviorTree.h"
#include "BehaviorTree/BehaviorTreeComponent.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, GameDevVerifyAI)

UBehaviorTree* UGVBehaviorTreeLibrary::GetRunningRootTree(UBehaviorTreeComponent* Brain)
{
    return IsValid(Brain) && Brain->IsRunning() && !Brain->IsPaused() ? Brain->GetRootTree() : nullptr;
}
