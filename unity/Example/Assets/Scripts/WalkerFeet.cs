using UnityEngine;

/// <summary>Receives the walker's footstep animation events.</summary>
public class WalkerFeet : MonoBehaviour
{
    public int steps;

    public void Footstep() => steps++;
}
