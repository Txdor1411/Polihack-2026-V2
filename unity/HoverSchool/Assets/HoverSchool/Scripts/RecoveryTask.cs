using UnityEngine;

namespace HoverSchool
{
    // Versioned separately from F450Hover: changing this contract requires a new policy.
    public static class RecoveryTask
    {
        public const string BehaviorName = "F450RecoveryV2";
        public const int ObservationCount = 22;
        public const int EpisodePhysicsSteps = 3000;

        public struct ResetState
        {
            public Vector3 position, velocity, angularVelocity;
            public Quaternion rotation;
        }

        public static float MotorCommand(float action, float hover)
        {
            action = Mathf.Clamp(action, -1f, 1f);
            return Mathf.Clamp01(hover + action * (action < 0f ? hover : 1f - hover));
        }

        public static float RewardRate(float distance, float speed, float upright,
            float headingDot, float angularSpeed)
        {
            float near = 1f / (1f + Mathf.Pow(distance / .25f, 2));
            float still = 1f / (1f + Mathf.Pow(speed / .10f, 2));
            float approach = 1f / (1f + Mathf.Pow(distance / 2f, 2));
            float level = Mathf.Clamp01((upright + 1f) * .5f);
            float heading = Mathf.Clamp01((headingDot + 1f) * .5f);
            return .35f * near * still + .20f * near + .10f * approach
                + .10f * level + .25f * level * heading
                - .20f * Mathf.Clamp01(angularSpeed / .8f);
        }

        public static Vector3 IntegrateError(Vector3 integral, Vector3 error,
            float speed, float upright, float dt)
        {
            // Anti-windup: memory is useful near hover, not while tumbling far away.
            if (error.magnitude >= 1f || speed >= 1f || upright <= .7f) return Vector3.zero;
            return Vector3.ClampMagnitude(integral + error * Mathf.Max(0, dt), 2f);
        }

        public static ResetState SampleReset(Vector3 target, Quaternion targetRotation, float level)
        {
            level = Mathf.Clamp01(level);
            if (level > 0f && Random.value < .20f) level = 0f; // Retain easy hover cases.
            float radius = level <= .25f ? Mathf.Lerp(.15f, .75f, level * 4f)
                : Mathf.Lerp(.75f, 5f, (level - .25f) / .75f);
            float tilt = Mathf.Lerp(5f, 80f, level);
            float yaw = Mathf.Lerp(10f, 180f, Mathf.Min(1f, level * 2f));
            bool tumble = level >= .99f && Random.value < .30f;
            Vector3 position = target + Random.insideUnitSphere * radius;
            position.y = Mathf.Max(1f, position.y);
            if (tumble) position.y = target.y + Random.Range(6f, 10f);
            return new ResetState
            {
                position = position,
                rotation = tumble ? Random.rotationUniform : targetRotation * Quaternion.Euler(
                    Random.Range(-tilt, tilt), Random.Range(-yaw, yaw), Random.Range(-tilt, tilt)),
                velocity = Random.insideUnitSphere * (2f * level),
                angularVelocity = Random.insideUnitSphere * (3f * level)
            };
        }

        public static string Failure(bool interactive, bool recovery, Vector3 position,
            Vector3 velocity, Vector3 angularVelocity, float distance, float upright)
        {
            if (!Finite(position) || !Finite(velocity) || !Finite(angularVelocity)
                || float.IsNaN(upright) || float.IsInfinity(upright)) return "Invalid physics state";
            if (interactive) return null; // No position, altitude or tilt cutoff in the playground.
            if (position.y < .15f) return "Low altitude";
            if (recovery) return distance > 50f ? "Training reset radius" : null;
            return distance > 2f ? "Outside target area" : upright < .35f ? "Excessive tilt" : null;
        }

        private static bool Finite(Vector3 v) =>
            !float.IsNaN(v.x) && !float.IsInfinity(v.x) &&
            !float.IsNaN(v.y) && !float.IsInfinity(v.y) &&
            !float.IsNaN(v.z) && !float.IsInfinity(v.z);
    }
}
