using System;
using System.IO;
using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Policies;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace HoverSchool.Editor
{
    public static class ProjectSetup
    {
        private const string ScenePath = "Assets/HoverSchool/Scenes/ConnectionCheck.unity";

        [MenuItem("Hover School/Open Connection Check")]
        public static void EnsureConnectionCheckScene()
        {
            if (File.Exists(ScenePath))
            {
                EditorSceneManager.OpenScene(ScenePath);
                return;
            }
            Directory.CreateDirectory("Assets/HoverSchool/Scenes");
            Directory.CreateDirectory("Assets/HoverSchool/Materials");
            AssetDatabase.Refresh();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            var floor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            floor.name = "Diagnostic runway";
            floor.transform.position = new Vector3(0, -0.15f, 0);
            floor.transform.localScale = new Vector3(10, 0.2f, 2);
            floor.GetComponent<Renderer>().sharedMaterial = MakeMaterial("Runway", new Color(0.09f, 0.16f, 0.22f));

            var goal = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            goal.name = "Target";
            goal.transform.localScale = new Vector3(0.75f, 0.025f, 0.75f);
            goal.GetComponent<Renderer>().sharedMaterial = MakeMaterial("Target", new Color(0.3f, 0.9f, 0.65f));

            var learner = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            learner.name = "ConnectionCheck Agent (not a drone)";
            learner.transform.localScale = Vector3.one * 0.6f;
            learner.transform.position = new Vector3(-3, 0.35f, 0);
            learner.GetComponent<Renderer>().sharedMaterial = MakeMaterial("Learner", new Color(1f, 0.65f, 0.25f));
            var behavior = learner.AddComponent<BehaviorParameters>();
            behavior.BehaviorName = "ConnectionCheck";
            behavior.BrainParameters.VectorObservationSize = 2;
            behavior.BrainParameters.NumStackedVectorObservations = 1;
            behavior.BrainParameters.ActionSpec = ActionSpec.MakeContinuous(1);
            behavior.BehaviorType = BehaviorType.Default;
            var agent = learner.AddComponent<ConnectionCheckAgent>();
            agent.targetMarker = goal.transform;
            agent.MaxStep = 64;
            var requester = learner.AddComponent<DecisionRequester>();
            requester.DecisionPeriod = 1;
            requester.TakeActionsBetweenDecisions = true;

            var cameraObject = new GameObject("Main Camera", typeof(Camera));
            cameraObject.tag = "MainCamera";
            cameraObject.transform.position = new Vector3(0, 7, -8);
            cameraObject.transform.LookAt(Vector3.zero);
            var camera = cameraObject.GetComponent<Camera>();
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.04f, 0.08f, 0.12f);
            camera.orthographic = true;
            camera.orthographicSize = 4;
            var light = new GameObject("Sun", typeof(Light));
            light.transform.rotation = Quaternion.Euler(45, -30, 0);
            light.GetComponent<Light>().type = LightType.Directional;
            light.GetComponent<Light>().intensity = 1.2f;
            RenderSettings.ambientLight = new Color(0.4f, 0.4f, 0.4f);

            PlayerSettings.companyName = "Hover School";
            PlayerSettings.productName = "Hover School - Reinforcement Learning";
            PlayerSettings.runInBackground = true;
            PlayerSettings.defaultIsNativeResolution = false;
            PlayerSettings.defaultScreenWidth = 960;
            PlayerSettings.defaultScreenHeight = 540;
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            EditorSettings.serializationMode = SerializationMode.ForceText;
            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            AssetDatabase.SaveAssets();
            Debug.Log("HOVER_SCHOOL: Connection check scene ready.");
        }

        [MenuItem("Hover School/Build Connection Check (Windows)")]
        public static void BuildConnectionCheck()
        {
            EnsureConnectionCheckScene();
            var repoRoot = Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
            var output = Path.Combine(repoRoot, "artifacts/unity/build/ConnectionCheck.exe");
            Directory.CreateDirectory(Path.GetDirectoryName(output));
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = output,
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.Development
            });
            if (report.summary.result != BuildResult.Succeeded)
                throw new Exception("Connection check build failed: " + report.summary.result);
            Debug.Log("HOVER_SCHOOL: Built " + output);
        }

        private static Material MakeMaterial(string name, Color color)
        {
            string path = "Assets/HoverSchool/Materials/" + name + ".mat";
            var existing = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (existing != null) return existing;
            var material = new Material(Shader.Find("Standard")) { color = color };
            AssetDatabase.CreateAsset(material, path);
            return material;
        }
    }
}
