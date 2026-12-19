// Planted for gv-unreal rpc. The example is Blueprint-only: this header isn't built (no module in
// Example.uproject); the rpc check reads it as text.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "NetDoor.generated.h"

UCLASS()
class ANetDoor : public AActor
{
	GENERATED_BODY()

public:
	// Bug: a Server RPC with no validation.
	UFUNCTION(Server, Reliable)
	void ServerOpenDoor();

	// Bug: the client picks which actor.
	UFUNCTION(Server, Reliable, WithValidation)
	void ServerUseItem(AActor* Item);

	// Trap: validated, plain data.
	UFUNCTION(Server, Unreliable, WithValidation)
	void ServerKnock(int32 Times);

	// Trap: server to clients.
	UFUNCTION(NetMulticast, Reliable)
	void MulticastOpened();
};
