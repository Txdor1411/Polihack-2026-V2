using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class F450HoverChecks
    {
        [MenuItem("Hover School/Physics Lab/Run hover recovery checks")]
        public static void Run()
        {
            if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play mode before checking hover.");
            F450ControllerChecks.Run();
            var scene = EditorSceneManager.NewPreviewScene();
            var world = scene.GetPhysicsScene();
            var results = new List<string>();
            try
            {
                var go = new GameObject("Hover recovery test", typeof(Rigidbody), typeof(F450Physics), typeof(PitchController));
                SceneManager.MoveGameObjectToScene(go, scene);
                var model = go.GetComponent<F450Physics>();
                model.InitializeBody();
                go.GetComponent<PitchController>().SendMessage("Awake");
                var hover = go.AddComponent<HoverController>();
                hover.Initialize();
                hover.ResetHover();
                Advance(model, hover, world, 15f);
                Check(hover.PositionError < 0.01f && hover.Speed < 0.01f,
                    $"Hands-off hover for 15 s: error {hover.PositionError:F4} m, speed {hover.Speed:F4} m/s", results);

                Vector3[] directions = { Vector3.right, Vector3.left, Vector3.forward, Vector3.back, Vector3.up, Vector3.down };
                string[] names = { "right", "left", "forward", "back", "up", "down" };
                foreach (float force in new[] { 5f, 10f })
                {
                    for (int i = 0; i < directions.Length; i++)
                    {
                        hover.ResetHover();
                        hover.Push(directions[i], force, 0.2f);
                        var motion = Advance(model, hover, world, 10f);
                        Check(motion.peakError > 0.05f && motion.minimumHeight > 0.15f
                            && hover.PositionError < 0.06f && hover.Speed < 0.06f,
                            $"{force:F0} N {names[i]} push: peak {motion.peakError:F3} m, final {hover.PositionError:F4} m, speed {hover.Speed:F4} m/s, lowest {motion.minimumHeight:F3} m", results);
                    }
                }

                for (int axis = 0; axis < 3; axis++)
                {
                    hover.ResetHover();
                    model.Body.AddTorque((axis == 0 ? Vector3.right : axis == 1 ? Vector3.up : Vector3.forward) * 0.015f, ForceMode.Impulse);
                    Advance(model, hover, world, 10f);
                    float angle = Quaternion.Angle(model.Body.rotation, Quaternion.identity);
                    Check(angle < 2f && model.Body.angularVelocity.magnitude < 0.05f && hover.PositionError < 0.06f,
                        $"Angular disturbance on axis {axis} recovers: angle {angle:F3} deg, position {hover.PositionError:F4} m", results);
                }

                hover.ResetHover();
                model.Body.rotation = Quaternion.Euler(0f, 90f, 0f);
                hover.HoverHere();
                hover.Push(new Vector3(1f, 0.5f, -1f), 10f, 0.2f);
                Advance(model, hover, world, 10f);
                Check(hover.PositionError < 0.06f && Quaternion.Angle(model.Body.rotation, Quaternion.Euler(0f, 90f, 0f)) < 2f,
                    "Diagonal push at a 90-degree heading recovers position and yaw", results);

                hover.ResetHover();
                model.linearDrag = 0f;
                model.airDensityKgM3 = 0f;
                model.angularDrag = 0f;
                model.Body.linearVelocity = new Vector3(1.5f, -0.75f, -1f);
                Advance(model, hover, world, 12f);
                Check(hover.PositionError < 0.06f && hover.Speed < 0.06f,
                    $"Three-axis initial motion stops without drag: error {hover.PositionError:F4} m, speed {hover.Speed:F4} m/s", results);
                model.linearDrag = 0.08f;
                model.airDensityKgM3 = 1.225f;
                model.angularDrag = 0.002f;

                hover.ResetHover();
                for (int i = 0; i < 4; i++)
                {
                    hover.Push(directions[i], 10f, 0.2f);
                    Advance(model, hover, world, 0.8f);
                }
                Advance(model, hover, world, 12f);
                Check(hover.PositionError < 0.06f && hover.Speed < 0.06f,
                    "Repeated pushes during recovery still return to the original hover point", results);

                hover.ResetHover();
                model.Body.position += Vector3.right;
                model.Body.linearVelocity = Vector3.forward;
                Vector3 movingPosition = model.Body.position;
                Vector3 movingVelocity = model.Body.linearVelocity;
                hover.HoverHere();
                Check(model.Body.position == movingPosition && model.Body.linearVelocity == movingVelocity,
                    "Hover here captures a new target without resetting position or velocity", results);
                Advance(model, hover, world, 10f);
                Check(hover.PositionError < 0.06f && hover.Speed < 0.06f,
                    "The captured hover point is held after stopping existing motion", results);

                var oldPitch = go.GetComponent<PitchController>();
                oldPitch.enabled = true;
                hover.StepControl(0.02f);
                model.StepForces(0.02f);
                world.Simulate(0.02f);
                Check(!oldPitch.enabled, "The old pitch exercise cannot compete for motor commands", results);
                hover.StopMotors();
                float previousHeight = model.Body.position.y;
                Advance(model, hover, world, 1f);
                bool stopped = !hover.IsHolding && model.Body.position.y < previousHeight - 0.5f;
                for (int i = 0; i < 4; i++) stopped &= model.Command(i) == 0f;
                Check(stopped, "Motors off stays off; no hidden position or velocity locking", results);
                hover.ResetHover();
                Check(hover.IsHolding && hover.PositionError < 0.001f && hover.Speed < 0.001f,
                    "Reset hover restores the start point and resumes control", results);

                string repo = Path.GetFullPath(Path.Combine(Application.dataPath, "../../.."));
                string output = Path.Combine(repo, "artifacts/hardware/hover-checks.txt");
                File.WriteAllLines(output, results);
                Debug.Log("F450_HOVER_CHECKS_PASSED: " + results.Count + " checks. " + output);
            }
            finally { EditorSceneManager.ClosePreviewScene(scene); }
        }

        private static (float peakError, float minimumHeight) Advance(F450Physics model, HoverController hover, PhysicsScene world, float seconds)
        {
            const float dt = 0.02f;
            float peakError = hover.PositionError;
            float minimumHeight = model.Body.position.y;
            for (int i = 0; i < Mathf.RoundToInt(seconds / dt); i++)
            {
                hover.StepControl(dt);
                model.StepForces(dt);
                world.Simulate(dt);
                if (float.IsNaN(model.Body.position.sqrMagnitude)) throw new InvalidOperationException("Hover state became non-finite.");
                for (int motor = 0; motor < 4; motor++)
                {
                    float command = model.Command(motor);
                    if (float.IsNaN(command) || command < 0f || command > 1f)
                        throw new InvalidOperationException("Hover command left its permitted range.");
                }
                peakError = Mathf.Max(peakError, hover.PositionError);
                minimumHeight = Mathf.Min(minimumHeight, model.Body.position.y);
            }
            return (peakError, minimumHeight);
        }

        private static void Check(bool condition, string description, List<string> results)
        {
            if (!condition) throw new InvalidOperationException("F450 hover check failed: " + description);
            results.Add("PASS: " + description);
        }
    }
}
