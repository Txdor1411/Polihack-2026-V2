using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace HoverSchool.Editor
{
    public static class RecoveryV4Checks
    {
        [MenuItem("Hover School/Recovery training/Run V4 checks")]
        public static void Run()
        {
            var results = new List<string>();
            Check(Mathf.Abs(Score(Vector3.zero, Vector3.zero)-1) < .00001f, "Ideal quiet hover scores 1/s", results);
            float previous = 1;
            foreach (float speed in new[] { .1f, .25f, .5f, 1f, 2f, 5f })
            {
                float current = Score(Vector3.zero, Vector3.up * speed);
                Check(current < previous, $"Vertical motion cost keeps increasing at {speed} m/s", results);
                previous = current;
            }
            Check(Score(Vector3.up * .5f, Vector3.up * .6f) > Score(Vector3.up * .5f, Vector3.down * .6f),
                "Approaching target is preferred to moving away", results);
            Check(Score(Vector3.up * .05f, Vector3.up * .1f) > Score(Vector3.up * .05f, Vector3.up * 1.5f),
                "Braking near target is preferred to overshooting", results);
            Check(HoverRecoveryV4.DesiredVelocity(Vector3.up * 100).magnitude <= 2.001f,
                "Far-away recovery never requests unbounded approach speed", results);
            Check(HoverRecoveryV4.RewardRate(Vector3.zero, Vector3.zero, 1, 1, 10, 0) <
                HoverRecoveryV4.RewardRate(Vector3.zero, Vector3.zero, 1, 1, 2, 0), "Spin penalty remains uncapped", results);
            Check(HoverRecoveryV4.RewardRate(Vector3.zero, Vector3.zero, 1, 1, 0, 100) < 1,
                "Rapid thrust changes reduce reward without limiting control authority", results);
            Check(HoverRecoveryV4.RewardRate(Vector3.zero, Vector3.zero, -.25f, 1, 0, 0) >
                HoverRecoveryV4.RewardRate(Vector3.zero, Vector3.zero, -1, 1, 0, 0),
                "Turning toward upright is rewarded even before crossing sideways", results);
            var go = new GameObject("V4 check aircraft");
            try
            {
                var aircraft = go.AddComponent<F450Physics>();
                aircraft.InitializeBody();
                float hover = aircraft.massKg * Physics.gravity.magnitude / 4;
                float maximum = aircraft.maximumThrustPerMotorN;
                foreach (float action in new[] { -1f, -.5f, 0f, .5f, 1f })
                {
                    float target = HoverRecoveryV4.Thrust(action, hover, maximum);
                    float actual = aircraft.ThrustAtCommand(aircraft.CommandForThrust(target));
                    Check(Mathf.Abs(target-actual) < .0001f, $"Thrust mapping round-trip at action {action}", results);
                }
                Check(HoverRecoveryV4.Thrust(-1, hover, maximum) == 0 && Mathf.Abs(HoverRecoveryV4.Thrust(1, hover, maximum)-maximum) < .00001f,
                    "Motor-off and full thrust remain reachable at every lesson", results);
                aircraft.SetAll(aircraft.BalancedCommand(), true);
                Check(Mathf.Abs(aircraft.TotalThrustN-aircraft.massKg*Physics.gravity.magnitude) < .0001f,
                    "Zero action corresponds to physical weight support", results);
            }
            finally { UnityEngine.Object.DestroyImmediate(go); }
            var oldRandom = UnityEngine.Random.state;
            try
            {
                UnityEngine.Random.InitState(4123);
                for (int stage = 0; stage <= 5; stage++)
                {
                    int inverted = 0, high = 0;
                    for (int i = 0; i < 256; i++)
                    {
                        var reset = HoverRecoveryV4.SampleReset(Vector3.up*2, Quaternion.identity, stage);
                        Check(reset.position.y >= 1 && !float.IsNaN(reset.rotation.w), null, results);
                        if ((reset.rotation * Vector3.up).y < 0) inverted++;
                        if (reset.position.y >= 8) high++;
                    }
                    Check(stage != 5 || inverted > 50 && high > 150, $"Lesson {stage+1} reset distribution valid (inverted={inverted}, high={high})", results);
                }
            }
            finally { UnityEngine.Random.state = oldRandom; }
            Check(HoverRecoveryV3.Failure(false, true, Vector3.up*.25f, Vector3.zero, Vector3.zero, 2, -1) == "Ground contact",
                "Real ground contact remains a training failure", results);
            Check(HoverRecoveryV3.Failure(true, true, Vector3.up*.25f, Vector3.zero, Vector3.zero, 100, -1) == null,
                "Playground remains unrestricted", results);
            string directory = Path.Combine(ProjectSetup.RepositoryRoot, "artifacts/unity/recovery-v4-validation");
            Directory.CreateDirectory(directory);
            string recorded = Path.Combine(directory, "v3-observations.csv");
            if (File.Exists(recorded))
            {
                float sum = 0; int count = 0;
                foreach (string line in File.ReadLines(recorded))
                {
                    var o = line.Split(',').Select(s => float.Parse(s, CultureInfo.InvariantCulture)).ToArray();
                    Vector3 up = new Vector3(o[6], o[7], o[8]), forward = new Vector3(o[16], o[17], o[18]);
                    Vector3 right = Vector3.Cross(up, forward);
                    Vector3 e = new Vector3(o[0], o[1], o[2])*5, v = new Vector3(o[3], o[4], o[5])*5;
                    Vector3 worldError = new Vector3(Vector3.Dot(e, right), Vector3.Dot(e, up), Vector3.Dot(e, forward));
                    Vector3 worldVelocity = new Vector3(Vector3.Dot(v, right), Vector3.Dot(v, up), Vector3.Dot(v, forward));
                    sum += HoverRecoveryV4.RewardRate(worldError, worldVelocity, o[7], o[18], new Vector3(o[9],o[10],o[11]).magnitude*10, 0);
                    count++;
                }
                Check(count > 10000 && sum/count < .5f, $"Recorded V3 oscillation scores {sum/count:F4}/s vs quiet hover 1/s ({count} states; omits extra slew cost)", results);
            }
            File.WriteAllLines(Path.Combine(directory, "reward-checks.txt"), results);
            Debug.Log($"HOVER_V4_CHECKS: {results.Count} checks passed; no learned V4 flight claimed.");
        }

        private static float Score(Vector3 error, Vector3 velocity) => HoverRecoveryV4.RewardRate(error, velocity, 1, 1, 0, 0);
        private static void Check(bool success, string message, List<string> results)
        {
            if (!success) throw new InvalidOperationException("V4 check failed: " + message);
            if (message != null) results.Add("PASS: " + message);
        }
    }
}
