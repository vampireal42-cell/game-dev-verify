using UnityEngine;

/// <summary>For the data example: one item's numbers. Its bugs: the apple has no title and the rock weighs 80
/// (the rules in verify/data.json allow 0 to 50).</summary>
[CreateAssetMenu(menuName = "Example/Item")]
public class ItemData : ScriptableObject
{
    public string id;
    public string title;
    public float weight;
    public string kind;
}
