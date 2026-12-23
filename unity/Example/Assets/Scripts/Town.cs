using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>For the travel example. Its bugs: it hands out the new game's gold every time it opens, and its chest forgets
/// it was opened.</summary>
public class Town : MonoBehaviour
{
    void Awake()
    {
        var progress = Progress.Get();
        progress.gold = 100;  // planted: should only happen in a new game
        progress.visits++;
    }

    public void Leave() => SceneManager.LoadScene("Cave");
}
