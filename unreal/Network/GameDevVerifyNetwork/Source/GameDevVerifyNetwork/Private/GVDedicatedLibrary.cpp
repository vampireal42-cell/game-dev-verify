#include "GVDedicatedLibrary.h"
#include "Editor.h"
#include "Engine/Engine.h"
#include "Engine/NetDriver.h"
#include "Engine/World.h"
#include "IPAddress.h"
#include "Modules/ModuleManager.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, GameDevVerifyNetwork)

int32 UGVDedicatedLibrary::GetWorldSlot(UWorld* World)
{
    const FWorldContext* Context = GEngine && IsValid(World) && World->WorldType == EWorldType::PIE
        ? GEngine->GetWorldContextFromWorld(World) : nullptr;
    return Context ? Context->PIEInstance : INDEX_NONE;
}

bool UGVDedicatedLibrary::IsConnectedClient(UWorld* World)
{
    return GetWorldSlot(World) >= 0 && World->GetNetMode() == NM_Client
        && World->GetNetDriver() && World->GetNetDriver()->ServerConnection != nullptr;
}

bool UGVDedicatedLibrary::RequestLateJoin(UWorld* Server)
{
    if (!GEditor || GetWorldSlot(Server) < 0 || Server->GetNetMode() != NM_DedicatedServer)
        return false;
    GEditor->RequestLateJoin();
    return true;
}

bool UGVDedicatedLibrary::Reconnect(UWorld* Client, UWorld* Server)
{
    if (GetWorldSlot(Client) < 0 || Client->GetNetMode() != NM_Standalone ||
        GetWorldSlot(Server) < 0 || Server->GetNetMode() != NM_DedicatedServer || !Server->GetNetDriver())
        return false;
    const auto Address = Server->GetNetDriver()->GetLocalAddr();
    if (!Address.IsValid() || Address->GetPort() <= 0)
        return false;
    const FString URL = FString::Printf(TEXT("127.0.0.1:%d"), Address->GetPort());
    GEngine->SetClientTravel(Client, *URL, TRAVEL_Absolute);
    return true;
}
