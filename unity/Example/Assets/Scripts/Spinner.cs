using UnityEngine;

/// <summary>Spins its object. Part of the clean half of the example.</summary>
public class Spinner : MonoBehaviour
{
    public float degreesPerSecond = 90f;

    void Update() => transform.Rotate(0f, degreesPerSecond * Time.deltaTime, 0f);
}
