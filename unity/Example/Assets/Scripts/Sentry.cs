using UnityEngine;
using UnityEngine.AI;

/// <summary>For the ai example: idle until it sees the player, then walks to them and hits once per second.</summary>
public class Sentry : MonoBehaviour
{
    public enum Mood { Idle, Chase, Attack, Off }

    public float speed = 4, sight = 15, reach = 1.2f;
    public Mood state;
    public Transform enemy;
    float cooldown;
    NavMeshAgent agent;

    void Start()
    {
        agent = gameObject.AddComponent<NavMeshAgent>();  // after the arena made its NavMesh
        agent.acceleration = 100;
    }

    void Update()
    {
        cooldown -= Time.deltaTime;
        agent.speed = speed;
        agent.isStopped = true;
        if (state == Mood.Off) return;
        var player = GameObject.Find("Player").transform;
        enemy = Vector3.Distance(transform.position, player.position) <= sight ? player : null;
        if (enemy == null) { state = Mood.Idle; return; }
        if (Vector3.Distance(transform.position, enemy.position) > reach)
        {
            state = Mood.Chase;
            agent.isStopped = false;
            agent.SetDestination(enemy.position);
            return;
        }
        state = Mood.Attack;
        if (cooldown > 0) return;
        cooldown = 1;
        enemy.GetComponent<RoomGuard>().health -= 15;
    }
}
