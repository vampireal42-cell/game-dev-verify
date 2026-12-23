using UnityEngine;

/// <summary>For the travel example: what the player keeps between scenes.</summary>
public class Progress : MonoBehaviour
{
    public int gold, visits;

    public static Progress Get()
    {
        var found = FindAnyObjectByType<Progress>();
        if (found != null) return found;
        found = new GameObject("Progress").AddComponent<Progress>();
        DontDestroyOnLoad(found.gameObject);
        return found;
    }
}
