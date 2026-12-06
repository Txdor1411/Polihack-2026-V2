using UnityEngine;

namespace HoverSchool
{
    public static class HoverRecoveryV4
    {
        public const string BehaviorName = "F450RecoveryV4";
        public const int ObservationCount = 23;
        public static readonly string[] Lessons = {
            "Quiet hover", "Brake vertical motion", "Small pushes",
            "Tilt and position recovery", "Large attitude recovery", "Full orientation drops"
        };

        public static float Duration(int stage) => stage < 2 ? 20f : 30f;
        public static float PushForce(int stage) => stage < 2 ? 0f : stage == 2 ? 2f : stage == 3 ? 4f : 8f;

        // Actions request thrust, not throttle: zero is hover, endpoints retain full authority.
        public static float Thrust(float action, float hover, float maximum)
        {
            action = Mathf.Clamp(action, -1f, 1f);
            return hover + action * (action < 0f ? hover : maximum - hover);
        }

        public static Vector3 DesiredVelocity(Vector3 error) => Vector3.ClampMagnitude(1.2f * error, 2f);

        public static float RewardRate(Vector3 error, Vector3 velocity, float upright,
            float headingDot, float angularSpeed, float thrustChangeSquared)
        {
            float distance = error.magnitude;
            float near = 1f / (1f + Mathf.Pow(distance / .5f, 2));
            float approach = 1f / (1f + Mathf.Pow(distance / 3f, 2));
            float level = Mathf.Clamp01(upright);
            float alignment = (Mathf.Clamp(upright, -1f, 1f) + 1f) * .5f;
            float velocityError = (velocity - DesiredVelocity(error)).sqrMagnitude;
            // A wide velocity-tracking cost encourages approach AND braking. Near the target,
            // direct speed/vertical-speed costs keep growing instead of losing their gradient.
            return level * level * (.65f * near + .20f * approach) + .15f * alignment
                - .30f * velocityError - .20f * near * velocity.sqrMagnitude
                - .25f * near * velocity.y * velocity.y
                - .12f * Mathf.Max(0f, angularSpeed) - .10f * (1f - alignment)
                - .05f * (1f - Mathf.Clamp(headingDot, -1f, 1f))
                - .005f * thrustChangeSquared;
        }

        public static RecoveryTask.ResetState SampleReset(Vector3 target, Quaternion rotation, int stage)
        {
            stage = Mathf.Clamp(stage, 0, Lessons.Length - 1);
            // Retain earlier skills; a challenge stage still contains 80% current-stage starts.
            if (stage > 0 && Random.value < .20f) stage = Random.Range(0, stage);
            float[] radius = { .10f, .35f, .35f, 1.5f, 2.5f, 5f };
            float[] tilt = { 3f, 6f, 10f, 45f, 90f, 180f };
            Vector3 position = target + Random.insideUnitSphere * radius[stage];
            if (stage == 1) position.y = target.y + Random.Range(-.5f, .5f);
            if (stage >= 4) position.y = target.y + Random.Range(stage == 4 ? 3f : 6f, stage == 4 ? 6f : 10f);
            position.y = Mathf.Max(1f, position.y);
            Quaternion attitude = stage == 5 ? Random.rotationUniform : rotation * Quaternion.Euler(
                Random.Range(-tilt[stage], tilt[stage]), Random.Range(-tilt[stage], tilt[stage]),
                Random.Range(-tilt[stage], tilt[stage]));
            return new RecoveryTask.ResetState {
                position = position, rotation = attitude,
                velocity = stage == 1 ? Vector3.up * Random.Range(-.6f, .6f)
                    : Random.insideUnitSphere * (stage == 0 ? 0f : stage <= 2 ? .15f : stage == 3 ? .5f : 2f),
                angularVelocity = Random.insideUnitSphere * (stage <= 2 ? 0f : stage == 3 ? .5f : 3f)
            };
        }
    }
}
