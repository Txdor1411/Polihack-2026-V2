using System;
using System.IO;
using System.Linq;
using Unity.InferenceEngine;
using Unity.MLAgents.Policies;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace HoverSchool.Editor
{
    public static class DronePlaygroundBuilder
    {
        public const string ScenePath = "Assets/HoverSchool/LocalPlayground/DronePlayground.unity";
        private const string ModelPath = "Assets/HoverSchool/LocalPlayground/F450Hover.onnx";

        [MenuItem("Hover School/Play trained drone")]
        public static void Open() => Open(false);

        [MenuItem("Hover School/Play original hover (150k)")]
        public static void OpenOriginalHover() => Open(true);

        private static void Open(bool originalHover)
        {
            if (EditorApplication.isPlaying)
                throw new InvalidOperationException("Stop Play before loading the trained playground.");
            if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            string repo = ProjectSetup.RepositoryRoot;
            string results = Path.Combine(repo, "artifacts/unity/results");
            var modelFile = originalHover
                ? new FileInfo(Path.Combine(results, "f450-hover-20261201-012636/F450Hover/F450Hover-150095.onnx"))
                : Directory.Exists(results)
                ? new DirectoryInfo(results).GetDirectories()
                    .Where(run => run.Name.StartsWith("f450-hover-") || run.Name.StartsWith("f450-recovery-v2-") || run.Name.StartsWith("f450-recovery-v3-") || run.Name.StartsWith("f450-recovery-v4-"))
                    .SelectMany(run => run.GetDirectories())
                    .Where(behavior => behavior.Name == "F450Hover" || behavior.Name == RecoveryTask.BehaviorName || behavior.Name == HoverRecoveryV3.BehaviorName || behavior.Name == HoverRecoveryV4.BehaviorName)
                    .SelectMany(behavior => behavior.GetFiles(behavior.Name + "-*.onnx"))
                    .OrderByDescending(file => file.LastWriteTimeUtc).FirstOrDefault()
                : null;
            if (modelFile == null || !modelFile.Exists)
                throw new FileNotFoundException(originalHover
                    ? "The original evaluated F450Hover-150095.onnx checkpoint is missing. No other model was substituted."
                    : "No exported F450 checkpoint found under artifacts/unity/results.");

            Directory.CreateDirectory(Path.GetDirectoryName(ModelPath));
            File.Copy(modelFile.FullName, ModelPath, true);
            AssetDatabase.ImportAsset(ModelPath, ImportAssetOptions.ForceSynchronousImport);
            var model = AssetDatabase.LoadAssetAtPath<ModelAsset>(ModelPath);
            if (model == null) throw new InvalidOperationException("Unity could not import the saved ONNX policy.");
            if (!File.Exists(ScenePath) &&
                !AssetDatabase.CopyAsset("Assets/HoverSchool/Scenes/DroneTraining.unity", ScenePath))
                throw new IOException("Could not create the local playground scene.");
            var scene = EditorSceneManager.OpenScene(ScenePath);
            var agent = scene.GetRootGameObjects()
                .SelectMany(root => root.GetComponentsInChildren<DroneAgent>(true)).SingleOrDefault();
            if (agent == null) throw new InvalidOperationException("The playground needs a DroneAgent.");
            var behavior = agent.GetComponent<BehaviorParameters>();
            bool recovery = modelFile.Directory.Name != "F450Hover";
            agent.recoveryPolicy = recovery;
            agent.recoveryV3 = modelFile.Directory.Name == HoverRecoveryV3.BehaviorName;
            agent.recoveryV4 = modelFile.Directory.Name == HoverRecoveryV4.BehaviorName;
            behavior.BehaviorName = modelFile.Directory.Name;
            behavior.BrainParameters.VectorObservationSize = agent.recoveryV4 ? HoverRecoveryV4.ObservationCount : recovery ? RecoveryTask.ObservationCount : 16;
            behavior.DeterministicInference = true;
            behavior.Model = model;
            behavior.InferenceDevice = InferenceDevice.Burst;
            behavior.BehaviorType = BehaviorType.InferenceOnly;
            agent.interactivePlay = true;
            agent.MaxStep = 0; // Continuous play: a training time limit would hide slow drift.
            foreach (var controller in agent.GetComponents<HoverController>()) controller.enabled = false;
            foreach (var controller in agent.GetComponents<PitchController>()) controller.enabled = false;
            var ui = agent.GetComponent<DronePlaygroundUI>();
            if (ui == null) ui = agent.gameObject.AddComponent<DronePlaygroundUI>();
            ui.checkpointLabel = Path.GetFileNameWithoutExtension(modelFile.Name)
                .Substring(modelFile.Directory.Name.Length + 1) + " steps";
            ui.runLabel = modelFile.Directory.Parent.Name;
            ui.labCamera = Camera.main;
            ui.pushForceNewtons = 1f;
            foreach (var root in scene.GetRootGameObjects())
                if (root.name == "Ground") root.transform.localScale = new Vector3(1000f, root.transform.localScale.y, 1000f);
            if (ui.labCamera != null) ui.labCamera.farClipPlane = 5000f;
            EditorSceneManager.MarkSceneDirty(scene);
            EditorSceneManager.SaveScene(scene);
            AssetDatabase.SaveAssets();
            Selection.activeGameObject = agent.gameObject;
            Debug.Log("HOVER_PLAY: Ready: " + ui.runLabel + " / " + ui.checkpointLabel +
                ". Press Play. Inference only; W/A/S/D + Q/E push, R reset, Space pause.");
        }
    }
}
