using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>For the export example: the menu's buttons. Its bugs, which only a build shows: the Credits scene
/// isn't in the build list, the coin icon isn't in any Resources folder, and Reset uses the editor's API outside
/// #if UNITY_EDITOR (it compiles here and breaks the build). For the health example: Menu.unity's first button
/// calls QuitToDesktop, which was renamed Quit, and Score finds a "Scoreboard" no scene has.</summary>
public class Menus : MonoBehaviour
{
    public void Play() => SceneManager.LoadScene("Clean");
    public void Credits() => SceneManager.LoadScene("Credits");
    public Texture2D Icon() => Resources.Load<Texture2D>("Icons/Coin");
    public void Quit() => Application.Quit();
    public GameObject Root() => GameObject.Find("Menu");
    public GameObject Score() => GameObject.Find("Scoreboard");

    public void Reset()
    {
        UnityEditor.EditorUtility.DisplayDialog("Reset", "Start again?", "Yes");
    }

#if UNITY_EDITOR
    [UnityEditor.MenuItem("Tools/Example/Open menus")]
    static void Open() => UnityEditor.Selection.activeObject = FindAnyObjectByType<Menus>();
#endif
}
