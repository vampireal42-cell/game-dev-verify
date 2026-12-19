using UnityEngine;

/// <summary>A goal that lights up when the player reaches it. Its bug: it never counts the visit.</summary>
public class GoalLamp : MonoBehaviour
{
    public float radius = 1.2f;
    public bool lit;
    public int visits;

    void Update()
    {
        var player = GameObject.Find("Player");
        if (player == null || lit) return;
        if (Vector3.Distance(player.transform.position, transform.position) < radius)
            lit = true;  // and visits++ was forgotten
    }
}
