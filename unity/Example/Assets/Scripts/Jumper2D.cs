using UnityEngine;
using UnityEngine.InputSystem;

/// <summary>For the 2D bot example: a side-on player that runs with Move's x and jumps with Jump.</summary>
[RequireComponent(typeof(Rigidbody2D))]
public class Jumper2D : MonoBehaviour
{
    public InputActionAsset controls;
    public float speed = 5f;
    public float jumpSpeed = 11f;
    public float gravity = 28f;

    Rigidbody2D body;
    InputAction move, jump;
    readonly ContactPoint2D[] contacts = new ContactPoint2D[8];

    void Awake()
    {
        body = GetComponent<Rigidbody2D>();
        body.gravityScale = gravity / Mathf.Abs(Physics2D.gravity.y);
        var map = controls.FindActionMap("Player");
        move = map.FindAction("Move");
        jump = map.FindAction("Jump");
        map.Enable();
    }

    bool Grounded()
    {
        int n = body.GetContacts(contacts);
        for (int i = 0; i < n; i++)
            if (contacts[i].normal.y > 0.7f) return true;
        return false;
    }

    void FixedUpdate()
    {
        var v = body.linearVelocity;
        v.x = move.ReadValue<Vector2>().x * speed;
        if (jump.IsPressed() && Grounded() && v.y <= 0.01f) v.y = jumpSpeed;
        body.linearVelocity = v;
    }
}
