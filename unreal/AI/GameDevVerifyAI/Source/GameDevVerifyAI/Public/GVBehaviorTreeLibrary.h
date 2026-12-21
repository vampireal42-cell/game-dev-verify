#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "GVBehaviorTreeLibrary.generated.h"

class UBehaviorTree;
class UBehaviorTreeComponent;

UCLASS()
class UGVBehaviorTreeLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()

public:
    /** The root of the live instance stack, even while a subtree is executing. */
    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static UBehaviorTree* GetRunningRootTree(UBehaviorTreeComponent* Brain);
};
