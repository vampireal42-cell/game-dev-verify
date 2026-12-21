#pragma once

#include "Abilities/GameplayAbility.h"
#include "AttributeSet.h"
#include "GameplayEffect.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "GVAbilitySample.generated.h"

// Used only by the example adapter. No actors or abilities are created automatically.
UCLASS()
class UGVSampleStats : public UAttributeSet
{
    GENERATED_BODY()

public:
    UPROPERTY(ReplicatedUsing=OnRep_Mana)
    FGameplayAttributeData Mana = FGameplayAttributeData(20.f);

    UFUNCTION()
    void OnRep_Mana(const FGameplayAttributeData& Previous);

    virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& Out) const override;
};

UCLASS()
class UGVSampleCost : public UGameplayEffect
{
    GENERATED_BODY()
public:
    UGVSampleCost();
};

UCLASS()
class UGVSampleCooldown : public UGameplayEffect
{
    GENERATED_BODY()
public:
    UGVSampleCooldown();
};

UCLASS()
class UGVSampleBlast : public UGameplayAbility
{
    GENERATED_BODY()
public:
    UGVSampleBlast();
    virtual void ActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                 FGameplayAbilityActivationInfo Activation, const FGameplayEventData* Event) override;
};

UCLASS()
class UGVSampleBrokenBlast : public UGVSampleBlast
{
    GENERATED_BODY()
public:
    UGVSampleBrokenBlast();
};

UCLASS()
class UGVAbilitySample : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static bool SetupCaster(AActor* Actor);
};
