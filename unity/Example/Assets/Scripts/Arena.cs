using System.Collections.Generic;
using UnityEngine;
using UnityEngine.AI;

/// <summary>For the ai example: a floor and a walled-off pen, as two separate pieces of NavMesh made when it opens.</summary>
[DefaultExecutionOrder(-100)]
public class Arena : MonoBehaviour
{
    NavMeshDataInstance mesh;

    void Awake()
    {
        var sources = new List<NavMeshBuildSource>();
        NavMeshBuilder.CollectSources(transform, ~0, NavMeshCollectGeometry.PhysicsColliders, 0, new List<NavMeshBuildMarkup>(), sources);
        mesh = NavMesh.AddNavMeshData(NavMeshBuilder.BuildNavMeshData(NavMesh.GetSettingsByID(0), sources, new Bounds(Vector3.zero, Vector3.one * 100), Vector3.zero, Quaternion.identity));
    }

    void OnDestroy() => mesh.Remove();
}
