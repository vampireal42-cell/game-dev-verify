using NUnit.Framework;
using UnityEngine;

/// <summary>The example's tests: one passes, one fails on purpose (Noisy's default speed).</summary>
public class ExampleTests
{
    [Test]
    public void SpinnerTurnsAQuarterPerSecond()
    {
        var go = new GameObject("spinner");
        Assert.AreEqual(90f, go.AddComponent<Spinner>().degreesPerSecond);
        Object.DestroyImmediate(go);
    }

    [Test]
    public void NoisyStartsWithAPositiveSpeed()
    {
        var go = new GameObject("fan");
        var noisy = go.AddComponent<Noisy>();
        float speed = noisy.speed;
        Object.DestroyImmediate(go);
        Assert.Greater(speed, 0f, "a fan that turns backwards");
    }
}
