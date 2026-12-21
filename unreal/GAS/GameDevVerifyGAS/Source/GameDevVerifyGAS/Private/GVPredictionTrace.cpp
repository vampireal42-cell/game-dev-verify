#include "GVPredictionTrace.h"
#include "Abilities/GameplayAbility.h"
#include "AbilitySystemComponent.h"
#include "Engine/World.h"

UGVPredictionTrace* UGVPredictionTrace::StartCast(UAbilitySystemComponent* Client, UAbilitySystemComponent* Server,
                                                   TSubclassOf<UGameplayAbility> Ability)
{
    if (!IsValid(Client) || !IsValid(Server) || !Ability || !Client->GetWorld() || !Server->GetWorld() ||
        Client->GetWorld()->WorldType != EWorldType::PIE || Server->GetWorld()->WorldType != EWorldType::PIE ||
        Client->GetWorld()->GetNetMode() != NM_Client || !Server->IsOwnerActorAuthoritative() ||
        !Client->AbilityActorInfo.IsValid() || !Client->AbilityActorInfo->IsLocallyControlled() ||
        Ability->GetDefaultObject<UGameplayAbility>()->GetNetExecutionPolicy() != EGameplayAbilityNetExecutionPolicy::LocalPredicted)
        return nullptr;

    auto* ClientSpec = Client->FindAbilitySpecFromClass(Ability);
    auto* ServerSpec = Server->FindAbilitySpecFromClass(Ability);
    if (!ClientSpec || !ServerSpec || ClientSpec->Handle != ServerSpec->Handle)
        return nullptr;

    auto* Trace = NewObject<UGVPredictionTrace>(Client->GetOwner());
    Trace->RegisterComponent();
    Trace->Authority = Server;
    Trace->Target = Ability;
    Client->AbilityActivatedCallbacks.AddUObject(Trace, &UGVPredictionTrace::OnPrediction);
    Server->AbilityCommittedCallbacks.AddUObject(Trace, &UGVPredictionTrace::OnCommit);
    Client->TryActivateAbility(ClientSpec->Handle, false);
    // A later input on this component must never supply a missing prediction for this cast.
    Client->AbilityActivatedCallbacks.RemoveAll(Trace);
    return Trace;
}

void UGVPredictionTrace::OnPrediction(UGameplayAbility* Ability)
{
    if (ClientKey || !Ability || Ability->GetClass() != Target.Get() || !Ability->IsInstantiated())
        return;
    const auto Info = Ability->GetCurrentActivationInfo();
    auto Key = Info.GetActivationPredictionKey();
    if (Info.ActivationMode != EGameplayAbilityActivationMode::Predicting || !Key.IsLocalClientKey())
        return;
    ClientKey = Key.Current;
    Key.NewRejectedDelegate().BindUObject(this, &UGVPredictionTrace::OnRejected);
    Key.NewCaughtUpDelegate().BindUObject(this, &UGVPredictionTrace::OnCaughtUp);
}

void UGVPredictionTrace::OnCommit(UGameplayAbility* Ability)
{
    if (!Ability || Ability->GetClass() != Target.Get() || !Ability->IsInstantiated())
        return;
    const auto Key = Ability->GetCurrentActivationInfo().GetActivationPredictionKey();
    if (ClientKey && Key.IsLocalClientKey() && Key.Current == ClientKey)
    {
        ServerKey = Key.Current;
        ++ServerCommits;
    }
}

void UGVPredictionTrace::StopTrace()
{
    if (Authority.IsValid())
        Authority->AbilityCommittedCallbacks.RemoveAll(this);
    DestroyComponent();
}
