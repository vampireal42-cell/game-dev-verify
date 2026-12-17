using System.IO;
using UnityEngine;

/// <summary>For the save example: the game's own save and load. Its bug: Save() forgets the gold.</summary>
public class GameState : MonoBehaviour
{
    public int gold;
    public int health = 100;
    public Transform player;

    [System.Serializable]
    class Data
    {
        public int health;
        public Vector3 position;
        public string[] openedChests;
    }

    static string FilePath => Path.Combine(Application.temporaryCachePath, "example_save.json");

    public void Save()
    {
        var data = new Data
        {
            health = health,
            position = player.position,
            openedChests = System.Array.ConvertAll(FindObjectsByType<Chest>(FindObjectsInactive.Include), c => c.opened ? c.name : ""),
        };
        File.WriteAllText(FilePath, JsonUtility.ToJson(data));
    }

    public void Load()
    {
        var data = JsonUtility.FromJson<Data>(File.ReadAllText(FilePath));
        health = data.health;
        player.position = data.position;
        foreach (var chest in FindObjectsByType<Chest>(FindObjectsInactive.Include))
            chest.opened = System.Array.IndexOf(data.openedChests, chest.name) >= 0;
    }
}
