#include "GVBatchProbe.h"
#include "GVAbilityLibrary.h"
#include "GVPredictionSample.h"
#include "AbilitySystemComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "UObject/Package.h"
#include "GameFramework/PlayerState.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformProperties.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "Serialization/JsonSerializer.h"

namespace
{
bool Exists(const FString& Path)
{
    return IFileManager::Get().FileExists(*Path);
}

void Publish(const FString& Path, const TSharedPtr<FJsonObject>& Object)
{
    FString Text;
    FJsonSerializer::Serialize(Object.ToSharedRef(), TJsonWriterFactory<>::Create(&Text));
    if (FFileHelper::SaveStringToFile(Text, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
        FFileHelper::SaveStringToFile(TEXT("ready"), *(Path + TEXT(".done")));
}

class FGVGasModule : public FDefaultModuleImpl
{
    FDelegateHandle Tick;
    FString Directory;

    void Update(UWorld* World, ELevelTick, float)
    {
        if (World && World->WorldType == EWorldType::Game)
            UGVBatchProbe::Pump(World, Directory);
    }

public:
    virtual void StartupModule() override
    {
#if UE_BUILD_DEVELOPMENT && !WITH_EDITOR
        if (!FParse::Param(FCommandLine::Get(), TEXT("GVGasBatch")))
            return;
        Directory = FPlatformMisc::GetEnvironmentVariable(TEXT("GV_GAS_BATCH_DIR"));
        if (!Directory.IsEmpty() && Exists(Directory / TEXT("batch.json")))
            Tick = FWorldDelegates::OnWorldPostActorTick.AddRaw(this, &FGVGasModule::Update);
#endif
    }

    virtual void ShutdownModule() override
    {
        if (Tick.IsValid())
            FWorldDelegates::OnWorldPostActorTick.Remove(Tick);
    }
};
}

IMPLEMENT_MODULE(FGVGasModule, GameDevVerifyGAS)

void UGVBatchProbe::Pump(UWorld* World, const FString& Directory)
{
    if (!IsValid(World) || !World->GetNetDriver())
        return;
    const bool bHost = World->GetNetMode() == NM_ListenServer;
    if (!bHost && World->GetNetMode() != NM_Client)
        return;
    if (bHost && !Exists(Directory / TEXT("listening")))
        FFileHelper::SaveStringToFile(TEXT("ready"), *(Directory / TEXT("listening")));

    for (auto It = World->GetPlayerControllerIterator(); It; ++It)
    {
        auto* PC = It->Get();
        if (!PC || PC->IsLocalController() == bHost || !PC->GetPawn() || !PC->PlayerState)
            continue;
        APawn* Pawn = PC->GetPawn();
        auto* Probe = Pawn->FindComponentByClass<UGVBatchProbe>();
        if (!Probe)
        {
            FString Text;
            TSharedPtr<FJsonObject> Config;
            if (!FFileHelper::LoadFileToString(Text, *(Directory / TEXT("batch.json"))) ||
                !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Config) || !Config)
                return;
            Probe = NewObject<UGVBatchProbe>(Pawn);
            Probe->RegisterComponent();
            Probe->bServer = bHost;
            Probe->Request = Config;
            Probe->Result = MakeShared<FJsonObject>();
            Probe->Result->SetNumberField(TEXT("pid"), FPlatformProcess::GetCurrentProcessId());
            Probe->Result->SetNumberField(TEXT("player"), PC->PlayerState->GetPlayerId());
            Probe->Result->SetBoolField(TEXT("cooked"), FPlatformProperties::RequiresCookedData());
            Probe->Result->SetStringField(TEXT("map"), World->GetOutermost()->GetName());
            Probe->Result->SetStringField(TEXT("role"), bHost ? TEXT("host") : TEXT("client"));
            for (const auto& Key : Config->GetArrayField(TEXT("fields")))
                Probe->Fields.Add(Key->AsString());
            if (bHost && Config->GetBoolField(TEXT("sample")))
                UGVPredictionSample::GrantSampleAbilities(Pawn);
        }
        if (!Probe->bFinished)
            Probe->Advance(Directory);
        return;
    }
}

TSharedPtr<FJsonObject> UGVBatchProbe::Snapshot() const
{
    auto Values = MakeShared<FJsonObject>();
    for (const auto& Field : Fields)
    {
        FString Kind, Name;
        Field.Split(TEXT(":"), &Kind, &Name);
        float Value = 0.f;
        if (Kind == TEXT("attribute"))
        {
            if (!UGVAbilityLibrary::ReadAttribute(System.Get(), Name, Value))
                continue;
        }
        else
        {
            Value = Kind == TEXT("tag") ? UGVAbilityLibrary::CountTag(System.Get(), FName(*Name))
                : UGVAbilityLibrary::EffectStacks(System.Get(), FindObject<UClass>(nullptr, *Name));
            if (Value < 0.f)
                continue;
        }
        Values->SetNumberField(Field, Value);
    }
    return Values;
}

void UGVBatchProbe::Activated(UGameplayAbility* Ability)
{
    if (!Ability || !Ability->IsInstantiated())
        return;
    auto Info = Ability->GetCurrentActivationInfo();
    auto Key = Info.GetActivationPredictionKey();
    if (!Key.IsLocalClientKey() || (!bServer && Info.ActivationMode != EGameplayAbilityActivationMode::Predicting))
        return;
    auto Row = MakeShared<FJsonObject>();
    Row->SetStringField(TEXT("ability"), Ability->GetClass()->GetPathName());
    Row->SetNumberField(TEXT("key"), Key.Current);
    Row->SetNumberField(TEXT("base"), Key.Base);
    Row->SetNumberField(TEXT("parent"), ActiveKeys.IsEmpty() ? 0 : ActiveKeys.Last());
    ActiveKeys.Add(Key.Current);
    Row->SetNumberField(TEXT("launch"), Launch);
    Row->SetNumberField(TEXT("commits"), 0);
    Row->SetObjectField(TEXT("before"), Snapshot());
    const int32 Index = Events.Add(MakeShared<FJsonValueObject>(Row));
    if (!bServer)
    {
        Key.NewRejectedDelegate().BindUObject(this, &UGVBatchProbe::Decided, Index, true);
        Key.NewCaughtUpDelegate().BindUObject(this, &UGVBatchProbe::Decided, Index, false);
    }
}

void UGVBatchProbe::Ended(UGameplayAbility* Ability)
{
    if (Ability && Ability->IsInstantiated())
        ActiveKeys.Remove(Ability->GetCurrentActivationInfo().GetActivationPredictionKey().Current);
}

void UGVBatchProbe::Committed(UGameplayAbility* Ability)
{
    if (!Ability || !Ability->IsInstantiated())
        return;
    const auto Key = Ability->GetCurrentActivationInfo().GetActivationPredictionKey();
    for (const auto& Entry : Events)
    {
        auto Row = Entry->AsObject();
        if (Row->GetNumberField(TEXT("key")) == Key.Current &&
            Row->GetStringField(TEXT("ability")) == Ability->GetClass()->GetPathName())
        {
            Row->SetNumberField(TEXT("commits"), Row->GetNumberField(TEXT("commits")) + 1);
            Row->SetObjectField(TEXT("after"), Snapshot());
            return;
        }
    }
}

void UGVBatchProbe::Decided(int32 Index, bool bReject)
{
    if (Launch >= 0)
        Result->SetBoolField(TEXT("early_decision"), true);
    Events[Index]->AsObject()->SetNumberField(bReject ? TEXT("rejected") : TEXT("caught_up"), Frame + 1);
}

void UGVBatchProbe::Advance(const FString& Directory)
{
    if (!bStarted)
    {
        if (!bServer && !Exists(Directory / TEXT("host.ready")))
            return;
        System = UGVAbilityLibrary::FindSystem(GetOwner());
        if (!System.IsValid() || !System->AbilityActorInfo.IsValid() ||
            System->AbilityActorInfo->IsLocallyControlled() == bServer)
            return;
        Roots.Reset();
        for (const auto& Entry : Request->GetArrayField(TEXT("roots")))
        {
            auto* Class = FindObject<UClass>(nullptr, *Entry->AsString());
            if (!Class || !Class->IsChildOf<UGameplayAbility>() ||
                !System->FindAbilitySpecFromClass(Class))
                return;
            Roots.Add(Class);
        }
        auto Before = Snapshot();
        if (Before->Values.Num() != Fields.Num() || ++ReadyFrames < 10)
            return;
        Result->SetObjectField(TEXT("before"), Before);
        System->AbilityActivatedCallbacks.AddUObject(this, &UGVBatchProbe::Activated);
        System->AbilityEndedCallbacks.AddUObject(this, &UGVBatchProbe::Ended);
        System->AbilityCommittedCallbacks.AddUObject(this, &UGVBatchProbe::Committed);
        bStarted = true;
        if (bServer)
            FFileHelper::SaveStringToFile(TEXT("ready"), *(Directory / TEXT("host.ready")));
        else
        {
            // No tick or network pump between inputs. Children must come from the game itself.
            for (int32 Index = 0; Index < Roots.Num(); ++Index)
            {
                ActiveKeys.Reset();
                Launch = Index;
                System->TryActivateAbilityByClass(Roots[Index], false);
            }
            Launch = -1;
            Result->SetObjectField(TEXT("immediate"), Snapshot());
        }
        return;
    }
    if (!System.IsValid())
        return;

    ++Frame;
    History.Add(MakeShared<FJsonValueObject>(Snapshot()));
    const int32 Stable = Request->GetIntegerField(TEXT("stable_frames"));
    if (History.Num() > Stable)
        History.RemoveAt(0);
    if (bServer ? !Exists(Directory / TEXT("client.json.done")) : Frame < Request->GetIntegerField(TEXT("frames")))
        return;

    System->AbilityActivatedCallbacks.RemoveAll(this);
    System->AbilityEndedCallbacks.RemoveAll(this);
    System->AbilityCommittedCallbacks.RemoveAll(this);
    Result->SetArrayField(TEXT("events"), Events);
    Result->SetArrayField(TEXT("history"), History);
    Result->SetNumberField(TEXT("frames"), Frame);
    Publish(Directory / (bServer ? TEXT("host.json") : TEXT("client.json")), Result);
    bFinished = true;
}
