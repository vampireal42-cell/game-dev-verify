#pragma once

#include "Components/ActorComponent.h"
#include "Dom/JsonObject.h"
#include "GVBatchProbe.generated.h"

class UGameplayAbility;
class UAbilitySystemComponent;

// A local observer on each copy of the same pawn. The probe never replicates state or sends RPCs.
UCLASS()
class UGVBatchProbe : public UActorComponent
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static void Pump(UWorld* World, const FString& Directory);

private:
    TWeakObjectPtr<UAbilitySystemComponent> System;
    TSharedPtr<FJsonObject> Request;
    TSharedPtr<FJsonObject> Result;
    TArray<TSharedPtr<FJsonValue>> Events;
    TArray<TSharedPtr<FJsonValue>> History;
    TArray<FString> Fields;
    TArray<UClass*> Roots;
    TArray<int32> ActiveKeys;
    int32 Frame = 0;
    int32 ReadyFrames = 0;
    int32 Launch = -1;
    bool bServer = false;
    bool bStarted = false;
    bool bFinished = false;

    TSharedPtr<FJsonObject> Snapshot() const;
    void Activated(UGameplayAbility* Ability);
    void Ended(UGameplayAbility* Ability);
    void Committed(UGameplayAbility* Ability);
    void Decided(int32 Index, bool bReject);
    void Advance(const FString& Directory);
};
