#include "GVPredictionSample.h"
#include "AbilitySystemComponent.h"
#include "Engine/World.h"
#include "Net/UnrealNetwork.h"

void UGVSampleStats::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
    Super::GetLifetimeReplicatedProps(OutLifetimeProps);
    DOREPLIFETIME_CONDITION_NOTIFY(UGVSampleStats, Mana, COND_None, REPNOTIFY_Always);
}

void UGVSampleStats::OnRep_Mana(const FGameplayAttributeData& Previous)
{
    GAMEPLAYATTRIBUTE_REPNOTIFY(UGVSampleStats, Mana, Previous);
}

static FGameplayAttribute ManaAttribute()
{
    return FGameplayAttribute(FindFProperty<FProperty>(UGVSampleStats::StaticClass(),
        GET_MEMBER_NAME_CHECKED(UGVSampleStats, Mana)));
}

UGVPredictedBlast::UGVPredictedBlast()
{
    NetExecutionPolicy = EGameplayAbilityNetExecutionPolicy::LocalPredicted;
    CooldownGameplayEffectClass = nullptr;
}

bool UGVDeniedBlast::CanActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                       const FGameplayTagContainer* Source, const FGameplayTagContainer* Target,
                                       FGameplayTagContainer* Relevant) const
{
    // Only the server knows this cast is disallowed. GAS sends the actual rejection to the owner.
    return Info && !Info->IsNetAuthority() && Super::CanActivateAbility(Handle, Info, Source, Target, Relevant);
}

void UGVPredictedBlast::ApplyCost(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                 FGameplayAbilityActivationInfo Activation) const
{
    auto* System = Info->AbilitySystemComponent.Get();
    if (!Info->IsNetAuthority() && IsA<UGVLateCostBlast>())
        return; // planted missing prediction
    Super::ApplyCost(Handle, Info, Activation);
    if (Info->IsNetAuthority())
    {
        if (IsA<UGVDiscountBlast>())
            System->ApplyModToAttribute(ManaAttribute(), EGameplayModOp::Additive, 4.f);
        if (IsA<UGVDoubleCostBlast>())
            System->ApplyModToAttribute(ManaAttribute(), EGameplayModOp::Additive, -10.f);
    }
    else if (IsA<UGVLeakyBlast>())
    {
        // This loose tag deliberately bypasses GameplayEffect rollback.
        System->AddLooseGameplayTag(FGameplayTag::RequestGameplayTag(TEXT("GameDevVerify.Prediction.Pending")));
    }
}

bool UGVComboBlast::CanActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                     const FGameplayTagContainer* Source, const FGameplayTagContainer* Target,
                                     FGameplayTagContainer* Relevant) const
{
    return Info && !(Info->IsNetAuthority() && IsA<UGVDeniedCombo>()) &&
        Super::CanActivateAbility(Handle, Info, Source, Target, Relevant);
}

void UGVComboBlast::ActivateAbility(FGameplayAbilitySpecHandle Handle, const FGameplayAbilityActorInfo* Info,
                                    FGameplayAbilityActivationInfo Activation, const FGameplayEventData* Event)
{
    const bool Committed = CommitAbility(Handle, Info, Activation);
    if (Committed && !Info->IsNetAuthority() && !IsA<UGVBrokenCombo>())
    {
        // Trigger inside the parent's live prediction window, while its decision is still pending.
        auto* Child = IsA<UGVDeniedCombo>() ? UGVDeniedBlast::StaticClass() :
            (IsA<UGVComboLink>() ? UGVPredictedBlast::StaticClass() : UGVComboLink::StaticClass());
        Info->AbilitySystemComponent->TryActivateAbilityByClass(Child, false);
    }
    EndAbility(Handle, Info, Activation, true, !Committed);
}

bool UGVPredictionSample::GrantSampleAbilities(AActor* Pawn)
{
    if (!IsValid(Pawn) || !Pawn->GetWorld() || !Pawn->GetWorld()->IsGameWorld() ||
        !Pawn->HasAuthority() || Pawn->FindComponentByClass<UAbilitySystemComponent>())
        return false;
    auto* System = NewObject<UAbilitySystemComponent>(Pawn);
    System->SetIsReplicated(true);
    System->RegisterComponent();
    System->InitAbilityActorInfo(Pawn, Pawn);
    System->AddAttributeSetSubobject(NewObject<UGVSampleStats>(Pawn));
    System->SetNumericAttributeBase(ManaAttribute(), 100.f);
    for (UClass* Ability : {UGVPredictedBlast::StaticClass(), UGVDeniedBlast::StaticClass(),
                            UGVDiscountBlast::StaticClass(), UGVLateCostBlast::StaticClass(),
                            UGVDoubleCostBlast::StaticClass(), UGVLeakyBlast::StaticClass(),
                            UGVComboBlast::StaticClass(), UGVComboLink::StaticClass(),
                            UGVDeniedCombo::StaticClass(), UGVBrokenCombo::StaticClass()})
        System->GiveAbility(FGameplayAbilitySpec(Ability, 1));
    Pawn->ForceNetUpdate();
    return true;
}
