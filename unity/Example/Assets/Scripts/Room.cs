using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>
/// A tiny game for the gameplay check: a guard to shoot, a locked chest with a key, and a reward for the key. Its bugs:
/// a burst pays for one round, armour does nothing, the interact key isn't connected to the chest, the chest can be
/// looted again, and the reward is paid every time.
/// </summary>
public class Room : MonoBehaviour
{
    public RoomGuard guard;
    public Chest chest;
    public int ammo, gold;
    public bool completed;
    public readonly List<string> items = new List<string>();

    public void Equip() => ammo = 3;

    public void Fire(int power, int shots, bool armoured)
    {
        int fired = Mathf.Min(shots, ammo);
        if (fired == 0) return;
        ammo -= 1;  // planted: should be fired
        int damage = power * fired;  // planted: armoured should halve it
        guard.health = Mathf.Max(0, guard.health - damage);
    }

    public void OpenChest()
    {
        if (guard.health <= 0) chest.opened = true;
    }

    public void Loot()
    {
        if (chest.opened) items.Add("key");  // planted: again and again
    }

    public void Claim()
    {
        if (!items.Contains("key")) return;
        completed = true;
        gold += 10;  // planted: pays again
    }

    void Update()
    {
        // planted: E should call OpenChest()
        if (Keyboard.current != null && Keyboard.current.tabKey.wasPressedThisFrame) Equip();
    }
}
