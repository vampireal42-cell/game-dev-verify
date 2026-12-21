#pragma once

#include "GVAbilitySample.h"
#include "GVPredictionSample.generated.h"

UCLASS()
class UGVPredictedBlast : public UGVSampleBlast
{
    GENERATED_BODY()
public:
    UGVPredictedBlast();
    virtual void ApplyCost(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                           FGameplayAbilityActivationInfo Activation) const override;
};

UCLASS()
class UGVDeniedBlast : public UGVPredictedBlast
{
    GENERATED_BODY()
public:
    virtual bool CanActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                    const FGameplayTagContainer* Source, const FGameplayTagContainer* Target,
                                    FGameplayTagContainer* Relevant) const override;
};

UCLASS()
class UGVDiscountBlast : public UGVPredictedBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVLateCostBlast : public UGVPredictedBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVDoubleCostBlast : public UGVPredictedBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVLeakyBlast : public UGVDeniedBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVComboBlast : public UGVPredictedBlast
{
    GENERATED_BODY()
public:
    virtual void ActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                 FGameplayAbilityActivationInfo Activation, const FGameplayEventData* Event) override;
    virtual bool CanActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                    const FGameplayTagContainer* Source, const FGameplayTagContainer* Target,
                                    FGameplayTagContainer* Relevant) const override;
};

UCLASS()
class UGVComboLink : public UGVComboBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVDeniedCombo : public UGVComboBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVBrokenCombo : public UGVComboBlast
{
    GENERATED_BODY()
};

UCLASS()
class UGVPredictionSample : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static bool GrantSampleAbilities(AActor* Pawn);
};
