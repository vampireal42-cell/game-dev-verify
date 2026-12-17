using UnityEngine;

/// <summary>For the determinism example: gusts that push a body. Its bug: System.Random() is seeded from the
/// clock, so no two runs blow the same way.</summary>
public class Wind : MonoBehaviour
{
    readonly System.Random gusts = new System.Random();
    Rigidbody body;

    void Awake() => body = GetComponent<Rigidbody>();

    void FixedUpdate() => body.AddForce(new Vector3((float)gusts.NextDouble() - 0.5f, 0f, (float)gusts.NextDouble() - 0.5f) * 4f);
}
