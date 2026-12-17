using UnityEngine;

/// <summary>Logs an error whenever its settings are loaded with a speed that isn't positive.</summary>
public class Noisy : MonoBehaviour
{
    public float speed = -1f;

    void OnValidate()
    {
        if (speed <= 0f) Debug.LogError($"Noisy on {name}: speed must be positive, is {speed}");
    }
}
