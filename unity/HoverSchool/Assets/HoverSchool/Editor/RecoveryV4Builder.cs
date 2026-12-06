using System;
using System.IO;
using System.Linq;
using Unity.MLAgents;
using Unity.MLAgents.Policies;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace HoverSchool.Editor
{
    public static class RecoveryV4Builder
    {
        public const string ScenePath = "Assets/HoverSchool/Scenes/DroneRecoveryV4Training.unity";

        [MenuItem("Hover School/Recovery training/Open V4 hover and recovery")]
        public static void Open()
        {
            if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play before opening V4.");
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (!File.Exists(ScenePath) && !AssetDatabase.CopyAsset("Assets/HoverSchool/Scenes/DroneTraining.unity", ScenePath))
                throw new IOException("Could not create the V4 scene.");
            var scene = EditorSceneManager.OpenScene(ScenePath);
            var agent = scene.GetRootGameObjects().SelectMany(r => r.GetComponentsInChildren<DroneAgent>(true)).Single();
            agent.recoveryPolicy = agent.recoveryV4 = true;
            agent.recoveryV3 = agent.interactivePlay = false;
            agent.MaxStep = 1000;
            if (agent.GetComponent<GroundContactSensor>() == null) agent.gameObject.AddComponent<GroundContactSensor>();
            var behavior = agent.GetComponent<BehaviorParameters>();
            behavior.BehaviorName = HoverRecoveryV4.BehaviorName;
            behavior.BrainParameters.VectorObservationSize = HoverRecoveryV4.ObservationCount;
            behavior.BrainParameters.NumStackedVectorObservations = 1;
            behavior.Model = null;
            behavior.BehaviorType = BehaviorType.Default;
            var requester = agent.GetComponent<DecisionRequester>();
            requester.DecisionPeriod = 2;
            requester.TakeActionsBetweenDecisions = true;
            foreach (var root in scene.GetRootGameObjects())
            {
                if (root.name == "Ground") root.transform.localScale = new Vector3(1000, root.transform.localScale.y, 1000);
                if ((root.name == "Ground" || root.name == "One metre launch pad") && root.GetComponent<TrainingGround>() == null)
                    root.AddComponent<TrainingGround>();
            }
            EditorSceneManager.MarkSceneDirty(scene);
            EditorSceneManager.SaveScene(scene);
            AssetDatabase.SaveAssets();
            Debug.Log("HOVER_V4: Prepared. Owner starts Train-Recovery-In-Unity.cmd; no training was started.");
        }

        [MenuItem("Hover School/Recovery training/Build V4 player")]
        public static void Build()
        {
            Open();
            if (UnityEngine.SceneManagement.SceneManager.GetActiveScene().path != ScenePath)
                throw new InvalidOperationException("V4 scene setup cancelled.");
            RecoveryChecks.Run();
            RecoveryV3Checks.Run();
            RecoveryV4Checks.Run();
            ProjectSetup.BuildScene(ScenePath, "DroneRecoveryV4Training");
        }
    }
}
