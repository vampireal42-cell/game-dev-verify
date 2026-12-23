using Unity.Netcode;
using UnityEngine;

/// <summary>A door the server opens and moves; every peer shows what the server last said.</summary>
public class MatchDoor : NetworkBehaviour
{
    public bool open;
    readonly NetworkVariable<bool> isOpen = new NetworkVariable<bool>();
    readonly NetworkVariable<float> x = new NetworkVariable<float>();

    public override void OnNetworkSpawn()
    {
        isOpen.OnValueChanged += (_, now) => Show(now, x.Value);
        x.OnValueChanged += (_, now) => Show(isOpen.Value, now);
        Show(isOpen.Value, x.Value);
    }

    void Show(bool nowOpen, float at)
    {
        open = nowOpen;
        transform.position = new Vector3(at, 0, 0);
    }

    public void Open() => isOpen.Value = true;
    public void Move(float to) => x.Value = to;
}
