using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class F450PhysicsChecks
    {
        [MenuItem("Hover School/Physics Lab/Run physics checks")]
        public static void Run()
        {
            if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play mode before running checks.");
            var scene = EditorSceneManager.NewPreviewScene();
            var world = scene.GetPhysicsScene();
            var results = new List<string>();
            try
            {
                if (!world.IsValid() || world == Physics.defaultPhysicsScene)
                    throw new InvalidOperationException("Checks require an isolated preview physics world.");
                var go = new GameObject("Test aircraft", typeof(Rigidbody), typeof(F450Physics));
                SceneManager.MoveGameObjectToScene(go, scene);
                var model = go.GetComponent<F450Physics>();
                model.InitializeBody();
                model.linearDrag = 0f;
                model.airDensityKgM3 = 0f;
                model.angularDrag = 0f;
                model.motorTimeConstantSeconds = 0f;
                float dt = 0.01f;

                Reset(model);
                for (int n = 0; n < 100; n++) { model.StepForces(dt); world.Simulate(dt); }
                Check(Mathf.Abs(model.Body.linearVelocity.y - Physics.gravity.y) < 0.03f,
                    "Gravity gives expected velocity after one second", results);

                Reset(model);
                model.SetAll(model.BalancedCommand(), true);
                for (int n = 0; n < 200; n++) { model.StepForces(dt); world.Simulate(dt); }
                Check(model.Body.linearVelocity.magnitude < 0.005f && model.Body.angularVelocity.magnitude < 0.005f,
                    "Equal weight-balancing forces maintain rest with no unbalanced torque", results);

                Reset(model);
                model.SetAll(1f, true);
                model.StepForces(dt); world.Simulate(dt);
                float predicted = (4f * model.maximumThrustPerMotorN / model.massKg + Physics.gravity.y) * dt;
                Check(Mathf.Abs(model.Body.linearVelocity.y - predicted) < 0.002f,
                    "Four full-thrust motors agree with F=ma", results);
                Check(model.Body.angularVelocity.magnitude < 0.005f,
                    "Symmetric thrust cancels tilt and yaw torque", results);

                Reset(model);
                model.SetCommand(0, 0.75f);
                model.StepForces(dt); world.Simulate(dt);
                var left = model.Body.angularVelocity;
                Check(left.x < 0f && left.z < 0f && left.y > 0f,
                    "Front-left thrust creates expected pitch/roll and reaction yaw", results);
                Reset(model);
                model.SetCommand(1, 0.75f);
                model.StepForces(dt); world.Simulate(dt);
                var right = model.Body.angularVelocity;
                Check(right.x < 0f && right.z > 0f && right.y < 0f,
                    "Front-right reverses roll and reaction yaw", results);

                Reset(model);
                model.motorTimeConstantSeconds = 0.08f;
                model.SetAll(1f);
                model.StepForces(dt);
                float expected = 4f * model.maximumThrustPerMotorN * (1f - Mathf.Exp(-dt / 0.08f));
                Check(Mathf.Abs(model.TotalThrustN - expected) < 0.0001f && model.TotalThrustN < 4f * model.maximumThrustPerMotorN,
                    "Motor lag follows the configured first-order step response", results);
                world.Simulate(dt);

                model.airDensityKgM3 = 1.225f;
                model.motorTimeConstantSeconds = 0f;
                Reset(model);
                Check(model.AirDragForce(Vector3.zero, Quaternion.identity) == Vector3.zero,
                    "Still air produces no drag at rest", results);
                float drag10 = model.AirDragForce(Vector3.up * 10f, Quaternion.identity).magnitude;
                float drag20 = model.AirDragForce(Vector3.up * 20f, Quaternion.identity).magnitude;
                Check(Mathf.Abs(drag20 / drag10 - 4f) < 0.0001f,
                    "Doubling airspeed quadruples the quadratic drag", results);

                bool dissipative = true;
                var rotation = Quaternion.Euler(23f, 51f, -17f);
                foreach (var velocity in new[] { Vector3.right, Vector3.left, Vector3.up, Vector3.down,
                    Vector3.forward, Vector3.back, new Vector3(3f, -4f, 5f) })
                    dissipative &= Vector3.Dot(model.AirDragForce(velocity, rotation), velocity) < 0f;
                Check(dissipative, "Drag opposes air-relative motion for positive and negative velocities", results);

                float narrow = model.AirDragForce(Vector3.right * 10f, Quaternion.identity).magnitude;
                float broad = model.AirDragForce(Vector3.right * 10f, Quaternion.Euler(0f, 0f, 90f)).magnitude;
                Check(Mathf.Abs(broad / narrow - model.dragAreaM2.y / model.dragAreaM2.x) < 0.0001f,
                    "Rotating the aircraft rotates its directional drag areas", results);

                model.windVelocityWorld = new Vector3(5f, 0f, 0f);
                Check(model.AirDragForce(model.windVelocityWorld, rotation).magnitude < 0.0001f
                    && model.AirDragForce(Vector3.zero, Quaternion.identity).x > 0f,
                    "Drag uses velocity relative to wind, including a stationary aircraft", results);
                model.windVelocityWorld = Vector3.zero;

                model.linearDrag = 0.08f;
                Reset(model);
                model.Body.useGravity = false;
                model.Body.linearVelocity = Vector3.up * 100f;
                float previousSpeed = 100f;
                bool slowsWithoutReversing = true;
                for (int n = 0; n < 500; n++)
                {
                    model.StepForces(0.02f); world.Simulate(0.02f);
                    float speed = model.Body.linearVelocity.y;
                    slowsWithoutReversing &= speed >= 0f && speed <= previousSpeed + 0.0001f;
                    previousSpeed = speed;
                }
                Check(slowsWithoutReversing && previousSpeed < 2f,
                    "A 100 m/s coast slows without reversing at the lab's 0.02 s timestep", results);

                Reset(model);
                model.Body.useGravity = true;
                model.SetAll(1f, true);
                for (int n = 0; n < 1000; n++) { model.StepForces(0.02f); world.Simulate(0.02f); }
                float upwardForce = 4f * model.maximumThrustPerMotorN - model.massKg * Physics.gravity.magnitude;
                float expectedClimb = TerminalSpeed(model, upwardForce);
                float measuredClimb = model.Body.linearVelocity.y;
                Check(Mathf.Abs(measuredClimb - expectedClimb) < 0.05f,
                    $"Level full-thrust climb settles at {measuredClimb:F2} m/s (equation: {expectedClimb:F2})", results);

                Reset(model);
                for (int n = 0; n < 1000; n++) { model.StepForces(0.02f); world.Simulate(0.02f); }
                float expectedFall = TerminalSpeed(model, model.massKg * Physics.gravity.magnitude);
                Check(Mathf.Abs(model.Body.linearVelocity.y + expectedFall) < 0.05f,
                    $"Level motors-off fall settles at {-model.Body.linearVelocity.y:F2} m/s (equation: {expectedFall:F2})", results);

                var prefab = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/HoverSchool/Prefabs/F450Estimated.prefab");
                var savedModel = prefab == null ? null : prefab.GetComponent<F450Physics>();
                Check(savedModel != null && savedModel.airDensityKgM3 > 0f && savedModel.dragAreaM2.y > 0f,
                    "The existing aircraft prefab loads with quadratic air resistance enabled", results);

                string repo = Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
                string output = Path.Combine(repo, "artifacts/hardware/physics-checks.txt");
                Directory.CreateDirectory(Path.GetDirectoryName(output));
                File.WriteAllLines(output, results);
                Debug.Log("F450_PHYSICS_CHECKS_PASSED: " + results.Count + " checks. " + output);
            }
            finally { EditorSceneManager.ClosePreviewScene(scene); }
        }

        private static void Reset(F450Physics model)
        {
            model.Body.position = new Vector3(0f, 10f, 0f);
            model.Body.rotation = Quaternion.identity;
            model.Body.linearVelocity = Vector3.zero;
            model.Body.angularVelocity = Vector3.zero;
            model.SetAll(0f, true);
            Physics.SyncTransforms();
        }

        private static float TerminalSpeed(F450Physics model, float drivingForce)
        {
            float k = 0.5f * model.airDensityKgM3 * model.dragAreaM2.y;
            float b = model.linearDrag;
            return (-b + Mathf.Sqrt(b * b + 4f * k * drivingForce)) / (2f * k);
        }

        private static void Check(bool condition, string description, List<string> results)
        {
            if (!condition) throw new InvalidOperationException("F450 physics check failed: " + description);
            results.Add("PASS: " + description);
        }
    }
}
