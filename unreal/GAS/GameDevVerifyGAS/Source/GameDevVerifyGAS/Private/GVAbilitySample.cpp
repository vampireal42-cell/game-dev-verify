#include "GVAbilitySample.h"
#include "AbilitySystemComponent.h"
#include "Engine/World.h"
#include "GameplayEffectComponents/TargetTagsGameplayEffectComponent.h"

UGVSampleCost::UGVSampleCost()
{
    DurationPolicy = EGameplayEffectDurationType::Instant;
    auto& Modifier = Modifiers.AddDefaulted_GetRef();
    Modifier.Attribute = FGameplayAttribute(FindFProperty<FProperty>(UGVSampleStats::StaticClass(),
        GET_MEMBER_NAME_CHECKED(UGVSampleStats, Mana)));
    Modifier.ModifierOp = EGameplayModOp::Additive;
    Modifier.ModifierMagnitude = FScalableFloat(-10.f);
}

UGVSampleCooldown::UGVSampleCooldown()
{
    DurationPolicy = EGameplayEffectDurationType::HasDuration;
    DurationMagnitude = FScalableFloat(0.5f);
    FInheritedTagContainer Granted;
    const auto BlastTag = FGameplayTag::RequestGameplayTag(TEXT("GameDevVerify.Cooldown.Blast"), false);
    if (!BlastTag.IsValid())
        return;
    Granted.AddTag(BlastTag);
    auto* Tags = CreateDefaultSubobject<UTargetTagsGameplayEffectComponent>(TEXT("BlastTags"));
    GEComponents.Add(Tags);
    Tags->SetAndApplyTargetTagChanges(Granted);
}

UGVSampleBlast::UGVSampleBlast()
{
    InstancingPolicy = EGameplayAbilityInstancingPolicy::InstancedPerActor;
    NetExecutionPolicy = EGameplayAbilityNetExecutionPolicy::ServerOnly;
    CostGameplayEffectClass = UGVSampleCost::StaticClass();
    CooldownGameplayEffectClass = UGVSampleCooldown::StaticClass();
}

void UGVSampleBlast::ActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                      FGameplayAbilityActivationInfo Activation, const FGameplayEventData* Event)
{
    const bool Committed = CommitAbility(Handle, Info, Activation);
    EndAbility(Handle, Info, Activation, true, !Committed);
}

UGVSampleBrokenBlast::UGVSampleBrokenBlast()
{
    // Planted defects. Casting is free and the player can immediately recast.
    CostGameplayEffectClass = nullptr;
    CooldownGameplayEffectClass = nullptr;
}

bool UGVAbilitySample::SetupCaster(AActor* Actor)
{
    if (!IsValid(Actor) || !Actor->GetWorld() || Actor->GetWorld()->WorldType != EWorldType::PIE ||
        !Actor->HasAuthority() || Actor->FindComponentByClass<UAbilitySystemComponent>())
        return false;
    auto* System = NewObject<UAbilitySystemComponent>(Actor);
    System->RegisterComponent();
    System->InitAbilityActorInfo(Actor, Actor);
    System->AddAttributeSetSubobject(NewObject<UGVSampleStats>(Actor));
    System->GiveAbility(FGameplayAbilitySpec(UGVSampleBlast::StaticClass(), 1));
    System->GiveAbility(FGameplayAbilitySpec(UGVSampleBrokenBlast::StaticClass(), 1));
    return true;
}
