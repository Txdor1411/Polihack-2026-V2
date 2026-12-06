using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace HoverSchool.Editor
{
    public static class RecoveryV3Checks
    {
        [MenuItem("Hover School/Recovery training/Run V3 reward checks")]
        public static void Run()
        {
            var results = new List<string>();
            Check(Mathf.Abs(Score(0) - 1f) < .0001f, "Quiet aligned hover earns 1 reward per second", results);
            float previous = Score(0);
            foreach (float rate in new[] { .1f, .5f, .8f, 1f, 2f, 5f, 10f, 25f, 48f, 50f, 100f })
            {
                float current = Score(rate);
                Check(current < previous, $"Rotation cost increases through {rate} rad/s; no V2 plateau", results);
                previous = current;
            }
            Check(Score(2f) < 0 && Score(48f) < -7f,
                "Fast spinning cannot earn positive hover credit even at the target", results);
            Check(HoverRecoveryV3.RewardRate(2, .3f, 0, 0, 48) < -7f,
                "Recorded V2 sideways ground-spin state is strongly penalized", results);
            Check(HoverRecoveryV3.RewardRate(0, 0, -1, 1, 0) < 0,
                "An inverted stationary aircraft cannot earn hover credit", results);
            Check(HoverRecoveryV3.RewardRate(0, 0, 1, -1, 0) < HoverRecoveryV3.RewardRate(0, 0, 1, 0, 0)
                && HoverRecoveryV3.RewardRate(0, 0, 1, 0, 0) < Score(0),
                "Holding the desired heading is preferred to wrong headings", results);
            Check(HoverRecoveryV3.RewardRate(.5f, 0, 1, 1, 0) < HoverRecoveryV3.RewardRate(.05f, 0, 1, 1, 0)
                && HoverRecoveryV3.RewardRate(0, .2f, 1, 1, 0) < Score(0),
                "Position error and speed still reduce hover reward", results);
            Check(Failure(false, true, .25f, -1) == "Ground contact",
                "Ground contact terminates above the old 15 cm centre-height cutoff", results);
            Check(Failure(false, false, 8, -1) == null,
                "Airborne inverted recovery is permitted", results);
            Check(Failure(true, true, .25f, -1) == null,
                "Playground permits ground contact and all attitudes until manual reset", results);
            Check(Failure(false, false, .1f, 1) == "Low altitude",
                "Below-ground fallback still catches missed geometry", results);
            Check(Score(48) < RecoveryTask.RewardRate(0, 0, 1, 1, 48),
                "Legacy V2 reward remains available separately from the V3 correction", results);
            string path = Path.GetFullPath(Path.Combine(Application.dataPath,
                "../../../artifacts/unity/recovery-v3-validation/reward-checks.txt"));
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllLines(path, results);
            Debug.Log($"HOVER_V3_CHECKS: {results.Count} checks passed. Collision callbacks must also pass the player regression check.");
        }

        private static float Score(float speed) => HoverRecoveryV3.RewardRate(0, 0, 1, 1, speed);
        private static string Failure(bool interactive, bool contact, float height, float up) =>
            HoverRecoveryV3.Failure(interactive, contact, Vector3.up * height, Vector3.zero, Vector3.zero, 2, up);
        private static void Check(bool success, string message, List<string> results)
        {
            if (!success) throw new InvalidOperationException("V3 check failed: " + message);
            results.Add("PASS: " + message);
        }
    }
}
