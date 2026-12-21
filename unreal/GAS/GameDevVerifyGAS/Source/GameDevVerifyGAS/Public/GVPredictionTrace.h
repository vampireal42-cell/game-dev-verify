#pragma once

#include "Components/ActorComponent.h"
#include "GVPredictionTrace.generated.h"

class UGameplayAbility;
class UAbilitySystemComponent;

/** Per-attempt observer, attached only to the client during a PIE check. */
UCLASS()
class UGVPredictionTrace : public UActorComponent
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static UGVPredictionTrace* StartCast(UAbilitySystemComponent* Client, UAbilitySystemComponent* Server,
                                         TSubclassOf<UGameplayAbility> Ability);

    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    void StopTrace();

    UPROPERTY(BlueprintReadOnly, Category = "Game Dev Verify")
    int32 ClientKey = 0;

    UPROPERTY(BlueprintReadOnly, Category = "Game Dev Verify")
    int32 ServerKey = 0;

    UPROPERTY(BlueprintReadOnly, Category = "Game Dev Verify")
    int32 ServerCommits = 0;

    UPROPERTY(BlueprintReadOnly, Category = "Game Dev Verify")
    bool bCaughtUp = false;

    UPROPERTY(BlueprintReadOnly, Category = "Game Dev Verify")
    bool bRejected = false;

private:
    TWeakObjectPtr<UAbilitySystemComponent> Authority;
    TSubclassOf<UGameplayAbility> Target;
    void OnPrediction(UGameplayAbility* Ability);
    void OnCommit(UGameplayAbility* Ability);
    void OnRejected() { bRejected = true; }
    void OnCaughtUp() { bCaughtUp = true; }
};
