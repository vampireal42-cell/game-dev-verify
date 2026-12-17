using UnityEngine;

/// <summary>For the input example: moves with the old Input Manager. Its bug: "Crouch" isn't an axis.</summary>
public class Walker : MonoBehaviour
{
    public float speed = 3f;
    // Player/Sprint is meant to come from Controls.inputactions, which doesn't have it.
    public string sprintAction = "Player/Sprint";

    void Update()
    {
        var move = new Vector3(Input.GetAxis("Horizontal"), 0f, Input.GetAxis("Vertical"));
        transform.position += move * speed * Time.deltaTime;
        if (Input.GetButtonDown("Jump")) transform.position += Vector3.up;
        if (Input.GetButton("Crouch")) transform.localScale = new Vector3(1f, 0.5f, 1f);
    }
}
