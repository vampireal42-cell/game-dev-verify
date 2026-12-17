using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>For the play examples: a player that runs and jumps with the Input System. Its bug: firing in the
/// air emits from a trail that is never assigned (a NullReferenceException only a jump-then-fire finds).</summary>
public class Runner : MonoBehaviour
{
    public InputActionAsset controls;
    public float speed = 5f;
    public float jumpSpeed = 6f;
    public ParticleSystem trail;

    Rigidbody body;
    InputAction move, jump, fire;

    void Awake()
    {
        body = GetComponent<Rigidbody>();
        var map = controls.FindActionMap("Player");
        move = map.FindAction("Move");
        jump = map.FindAction("Jump");
        fire = map.FindAction("Fire");
        map.Enable();
    }

    bool Grounded => Physics.Raycast(transform.position, Vector3.down, 0.6f);

    void FixedUpdate()
    {
        var m = move.ReadValue<Vector2>();
        body.linearVelocity = new Vector3(m.x * speed, body.linearVelocity.y, m.y * speed);
    }

    void Update()
    {
        if (jump.WasPressedThisFrame() && Grounded) body.AddForce(Vector3.up * jumpSpeed, ForceMode.VelocityChange);
        if (fire.WasPressedThisFrame() && !Grounded) trail.Emit(10);
    }
}
