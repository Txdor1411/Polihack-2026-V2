using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using Unity.MLAgents.Sensors;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace HoverSchool.Editor
{
    public static class RecoveryChecks
    {
        [MenuItem("Hover School/Recovery training/Run V2 contract checks")]
        public static void Run()
        {
            if (EditorApplication.isPlaying) throw new InvalidOperationException("Stop Play before running checks.");
            var results = new List<string>();
            var randomState = UnityEngine.Random.state;
            var scene = EditorSceneManager.NewPreviewScene();
            string path = Path.GetFullPath(Path.Combine(Application.dataPath, "../../../artifacts/unity/recovery-checks.txt"));
            try
            {
                const float hover = .49f;
                Check(RecoveryTask.MotorCommand(-1f, hover) == 0f &&
                    RecoveryTask.MotorCommand(0f, hover) == hover && RecoveryTask.MotorCommand(1f, hover) == 1f,
                    "V2 motor range includes off, nominal hover and full thrust", results);
                bool bounded = true;
                float previous = -1f;
                for (int i = -200; i <= 200; i++)
                {
                    float command = RecoveryTask.MotorCommand(i / 100f, hover);
                    bounded &= command >= 0f && command <= 1f && command >= previous;
                    previous = command;
                }
                Check(bounded, "Motor mapping is monotonic and clamped outside the action range", results);
                float ideal = RecoveryTask.RewardRate(0, 0, 1, 1, 0);
                Check(Mathf.Abs(ideal - 1f) < .0001f, "Perfect settled heading earns one reward unit per second", results);
                Check(RecoveryTask.RewardRate(0, 0, 1, 0, 0) < ideal &&
                    RecoveryTask.RewardRate(0, 0, 1, -1, 0) < RecoveryTask.RewardRate(0, 0, 1, 0, 0),
                    "90 and 180 degree heading errors reduce reward", results);
                Check(RecoveryTask.RewardRate(0, 0, 1, 1, 1f) < ideal,
                    "Spinning while otherwise hovering reduces reward", results);
                Check(RecoveryTask.RewardRate(.5f, 0, 1, 1, 0) < RecoveryTask.RewardRate(.05f, 0, 1, 1, 0)
                    && RecoveryTask.RewardRate(0, .2f, 1, 1, 0) < ideal,
                    "Position drift and motion reduce reward", results);
                Vector3 integral = Vector3.zero;
                for (int i = 0; i < 5000; i++) integral = RecoveryTask.IntegrateError(integral, Vector3.right * .1f, 0, 1, .02f);
                Check(integral.x > 1.99f && integral.magnitude <= 2.0001f,
                    "Persistent offset is remembered with bounded integral windup", results);
                Check(RecoveryTask.IntegrateError(integral, Vector3.right * 5, 0, 1, .02f) == Vector3.zero &&
                    RecoveryTask.IntegrateError(integral, Vector3.zero, 0, -1, .02f) == Vector3.zero,
                    "Position memory resets during wide excursions or tumbles", results);
                Check(RecoveryTask.Failure(true, false, new Vector3(10000, -10, 0), Vector3.zero,
                    Vector3.up * 20, 10000, -1) == null,
                    "V1 playground keeps control beyond distance/altitude/tilt limits", results);
                Check(RecoveryTask.Failure(true, true, new Vector3(10000, -10, 0), Vector3.zero,
                    Vector3.up * 20, 10000, -1) == null,
                    "V2 playground keeps control beyond distance/altitude/tilt limits", results);
                Check(RecoveryTask.Failure(false, true, Vector3.up * 8, Vector3.zero, Vector3.zero, 10, -1) == null,
                    "V2 training allows inverted states and recovery beyond two metres", results);
                Check(RecoveryTask.Failure(false, false, Vector3.up * 2, Vector3.zero, Vector3.zero, 3, 1) != null &&
                    RecoveryTask.Failure(false, false, Vector3.up * 2, Vector3.zero, Vector3.zero, 0, -1) != null,
                    "Original V1 training termination contract remains intact", results);
                Check(RecoveryTask.Failure(false, true, Vector3.zero, Vector3.zero, Vector3.zero, 2, 1) != null &&
                    RecoveryTask.Failure(false, true, Vector3.up * 2, Vector3.zero, Vector3.zero, 51, 1) != null,
                    "Training-only crash and far-away reset conditions remain available", results);
                Check(RecoveryTask.Failure(true, true, Vector3.up * float.NaN, Vector3.zero, Vector3.zero, 0, 1) != null,
                    "Non-finite physics is rejected in every mode", results);
                UnityEngine.Random.InitState(1201);
                bool easyBounded = true, sawInverted = false, sawWide = false;
                for (int i = 0; i < 1000; i++)
                {
                    var easy = RecoveryTask.SampleReset(Vector3.up * 2, Quaternion.identity, 0);
                    easyBounded &= Vector3.Distance(easy.position, Vector3.up * 2) <= .1501f &&
                        Vector3.Angle(easy.rotation * Vector3.up, Vector3.up) < 8f && easy.velocity == Vector3.zero;
                    var hard = RecoveryTask.SampleReset(Vector3.up * 2, Quaternion.identity, 1);
                    sawInverted |= Vector3.Dot(hard.rotation * Vector3.up, Vector3.up) < -.8f;
                    sawWide |= Vector3.Distance(hard.position, Vector3.up * 2) > 5f;
                    Check(hard.position.y >= 1f, "", null);
                }
                Check(easyBounded, "First lesson retains gentle near-level starts", results);
                Check(sawInverted && sawWide, "Final lesson includes fully inverted and wide-offset airborne starts", results);

                var go = new GameObject("V2 contract fixture", typeof(Rigidbody), typeof(F450Physics), typeof(DroneAgent));
                SceneManager.MoveGameObjectToScene(go, scene);
                var physics = go.GetComponent<F450Physics>();
                physics.InitializeBody();
                physics.Body.position = Vector3.up * 2;
                var agent = go.GetComponent<DroneAgent>();
                agent.Initialize();
                var v1 = new VectorSensor(16);
                agent.CollectObservations(v1);
                Check(Observations(v1).Count == 16, "Original policy still receives 16 observations", results);
                agent.recoveryPolicy = true;
                var v2 = new VectorSensor(22);
                agent.CollectObservations(v2);
                Check(Observations(v2).Count == 22 && Mathf.Abs(Observations(v2)[18] - 1f) < .001f,
                    "V2 receives 22 observations including the desired heading", results);
                physics.Body.rotation = Quaternion.Euler(0, 90, 0);
                var turned = new VectorSensor(22);
                agent.CollectObservations(turned);
                Check(Observations(turned)[16] < -.99f && Mathf.Abs(agent.HeadingErrorDegrees) > 89f,
                    "Heading observation distinguishes yaw rotations that world-up alone cannot", results);
                Debug.Log($"HOVER_RECOVERY_CHECKS: {results.Count} checks passed.");
            }
            finally
            {
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                File.WriteAllLines(path, results);
                UnityEngine.Random.state = randomState;
                EditorSceneManager.ClosePreviewScene(scene);
            }
        }

        // Inspect the raw count: VectorSensor.Write would silently pad/truncate a bad contract.
        // ML-Agents exposes this getter only internally, so reflection stays in editor checks.
        private static IReadOnlyList<float> Observations(VectorSensor sensor) =>
            (IReadOnlyList<float>)typeof(VectorSensor).GetMethod("GetObservations",
                BindingFlags.Instance | BindingFlags.NonPublic).Invoke(sensor, null);

        private static void Check(bool success, string message, List<string> results)
        {
            if (results != null) results.Add((success ? "PASS: " : "FAIL: ") + message);
            if (!success) throw new InvalidOperationException("Recovery check failed: " + message);
        }
    }
}
