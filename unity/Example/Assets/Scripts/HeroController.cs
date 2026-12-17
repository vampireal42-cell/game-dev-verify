using UnityEngine;

/// <summary>For the anim example: drives the hero's Animator. Its bugs: "Attack" isn't a parameter and
/// "Run" isn't a state in Hero.controller.</summary>
public class HeroController : MonoBehaviour
{
    public Animator animator;

    public void Move(float speed)
    {
        animator.SetFloat("Speed", speed);
        if (speed > 5f) animator.Play("Run");
    }

    public void Attack() => animator.SetTrigger("Attack");

    void Footstep() { }
}
