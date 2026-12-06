using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class F450LabBuilder
    {
        public const string ScenePath = "Assets/HoverSchool/Scenes/F450PhysicsLab.unity";
        private const string PrefabPath = "Assets/HoverSchool/Prefabs/F450Estimated.prefab";

        // CLI entry point used on a temporary project copy, keeping the user's open scene intact.
        public static void CreateAndVerify()
        {
            CreateOrOpen();
            F450PhysicsChecks.Run();
            string repo = Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
            string previewPath = Path.Combine(repo, "artifacts/hardware/f450-model-preview.png");
            var camera = Camera.main;
            var target = new RenderTexture(1280, 720, 24);
            var previousActive = RenderTexture.active;
            camera.targetTexture = target;
            camera.Render();
            RenderTexture.active = target;
            var image = new Texture2D(1280, 720, TextureFormat.RGB24, false);
            image.ReadPixels(new Rect(0, 0, 1280, 720), 0, 0);
            image.Apply();
            Directory.CreateDirectory(Path.GetDirectoryName(previewPath));
            File.WriteAllBytes(previewPath, image.EncodeToPNG());
            camera.targetTexture = null;
            RenderTexture.active = previousActive;
            target.Release();
            UnityEngine.Object.DestroyImmediate(target);
            UnityEngine.Object.DestroyImmediate(image);
            Debug.Log("F450_PREVIEW_SAVED: " + previewPath);
        }

        [MenuItem("Hover School/Physics Lab/Create or open F450 lab")]
        public static void CreateOrOpen()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (File.Exists(ScenePath))
            {
                EditorSceneManager.OpenScene(ScenePath);
                return;
            }
            Directory.CreateDirectory("Assets/HoverSchool/Prefabs");
            Directory.CreateDirectory("Assets/HoverSchool/Materials/F450");
            AssetDatabase.Refresh();
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var dark = Material("Frame", new Color(0.13f, 0.16f, 0.19f));
            var front = Material("Front", new Color(0.9f, 0.28f, 0.12f));
            var silver = Material("Motor", new Color(0.58f, 0.62f, 0.67f));
            var prop = Material("Propeller", new Color(0.12f, 0.16f, 0.20f));
            var green = Material("Circuit", new Color(0.05f, 0.36f, 0.23f));
            var yellow = Material("Battery", new Color(0.95f, 0.66f, 0.12f));
            var floorMaterial = Material("Floor", new Color(0.14f, 0.19f, 0.24f));

            var root = new GameObject("F450 - estimated 0.80 kg");
            root.transform.position = new Vector3(0f, 0.6f, 0f);
            var rigidbody = root.AddComponent<Rigidbody>();
            rigidbody.interpolation = RigidbodyInterpolation.Interpolate;
            rigidbody.collisionDetectionMode = CollisionDetectionMode.ContinuousDynamic;
            var physics = root.AddComponent<F450Physics>();
            Primitive(root.transform, "Lower centre plate (approximate)", PrimitiveType.Cube,
                new Vector3(0, -0.012f, 0), new Vector3(0.13f, 0.003f, 0.13f), dark, true);
            Primitive(root.transform, "Upper centre plate (approximate)", PrimitiveType.Cube,
                new Vector3(0, 0.025f, 0), new Vector3(0.12f, 0.003f, 0.12f), dark, true);
            Primitive(root.transform, "Gens Ace 3S 2200 - 106.5 x 35 x 21.5 mm", PrimitiveType.Cube,
                new Vector3(0, -0.027f, 0), new Vector3(0.035f, 0.0215f, 0.1065f), yellow, true);
            Primitive(root.transform, "MicoAir FC + ESC - approximate stack", PrimitiveType.Cube,
                new Vector3(0, 0.040f, 0), new Vector3(0.036f, 0.020f, 0.036f), green, false);
            Primitive(root.transform, "Forward marker (+Z)", PrimitiveType.Cube,
                new Vector3(0, 0.030f, 0.060f), new Vector3(0.025f, 0.006f, 0.015f), front, false);

            var armAsset = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/HoverSchool/Models/PrintedArm.obj");
            if (armAsset == null) throw new InvalidOperationException("Import PrintedArm.obj before building the lab.");
            string[] labels = { "FL", "FR", "BR", "BL" };
            for (int i = 0; i < 4; i++)
            {
                Vector3 motor = physics.MotorPosition(i);
                Vector3 radial = new Vector3(motor.x, 0f, motor.z).normalized;
                var arm = (GameObject)PrefabUtility.InstantiatePrefab(armAsset);
                arm.name = labels[i] + " - printed arm";
                arm.transform.SetParent(root.transform, false);
                arm.transform.localPosition = new Vector3(motor.x, 0.020f, motor.z);
                arm.transform.localRotation = Quaternion.LookRotation(radial, Vector3.up);
                foreach (var renderer in arm.GetComponentsInChildren<Renderer>())
                    renderer.sharedMaterial = i < 2 ? front : dark;
                var collision = Primitive(root.transform, labels[i] + " arm collision proxy", PrimitiveType.Cube,
                    radial * 0.135f, new Vector3(0.023f, 0.025f, 0.18f), dark, true);
                collision.transform.localRotation = Quaternion.LookRotation(radial, Vector3.up);
                collision.GetComponent<Renderer>().enabled = false;
                Primitive(root.transform, labels[i] + " landing foot", PrimitiveType.Cube,
                    new Vector3(motor.x, -0.024f, motor.z), new Vector3(0.018f, 0.008f, 0.024f), dark, true);
                Primitive(root.transform, labels[i] + " 2212 motor", PrimitiveType.Cylinder,
                    new Vector3(motor.x, 0.032f, motor.z), new Vector3(0.028f, 0.012f, 0.028f), silver, true);
                var hub = new GameObject(labels[i] + " 1045 prop - 254 mm diameter");
                hub.transform.SetParent(root.transform, false);
                hub.transform.localPosition = motor;
                // Thin visual blade envelope; no aerodynamic mesh or blade collider.
                Primitive(hub.transform, "Blade envelope", PrimitiveType.Cube,
                    Vector3.zero, new Vector3(0.254f, 0.0025f, 0.018f), prop, false);
                Primitive(hub.transform, "Hub", PrimitiveType.Cylinder,
                    Vector3.zero, new Vector3(0.014f, 0.005f, 0.014f), silver, false);
                physics.propellerVisuals[i] = hub.transform;
            }
            physics.InitializeBody();
            PrefabUtility.SaveAsPrefabAsset(root, PrefabPath);

            Primitive(null, "Ground", PrimitiveType.Cube, new Vector3(0, -0.035f, 0),
                new Vector3(12, 0.05f, 12), floorMaterial, true);
            Primitive(null, "One metre launch pad", PrimitiveType.Cylinder,
                Vector3.zero, new Vector3(1f, 0.002f, 1f), dark, false);
            var cameraObject = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener));
            cameraObject.tag = "MainCamera";
            var camera = cameraObject.GetComponent<Camera>();
            camera.nearClipPlane = 0.01f;
            camera.farClipPlane = 200f;
            camera.fieldOfView = 47f;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.055f, 0.09f, 0.13f);
            camera.transform.position = root.transform.position + new Vector3(0.95f, 0.72f, -1.05f);
            camera.transform.LookAt(root.transform.position);
            var light = new GameObject("Sun", typeof(Light));
            light.transform.rotation = Quaternion.Euler(45f, -35f, 0f);
            light.GetComponent<Light>().type = LightType.Directional;
            light.GetComponent<Light>().intensity = 1.4f;
            RenderSettings.ambientLight = new Color(0.55f, 0.55f, 0.6f);
            var ui = new GameObject("Experiment controls", typeof(F450LabUI)).GetComponent<F450LabUI>();
            ui.aircraft = physics;
            ui.labCamera = camera;
            EditorSceneManager.SaveScene(scene, ScenePath);
            AssetDatabase.SaveAssets();
            Selection.activeGameObject = root;
            if (SceneView.lastActiveSceneView != null) SceneView.lastActiveSceneView.FrameSelected();
            Debug.Log("F450_LAB_READY: " + ScenePath);
        }

        private static Material Material(string name, Color colour)
        {
            string path = "Assets/HoverSchool/Materials/F450/" + name + ".mat";
            var existing = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (existing != null) return existing;
            var result = new Material(Shader.Find("Standard")) { color = colour };
            AssetDatabase.CreateAsset(result, path);
            return result;
        }

        private static GameObject Primitive(Transform parent, string name, PrimitiveType type,
            Vector3 position, Vector3 scale, Material material, bool collider)
        {
            var go = GameObject.CreatePrimitive(type);
            go.name = name;
            if (parent != null) go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().sharedMaterial = material;
            if (!collider) UnityEngine.Object.DestroyImmediate(go.GetComponent<Collider>());
            return go;
        }
    }
}
