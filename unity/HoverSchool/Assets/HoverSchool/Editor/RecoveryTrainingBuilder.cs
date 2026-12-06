using System;
using System.IO;
using System.Linq;
using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Policies;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class RecoveryTrainingBuilder
    {
        public const string ScenePath = "Assets/HoverSchool/Scenes/DroneRecoveryTraining.unity";
        public const string V3ScenePath = "Assets/HoverSchool/Scenes/DroneRecoveryV3Training.unity";

        [MenuItem("Hover School/Recovery training/Open V2 scene")]
        public static void Open()
        {
            Configure(false);
        }

        [MenuItem("Hover School/Recovery training/Open corrected V3 scene")]
        public static void OpenV3() => Configure(true);

        private static void Configure(bool v3)
        {
            if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play before opening a recovery training scene.");
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            string path = v3 ? V3ScenePath : ScenePath;
            if (!File.Exists(path) &&
                !AssetDatabase.CopyAsset("Assets/HoverSchool/Scenes/DroneTraining.unity", path))
                throw new IOException("Could not create the recovery training scene.");
            var scene = EditorSceneManager.OpenScene(path);
            var agent = scene.GetRootGameObjects().SelectMany(root => root.GetComponentsInChildren<DroneAgent>(true)).Single();
            agent.recoveryPolicy = true;
            agent.recoveryV4 = false;
            agent.recoveryV3 = v3;
            if (v3 && agent.GetComponent<GroundContactSensor>() == null)
                agent.gameObject.AddComponent<GroundContactSensor>();
            agent.interactivePlay = false;
            agent.MaxStep = RecoveryTask.EpisodePhysicsSteps;
            var behavior = agent.GetComponent<BehaviorParameters>();
            behavior.BehaviorName = v3 ? HoverRecoveryV3.BehaviorName : RecoveryTask.BehaviorName;
            behavior.Model = null;
            behavior.BehaviorType = BehaviorType.Default;
            behavior.BrainParameters.VectorObservationSize = RecoveryTask.ObservationCount;
            behavior.BrainParameters.NumStackedVectorObservations = 1;
            behavior.BrainParameters.ActionSpec = ActionSpec.MakeContinuous(4);
            var decisions = agent.GetComponent<DecisionRequester>();
            decisions.DecisionPeriod = 2;
            decisions.TakeActionsBetweenDecisions = true;
            foreach (var root in scene.GetRootGameObjects())
            {
                if (root.name == "Ground") root.transform.localScale = new Vector3(1000f, root.transform.localScale.y, 1000f);
                if (v3 && (root.name == "Ground" || root.name == "One metre launch pad") &&
                    root.GetComponent<TrainingGround>() == null) root.AddComponent<TrainingGround>();
            }
            if (v3 && !scene.GetRootGameObjects().Any(root => root.name == "Ground" && root.GetComponent<TrainingGround>() != null))
                throw new InvalidOperationException("V3 requires a marked physical ground collider.");
            EditorSceneManager.MarkSceneDirty(scene);
            EditorSceneManager.SaveScene(scene);
            Debug.Log($"HOVER_RECOVERY: {(v3 ? "V3" : "V2 (legacy)")} scene ready. " +
                (v3 ? "Start Train-Recovery-In-Unity.cmd, then press Play when Listening." : "Use -Task RecoveryV2 only for legacy runs."));
        }

        [MenuItem("Hover School/Recovery training/Build V2 player")]
        public static void Build()
        {
            Open();
            if (SceneManager.GetActiveScene().path != ScenePath)
                throw new InvalidOperationException("V2 scene setup was cancelled.");
            RecoveryChecks.Run();
            ProjectSetup.BuildScene(ScenePath, "DroneRecoveryTraining");
        }

        [MenuItem("Hover School/Recovery training/Build corrected V3 player")]
        public static void BuildV3()
        {
            OpenV3();
            if (SceneManager.GetActiveScene().path != V3ScenePath)
                throw new InvalidOperationException("V3 scene setup was cancelled.");
            RecoveryChecks.Run();
            RecoveryV3Checks.Run();
            ProjectSetup.BuildScene(V3ScenePath, "DroneRecoveryV3Training");
        }
    }
}
