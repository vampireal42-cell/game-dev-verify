// Planted for gv-unity rpc. This assembly compiles only when Netcode for GameObjects is in the project
// (Net.asmdef's define constraint); the rpc check reads the code either way.
using System.IO;
using System.Runtime.Serialization.Formatters.Binary;
using Unity.Netcode;
using UnityEngine;

public class DoorNet : NetworkBehaviour
{
    public bool open;

    // Bug: any client can call it (InvokePermission defaults to Everyone) and it never asks who sent it.
    [Rpc(SendTo.Server)]
    void OpenDoorRpc()
    {
        open = true;
    }

    // Trap: open to every client, but it checks the sender.
    [Rpc(SendTo.Server)]
    void KnockRpc(int times, RpcParams rpcParams = default)
    {
        if (rpcParams.Receive.SenderClientId == OwnerClientId) Debug.Log("knock x" + times);
    }

    // Trap: only the owner may call it.
    [Rpc(SendTo.Server, InvokePermission = RpcInvokePermission.Owner)]
    void LockRpc()
    {
        open = false;
    }

    // Bug: BinaryFormatter builds whatever types the bytes name.
    public object ReadSave(byte[] bytes)
    {
        return new BinaryFormatter().Deserialize(new MemoryStream(bytes));
    }
}
