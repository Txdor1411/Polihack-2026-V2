using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class F450ControllerChecks
    {
        [MenuItem("Hover School/Physics Lab/Run controller checks")]
        public static void Run()
        {
            if (EditorApplication.isPlaying)
                throw new InvalidOperationException("Stop Play mode before running checks.");

            F450PhysicsChecks.Run();
            var scene = EditorSceneManager.NewPreviewScene();
            var world = scene.GetPhysicsScene();
            var results = new List<string>();
            try
            {
                if (!world.IsValid() || world == Physics.defaultPhysicsScene)
                    throw new InvalidOperationException("Checks require an isolated preview physics world.");

                var go = new GameObject("Controller test aircraft", typeof(Rigidbody), typeof(F450Physics), typeof(PitchController));
                SceneManager.MoveGameObjectToScene(go, scene);
                var model = go.GetComponent<F450Physics>();
                var controller = go.GetComponent<PitchController>();
                model.InitializeBody();
                // Editor preview scenes do not run the normal Play-mode lifecycle.
                controller.SendMessage("Awake");

                foreach (float initialSpeed in new[] { 1f, -1f })
                {
                    Reset(model, controller, Quaternion.identity, Vector3.forward * initialSpeed, false);
                    controller.SendMessage("FixedUpdate");
                    Check(ReadFloat(controller, "speedTargetPitchDegrees") * initialSpeed < 0f,
                        $"Initial {initialSpeed:+0.0;-0.0} m/s motion requests opposing pitch", results);
                    Advance(model, controller, world, 6f);
                    float finalSpeed = model.Body.linearVelocity.z;
                    Check(Mathf.Abs(finalSpeed) < 0.05f,
                        $"Brakes {initialSpeed:+0.0;-0.0} m/s to {finalSpeed:F4} m/s in 6 s with translational drag disabled", results);
                }

                Reset(model, controller, Quaternion.Euler(0f, 90f, 0f), Vector3.right, false);
                Advance(model, controller, world, 6f);
                Check(Mathf.Abs(model.Body.linearVelocity.x) < 0.05f,
                    $"A 90-degree heading brakes world-X motion to {model.Body.linearVelocity.x:F4} m/s", results);

                Reset(model, controller, Quaternion.identity, Vector3.forward, false);
                SetFloat(controller, "kp", 0.5f);
                SetFloat(controller, "kd", 0.1f);
                Advance(model, controller, world, 6f);
                Check(Mathf.Abs(model.Body.linearVelocity.z) < 0.05f,
                    $"Observed trial gains Kp=0.5/Kd=0.1 also brake to {model.Body.linearVelocity.z:F4} m/s", results);

                var tiltedHeading = Quaternion.Euler(10f, 120f, 0f);
                var horizontalHeading = Quaternion.Euler(0f, 120f, 0f) * Vector3.forward;
                Reset(model, controller, tiltedHeading, horizontalHeading + Vector3.down * 3f, false);
                controller.SendMessage("FixedUpdate");
                Check(Mathf.Abs(controller.ForwardSpeedMps - 1f) < 0.0001f,
                    "Descending while tilted does not contaminate the horizontal forward-speed reading", results);

                Reset(model, controller, Quaternion.identity, Vector3.forward * 100f, false);
                controller.SendMessage("FixedUpdate");
                bool boundedCommands = true;
                for (int i = 0; i < 4; i++)
                    boundedCommands &= model.Command(i) >= 0f && model.Command(i) <= 1f;
                Check(Mathf.Abs(ReadFloat(controller, "speedTargetPitchDegrees") + 10f) < 0.001f && boundedCommands,
                    "Large speed errors respect the 10-degree tilt limit and motor bounds", results);

                Reset(model, controller, Quaternion.identity, Vector3.forward, false);
                SetBool(controller, "controlForwardSpeed", false);
                SetFloat(controller, "targetPitchDegrees", 5f);
                Advance(model, controller, world, 4f);
                Check(Mathf.Abs(ReadFloat(controller, "pitchDegrees") - 5f) < 0.5f,
                    "Manual pitch mode still tracks +5 degrees with speed control disabled", results);

                Reset(model, controller, Quaternion.identity, Vector3.zero, true);
                SetFloat(controller, "targetForwardSpeedMps", 1f);
                var trace = new List<string> { "time_s,target_mps,forward_mps,pitch_deg" };
                Advance(model, controller, world, 4f, trace, 0f);
                float movingSpeed = model.Body.linearVelocity.z;
                SetFloat(controller, "targetForwardSpeedMps", 0f);
                Advance(model, controller, world, 6f, trace, 4f);
                float stoppedSpeed = model.Body.linearVelocity.z;
                Check(movingSpeed > 0.6f && movingSpeed < 1.1f && Mathf.Abs(stoppedSpeed) < 0.05f,
                    $"With default drag: target 1 gives {movingSpeed:F4} m/s; target 0 then gives {stoppedSpeed:F4} m/s", results);

                controller.SendMessage("OnDisable");
                bool zeroCommands = true;
                for (int i = 0; i < 4; i++) zeroCommands &= model.Command(i) == 0f;
                Check(zeroCommands, "The disable handler releases all four motor commands to zero", results);

                string repo = Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
                string output = Path.Combine(repo, "artifacts/hardware/controller-checks.txt");
                Directory.CreateDirectory(Path.GetDirectoryName(output));
                File.WriteAllLines(output, results);
                File.WriteAllLines(Path.Combine(repo, "artifacts/hardware/forward-speed-response.csv"), trace);
                Debug.Log("F450_CONTROLLER_CHECKS_PASSED: " + results.Count + " checks. " + output);
            }
            finally { EditorSceneManager.ClosePreviewScene(scene); }
        }

        private static void Reset(F450Physics model, PitchController controller, Quaternion rotation, Vector3 velocity, bool drag)
        {
            model.InitializeBody();
            model.airDensityKgM3 = drag ? 1.225f : 0f;
            model.linearDrag = drag ? 0.08f : 0f;
            model.windVelocityWorld = Vector3.zero;
            model.Body.position = new Vector3(0f, 10f, 0f);
            model.Body.rotation = rotation;
            model.Body.linearVelocity = velocity;
            model.Body.angularVelocity = Vector3.zero;
            model.SetAll(model.BalancedCommand(), true);
            SetBool(controller, "controlForwardSpeed", true);
            SetFloat(controller, "targetForwardSpeedMps", 0f);
            SetFloat(controller, "targetPitchDegrees", 0f);
            SetFloat(controller, "kp", 0.2f);
            SetFloat(controller, "kd", 0.08f);
            Physics.SyncTransforms();
        }

        private static void Advance(F450Physics model, PitchController controller, PhysicsScene world, float seconds,
            List<string> trace = null, float offset = 0f)
        {
            const float dt = 0.02f;
            for (int i = 0; i < Mathf.RoundToInt(seconds / dt); i++)
            {
                controller.SendMessage("FixedUpdate");
                model.StepForces(dt);
                world.Simulate(dt);
                if (trace != null)
                    trace.Add(string.Join(",", new[] {
                        (offset + (i + 1) * dt).ToString("F3", CultureInfo.InvariantCulture),
                        controller.TargetForwardSpeedMps.ToString("F4", CultureInfo.InvariantCulture),
                        model.Body.linearVelocity.z.ToString("F6", CultureInfo.InvariantCulture),
                        ReadFloat(controller, "pitchDegrees").ToString("F4", CultureInfo.InvariantCulture)
                    }));
            }
        }

        private static void SetFloat(PitchController controller, string name, float value)
        {
            using (var data = new SerializedObject(controller))
            {
                data.FindProperty(name).floatValue = value;
                data.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        private static void SetBool(PitchController controller, string name, bool value)
        {
            using (var data = new SerializedObject(controller))
            {
                data.FindProperty(name).boolValue = value;
                data.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        private static float ReadFloat(PitchController controller, string name)
        {
            using (var data = new SerializedObject(controller)) return data.FindProperty(name).floatValue;
        }

        private static void Check(bool condition, string description, List<string> results)
        {
            if (!condition) throw new InvalidOperationException("F450 controller check failed: " + description);
            results.Add("PASS: " + description);
        }
    }
}
