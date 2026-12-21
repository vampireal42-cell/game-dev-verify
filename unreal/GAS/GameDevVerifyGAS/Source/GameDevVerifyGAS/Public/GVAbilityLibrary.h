#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "Templates/SubclassOf.h"
#include "GVAbilityLibrary.generated.h"

class UAbilitySystemComponent;
class UGameplayAbility;
class UGameplayEffect;

UCLASS()
class UGVAbilityLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static UAbilitySystemComponent* FindSystem(AActor* Actor);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static bool ReadAttribute(UAbilitySystemComponent* System, const FString& Key, float& Value);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static int32 CountTag(UAbilitySystemComponent* System, FName Name);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static int32 EffectStacks(UAbilitySystemComponent* System, TSubclassOf<UGameplayEffect> Effect);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static bool HasAbility(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static bool AbilityActive(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability);

    UFUNCTION(BlueprintPure, Category = "Game Dev Verify")
    static float CooldownSeconds(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability);

    UFUNCTION(BlueprintCallable, Category = "Game Dev Verify")
    static bool TryActivate(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability);
};
