#include "GVAbilityLibrary.h"
#include "AbilitySystemComponent.h"
#include "AbilitySystemGlobals.h"
#include "Abilities/GameplayAbility.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerState.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, GameDevVerifyGAS)

UAbilitySystemComponent* UGVAbilityLibrary::FindSystem(AActor* Actor)
{
    if (!IsValid(Actor))
        return nullptr;
    auto* System = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Actor);
    const APawn* Pawn = Cast<APawn>(Actor);
    if (!System && Pawn && Pawn->GetPlayerState())
        System = UAbilitySystemGlobals::GetAbilitySystemComponentFromActor(Pawn->GetPlayerState());
    return System;
}

bool UGVAbilityLibrary::ReadAttribute(UAbilitySystemComponent* System, const FString& Key, float& Value)
{
    FString SetName, Field;
    if (!IsValid(System) || !Key.Split(TEXT("."), &SetName, &Field))
        return false;
    for (const UAttributeSet* Set : System->GetSpawnedAttributes())
    {
        if (!Set || Set->GetClass()->GetName() != SetName)
            continue;
        FProperty* Property = Set->GetClass()->FindPropertyByName(FName(*Field));
        if (!Property || !(Property->IsA<FFloatProperty>() || FGameplayAttribute::IsGameplayAttributeDataProperty(Property)))
            return false;
        Value = System->GetNumericAttribute(FGameplayAttribute(Property));
        return true;
    }
    return false;
}

int32 UGVAbilityLibrary::CountTag(UAbilitySystemComponent* System, FName Name)
{
    const FGameplayTag Tag = FGameplayTag::RequestGameplayTag(Name, false);
    return IsValid(System) && Tag.IsValid() ? System->GetTagCount(Tag) : -1;
}

int32 UGVAbilityLibrary::EffectStacks(UAbilitySystemComponent* System, TSubclassOf<UGameplayEffect> Effect)
{
    if (!IsValid(System) || !Effect)
        return -1;
    int32 Count = 0;
    for (const auto Handle : System->GetActiveEffects(FGameplayEffectQuery()))
    {
        const auto* Active = System->GetActiveGameplayEffect(Handle);
        if (Active && Active->Spec.Def && Active->Spec.Def->GetClass() == Effect.Get())
            Count += Active->Spec.GetStackCount();
    }
    return Count;
}

bool UGVAbilityLibrary::HasAbility(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability)
{
    return IsValid(System) && Ability && System->FindAbilitySpecFromClass(Ability);
}

bool UGVAbilityLibrary::AbilityActive(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability)
{
    const auto* Spec = IsValid(System) && Ability ? System->FindAbilitySpecFromClass(Ability) : nullptr;
    return Spec && Spec->IsActive();
}

float UGVAbilityLibrary::CooldownSeconds(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability)
{
    const auto* Spec = IsValid(System) && Ability ? System->FindAbilitySpecFromClass(Ability) : nullptr;
    if (!Spec || !System->AbilityActorInfo.IsValid())
        return -1.f;
    const auto* Instance = Spec->GetPrimaryInstance();
    return (Instance ? Instance : Spec->Ability.Get())->GetCooldownTimeRemaining(System->AbilityActorInfo.Get());
}

bool UGVAbilityLibrary::TryActivate(UAbilitySystemComponent* System, TSubclassOf<UGameplayAbility> Ability)
{
    return HasAbility(System, Ability) && System->TryActivateAbilityByClass(Ability, false);
}
