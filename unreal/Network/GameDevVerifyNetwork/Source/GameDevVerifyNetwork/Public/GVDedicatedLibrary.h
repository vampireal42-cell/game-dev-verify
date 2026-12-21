#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "GVDedicatedLibrary.generated.h"

UCLASS()
class UGVDedicatedLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static int32 GetWorldSlot(UWorld* World);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static bool IsConnectedClient(UWorld* World);

    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static bool RequestLateJoin(UWorld* Server);

    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static bool Reconnect(UWorld* Client, UWorld* Server);
};
